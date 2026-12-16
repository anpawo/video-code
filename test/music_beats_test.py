#!/usr/bin/env python3

"""
Assertion-based tests for `beats()` — the music's beats as seconds of the film
(issue #348), as opposed to `Sound.beats()`, which lists every hit.

Two parts:
  1. The pure numpy steps behind it — `_onsetStrength`, `_tempoPrior`,
     `_beatPeriod`, `_beatFrames`, `_beatTimes` — on click tracks built here,
     whose beats are known to the sample: steady, opening on the first sample,
     with off-beats nearly as loud as the beats, long, with a silent intro and
     a silent break, and slowly speeding up. No file and no `ffmpeg`.
  2. `beats()` itself on a WAV written with the stdlib `wave` module: the path
     placed at the script's cursor, a `Sound` placed where it plays and cut
     where it is trimmed, `bpm=`, and the same list on every run.

Run directly: `python3 test/music_beats_test.py`
"""

import atexit
import math
import os
import subprocess
import sys
import tempfile
import wave

sys.path.insert(0, ".")
sys.path.insert(0, "test")
from helpers import check, needsTool, section, summary

from videocode import Sound, beats, wait
from videocode.input.media.Sound import (
    _beatFrames,
    _beatPeriod,
    _beatTimes,
    _onsetStrength,
    _tempoPrior,
)

import numpy as np

SR = 22050
HOP = 512
FPS = SR / HOP


def clicks(times: list[float], duration: float, loudness: list[float] | None = None, noise: float = 0.0) -> "np.ndarray":
    """Silence (or faint noise) with a 30 ms decaying noise burst starting on each of `times`."""
    rng = np.random.default_rng(7)
    signal = noise * rng.standard_normal(int(duration * SR))
    length = int(0.03 * SR)
    decay = np.exp(-np.linspace(0, 6, length))
    for i, t in enumerate(times):
        start = int(round(t * SR))
        piece = signal[start : start + length]
        level = 1.0 if loudness is None else loudness[i]
        piece += level * rng.standard_normal(length)[: len(piece)] * decay[: len(piece)]
    return signal


def grid(first: float, bpm: float, until: float) -> list[float]:
    return [first + k * 60 / bpm for k in range(int((until - first) * bpm / 60) + 1) if first + k * 60 / bpm < until]


def worst(found: list[float], truth: list[float]) -> float:
    """The largest gap, in seconds, between a found beat and its true one — inf when they are not as many."""
    if len(found) != len(truth):
        return math.inf
    return max(abs(a - b) for a, b in zip(found, truth))


# ── the onset envelope ─────────────────────────────────────────────────────
section("_onsetStrength — one value a hop, rising only on a rise")

check("a signal shorter than one window has no frame", len(_onsetStrength(np.zeros(1023), 1024, 512)) == 0)
flat = _onsetStrength(np.zeros(4096), 1024, 512)
check("one frame a hop past the first window: 4096 samples -> 7 frames", len(flat) == 7)
check("silence rises nowhere", not flat.any())
hit = np.zeros(4096)
hit[2000:2100] = 1.0
rise = _onsetStrength(hit, 1024, 512)
check("the first frame has no predecessor and stays 0", rise[0] == 0.0)
check("a burst rises where the window reaches it, not before", rise[1] == 0.0 and rise[2] > 0)
check("and never counts its fall", rise[-1] == 0.0 and rise.min() >= 0)

# ── the tempo ──────────────────────────────────────────────────────────────
section("_tempoPrior — 120 BPM is believed most, an octave either side 0.61")

check("1 at 120 BPM", _tempoPrior(120) == 1.0)
check("60 and 240 believed alike", abs(_tempoPrior(60) - _tempoPrior(240)) < 1e-12)
check("an octave away weighs exp(-1/2)", abs(_tempoPrior(60) - math.exp(-0.5)) < 1e-12)

section("_beatPeriod — the tempo, given or heard")

check("bpm= is taken as said: 120 BPM at 43.07 frames a second", _beatPeriod(np.zeros(10), FPS, 120) == FPS / 2)
check("a track too short to hold a beat falls back to 120 BPM", _beatPeriod(np.ones(5), FPS) == FPS / 2)

for bpm in (90, 120, 150):
    envelope = _onsetStrength(clicks(grid(0.3, bpm, 12), 12), 1024, HOP)
    heard = _beatPeriod(envelope, FPS)
    check(f"{bpm} BPM heard within a tenth of a frame ({heard:.3f} for {FPS * 60 / bpm:.3f})", abs(heard - FPS * 60 / bpm) < 0.1)

# A bare impulse train matches itself only at its own period, so the search
# range is what decides: at 40 frames a second, 40 BPM is a 60-frame lag, the
# slowest the search reads.


def train(spacing: float) -> "np.ndarray":
    pulses = np.zeros(2000)
    pulses[np.round(np.arange(5, 1995, spacing)).astype(int)] = 1.0
    return pulses


edge = _beatPeriod(train(60.3), 40.0)
check(f"a peak on the slowest lag is still read between frames ({edge:.3f} for 60.3)", abs(edge - 60.3) < 0.15 and edge != 60.0)
beyond = _beatPeriod(train(61.0), 40.0)
check(f"a tempo below 40 BPM is held half a frame past the edge ({beyond:.3f})", beyond == 60.5)
inside = _beatPeriod(train(30.3), 40.0)
check(f"inside the range the peak is read between frames ({inside:.3f} for 30.3)", abs(inside - 30.3) < 0.1 and inside != 30.0)

# ── the grid ───────────────────────────────────────────────────────────────
section("_beatFrames — nothing to beat on")

check("silence has no beat", len(_beatFrames(np.zeros(500), 21.5)) == 0)

two = np.zeros(200)
two[[100, 130]] = 1.0
pair = _beatFrames(two, 28.0)
check(f"two hits are enough to fit the grid on: 28 frames said, 30 played -> {pair}", len(pair) == 2 and np.allclose(pair, [100, 130]))

late = np.zeros(50)
late[45] = 1.0
check("a beat longer than what is left of the track does not run off its end", list(_beatFrames(late, 30.0)) == [45.0])

section("_beatTimes — steady click tracks, to the millisecond")

truth = grid(0.3, 120, 12)
found = _beatTimes(clicks(truth, 12), SR)
check(f"120 BPM from 0.3 s: {len(found)} beats for {len(truth)}, worst {worst(found, truth) * 1000:.1f} ms", worst(found, truth) < 0.005)

truth = grid(0.0, 100, 12)
found = _beatTimes(clicks(truth, 12), SR)
check(f"a downbeat on the very first sample is found: {found[:1]}", worst(found, truth) < 0.005)
check("and never placed before the film starts", min(found) >= 0.0)

beatsOn = grid(0.3, 120, 12)
offBeats = [t + 0.25 for t in beatsOn]
order = sorted(range(2 * len(beatsOn)), key=lambda i: (beatsOn + offBeats)[i])
found = _beatTimes(clicks([(beatsOn + offBeats)[i] for i in order], 12, [([1.0] * len(beatsOn) + [0.8] * len(offBeats))[i] for i in order]), SR)
check(f"off-beats at 0.8 of the beat do not pull the grid onto them (worst {worst(found, beatsOn) * 1000:.1f} ms)", worst(found, beatsOn) < 0.005)

found = _beatTimes(clicks(grid(0.3, 120, 12), 12), SR, bpm=60)
onBeat = all(min(abs(t - b) for b in grid(0.3, 120, 12)) < 0.005 for t in found)
check(f"bpm=60 on a 120-BPM track gives every other beat: {len(found)}, a second apart", len(found) == 12 and onBeat and abs(found[-1] - found[0] - 11) < 0.005)

section("_beatTimes — three minutes, a silent intro and a silent break")

truth = grid(0.11, 128, 180)
found = _beatTimes(clicks(truth, 180), SR)
check(f"128 BPM over 3 minutes, no drift: worst {worst(found, truth) * 1000:.1f} ms over {len(truth)} beats", worst(found, truth) < 0.015)

whole = grid(0.4, 97, 120)
played = [t for t in whole if t >= 20 and not 60 <= t < 75]
found = _beatTimes(clicks(played, 120, noise=0.01), SR)
truth = [t for t in whole if t >= 20]
check(f"the beats start with the music, not with the file: first at {found[0]:.3f}", abs(found[0] - truth[0]) < 0.005)
check(f"and keep beating through the break: {len(found)} beats for {len(truth)}, worst {worst(found, truth) * 1000:.1f} ms", worst(found, truth) < 0.03)
inBreak = [t for t in found if 60 <= t < 75]
check(f"the break is beaten on the music's grid ({len(inBreak)} beats)", len(inBreak) == len([t for t in truth if 60 <= t < 75]))

section("_beatTimes — a track that speeds up is followed")

# 119.5 BPM easing to 120.5 over a minute, as a band off the click plays: one
# steady grid is 40 ms off at the ends, followed two bars at a time it stays
# on every hit.
speeding: list[float] = [0.5]
while speeding[-1] < 60:
    speeding.append(speeding[-1] + 60 / (119.5 + speeding[-1] / 60))
speeding.pop()
steady = np.polyval(np.polyfit(np.arange(len(speeding)), speeding, 1), np.arange(len(speeding)))
check("the fixture does drift: a steady grid is over 30 ms off somewhere", float(np.max(np.abs(steady - speeding))) > 0.03)
found = _beatTimes(clicks(speeding, 61), SR)
check(f"followed within 10 ms over {len(speeding)} beats (worst {worst(found, speeding) * 1000:.1f} ms)", worst(found, speeding) < 0.01)

# ── beats() — a real file through ffmpeg ──────────────────────────────────
section("beats() — a WAV decoded by ffmpeg, placed on the film's clock")

try:
    beats("anything.wav", bpm=0)
    refused = False
except ValueError:
    refused = True
check("bpm=0 is refused before anything is read", refused)

if not needsTool("ffmpeg", "decoding a real audio file to find its beats"):
    summary()
    sys.exit(0)

TRUTH = grid(0.25, 120, 6)
FIXTURE = tempfile.NamedTemporaryFile(suffix=".wav", delete=False).name
atexit.register(lambda: os.path.exists(FIXTURE) and os.remove(FIXTURE))
with wave.open(FIXTURE, "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(44100)
    up = clicks(TRUTH, 6)
    w.writeframes(np.clip(np.repeat(up, 2) * 0.5 * 32767, -32768, 32767).astype(np.int16).tobytes())

try:
    beats(FIXTURE + ".missing")
    failed = False
except subprocess.CalledProcessError:
    failed = True
check("a file ffmpeg cannot read is an error, not an empty list", failed)

found = beats(FIXTURE)
check(f"a path at cursor 0 gives the file's own beats: {found[:3]}…", worst(found, TRUTH) < 0.005)
check("rounded to the millisecond", all(t == round(t, 3) for t in found))
check("a plain list of floats", isinstance(found, list) and all(isinstance(t, float) for t in found))
check("the same list on every run", beats(FIXTURE) == found)
check("bpm= is passed through: 60 BPM gives every other beat", len(beats(FIXTURE, bpm=60)) == len(TRUTH) // 2)
check("a tiny bpm is a tempo, not an error", isinstance(beats(FIXTURE, bpm=1), list))

music = Sound(FIXTURE, start=1.0, trimStart=0.5, trimEnd=3.0)
placed = beats(music)
expected = [round(1.0 + t - 0.5, 3) for t in found if 0.5 <= t < 3.0]
check(f"a Sound places them where it plays, trimmed: {placed}", placed == expected and len(placed) == 5)
check("trimEnd=None keeps the end", beats(Sound(FIXTURE)) == found)

wait(2)
later = beats(FIXTURE)
check(f"after wait(2) a path is placed at the cursor: {later[:2]}…", later == [round(2 + t, 3) for t in found])
check("as a Sound written there would be", beats(Sound(FIXTURE)) == later)

summary()
