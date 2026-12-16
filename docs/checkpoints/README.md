# Checkpoint recordings

**These were recorded with the offline fake model (`FORGE_FAKE=1`), not real model output.** The outline text,
fidelity reports and originality results are deterministic stand-ins. The fake drafter leaves out the last planned
reaction on purpose, so the first Check shows one miss and Revise fixes it.

| File | What it shows |
|---|---|
| `checkpoint0-cast-board.webm` | CHECKPOINT 0, about 30 s. Four archetype cards dragged onto the cast with the mouse, one with the keyboard (Space to lift, Down arrow to move onto the board, Space to drop). Then real names, a desire, a wound and a relationship line, and one character removed. |
| `checkpoint0-1-mouse-drag.png` | A card mid-drag over the board ("drop to add"). |
| `checkpoint0-2-keyboard-drag.png` | A keyboard drag: the lifted card over the board, with the focus ring on the Drag button. |
| `checkpoint0-3-cast-with-sheet.png` | The cast board with one character sheet open. |
| `full-flow.webm` | About 35 s. Arc plan, Generate, Check (one miss), the miss link jumps to its beat, Revise, Originality, Export Markdown. |
| `full-flow-export.md` | The Markdown file downloaded at the end of `full-flow.webm`. |

The blue dot is the mouse pointer and the dark box is a caption. Both are drawn by the recording script only; they are
not part of the app.

## Re-record

From the repo root:

```sh
(cd forge/web && npm run build)
FORGE_FAKE=1 uv run uvicorn forge.api:app --port 8000      # in another terminal

# Playwright is not a project dependency. Either install it without saving:
(cd forge/web && npm i --no-save playwright && npx playwright install chromium)
node forge/web/scripts/record-demo.mjs
# ...or point at an existing install:
PLAYWRIGHT=/path/to/node_modules/playwright node forge/web/scripts/record-demo.mjs
```

Set `FFMPEG` to an ffmpeg binary to shrink the videos (raw Playwright videos are about 10 MB each; VP9 brings them to
2 to 3 MB). Playwright ships one at `~/.cache/ms-playwright/ffmpeg-*/ffmpeg-linux`. `FORGE_URL` changes the app address
(default `http://localhost:8000/forge/`).

Re-recorded on 2026-12-15 after D-025 and D-026, so the export shows `fake:` model names and the fake sheets' code
("carries mark no. 1") instead of a label. The videos are Playwright's raw output (about 5 MB each); this machine
had no ffmpeg with a vp8 decoder to shrink them. Re-record with `forge/web/scripts/record-demo.mjs`.
