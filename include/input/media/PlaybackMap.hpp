/*
** EPITECH PROJECT, 2026
** video-code
** File description:
** PlaybackMap
*/

#pragma once

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <nlohmann/json.hpp>
#include <utility>
#include <vector>

// -----------------------------------------------------------------------
// PlaybackMap
//   Which frame of a video file is on screen at a frame of the film.
//
//   A `Video` is written with `cuts`, `speedRamps`, `holds` and the film frame
//   it was put on, and between them they decide which image of the file plays
//   at every frame. The renderer asks once per frame; the timeline asks once
//   per thumbnail (#190). The two must not answer differently — a strip that
//   shows a frame the film never plays lies about the edit — so the answer
//   lives here, with nothing of OpenCV, Vulkan or Qt in it, and both read it.
//
//   Built from the Video's own creation args and the file's frame count,
//   which clamps every range: the count is the one thing Python does not know.
// -----------------------------------------------------------------------
class PlaybackMap
{
public:

    // A speed-ramp segment: over playback-space range [playbackStart, playbackEnd),
    // the source index advances at `rate` source-frames per playback-frame instead
    // of the implicit 1x (0 = freeze-frame, negative = reverse). Anchored on the
    // plain cuts-only mapping of `playbackStart` — see mapToSourceIndex.
    struct SpeedRamp
    {
        size_t playbackStart;
        size_t playbackEnd;
        double rate;
    };

    PlaybackMap() = default;

    PlaybackMap(const nlohmann::json::object_t& args, size_t frames)
        : nbFrame(frames)
    {
        // Parse, clamp and merge the requested cut ranges into sorted, non-overlapping
        // [start, end) pairs so mapToSourceIndex can walk them in a single forward pass.
        if (args.contains("cuts")) {
            for (const auto& raw : args.at("cuts")) {
                auto   pair = raw.get<std::vector<size_t>>();
                size_t start = std::min(pair[0], nbFrame);
                size_t end = std::min(pair[1], nbFrame);

                if (end > start) {
                    cuts.push_back({start, end});
                }
            }
        }

        std::sort(cuts.begin(), cuts.end());

        std::vector<std::pair<size_t, size_t>> merged;
        for (const auto& cut : cuts) {
            if (!merged.empty() && cut.first <= merged.back().second) {
                merged.back().second = std::max(merged.back().second, cut.second);
            } else {
                merged.push_back(cut);
            }
        }
        cuts = std::move(merged);

        size_t totalCut = 0;
        for (const auto& [start, end] : cuts) {
            totalCut += end - start;
        }
        playbackLength = (totalCut < nbFrame) ? (nbFrame - totalCut) : 1;

        // Speed ramps are expressed in playback space (the same post-cut index space
        // `playbackLength` describes), so they can only be parsed/clamped once
        // `playbackLength` is known. `end` is clamped to `playbackLength` the same
        // way cuts clamp to `nbFrame` above.
        if (args.contains("speedRamps")) {
            for (const auto& raw : args.at("speedRamps")) {
                auto   triple = raw.get<std::vector<double>>();
                size_t start = std::min(static_cast<size_t>(triple[0]), playbackLength);
                size_t end = std::min(static_cast<size_t>(triple[1]), playbackLength);
                double rate = triple[2];

                if (end > start) {
                    speedRamps.push_back({start, end, rate});
                }
            }
        }

        // The Python side already rejects overlapping segments; sorting here just
        // lets mapToSourceIndex do a simple ordered scan.
        std::sort(speedRamps.begin(), speedRamps.end(), [](const SpeedRamp& a, const SpeedRamp& b) { return a.playbackStart < b.playbackStart; });

        // Holds come last: `at` is a frame of the playback the cuts and ramps
        // already made, and each one lengthens the clip by what it holds.
        if (args.contains("holds")) {
            const size_t unheld = playbackLength;
            for (const auto& raw : args.at("holds")) {
                auto pair = raw.get<std::vector<size_t>>();
                if (pair[1] > 0) {
                    holds.push_back({std::min(pair[0], unheld - 1), pair[1]});
                    playbackLength += pair[1];
                }
            }
            std::sort(holds.begin(), holds.end());
        }

        if (args.contains("originFrame")) {
            origin = args.at("originFrame").get<size_t>();
        }
    }

    // The source frame on screen at `filmFrame`. Playback starts where the
    // script put the clip. Before that frame there is nothing to show but the
    // first one — the element is not on screen yet anyway — and after it the
    // count is the clip's own, which is what `cuts` and `speedRamps` have always
    // been written in.
    size_t sourceFrameAt(size_t filmFrame) const
    {
        size_t playbackIndex = filmFrame > origin ? filmFrame - origin : 0;

        if (playbackIndex >= playbackLength) {
            playbackIndex = playbackLength - 1;
        }

        return mapToSourceIndex(unhold(playbackIndex));
    }

    // The original cuts-only mapping: shifts forward over every cut range that the
    // (progressively shifted) index has reached. Cuts are sorted and non-overlapping,
    // so a single forward pass suffices. Kept standalone (rather than folded into
    // mapToSourceIndex) so: (a) cuts-only behavior — no speedRamps at all — stays
    // byte-for-byte identical to before speed ramps existed, and (b) a speed-ramp
    // segment can anchor its own rate math on "what the plain cuts-only mapping
    // would have produced at the start of this ramp".
    size_t mapCutsOnly(size_t playbackIndex) const
    {
        size_t source = playbackIndex;

        for (const auto& [start, end] : cuts) {
            if (source >= start) {
                source += end - start;
            } else {
                break;
            }
        }

        return source;
    }

    // Maps a position in the cut-down playback timeline back to the corresponding
    // source-video frame index. Piecewise: `cuts` and `speedRamps` both carve up
    // playback space, but only `speedRamps` need special per-segment rate math —
    // everywhere else (including a `rate == 1.0` ramp, which is a documented no-op)
    // the plain cuts-only additive mapping applies unchanged.
    //
    // A ramp segment anchors on `mapCutsOnly(playbackStart)` — the source frame the
    // plain mapping would show at the start of the ramp window — then advances by
    // `round((playbackIndex - playbackStart) * rate)` source frames from there:
    // rate 1 preserves the anchor+delta identity, 0 freezes on the anchor frame,
    // negative rates walk the source index backwards (reverse playback), and the
    // result is clamped into the video's valid source-frame range at the edges.
    //
    // Known limitation: a cut boundary falling *inside* a non-1x ramp window isn't
    // accounted for by the ramp's own math (only by the anchor, which is computed
    // once at the ramp's start) — segments aren't expected to straddle a cut in
    // practice, and this mirrors the "no frame-blending" simplicity of the rest of
    // this feature.
    size_t mapToSourceIndex(size_t playbackIndex) const
    {
        for (const auto& ramp : speedRamps) {
            if (playbackIndex < ramp.playbackStart) {
                break; // sorted ascending — no later ramp can contain this index either
            }
            if (playbackIndex >= ramp.playbackEnd) {
                continue;
            }
            if (ramp.rate == 1.0) {
                break; // no-op ramp: fall through to the plain additive mapping below
            }

            size_t    anchor = mapCutsOnly(ramp.playbackStart);
            long long delta = static_cast<long long>(playbackIndex - ramp.playbackStart);
            long long offset = (ramp.rate == 0.0) ? 0 : static_cast<long long>(std::llround(static_cast<double>(delta) * ramp.rate));
            long long source = static_cast<long long>(anchor) + offset;

            if (source < 0) {
                source = 0;
            } else if (source >= static_cast<long long>(nbFrame)) {
                source = static_cast<long long>(nbFrame) - 1;
            }

            return static_cast<size_t>(source);
        }

        return mapCutsOnly(playbackIndex);
    }

    // A frame of the held playback, as the frame of the playback before any hold:
    // inside a hold it is the frame the hold froze on, after it the count resumes
    // where the hold stopped it.
    size_t unhold(size_t playbackIndex) const
    {
        size_t held = 0;
        for (const auto& [at, length] : holds) {
            if (playbackIndex < at + held)
                break;
            if (playbackIndex < at + held + length)
                return at;
            held += length;
        }
        return playbackIndex - held;
    }

    size_t                                 nbFrame{0};
    size_t                                 playbackLength{0}; // nbFrame minus all cut ranges, plus every hold — what Core sees as this Video's contribution to the timeline
    size_t                                 origin{0};         // the film frame the script put this clip on: playback counts from there, not from frame 0
    std::vector<std::pair<size_t, size_t>> cuts;              // sorted, merged, non-overlapping [start, end) ranges of source frames to skip
    std::vector<SpeedRamp>                 speedRamps;        // sorted, non-overlapping playback-space ranges with a non-default rate
    std::vector<std::pair<size_t, size_t>> holds;             // (playback frame, frames held), sorted by frame
};
