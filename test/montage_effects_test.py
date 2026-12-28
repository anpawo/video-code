#!/usr/bin/env python3

"""
Assertion-based tests for the montage effects pack:
- camera moves (punchIn / zoomTo / snapZoom / travelling) and their framing maths
- impact — punch + damped rumble that lands exactly where it started
- whipPan — position throw with a blur that peaks mid-move
- spotlightOn / zoneFocus — the frame-UV spotlight shader binding
- desaturate / glitchBurst / vignetteBeat / scope
- retime — the speedRamp builders that are NOT effects, and decimate (60 -> 30 fps cuts)
- containSize, reframe, probeVideo — the footage helpers a reel starts from
Run directly: `python3 test/montage_effects_test.py`
"""

import inspect
import subprocess
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, ".")
sys.path.insert(0, "test")
from helpers import check, needsTool, section, summary

from videocode import *
from videocode.template.effect.framing import containSize, framePosition, mediaBox
from videocode.template.effect.ramp import HOLD_NONE, dipAndReturn, holdAfter
from videocode.template.effect.other.camera import punchIn, reframe, snapZoom, travelling, zoomTo
from videocode.template.effect.other.desaturate import desaturate
from videocode.template.effect.other.glitchBurst import glitchBurst
from videocode.template.effect.other.impact import impact
from videocode.template.effect.other.retime import decimate, fastForward, freezeFrame, rewind, slowMotion, speedRamp
from videocode.template.effect.other.scope import scope, unscope
from videocode.template.effect.other.spotlightOn import spotlightOn, zoneFocus
from videocode.template.effect.other.vignetteIn import vignetteBeat, vignetteIn
from videocode.template.effect.other.whipPan import whipPan
from videocode.utils.probe import probeVideo


def framesWith(index: int, key: str) -> dict[int, dict]:
    return {f: entry[key] for f, entry in Context.stack[index].items() if f != -1 and key in entry}


def last(frames: dict[int, dict]) -> dict:
    return frames[max(frames)]["args"]


# ---------------------------------------------------------------------------
section("framing — fractions of the media's own box")

box = Rectangle(width=4, height=2).position(0.0, 0.0)
mb = mediaBox(box)
check("mediaBox reads the vertices", (mb.x, mb.y) == (4.0, 2.0))
centre = framePosition(box, 0.5, 0.5, 1.0)
check("centre maps to the frame centre", abs(centre.x) < 1e-9 and abs(centre.y) < 1e-9)
# Top-left of the media has to travel DOWN-RIGHT to reach the centre of the
# frame: +x, -y. Getting that sign wrong is the classic framing bug.
tl = framePosition(box, 0.0, 0.0, 1.0)
check("top-left frames to (+2, -1)", abs(tl.x - 2.0) < 1e-9 and abs(tl.y + 1.0) < 1e-9)
tl2 = framePosition(box, 0.0, 0.0, 2.0)
check("zoom scales the offset", abs(tl2.x - 4.0) < 1e-9 and abs(tl2.y + 2.0) < 1e-9)

# A shape's `width` is what is DRAWN, already times its scale: a box read from
# it counted the scale twice, and every move on a shape not at scale 1 — the
# second of two chained moves — missed its point by that factor.
scaled = Rectangle(width=4, height=2).position(0.0, 0.0).scale(2)
sb = mediaBox(scaled)
check("mediaBox is the geometry, whatever the scale", (sb.x, sb.y) == (4.0, 2.0))
tls = framePosition(scaled, 0.0, 0.0, 1.0)
check("a scaled shape counts its scale once", abs(tls.x - 4.0) < 1e-9 and abs(tls.y + 2.0) < 1e-9)

sized = mediaBox(SimpleNamespace(width=3, height=2))
check("without vertices, mediaBox reads width and height", (sized.x, sized.y) == (3.0, 2.0))
for partial in (SimpleNamespace(), SimpleNamespace(width=3), SimpleNamespace(height=2)):
    whole = mediaBox(partial)
    check(f"with only {vars(partial) or 'no size'}, mediaBox is the frame", (whole.x, whole.y) == (WORLD_WIDTH, WORLD_HEIGHT))

cornered = mediaBox(SimpleNamespace(vertices=[(1, 1), (4, 1), (4, 3), (1, 3)]))
check("mediaBox measures vertices that do not start at zero", (cornered.x, cornered.y) == (3.0, 2.0))
small = mediaBox(SimpleNamespace(vertices=[(0, 0), (0.5, 0), (0.5, 0.25), (0, 0.25)]))
check("mediaBox measures a box smaller than one unit", (small.x, small.y) == (0.5, 0.25))
for flat in ([(0, 0), (4, 0)], [(0, 0), (0, 4)]):
    whole = mediaBox(SimpleNamespace(vertices=flat))
    check(f"a line {flat} has no box: mediaBox is the frame", (whole.x, whole.y) == (WORLD_WIDTH, WORLD_HEIGHT))

# ---------------------------------------------------------------------------
section("defaults — what a bare call does")

DEFAULTS = {
    punchIn: {"zoom": 1.18, "start": 0, "duration": 4.0},
    zoomTo: {"x": 0.5, "y": 0.5, "zoom": 2.0, "start": 0, "duration": 1.2},
    snapZoom: {"x": 0.5, "y": 0.5, "zoom": 2.2, "hold": 0.8, "start": 0, "attack": 0.1, "release": 0.3},
    travelling: {"fromX": 0.5, "fromY": 0.5, "toX": 0.5, "toY": 0.5, "zoom": 1.6, "start": 0, "duration": 3.0},
    impact: {"zoom": 1.16, "amplitude": 0.09, "frequency": 20, "start": 0, "duration": 0.7},
    whipPan: {"toX": 0.5, "toY": 0.5, "zoom": 1.0, "blur": 9, "start": 0, "duration": 0.4},
    spotlightOn: {"x": 0.5, "y": 0.5, "radius": 0.16, "softness": 0.09, "darkness": 0.72, "start": 0, "duration": 2.0, "fade": 0.35},
    zoneFocus: {"x": 0.5, "y": 0.5, "width": 0.3, "height": 0.3, "corner": 0.25, "softness": 0.03, "darkness": 0.68,
                "start": 0, "duration": 2.0, "fade": 0.3},
    desaturate: {"amount": 1.0, "start": 0, "duration": 2.0, "fade": 0.4},
    glitchBurst: {"amount": 4.0, "slices": 16, "seed": 7, "blocks": 0, "start": 0, "duration": 0.4},
    vignetteIn: {"intensity": 0.55, "radius": 42, "smoothness": 60, "start": 0, "duration": 1.2, "hold": 0},
    vignetteBeat: {"intensity": 0.6, "radius": 42, "smoothness": 60, "start": 0, "duration": 1.6},
    scope: {"ratio": 2.39, "start": 0, "duration": 0.7, "hold": 0},
    unscope: {"ratio": 2.39, "start": 0, "duration": 0.7, "hold": 0},
    dipAndReturn: {"start": 0, "duration": 2.0, "fade": 0.4},
    rewind: {"rate": -2.0},
}
for function, expectedDefaults in DEFAULTS.items():
    numbers = {name: p.default for name, p in inspect.signature(function).parameters.items() if isinstance(p.default, (int, float))}
    check(f"{function.__name__}'s defaults", numbers == expectedDefaults)

def track(effect) -> dict[tuple[int, str], dict]:
    shape = Rectangle(width=4, height=2)
    shape.apply(effect)
    return {(f, key): {k: v for k, v in e["args"].items() if k != "start"}
            for f, entry in Context.stack[shape.meta.index].items() if f != -1
            for key, e in entry.items() if isinstance(e, dict) and "args" in e}

# ---------------------------------------------------------------------------
section("punchIn — scale only, position untouched")

p = Rectangle(width=2, height=1).position(1.0, 1.0)
before = set(framesWith(p.meta.index, "Position"))
p.apply(punchIn(zoom=1.5, duration=1.0))
scales = framesWith(p.meta.index, "Scale")
check("punchIn reaches 1.5x", abs(last(scales)["x"] - 1.5) < 1e-6)
# The `.position(1, 1)` above already wrote frame 0; what matters is that the
# effect adds nothing of its own, so a concurrent move survives it.
check("punchIn claims no position of its own", set(framesWith(p.meta.index, "Position")) == before)

# ---------------------------------------------------------------------------
section("zoomTo — the target point lands at the frame centre")

z = Rectangle(width=4, height=2).position(0.0, 0.0)
z.apply(zoomTo(x=0.25, y=0.75, zoom=2.0, duration=1.0))
scales, pos = framesWith(z.meta.index, "Scale"), framesWith(z.meta.index, "Position")
check("zoomTo reaches 2x", abs(last(scales)["x"] - 2.0) < 1e-6)
# (0.25, 0.75) is one quarter left and one quarter down: at 2x that is
# (+2, +1) of correction.
check("zoomTo frames the point", abs(last(pos)["x"] - 2.0) < 1e-6 and abs(last(pos)["y"] - 1.0) < 1e-6)
check("zoom and pan share frames", set(scales) == set(pos))

# ---------------------------------------------------------------------------
section("snapZoom — returns exactly to the original framing")

s = Rectangle(width=4, height=2).position(0.0, 0.0)
s.apply(snapZoom(x=0.2, y=0.2, zoom=3.0, hold=0.5, attack=0.1, release=0.3))
scales, pos = framesWith(s.meta.index, "Scale"), framesWith(s.meta.index, "Position")
check("snapZoom peaks at 3x", abs(max(e["args"]["x"] for e in scales.values()) - 3.0) < 1e-6)
check("snapZoom lands after attack + hold + release", max(scales) == round(0.6 * FRAMERATE) + int(0.3 * FRAMERATE) - 1)
check("snapZoom ends back at 1x", abs(last(scales)["x"] - 1.0) < 1e-6)
check("snapZoom ends back at origin", abs(last(pos)["x"]) < 1e-6 and abs(last(pos)["y"]) < 1e-6)

# ---------------------------------------------------------------------------
section("travelling — fixed zoom, moving frame")

t = Rectangle(width=4, height=2).position(0.0, 0.0)
t.apply(travelling(fromX=0.0, fromY=0.5, toX=1.0, toY=0.5, zoom=2.0, duration=1.0))
scales, pos = framesWith(t.meta.index, "Scale"), framesWith(t.meta.index, "Position")
check("travelling sets the zoom once", len(scales) == 1 and abs(last(scales)["x"] - 2.0) < 1e-6)
xs = [e["args"]["x"] for _, e in sorted(pos.items())]
check("travelling pans left edge -> right edge", abs(xs[0] - 4.0) < 1e-6 and abs(xs[-1] + 4.0) < 1e-6)
check("travelling holds y", all(abs(e["args"]["y"]) < 1e-9 for e in pos.values()))

# ---------------------------------------------------------------------------
section("impact — punch + rumble, back to zero")

i = Rectangle(width=2, height=1).position(0.5, -0.5)
i.apply(impact(zoom=1.4, amplitude=0.2, duration=0.8))
scales, pos = framesWith(i.meta.index, "Scale"), framesWith(i.meta.index, "Position")
check("impact peaks above 1.4x", max(e["args"]["x"] for e in scales.values()) >= 1.4 - 1e-6)
check("impact ends at 1x", abs(last(scales)["x"] - 1.0) < 1e-6)
check("impact ends at its origin", abs(last(pos)["x"] - 0.5) < 1e-6 and abs(last(pos)["y"] + 0.5) < 1e-6)
check("impact in place never strays past its amplitude", max(abs(e["args"]["x"] - 0.5) for e in pos.values()) <= 0.2 + 1e-6)
check("impact actually rumbles", max(abs(e["args"]["x"] - 0.5) for e in pos.values()) > 0.05)

# The rumble frame by frame: the properties above hold for many wrong sines.
def poses(effect) -> dict[int, tuple[float, float]]:
    return {f: (round(args["x"], 4), round(args["y"], 4)) for (f, key), args in track(effect).items() if key == "Position"}

inPlace = poses(impact())
pins = list(impact(duration=0.7)(Rectangle(width=4, height=2)))[-2:]
check("impact pins its framing when it ends, not before", [pin.start for pin in pins] == [0.7, 0.7])
check("impact in place rumbles around the origin, then dies out",
      {f: inPlace[f] for f in (0, 1, 3, 6, 10, 20)}
      == {0: (0.0, 0.054), 1: (0.015, 0.0532), 3: (0.0434, 0.0473), 6: (-0.0777, -0.0065), 10: (-0.0308, -0.0153), 20: (0.0, 0.0)})
aimed = poses(impact(x=0.25, y=0.75, zoom=1.4))
check("impact aimed at a point travels there and back",
      {f: aimed[f] for f in (0, 1, 3, 5, 6, 10, 20)}
      == {0: (0.0, 0.054), 1: (0.4817, 0.2866), 3: (1.4434, 0.7473), 5: (1.4, 0.754), 6: (1.229, 0.6469),
          10: (0.9025, 0.4514), 20: (0.0, 0.0)})
check("impact with only x or only y punches in place", poses(impact(x=0.25)) == inPlace == poses(impact(y=0.75)))
check("the shortest impact is two frames up, two frames down", poses(impact(duration=0.1)) 
      == {0: (0.0, 0.054), 1: (0.0779, -0.027), 2: (0.0, 0.054), 3: (0.0, 0.0)})

tiny = {f: args["x"] for (f, key), args in track(impact(duration=0.1)).items() if key == "Scale"}
check("the shortest impact comes back down on its last frame only", [f for f, x in tiny.items() if x == 1.0 and f > 1] == [3])
check("an impact shorter than its four frames still ends at its origin", poses(impact(duration=0.05))[3] == (0.0, 0.0))

# ---------------------------------------------------------------------------
section("whipPan — blur peaks mid-throw, gone at the ends")

w = Rectangle(width=4, height=2).position(0.0, 0.0)
w.apply(whipPan(toX=1.0, toY=0.5, blur=12, duration=0.6))
blurs = framesWith(w.meta.index, "Blur")
amounts = [e["args"]["strength"] for _, e in sorted(blurs.items())]
check("whipPan blurs", len(amounts) > 0)
check("whipPan blur peaks in the middle", amounts[len(amounts) // 2] == max(amounts))
check("whipPan blur peak <= requested", max(amounts) <= 12 + 1e-6)
check("whipPan ends sharp", max(framesWith(w.meta.index, "Position")) > max(blurs))
check("whipPan leaves the scale alone by default", not framesWith(w.meta.index, "Scale"))
wz = Rectangle(width=4, height=2).position(0.0, 0.0)
wz.apply(whipPan(toX=1.0, toY=0.5, zoom=1.5, duration=0.6))
check("whipPan poses the zoom asked for", last(framesWith(wz.meta.index, "Scale"))["x"] == 1.5)

def blursOf(**options) -> dict[int, float]:
    return {f: round(args["strength"], 4) for (f, key), args in track(whipPan(toX=1.0, **options)).items() if key == "Blur"}

check("whipPan's blur is a triangle over the throw", blursOf() == {
    1: 1.6364, 2: 3.2727, 3: 4.9091, 4: 6.5455, 5: 8.1818, 6: 8.1818, 7: 6.5455, 8: 4.9091, 9: 3.2727, 10: 1.6364,
})
check("whipPan keeps a blur of half a pixel and drops the rest", blursOf(blur=1) == {3: 0.5455, 4: 0.7273, 5: 0.9091, 6: 0.9091, 7: 0.7273, 8: 0.5455})
check("a two-frame whipPan is sharp on both", blursOf(duration=0.07) == {})
check("whipPan(zoom=2) zooms", any(key == "Scale" for _, key in track(whipPan(zoom=2))))

# ---------------------------------------------------------------------------
section("spotlight — frame-UV pool of light")

sp = spotlight(x=0.25, y=0.75, width=0.4, height=0.2, corner=0.5, softness=0.02, darkness=0.9)
check("spotlight centre", sp.centerX == 0.25 and sp.centerY == 0.75)
check("spotlight stores half extents", sp.halfWidth == 0.2 and sp.halfHeight == 0.1)
check("spotlight corner/softness/darkness", sp.corner == 0.5 and sp.softness == 0.02 and sp.darkness == 0.9)
check("spotlight's defaults are a centred round pool", vars(spotlight()) == {
    "centerX": 0.5, "centerY": 0.5, "corner": 1.0, "darkness": 0.7, "halfHeight": 0.15, "halfWidth": 0.15, "softness": 0.06,
})
# The GLSL reads p[] alphabetically by attribute name. Pin that order here:
# renaming an attribute silently reshuffles the push constants.
check(
    "spotlight attribute order is the documented one",
    sorted(vars(sp)) == ["centerX", "centerY", "corner", "darkness", "halfHeight", "halfWidth", "softness"],
)

sl = Rectangle(width=2, height=1)
sl.apply(spotlightOn(x=0.4, y=0.6, radius=0.2, duration=1.0, fade=0.3))
spots = framesWith(sl.meta.index, "Spotlight")
darks = [e["args"]["darkness"] for _, e in sorted(spots.items())]
check("spotlightOn fades in and back out", darks[0] < darks[len(darks) // 2] and darks[-1] < darks[len(darks) // 2])
check("spotlightOn keeps the pool round", abs(spots[max(spots)]["args"]["halfWidth"] * SCREEN_WIDTH
                                              - spots[max(spots)]["args"]["halfHeight"] * SCREEN_HEIGHT) < 1e-6)

check("spotlightOn is a round pool, not a rectangle", spots[max(spots)]["args"]["corner"] == 1.0)

zf = Rectangle(width=2, height=1)
zf.apply(zoneFocus(x=0.5, y=0.5, width=0.6, height=0.4, corner=0.0, duration=1.0))
zones = framesWith(zf.meta.index, "Spotlight")
check("zoneFocus keeps its rectangle", abs(zones[max(zones)]["args"]["halfWidth"] - 0.3) < 1e-6)

# ---------------------------------------------------------------------------
section("desaturate / glitchBurst / vignette / scope")

d = Rectangle(width=1, height=1)
d.apply(desaturate(amount=1.0, duration=1.2, fade=0.3))
grays = [e["args"]["strength"] for _, e in sorted(framesWith(d.meta.index, "Grayscale").items())]
check("desaturate rises then falls", grays[len(grays) // 2] > grays[0] and grays[len(grays) // 2] > grays[-1])

# The hold, not only the two ramps. A fragment shader only applies to the
# frame it is posed on: while the hold was emitted once, the frames in the
# middle got none and the effect vanished between its entrance and its exit —
# visible on screen, invisible to the assertions above, which only looked at
# the start, the middle and the end of the LIST.
dh = Rectangle(width=1, height=1)
dh.apply(desaturate(amount=1.0, duration=1.2, fade=0.3))
held = sorted(framesWith(dh.meta.index, "Grayscale"))
check("desaturate has no gap", held == list(range(min(held), max(held) + 1)))

sh = Rectangle(width=1, height=1)
sh.apply(spotlightOn(x=0.5, y=0.5, radius=0.2, duration=1.2, fade=0.3))
lit = sorted(framesWith(sh.meta.index, "Spotlight"))
check("spotlightOn has no gap", lit == list(range(min(lit), max(lit) + 1)))
check("spotlightOn covers its whole duration", len(lit) >= round(1.2 * FRAMERATE) - 1)

# ... and the gap does not only come from a hold emitted once. A `fade` that
# is not a whole number of frames put the hold half a frame off, and `round()`
# (half to even) sent the emissions to 10, 12, 12, 14, 14...: two shaders on
# one frame, NONE on the next. spotlightOn's default, fade=0.35, is exactly
# 10.5 frames at 30 fps — the assertions above passed because they forced
# fade=0.3. So: the DEFAULT values, and a sweep of awkward fades.
sd = Rectangle(width=1, height=1)
sd.apply(spotlightOn(x=0.5, y=0.5))
byDefault = sorted(framesWith(sd.meta.index, "Spotlight"))
check("spotlightOn has no gap with its defaults",
      byDefault == list(range(min(byDefault), max(byDefault) + 1)))

for awkward in (0.35, 0.25, 0.17, 0.05, 0.383):
    r = Rectangle(width=1, height=1)
    r.apply(spotlightOn(x=0.5, y=0.5, duration=2.0, fade=awkward))
    posed = sorted(framesWith(r.meta.index, "Spotlight"))
    check(f"a {awkward}s fade stays on the frame grid",
          posed == list(range(min(posed), max(posed) + 1)))

# A frame must not get TWO shaders either: that is the other half of the same
# offset, and it wastes a render pass.
doubled = [t for _, t in dipAndReturn(peak=1.0, duration=2.0, fade=0.35)]
poses = [round(t * FRAMERATE) for t in doubled]
check("dipAndReturn poses one shader per frame, and only one",
      len(poses) == len(set(poses)) and poses == list(range(poses[0], poses[0] + len(poses))))
check("dipAndReturn lasts exactly its duration", len(poses) == round(2.0 * FRAMERATE))
check("dipAndReturn starts on the frame asked", poses[0] == 0)

straight = [(round(v, 3), round(t * FRAMERATE)) for v, t in dipAndReturn(peak=1, duration=0.4, fade=1)]
check("a fade past half the duration is a straight dip, no plateau", straight == list(zip(
    (0.0, 0.308, 0.571, 0.785, 0.938, 1.0, 1.0, 0.938, 0.785, 0.571, 0.308, 0.0), range(12))))
check("no fade still takes one frame at each end", [v for v, _ in dipAndReturn(peak=1, duration=0.1, fade=0)] == [1.0, 1.0, 0.0])

g = Rectangle(width=1, height=1)
g.apply(glitchBurst(amount=6, slices=16, seed=7, blocks=30, duration=0.6))
glitches = framesWith(g.meta.index, "Glitch")
check("glitchBurst emits ONE glitch window", len({e["args"]["seed"] for e in glitches.values()}) == 1)
check("glitchBurst keeps its seed", glitches[min(glitches)]["args"]["seed"] == 7)
check("glitchBurst blocks up first", len(framesWith(g.meta.index, "Pixelate")) > 0)

blocky = {f: round(e["args"]["size"], 4) for f, e in framesWith(g.meta.index, "Pixelate").items()}
check("glitchBurst's blocks shrink over the first third", blocky == {0: 30.0, 1: 27.2895, 2: 20.8547, 3: 11.966})
check("glitchBurst poses blocks down to 1.5 px", [f for f, key in track(glitchBurst(blocks=2, duration=0.3)) if key == "Pixelate"] == [0])

v = Rectangle(width=1, height=1)
v.apply(vignetteBeat(intensity=0.8, duration=1.0))
vs = [e["args"]["intensity"] for _, e in sorted(framesWith(v.meta.index, "Vignette").items())]
check("vignetteBeat opens back up", abs(vs[0]) < 1e-6 and abs(vs[-1]) < 1e-6 and max(vs) > 0.7)

vi = Rectangle(width=1, height=1)
vi.apply(vignetteIn(intensity=0.5, duration=1.0))
check("vignetteIn starts from nothing", min(framesWith(vi.meta.index, "Vignette").items())[1]["args"]["intensity"] == 0)
check("vignetteIn persists at full intensity",
      abs([e["args"]["intensity"] for _, e in sorted(framesWith(vi.meta.index, "Vignette").items())][-1] - 0.5) < 1e-6)

sc = Rectangle(width=1, height=1)
sc.apply(scope(ratio=2.39, duration=0.5))
bars = [e["args"]["top"] for _, e in sorted(framesWith(sc.meta.index, "Crop").items())]
expected = max(0.0, (1.0 - (SCREEN_WIDTH / 2.39) / SCREEN_HEIGHT) / 2) * 100
check("scope closes to the 2.39:1 bar height", abs(bars[-1] - expected) < 1e-6)
check("scope starts from nothing", abs(bars[0]) < 1e-6)

us = Rectangle(width=1, height=1)
us.apply(unscope(ratio=2.39, duration=0.5))
openBars = [e["args"]["top"] for _, e in sorted(framesWith(us.meta.index, "Crop").items())]
check("unscope opens back to zero", abs(openBars[-1]) < 1e-6 and abs(openBars[0] - expected) < 1e-6)

# A ratio narrower than the frame closes from the SIDES, as `letterbox` does.
# The bars used to clamp to zero there, so `scope(ratio=1)` did nothing.
side = (1.0 - SCREEN_HEIGHT / SCREEN_WIDTH) / 2 * 100
sq = Rectangle(width=1, height=1)
sq.apply(scope(ratio=1, duration=0.5))
square = last(framesWith(sq.meta.index, "Crop"))
check("scope(ratio=1) closes from the left and the right",
      abs(square["left"] - side) < 1e-6 and abs(square["right"] - side) < 1e-6)
check("scope(ratio=1) leaves top and bottom alone", square["top"] == 0 and square["bottom"] == 0)
check("a wide ratio leaves the sides alone", last(framesWith(sc.meta.index, "Crop"))["left"] == 0)

uq = Rectangle(width=1, height=1)
uq.apply(unscope(ratio=1, duration=0.5))
openSides = [e["args"]["left"] for _, e in sorted(framesWith(uq.meta.index, "Crop").items())]
check("unscope(ratio=1) opens the sides back", abs(openSides[0] - side) < 1e-6 and abs(openSides[-1]) < 1e-6)

check("a ratio of zero draws no bars", all(args[side] == 0 for args in track(scope(ratio=0)).values() for side in ("top", "bottom", "left", "right")))

# A "look" has to HOLD after its move. A shader posed on a frame with the
# default one-frame duration stops applying on the next one: the bars sprang
# back open the second the move ended. In the reel, the 0.2 s between the end
# of `scope` and the start of `unscope` let the full image come back, then the
# bars slammed shut again — a clearly visible flicker. The assertions before
# could not see it: they only looked at the VALUES emitted, never at how long
# they last.
sh = Rectangle(width=1, height=1)
sh.apply(scope(ratio=2.39, duration=0.6, hold=1.5))
posed = {f: e["args"] for f, e in sorted(framesWith(sh.meta.index, "Crop").items())}
landing = max(posed)
check("scope holds its bars after the move", posed[landing]["duration"] > 1)
check("scope lands on the frame right after the animation",
      landing == int(0.6 * FRAMERATE) and sorted(posed) == list(range(0, landing + 1)))
check("scope holds at the right value", abs(posed[landing]["top"] - expected) < 1e-6)

uh = Rectangle(width=1, height=1)
uh.apply(unscope(ratio=2.39, duration=0.6, hold=1.5))
openPosed = {f: e["args"] for f, e in sorted(framesWith(uh.meta.index, "Crop").items())}
check("unscope holds the frame open", openPosed[max(openPosed)]["duration"] > 1
      and abs(openPosed[max(openPosed)]["top"]) < 1e-6)

vh = Rectangle(width=1, height=1)
vh.apply(vignetteIn(intensity=0.5, duration=0.6, hold=1.5))
vPosed = {f: e["args"] for f, e in sorted(framesWith(vh.meta.index, "Vignette").items())}
check("vignetteIn holds when asked to",
      vPosed[max(vPosed)]["duration"] > 1 and abs(vPosed[max(vPosed)]["intensity"] - 0.5) < 1e-6)

# And the hold costs film length: `apply` grows the film to cover the end of
# every shader. A hold "forever" would render a film that long — measured: a
# one-hour hold turned a 33.8 s reel into 217980 frames. Hence the default of
# zero.
hf = Rectangle(width=1, height=1)
before = Context.lastEverAffectedFrame
hf.apply(scope(ratio=2.39, duration=0.6, hold=4))
check("the hold lengthens the film by exactly what was asked",
      Context.lastEverAffectedFrame == int(0.6 * FRAMERATE) + round(4 * FRAMERATE))


nh = Rectangle(width=1, height=1)
nh.apply(scope(ratio=2.39, duration=0.6))
check("by default, no hold: the film is not lengthened behind the author's back",
      all(e["args"]["duration"] == 1 for e in framesWith(nh.meta.index, "Crop").values()))

# ---------------------------------------------------------------------------
section("holdAfter — one shader, on the frame after the move")

kept = list(holdAfter(crop(top=5, bottom=5), 1.0, 0.6, 1.5))
check("holdAfter poses ONE shader", len(kept) == 1)
check("holdAfter lands on the frame right after the animation",
      round(kept[0].start * FRAMERATE) == FRAMERATE + int(0.6 * FRAMERATE))
check("holdAfter keeps it for the hold asked", kept[0].duration == 1.5)
# 0.05 s is 1.5 frames: the move emits ONE frame, so the hold belongs on frame
# 1. Anchored in seconds it would round to frame 2 and leave a frame bare.
check("holdAfter counts the landing in frames, not seconds",
      round(next(holdAfter(crop(), 0, 0.05, 1)).start * FRAMERATE) == 1)
check("no hold, no shader", list(holdAfter(crop(), 0, 0.6, HOLD_NONE)) == [])

# ---------------------------------------------------------------------------
section("retime — speedRamp builders, in seconds")

def refuses(call, why: str) -> bool:
    try:
        call()
    except ValueError as error:
        return why in str(error)
    return False

check("speedRamp turns seconds into playback frames", speedRamp(at=1, duration=2, rate=0.5) == (FRAMERATE, 3 * FRAMERATE, 0.5))
check("speedRamp rounds to the nearest frame", speedRamp(at=0.51, duration=0.98, rate=2)[:2] == (round(0.51 * FRAMERATE), round(1.49 * FRAMERATE)))
check("a window shorter than a frame still spans one", speedRamp(at=1, duration=0.001, rate=1)[:2] == (FRAMERATE, FRAMERATE + 1))
check("a zero or negative duration is refused",
      refuses(lambda: speedRamp(at=1, duration=0, rate=1), "must be positive")
      and refuses(lambda: slowMotion(at=1, duration=-2), "must be positive"))
check("slowMotion slows", slowMotion(at=1, duration=2, rate=0.4) == (FRAMERATE, 3 * FRAMERATE, 0.4))
check("fastForward speeds up", fastForward(at=0, duration=1, rate=4)[2] == 4.0)
check("freezeFrame holds", freezeFrame(at=2, duration=1)[2] == 0.0)
check("rewind goes backwards", rewind(at=2, duration=1)[2] < 0)
check("the builders are speedRamp with a rate of their own",
      slowMotion(at=1, duration=2) == speedRamp(at=1, duration=2, rate=0.4)
      and fastForward(at=1, duration=2) == speedRamp(at=1, duration=2, rate=4))

# A Video accepts them as-is — that is the whole contract.
ramps = [slowMotion(at=0, duration=1), fastForward(at=2, duration=1), freezeFrame(at=4, duration=1)]
check("Video accepts the builders' output", all(isinstance(r, tuple) and len(r) == 3 for r in ramps))

# ---------------------------------------------------------------------------
section("decimate — one source frame out of `ratio`")

def keptFrames(first: int, frames: int, ratio: float) -> list[int]:
    cuts = decimate(first, frames, ratio)
    end = first + round((frames - 1) * ratio) + 1
    return [f for f in range(first, end) if not any(a <= f < b for a, b in cuts)]

check("a 60 fps source keeps every other frame", keptFrames(100, 10, 2.0) == list(range(100, 120, 2)))
check("as many frames kept as scene frames asked", len(keptFrames(0, 90, 2.0)) == 90)
check("ratio 1 cuts nothing", decimate(5, 20, 1.0) == [])
check("a fractional ratio still keeps one per scene frame", len(keptFrames(0, 50, 2.5)) == 50)
check("a source slower than the scene is refused, not cut short", refuses(lambda: decimate(0, 30, 24 / 30), "24 source frames for the 30 asked"))
check("a 29.97 fps source passes while no frame is missing", decimate(0, 90, 0.999) == [])
check("cuts are ordered and never overlap",
      all(a < b for a, b in decimate(0, 40, 2.0)) and decimate(0, 40, 2.0) == sorted(decimate(0, 40, 2.0)))

# ---------------------------------------------------------------------------
section("containSize — fits the frame, never stretched")

wide = containSize(WORLD_WIDTH * 2, WORLD_HEIGHT)
check("a source wider than the frame is limited by width", abs(wide.x - WORLD_WIDTH) < 1e-6)
tall = containSize(1322, 1526)
check("a tall source is limited by height", abs(tall.y - WORLD_HEIGHT) < 1e-6 and tall.x < WORLD_WIDTH)
check("aspect ratio preserved", abs(tall.x / tall.y - 1322 / 1526) < 1e-6)

# ---------------------------------------------------------------------------
section("reframe — position (0, 0), scale (1, 1)")

rf = Rectangle(width=1, height=1)
rf.apply(zoomTo(x=0.2, y=0.8, zoom=2.0, duration=0.5))
rf.apply(reframe(), at=1)
check("reframe poses position (0, 0)", last(framesWith(rf.meta.index, "Position")) == {"x": 0, "y": 0} or
      tuple(last(framesWith(rf.meta.index, "Position")).values())[:2] == (0, 0))
check("reframe lands on the frame it is applied at",
      max(framesWith(rf.meta.index, "Position")) == max(framesWith(rf.meta.index, "Scale")) == FRAMERATE)
check("reframe poses scale (1, 1)", tuple(last(framesWith(rf.meta.index, "Scale")).values())[:2] == (1, 1))

# ---------------------------------------------------------------------------
section("probeVideo — size and average frame rate")

if needsTool("ffmpeg", "probeVideo reads a real clip") and needsTool("ffprobe", "probeVideo reads a real clip"):
    with tempfile.TemporaryDirectory() as tmp:
        clipPath = f"{tmp}/probe.mp4"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=64x48:r=25:d=1", "-pix_fmt", "yuv420p", clipPath],
            check=True,
        )
        check("probeVideo reads width, height and fps", probeVideo(clipPath) == (64.0, 48.0, 25.0))
        soundPath = f"{tmp}/sound.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=d=0.2", soundPath], check=True)
        noRate = subprocess.CompletedProcess([], 0, stdout="64,48,0/0\n")
        with patch("videocode.utils.probe.subprocess.run", return_value=noRate):
            check("probeVideo refuses a stream with no frame rate", refuses(lambda: probeVideo("still.mp4"), "no frame rate"))
        for answer, fps in (("64,48,25\n", 25.0), ("64,48,30000/1001,extra\n", 30000 / 1001)):
            with patch("videocode.utils.probe.subprocess.run", return_value=subprocess.CompletedProcess([], 0, stdout=answer)):
                check(f"probeVideo reads {answer.strip()}", probeVideo("clip.mp4") == (64.0, 48.0, fps))
        try:
            probeVideo(f"{tmp}/missing.mp4")
            missing = "read"
        except subprocess.CalledProcessError:
            missing = "refused by ffprobe"
        check("probeVideo passes on ffprobe's refusal", missing == "refused by ffprobe")
        check("probeVideo refuses a file with no video stream", refuses(lambda: probeVideo(soundPath), "no video stream"))

# ---------------------------------------------------------------------------
section("start — moves the whole effect, changes nothing else")

# Last: these run past the film length the hold check above measures.
STARTABLE = (
    (punchIn, {}), (zoomTo, {"x": 0.2}), (snapZoom, {"x": 0.2}), (travelling, {"fromX": 0.2}), (impact, {}), (whipPan, {"toX": 0.8}),
    (spotlightOn, {}), (zoneFocus, {}), (desaturate, {}), (glitchBurst, {"blocks": 30, "duration": 0.6}),
    (vignetteIn, {"hold": 1}), (vignetteBeat, {}), (scope, {"hold": 1}), (unscope, {"hold": 1}),
)
for function, options in STARTABLE:
    atZero, atOne = track(function(**options)), track(function(**options, start=1))
    check(f"{function.__name__}(start=1) is the same effect one second later",
          len(atZero) > 0 and atOne == {(f + FRAMERATE, key): args for (f, key), args in atZero.items()})

# ---------------------------------------------------------------------------
summary()
