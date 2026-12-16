#!/usr/bin/env python3
"""
Clips picked together on the timeline move together and go together (#194).

Driven end to end like test/timeline_drag_test.py: a windowless editor
(`--check-chrome --serve`) is sent real clicks, ⇧-clicks, drags and ⌫ on the
clips of `test/timeline_pick/scene.py`, and what is asserted is what they LEFT
— the text of the buffer, the frames the re-run scene gives each clip, and
that one ⌘Z takes the whole of it back. The buffer is never saved, so the
fixture on disk stays what it is. No window opens.

Run directly: `python3 test/timeline_pick_test.py`
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, ".")
sys.path.insert(0, "test")

from helpers import check, needsRenderer, section, summary

if not needsRenderer("the gesture is the chrome's"):
    summary()
    sys.exit(0)

SCENE = "test/timeline_pick/scene.py"
SOCKET = f"/tmp/videocode-pick-{os.getpid()}.sock"
log = tempfile.NamedTemporaryFile(suffix=".log", delete=False)
dock = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
shot = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
dock.close()
shot.close()
env = {**os.environ, "VC_SOCKET": SOCKET, "VC_DOCK_FILE": dock.name}

# What the code pane last said: the strip that can both `offer` and hold an `act`.
SAID = ("(function find(item) { if (typeof item.offer === 'function' && item.act !== undefined) return item.children[0].text ;"
        " for (const c of item.children) { const r = find(c) ; if (r !== null) return r } return null })(source)")

PICKED = "JSON.stringify(app.pickedIndexes.map((i) => shownScene.elements[i].n))"
LIT = "JSON.stringify(source.aimed.map((r) => [r.line, r.text, r.note, r.refused]))"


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
        raise AssertionError(
            f"the editor did not answer the probe `{expression}`.\n"
            f"What it said instead:\n{said[-3000:] or '(nothing at all)'}"
        )
    return json.loads(answers[-1][len("Probed the expression ") + len(expression) + 3 :])[0]


def lines() -> list[str]:
    return [""] + probe("source.text").split("\n")


def rows() -> dict[str, dict]:
    fps = 30
    return {e["name"]: {**e, "first": round(e["from"] * fps)} for e in tell("elements")["elements"]}


def gesture(spec: str) -> None:
    # A frame first: a windowless editor lays the lanes out only when a frame
    # is prepared, and after a re-run they all sit on the first one until then.
    tell("screenshot", f"out={shot.name}")
    tell("key", f"spec={spec}")


def picked() -> list[str]:
    return json.loads(probe(PICKED))


editor = subprocess.Popen(["./video-code", "--editor", "--check-chrome", "--serve", "--file", SCENE],
                          env=env, stdout=log, stderr=subprocess.STDOUT)
try:
    deadline = time.time() + 30
    while time.time() < deadline and not tell("state").get("ok"):
        time.sleep(0.5)
    tell("screenshot", f"out={shot.name}")

    order = list(rows())

    # Where the lanes are, asked of the panel each time rather than once: a
    # click opens the Inspector, and the dock may make room for it.
    def at(name: str, seconds: float) -> tuple[float, float]:
        pps = probe("timeline.pxPerSecond")
        x0 = 700 - probe("timeline.timeAtWindow(700, 700)") * pps
        top = probe("(function () { for (let y = 0; y < 2000; ++y) if (timeline.elementAtWindow(700, y) !== null) return y ; return -1 })()")
        return x0 + seconds * pps, top + 32 * order.index(name) + 16

    def middle(name: str) -> tuple[float, float]:
        """The middle of the clip, clear of both its edges."""
        row = rows()[name]
        return at(name, (row["from"] + row["to"]) / 2)

    def click(name: str, flags: str = "") -> None:
        x, y = middle(name)
        gesture(f"Click:{x},{y}{flags}")

    def drag(name: str, by: float, flags: str) -> None:
        x, y = middle(name)
        gesture(f"Drag:{x},{y},{x + by * probe('timeline.pxPerSecond')},{y}{flags}")

    # A drag without ⇧ snaps to nothing: the wait is the distance the hand
    # went, to the hundredth. Where the clip starts decides whether 0.5 s of
    # hand writes 0.5 or 0.51, so the checks read it off the line.
    def waitOn(line: str) -> str:
        found = re.search(r"\.wait\(([0-9.]+)\)", line)
        return found.group(1) if found else ""

    def movedBoth(code: list) -> bool:
        """Both picked lines carry the same wait, the half second dragged."""
        w = waitOn(code[0])
        return (w != "" and abs(float(w) - 0.5) <= 0.01
                and code == [f"square.wait({w}).fadeIn()", f"circle.wait({w}).fadeIn()"])

    def undoAll() -> None:
        while lines() != original:
            probe("source.undo()")
        probe("app.executeScene()")

    original = lines()
    before = rows()
    check("the fixture is the one these lines are counted against",
          original[7] == "square.fadeIn()" and original[9] == "circle.fadeIn()" and original[13] == "wait(2)")

    section("a click picks one clip, ⇧-click one more or one less")
    click("square")
    check(f"a click picks the clip ({picked()})", picked() == ["square"])
    click("circle", ",shift")
    check(f"⇧-click picks one more ({picked()})", picked() == ["square", "circle"])
    check("and the timeline draws both as picked", probe("timeline.picks.length") == 2)
    check("the last one picked is the one the Inspector follows",
          probe("app.selectedElement !== null ? app.selectedElement.n : ''") == "circle")
    click("circle", ",shift")
    check(f"⇧-click on a picked clip lets it go ({picked()})", picked() == ["square"])
    click("circle", ",shift")
    click("dot")
    check(f"a plain click starts over with that clip alone ({picked()})", picked() == ["dot"])
    probe("app.selectedIndex = " + str(order.index("title")))
    check("selecting anything else lets the picks go", picked() == [])
    check("and nothing was written", lines() == original)

    section("dragging one picked clip moves them all, as one edit")
    click("square")
    click("circle", ",shift")
    drag("square", 0.5, ",hold,cmd")
    seen = json.loads(probe(LIT))
    check(f"held, the code pane lights the line of each picked clip ({seen})",
          [row[0] for row in seen] == [7, 9] and movedBoth([row[1] for row in seen]))
    held = probe("timeline.heldGroup.length")
    check(f"and the other picked clip follows the hand ({held})", held == 1)
    tell("key", "spec=Escape")
    tell("key", "spec=Click:%s,%s" % middle("dot"))
    check("Escape drops the group, and the release writes nothing", lines() == original)

    click("square")
    click("circle", ",shift")
    drag("square", 0.5, ",cmd")
    now = rows()
    check(f"each picked clip gets its own wait ({lines()[7]} / {lines()[9]})", movedBoth([lines()[7], lines()[9]]))
    check("and both start 15 frames later",
          all(15 <= now[n]["first"] - before[n]["first"] <= 16 for n in ("square", "circle")))
    check("a clip that was not picked stays where it was",
          lines()[11] == original[11] and now["dot"]["first"] == before["dot"]["first"])
    check(f"it says what moved ({probe(SAID)})", probe(SAID).startswith(f"2 clips now start {waitOn(lines()[7])}s later"))
    check("the picks stay picked for the next drag", picked() == ["square", "circle"])
    probe("source.undo()")
    check("one ⌘Z takes the whole move back", lines() == original)
    probe("app.executeScene()")

    # Without ⌘ the gap after them gives the time back: what comes after it
    # does not move.
    drag("square", 0.5, "")
    now = rows()
    gap = float(lines()[13].split("(")[1].split(")")[0])
    check(f"alone, both move and the wait after them is shorter ({lines()[7]} / {lines()[13]})",
          movedBoth([lines()[7], lines()[9]]) and gap < 2)
    check("and the clip after that wait starts where it started", now["ring"]["first"] == before["ring"]["first"])
    probe("source.undo()")
    check("one ⌘Z for all three lines", lines() == original)
    probe("app.executeScene()")

    drag("dot", 0.5, ",cmd")
    check(f"a clip that is not picked moves alone ({lines()[11]})",
          abs(float(waitOn(lines()[11]) or 0) - 0.5) <= 0.01 and lines()[7] == original[7] and lines()[9] == original[9])
    undoAll()

    section("⌫ takes the picked clips out")
    click("square")
    click("circle", ",shift")
    tell("key", "spec=Backspace")
    check("each one's line, and every line that starts from its name, is gone", lines() == original[:6] + original[10:])
    check("the scene runs without them", set(rows()) == {"title", "dot", "ring"})
    check(f"it says what went and how to put it back ({probe(SAID)})",
          probe(SAID) == "removed square, circle · ⌘Z to put them back")
    probe("source.undo()")
    check("one ⌘Z puts them all back", lines() == original)
    probe("app.executeScene()")

    click("ring")
    tell("key", "spec=Backspace")
    check(f"a clip a line that stays still reads is refused, in words ({probe(SAID)})",
          probe(SAID) == "line 17 still uses ring — nothing removed")
    check("and nothing is removed", lines() == original)

    probe("app.selectedIndex = " + str(order.index("title")))
    tell("key", "spec=Backspace")
    check(f"with nothing picked by hand, ⌫ says how to pick ({probe(SAID)})",
          probe(SAID).startswith("click a clip to pick it"))
    check("and removes nothing — not even the clip the selection rests on", lines() == original)

    with open(SCENE) as onDisk:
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
