// Frame-by-frame capture of a frame-steppable page (one that defines window.__ready and window.__seek(t)).
//
//   node capture_page.mjs <page.html> <from-s> <to-s> <outdir> [options]
//     --fps 60            frames per second (default 60)
//     --size 1920x1080    CSS viewport (default 1920x1080)
//     --dpr 1             device pixel ratio; output pixels = size x dpr (default 1)
//     --hash 'k=v&k=v'    appended to the page URL as #..., for the page's own timing options
//     --schedule 1        print window.__schedule (if the page defines it) before capturing
//     --port 9334         Chrome's debugging port (127.0.0.1 only)
//     --deps a.png,b.mp4  extra files whose changes should invalidate the cached frames
//   Chrome: $CHROME_PATH, else the usual install location for this OS.
//
// Each frame: __seek(t) puts the page in its state at t and resolves once it's drawn; then a PNG
// screenshot. Nothing plays in real time, so no frame can be skipped or doubled. Writes
// <outdir>/f00000.png, f00001.png, ... Frames already on disk are kept, so a failed run resumes.
// Cache: <outdir>/.capture-key records what the frames were made from (the page, the .html/.css/.js
// files beside it, --deps, the hash options, size, pixel ratio, frame rate and start time). When any
// of those change, the old frames are deleted before capturing, so stale frames are never reused.
import { spawn } from 'node:child_process';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const argv = process.argv.slice(2);
const opt = (n, d) => { const i = argv.indexOf(`--${n}`); return i >= 0 ? argv[i + 1] : d; };
const [page, fromS, toS, outdir] = argv;
const FPS = Number(opt('fps', 60)), DPR = Number(opt('dpr', 1));
const [W, H] = opt('size', '1920x1080').split('x').map(Number);
const PORT = Number(opt('port', 9334));
const CHROME = process.env.CHROME_PATH || {
  darwin: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  win32: 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
}[process.platform] || 'google-chrome';
if (!page || toS === undefined || !outdir) { console.error('usage: node capture_page.mjs <page.html> <from-s> <to-s> <outdir> [--fps N] [--size WxH] [--dpr N] [--hash ...] [--deps a,b]'); process.exit(2); }
fs.mkdirSync(outdir, { recursive: true });

// Cache key: everything that changes what a frame looks like. Stale frames are cleared, not reused.
{
  const dir = path.dirname(path.resolve(page));
  const siblings = fs.readdirSync(dir).filter((f) => /\.(html|css|js|mjs)$/.test(f)).sort().map((f) => path.join(dir, f));
  const deps = (opt('deps', '') || '').split(',').filter(Boolean).map((f) => path.resolve(f));
  const h = crypto.createHash('sha256');
  h.update(JSON.stringify({ page: path.resolve(page), hash: opt('hash', ''), W, H, DPR, FPS, from: Number(fromS) }));
  for (const f of [...new Set([path.resolve(page), ...siblings, ...deps])]) {
    h.update(f);
    h.update(fs.existsSync(f) ? fs.readFileSync(f) : 'missing');
  }
  const key = h.digest('hex'), keyFile = path.join(outdir, '.capture-key');
  const old = fs.existsSync(keyFile) ? fs.readFileSync(keyFile, 'utf8').trim() : null;
  if (old !== key) {
    const stale = fs.readdirSync(outdir).filter((f) => /^f\d{5}\.png(\.tmp)?$/.test(f));
    if (stale.length) console.log(`inputs changed: clearing ${stale.length} cached frames`);
    for (const f of stale) fs.unlinkSync(path.join(outdir, f));
    fs.writeFileSync(keyFile, key + '\n');
  }
}

const chrome = spawn(CHROME, [
  '--headless=new', `--remote-debugging-port=${PORT}`, '--remote-debugging-address=127.0.0.1',
  `--user-data-dir=${path.join(process.env.TMPDIR || '/tmp', 'capture-chrome-profile')}`,
  '--allow-file-access-from-files', '--hide-scrollbars', '--mute-audio', '--no-first-run',
  '--no-default-browser-check', `--window-size=${W},${H}`, 'about:blank',
], { stdio: 'ignore' });
process.on('exit', () => chrome.kill());
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const fail = (msg) => { console.error(msg); process.exit(1); };
let evaluateRaw;
const within = (p, ms, what) => {
  let timer;
  const t = new Promise((_, j) => { timer = setTimeout(() => j(new Error('timeout')), ms); });
  return Promise.race([p, t]).then((v) => { clearTimeout(timer); return v; }, async () => {
    const st = evaluateRaw ? await Promise.race([evaluateRaw('window.__state && window.__state()'), sleep(2000).then(() => 'page not responding')]) : '';
    fail(`timed out: ${what} ${st || ''}`);
  });
};

let target;
for (let i = 0; i < 50 && !target; i++) {
  try { target = (await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json()).find((t) => t.type === 'page'); }
  catch { await sleep(200); }
}
if (!target) fail('Chrome did not start');
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener('open', r));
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

evaluateRaw = async (e) => (await send('Runtime.evaluate', { expression: e, returnByValue: true })).result?.value;
await send('Page.enable');
await send('Emulation.setDeviceMetricsOverride', { width: W, height: H, deviceScaleFactor: DPR, mobile: false });
const loaded = new Promise((r) => { events['Page.loadEventFired'] = r; });
await send('Page.navigate', { url: pathToFileURL(path.resolve(page)).href + (opt('hash', '') ? '#' + opt('hash', '') : '') });
await within(loaded, 20000, 'page load');
await within(evaluate('window.__ready'), 20000, 'page ready (fonts and videos)');
if (opt('schedule', null) !== null) console.log(JSON.stringify(await evaluate('window.__schedule')));

const first = Math.round(Number(fromS) * FPS), last = Math.round(Number(toS) * FPS);
const t0 = Date.now();
// A frame that doesn't settle in time is retried (logged); frames already on disk are kept (resume).
const settle = async (n) => {
  for (let attempt = 1; ; attempt++) {
    let timer;
    const ok = await Promise.race([evaluate(`window.__seek(${n / FPS})`).then(() => true),
      new Promise((r) => { timer = setTimeout(() => r(false), 10000); })]);
    clearTimeout(timer);
    if (ok) return;
    const st = await Promise.race([evaluateRaw('window.__state && window.__state()'), sleep(2000).then(() => 'page not responding')]);
    console.error(`frame ${n}: seek attempt ${attempt} timed out ${st || ''}`);
    if (attempt >= 3) fail(`giving up on frame ${n}`);
  }
};
for (let n = first; n < last; n++) {
  const file = path.join(outdir, `f${String(n - first).padStart(5, '0')}.png`);
  if (fs.existsSync(file) && fs.statSync(file).size > 0) continue;
  await settle(n);
  const { data } = await send('Page.captureScreenshot', { format: 'png' });
  fs.writeFileSync(file + '.tmp', Buffer.from(data, 'base64')); fs.renameSync(file + '.tmp', file);
}
console.log(`${last - first} frames in ${((Date.now() - t0) / 1000).toFixed(1)}s`);
ws.close();
process.exit(0);
