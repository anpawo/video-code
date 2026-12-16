#!/usr/bin/env python3

from __future__ import annotations

import math
import subprocess
import tempfile
from typing import TYPE_CHECKING

from videocode.constants import FRAMERATE
from videocode.context import Context
from videocode.input.input import Input
from videocode.shader.vertexShader.args import args
from videocode.utils.decorators import inputCreation
from videocode.ty import *

if TYPE_CHECKING:
    import numpy as np


__all__ = ["Sound", "beats"]


def _onsetStrength(samples: "np.ndarray", windowSize: int, hopSize: int) -> "np.ndarray":
    """
    Spectral flux, one value per `hopSize` samples: how much the magnitude
    spectrum rose from one Hann-windowed frame to the next, summed across bins
    with the falls ignored. It spikes on a drum hit, a click, a sharp attack,
    and both `_spectralFluxOnsets()` and `beats()` read their timing off it.

    Frame `i` is the window starting at sample `i * hopSize`; `flux[0]` has no
    predecessor and stays 0. A signal shorter than one window has no frame.
    """
    import numpy as np

    if len(samples) < windowSize:
        return np.zeros(0)

    window = np.hanning(windowSize)
    nFrames = 1 + (len(samples) - windowSize) // hopSize

    # One magnitude spectrum per frame.
    magnitudes = np.empty((nFrames, windowSize // 2 + 1), dtype=np.float64)
    for i in range(nFrames):
        start = i * hopSize
        frame = samples[start:start + windowSize] * window
        magnitudes[i] = np.abs(np.fft.rfft(frame))

    # Spectral flux: half-wave-rectified frame-to-frame magnitude increase,
    # summed across bins.
    flux = np.zeros(nFrames, dtype=np.float64)
    flux[1:] = np.sum(np.maximum(0.0, magnitudes[1:] - magnitudes[:-1]), axis=1)
    return flux


def _spectralFluxOnsets(
    samples: "np.ndarray",
    sampleRate: int,
    sensitivity: number,
    minInterval: sec,
    windowSize: int = 1024,
    hopSize: int = 512,
    smoothing: int = 15,
) -> list[sec]:
    """
    Pure numpy onset-detection math backing `Sound.beats()` — factored out
    so it's testable on synthetic sample arrays without decoding any actual
    audio file. See `Sound.beats()`'s docstring for the full algorithm
    description; in short: framed spectral flux (half-wave-rectified
    frame-to-frame magnitude-spectrum increase) as an "onset strength"
    signal, peak-picked against a local moving-average threshold scaled by
    `sensitivity`, with a `minInterval`-seconds minimum spacing between
    accepted onsets.

    `samples` is a 1D mono `float32`/`float64` array; `sampleRate` is its
    sample rate in Hz. `windowSize`/`hopSize` are in samples; `smoothing` is
    the half-width (in frames) of the moving-average threshold window on
    each side (so the window spans `2 * smoothing + 1` frames).
    """
    import numpy as np

    flux = _onsetStrength(samples, windowSize, hopSize)
    nFrames = len(flux)
    if nFrames < 2:
        return []

    # Local adaptive threshold: a centered moving average of the flux signal
    # over a `2 * smoothing + 1`-frame window, scaled by `sensitivity` — a
    # frame must exceed its own local baseline (not a fixed global one) to
    # count as a candidate onset, so the detector adapts to quiet vs. loud
    # sections of the track instead of using one threshold for the whole file.
    threshold = np.empty(nFrames, dtype=np.float64)
    for i in range(nFrames):
        lo = max(0, i - smoothing)
        hi = min(nFrames, i + smoothing + 1)
        threshold[i] = sensitivity * float(np.mean(flux[lo:hi]))

    minIntervalFrames = max(1, int(round(minInterval * sampleRate / hopSize)))

    onsets: list[sec] = []
    lastAcceptedFrame = -minIntervalFrames
    for i in range(1, nFrames - 1):
        if flux[i] <= threshold[i]:
            continue
        # local maximum check
        if flux[i] < flux[i - 1] or flux[i] < flux[i + 1]:
            continue
        if i - lastAcceptedFrame < minIntervalFrames:
            continue
        onsets.append(i * hopSize / sampleRate)
        lastAcceptedFrame = i

    return onsets


# Where `beats()` looks for a tempo, and the one it leans to when a track
# allows two: a 60-BPM grid fits a 120-BPM song just as well, every other hit.
_SLOWEST_BPM = 40
_FASTEST_BPM = 240  # untested: the prior keeps a tempo this fast from winning anyway
_LIKELIEST_BPM = 120

# `beats()` reads the music at this rate, one envelope value per `_BEAT_HOP`
# samples out of a `_BEAT_WINDOW`-sample window: 23 ms a value, finer than a
# frame of film, and the grid fit below lands between values anyway. The beats
# come out in seconds, so a sample more or less in either changes nothing.
_BEAT_RATE = 22050  # untested: any rate well above a hit's band gives the same seconds
_BEAT_WINDOW = 1024  # untested: a window a sample longer finds the same hits
_BEAT_HOP = 512


def _tempoPrior(bpm: "np.ndarray | float") -> "np.ndarray | float":
    """How much a tempo is believed before the music is heard: 1 at 120 BPM, 0.61 an octave either side."""
    import numpy as np

    return np.exp(-0.5 * np.log2(np.divide(bpm, _LIKELIEST_BPM)) ** 2)


def _beatPeriod(envelope: "np.ndarray", framesPerSecond: float, bpm: maybe[number] = None) -> float:
    """
    Envelope frames per beat. `bpm` when the author knows it; otherwise the lag
    at which the onset envelope best matches itself, between 40 and 240 BPM,
    weighted by `_tempoPrior()` so a doubled or halved tempo loses to the one
    a listener would tap.
    """
    import numpy as np

    perMinute = framesPerSecond * 60
    if bpm is not None:
        return perMinute / bpm

    # Smoothed first: a beat 21.5 frames long puts its hits 21 and 22 frames
    # apart in turn, and a spiky envelope then matches itself best two beats
    # later, where the halves add up to a whole frame.
    centred = np.convolve(envelope - envelope.mean(), np.hanning(5), "same")  # untested: smoothing width, 4 or 6 frames read the same tempo

    # The lags of the range, plus one past each end: those two are read only
    # as the neighbours of a peak that sits on the edge.
    fastest = int(perMinute / _FASTEST_BPM) - 1  # untested: the prior keeps a tempo this fast from winning anyway
    lags = np.arange(fastest, int(perMinute / _SLOWEST_BPM) + 2)
    scores = np.array([centred[lag:] @ centred[: len(centred[lag:])] for lag in lags]) * _tempoPrior(perMinute / lags)
    if not scores.any():
        return perMinute / _LIKELIEST_BPM
    best = 1 + int(np.argmax(scores[1:-1]))
    # Between whole frames: the parabola through the peak and its two
    # neighbours puts the lag where the match is best, not where it is sampled
    # — never more than half a frame away, which on the edge of the range is
    # where a slower tempo is held instead of read off a parabola that
    # climbs out of it.
    before, peak, after = scores[best - 1 : best + 2]
    shift = (before - after) / (2 * (before - 2 * peak + after))
    return float(lags[best] + math.copysign(min(abs(shift), 0.5), shift))


def _beatFrames(envelope: "np.ndarray", period: float) -> "np.ndarray":
    """
    Where the beats fall, in (fractional) envelope frames, over the stretch
    where the music is actually playing: from the first frame louder than the
    track's average to the last, a quarter beat of slack either side.

    1. Phase: of the offsets one period allows where the music starts, the one
       whose first eight beats land on the most onset strength.
    2. One steady grid: each beat moves to the strongest frame within a
       quarter beat of it, and a straight line is fitted through those,
       weighted by their strength. The fit starts on eight beats and doubles:
       a grid read off a short stretch is close enough to snap the next,
       longer one, so the period never drifts a quarter beat away from the
       music before a fit has corrected it.
    3. Followed: each beat of that grid moves by how far the music sits from
       it over two bars around it (four beats either side, the louder beats
       counting more), so a track that was never quite on a click stays on
       its hits without the jitter of jumping from hit to hit. A stretch with
       nothing louder than average keeps the grid: a beat keeps beating
       through a quiet bar, which is what makes it a beat and not a list of
       hits.
    """
    import numpy as np

    n = len(envelope)
    average = envelope.mean()
    loud = np.flatnonzero(envelope > average)
    if not len(loud):
        return np.zeros(0)
    reach = period / 4  # untested: a quarter beat; a fifth finds the same hits on every track tried
    start = max(0.0, loud[0] - reach)  # untested: only keeps the phase search inside the envelope, which covers a whole period from either

    def snap(grid: "np.ndarray") -> tuple["np.ndarray", "np.ndarray"]:
        """Each beat's strongest frame within reach, and how much it counts: nothing when it is not loud."""
        snapped = np.array([
            lo + int(np.argmax(envelope[lo:hi]))
            for lo, hi in ((max(0, round(b - reach)), min(n, round(b + reach) + 1)) for b in grid)  # untested: a frame more reach finds the same hit
        ], dtype=int)
        strength = envelope[snapped]
        return snapped, np.where(strength > average, strength, 0.0)

    def fit(beats: "np.ndarray", snapped: "np.ndarray", weight: "np.ndarray") -> maybe[tuple[float, float]]:
        """Slope and intercept of the line through the snapped beats, or None with fewer than two that count."""
        if np.count_nonzero(weight) < 2:
            return None
        slope, intercept = np.polyfit(beats, snapped, 1, w=np.sqrt(weight))
        return float(slope), float(intercept)

    def first(count: int, origin: float, step: float) -> "np.ndarray":
        grid = origin + step * np.arange(min(count, n))
        return grid[np.round(grid) < n]

    # Read where the grid lands, not snapped: a quarter beat of reach finds a
    # hit from almost any phase once the off-beats are played too.
    count = 8  # untested: how many beats the first fit reads; nine read the same grid
    phase = max(range(int(np.ceil(period))), key=lambda p: float(envelope[np.round(first(count, start + p, period)).astype(int)].sum()))

    line = (period, start + phase)
    while True:
        grid = first(count, line[1], line[0])
        line = fit(np.arange(len(grid)), *snap(grid)) or line
        if len(grid) < count:
            break
        count *= 2  # untested: tripling converges on the same line, doubling is the cautious step

    slope, intercept = line
    beats = np.arange(np.ceil((start - intercept) / slope), np.floor((loud[-1] + reach - intercept) / slope) + 1)
    grid = intercept + slope * beats
    snapped, weight = snap(grid)
    # How far the music sits from the grid, averaged over two bars around each
    # beat by how loud each beat is there. An average, not a second fit: a
    # line through four beats on one side of a quiet bar would swing out over
    # it, an average only carries the nearest offset in.
    def twoBars(values: "np.ndarray") -> "np.ndarray":
        return np.convolve(values, np.ones(9))[4 : 4 + len(values)]  # untested: two bars; ten beats follow the same

    heard = twoBars(weight)
    return grid + np.divide(twoBars((snapped - grid) * weight), heard, out=np.zeros(len(grid)), where=heard.astype(bool))


def _beatTimes(samples: "np.ndarray", sampleRate: int, bpm: maybe[number] = None) -> list[sec]:
    """
    The beats of a mono signal, in seconds from its first sample.

    A window of silence goes in front first: a hit on the very first sample
    is already inside the first window, so nothing RISES there and the flux
    would never see the downbeat a track so often opens on. A frame is then
    timed at the middle of its window, which is where the attack it rose on
    sits, give or take a hop.
    """
    import numpy as np

    envelope = _onsetStrength(np.concatenate([np.zeros(_BEAT_WINDOW), samples]), _BEAT_WINDOW, _BEAT_HOP)
    period = _beatPeriod(envelope, sampleRate / _BEAT_HOP, bpm)
    return [max(0.0, float(f * _BEAT_HOP - _BEAT_WINDOW / 2) / sampleRate) for f in _beatFrames(envelope, period)]


def _decodeMono(path: str, sampleRate: int) -> "np.ndarray":
    """The file's audio as one mono float32 channel at `sampleRate`, decoded by `ffmpeg`."""
    import numpy as np

    result = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", str(sampleRate), "-"],
        capture_output=True, check=True,
    )
    return np.frombuffer(result.stdout, dtype=np.float32)


def _secondsToSrtTimestamp(t: sec) -> str:
    """Format a seconds value as an SRT timestamp (`HH:MM:SS,mmm`)."""
    totalMillis = round(t * 1000)
    hours, rem = divmod(totalMillis, 3600_000)
    minutes, rem = divmod(rem, 60_000)
    seconds, millis = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def _segmentsToSrt(segments: list[tuple[sec, sec, str]]) -> str:
    """
    Render `(start, end, text)` segments (seconds) into `.srt`-format text —
    factored out from `Sound.transcribe()` so it's testable without running
    any actual whisper model. Blank-text segments (whisper occasionally
    emits these for pure-silence/noise stretches) are dropped. Blocks are
    separated by a blank line and prefixed with sequential 1-based index
    lines, matching conventional `.srt` output (`_SubtitleHelper.parseSRT`
    itself doesn't require the index line, but other tooling may expect it).
    """
    blocks: list[str] = []
    for i, (start, end, text) in enumerate(segments, start=1):
        text = text.strip()
        if not text:
            continue
        blocks.append(f"{i}\n{_secondsToSrtTimestamp(start)} --> {_secondsToSrtTimestamp(end)}\n{text}")

    return "\n\n".join(blocks) + ("\n" if blocks else "")


class Sound(Input):
    """
    A purely auditory input — adds an audio track to the output video.

    `start` is seconds AFTER the script's cursor, exactly like `hide(start=…)`
    and exactly like every shape written on that line, which appears where the
    cursor stands. A `Sound` written after `wait(2)` therefore plays at 2s, and
    `Sound(..., start=0.5)` there plays at 2.5s. Before any `wait()` the cursor
    is 0 and `start` is the plain output-timeline offset it always was.

    `trimStart`/`trimEnd` cut the source file's own audio to `[trimStart, trimEnd)`
    (seconds, `trimEnd=None` plays to the end of the source).
    `volume` is a linear multiplier (1.0 = unchanged).

    Multiple `Sound` inputs are mixed together in the output.

    `beats()` is unaffected: it reads the SOURCE file and returns
    source-relative seconds, for `start=` on effects, not on the `Sound`.

    A Sound does not make the film longer: the mix is cut at the film's last
    frame (`buildAudioArgs`, src/compiler/AudioMix.cpp), so a sound that starts
    on or after it is not heard — `--lint` says so.
    """

    cppName = "Sound"
    cppAttrs = {"filepath", "volume", "delay", "trimStart", "trimEnd"}

    @property
    def width(self) -> wnumber:
        return 0

    @property
    def height(self) -> wnumber:
        return 0

    @inputCreation
    def __init__(
        self,
        filepath: str,
        start: sec = 0,
        volume: ufloat = 1.0,
        trimStart: sec = 0,
        trimEnd: maybe[sec] = None,
    ) -> None:
        self.filepath = filepath
        # Read off the FRAME cursor, not the seconds the author typed at the
        # `wait()` — that one truncates with int(n * FRAMERATE), so the two
        # differ. Untouched at cursor 0, so a scene with no `wait()` keeps the
        # exact number it wrote: the bake digest hashes it, and 1 is not 1.0.
        cursor = Context.waitOffset / FRAMERATE
        self.delay = start + cursor if cursor else start
        self.volume = volume
        self.trimStart = trimStart
        self.trimEnd = trimEnd

    def length(self) -> sec:
        """
        How long this sound plays, in seconds — the trimmed part of the source.

        Read from the file with `ffprobe`, because nothing else knows: a `Sound`
        carries a path and a trim, and how much audio is behind that path is the
        file's business. `0.0` when the file cannot be read, so a scene that
        names a missing sound still runs and fails where it already failed.
        """
        try:
            said = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                 "-of", "default=nw=1:nk=1", self.filepath],
                check=True, capture_output=True, text=True,
            ).stdout.strip()
            whole = float(said)
        except (OSError, ValueError, subprocess.CalledProcessError):
            return 0.0

        end = whole if self.trimEnd is None else min(self.trimEnd, whole)
        return max(0.0, end - self.trimStart)

    def duck(self, under: "Sound", *, to: ufloat = 0.25, fade: sec = 0.3, hold: sec = 0.0) -> Self:
        """
        Drop this sound while `under` is playing, and bring it back after.

        The move every video with a voice over music makes, and the reason
        volume is a claim like any other: `duck` writes two ramps on this
        sound's own timeline — down to `to` as `under` starts, back up once it
        has finished — and the renderer reads them frame by frame the way it
        reads a fade.

            music.duck(under=voice)

        `fade` is how long each ramp takes and `hold` how long the low level
        stays after `under` ends. The ramps are written from THIS sound's
        cursor, so a `duck` written after the two sounds says what it looks like
        it says; written before `under` exists it cannot know when to start.
        """
        before = self.volume

        # Both ramps are written from the same place — a sound's `start` counts
        # from its own offset, and neither ramp moves it. Measured: the second
        # `over(start=1.0)` lands on the same frame whether or not a first one
        # was written before it.
        # `delay` is film time — it carries the `wait()` cursor the sound was
        # written after — and `start=` counts from THIS sound's own delay. The
        # gap between the two is what `over` wants; `under.delay` alone was
        # right only at cursor 0, and put the ramps 24 s late in a scene that
        # reached its sounds after a few shots.
        gap = under.delay - self.delay
        self.over(start=max(0.0, gap - fade), duration=fade).volume = to
        self.over(start=gap + under.length() + hold, duration=fade).volume = before
        return self

    def mute(self) -> Self:
        """
        Silence this sound from where it is written, the constructor's
        `volume=` kept as it was — what the speaker of its track head writes:

            music = Sound("theme.wav").mute()

        A claim of zero like `over().volume = 0` with no ramp, so a later claim
        on the volume brings the sound back from that moment.
        """
        return self.apply(args("volume", 0))

    def beats(
        self,
        sensitivity: number = 1.5,
        minInterval: sec = 0.1,
    ) -> list[sec]:
        """
        Detect onset/transient timestamps in this `Sound`'s source audio —
        good enough for `pulse()`-style effect markers:

            for beat in sound.beats():
                logo.apply(pulse(start=beat))

        Algorithm — spectral flux onset detection with adaptive-threshold
        peak-picking, a simple, well-known, dependency-free technique (no
        `librosa`/`aubio` needed, just `numpy`):

        1. The source file is decoded to mono PCM via `ffmpeg` (not
           `ffprobe` — this one reads actual sample data, not metadata),
           resampled to a fixed 22050 Hz analysis rate (plenty for onset
           detection, keeps the FFT cheap).
        2. The signal is split into overlapping 1024-sample windows (512-
           sample hop) with a Hann taper, and each window's magnitude
           spectrum is computed via `np.fft.rfft`.
        3. "Spectral flux" per frame = the half-wave-rectified sum of
           frame-to-frame magnitude increases (`sum(max(0, mag[i] -
           mag[i-1]))`) — a 1D onset-strength signal over time that spikes
           on sharp spectral changes (drum hits, sharp attacks, clicks).
        4. A frame is accepted as an onset if its flux exceeds
           `sensitivity` times the local moving-average flux (adapts to
           quiet vs. loud sections instead of one fixed global threshold),
           is a local maximum, and is at least `minInterval` seconds past
           the previously accepted onset (suppresses clusters of near-
           duplicate hits from a single transient).
        5. Accepted frame indices are converted to second-timestamps and
           returned sorted.

        `sensitivity` — multiplier on the local average flux a frame must
        exceed to count as an onset. Higher = fewer, more confident onsets;
        lower = more onsets, including softer ones.

        `minInterval` — minimum spacing (seconds) enforced between two
        accepted onsets.

        Known limitations — this is **onset/transient detection, not a true
        music beat-tracker**: unlike `aubio`/`librosa`'s beat trackers,
        there is no BPM estimation and no downbeat/meter awareness. It fires
        on any sufficiently sharp spectral change, which is often exactly
        what "beat" markers want for `pulse()`-style effects (drum hits,
        clicks, sharp attacks), but it will NOT track a sustained/legato
        musical beat that has no transient attacks (e.g. a slow string
        swell with no percussive onset).

        Requires `numpy` (see `requirements.txt`) and an `ffmpeg` binary on
        `PATH` — imported/invoked lazily here, mirroring `Video.track()`'s
        lazy-`cv2` convention, so scripts that never call `.beats()` don't
        need either installed.
        """
        try:
            import numpy as np
        except ImportError as e:
            raise ImportError(
                "Sound.beats() needs numpy — install it with `pip install numpy` "
                "(this is intentionally not a hard dependency of videocode: only "
                ".beats() callers need it)."
            ) from e

        analysisRate = 22050
        return _spectralFluxOnsets(_decodeMono(self.filepath, analysisRate), analysisRate, sensitivity, minInterval)

    def transcribe(
        self,
        outputPath: maybe[str] = None,
        model: str = "tiny",
        language: maybe[str] = None,
    ) -> str:
        """
        Transcribe this `Sound`'s source audio to speech-to-text captions and
        write them out as a real `.srt` file — feeds directly into the
        existing subtitle system with zero changes needed there:

            subs = Subtitles(sound.transcribe())

        Algorithm — runs OpenAI's Whisper speech-recognition model via
        `faster-whisper` (a CTranslate2-based re-implementation of the same
        published Whisper weights; no PyTorch dependency, much smaller
        install, faster CPU inference than the reference `openai-whisper`
        package). `faster-whisper` decodes `self.filepath` itself (via
        bundled `PyAV`/ffmpeg libs — confirmed working directly against both
        `.wav` and `.aiff` in testing, no manual pre-conversion needed) and
        returns a stream of timed segments (`start`/`end` in seconds, plus
        the recognized `text`), which are converted here into conventional
        `.srt` text (`HH:MM:SS,mmm --> HH:MM:SS,mmm` timing lines, sequential
        1-based index lines, blank line between blocks — see
        `_segmentsToSrt()`) and written to `outputPath`.

        `outputPath` — where to write the `.srt` file; if omitted, a new
        temp file is created (`tempfile.NamedTemporaryFile(suffix=".srt",
        delete=False)`) and its path returned. Either way, the path is
        returned so `Subtitles(sound.transcribe())` works directly.

        `model` — the Whisper model size/name (`"tiny"`, `"base"`, `"small"`,
        `"medium"`, `"large-v3"`, or a `"<size>.en"` English-only variant).
        Defaults to `"tiny"`: smallest download (~75MB) and fastest CPU
        inference, at the cost of accuracy — fine for rough/preview captions;
        pass a larger model (e.g. `"small"` or `"medium"`) for meaningfully
        better transcription quality on real projects. Model weights are
        downloaded from Hugging Face on first use and cached locally by
        `faster-whisper`/`huggingface_hub`, so the first call for a given
        model name is slow (network + disk) and subsequent calls are fast.

        `language` — optional ISO-639-1 code (e.g. `"en"`, `"fr"`) hinting
        the source language; if `None`, Whisper auto-detects it from the
        first ~30s of audio. Auto-detection is a reasonable default but can
        misfire on short, noisy, or accented clips — pass an explicit code
        if you know it.

        Known limitations — the `tiny` default trades accuracy for speed:
        expect occasional dropped/mis-heard words, especially on fast
        speech, background noise, or uncommon vocabulary/names; it is NOT a
        verbatim-perfect transcript. Segment boundaries are Whisper's own
        (voice-activity-based) sentence/phrase splits, not guaranteed to
        align with natural subtitle line lengths — long segments may render
        as a single long `Text` line via `Subtitles`. This runs the model
        synchronously on CPU; there is no GPU acceleration path wired up
        here (`faster-whisper` supports CUDA, but that's a separate install
        or configuration this method doesn't attempt).

        Requires `faster-whisper` (see `requirements.txt`) — imported lazily
        here, mirroring `Sound.beats()`'s lazy-`numpy` convention, so scripts
        that never call `.transcribe()` don't need it installed.
        """
        try:
            from faster_whisper import WhisperModel
        except ImportError as e:
            raise ImportError(
                "Sound.transcribe() needs faster-whisper — install it with "
                "`pip install faster-whisper` (this is intentionally not a hard "
                "dependency of videocode: only .transcribe() callers need it)."
            ) from e

        whisperModel = WhisperModel(model, device="cpu", compute_type="int8")
        segments, _info = whisperModel.transcribe(self.filepath, language=language)

        srtText = _segmentsToSrt([(seg.start, seg.end, seg.text) for seg in segments])

        if outputPath is None:
            outputPath = tempfile.NamedTemporaryFile(suffix=".srt", delete=False).name

        with open(outputPath, "w", encoding="utf-8") as file:
            file.write(srtText)

        return outputPath


def beats(music: str | Sound, bpm: maybe[number] = None) -> list[sec]:
    """
    The beats of a piece of music, as seconds of the film — ready for `at=`:

        music = Sound("music.mp3")
        for t in beats(music):
            logo.apply(pulse(duration=0.3), at=t)

    `music` is a `Sound` or the path of an audio file. A `Sound` places the
    beats where it plays: after its `start`, without the part `trimStart` and
    `trimEnd` cut off. A path is placed where a `Sound` of it would be at this
    line, at the script's cursor — so the two lines above say the same thing
    with `beats("music.mp3")`, and it reads the file without adding it to the
    mix.

    What it returns is a steady pulse, not a list of hits: the tempo the
    music repeats at, laid on its strong hits and followed bar by bar, so it
    keeps beating through a quiet bar and does not jump to every snare in
    between. Times are rounded to the millisecond. For the hits themselves,
    every attack and nothing else, see `Sound.beats()`.

    `bpm` — the tempo, when you know it. The guess leans to 120 and stays
    between 40 and 240; a track that halves or doubles the one you tap
    (63 for a 126-BPM song) is set right by giving it.

    Offline and deterministic: the file is decoded once with `ffmpeg` and read
    with `numpy`, the same input gives the same list on every run, and nothing
    of it reaches the renderer but the times you schedule with it. A track
    whose tempo changes outright (a live recording, a rubato intro) is
    followed only as fast as two bars allow; downbeats and bars are not
    found, take `beats(...)[::4]` for one beat a bar when the first beat is
    a downbeat.

    Requires `numpy` (see `requirements.txt`) and an `ffmpeg` binary on
    `PATH`, both only for the scenes that call it.
    """
    if bpm is not None and bpm <= 0:
        raise ValueError(f"beats(bpm={bpm}) — a tempo is a number of beats a minute, and it has to be above 0.")
    try:
        import numpy  # noqa: F401
    except ImportError as e:
        raise ImportError(  # untested: numpy is installed wherever the suite runs
            "beats() needs numpy — install it with `pip install numpy` (this is "
            "intentionally not a hard dependency of videocode: only beats() callers need it)."
        ) from e

    if isinstance(music, Sound):
        path, delay, trimStart, trimEnd = music.filepath, music.delay, music.trimStart, music.trimEnd
    else:
        path, delay, trimStart, trimEnd = music, Context.waitOffset / FRAMERATE, 0, None

    heard = _beatTimes(_decodeMono(path, _BEAT_RATE), _BEAT_RATE, bpm)
    return [round(delay + t - trimStart, 3) for t in heard if trimStart <= t and (trimEnd is None or t < trimEnd)]
