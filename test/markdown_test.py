#!/usr/bin/env python3

"""
Assertion-based smoke tests for `Markdown` (#76, "Markdown") —
verifies block-level parsing (headings, bullets, bold/italic paragraphs,
plain paragraphs) and that each block becomes a left-aligned `Text`.
Run directly: `python3 test/markdown_test.py`
"""

import os
import sys
import tempfile

sys.path.insert(0, ".")
sys.path.insert(0, "test")
from helpers import check, section, summary

from videocode import Markdown
from videocode.input.shape.text._MarkdownHelper import _toMarkup, parseMarkdown

# ── parseMarkdown ────────────────────────────────────────────────────────────
section("parseMarkdown — block-level parsing")
blocks = parseMarkdown("test/test.md", 0.4)
check("seven blocks", len(blocks) == 7)
check("h1 title text", blocks[0].text == "Title")
check("h1 bold + larger fontSize", blocks[0].bold and blocks[0].fontSize > 0.4)
check("h2 smaller than h1", blocks[1].fontSize < blocks[0].fontSize)
check("plain paragraph", blocks[2].text == "A plain paragraph." and not blocks[2].bold and not blocks[2].italic)
check("bullet items get a prefix", blocks[3].text == "• First item" and blocks[4].text == "• Second item")
check("bold paragraph", blocks[5].text == "Bold paragraph" and blocks[5].bold)
check("italic paragraph", blocks[6].text == "Italic paragraph" and blocks[6].italic)

# ── Markdown ─────────────────────────────────────────────────────────────────
section("Markdown — one Text per block, left-aligned, stacked vertically")
md = Markdown("test/test.md")
check("one Text per block (7)", len(md.inputs) == 7)
check("all left-aligned", all(t.meta.align.x == 0 for t in md.inputs))

ys = [t.meta.position.y for t in md.inputs]
check("blocks stack downward", all(ys[i] > ys[i + 1] for i in range(len(ys) - 1)))
check("bold/italic flags propagate", md.inputs[5].bold and md.inputs[6].italic)

# ── inline styling ───────────────────────────────────────────────────────────
section("parseMarkdown — inline **bold**/*italic* become markup, not asterisks")
check("inline bold", _toMarkup("Hello **bold**") == "Hello <b>bold</b>")
check("inline italic", _toMarkup("a *soft* word") == "a <i>soft</i> word")
check("both mixed in one line", _toMarkup("**b** and *i*") == "<b>b</b> and <i>i</i>")
check("a whole-line bold is still a block flag, untouched here", blocks[5].text == "Bold paragraph")

# ── inline styling through parseMarkdown ─────────────────────────────────────
section("parseMarkdown — inline emphasis survives block parsing")
with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as tmpFile:
    tmpFile.write("# A *soft* heading\n\n- a **loud** item\n")
    tmp = tmpFile.name
try:
    inlineBlocks = parseMarkdown(tmp, 0.4)
finally:
    os.unlink(tmp)
check("two blocks", len(inlineBlocks) == 2)
check("heading keeps italic tag and words", inlineBlocks[0].text == "A <i>soft</i> heading")
check("heading stays bold", inlineBlocks[0].bold and inlineBlocks[0].fontSize > 0.4)
check("bullet keeps bold tag and words", inlineBlocks[1].text == "• a <b>loud</b> item")
check("bullet keeps its prefix", inlineBlocks[1].text.startswith("• "))

# ── summary ──────────────────────────────────────────────────────────────────
summary()
