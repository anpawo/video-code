#!/usr/bin/env python3

"""
Everything that landed on 5 September 2026, in one scene you can run.

Render it:      ./video-code --file docs/by-example/tour.py --generate tour.mp4
Look at one moment:  ./video-code --file docs/by-example/tour.py --generate tour.png --from 4
Four at once:        ./video-code --file docs/by-example/tour.py --generate tour.png --sheet 4 --from 0 --to 12
Every shape:         ./video-code --file docs/by-example/tour.py --generate tour.mp4 --for youtube,tiktok,square
Open it:             ./video-code --file docs/by-example/tour.py --editor

Rendering it exercises: shots and cuts, the camera and `pinToFrame`, a composition,
`moveAlong`, `BarChart`, a text left at the origin cascading in with `stagger`, a
label placed with `nextTo`, the music ducking under a voice, and the chapters a
render writes from `timestamp()` — which it prints at the end, in the form a
description box takes.

Opening it exercises the editor's half: the markers on the ruler (⇧← / ⇧→ jump
between them, "the numbers" in the colour its `timestamp()` gave it) and in the
Markers pane (a click on one goes there), the caret lighting the bar its line makes (⌘⏎ plays from there),
the easing curve on each effect row, and File → Export Video… (⌘E).
"""

from videocode import *
from videocode.input.interface.Composition import Composition
from videocode.template.effect.core.fadeTo import fadeTo
from videocode.template.effect.other.popIn import popIn
from videocode.template.effect.other.stagger import stagger
from videocode.template.input.BarChart import Leaderboard

TITLE = 0.9
LABEL = 0.3

# What the camera must not touch: a caption sits in the FRAME, not in the world,
# so it neither zooms nor pans with the picture.
caption = Text(text="videocode — 5 sept.", fontSize=LABEL, fillColor=WHITE)
caption.position(-4.6, -3.9)
caption.pinToFrame()


# ── 1. A title, and the shot it belongs to ───────────────────────────────────
timestamp("the opening")

with shot() as opening:
    title = Text(text="one scene, every feature", fontSize=TITLE, fillColor=WHITE)
    title.position(0, 0.4)
    title.fadeIn(duration=0.6)

    under = Text(text="written as code, rendered by the engine", fontSize=LABEL, fillColor=BLUE_C)
    under.position(0, -0.6)
    # Hidden first, because a fade that STARTS LATER claims nothing before it
    # starts — and what nothing claims is what the element already was, which
    # for a new element is fully opaque.
    under.opacity(0)
    under.fadeIn(start=0.3, duration=0.6)
    wait(3)


# ── 2. A composition: two shapes that fade as ONE ───────────────────────────────────
timestamp("a composition fades as one")

with shot() as badge:
    # The point is the COMPARISON, and it is clearest DURING a fade: the same
    # two shapes, the same ramp, one pair in a composition and one in a plain group.
    # A composition alone shows nothing — what it does is an absence.
    pair = Composition(
        Circle(radius=1.0, fillColor=WHITE, strokeColor=TRANSPARENT),
        Square(side=1.5, fillColor=WHITE, strokeColor=TRANSPARENT).position(1.1, 0),
    )
    pair.position(-3.6, 0.4)
    pair.opacity(0)

    twin = Group(
        Circle(radius=1.0, fillColor=WHITE, strokeColor=TRANSPARENT),
        Square(side=1.5, fillColor=WHITE, strokeColor=TRANSPARENT).position(1.1, 0),
    )
    twin.position(3.0, 0.4)
    twin.opacity(0)

    said = Text(text="Composition — un seul fondu", fontSize=LABEL, fillColor=WHITE)
    said.position(-3.0, -1.6)
    other = Text(text="Group — la couture apparaît", fontSize=LABEL, fillColor=rgba(240, 180, 90))
    other.position(3.3, -1.6)

    # Up to HALF and held there, not up to full: at full opacity there is
    # nothing to see through and the two are the same picture. The whole
    # difference lives in the transparency, so the shot ramps into it and
    # stays. `fadeTo` rather than `fadeIn`, which would go all the way.
    pair.apply(*fadeTo(pair, src=0, dst=128, duration=1.2))
    twin.apply(*fadeTo(twin, src=0, dst=128, duration=1.2))
    wait(2.5)
    pair.apply(*fadeTo(pair, src=128, dst=0, duration=0.8))
    twin.apply(*fadeTo(twin, src=128, dst=0, duration=0.8))
    wait(0.5)

cut(opening, badge)


# ── 3. A path walked at one speed, turned the way it goes ────────────────────
timestamp("along a path")

with shot() as travelling:
    road = Curve(
        [(-6, -1.6), (-3, 1.6), (0, -1.6), (3, 1.6), (6, -1.6)],
        strokeColor=rgba(120, 120, 140),
    )
    runner = RightTriangle(width=0.7, height=0.5, fillColor=BLUE_C, strokeColor=WHITE)
    runner.moveAlong(road, duration=2.4, face=True)
    wait(3)

cut(badge, travelling)


# ── 4. Data, with the number riding its bar ──────────────────────────────────
timestamp("the numbers", color=BLUE_A)

with shot() as figures:
    board = Leaderboard(
        {"Ada": 12, "Grace": 31, "Alan": 22, "Katherine": 27},
        height=3.2,
        color=GREEN_A,
    )
    board.position(0, -0.2)
    board.grow(duration=1.0)
    wait(3)

cut(travelling, figures)


# ── 5. And the camera moves over all of it ───────────────────────────────────
timestamp("the camera")

camera.over(duration=1.5).zoom = 1.6
camera.moveTo(x=1.5, y=0.4, duration=1.5)
wait(2)
camera.over(duration=1.0).zoom = 1
camera.moveTo(x=0, y=0, duration=1.0)
wait(1.5)


def _music(path: str = "test/tour_music.wav", seconds: float = 8.0) -> str:
    """A slow two-chord loop, generated once. Music enough to hear it duck."""
    import math
    import os
    import wave

    if os.path.exists(path):
        return path
    rate = 22050
    chords = [(220.0, 277.2, 329.6), (196.0, 246.9, 293.7)]
    frames = bytearray()
    for i in range(int(rate * seconds)):
        t = i / rate
        chord = chords[int(t // 2) % 2]
        beat = 0.55 + 0.45 * abs(math.sin(math.pi * t * 2))
        value = sum(math.sin(2 * math.pi * f * t) for f in chord) / len(chord) * beat * 0.5
        frames += int(value * 32767).to_bytes(2, "little", signed=True)
    with wave.open(path, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(bytes(frames))
    return path


# ── 6. The sound: music that ducks under the voice ───────────────────────────
timestamp("the sound")

with shot() as spoken:
    # Left exactly at the origin on purpose: a word nobody moved used to draw
    # its letters on one spot.
    word = Text(text="videocode", fontSize=TITLE, fillColor=WHITE)
    word.apply(stagger(popIn(), every=0.08))

    note = Text(text="the music ducks under the voice", fontSize=LABEL, fillColor=BLUE_C)
    note.nextTo(word, DOWN, gap=0.5)
    note.opacity(0)
    note.fadeIn(start=0.9, duration=0.4)

    # Eight seconds of music, so there is something to hear before the voice
    # and after it. The repository has no such file, and a sound is a number
    # of samples: written here, once, beside the two short takes.
    music = Sound(_music(), volume=0.6)
    voice = Sound("test/test_speech.wav", start=2.5)
    music.duck(under=voice, to=0.12, fade=0.3)
    wait(8.5)

cut(figures, spoken)
