#!/usr/bin/env python3

"""
`--for` and a helper module written beside the scene (#467).

`--for youtube,tiktok,square` runs the scene once per shape in ONE process:
`applyScreenSize` calls `setScreen` before each run. `setScreen` rebinds the
world box in every `videocode` module, and the scene itself gets a fresh scope
per run. A helper the scene imports from its own folder (`from card import
card`) is neither: Python imported it once, during the first shape, and kept
it. So the helper saw the first shape's `WORLD_WIDTH` in every later shape —
the 16:9 title card of docs/atp/scenes/formats.py came out cut on both sides
in 9:16 and 1:1.

This pins, with a helper of its own (a module, a package, a
folder without `__init__.py` and a symlink beside the scene):

- each shape's run sees its own world box in the helper, both a value the
  helper read at import and one it reads at call time;
- the output of one shape does not depend on the order of `--for`;
- through the real binary, the tiktok file of `--for youtube,tiktok` is the
  file `--for tiktok` writes alone.

Run directly: `python3 test/for_helper_world_box_test.py`
"""

import os
import re
import subprocess
import sys
import tempfile
from types import ModuleType

# The world box is read at import: start in 16:9, like a default render.
os.environ["VC_SCREEN"] = "1920x1080"

sys.path.insert(0, ".")
sys.path.insert(0, "test")
from helpers import check, needsRenderer, section, summary

import videocode.context
from videocode import constants, serialize

SHAPES = {"youtube": (1920, 1080), "tiktok": (1080, 1920), "square": (1080, 1080)}
# The world box of each shape: pixels / WORLD_TO_SCREEN_RATIO (120).
WORLD = {name: (w / constants.WORLD_TO_SCREEN_RATIO, h / constants.WORLD_TO_SCREEN_RATIO) for name, (w, h) in SHAPES.items()}

# A module beside the scene. It reads the world box twice: once into a global at
# import, and once at call time through its star-imported WORLD_WIDTH.
HELPER = """
import os
from videocode import *

AT_IMPORT = (WORLD_WIDTH, WORLD_HEIGHT)


def record(tag, atImport=AT_IMPORT):
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "seen.txt"), "a") as out:
        out.write(f"{tag} {atImport[0]} {atImport[1]} {WORLD_WIDTH} {WORLD_HEIGHT}\\n")


def bars():
    # Two white bars, each half the frame wide: one sized at import, one at call.
    Rectangle(width=AT_IMPORT[0] / 2, height=0.4, fillColor=WHITE, strokeWidth=0).position(0, 1)
    Rectangle(width=WORLD_WIDTH / 2, height=0.4, fillColor=WHITE, strokeWidth=0).position(0, -1)
"""

# A package beside the scene, for `from boxkit.edges import ...`.
PACKAGE = """
from videocode import *

AT_IMPORT = (WORLD_WIDTH, WORLD_HEIGHT)
"""

SCENE = """
from videocode import *
from boxhelper import record, bars
from boxkit.edges import AT_IMPORT as KIT
from boxspace import edges
from boxlink import AT_IMPORT as LINK

BG = BLACK

record("module")
record("package", KIT)
record("namespace", edges.AT_IMPORT)
record("symlink", LINK)
bars()
wait(1)
"""


def seen(folder: str) -> list[tuple[str, tuple[float, ...]]]:
    """What the helpers recorded, one (tag, (import W, import H, call W, call H)) per line, and empty the record."""
    path = os.path.join(folder, "seen.txt")
    if not os.path.exists(path):
        return []
    with open(path) as file:
        lines = [line.split() for line in file if line.strip()]
    os.remove(path)
    return [(tag, tuple(float(v) for v in values)) for tag, *values in lines]


def forRun(scene: str, order: list[str]) -> dict[str, list]:
    """The --for loop of src/Main.cpp, in process: point the world box at the shape, then run the scene."""
    folder = os.path.dirname(scene)
    out = {}
    for name in order:
        width, height = SHAPES[name]
        os.environ["VC_SCREEN"] = f"{width}x{height}"
        constants.setScreen(width, height)
        serialize.execScene(scene)
        out[name] = seen(folder)
    constants.setScreen(1920, 1080)
    os.environ["VC_SCREEN"] = "1920x1080"
    return out


def write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as out:
        out.write(text)


with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as shared:
    scene = os.path.join(tmp, "scene.py")
    write(scene, SCENE)
    write(os.path.join(tmp, "boxhelper.py"), HELPER)
    write(os.path.join(tmp, "boxkit", "__init__.py"), "")
    write(os.path.join(tmp, "boxkit", "edges.py"), PACKAGE)
    # No __init__.py: a namespace package, whose `__file__` is None.
    write(os.path.join(tmp, "boxspace", "edges.py"), PACKAGE)
    write(os.path.join(shared, "boxlink.py"), PACKAGE)
    os.symlink(os.path.join(shared, "boxlink.py"), os.path.join(tmp, "boxlink.py"))

    contextBefore = sys.modules["videocode.context"]

    # ── In process, through execScene: the render path ─────────────────────
    section("each shape's run sees its own world box in a helper beside the scene")
    runs = forRun(scene, ["youtube", "tiktok", "square"])
    for name in SHAPES:
        want = WORLD[name]
        got = dict(runs[name])
        check(f"{name}: the helper module read {want[0]:g}x{want[1]:g} at import (got {got.get('module', ())[:2]})",
              got.get("module", ())[:2] == want)
        check(f"{name}: ...and reads {want[0]:g}x{want[1]:g} at call time (got {got.get('module', ())[2:]})",
              got.get("module", ())[2:] == want)
        check(f"{name}: the helper package read {want[0]:g}x{want[1]:g} at import (got {got.get('package', ())[:2]})",
              got.get("package", ())[:2] == want)
        for tag, what in (("namespace", "the folder without __init__.py"), ("symlink", "the symlinked helper")):
            check(f"{name}: {what} read {want[0]:g}x{want[1]:g} at import (got {got.get(tag, ())[:2]})",
                  got.get(tag, ())[:2] == want)

    section("one shape's run does not depend on the order of --for")
    alone = forRun(scene, ["tiktok"])
    reverse = forRun(scene, ["tiktok", "youtube"])
    check("tiktok alone sees 9x16", dict(alone["tiktok"]).get("module") == WORLD["tiktok"] * 2)
    check("tiktok first, then youtube: youtube sees 16x9", dict(reverse["youtube"]).get("module") == WORLD["youtube"] * 2)
    check("tiktok in tiktok,youtube is tiktok alone", reverse["tiktok"] == alone["tiktok"])
    check("youtube in tiktok,youtube is youtube in youtube,tiktok,square", reverse["youtube"] == runs["youtube"])

    section("the engine's own modules are not imported again")
    # A scene at the repository root has `videocode/` in its own folder.
    report = serialize.execSource("from videocode import *\n\nSquare(side=1)\nwait(0.5)\n", "for_helper_root_scene.py")
    check("a scene at the repository root runs", report["ok"])
    check("videocode.context is the same module object", sys.modules["videocode.context"] is contextBefore)
    check("...so Context is the class the engine reads", videocode.context.Context is serialize.Context)

    # Only `.py` sources go: an extension module cannot be initialised twice.
    extension = ModuleType("boxkit.native")
    extension.__file__ = os.path.join(tmp, "boxkit", "native.so")
    sys.modules["boxkit.native"] = extension
    serialize._forgetSceneHelpers(tmp)
    check("a compiled module of the scene's package is kept", sys.modules.pop("boxkit.native", None) is extension)

    # ── In process, through lintSource: the `--lint --for` path ────────────
    section("--lint --for runs the helper in each shape too")
    with open(scene) as file:
        source = file.read()
    serialize.lintSource(source, scene, shapes=[("youtube", 1920, 1080)])
    seen(tmp)
    serialize.lintSource(source, scene, shapes=[("tiktok", 1080, 1920)])
    linted = dict(seen(tmp))
    check(f"a tiktok lint after a youtube one sees 9x16 (got {linted.get('module')})",
          linted.get("module") == WORLD["tiktok"] * 2)

    # ── Through the binary: the real --for loop ────────────────────────────
    if needsRenderer("the --for loop of the binary renders the scene"):
        from PIL import Image

        def render(output: str, shapes: str) -> subprocess.CompletedProcess[str]:
            done = subprocess.run(
                [os.path.abspath("video-code"), "--file", scene, "--generate", output, "--for", shapes],
                capture_output=True, text=True,
            )
            done.stderr = re.sub(r"\033\[[0-9;]*m", "", done.stderr)
            return done

        def across(path: str) -> float:
            """How much of the frame's width the white bars span."""
            frame = Image.open(path).convert("L")
            box = frame.point(lambda v: 255 if v > 200 else 0).getbbox()
            return -1.0 if box is None else (box[2] - box[0]) / frame.width

        section("the binary's --for gives each shape its own helper layout")
        done = render(os.path.join(tmp, "all.png"), "youtube,tiktok,square")
        check("--for youtube,tiktok,square succeeds", done.returncode == 0)
        for name in SHAPES:
            path = os.path.join(tmp, f"all-{name}.png")
            spans = across(path) if os.path.exists(path) else -1.0
            check(f"{name}: the bars span half the frame (got {spans:.3f})", abs(spans - 0.5) < 0.02)

        done = render(os.path.join(tmp, "alone.png"), "tiktok")
        check("--for tiktok succeeds", done.returncode == 0)
        done = render(os.path.join(tmp, "after.png"), "youtube,tiktok")
        check("--for youtube,tiktok succeeds", done.returncode == 0)
        a, b = os.path.join(tmp, "alone-tiktok.png"), os.path.join(tmp, "after-tiktok.png")
        same = os.path.exists(a) and os.path.exists(b) and Image.open(a).tobytes() == Image.open(b).tobytes()
        check("the tiktok file of --for youtube,tiktok is the pixels of --for tiktok alone", same)

summary()
