#!/usr/bin/env python3
"""
The eye and the speaker of a track head are two edits to one line.

The eye writes `.opacity(0)` straight after the call that made the element, the
speaker `.mute()`, and a second click takes the same link back off: the line
exactly as it was. Checked in three layers, each worth failing on its own —
the span (`linkToggleSpan`, `linkedLines`), what `mute()` claims and what the
mix makes of it, and the editor driven by real clicks on the heads of
`test/track_switches/scene.py`, whose buffer is never saved.

Run directly: `python3 test/track_switches_test.py`
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import wave

sys.path.insert(0, ".")
sys.path.insert(0, "test")

from helpers import check, needsRenderer, needsTool, section, summary

from videocode import Sound, Video
from videocode.context import Context
from videocode.edit import linkToggleSpan, linkedLines
from videocode.serialize import _resetContext


def toggled(source: str, line: int, call: str, link: str) -> str:
    """The source after one click, or a repr of the refusal."""
    span = linkToggleSpan(source, line, call, link)
    if span is None:
        return "None"
    start, end, text = span
    return source[:start] + text + source[end:]


SCENE = '''from videocode import *

square = Square(side=1, fillColor=BLUE_C).position(x=-2)  # keep the comment
title = Text("Bonjour à tous").fadeIn()
music = Sound("theme.wav", volume=0.8)
dim = Circle(radius=1).opacity(128)
late = Square(side=1).fadeIn().opacity(0)
'''

# ── The span ───────────────────────────────────────────────────────────────
section("linkToggleSpan — the link goes straight after the call that made it")
once = toggled(SCENE, 3, "Square", "opacity(0)")
check("the eye writes .opacity(0) after Square(...), before what follows",
      once.splitlines()[2] == "square = Square(side=1, fillColor=BLUE_C).opacity(0).position(x=-2)  # keep the comment")
check("every other line is untouched", once.splitlines()[:2] + once.splitlines()[3:] == SCENE.splitlines()[:2] + SCENE.splitlines()[3:])
check("a second click gives the scene back exactly", toggled(once, 3, "Square", "opacity(0)") == SCENE)
check("an accent earlier on the line does not push the link off its place",
      toggled(SCENE, 4, "Text", "opacity(0)").splitlines()[3] == 'title = Text("Bonjour à tous").opacity(0).fadeIn()')
muted = toggled(SCENE, 5, "Sound", "mute()")
check("the speaker writes .mute(), the volume written beside it kept",
      muted.splitlines()[4] == 'music = Sound("theme.wav", volume=0.8).mute()')
check("and takes it back off", toggled(muted, 5, "Sound", "mute()") == SCENE)

section("linkToggleSpan — only its own link counts as on")
check("an opacity of 128 is not a shut eye: the link is added",
      toggled(SCENE, 6, "Circle", "opacity(0)").splitlines()[5] == "dim = Circle(radius=1).opacity(0).opacity(128)")
check("an .opacity(0) further down the chain is the author's, not the eye's",
      toggled(SCENE, 7, "Square", "opacity(0)").splitlines()[6] == "late = Square(side=1).opacity(0).fadeIn().opacity(0)")
spaced = SCENE.replace("Circle(radius=1).opacity(128)", "Circle(radius=1).opacity( 0 )")
check("the same link spaced otherwise is still the link, and comes off",
      toggled(spaced, 6, "Circle", "opacity(0)").splitlines()[5] == "dim = Circle(radius=1)")
named = "a = Square(side=1).fadeIn(duration=1)\n"
check("arguments by name are compared too",
      toggled(named, 1, "Square", "fadeIn(duration=1)") == "a = Square(side=1)\n"
      and toggled(named, 1, "Square", "fadeIn(duration=2)") == "a = Square(side=1).fadeIn(duration=2).fadeIn(duration=1)\n")
called = "square = Square(side=1)\nsquare.opacity(0)\n"
check("a link on a name is not a link after the call",
      toggled(called, 1, "Square", "opacity(0)") == "square = Square(side=1).opacity(0)\nsquare.opacity(0)\n")
two = "row = Group(Square(side=1), Square(side=2))\n"
check("of two calls on one line, the first written is the one meant",
      toggled(two, 1, "Square", "opacity(0)") == "row = Group(Square(side=1).opacity(0), Square(side=2))\n")
tall = "clip = Square(\n    side=1,\n).position(x=1)\n"
check("a call written over three lines is found from its last",
      toggled(tall, 3, "Square", "opacity(0)") == "clip = Square(\n    side=1,\n).opacity(0).position(x=1)\n")

section("linkToggleSpan — what it refuses")
check("a class the line does not call", linkToggleSpan(SCENE, 3, "Circle", "opacity(0)") is None)
check("a line with no call at all", linkToggleSpan(SCENE, 2, "Square", "opacity(0)") is None)
check("a scene that does not parse", linkToggleSpan("a = Square(\n", 1, "Square", "opacity(0)") is None)
check("a link that is not a call", linkToggleSpan(SCENE, 3, "Square", "opacity") is None)
check("a link that does not parse", linkToggleSpan(SCENE, 3, "Square", "opacity(") is None)
check("a link that is itself a chain", linkToggleSpan(SCENE, 3, "Square", "a.opacity(0)") is None)

section("linkedLines — every head's state from one parse")
shut = toggled(toggled(SCENE, 3, "Square", "opacity(0)"), 5, "Sound", "mute()")
check("the shut eye is found, by line and class", linkedLines(shut, "opacity(0)") == ["3:Square"])
check("the muted speaker too", linkedLines(shut, "mute()") == ["5:Sound"])
check("in line order, line 10 after line 2",
      linkedLines("b = Circle().mute()\n" + "\n" * 8 + "a = Square().mute()\n", "mute()") == ["1:Circle", "10:Square"])
check("an author's link further down the chain is not listed", linkedLines(SCENE, "opacity(0)") == [])
check("every line of a tall call", linkedLines(toggled(tall, 1, "Square", "opacity(0)"), "opacity(0)") == ["1:Square", "2:Square", "3:Square"])
check("the same line called twice is listed once",
      linkedLines("a, b = Square().mute(), Square().mute()\n", "mute()") == ["1:Square"])
check("nothing for a scene that does not parse", linkedLines("a = Square(\n", "mute()") == [])
check("nothing for a link that is not a call", linkedLines(shut, "mute") == [])

# ── What mute() claims ─────────────────────────────────────────────────────
section("mute() — a claim of zero, the constructor's volume kept")
_resetContext()
music = Sound("test/test.wav", volume=0.8).mute()
check(f"the level claimed is zero ({Context.stateAt(music.meta.index, 0).get('Args:volume')})",
      Context.stateAt(music.meta.index, 0).get("Args:volume") == 0)
check("and the sound reads zero after it", music.volume == 0)

if needsTool("ffmpeg", "the clip is made with it") and needsTool("ffprobe", "a Video reads its size from the file"):
    work = tempfile.mkdtemp(prefix="vc-mute-")
    clip = f"{work}/tone.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y",
                    "-f", "lavfi", "-i", "color=c=gray:s=160x90:r=30:d=1",
                    "-f", "lavfi", "-i", "sine=f=440:d=1",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", clip], check=True)
    _resetContext()
    footage = Video(clip).mute()
    check("a clip's sound is claimed at zero too", Context.stateAt(footage.meta.index, 0).get("Args:volume") == 0)

    if needsRenderer("the mix is the proof"):
        def loudest(scene: str) -> int:
            """The loudest sample of the rendered sound, 0 for silence or none."""
            with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as file:
                file.write(scene)
                path = file.name
            out, wav = f"{work}/out.mp4", f"{work}/out.wav"
            try:
                subprocess.run([os.path.abspath("video-code"), "--file", path, "--generate", out,
                                "--width", "160", "--height", "90"], check=True, capture_output=True, text=True)
            finally:
                os.unlink(path)
            made = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", out, "-ac", "1", "-ar", "16000", wav],
                                  capture_output=True, text=True)
            if made.returncode != 0:
                return 0
            with wave.open(wav) as track:
                raw = track.readframes(track.getnframes())
            return max((abs(int.from_bytes(raw[i:i + 2], "little", signed=True)) for i in range(0, len(raw), 2)), default=0)

        section("mute() — what the mix makes of it")
        head = "from videocode import *\n"
        heard = loudest(head + 'Sound("test/test.wav")\nwait(1)\n')
        check(f"a sound is heard (peak {heard})", heard > 1000)
        silent = loudest(head + 'Sound("test/test.wav").mute()\nwait(1)\n')
        check(f"muted from its first frame, it is silent (peak {silent})", silent < 50)
        heard = loudest(head + f"Video({clip!r})\nwait(1)\n")
        check(f"a clip's own sound is heard (peak {heard})", heard > 1000)
        silent = loudest(head + f"Video({clip!r}).mute()\nwait(1)\n")
        check(f"muted, the clip is silent (peak {silent})", silent < 50)

# ── The editor, clicked ────────────────────────────────────────────────────
if not needsRenderer("the heads are the chrome's"):
    summary()
    sys.exit(0)

FIXTURE = "test/track_switches/scene.py"
SOCKET = f"/tmp/videocode-switch-{os.getpid()}.sock"
log = tempfile.NamedTemporaryFile(suffix=".log", delete=False)
dock = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
shot = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
dock.close()
shot.close()
env = {**os.environ, "VC_SOCKET": SOCKET, "VC_DOCK_FILE": dock.name}


def tell(*args: str) -> dict:
    run = subprocess.run(["./video-code", "tell", *args], env=env, capture_output=True, text=True, timeout=60)
    try:
        return json.loads(run.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"ok": False}


def probe(expression: str):
    """A QML expression, answered on the editor's stdout."""
    tell("key", f"spec=Eval:{expression}")
    with open(log.name) as out:
        said = out.read()
    answers = [one for one in said.splitlines() if one.startswith("Probed the expression")]
    if not answers:
        raise AssertionError(f"the editor did not answer the probe `{expression}`.\nWhat it said instead:\n{said[-3000:] or '(nothing at all)'}")
    return json.loads(answers[-1][len("Probed the expression ") + len(expression) + 3 :])[0]


def lines() -> list[str]:
    return [""] + probe("source.text").split("\n")


def switch(mark: str, line: int):
    """`[x, y, off]` of the switch in the head of the lane made on `line`, or None when it is not shown.

    Through JSON.stringify: a JS array handed back as is prints as null."""
    found = probe(
        "(function find(item) { if (item.mark === '%s' && item.tip !== undefined && String(item.tip).endsWith(' line %d') && item.opacity > 0) {"
        " const p = item.mapToItem(null, item.width / 2, item.height / 2) ; return JSON.stringify([p.x, p.y, item.off]) }"
        " for (const c of item.children) { const r = find(c) ; if (r !== null) return r } return null })(timeline)" % (mark, line)
    )
    return None if found is None else json.loads(found)


def click(mark: str, line: int) -> None:
    # A frame first: the lanes are laid out when one is prepared.
    tell("screenshot", f"out={shot.name}")
    where = switch(mark, line)
    if where is not None:
        tell("key", "spec=Click:%s,%s" % (where[0], where[1]))


def listed(which: str, key: str, wanted: bool) -> bool:
    """Whether `key` comes to be in (or out of) the panel's `which` list: the scene re-runs after a click."""
    deadline = time.time() + 15
    while time.time() < deadline:
        if (key in json.loads(probe(f"JSON.stringify(timeline.{which})"))) == wanted:
            return True
        time.sleep(0.3)
    return False


editor = subprocess.Popen(["./video-code", "--editor", "--check-chrome", "--serve", "--file", FIXTURE],
                          env=env, stdout=log, stderr=subprocess.STDOUT)
try:
    deadline = time.time() + 30
    while time.time() < deadline and not tell("state").get("ok"):
        time.sleep(0.5)
    tell("screenshot", f"out={shot.name}")
    original = lines()

    section("the eye, clicked twice")
    check("the square's head has an eye, open", (switch("eye", 5) or [0, 0, True])[2] is False)
    click("eye", 5)
    check(f"one click shuts it in the code ({lines()[5]})",
          lines()[5] == "square = Square(side=1, fillColor=BLUE_C).opacity(0).position(x=-2)")
    check("the scene ran again and the eye reads it back", listed("hiddenLines", "5:Square", True)
          and tell("screenshot", f"out={shot.name}") is not None and (switch("eye", 5) or [0, 0, False])[2] is True)
    click("eye", 5)
    check("a second click gives the scene back exactly", lines() == original)
    check("and the eye is open again", listed("hiddenLines", "5:Square", False))

    section("the speaker, clicked twice")
    check("a sound has a speaker", switch("speaker", 7) is not None)
    check("and no eye: there is no picture to hide", switch("eye", 7) is None)
    check("a square has no speaker", switch("speaker", 5) is None)
    click("speaker", 7)
    check(f"one click mutes it in the code ({lines()[7]})", lines()[7] == 'music = Sound("test/test.wav").mute()')
    check("and the speaker reads it back", listed("mutedLines", "7:Sound", True))
    click("speaker", 7)
    check("a second click gives the scene back exactly", lines() == original and listed("mutedLines", "7:Sound", False))

    with open(FIXTURE) as onDisk:
        check("and the fixture on disk is what it was", onDisk.read().split("\n") == original[1:])

    tell("quit")
    editor.wait(timeout=10)
finally:
    if editor.poll() is None:
        editor.kill()
    for path in (SOCKET, log.name, dock.name, shot.name):
        if os.path.exists(path):
            os.unlink(path)

summary()
