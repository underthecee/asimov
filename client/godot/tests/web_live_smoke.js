// The web build plays a live world through the gateway (scripts/web_play.py) in a real browser.
//   node client/godot/tests/web_live_smoke.js build/web-live [shot.png]
// Launches the gateway with its own sandbox world (--launch), then checks, in order: a websocket upgrade from
// another origin gets 403; a raw browser hello for the god scope is refused (god_refused, close 4000); the
// real client asking for god is refused the same way and never welcomed; the start page's Enter Village joins
// villager 3, whose ticks arrive, whose first map click after the opening vignette walks (P0-1) and whose walk
// keys reach the world as intents; a second tab on villager 4
// gets body_taken while the first plays, and R rejoins once the first tab is gone; SIGINT stops the gateway
// and the live runner behind it. No request may leave the gateway's origin, none may fail, and the page may
// throw nothing. WEB_SMOKE_CHANNEL=chrome uses an installed Chrome; PYTHON picks the interpreter (python3).
const http = require('http');
const fs = require('fs');
const os = require('os');
const path = require('path');
const {spawn} = require('child_process');
let pw;
try { pw = require('playwright'); } catch (e) { pw = require('playwright-core'); }

const ROOT = path.resolve(__dirname, '..', '..', '..');
const build = path.resolve(process.argv[2] || 'build/web-live');
const shot = process.argv[3];
const PYTHON = process.env.PYTHON || 'python3';
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'asiimov-web-live-'));
const readyFile = path.join(tmp, 'ready.json');
const logFile = path.join(tmp, 'gateway.log');

const sleep = ms => new Promise(r => setTimeout(r, ms));
const alive = pid => { try { process.kill(pid, 0); return true; } catch (e) { return e.code === 'EPERM'; } };
let gateway = null, livePid = null, browser = null, exited = null;

function hardStop() {
  if (gateway && exited === null) { try { gateway.kill('SIGKILL'); } catch (e) {} }
  if (livePid && alive(livePid)) { try { process.kill(livePid, 'SIGKILL'); } catch (e) {} }
}

function showLog() {
  try { console.error('--- gateway log (last 40 lines) ---\n' + fs.readFileSync(logFile, 'utf8').split('\n').slice(-40).join('\n')); } catch (e) {}
}

const overall = setTimeout(() => {
  console.error('timed out after 240 s');
  showLog();
  hardStop();
  process.exit(1);
}, 240000);

async function until(what, fn, ms, every = 200) {
  const t0 = Date.now();
  for (;;) {
    let v;
    try { v = await fn(); } catch (e) { v = null; }
    if (v) return v;
    if (Date.now() - t0 > ms) throw new Error(`never: ${what} (waited ${ms} ms)`);
    await sleep(every);
  }
}

// a websocket upgrade from a foreign origin: the gateway must answer 403 before any upgrade
function foreignUpgrade(port) {
  return new Promise((resolve, reject) => {
    const req = http.request({host: '127.0.0.1', port, path: '/ws', headers: {
      Connection: 'Upgrade', Upgrade: 'websocket', 'Sec-WebSocket-Version': '13',
      'Sec-WebSocket-Key': 'dGhlIHNhbXBsZSBub25jZQ==', Origin: 'http://evil.example'}});
    req.on('response', res => { res.resume(); resolve(res.statusCode); });
    req.on('upgrade', (res, socket) => { socket.destroy(); resolve(101); });
    req.on('error', reject);
    req.setTimeout(10000, () => { req.destroy(new Error('no answer to the foreign upgrade')); });
    req.end();
  });
}

(async () => {
  let ok = true;
  const fail = msg => { console.error('FAIL: ' + msg); ok = false; };
  const log = fs.openSync(logFile, 'w');
  gateway = spawn(PYTHON, ['scripts/web_play.py', '--launch', '--out', path.join(tmp, 'world'), '--agents', '25',
    '--seed', '17', '--sandbox', '--tps', '6', '--build', build, '--port', '0', '--debug-status',
    '--ready-file', readyFile], {cwd: ROOT, stdio: ['ignore', log, log]});
  gateway.on('exit', (code, signal) => { exited = code === null ? signal : code; });
  try {
    const ready = await until('ready file', () => fs.existsSync(readyFile) && JSON.parse(fs.readFileSync(readyFile, 'utf8')), 120000);
    livePid = ready.live_pid;
    const origin = ready.url.replace(/\/$/, '');
    const wsOrigin = origin.replace(/^http/, 'ws');
    const status = async () => (await fetch(origin + '/api/status')).json();
    const sessions = s => Object.values((s && s.detail) || {});
    console.log(`gateway up at ${origin}, upstream ${ready.upstream}, live pid ${livePid}`);

    // 1. a foreign Origin never reaches the world
    const code = await foreignUpgrade(ready.port);
    if (code !== 403) fail(`websocket upgrade from http://evil.example got ${code}, not 403`);

    browser = await pw.chromium.launch((() => {
      const args = ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'];
      return process.env.WEB_SMOKE_CHANNEL ? {channel: process.env.WEB_SMOKE_CHANNEL, args} : {args};
    })());
    const context = await browser.newContext({viewport: {width: 1280, height: 800}});
    const outside = [], failed = [], errors = [];
    const watch = (page, name) => {
      const lines = [];
      page.on('console', m => { lines.push(m.text()); });
      page.on('pageerror', e => { errors.push(`${name}: ${e.message}`); });
      page.on('request', r => {
        const u = r.url();
        if (!u.startsWith(origin + '/') && u !== origin && !u.startsWith('data:') && !u.startsWith('blob:')) outside.push(u);
      });
      page.on('websocket', w => { if (!w.url().startsWith(wsOrigin + '/')) outside.push(w.url()); });
      page.on('response', r => { if (r.status() >= 400) failed.push(`${r.status()} ${r.url()}`); });
      return lines;
    };
    const seen = (lines, re, ms, from = 0) => until(`a console line matching ${re}`, () => lines.slice(from).some(l => re.test(l)), ms, 100);

    // 2. a raw hello for the god scope, from a page on the gateway's own origin
    const raw = await context.newPage();
    watch(raw, 'raw');
    await raw.goto(origin + '/');
    const god = await raw.evaluate(url => new Promise(resolve => {
      const ws = new WebSocket(url), msgs = [];
      ws.onopen = () => ws.send(JSON.stringify({type: 'hello', protocol: 3, scope: 'god', since: 0}));
      ws.onmessage = e => msgs.push(e.data);
      ws.onclose = e => resolve({code: e.code, msgs});
      setTimeout(() => resolve({code: null, msgs}), 15000);
    }), wsOrigin + '/ws');
    const reasons = god.msgs.map(m => { try { return JSON.parse(m).reason; } catch (e) { return null; } });
    if (!reasons.includes('god_refused')) fail(`raw god hello got ${JSON.stringify(god.msgs)}, no god_refused`);
    if (god.code !== 4000) fail(`raw god hello closed with ${god.code}, not 4000`);
    await raw.close();
    const refusedBefore = (((await status()).sessions || {}).refused || {}).god_refused || 0;

    // 3. the real client asking for god: refused, never welcomed
    const godPage = await context.newPage();
    const godLines = watch(godPage, 'god');
    await godPage.goto(origin + '/play/?live=1');
    await seen(godLines, /^live: down .*god_refused/, 90000);
    await sleep(2000);
    if (godLines.some(l => /^live: welcome/.test(l))) fail('the god client was welcomed');
    await until('god_refused counted in /api/status',
      async () => ((((await status()).sessions || {}).refused || {}).god_refused || 0) > refusedBefore, 10000);
    await godPage.close();

    // 4. the start page lists villagers once the world is up; Enter Village joins villager 3
    const p1 = await context.newPage();
    const lines1 = watch(p1, 'p1');
    await p1.goto(origin + '/');
    await until('upstream up with villagers', async () => {
      const s = await status();
      return s.upstream && s.upstream.up === true && s.world && (s.world.villagers || []).length > 0;
    }, 60000, 500);
    await until('villager 3 in the start page list', () => p1.$('select option[value="3"]'), 30000);
    await p1.selectOption('select', '3');
    await Promise.all([p1.waitForURL(/\/play\/\?inhabit=3$/, {timeout: 30000}),
      p1.getByRole('button', {name: /Enter Village/i}).click()]);
    await seen(lines1, /^live: welcome, scope inhabitant, villager 3, view tick \d+/, 90000);

    // 5. ticks arrive and the village reaches waking hours, then walk keys become intents the world takes
    await until('an open session at up.tick >= 3 and waking hour (view_tick >= 45)',
      async () => {
        const s = await status();
        return s.world && s.world.view_tick >= 45 && sessions(s).some(d => d.up && d.up.tick >= 3);
      }, 60000, 500);
    await p1.click('canvas');
    await p1.keyboard.press('Enter');
    await sleep(350);
    // P0-1: the first map click after the vignette is put away walks (the vignette gave the page the keys): before
    // any key, a click on the ground beside the body, right of the screen's centre, sends the walk's intents
    const box = await p1.locator('canvas').boundingBox();
    await p1.mouse.click(box.x + box.width / 2 + 120, box.y + box.height / 2);
    await until('the first map click after the intro walks', async () => sessions(await status()).some(d =>
      d.down && d.down.intent && d.down.intent.walk >= 1), 30000, 500);
    // the click's walk ends (its count of walks holds still for a second) before the keys go, so that they must
    // add walks of their own, and have them taken, beyond what the click's walk sent and was answered
    let was = -1;
    const settled = await until('the click walk settles', async () => {
      const d = sessions(await status()).find(d => d.down && d.down.intent && d.up);
      if (!d) return null;
      const n = d.down.intent.walk || 0;
      const still = n === was;
      was = n;
      return still ? {walk: n, applied: (d.up.ack && d.up.ack.applied) || 0, early: d.up.early || 0} : null;
    }, 30000, 1000);
    for (const key of ['KeyD', 'KeyS']) {
      await p1.keyboard.down(key);
      await sleep(800);
      await p1.keyboard.up(key);
    }
    await until('a walk intent sent and taken', async () => sessions(await status()).some(d =>
      d.down && d.down.intent && d.down.intent.walk > settled.walk && d.up &&
      (((d.up.ack && d.up.ack.applied) || 0) > settled.applied || (d.up.early || 0) > settled.early)), 30000, 500);
    await p1.keyboard.press('KeyE');
    await sleep(1000);
    if (shot) await p1.screenshot({path: shot});

    // 6. one player per village: a second tab is turned away, and R rejoins once the first has gone
    const p2 = await context.newPage();
    const lines2 = watch(p2, 'p2');
    await p2.goto(origin + '/play/?inhabit=4');
    await seen(lines2, /^live: down .*body_taken/, 90000);
    await p1.close();
    await until('occupancy.playing false after the first tab closed',
      async () => { const s = await status(); return s.occupancy && s.occupancy.playing === false; }, 15000, 250);
    const mark = lines2.length;
    await p2.click('canvas');
    await p2.keyboard.press('r');
    await seen(lines2, /^live: welcome, scope inhabitant, villager 4, view tick \d+/, 90000, mark);
    await p2.close();

    if (outside.length) fail('reached outside the gateway: ' + outside.join(', '));
    if (failed.length) fail('failed requests: ' + failed.join(', '));
    if (errors.length) fail('page errors: ' + errors.join(' | '));
    await browser.close();
    browser = null;

    // 7. SIGINT stops the gateway cleanly, and the live runner with it
    gateway.kill('SIGINT');
    await until('the gateway exited', () => exited !== null, 30000);
    if (exited !== 0) fail(`the gateway exited ${exited} on SIGINT, not 0`);
    if (livePid) await until(`live runner ${livePid} gone`, () => !alive(livePid), 10000).catch(e => fail(e.message));
  } catch (e) {
    fail(e.message);
  } finally {
    if (browser) await browser.close().catch(() => {});
    hardStop();
    clearTimeout(overall);
  }
  if (ok) fs.rmSync(tmp, {recursive: true, force: true});
  else { showLog(); console.error(`kept ${tmp}`); }
  console.log(ok ? 'web live smoke: ok' : 'web live smoke: FAILED');
  process.exit(ok ? 0 : 1);
})();
