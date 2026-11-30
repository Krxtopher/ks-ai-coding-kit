// Caption renderer: drives caption_page.html in headless Chrome. make_captions.py calls this;
// you rarely run it directly. Needs Node 18+ and Chrome or Chromium ($CHROME_PATH).
//
//   node render_captions.mjs measure caps.json style.json SIZE
//       Prints word widths, space, line height and cap height (px) at SIZE as JSON.
//
//   node render_captions.mjs render caps.json style.json W H FPS DURATION [SCALE]
//       Writes one transparent PNG per frame (W*SCALE x H*SCALE) to stdout, for
//       ffmpeg -f image2pipe -c:v png -i - . SCALE > 1 supersamples: downscale in ffmpeg.
//       Each phrase needs a "layout" (from place_captions.py).
//
// Frames are rendered one exact time at a time (__seek(t), then a screenshot), never in real
// time, so none can be dropped or doubled. Frames with no caption reuse one blank PNG.
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const [mode, capsPath, stylePath, ...rest] = process.argv.slice(2);
const fail = (m) => { process.stderr.write(`render_captions: ${m}\n`); process.exit(2); };
if (!['measure', 'render'].includes(mode) || !capsPath || !stylePath) {
  fail('usage: measure caps.json style.json SIZE | render caps.json style.json W H FPS DURATION [SCALE]');
}
const caps = JSON.parse(fs.readFileSync(capsPath, 'utf8'));
const style = JSON.parse(fs.readFileSync(stylePath, 'utf8'));
let W = 1920, H = 1080, FPS, DUR, SCALE = 1;
if (mode === 'render') {
  [W, H, FPS, DUR] = rest.slice(0, 4).map(Number);
  SCALE = Number(rest[4] || 1);
  if (![W, H, FPS, DUR, SCALE].every((v) => v > 0)) fail('render needs W H FPS DURATION [SCALE]');
}

const CHROME = process.env.CHROME_PATH;
if (!CHROME || !fs.existsSync(CHROME)) fail(`Chrome not found (CHROME_PATH=${CHROME || 'unset'})`);
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'video-captions-chrome-'));
const chrome = spawn(CHROME, [
  '--headless=new', '--remote-debugging-port=0', '--remote-debugging-address=127.0.0.1',
  `--user-data-dir=${profile}`, '--allow-file-access-from-files', '--hide-scrollbars', '--mute-audio',
  '--no-first-run', '--no-default-browser-check', '--force-color-profile=srgb', `--window-size=${W},${H}`,
  'about:blank',
], { stdio: 'ignore' });
const cleanup = () => { try { chrome.kill(); } catch {} try { fs.rmSync(profile, { recursive: true, force: true }); } catch {} };
process.on('exit', cleanup);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const within = (p, ms, what) => {
  let timer;
  const limit = new Promise(() => { timer = setTimeout(() => fail(`timed out: ${what}`), ms); });
  return Promise.race([p, limit]).finally(() => clearTimeout(timer));
};

// Chrome picks a free port and writes it to DevToolsActivePort in the profile.
let port;
for (let i = 0; i < 100 && !port; i++) {
  try { port = Number(fs.readFileSync(path.join(profile, 'DevToolsActivePort'), 'utf8').split('\n')[0]); }
  catch { await sleep(100); }
}
if (!port) fail('Chrome did not start. Inside an agent sandbox it usually has to run outside it.');
let target;
for (let i = 0; i < 50 && !target; i++) {
  try { target = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find((t) => t.type === 'page'); }
  catch { await sleep(100); }
}
if (!target) fail('could not connect to Chrome');

const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((r, j) => { ws.addEventListener('open', r); ws.addEventListener('error', j); });
let id = 0; const pending = new Map(); const events = {};
ws.addEventListener('message', (e) => {
  const m = JSON.parse(e.data);
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
  else if (m.method && events[m.method]) { events[m.method](m.params); delete events[m.method]; }
});
const send = (method, params = {}) => new Promise((r, j) => {
  const i = ++id; pending.set(i, (m) => (m.error ? j(new Error(`${method}: ${m.error.message}`)) : r(m.result)));
  ws.send(JSON.stringify({ id: i, method, params }));
});
const evaluate = async (expression) => {
  const r = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) fail(`page error: ${r.exceptionDetails.exception?.description || r.exceptionDetails.text}`);
  return r.result?.value;
};

await send('Page.enable');
await send('Emulation.setDeviceMetricsOverride', { width: W, height: H, deviceScaleFactor: SCALE, mobile: false });
await send('Emulation.setDefaultBackgroundColorOverride', { color: { r: 0, g: 0, b: 0, a: 0 } });
const loaded = new Promise((r) => { events['Page.loadEventFired'] = r; });
await send('Page.navigate', { url: pathToFileURL(path.join(HERE, 'caption_page.html')).href });
await within(loaded, 20000, 'page load');
const fontUrl = pathToFileURL(path.resolve(style.font)).href;
await within(evaluate(`window.__init(${JSON.stringify(caps)}, ${JSON.stringify(style)}, ${JSON.stringify(fontUrl)})`),
  20000, 'font load');

if (mode === 'measure') {
  process.stdout.write(JSON.stringify(await evaluate(`window.__measure(${Number(rest[0])})`)));
  ws.close(); process.exit(0);
}

const out = process.stdout;
const write = (buf) => new Promise((r) => (out.write(buf) ? r() : out.once('drain', r)));
out.on('error', () => process.exit(1));                  // ffmpeg went away
const shot = async () => Buffer.from((await send('Page.captureScreenshot', { format: 'png' })).data, 'base64');
const frames = Math.round(DUR * FPS);
let blank = null, last = Date.now();
const t0 = Date.now();
for (let n = 0; n < frames; n++) {
  const t = n / FPS;
  if (!(await evaluate(`window.__visible(${t})`))) {
    if (!blank) { await within(evaluate(`window.__seek(${t})`), 10000, `frame ${n}`); blank = await shot(); }
    await write(blank);
  } else {
    await within(evaluate(`window.__seek(${t})`), 10000, `frame ${n}`);
    await write(await shot());
  }
  if (Date.now() - last > 5000) {
    last = Date.now();
    const el = (last - t0) / 1000, eta = (el / (n + 1)) * (frames - n - 1);
    process.stderr.write(`  frame ${n + 1}/${frames}, about ${Math.ceil(eta)} s left\n`);
  }
}
process.stderr.write(`  ${frames} frames in ${((Date.now() - t0) / 1000).toFixed(1)} s\n`);
ws.close();
out.end(() => process.exit(0));
