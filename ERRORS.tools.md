# video-code errors tied to tools

Project half of `~/.claude/ERRORS.tools.md` (same format): GateGuard hands a section over at the first matching call or prompt of a session run under `~/self/video-code`, before the global sections. Was `CLAUDE.md` and `ERRORS.md` until 30/11/2026, pasted whole at every session start. Bash triggers match inside the command only (`"command": "…`), never its description.

## video-code board
when: Edit|Write|MultiEdit ~ "file_path": "[^"]*video-code/
when: apply_patch ~ \*\*\* (?:Update|Add|Delete) File: 
when: Artifact ~ board
when: Bash ~ "command": "(?:\\.|[^"\\])*?board_issues\.py
when: prompt ~ (?i)\b(?:board|tableau|in progress|needs your check|won'?t do|to ?do)\b
hit: Edit {"file_path": "/Users/mr/self/video-code/videocode/context.py"}
hit: apply_patch {"command": "*** Begin Patch\n*** Update File: src/core/Engine.cpp\n"}
hit: Bash python3 docs/board_issues.py
hit: prompt what's on the board?
- There is one page Marius keeps open to know what is happening without asking: https://claude.ai/code/artifact/a80200f9-2f71-48e8-b59e-7a8d6353e3ca
- Its source is `docs/board.html`, tracked in this repo. Edit that file, then publish it to the URL above with the Artifact tool (pass the URL as `url` when the current conversation is not the one that first published it).
- Update it as the state changes, not at the end of a session. It is how he sees what is going on; a board that is right once a day is a board he has to ask about, which is the thing it exists to stop.
- Work starts on something → it moves to **In progress**.
- Work lands → its row leaves the board; the commit is the record.
- Something is finished but only a person can judge it (a real mouse, a real keyboard, an eye on a picture) → it goes to **Needs your check**, and it stays there until he says otherwise.
- Something is decided against → it goes to **Won't do**, with the reason in the right-hand column. That column is the point of the section: it stops the same idea being proposed again in six months.
- A new item appears → it joins the right **To do** group. The groups are split by what BLOCKS them, not by theme, because that is what decides what to pick up next.
- Keep the counts in the header true, and the timestamp current.
- After every edit, run `python3 docs/board_issues.py`: it gives a new row its GitHub issue (written back as `data-issue`), and closes the issue of a row whose fix is on main (`data-fix`, or the SHA in its meta) or that moved to **Won't do**.

## video-code board layout
when: Edit|Write|MultiEdit ~ "file_path": "[^"]*docs/(?:board\.html|FEATURES_TODO\.md)
when: apply_patch ~ File: [^\\"]*docs/(?:board\.html|FEATURES_TODO\.md)
when: Artifact ~ board
when: prompt ~ (?i)\b(?:board|tableau|FEATURES_TODO)\b
hit: Edit {"file_path": "/Users/mr/self/video-code/docs/board.html"}
hit: apply_patch {"command": "*** Begin Patch\n*** Update File: docs/FEATURES_TODO.md\n"}
hit: Artifact {"url": "https://claude.ai/code/artifact/a80200f9", "file": "docs/board.html"}
- **Needs your check** is the wide card, two columns, rows grouped under a `li.grp` label by the feature they touch (timeline, engine, export, agent, keyboard). A new row joins its group, never the end of the list.
- The four sections are colour-coded and that mapping is fixed: orange for what needs him, blue for in progress, green for to do, red for won't do.
- The colour is on the card's border and title only: tinting the rows makes the identifiers and SHAs unreadable.
- Every row's `title=` attribute holds the one-sentence detail. The row itself stays one line: the page must fit one screen with no scrolling.
- `docs/FEATURES_TODO.md` is the long form of the same information: the numbers, the measurements, the designs that were rejected and why. The board is the view; that file is the record. Keep them agreeing.

## video-code issues and commits
when: Edit|Write|MultiEdit ~ "file_path": "[^"]*video-code/
when: apply_patch ~ \*\*\* (?:Update|Add|Delete) File: 
when: Bash ~ "command": "(?:\\.|[^"\\])*?\b(?:git\s+(?:commit|checkout\s+-b|switch\s+-c|branch|worktree\s+add)|gh\s+(?:issue|pr))\b
when: prompt ~ (?i)\b(?:issues?|commit|branch|tweak)\b
hit: Edit {"file_path": "/Users/mr/self/video-code/qml/VideoCode/Main.qml"}
hit: Bash git commit -m 'fix: timeline drag (#123)' -- qml/VideoCode/Main.qml
hit: Bash gh issue create --assignee @me --title x
hit: prompt small tweak: make the timeline taller
- Nothing is worked on without a GitHub issue, and no issue stays open once its work is on main.
- Work with a board row uses the row's issue (`data-issue`); `docs/board_issues.py` opens it and closes it.
- Work with no row (a tweak asked for in passing) gets its own issue before the first edit: `gh issue create --assignee @me`.
- Every commit names its issue in its subject, `(#123)`, so GitHub lists the commit on the issue.
- Work on a branch: the branch carries the issue's number (`feat/123-…`) and is linked on the issue.
- An issue is closed with a link to the commit or branch that settled it, never bare.
- Why: asked on 2026-10-02, after two changes went to main with no issue; the board script only covers what has a row.

## video-code goldens, digest and randomness
when: Edit|Write|MultiEdit ~ "file_path": "[^"]*(?:test/visual/|test/perf/digest|videocode/|videos/|scene\.py")
when: apply_patch ~ File: [^\\"]*(?:test/visual/|test/perf/digest|videocode/|videos/|scene\.py)
when: Bash ~ "command": "(?:\\.|[^"\\])*?(?:--update(?:-golden)?\b|\bdigest\.py\b|\bgolden\b|\brandom\.)
when: prompt ~ (?i)\b(?:golden|digest|random\w*|seeds?|al[ée]atoire)\b
hit: Edit {"file_path": "/Users/mr/self/video-code/test/visual/scenes/camera.py"}
hit: Write {"file_path": "/Users/mr/self/video-code/videocode/template/effect/scatter.py"}
hit: Bash python3 test/perf/digest.py
hit: Bash python3 test/visual/run.py --update-golden camera
hit: prompt the golden for camera fails, update it
- A golden image is only rewritten once a human has looked at it. Render the before and the after, put them side by side, and ask.
- The 50-scene bake digest stays unchanged unless the change is deliberate and said out loud. It has caught several mistakes that every other gate let through.
- Nothing a golden covers may draw an unseeded random number. A scene runs once per render, so a `random.uniform()` in it looks fine within one run and gives different pixels on the next: the golden starts failing for no reason and the digest starts lying.
- Both gates would then get turned off, which is the real cost. Any scene that needs scattering seeds its generator with a fixed number written in the scene, so the same file always draws the same picture.
- Checked on 2026-09-20: nothing in `videocode/`, the scenes or the templates draws a random number today, and no seed is set anywhere; the determinism is an accident, not a design, which is exactly why it is written down before someone needs one.
- Remotion hit this and answered with a seeded `random(seed)`; see `docs/VEILLE.md`.

## video-code tests
when: Edit|Write|MultiEdit ~ "file_path": "[^"]*video-code/(?:worktrees/[^/"]+/)?(?:src/|include/|qml/|videocode/|video\.py")
when: apply_patch ~ File: (?:src/|include/|qml/|videocode/|video\.py)
when: Bash ~ "command": "(?:\\.|[^"\\])*?(?:\bmake\b|\bcmake\b|run_tests\.sh|_test\.py\b)
when: prompt ~ (?i)\b(?:tests?|run_tests)\b
hit: Edit {"file_path": "/Users/mr/self/video-code/src/core/Engine.cpp"}
hit: Edit {"file_path": "/Users/mr/self/video-code/worktrees/video-code-459/qml/VideoCode/Main.qml"}
hit: apply_patch {"command": "*** Begin Patch\n*** Update File: videocode/context.py\n"}
hit: Bash ./test/run_tests.sh
hit: Bash make -j4
- `./test/run_tests.sh` runs the 77 assertion tests in `test/*_test.py`. It is pure Python, no build, and CI runs it in the fast gates, so it costs seconds, not a compile.
- A change is not done until the tests have run: run it at the end of any task that touched engine, QML or Python API code, and report what it printed. A `make` that links is not a passing test.
- Why: measured on 2026-09-20 over the whole transcript corpus, 18-08 to 20-09: 1158 builds against 64 test runs, and 13 of the defects that got caught were caught by Marius, from a screenshot, after the session had declared itself finished.

## video-code scenes, templates and effects
when: Edit|Write|MultiEdit ~ "file_path": "[^"]*(?:videos/|videocode/template/|videocode/context\.py|tutorial\.py|scene\.py"|test/visual/scenes/)
when: apply_patch ~ File: [^\\"]*(?:videos/|videocode/template/|videocode/context\.py|tutorial\.py|scene\.py|test/visual/scenes/)
when: Bash ~ "command": "(?:\\.|[^"\\])*?(?:--inspect\b|\bvideos/[^"\s]*\.py)
when: prompt ~ (?i)\b(?:templates?|effects?|popIn|waitOffset|cursor|entrances?|scenes?)\b
hit: Edit {"file_path": "/Users/mr/self/video-code/videos/lol/runes.py"}
hit: Bash ./video-code videos/seatbyseat/assembly.py --inspect
hit: prompt make a new template for the rune page
- 2026-10-12: Read `Context.cursor` as the scene's clock while writing a template (`videos/lol/runes.py`), from its use in `tutorial.py`, where it is read right after a `wait()`; it is the end of the last statement written, so a page laid out after a 10 s zoom scheduled its greys from second 10 and came out 110 s long, seen only because the frame count was printed. The clock a template starts from is `Context.waitOffset`, and a template's length is read in frames (`--inspect`) before its picture is looked at.
- 2026-10-13: Scheduled a label's pop with `apply(popIn(), start=at)` (`videos/seatbyseat/assembly.py`); `apply`'s `start` does not move an effect, which keeps its own clock, so the pop ran at second 0 while the label was hidden and the label then appeared whole, seen only when its width was measured at every frame. An effect's start goes in the effect (`popIn(start=at)`), and an entrance is checked by measuring the element on each frame of it, not on stills taken after it.

## video-code QML
when: Edit|Write|MultiEdit ~ "file_path": "[^"]*\.qml"
when: apply_patch ~ File: [^\\"]*\.qml
when: prompt ~ (?i)\b(?:qml|timeline)\b
hit: Edit {"file_path": "/Users/mr/self/video-code/qml/VideoCode/Main.qml"}
hit: apply_patch {"command": "*** Begin Patch\n*** Update File: qml/VideoCode/DockMenu.qml\n"}
hit: prompt the timeline is empty after my change
- 2026-10-15: Wrote `Array.prototype.flatMap` in Main.qml; Qt 6.11's QML engine has none, so the scene build threw and the timeline came up empty, seen on the first windowless capture. In QML JavaScript flatten with `[].concat(...list.map(f))`, and read the capture's log for a TypeError before its picture.
