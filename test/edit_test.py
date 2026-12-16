#!/usr/bin/env python3

"""
Assertion-based tests for `videocode/edit.py` — the layer every gesture in the
editor writes through. What it guarantees is narrow and absolute: the value asked
for changes, and NOTHING else in the file does.
Run directly: `python3 test/edit_test.py`
"""

import sys

sys.path.insert(0, ".")
sys.path.insert(0, "test")
from helpers import check, section, summary

from videocode.edit import (
    argumentSpan,
    constantOffer,
    callLine,
    duplicateSpan,
    findCalls,
    positionalSpan,
    readPositional,
    readArgument,
    removeArgument,
    removeCallSpan,
    removeElementsSpan,
    setArgument,
    waitLinkSpan,
)

SOURCE = '''#!/usr/bin/env python3

from videocode import *

square = Square(side=1.5, fillColor=BLUE_C).position(x=-1)
clip = Video("shot.mp4", startFrame=10)  # keep the comment

wait(0.3)

Group(square, circle).rotateBy(180, duration=1.5).scaleTo(0.5, duration=0.5)
'''


def line(source: str, number: int) -> str:
    return source.splitlines()[number - 1]


def untouched(before: str, after: str, except_: int) -> bool:
    """Every line but one is byte for byte what it was."""
    a, b = before.splitlines(), after.splitlines()
    if len(a) != len(b):
        return False
    return all(x == y for i, (x, y) in enumerate(zip(a, b), start=1) if i != except_)


# ── Reading a chain ─────────────────────────────────────────────────────────
section("findCalls — a chain, in the order it is written")
check("three links, left to right", findCalls(SOURCE, 10) == ["Group", "rotateBy", "scaleTo"])
check("a line with one call", findCalls(SOURCE, 8) == ["wait"])
check("a line with none", findCalls(SOURCE, 2) == [])

section("readArgument — the text, not the value")
check("rotateBy's duration", readArgument(SOURCE, 10, "rotateBy", "duration") == "1.5")
check("scaleTo's own duration", readArgument(SOURCE, 10, "scaleTo", "duration") == "0.5")
check("an argument that is not written", readArgument(SOURCE, 10, "rotateBy", "easing") is None)
check("a call that is not there", readArgument(SOURCE, 10, "moveBy", "x") is None)

# ── Writing ────────────────────────────────────────────────────────────────
section("setArgument — replacing a value")
edit = setArgument(SOURCE, 10, "rotateBy", "duration", "2.0")
check("it changed", edit.changed)
check("the right link of the chain", "rotateBy(180, duration=2.0)" in line(edit.source, 10))
check("the other link kept its own", "scaleTo(0.5, duration=0.5)" in line(edit.source, 10))
check("every other line is untouched", untouched(SOURCE, edit.source, 10))

section("setArgument — adding one that was not there")
edit = setArgument(SOURCE, 6, "Video", "endFrame", "240")
check("written inside the call", 'Video("shot.mp4", startFrame=10, endFrame=240)' in line(edit.source, 6))
check("the trailing comment survives", line(edit.source, 6).endswith("# keep the comment"))
check("every other line is untouched", untouched(SOURCE, edit.source, 6))

section("setArgument — a call with nothing in it yet")
bare = "square.moveBy()\n"
edit = setArgument(bare, 1, "moveBy", "x", "-1")
check("no stray separator", edit.source == "square.moveBy(x=-1)\n")

section("setArgument — the same value is not an edit")
edit = setArgument(SOURCE, 10, "rotateBy", "duration", "1.5")
check("nothing to do", not edit.changed and edit.source == SOURCE)

section("setArgument — a call that is not on that line")
edit = setArgument(SOURCE, 10, "moveBy", "x", "1")
check("refused rather than guessed", not edit.changed and edit.source == SOURCE)
check("and it says why", "no call named" in edit.message)

section("removeArgument — back to the default")
edit = removeArgument(SOURCE, 6, "Video", "startFrame")
check("the argument is gone", 'Video("shot.mp4")' in line(edit.source, 6))
check("no dangling comma", ", )" not in line(edit.source, 6) and "(, " not in line(edit.source, 6))
check("every other line is untouched", untouched(SOURCE, edit.source, 6))

edit = removeArgument(SOURCE, 10, "scaleTo", "duration")
check("removing the only argument of a link", "scaleTo(0.5)" in line(edit.source, 10))

section("callLine — finding a call by name")
check("the Video", callLine(SOURCE, "Video") == 6)
check("the first wait", callLine(SOURCE, "wait") == 8)
check("one that is not there", callLine(SOURCE, "nope") == 0)

# ── What a gesture actually does, end to end ───────────────────────────────
section("a gesture: trimming a video writes its frame range")
trimmed = setArgument(SOURCE, 6, "Video", "startFrame", "30").source
trimmed = setArgument(trimmed, 6, "Video", "endFrame", "300").source
check("both ends written", 'Video("shot.mp4", startFrame=30, endFrame=300)' in line(trimmed, 6))
check("the file still parses", isinstance(compile(trimmed, "scene.py", "exec"), object))
check("nothing else moved", untouched(SOURCE, trimmed, 6))

section("a gesture: moving an effect writes its start")
moved = setArgument(SOURCE, 10, "scaleTo", "start", "0.8").source
check("start added to the right link", "scaleTo(0.5, duration=0.5, start=0.8)" in line(moved, 10))
check("the file still parses", isinstance(compile(moved, "scene.py", "exec"), object))

section("argumentSpan — the same edit, as a range the editor can apply")
span = argumentSpan(SOURCE, 10, "rotateBy", "duration", "2.0")
check("a span was given", span is not None)
if span is not None:
    start, end, text = span
    check("splicing it gives the same file", SOURCE[:start] + text + SOURCE[end:] == setArgument(SOURCE, 10, "rotateBy", "duration", "2.0").source)
    check("it replaces the value, nothing more", SOURCE[start:end] == "1.5" and text == "2.0")

span = argumentSpan(SOURCE, 6, "Video", "endFrame", "240")
check("adding one is an insertion", span is not None and span[0] == span[1])
if span is not None:
    start, end, text = span
    check("with its own separator", text == ", endFrame=240")
    check("splicing it gives the same file", SOURCE[:start] + text + SOURCE[end:] == setArgument(SOURCE, 6, "Video", "endFrame", "240").source)

check("the same value is no span at all", argumentSpan(SOURCE, 10, "rotateBy", "duration", "1.5") is None)
check("a call that is not there is refused", argumentSpan(SOURCE, 10, "moveBy", "x", "1") is None)

section("argumentSpan — a name the line gives by position is rewritten there")
span = argumentSpan(SOURCE, 6, "Video", "filepath", '"take2.mp4"', index=0)
check("a span was given", span is not None)
if span is not None:
    start, end, text = span
    check("it replaces the file, nothing more", SOURCE[start:end] == '"shot.mp4"' and text == '"take2.mp4"')
    edited = SOURCE[:start] + text + SOURCE[end:]
    check("no second filepath is added", line(edited, 6) == 'clip = Video("take2.mp4", startFrame=10)  # keep the comment')
    check("every other line is untouched", untouched(SOURCE, edited, 6))

span = argumentSpan(SOURCE, 10, "rotateBy", "degree", "90", index=0)
check("an effect's positional argument too", span is not None and SOURCE[span[0]:span[1]] == "180" and span[2] == "90")
check("the same value is no span at all", argumentSpan(SOURCE, 6, "Video", "filepath", '"shot.mp4"', index=0) is None)
check("a keyword written on the line still wins",
      argumentSpan(SOURCE, 6, "Video", "startFrame", "20", index=0) == (SOURCE.index("10)"), SOURCE.index("10)") + 2, "20"))
check("a slot the line does not fill is added by name",
      argumentSpan(SOURCE, 6, "Video", "cuts", "[]", index=1) == (SOURCE.index(")  # keep"), SOURCE.index(")  # keep"), ", cuts=[]"))
check("a name is still kept", isinstance(argumentSpan("wait(PAUSE)\n", 1, "wait", "duration", "0.5", index=0), str))
check("no slot is counted behind a *rest",
      argumentSpan("f(*rest, 1)\n", 1, "f", "b", "2", index=1) == (10, 10, ", b=2"))

section("parameterSlot — where a name stands without its name")
from videocode.serialize import parameterSlot

check("Text's text is its first slot", parameterSlot("", "Text", "text") == 0)
check("a later parameter keeps its place", parameterSlot("", "Video", "width") == 5)
check("a method of the owner, self not counted", parameterSlot("Circle", "rotateBy", "degree") == 0)
check("a keyword-only one has no slot", parameterSlot("Circle", "rotateBy", "duration") == -1)
check("a call nobody knows has no slot", parameterSlot("", "noSuchCall", "x") == -1)

section("broken source is refused, not mangled")
broken = "square = Square(side=\n"
edit = setArgument(broken, 1, "Square", "side", "2")
check("returned unchanged", edit.source == broken and not edit.changed)

# ── An argument with no name ───────────────────────────────────────────────
section("positionalSpan — `wait(0.3)` writes its seconds without a name")
span = positionalSpan(SOURCE, 8, "wait", 0, "0.6")
check("a span was given", span is not None)
if span is not None:
    start, end, text = span
    check("it replaces the number, nothing more", SOURCE[start:end] == "0.3" and text == "0.6")
    edited = SOURCE[:start] + text + SOURCE[end:]
    check("the line reads as written", line(edited, 8) == "wait(0.6)")
    check("every other line is untouched", untouched(SOURCE, edited, 8))

check("the same value is no span at all", positionalSpan(SOURCE, 8, "wait", 0, "0.3") is None)

empty = "wait()\n"
span = positionalSpan(empty, 1, "wait", 0, "0.5")
check("an argument that is not there yet is appended", span is not None)
if span is not None:
    start, end, text = span
    check("with no stray separator", empty[:start] + text + empty[end:] == "wait(0.5)\n")

check("a slot cannot be skipped", positionalSpan(empty, 1, "wait", 2, "0.5") is None)

section("a number may only replace a number — a name or an expression stays")
NAMED = "PAUSE_DELAY = 0.4\nrect.wait(PAUSE_DELAY).fadeIn(duration=SPEED * 2)\nwait(-0.5)\n"
kept = positionalSpan(NAMED, 2, "wait", 0, "0.5")
check("a positional name is refused, with the reason",
      kept == "PAUSE_DELAY is a name, not a number — change PAUSE_DELAY itself")
kept = argumentSpan(NAMED, 2, "fadeIn", "duration", "1.5")
check("a keyword expression is refused, with the reason",
      kept == "SPEED * 2 is written as an expression — edit the line itself")
edit = setArgument(NAMED, 2, "fadeIn", "duration", "1.5")
check("setArgument says the same and changes nothing", not edit.changed and edit.source == NAMED
      and edit.message == "SPEED * 2 is written as an expression — edit the line itself")
check("a negative number is still a number", isinstance(positionalSpan(NAMED, 3, "wait", 0, "0.5"), tuple))
check("a name may be written over a name", isinstance(positionalSpan(NAMED, 2, "wait", 0, "SLOW"), tuple))
check("a string is not a number either", isinstance(positionalSpan(SOURCE, 6, "Video", 0, "12"), str))

section("readPositional — an argument with no name, read back")
check("the file a Video was made from", readPositional(SOURCE, 6, "Video", 0) == '"shot.mp4"')
check("the seconds a wait was given", readPositional(SOURCE, 8, "wait", 0) == "0.3")
check("a slot nothing was written into", readPositional(SOURCE, 8, "wait", 1) is None)
check("a call that is not there", readPositional(SOURCE, 6, "Sound", 0) is None)

# ── Taking a call away ─────────────────────────────────────────────────────
section("removeCallSpan — a link in a chain loses only its link")
span = removeCallSpan(SOURCE, 10, "scaleTo")
check("a span was given", span is not None)
if span is not None:
    start, end, text = span
    edited = SOURCE[:start] + text + SOURCE[end:]
    check("the scale is gone", line(edited, 10) == "Group(square, circle).rotateBy(180, duration=1.5)")
    check("the file still parses", isinstance(compile(edited, "scene.py", "exec"), object))
    check("every other line is untouched", untouched(SOURCE, edited, 10))

span = removeCallSpan(SOURCE, 10, "rotateBy")
check("the middle link goes too, and only it", span is not None)
if span is not None:
    start, end, text = span
    edited = SOURCE[:start] + text + SOURCE[end:]
    check("what is left is the rest of the chain",
          line(edited, 10) == "Group(square, circle).scaleTo(0.5, duration=0.5)")

section("removeCallSpan — a statement of its own takes its line")
alone = "square = Square(side=1)\nsquare.fadeIn()\nsquare.moveBy(x=1)\n"
span = removeCallSpan(alone, 2, "fadeIn")
check("a span was given", span is not None)
if span is not None:
    start, end, text = span
    edited = alone[:start] + text + alone[end:]
    check("the line went with it, newline included",
          edited == "square = Square(side=1)\nsquare.moveBy(x=1)\n")
    check("no bare name left behind", "square\n" not in edited)

section("removeCallSpan — what it refuses")
check("a call that is not there", removeCallSpan(SOURCE, 10, "moveBy") is None)
check("the call that MADE the element", removeCallSpan(SOURCE, 5, "Square") is None)
check("broken source", removeCallSpan("square.fadeIn(\n", 1, "fadeIn") is None)

# ── Moving a clip ──────────────────────────────────────────────────────────
def moved(source: str, number: int, calls: list[str], seconds: float) -> str:
    """The line after the move, or the refusal itself when there is one."""
    span = waitLinkSpan(source, number, calls, seconds)
    if not isinstance(span, tuple):
        return repr(span)
    start, end, text = span
    edited = source[:start] + text + source[end:]
    compile(edited, "scene.py", "exec")
    return line(edited, number) if untouched(source, edited, number) else "another line moved"


MOVES = """PAUSE = 0.5
title = Text("Bonjour à tous").fadeIn()
square = Square(side=1).opacity(0).scaleTo(2).rotateBy(90)
late = Circle(radius=1).wait(0.5).fadeIn()
named = Circle(radius=1).wait(PAUSE).fadeIn()
square.fadeIn().wait(1).fadeOut()
Square(side=1).fadeIn()
label = (Text("multi")
         .fadeIn())
"""

section("waitLinkSpan — a chain with no wait gains one, in front of what takes time")
check("straight after the constructor when the first link is the timed one — accents before it included",
      moved(MOVES, 2, ["fadeIn"], 0.5) == 'title = Text("Bonjour à tous").wait(0.5).fadeIn()')
check("AFTER a link written on a frame: `.opacity(0)` must not wait",
      moved(MOVES, 3, ["scaleTo", "rotateBy"], 1) == "square = Square(side=1).opacity(0).wait(1).scaleTo(2).rotateBy(90)")
check("the leftmost timed link, whatever order they are named in",
      moved(MOVES, 3, ["rotateBy", "scaleTo"], 1) == moved(MOVES, 3, ["scaleTo", "rotateBy"], 1))
check("a statement with nothing on its left",
      moved(MOVES, 7, ["fadeIn"], 1.25) == "Square(side=1).wait(1.25).fadeIn()")
check("a statement about a name", moved(MOVES, 6, ["fadeIn"], 2) == "square.wait(2).fadeIn().wait(1).fadeOut()")
check("a chain broken over two lines", moved(MOVES, 8, ["fadeIn"], 0.3) == 'label = (Text("multi").wait(0.3)')
check("written the way a person types it: 1, not 1.0", ".wait(1)." in moved(MOVES, 3, ["scaleTo"], 1.0))

section("waitLinkSpan — a wait already there is the same decision: its number changes")
check("later", moved(MOVES, 4, ["fadeIn"], 0.2) == "late = Circle(radius=1).wait(0.7).fadeIn()")
check("sooner", moved(MOVES, 4, ["fadeIn"], -0.3) == "late = Circle(radius=1).wait(0.2).fadeIn()")
check("at zero the link goes — `.wait(0)` says nothing",
      moved(MOVES, 4, ["fadeIn"], -0.5) == "late = Circle(radius=1).fadeIn()")
check("a frame or two past zero is still zero — the edge snaps to what is SEEN, a frame after the fade starts",
      moved(MOVES, 4, ["fadeIn"], -0.56) == "late = Circle(radius=1).fadeIn()")
check("only the wait IN FRONT of the timed link: the hold between a fade in and a fade out is not it",
      moved(MOVES, 6, ["fadeOut"], 0.5) == "square.fadeIn().wait(1.5).fadeOut()")

section("waitLinkSpan — what it refuses, in words")
check("more than the wait holds", moved(MOVES, 4, ["fadeIn"], -0.7).startswith("'nothing but 0.5s of .wait() to give back on line 4"))
check("sooner, with no wait to shorten", moved(MOVES, 2, ["fadeIn"], -0.5).startswith("'nothing to shorten: no .wait() in front of fadeIn()"))
check("a name keeps its name", moved(MOVES, 5, ["fadeIn"], 0.5) == repr("PAUSE is a name, not a number — change PAUSE itself"))
check("and the shell can offer the name's own line instead", constantOffer(MOVES, 5, "wait", 0, "1") == ("PAUSE", 8, 11, "1", 1))
check("a line that holds no chain", waitLinkSpan(MOVES, 1, ["fadeIn"], 0.5) is None)
check("a chain with none of those calls", waitLinkSpan(MOVES, 2, ["moveBy"], 0.5) is None)
check("a line the file does not have — it belongs to another file", waitLinkSpan(MOVES, 40, ["fadeIn"], 0.5) is None)
check("broken source", waitLinkSpan("title = Text(\n", 1, ["fadeIn"], 0.5) is None)

# ── Removing clips ─────────────────────────────────────────────────────────
def removed(source: str, made: list[tuple[int, str]]) -> str:
    """The scene once those elements are gone, or the refusal itself."""
    span = removeElementsSpan(source, made)
    if not isinstance(span, tuple):
        return repr(span)
    start, end, text = span
    edited = source[:start] + text + source[end:]
    compile(edited, "scene.py", "exec")
    return edited


CLIPS = """from videocode import *

title = Text("Hello").fadeIn()
square = Square(side=1).opacity(0)
square.wait(1).fadeIn()  # comes in late
wait(2)
square.hide(start=1.5)
Circle(radius=0.5).fadeIn()
label = (Text("two")
         .fadeIn())
title.fadeOut()"""

section("removeElementsSpan — a clip goes with every line about it")
check("the line that makes it, and each line that starts from its name, comment included",
      removed(CLIPS, [(4, "square")]) == CLIPS.replace(
          "square = Square(side=1).opacity(0)\nsquare.wait(1).fadeIn()  # comes in late\n", "").replace(
          "square.hide(start=1.5)\n", ""))
check("a line about it that is the file's last, with no newline after it",
      removed(CLIPS, [(3, "title")]) == CLIPS.replace('title = Text("Hello").fadeIn()\n', "").replace("\ntitle.fadeOut()", "\n"))
check("one with no name: its own line and nothing else",
      removed(CLIPS, [(8, "Circle")]) == CLIPS.replace("Circle(radius=0.5).fadeIn()\n", ""))
check("made over two lines, asked by either",
      removed(CLIPS, [(10, "label")]) == removed(CLIPS, [(9, "label")]) == CLIPS.replace('label = (Text("two")\n         .fadeIn())\n', ""))
check("several at once, and what stays between them stays",
      removed(CLIPS, [(8, "Circle"), (3, "title")])
      == CLIPS.replace('title = Text("Hello").fadeIn()\n', "").replace("Circle(radius=0.5).fadeIn()\n", "").replace("\ntitle.fadeOut()", "\n"))
check("the same clip asked twice goes once", removed(CLIPS, [(8, "Circle"), (8, "Circle")]) == removed(CLIPS, [(8, "Circle")]))
span = removeElementsSpan(CLIPS, [(4, "square")])
check("one span, from the first line that goes to the end of the last",
      span == (CLIPS.index("square ="), CLIPS.index("Circle("), CLIPS[CLIPS.index("wait(2)") : CLIPS.index("square.hide")]))

LINKED = 'a = Square()\nb = Circle()\nb.nextTo(a)\nc = Text("à").fadeIn()  # é\nc.nextTo(a)\n'
section("removeElementsSpan — what it refuses, in words")
check("a line that stays still reads its name — the first such line is named",
      removed(LINKED, [(1, "a")]) == repr("line 3 still uses a — nothing removed"))
check("unless that line goes too: both picked",
      removed(LINKED, [(1, "a"), (2, "b"), (4, "c")]) == "")
check("an accent on a line that goes, and the comment after it", removed(LINKED, [(4, "c"), (2, "b"), (1, "a")]) == "")
check("a name given to two things", removed("s = Square()\ns = Circle()\n", [(1, "s")]) == repr("line 2 still uses s — nothing removed"))
check("made inside another call", removed("g = Group(Square())\n", [(1, "Square")]) == repr("line 1 does not make Square on its own — take it out by hand"))
check("made in a loop", removed("for i in range(3):\n    Square().fadeIn()\n", [(2, "Square")]).startswith("'line 2 does not make Square"))
check("a line that holds nothing", removed(CLIPS, [(2, "title")]).startswith("'line 2 does not make title"))
check("a statement about a name does not make it", removed(CLIPS, [(5, "square")]).startswith("'line 5 does not make square"))
check("a line that goes holds a statement that stays",
      removed("s = Square()\nwait(1); s.fadeIn()\n", [(1, "s")]) == repr("line 2 holds another statement too — take it out by hand"))
check("and the other way round", removed("s = Square()\ns.fadeIn(); wait(1)\n", [(1, "s")]).startswith("'line 2 holds another"))
check("nothing asked", removeElementsSpan(CLIPS, []) is None)
check("broken source", removeElementsSpan("s = Square(\n", [(1, "s")]) is None)

# ── Accents ────────────────────────────────────────────────────────────────
section("non-ASCII on the line — bytes are not characters")
ACCENTED = 'titre = Text("Bonjour à tous", fontSize=1).fadeIn(duration=0.4)\nwait(0.3)  # à\n'

edit = setArgument(ACCENTED, 1, "Text", "fontSize", "2")
check("the value changes, not the bracket after it",
      edit.source == 'titre = Text("Bonjour à tous", fontSize=2).fadeIn(duration=0.4)\nwait(0.3)  # à\n')
check("the file still parses", isinstance(compile(edit.source, "scene.py", "exec"), object))

check("a value read past an accent", readArgument(ACCENTED, 1, "fadeIn", "duration") == "0.4")
check("a positional read past an accent", readPositional(ACCENTED, 1, "Text", 0) == '"Bonjour à tous"')

span = argumentSpan(ACCENTED, 1, "fadeIn", "duration", "1.5")
check("the span is in characters, not bytes", span == (59, 62, "1.5"))
if span is not None:
    start, end, text = span
    spliced = ACCENTED[:start] + text + ACCENTED[end:]
    check("splicing it gives what the gesture meant",
          spliced == 'titre = Text("Bonjour à tous", fontSize=1).fadeIn(duration=1.5)\nwait(0.3)  # à\n')
    check("the file still parses", isinstance(compile(spliced, "scene.py", "exec"), object))

span = removeCallSpan(ACCENTED, 1, "fadeIn")
check("a span was given", span is not None)
if span is not None:
    start, end, text = span
    check("the link goes whole, dot included",
          ACCENTED[:start] + text + ACCENTED[end:] == 'titre = Text("Bonjour à tous", fontSize=1)\nwait(0.3)  # à\n')

check("an argument taken out leaves empty brackets",
      removeArgument(ACCENTED, 1, "fadeIn", "duration").source.splitlines()[0].endswith(".fadeIn()"))

# An accent AFTER the value it is not part of must not move it either: the
# comment on line 2 is the case that would hide a fix that just shifted lines.
check("an accent later on the line changes nothing",
      positionalSpan(ACCENTED, 2, "wait", 0, "0.5") == (69, 72, "0.5"))

# Four UTF-8 bytes for one character. Spans come out in Python code points —
# the editor's document counts UTF-16 units, so an astral character is still
# off by one there; that conversion belongs in `src/window/Editor.cpp`.
astral = 'Text("🙂 hi", fontSize=1)\n'
check("an astral character counts as one", argumentSpan(astral, 1, "Text", "fontSize", "2") == (22, 23, "2"))

# ── summary ────────────────────────────────────────────────────────────────

section("the edit a refusal leaves open — the constant's own line")
# A gesture may not write a number over a name. The one edit it MAY offer is
# the name's own: the person aimed at a value they had given a name, and the
# line that gives it is the only place changing it means anything.
SHARED = (
    "PAUSE_DELAY = 0.4\n"
    "SPEED = 2\n"
    "\n"
    "def build():\n"
    "    INSIDE = 3\n"
    "    rect.wait(INSIDE)\n"
    "\n"
    "rect.wait(PAUSE_DELAY)\n"
    "rect.fadeIn(duration=PAUSE_DELAY)\n"
    "rect.moveBy(x=1, duration=SPEED * 2)\n"
)

offer = constantOffer(SHARED, 8, "wait", 0, "0.5")
check("a positional name offers its own line", offer is not None and offer[0] == "PAUSE_DELAY")
assert offer is not None
name, start, end, text, uses = offer
check("with the span of the NUMBER, not of the name", SHARED[start:end] == "0.4")
check(f"and how many lines read it ({uses})", uses == 2)
check("splicing it changes the constant and nothing else",
      SHARED[:start] + text + SHARED[end:] == SHARED.replace("PAUSE_DELAY = 0.4", "PAUSE_DELAY = 0.5"))

check("a keyword name offers the same line",
      constantOffer(SHARED, 9, "fadeIn", "duration", "1.5") == ("PAUSE_DELAY", start, end, "1.5", 2))
check("an expression is nobody's constant", constantOffer(SHARED, 10, "moveBy", "duration", "3") is None)
check("a name assigned inside a function is not the file's to change",
      constantOffer(SHARED, 6, "wait", 0, "0.5") is None)
check("nothing is offered for a value that is not a number",
      constantOffer(SHARED, 8, "wait", 0, "SLOW") is None)
check("nor for a call that is not there", constantOffer(SHARED, 2, "wait", 0, "0.5") is None)


# ── ⌘D: the line that made an element, written again under it ─────────────
def duplicated(source: str, number: int) -> str | None:
    span = duplicateSpan(source, number)
    if not isinstance(span, tuple):
        return None
    start, end, text = span
    return source[:start] + text + source[end:]


section("duplicateSpan — the copy goes right under, with a name of its own")
after = duplicated(SOURCE, 5)
check("an insertion, not a rewrite", isinstance(duplicateSpan(SOURCE, 5), tuple) and duplicateSpan(SOURCE, 5)[0] == duplicateSpan(SOURCE, 5)[1])
check("the copy is the next line, chain and all",
      after is not None and line(after, 6) == "square2 = Square(side=1.5, fillColor=BLUE_C).position(x=-1)")
check("the original and every other line are what they were",
      after is not None and after.splitlines()[:5] + after.splitlines()[6:] == SOURCE.splitlines())
after = duplicated(SOURCE, 6)
check("a trailing comment comes with its line",
      after is not None and line(after, 7) == 'clip2 = Video("shot.mp4", startFrame=10)  # keep the comment')

taken = "title = Text('a')\ntitle2 = Text('b')\ntitle3 = 1\n"
after = duplicated(taken, 1)
check("a name already used is skipped", after is not None and line(after, 2) == "title4 = Text('a')")
after = duplicated(taken, 2)
check("a number on the name is counted on from, not doubled", after is not None and line(after, 3) == "title4 = Text('b')")
check("a name read anywhere counts as taken — not just one assigned",
      (lambda a: a is not None and line(a, 2) == "dot3 = Circle()")(duplicated("dot = Circle()\nGroup(dot2)\n", 1)))

check("so does a function, its argument, or an import alias",
      (lambda a: a is not None and line(a, 5) == "dot5 = Circle()")(
          duplicated("def dot2(dot3):\n    pass\nimport math as dot4\ndot = Circle()\n", 4)))

multi = "box = Square(\n    side=1,\n).fadeIn()\nwait(1)\n"
check("a statement over several lines is copied whole, from any of them",
      duplicated(multi, 2) == "box = Square(\n    side=1,\n).fadeIn()\nbox2 = Square(\n    side=1,\n).fadeIn()\nwait(1)\n")
check("in a loop, the line inside it and not the loop",
      duplicated("for i in range(2):\n    dot = Circle()\n", 2) == "for i in range(2):\n    dot = Circle()\n    dot2 = Circle()\n")
check("the last line, with no newline of its own, is not glued onto",
      duplicated("dot = Circle()", 1) == "dot = Circle()\ndot2 = Circle()")
check("a statement that names nothing is copied as it is",
      duplicated("Circle().fadeIn()\n", 1) == "Circle().fadeIn()\nCircle().fadeIn()\n")
check("an annotated name is renamed like any other",
      duplicated("dot: Circle = Circle()\n", 1) == "dot: Circle = Circle()\ndot2: Circle = Circle()\n")

section("duplicateSpan — what it refuses")
check("a line shared with another statement says so",
      isinstance(duplicateSpan("a = Circle(); b = Square()\n", 1), str))
check("one value given to two names says so", isinstance(duplicateSpan("a = b = Circle()\n", 1), str))
check("unpacking says so", isinstance(duplicateSpan("a, b = Circle(), Square()\n", 1), str))
check("an annotation with no value makes nothing to copy", isinstance(duplicateSpan("dot: Circle\n", 1), str))
check("nor does one given to an attribute", isinstance(duplicateSpan("box.dot: Circle = Circle()\n", 1), str))
check("a block header says so", isinstance(duplicateSpan("for i in range(2):\n    pass\n", 1), str))
check("an empty line is nothing", duplicateSpan("a = Circle()\n\nb = Square()\n", 2) is None)
check("broken source is nothing", duplicateSpan("a = Circle(\n", 1) is None)
after = duplicated(ACCENTED, 1)
# The statement's end is measured in bytes by `ast`: counted wrong, the text
# after it would look like a second statement and the copy would be refused.
check("an accent on the line does not throw the copy off",
      after is not None and line(after, 2) == 'titre2 = Text("Bonjour à tous", fontSize=1).fadeIn(duration=0.4)')


summary()
