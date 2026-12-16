#!/usr/bin/env python3
"""
⌘D on a clip writes its line a second time, right under it, with a new name.

Driven end to end on a windowless editor (`--check-chrome --serve`) opened on
`test/timeline_duplicate/scene.py`: a clip is selected, the duplicate is asked
for, and what is asserted is what it LEFT — the buffer, the elements the re-run
scene makes, the lanes the timeline draws, the selection. The buffer is never
saved, so the fixture on disk stays what it is. No window opens.

The key itself is not pressed: a synthetic QKeyEvent never reaches Qt's shortcut
map (#189), so no `Shortcut` in the chrome fires here. What the shortcut calls,
`duplicateSelected()`, is called instead, and the binding and the gate the
shortcut asks are read off `Keymap` and `keyFree()`.

Run directly: `python3 test/timeline_duplicate_test.py`
"""

import json
import os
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

SCENE = "test/timeline_duplicate/scene.py"
SOCKET = f"/tmp/videocode-duplicate-{os.getpid()}.sock"
log = tempfile.NamedTemporaryFile(suffix=".log", delete=False)
dock = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
shot = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
dock.close()
shot.close()
env = {**os.environ, "VC_SOCKET": SOCKET, "VC_DOCK_FILE": dock.name}

# What the code pane last said: the one item in it that can both `offer` and
# hold an `act` (see timeline_drag_test.py).
SAID = ("(function find(item) { if (typeof item.offer === 'function' && item.act !== undefined) return item.children[0].text ;"
        " for (const c of item.children) { const r = find(c) ; if (r !== null) return r } return null })(source)")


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
    return {e["name"]: e for e in tell("elements")["elements"]}


editor = subprocess.Popen(["./video-code", "--editor", "--check-chrome", "--serve", "--file", SCENE],
                          env=env, stdout=log, stderr=subprocess.STDOUT)
try:
    deadline = time.time() + 30
    while time.time() < deadline and not tell("state").get("ok"):
        time.sleep(0.5)
    tell("screenshot", f"out={shot.name}")

    original = lines()
    before = rows()
    lanes = probe("timeline.lanesOrder.length")

    section("the key is ⌘D")
    check("bound to ⌘D, which Qt spells Ctrl+D", probe('Keymap.sequence("duplicate")') == "Ctrl+D")
    check("listed on the board with the timeline's keys",
          probe('Keymap.actions.filter((a) => a.id === "duplicate").map((a) => a.where).join()') == "Timeline")
    # The caret half of the gate is not asked here: whether a windowless
    # window gives the code pane the focus is not this test's business.
    check("free while the keyboard board is closed", probe('keyFree("duplicate")') is True)

    section("the line is copied under the original, with a new name")
    tell("select", "name=square")
    check("it says it did", probe("app.duplicateSelected()") is True)
    now = lines()
    check(f"the copy is the next line ({now[7]})",
          now[7] == "square2 = Square(side=1, fillColor=BLUE_C).position(x=-2).wait(0.5).fadeIn()")
    check("and every other line is what it was", now[:7] + now[8:] == original)
    check(f"the code pane names the copy ({probe(SAID)})", str(probe(SAID)).startswith("square2 under square"))

    after = rows()
    check("the re-run scene makes one element more", len(after) == len(before) + 1)
    check("the copy is on screen exactly when the original is",
          "square2" in after and (after["square2"]["from"], after["square2"]["to"]) == (before["square"]["from"], before["square"]["to"]))
    check(f"on a lane of its own ({lanes} → {probe('timeline.lanesOrder.length')})",
          probe("timeline.lanesOrder.length") == lanes + 1)
    selected = tell("state").get("selected") or {}
    check(f"and it is the copy that is selected now ({selected.get('name')})", selected.get("name") == "square2")

    section("twice, and the name counts on")
    probe("app.duplicateSelected()")
    check(f"the copy of square2 is square3, under it ({lines()[8]})", lines()[8].startswith("square3 = Square("))

    section("⌘Z takes a copy back in one step")
    probe("source.undo()")
    check("one undo, one copy gone", lines() == now)
    probe("source.undo()")
    check("a second, and the buffer is the fixture again", lines() == original)
    probe("app.executeScene()")

    section("a line it cannot copy is refused, and the reason is said")
    tell("select", "name=pair")
    check("it says it did not", probe("app.duplicateSelected()") is False)
    check("the buffer is untouched", lines() == original)
    check(f"and the code pane says why ({probe(SAID)})", "more than one statement" in str(probe(SAID)))

    with open(SCENE) as onDisk:
        check("the fixture on disk is what it was", onDisk.read().split("\n") == original[1:])

    tell("quit")
    editor.wait(timeout=10)
finally:
    if editor.poll() is None:
        editor.kill()
    for path in (SOCKET, log.name, dock.name, shot.name):
        if os.path.exists(path):
            os.unlink(path)

summary()
