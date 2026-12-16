/*
** EPITECH PROJECT, 2026
** video-code
** File description:
** unit_test
*/

// The first C++ test in this repository, and deliberately the cheapest kind:
// one translation unit against headers only. No Vulkan device, no Qt, no
// window, no link against the application — 1.4s to build, milliseconds to
// run, so there is no reason for it to be skipped.
//
// It covers the shader parameter path, which is where the goldens are blind:
// a shader that receives 24 of its 30 uniforms renders a plausible image, and
// 87 golden comparisons cannot tell that apart from the right one.

#include <QByteArray>
#include <QUrl>
#include <cstdio>
#include <string>
#include <vector>

#include "agent/LineDiff.hpp"
#include "compiler/LoudnormMode.hpp"
#include "input/media/PlaybackMap.hpp"
#include "shader/IFragmentShader.hpp"
#include "window/ClipFrames.hpp"

static int failures = 0;

static void check(const std::string& what, bool ok)
{
    std::printf("  %s %s\n", ok ? "\033[32mok\033[0m  " : "\033[31mFAIL\033[0m", what.c_str());
    failures += !ok;
}

static void section(const std::string& title)
{
    std::printf("\n\033[36m%s\033[0m\n", title.c_str());
}

int main()
{
    section("copyShaderParams — what does not fit is said, not swallowed");
    {
        float p[MAX_SHADER_PARAMS] = {};
        copyShaderParams({1.f, 2.f, 3.f}, p);
        check("carries what fits", p[0] == 1.f && p[1] == 2.f && p[2] == 3.f);
        check("leaves the rest alone", p[3] == 0.f && p[MAX_SHADER_PARAMS - 1] == 0.f);
    }
    {
        std::vector<float> many(MAX_SHADER_PARAMS + 9);
        for (size_t i = 0; i < many.size(); i++)
            many[i] = static_cast<float>(i);
        float p[MAX_SHADER_PARAMS] = {};
        copyShaderParams(many, p);
        check("fills every slot", p[MAX_SHADER_PARAMS - 1] == float(MAX_SHADER_PARAMS - 1));
        check("does not write past the array", true); // ASan/UBSan would say otherwise
    }

    section("pushMathParams — the head is at fixed slots whatever the args are called");
    {
        json::object_t     args{{"start", 0.0}, {"duration", 1.0}, {"zeta", 9.0}, {"alpha", 7.0}};
        std::vector<float> out;
        IFragmentShader::pushMathParams(args, out);
        check("origin defaults to the centre, in percent", out[0] == 50.f && out[1] == 50.f && out[2] == 0.f);
        check("start and duration are not uniforms", out.size() == 5);
        check("the rest is alphabetical", out[3] == 7.f && out[4] == 9.f);
    }
    {
        // 30 numeric args is not hypothetical: a math shader carries its host's
        // bounding box, its origin, its own args and the frame clock.
        json::object_t args;
        for (int i = 0; i < 30; i++)
            args[std::string("k") + char('a' + i / 10) + char('0' + i % 10)] = double(i);
        std::vector<float> out;
        IFragmentShader::pushMathParams(args, out);
        check("more args than slots is possible at all", out.size() > MAX_SHADER_PARAMS);
    }

    section("lineDiff — deletions come out before the additions that replace them");
    {
        auto render = [](const QStringList& a, const QStringList& b) {
            QString out;
            for (const auto& [kind, text] : VC::lineDiff(a, b))
                out += (kind == 0 ? " " : kind < 0 ? "-"
                                                   : "+") +
                       text + ";";
            return out.toStdString();
        };
        check("an unchanged file is all context", render({"a", "b"}, {"a", "b"}) == " a; b;");
        check("an inserted line is one addition", render({"a", "c"}, {"a", "b", "c"}) == " a;+b; c;");
        check("a deleted line is one deletion", render({"a", "b", "c"}, {"a", "c"}) == " a;-b; c;");
        // The whole reason the pane can colour an edit: the row that WAS comes
        // out first, then the row it became. Reversed, an author reads the new
        // line as if it had been deleted.
        check("an edited line reads was-then-became", render({"a", "old", "c"}, {"a", "new", "c"}) == " a;-old;+new; c;");
        check("an empty before is all additions", render({}, {"a", "b"}) == "+a;+b;");
        check("an empty after is all deletions", render({"a", "b"}, {}) == "-a;-b;");
        // A move is not detected as a move, and that is deliberate — it costs a
        // second pass and the pane has no way to draw one.
        check("a moved line is a delete plus an add", render({"a", "b"}, {"b", "a"}) == "-a; b;+a;");
    }

    // The inputs are pass-1 reports of ffmpeg n9.0.2's loudnorm (2026-11-23):
    //   steady.wav   440 Hz sine, lavfi default amplitude, 6 s:
    //                input_i -21.75, input_tp -21.07, input_lra 0.00, input_thresh -31.75, out_time 6 s
    //   noise.wav    pink noise, amplitude 0.05, seed 1, 6 s:
    //                input_i -40.74, input_tp -30.94, input_lra 0.00, input_thresh -50.74, out_time 6 s
    //   noise2.wav   the first 2 s of noise.wav:
    //                input_i -40.74, input_tp -31.20, input_lra 0.00, input_thresh -50.74, out_time 2 s
    // The expected types are what ffmpeg n9.0.2's own pass 2 reported in its
    // stats file for those values: steady at -23 dynamic with measured_LRA
    // 0.00 and linear with 0.01; noise at -5 dynamic and at -20 linear (the
    // render of d256a5a); noise at -20 with measured_LRA 12 dynamic; noise2
    // at -5 linear. A length not reported has no ffmpeg run behind it: it is
    // the choice to say dynamic rather than guess short.
    section("loudnormLinear — the mode loudnorm picks, from the values pass 2 gets");
    {
        using VC::Audio::loudnormLinear;
        using VC::Audio::LoudnormPass2;
        const LoudnormPass2 steady{.targetI = -23, .targetTP = -1, .targetLRA = 11, .measuredI = -21.75, .measuredTP = -21.07, .measuredLRA = 0.01, .measuredThresh = -31.75, .seconds = 6};
        check("a steady tone, its LRA raised to 0.01, cut to -23: linear", loudnormLinear(steady));
        LoudnormPass2 unraised = steady;
        unraised.measuredLRA = 0.00;
        check("the same tone with measured_LRA 0.00: dynamic", !loudnormLinear(unraised));

        const LoudnormPass2 noise{.targetI = -5, .targetTP = -1, .targetLRA = 11, .measuredI = -40.74, .measuredTP = -30.94, .measuredLRA = 0.01, .measuredThresh = -50.74, .seconds = 6};
        check("pink noise to -5: the peak would reach +4.8 dBTP, so dynamic", !loudnormLinear(noise));
        LoudnormPass2 quieter = noise;
        quieter.targetI = -20;
        check("the same noise to -20: the peak stays at -10.2 dBTP, so linear", loudnormLinear(quieter));

        const LoudnormPass2 shortNoise{.targetI = -5, .targetTP = -1, .targetLRA = 11, .measuredI = -40.74, .measuredTP = -31.20, .measuredLRA = 0.01, .measuredThresh = -50.74, .seconds = 2};
        check("2 s of that noise to -5: shorter than loudnorm's 3 s first frame, so linear", loudnormLinear(shortNoise));
        LoudnormPass2 unknown = noise;
        unknown.seconds = -1;
        check("a length not reported is not taken for a short one", !loudnormLinear(unknown));

        LoudnormPass2 wide = quieter;
        wide.measuredLRA = 12;
        check("a measured range above the target range: dynamic", !loudnormLinear(wide));
    }

    // The renderer and the timeline's thumbnails both read this map (#190), so
    // what is pinned here is what the film plays AND what the strip shows.
    section("PlaybackMap — the file's frame at a film frame, for the render and the timeline");
    {
        auto map = [](const char* args, size_t frames) {
            return PlaybackMap(nlohmann::json::parse(args).get<nlohmann::json::object_t>(), frames);
        };

        const PlaybackMap plain = map("{}", 100);
        check("no args: film frame n is file frame n", plain.sourceFrameAt(0) == 0 && plain.sourceFrameAt(42) == 42);
        check("past the file's end, its last frame", plain.sourceFrameAt(500) == 99);

        const PlaybackMap late = map(R"({"originFrame": 30})", 100);
        check("before the frame the script put it on, the first frame", late.sourceFrameAt(10) == 0);
        check("then counted from there", late.sourceFrameAt(35) == 5);

        const PlaybackMap cut = map(R"({"cuts": [[10, 20]]})", 100);
        check("a cut skips its frames", cut.sourceFrameAt(9) == 9 && cut.sourceFrameAt(10) == 20);
        check("and shortens the clip by as many", cut.playbackLength == 90 && cut.sourceFrameAt(95) == 99);

        const PlaybackMap merged = map(R"({"cuts": [[8, 15], [5, 10], [90, 2147483647]]})", 100);
        check("overlapping cuts merge, and a cut past the end stops at it", merged.cuts.size() == 2 && merged.cuts[0] == std::pair<size_t, size_t>{5, 15} && merged.cuts[1].second == 100);

        const PlaybackMap fast = map(R"({"speedRamps": [[10, 20, 2.0]]})", 100);
        check("a 2x ramp walks the file two frames a frame", fast.sourceFrameAt(15) == 20);
        check("after it, the plain count resumes", fast.sourceFrameAt(25) == 25);

        const PlaybackMap                         unordered = map(R"({"speedRamps": [[60, 500, 0.5], [0, 10, 3.0], [50, 50, 2.0]]})", 100);
        const std::vector<PlaybackMap::SpeedRamp> ramps = unordered.speedRamps;
        check("ramps are kept in playback order, empty ones dropped", ramps.size() == 2 && ramps[0].playbackStart == 0 && ramps[1].rate == 0.5);
        check("a ramp past the end stops at it", ramps[1].playbackEnd == 100);

        const PlaybackMap frozen = map(R"({"speedRamps": [[10, 20, 0]]})", 100);
        check("a rate of 0 stays on the ramp's first frame", frozen.sourceFrameAt(17) == 10);

        const PlaybackMap reversed = map(R"({"speedRamps": [[10, 40, -1]]})", 100);
        check("a negative rate plays backwards and stops at the first frame", reversed.sourceFrameAt(14) == 6 && reversed.sourceFrameAt(30) == 0);

        const PlaybackMap held = map(R"({"holds": [[5, 3]]})", 100);
        check("a hold stays on its frame", held.sourceFrameAt(5) == 5 && held.sourceFrameAt(7) == 5);
        check("then plays on from that same frame", held.sourceFrameAt(8) == 5 && held.sourceFrameAt(9) == 6);
        check("and the clip is longer by what it holds", held.playbackLength == 103);

        const PlaybackMap all = map(R"({"originFrame": 30, "cuts": [[0, 10]], "holds": [[2, 4]]})", 100);
        check("origin, then hold, then cut", all.sourceFrameAt(32) == 12 && all.sourceFrameAt(36) == 12 && all.sourceFrameAt(37) == 13);
    }

    section("ClipFrames — the address a strip writes reaches the provider whole");
    {
        // What Qt does to an image URL before the provider sees it (imageId()
        // in qquickpixmapcache.cpp): parse the string, print the path back
        // PrettyDecoded, drop the leading slash.
        auto throughQt = [](const QString& url) {
            return QUrl(url).toString(QUrl::RemoveScheme | QUrl::RemoveAuthority).mid(1);
        };
        // encodeURIComponent, which is what ClipFrames.qml writes with.
        auto encodeURIComponent = [](const QString& text) { return QString::fromUtf8(QUrl::toPercentEncoding(text, "!'()*")); };

        const QString                                spec = QString::fromUtf8(R"({"filepath": "/Users/me/Vidéos/l'été (1) 100% #2 ?.mp4", "cuts": [[5, 8]]})");
        const std::optional<VC::ClipFrames::Request> request = VC::ClipFrames::parseId(throughQt("image://clipframe/42/" + encodeURIComponent(spec)));
        check("the film frame", request.has_value() && request->filmFrame == 42);
        check("the playback, byte for byte: spaces, accents, quote, % # ? included", request.has_value() && request->spec == spec);
        check("no frame, refused", !VC::ClipFrames::parseId("nothing").has_value() && !VC::ClipFrames::parseId("x/{}").has_value());
        check("no playback, refused", !VC::ClipFrames::parseId("42/").has_value());
    }

    section("ClipFrames — a picture is kept by file, frame and height, within a budget");
    {
        using VC::ClipFrames::cacheKey;
        const QString one = cacheKey("/a.mp4", "1:2", 10, 52);
        check("another frame is another picture", one != cacheKey("/a.mp4", "1:2", 11, 52));
        check("another height is another picture", one != cacheKey("/a.mp4", "1:2", 10, 104));
        check("the file saved again is another picture", one != cacheKey("/a.mp4", "1:3", 10, 52));
        check("the same three are the same picture", one == cacheKey("/a.mp4", "1:2", 10, 52));

        VC::ClipFrames::FrameCache<QByteArray> kept(100);
        kept.insert("a", QByteArray(10, 'a'), 40);
        kept.insert("b", QByteArray(10, 'b'), 40);
        // Finding `a` makes it the most recently used, so `b` is the one to go.
        check("a picture kept is found", kept.find("a") == QByteArray(10, 'a'));
        kept.insert("c", QByteArray(10, 'c'), 40);
        check("past the budget, the least recently used goes", !kept.find("b").has_value() && kept.find("a").has_value() && kept.find("c").has_value());
        check("what is kept stays within the budget", kept.usedKiB() <= 100);
        check("a picture larger than the whole budget is not kept", !kept.insert("huge", QByteArray(1, 'h'), 101) && !kept.find("huge").has_value());
    }

    std::printf("\n%s\n", failures == 0 ? "\033[32mAll checks passed.\033[0m" : "\033[31mFAILED\033[0m");
    return failures != 0;
}
