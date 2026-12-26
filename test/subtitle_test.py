#!/usr/bin/env python3

"""
Assertion-based smoke tests for `Subtitles` (#79, "handle subtitles") —
verifies `.srt` parsing and that each cue line becomes a hidden `Text`
shown/hidden at the right timestamps.
Run directly: `python3 test/subtitle_test.py`
"""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, ".")
sys.path.insert(0, "test")
from helpers import check, section, summary

from videocode import Subtitles
from videocode.input.shape.text._SubtitleHelper import parseSRT

# ── parseSRT ─────────────────────────────────────────────────────────────────
section("parseSRT — reads cues with timestamps and text")
cues = parseSRT("test/test.srt")
check("two cues", len(cues) == 2)
check("first cue timing", cues[0].start == 1.0 and cues[0].end == 3.0)
check("first cue text", cues[0].text == "Hello, world!")
check("second cue timing", cues[1].start == 4.5 and cues[1].end == 7.25)
check("second cue multi-line text", cues[1].text == "This is a subtitle\nwith two lines")

section("parseSRT — reads an unnumbered cue followed by a numbered cue")
with TemporaryDirectory() as directory:
    path = Path(directory) / "mixed.srt"
    path.write_text(
        "00:00:01,250 --> 00:00:03,500\n"
        "Bonjour\n"
        "Ça va ?\n\n"
        "2\n"
        "00:00:04,000 --> 00:00:06,750\n"
        "Très bien.\n",
        encoding="utf-8",
    )
    cues = parseSRT(str(path))

check("both cues are present", len(cues) == 2)
check("unnumbered cue comes first", cues[0].start == 1.25 and cues[0].end == 3.5)
check("unnumbered cue keeps its line break", cues[0].text == "Bonjour\nÇa va ?")
check("numbered cue comes second", cues[1].start == 4.0 and cues[1].end == 6.75)
check("numbered cue text", cues[1].text == "Très bien.")

# ── Subtitles ────────────────────────────────────────────────────────────────
section("Subtitles — one Text per cue line, hidden outside its timing window")
sub = Subtitles("test/test.srt")
check("one Text per line (1 + 2)", len(sub.inputs) == 3)
check("all start hidden", all(t.meta.hidden for t in sub.inputs))

ys = [t.meta.position.y for t in sub.inputs]
check("multi-line cue stacks vertically", ys[1] != ys[2])
check("single-line cue shares the base y with the last line of cue 2", ys[0] == ys[2])

# ── markup ───────────────────────────────────────────────────────────────────
section("Subtitles — a cue's tags style the line instead of being drawn in it")
tagged = Subtitles("test/test_tags.srt")
check("`<i>Hello</i> world` is 10 letters, not 17", tagged.inputs[0].text == "Hello world" and len(tagged.inputs[0].inputs) == 10)
check("the italic run is the wrapped word", [l.italic for l in tagged.inputs[0].inputs] == [True] * 5 + [False] * 5)

# ── summary ──────────────────────────────────────────────────────────────────
summary()
