#!/usr/bin/env python3
"""
A video clip on the timeline shows its own frames (#190), and they are the
frames the film plays: `ClipFrameProvider` (image://clipframe) maps a film
frame through the clip's cuts, ramps, holds and origin, then decodes it.

The clip is made for the check: one second of red, then one second of blue.
Pictures are asked of the provider the way the timeline asks, from a
windowless editor, and read back off a screenshot: frame 10 is red, frame 45
blue, and the same frame 10 of a clip whose first second is cut is blue. A
provider that decodes the wrong frame, or ignores the cuts or the origin,
shows the other colour. A file that is not there gives no picture at all.

Run directly: `python3 test/editor_clip_frames_test.py` (`VC_BINARY=./build/video-code`
to check a fresh build rather than the copy at the root).
"""

import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, ".")
sys.path.insert(0, "test")

from helpers import check, needsTool, section, summary

binary = os.environ.get("VC_BINARY", "./video-code")
if not needsTool(binary, "the editor is the built binary") or not needsTool("ffmpeg", "the clip is made with ffmpeg"):
    summary()
    sys.exit(0)
try:
    from PIL import Image
except ImportError:
    print("  (skipped: PIL reads the screenshots)")
    summary()
    sys.exit(0)

work = tempfile.mkdtemp(prefix="vc-clipframes-")
clip, scene = f"{work}/clip.mp4", f"{work}/scene.py"
subprocess.run(["ffmpeg", "-v", "error", "-y",
                "-f", "lavfi", "-i", "color=c=red:s=160x90:r=30:d=1",
                "-f", "lavfi", "-i", "color=c=blue:s=160x90:r=30:d=1",
                "-filter_complex", "[0][1]concat=n=2:v=1:a=0",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", clip], check=True)
with open(scene, "w") as f:
    f.write(f"from videocode import *\nVideo({clip!r}, width=W, height=H)\nwait(2)\n")

# In /tmp, not beside the scene: a socket's path stops at 104 bytes.
sock = f"/tmp/vc-clipframes-{os.getpid()}.sock"
log = open(f"{work}/editor.log", "a+")
editor = subprocess.Popen(
    [binary, "--editor", "--check-chrome", "--serve", "--file", scene],
    env={**os.environ, "VC_SOCKET": sock, "VC_DOCK_FILE": f"{work}/dock.json", "VC_COLORS_FILE": f"{work}/colors.json"},
    stdout=log, stderr=subprocess.STDOUT,
)


def tell(**request) -> dict:
    wire.write(json.dumps(request) + "\n")
    wire.flush()
    return json.loads(wire.readline())


def said(expression: str) -> object:
    """A QML expression's value, read back off the editor's stdout."""
    tell(do="key", spec=f"Eval:{expression}")
    time.sleep(0.3)
    log.seek(0)
    found = re.findall(rf"Probed the expression {re.escape(expression)} → (.*)$", log.read(), re.M)
    try:
        return json.loads(found[-1])[0] if found else None
    except json.JSONDecodeError:
        return None


def playback(**changes) -> dict:
    """The playback the scene model gives a Video row, as serialize._clipPlayback writes it."""
    return {"filepath": clip, "originFrame": 0, "cuts": [], "speedRamps": [], "holds": [], **changes}


# What is asked, and the colour that frame has in the film. Drawn in a row at
# the top-left of the window's content, above everything in it, 80x45 each.
PROBES = [
    ("plain10", 10, playback(), "red"),
    ("plain45", 45, playback(), "blue"),
    ("cut10", 10, playback(cuts=[[0, 30]]), "blue"),
    ("origin45", 45, playback(originFrame=30), "red"),
    ("missing", 10, playback(filepath=f"{work}/nothing.mp4"), None),
]

try:
    for _ in range(150):
        if os.path.exists(sock):
            break
        time.sleep(0.2)
    time.sleep(3)
    link = socket.socket(socket.AF_UNIX)
    link.connect(sock)
    wire = link.makefile("rw")

    # -----------------------------------------------------------------------
    section("the timeline row of a Video carries the playback its frames are asked with")

    for _ in range(40):
        if said("shownScene.elements.length") == 1:
            break
        time.sleep(0.25)
    text = said("decodeURIComponent(shownScene.elements[0].video)")
    row = json.loads(text) if isinstance(text, str) and text.startswith("{") else None
    check(f"the row names the clip's file, absolute ({row})", isinstance(row, dict) and row.get("filepath") == clip)
    check("and its cuts, ramps, holds and origin", isinstance(row, dict) and {"cuts", "speedRamps", "holds", "originFrame"} <= row.keys())

    # -----------------------------------------------------------------------
    section("ClipFrameProvider answers with the frame the film plays")

    for at, (name, frame, spec, _) in enumerate(PROBES):
        source = f'"image://clipframe/{frame}/" + encodeURIComponent({json.dumps(json.dumps(spec))})'
        qml = (f'import QtQuick; Image {{ objectName: "clipProbe-{name}"; x: {at * 90}; y: 0; z: 100000; '
               f"width: 80; height: 45; fillMode: Image.Stretch; source: {source} }}")
        reply = tell(do="key", spec=f"Eval:Qt.createQmlObject({json.dumps(qml)}, app.contentItem, 'probe') !== null")
        check(f"{name}: the picture is asked{'' if reply.get('ok') else ' (' + str(reply.get('error')) + ')'}", reply.get("ok") is True)

    # Image.Ready is 1, Image.Loading 2, Image.Error 3.
    states: dict = {}
    for _ in range(40):
        text = said('JSON.stringify(app.contentItem.children.filter((c) => String(c.objectName).startsWith("clipProbe-"))'
                    '.map((c) => [String(c.objectName).slice(10), c.status]))')
        states = dict(json.loads(text)) if isinstance(text, str) else {}
        if len(states) == len(PROBES) and 2 not in states.values():
            break
        time.sleep(0.25)
    check(f"each picture of the clip is decoded ({states})", all(states.get(name) == 1 for name, _, _, colour in PROBES if colour))
    check("a file that is not there gives no picture", states.get("missing") == 3)

    scale = said("app.width")
    corner = said("[app.contentItem.mapToItem(null, 0, 0).x, app.contentItem.mapToItem(null, 0, 0).y]")
    left, top = corner if isinstance(corner, list) and len(corner) == 2 else (0, 0)
    tell(do="screenshot", out=f"{work}/probes.png")
    shot = Image.open(f"{work}/probes.png").convert("RGB")
    ratio = shot.size[0] / scale if isinstance(scale, (int, float)) and scale > 0 else 1.0
    for at, (name, frame, spec, colour) in enumerate(PROBES):
        if colour is None:
            continue
        r, g, b = shot.getpixel((int((left + at * 90 + 40) * ratio), int((top + 22) * ratio)))
        seen = "red" if r > 150 and b < 100 else "blue" if b > 150 and r < 100 else f"({r}, {g}, {b})"
        check(f"{name}: film frame {frame} is {colour} (seen {seen})", seen == colour)

    tell(do="quit")
finally:
    time.sleep(0.5)
    editor.kill()

summary()
