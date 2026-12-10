// The clean view's conversation-first screens (Lane 4 slice C) in a real browser, against a live sandbox world.
//   node client/godot/tests/web_convo_smoke.js build/web-live [shot-dir]
// Launches the gateway with its own sandbox world (scripts/web_play.py --launch --sandbox), joins villager 3 with
// its sound off (?sfx=0), and checks, in order: the first click on the page only gives it the keys (no walk); once
// someone is in earshot, Enter opens the conversation stage on them; a typed line goes, they think, and their answer
// comes; Esc closes the stage; M opens the village map, J the journal, Esc puts the journal away and the next Esc
// opens the menu; a click on a villager (found by the pointer: the client says whom it is over) walks up to them
// and opens the stage without taking the keys, so D still walks (the gateway counts the walk intent). No request
// may leave the gateway's origin, none may fail, and the page may throw nothing. The client's console lines are
// the ones convo_stage.gd, village_map.gd, journal_ui.gd, session_arc.gd and click_nav.gd print.
// WEB_SMOKE_CHANNEL=chrome uses an installed Chrome; PYTHON picks the interpreter (python3).
const fs = require('fs');
const os = require('os');
const path = require('path');
const {spawn} = require('child_process');
let pw;
try { pw = require('playwright'); } catch (e) { pw = require('playwright-core'); }

const ROOT = path.resolve(__dirname, '..', '..', '..');
const build = path.resolve(process.argv[2] || 'build/web-live');
const shots = process.argv[3];
const PYTHON = process.env.PYTHON || 'python3';
const ME = 3;
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'asiimov-web-convo-'));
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
  console.error('timed out after 300 s');
  showLog();
  hardStop();
  process.exit(1);
}, 300000);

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

(async () => {
  let ok = true;
  const fail = msg => { console.error('FAIL: ' + msg); ok = false; };
  const log = fs.openSync(logFile, 'w');
  gateway = spawn(PYTHON, ['scripts/web_play.py', '--launch', '--out', path.join(tmp, 'world'), '--agents', '25',
    '--seed', '17', '--sandbox', '--tps', '2', '--build', build, '--port', '0', '--debug-status',
    '--ready-file', readyFile], {cwd: ROOT, stdio: ['ignore', log, log]});
  gateway.on('exit', (code, signal) => { exited = code === null ? signal : code; });
  try {
    const ready = await until('ready file', () => fs.existsSync(readyFile) && JSON.parse(fs.readFileSync(readyFile, 'utf8')), 120000);
    livePid = ready.live_pid;
    const origin = ready.url.replace(/\/$/, '');
    const wsOrigin = origin.replace(/^http/, 'ws');
    const status = async () => (await fetch(origin + '/api/status')).json();
    const sessions = s => Object.values((s && s.detail) || {});
    const walks = async () => sessions(await status()).reduce((n, d) => n + ((d.down && d.down.intent && d.down.intent.walk) || 0), 0);
    console.log(`gateway up at ${origin}, upstream ${ready.upstream}, live pid ${livePid}`);

    browser = await pw.chromium.launch((() => {
      const args = ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'];
      return process.env.WEB_SMOKE_CHANNEL ? {channel: process.env.WEB_SMOKE_CHANNEL, args} : {args};
    })());
    const context = await browser.newContext({viewport: {width: 1280, height: 800}});
    const outside = [], failed = [], errors = [];
    const page = await context.newPage();
    const lines = [];
    page.on('console', m => { lines.push(m.text()); });
    page.on('pageerror', e => { errors.push(e.message); });
    page.on('request', r => {
      const u = r.url();
      if (!u.startsWith(origin + '/') && u !== origin && !u.startsWith('data:') && !u.startsWith('blob:')) outside.push(u);
    });
    page.on('websocket', w => { if (!w.url().startsWith(wsOrigin + '/')) outside.push(w.url()); });
    page.on('response', r => { if (r.status() >= 400) failed.push(`${r.status()} ${r.url()}`); });
    const seen = (re, ms, from = 0) => until(`a console line matching ${re}`, () => lines.slice(from).find(l => re.test(l)), ms, 100);
    const shot = async name => { if (shots) await page.screenshot({path: path.join(shots, name + '.png')}); };

    // 1. join villager 3, sound off, once the world is up and awake
    await until('upstream up with villagers', async () => {
      const s = await status();
      return s.upstream && s.upstream.up === true && s.world && (s.world.villagers || []).length > 0;
    }, 60000, 500);
    await page.goto(origin + `/play/?inhabit=${ME}&sfx=0`);
    await seen(new RegExp(`^live: welcome, scope inhabitant, villager ${ME}, view tick \\d+`), 90000);
    await until('waking hours (view_tick >= 45)', async () => ((await status()).world || {}).view_tick >= 45, 60000, 500);

    // 2. the first click only gives the page the keys: it walks nowhere
    const box = await page.locator('canvas').boundingBox();
    let mark = lines.length;
    await page.mouse.click(box.x + box.width * 0.3, box.y + box.height * 0.3);
    await sleep(800);
    if (lines.slice(mark).some(l => /^nav: to /.test(l))) fail('the first click on the page walked');

    // 3. Enter, once someone is in earshot: the stage opens on them and takes the line; they think, the line
    // lands (the thinking ends) and their answer comes into the thread. Someone who walks off before the line
    // lands refuses it, so a few tries, on whoever is near.
    const acks = async st => sessions(await status()).reduce((n, d) => n + ((d.up && d.up.ack && d.up.ack[st]) || 0), 0);
    let answered = false;
    for (let attempt = 1; attempt <= 4 && !answered; attempt++) {
      const opened = await until('Enter opens the conversation stage', async () => {
        const at = lines.length;
        await page.keyboard.press('Enter');
        await sleep(700);
        const hit = lines.slice(at).find(l => /^convo: open \d+$/.test(l));
        if (!hit) { await page.keyboard.press('Escape'); await sleep(1300); }  // nobody yet: the line gives the keys back
        return hit;
      }, 90000, 0);
      const them = Number(opened.split(' ')[2]);
      console.log(`try ${attempt}: the stage opened on villager ${them}`);
      await page.keyboard.type('Good morning to you.');
      if (attempt === 1) await shot('1-stage-typing');
      const applied = await acks('applied');
      mark = lines.length;
      await page.keyboard.press('Enter');
      const thinking = await seen(new RegExp(`^convo: thinking ${them}$`), 8000, mark).catch(() => null);
      if (!thinking) {
        console.log(`  villager ${them} moved out of earshot before the line sent; again`);
      } else {
        await seen(new RegExp(`^convo: answered ${them}$`), 60000, mark);
        if ((await acks('applied')) <= applied) {
          console.log(`  the line was refused (${(await acks('rejected'))} refusals so far); again`);
        } else if (await seen(new RegExp(`^convo: reply ${them}$`), 45000, mark).catch(() => null)) {
          answered = true;
          console.log(`  villager ${them} answered`);
          await shot('2-stage-answered');
          break;
        } else {
          console.log(`  the line landed but villager ${them} said nothing back; again`);
        }
      }
      const at = lines.length;
      await page.keyboard.press('Escape');  // the chat line gives the keys back; the next Esc closes the stage
      await sleep(300);
      if (!lines.slice(at).some(l => /^convo: close$/.test(l))) await page.keyboard.press('Escape');
      await sleep(1500);
    }
    if (!answered) throw new Error('nobody answered a line in four tries');

    // 4. Esc closes the stage; M the map, J the journal; Esc puts the journal away, and the next opens the menu
    mark = lines.length;
    for (let i = 0; i < 2 && !lines.slice(mark).some(l => /^convo: close$/.test(l)); i++) {
      await page.keyboard.press('Escape');  // the chat line, if it still has the keys, lets go first
      await sleep(400);
    }
    await seen(/^convo: close$/, 10000, mark);
    await page.keyboard.press('KeyM');
    await seen(/^map: open$/, 10000, mark);
    await shot('3-map');
    await page.keyboard.press('KeyJ');
    await seen(/^journal: open promises$/, 10000, mark);
    await shot('4-journal');
    for (let i = 0; i < 3 && !lines.slice(mark).some(l => /^menu: open$/.test(l)); i++) {
      await page.keyboard.press('Escape');
      await sleep(500);
    }
    await seen(/^menu: open$/, 5000, mark);
    await shot('5-menu');
    await page.keyboard.press('Escape');  // the menu goes
    await sleep(500);

    // 5. a click on a villager: walk up to them and talk, the keys still your feet's
    const me = new RegExp(`^hover: ${ME}$`);
    let target = null;
    for (let tries = 0; tries < 6 && !target; tries++) {
      for (let dy = -200; dy <= 200 && !target; dy += 22) {
        for (let dx = -320; dx <= 320 && !target; dx += 22) {
          const x = box.x + box.width / 2 + dx, y = box.y + box.height / 2 + dy;
          const at = lines.length;
          await page.mouse.move(x, y);
          await sleep(25);
          const h = lines.slice(at).find(l => /^hover: \d+$/.test(l) && !me.test(l));
          if (h) target = {x, y, id: Number(h.split(' ')[1])};
        }
      }
      if (!target) await sleep(2000);
    }
    if (!target) throw new Error('no villager under the pointer anywhere near the middle of the screen');
    mark = lines.length;
    await page.mouse.click(target.x, target.y);
    await seen(new RegExp(`^nav: to ${target.id}$`), 5000, mark);
    await seen(new RegExp(`^convo: open ${target.id}$`), 45000, mark);
    await shot('6-clicked');
    const before = await walks();
    mark = lines.length;
    await page.keyboard.down('KeyD');
    await sleep(900);
    await page.keyboard.up('KeyD');
    await until('D walks after a click opened the stage', async () => (await walks()) > before, 20000, 500);
    await seen(/^convo: close$/, 5000, mark);  // the keys took the body: the stage goes

    if (outside.length) fail('reached outside the gateway: ' + outside.join(', '));
    if (failed.length) fail('failed requests: ' + failed.join(', '));
    if (errors.length) fail('page errors: ' + errors.join(' | '));
    if (lines.some(l => /^(live|playback): .*(error|Error)/.test(l))) fail('the client logged an error line');
    await browser.close();
    browser = null;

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
  console.log(ok ? 'web convo smoke: ok' : 'web convo smoke: FAILED');
  process.exit(ok ? 0 : 1);
})();
