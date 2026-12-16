// Records the checkpoint demo videos and screenshots into docs/checkpoints/ (offline fake model).
//
// How to run (from the repo root):
//   1. Build the web app:          (cd forge/web && npm run build)
//   2. Start the API in fake mode:  FORGE_FAKE=1 uv run uvicorn forge.api:app --port 8000
//   3. Get Playwright (not a project dependency), either
//        cd forge/web && npm i --no-save playwright && npx playwright install chromium
//      or point PLAYWRIGHT at an existing install:  PLAYWRIGHT=/path/to/node_modules/playwright
//   4. node forge/web/scripts/record-demo.mjs        (FORGE_URL overrides http://localhost:8000/forge/)
//   Optional: FFMPEG=/path/to/ffmpeg re-encodes the videos to small VP9 files (Playwright's raw videos are ~10 MB).
//   Playwright ships one: ~/.cache/ms-playwright/ffmpeg-*/ffmpeg-linux
//
// The cursor dot and captions are drawn by this script only, so the mouse shows up in the video.
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';

const { chromium } = await import(process.env.PLAYWRIGHT ? pathToFileURL(`${process.env.PLAYWRIGHT}/index.mjs`).href : 'playwright');
const BASE = process.env.FORGE_URL || 'http://localhost:8000/forge/';
const OUT = fileURLToPath(new URL('../../../docs/checkpoints/', import.meta.url));
const SIZE = { width: 1280, height: 800 };
fs.mkdirSync(OUT, { recursive: true });

// Demo-only overlay: a cursor dot that follows the real mouse, and a caption box.
const overlay = () => {
  addEventListener('DOMContentLoaded', () => {
    const css = document.createElement('style');
    css.textContent = `
      #demo-cursor { position: fixed; z-index: 9999; width: 22px; height: 22px; margin: -11px 0 0 -11px; border-radius: 50%;
        background: rgb(29 79 145 / 0.35); border: 2px solid #1d4f91; pointer-events: none; transition: transform 0.1s; left: -50px; }
      #demo-cursor.down { transform: scale(0.7); background: rgb(29 79 145 / 0.6); }
      #demo-caption { position: fixed; z-index: 9998; left: 50%; bottom: 18px; transform: translateX(-50%); max-width: 80%;
        background: #2a2118; color: #fbf7ec; font: 600 17px/1.4 system-ui, sans-serif; padding: 10px 18px; border-radius: 6px;
        box-shadow: 0 4px 14px rgb(0 0 0 / 0.3); pointer-events: none; }
      #demo-caption:empty { display: none; }`;
    document.head.append(css);
    const dot = Object.assign(document.createElement('div'), { id: 'demo-cursor' });
    const cap = Object.assign(document.createElement('div'), { id: 'demo-caption' });
    dot.setAttribute('aria-hidden', 'true');
    cap.setAttribute('aria-hidden', 'true');
    document.body.append(dot, cap);
    addEventListener('mousemove', (e) => { dot.style.left = `${e.clientX}px`; dot.style.top = `${e.clientY}px`; }, true);
    addEventListener('mousedown', () => dot.classList.add('down'), true);
    addEventListener('mouseup', () => dot.classList.remove('down'), true);
  });
};

async function start(name, initWorkspace) {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: SIZE, recordVideo: { dir: OUT, size: SIZE }, acceptDownloads: true });
  await context.addInitScript(overlay);
  if (initWorkspace) {
    await context.addInitScript((ws) => {
      if (!sessionStorage.getItem('archetype-forge-workspace')) sessionStorage.setItem('archetype-forge-workspace', ws);
    }, JSON.stringify(initWorkspace));
  }
  const page = await context.newPage();
  page.on('dialog', (d) => d.accept());
  const h = {
    page,
    wait: (ms) => page.waitForTimeout(ms),
    caption: (text) => page.evaluate((t) => { document.getElementById('demo-caption').textContent = t; }, text),
    scrollTo: async (locator, offset = 80) => {
      await page.evaluate(([y]) => scrollTo({ top: y, behavior: 'smooth' }),
        [await locator.evaluate((el, o) => el.getBoundingClientRect().top + scrollY - o, offset)]);
      await page.waitForTimeout(700);
    },
    glide: async (locator) => { // move the visible cursor to the element, then click
      await locator.scrollIntoViewIfNeeded();
      const b = await locator.boundingBox();
      await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2, { steps: 12 });
      await page.mouse.down();
      await page.mouse.up();
    },
    drag: async (from, to) => {
      const a = await from.boundingBox();
      const b = await to.boundingBox();
      await page.mouse.move(a.x + a.width / 2, a.y + a.height / 2, { steps: 10 });
      await page.mouse.down();
      await page.mouse.move(a.x + a.width / 2 + 8, a.y + a.height / 2 + 8, { steps: 3 });
      await page.mouse.move(b.x + b.width / 2, b.y + Math.min(60, b.height / 2), { steps: 25 });
      await page.waitForTimeout(250);
      return async () => { await page.mouse.up(); await page.waitForTimeout(400); };
    },
    type: async (locator, text) => { await h.glide(locator); await page.keyboard.type(text, { delay: 45 }); },
    shot: (file) => page.screenshot({ path: `${OUT}${file}` }),
    finish: async () => {
      await page.waitForTimeout(1500);
      const video = page.video();
      await context.close();
      await browser.close();
      const raw = await video.path();
      if (process.env.FFMPEG) {
        execFileSync(process.env.FFMPEG, ['-loglevel', 'error', '-y', '-i', raw, '-c:v', 'libvpx-vp9', '-crf', '36', '-b:v', '0',
          '-deadline', 'good', '-cpu-used', '4', '-row-mt', '1', '-an', `${OUT}${name}.webm`]);
        fs.rmSync(raw);
      } else fs.renameSync(raw, `${OUT}${name}.webm`);
      console.log('wrote', `${OUT}${name}.webm`);
    },
  };
  return h;
}

// ---- CHECKPOINT 0: the cast board ----
{
  const h = await start('checkpoint0-cast-board');
  const { page } = h;
  await page.goto(BASE);
  await page.getByRole('heading', { name: '1. Cast board' }).waitFor();
  await h.caption('Archetype Forge: build a cast by dragging archetype cards onto the board');
  await h.wait(2000);
  await h.scrollTo(page.locator('.palette'), 10);
  const board = page.locator('#cast-board');
  const handle = (label) => page.getByRole('button', { name: `Drag ${label} onto the cast board` });

  await h.caption('Mouse: drag a card by its handle and drop it on “Your cast”');
  for (const label of ['Hero', 'Shadow', 'Wise Old Man', 'Trickster']) {
    const drop = await h.drag(handle(label), board);
    if (label === 'Shadow') await h.shot('checkpoint0-1-mouse-drag.png');
    await drop();
  }

  await h.caption('Keyboard: Tab to a Drag button, Space to lift, ↓ to move onto the board, Space to drop');
  await handle('Divine Child').focus();
  await page.keyboard.press('Shift+Tab');
  await page.keyboard.press('Tab'); // a key press, so the focus ring shows as it would for a keyboard user
  await h.wait(1200);
  await page.keyboard.press('Space');
  await h.wait(900);
  await page.keyboard.press('ArrowDown');
  await h.wait(1200);
  await h.shot('checkpoint0-2-keyboard-drag.png');
  await page.keyboard.press('Space');
  await h.wait(1200);

  await h.caption('Give each character a real name (not “The Shadow”)');
  const names = page.locator('.cast-card input[id$="-name"]');
  await h.scrollTo(page.locator('.cast'), 120);
  for (const [i, n] of ['Mara', 'Corvin', 'Elias', 'Pip', 'Wren'].entries()) {
    if (i === 3) await h.scrollTo(names.nth(3), 200);
    await h.type(names.nth(i), n);
  }

  await h.caption('Open a character sheet to set desire, wound and relationships');
  await h.scrollTo(page.locator('.cast-card').first(), 20);
  await h.glide(page.locator('.cast-card summary').first());
  await h.wait(500);
  await h.type(page.locator('.cast-card textarea[id$="-desire"]').first(), 'To find her missing brother');
  await h.type(page.locator('.cast-card textarea[id$="-wound"]').first(), 'She let him sail alone');
  await h.scrollTo(page.locator('.cast-card textarea[id$="-rel"]').first(), 300);
  await h.type(page.locator('.cast-card textarea[id$="-rel"]').first(), 'Owes Corvin a debt she cannot pay');
  await h.wait(600);
  await h.caption('');
  await page.locator('#cast-board').screenshot({ path: `${OUT}checkpoint0-3-cast-with-sheet.png` });

  await h.caption('Remove a character you no longer need');
  const wren = page.getByRole('button', { name: 'Remove Wren from cast' });
  await h.scrollTo(wren, 300);
  await h.wait(500);
  await h.glide(wren);
  await h.wait(800);
  await h.caption('Four characters, ready for the arc planner');
  await h.scrollTo(page.locator('#cast-board'), 20);
  await h.finish();
}

// ---- Full flow: arc plan -> generate -> check -> miss link -> revise -> originality -> export ----
{
  const member = (id, name, archetype, fn, extra = {}) => ({
    id, name, archetype, function: fn, desire: '', wound: '', persona: '', shadow_trait: '', contradiction: '', relationships: [], ...extra,
  });
  const ws = {
    premise: 'A lighthouse keeper follows a map found in a bottle', heroId: 'c1', skeleton: 'campbell', encounters: [],
    inspiration: [], outline: null, fidelity: null, originality: null, revision: null, stale: false,
    cast: [member('c1', 'Mara', 'hero', 'hero', { desire: 'To find her missing brother', wound: 'She let him sail alone' }),
      member('c2', 'Corvin', 'shadow', 'villain'), member('c3', 'Elias', 'wise_old_man', 'donor'), member('c4', 'Pip', 'trickster', 'helper')],
  };
  const h = await start('full-flow', ws);
  const { page } = h;
  await page.goto(BASE);
  await page.getByRole('heading', { name: '2. Arc planner' }).waitFor();
  await h.caption('The cast is ready. Next, plan who the hero meets and how she reacts');
  await h.scrollTo(page.getByRole('heading', { name: '2. Arc planner' }), 20);
  await h.wait(800);

  const plan = [['Resists', 'Departure'], ['Accepts', 'Initiation'], ['Projects', 'Initiation'], ['Confronts', 'Return']];
  for (const [i, [reaction, phase]] of plan.entries()) {
    await h.glide(page.getByRole('button', { name: 'Add encounter' }));
    const card = page.locator('.encounter').nth(i);
    await card.scrollIntoViewIfNeeded();
    await h.glide(card.getByText(reaction, { exact: true }));
    await card.locator('select[id$="-phase"]').selectOption({ label: phase });
    await h.wait(300);
  }
  await h.caption('Generate drafts the outline (offline fake model in this recording)');
  await h.scrollTo(page.getByRole('heading', { name: '4. Generate' }), 20);
  await h.glide(page.getByRole('button', { name: 'Generate', exact: true }));
  await page.locator('.status').filter({ hasText: 'Outline ready' }).waitFor();
  await h.wait(600);
  await h.scrollTo(page.getByRole('heading', { name: '5. Outline' }), 20);
  await h.wait(1500);

  await h.caption('Check: a second model reads the outline blind and compares it with the plan');
  await h.scrollTo(page.locator('#s-fid'), 20);
  await h.glide(page.getByRole('button', { name: 'Check', exact: true }));
  await page.locator('.status').filter({ hasText: 'Check finished' }).waitFor();
  await h.scrollTo(page.locator('tr.miss'), 380);
  await h.caption('One miss: encounter 4 does not read as “Confronts”. Follow the link to its beat');
  await h.wait(1800);
  await h.glide(page.locator('tr.miss').getByRole('button', { name: /go to the beat/ }));
  await h.wait(2200);

  await h.caption('Revise rewrites only the beats tied to a miss, then checks again');
  await h.scrollTo(page.getByRole('button', { name: 'Revise misses' }), 400);
  await h.glide(page.getByRole('button', { name: 'Revise misses' }));
  await page.locator('.status').filter({ hasText: 'Revision finished' }).waitFor();
  await h.scrollTo(page.locator('#s-fid'), 20);
  await h.wait(1500);
  await h.scrollTo(page.locator('.rounds'), 200);
  await h.wait(1000);

  await h.caption('Originality: famous names and known plots, with the reasons');
  await h.glide(page.getByRole('button', { name: 'Check originality' }));
  await page.locator('.status').filter({ hasText: 'Originality check finished' }).waitFor();
  await h.scrollTo(page.locator('#s-orig'), 20);
  await h.wait(1800);

  await h.caption('Export the outline as Markdown');
  await page.evaluate(() => scrollTo({ top: 0, behavior: 'smooth' }));
  await h.wait(800);
  const download = page.waitForEvent('download');
  await h.glide(page.getByRole('button', { name: 'Export Markdown' }));
  const file = await download;
  await file.saveAs(`${OUT}full-flow-export.md`);
  await h.caption(`Downloaded ${file.suggestedFilename()}`);
  await h.finish();
}
