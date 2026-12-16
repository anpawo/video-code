#!/usr/bin/env python3

"""
What the timeline is handed to draw a video clip's frames (#190): the scene
model carries, for each `Video`, its file made absolute and the arguments the
renderer maps a film frame through (`include/input/media/PlaybackMap.hpp`).

The mapping itself — which source frame plays at a film frame — is C++ and is
tested in `test/cpp/unit_test.cpp`; this file holds the Python half to the
same keys, so a rename on either side is caught here.

Run directly: `python3 test/clip_frames_test.py`
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, ".")
sys.path.insert(0, "test")
from helpers import check, section, summary

import videocode.input.media.Video as VideoModule

from videocode import Video
from videocode.serialize import execSource

# A Video asks ffprobe for its length at construction. This file is about the
# model handed to the timeline, not about decoding, so the probe is answered
# here and the clip files are empty.
_probe = patch.object(
    VideoModule.subprocess, "run",
    return_value=subprocess.CompletedProcess([], 0, stdout="320,180\n", stderr=""),
)
_probe.start()


def model(source: str) -> dict:
    answer = execSource(source, "clip_frames_test.py")
    if not answer["ok"]:
        raise AssertionError(answer["message"])
    return json.loads(answer["scene"])


folder = tempfile.mkdtemp()
# A space in the name: the spec travels in an image URL, and a path is the
# part of it most likely to need escaping.
clip = os.path.join(folder, "the clip.mp4")
open(clip, "wb").close()
# Written relative, as a scene usually writes it.
relative = os.path.relpath(clip)

# ── A video carries its playback ───────────────────────────────────────────
section("a Video carries the file and the arguments its frames are mapped through")
elements = model(
    "from videocode import *\n"
    "wait(1)\n"
    f"Video({relative!r}, width=1, height=1, cuts=[(20, 25)],\n"
    "      speedRamps=[(0, 10, 2.0)], holds=[(0.5, 1.0)])\n"
    "Square(side=1)\n"
)["elements"]
video, square = elements[0], elements[1]
spec = video.get("video")

check("the video has one", spec is not None)
check("its file is absolute, whatever the scene wrote", spec["filepath"] == os.path.abspath(clip))
check("it starts where the script put it", spec["originFrame"] == 30)
check("its cuts", spec["cuts"] == [[20, 25]])
check("its speed ramps", spec["speedRamps"] == [[0, 10, 2.0]])
check("its holds, in frames", spec["holds"] == [[15, 30]])
check("a square has none", "video" not in square)
check(
    "every key but the file is one the renderer reads off the Video",
    set(spec) - {"filepath"} <= Video.cppAttrs,
)

# ── Nothing to show, nothing asked ─────────────────────────────────────────
section("a video whose file is not there asks for no frames")
gone = model(
    "from videocode import *\n"
    f"Video({os.path.join(folder, 'gone.mp4')!r}, width=1, height=1)\n"
)["elements"][0]
check("no playback handed over", "video" not in gone)
check("the clip is still drawn", gone["kind"] == "Video")

_probe.stop()
shutil.rmtree(folder)
summary()
