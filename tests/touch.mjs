// node tests/touch.mjs [another page folder]: the page under real fingers, in a browser without a window, with made-up
// answers. Without Playwright it says so and ends.
import { createRequire } from 'node:module';
import { execSync } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
const here = path.dirname(fileURLToPath(import.meta.url)),
  folder = path.resolve(process.argv[2] || path.join(here, '../remote/page')),
  rest = ms => new Promise(r => setTimeout(r, ms));
function playwright() {
  const places = [here];
  try {
    const all = execSync('npm root -g', { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }).trim();
    places.push(all, path.join(all, '@playwright/cli'));
  } catch {
    /* no npm */
  }
  for (const p of places)
    try {
      return createRequire(path.join(p, 'x.js'))('playwright');
    } catch {
      /* the next place */
    }
}
const tool = playwright(); let browser;
for (const how of [{}, { channel: 'msedge' }, { channel: 'chrome' }])
  if (tool && !browser) browser = await tool.chromium.launch(how).catch(() => null);
if (!browser) { console.log('skipped: no Playwright or no browser'); process.exit(0); }

const KINDS = {
  html: 'text/html',
  css: 'text/css',
  js: 'text/javascript',
  png: 'image/png',
  ttf: 'font/ttf',
  json: 'application/json',
};
let chosen = { name: 'Attic', volume: 'tv', vibrate: true, motion: 'full' }, letters = 1;
const words = language =>
  `const WORDS = ${JSON.stringify({ lang: language, ...JSON.parse(fs.readFileSync(path.join(here, `../remote/words/${language}.json`), 'utf8')).page })}, BOX = ${JSON.stringify(chosen)};`;
const server = http.createServer((ask, answer) => {
  if (ask.url === '/words.js') {
    answer.setHeader('Content-Type', KINDS.js);
    return answer.end(words((ask.headers['accept-language'] || 'en').slice(0, 2)));
  }
  if (ask.url === '/theme.css') {
    answer.setHeader('Content-Type', KINDS.css);
    return answer.end(`:root { --letters: ${letters}; }`);
  }
  const file = path.join(folder, path.basename(ask.url === '/' ? 'index.html' : ask.url));
  answer.setHeader('Content-Type', KINDS[file.split('.').pop()] || 'text/plain');
  fs.readFile(file, (e, data) => {
    answer.statusCode = e ? 404 : 200;
    answer.end(
      e || !file.endsWith('.html')
        ? data
        : String(data).replaceAll('Batocera remote', chosen.name).replace('>Batocera<', `>${chosen.name}<`),
    );
  });
});
await new Promise(r => server.listen(0, '127.0.0.1', r));

const menu = { place: 'menu', name: '', key: '', paused: false },
  zelda = { place: 'game', name: 'The Legend of Zelda: The Wind Waker', key: 'game:/z', paused: false },
  tv = { paired: true, there: true, on: true };
/* what the box says of its settings: all lines there can be */
const GROUPS = [
  [
    'look',
    [
      ['accent', 'forest', [], 1],
      ['text', 'normal', ['normal', 'large'], 1],
      ['motion', 'full', ['full', 'less'], 1],
      ['letters', 'random', ['random', 'neon', 'hop', 'reels', 'snake', 'fill']],
      ['season_letters', true],
    ],
  ],
  ['sound', [['sounds', 'off', ['off', 'mist', 'wood', 'dew', 'felt', 'reed', 'chip'], 1]]],
  [
    'time_and_place',
    [
      ['clock', 'auto', ['auto', '12', '24']],
      ['date', 'auto', ['auto', 'month first', 'day first'], 1],
      ['temperature', 'auto', ['auto', 'F', 'C']],
      ['language', 'auto', ['auto', 'cs', 'de', 'en', 'es', 'fr']],
    ],
  ],
  [
    'phone',
    [
      ['name', 'Attic'],
      ['text_size', 'auto', ['auto', 100, 110, 120, 130, 140]],
      ['vibrate', true],
      ['volume', 'tv', ['tv', 'box']],
      ['volume_step', 5, [1, 2, 5, 10, 20]],
      ['films', true],
      ['continue', true],
      ['recent', 8, [0, 4, 8, 12, 24]],
      ['ready', 120, [15, 30, 60, 120, 240]],
      ['phone_days', 365, [30, 90, 180, 365]],
    ],
  ],
];
/* a box that keeps what it is told: settings(world) for the answers of a page */
const settings =
  (now = {}, language = 'en') =>
  (name, body) => {
    if (name !== 'settings') return;
    if (body) now[body.name] = body.value;
    return [
      200,
      {
        language,
        letters: now.text_size > 0 ? now.text_size / 100 : now.text === 'large' ? 1.2 : letters,
        box: {
          name: now.name ?? 'Attic',
          volume: now.volume ?? 'tv',
          vibrate: now.vibrate ?? true,
          motion: now.motion ?? 'full',
        },
        groups: GROUPS.map(([name, lines]) => ({
          name,
          lines: lines.map(([n, value, of = [], later]) => ({
            name: n,
            value: now[n] ?? value,
            of,
            ...(later ? { later: true } : {}),
          })),
        })),
      },
    ];
  };
/* the phones that were let in, and what can be done with them; news: those that this one has not heard of */
const NOW = Math.floor(Date.now() / 1000),
  PHONES = () => [
    { id: 'a'.repeat(16), name: 'Pixel 7', since: NOW - 40 * 86400, used: NOW, here: true },
    { id: 'b'.repeat(16), name: 'Android Chrome', since: NOW - 3 * 86400, used: NOW - 86400, here: false },
    {
      id: 'c'.repeat(16),
      name: 'Kitchen tablet with a rather long name',
      since: null,
      used: NOW - 200 * 86400,
      here: false,
    },
  ];
const people = (all, news = []) => (name, body, url) => {
  if (name === 'recent')
    return [200, { recent: [1, 2, 3].map(row), ...(url.search.includes('new=1') ? { new: news.splice(0) } : {}) }];
  if (name === 'settings') {
    const said = settings()(name, body);
    said[1].phones = all.length;
    return said;
  }
  if (name !== 'phones') return;
  if (body?.seen) return [200, {}];
  const one = all.find(p => p.id === body?.id);
  if (one && body.forget) {
    if (one.here && !body.here) return [409, { here: true }];
    all.splice(all.indexOf(one), 1);
  } else if (one) one.name = body.name;
  return [200, { phones: all }];
};
const row = n => ({ kind: 'game', id: 'g' + n, name: 'Tetris ' + n, under: 'Game Boy', picture: '' });

/* a page with its own answers: world.api(path, body) gives [status, answer] or a promise of it; sent is what the page
   wanted done */
async function page(world = {}, height = 850, width = 412, locale = 'en-US') {
  const context = await browser.newContext({
      locale,
      viewport: { width, height },
      hasTouch: true,
      isMobile: true,
      deviceScaleFactor: 1,
    }),
    p = await context.newPage(),
    wire = await context.newCDPSession(p),
    sent = [],
    wrong = [];
  world.state ??= { now: menu, job: null, tv };
  world.recent ??= [1, 2, 3].map(row);
  p.on('pageerror', e => wrong.push(e.message));
  await p.route('**/api/**', async route => {
    const url = new URL(route.request().url()),
      name = url.pathname.slice(5),
      body = route.request().postDataJSON();
    if (body) sent.push({ name, ...body });
    let said = await world.api?.(name, body, url);
    said ??=
      name === 'state'
        ? [200, world.state]
        : name === 'recent'
          ? [200, { recent: world.recent }]
          : name === 'search'
            ? [
                200,
                {
                  want: null,
                  groups: url.search.includes('games')
                    ? [{ label: 'Games', kind: 'game', best: 1, rows: Array.from({ length: 12 }, (_, n) => row(n)) }]
                    : [],
                },
              ]
            : [200, name === 'start' ? world.state : {}];
    await (
      said === 'gone'
        ? route.abort()
        : route.fulfill({ status: said[0], contentType: 'application/json', body: JSON.stringify(said[1]) })
    ).catch(() => {});
  });
  await p.goto(`http://127.0.0.1:${server.address().port}/`);
  await p.waitForSelector(world.shut ? '#new:not([hidden])' : '#foot:not([hidden])');
  await rest(150);
  const fingers = new Map(),
    touch = type =>
      wire.send('Input.dispatchTouchEvent', { type, touchPoints: [...fingers].map(([id, [x, y]]) => ({ x, y, id })) });
  const down = (x, y, id = 1) => (fingers.set(id, [x, y]), touch('touchStart')),
    move = (x, y, id = 1) => (fingers.set(id, [x, y]), touch('touchMove')),
    up = (id = 1) => (fingers.delete(id), touch(fingers.size ? 'touchMove' : 'touchEnd'));
  const middle = async what => {
    const b = await p.locator(what).first().boundingBox();
    return [b.x + b.width / 2, b.y + b.height / 2];
  };
  /* where the arrows are: near the rim of the disc */
  const arrow = async key => {
    const b = await p.locator('#cross').boundingBox(),
      [x, y] = { up: [0.5, 0.12], down: [0.5, 0.88], left: [0.12, 0.5], right: [0.88, 0.5] }[key];
    return [b.x + b.width * x, b.y + b.height * y];
  };
  const tap = async (x, y) => { await down(x, y); await rest(30); await up(); };
  const keys = () => sent.filter(s => s.name === 'key').map(s => s.key);
  return {
    p,
    sent,
    keys,
    down,
    move,
    up,
    middle,
    arrow,
    tap,
    press: async what => tap(...(await middle(what))),
    done: async () => {
      assert.deepEqual(wrong, []);
      await context.close();
    },
  };
}

const tests = {
  async '1 a sheet is pulled down by its title and by its cover'() {
    for (const from of ['#name', '#poster .art']) {
      const t = await page();
      await t.press('.row');
      await rest(450);
      const [x, y] = await t.middle(from);
      await t.down(x, y);
      for (let i = 1; i <= 8; i++) {
        await t.move(x, y + 15 * i);
        await rest(16);
      }
      assert.match(
        await t.p.evaluate(() => document.getElementById('sheet').style.transform),
        /translateY\((9|1\d)\d/,
        'it goes with the finger',
      );
      await t.up();
      await rest(400);
      assert.equal(await t.p.evaluate(() => document.getElementById('sheet').open), false, from);
      await t.done();
    }
  },
  async '2 with the keyboard up the first tap counts: Send, a low result, Continue'() {
    const t = await page();
    await t.press('#to-pad');
    await rest(100);
    await t.press('#words');
    await t.p.setViewportSize({ width: 412, height: 500 });
    await rest(150);
    await t.p.keyboard.type('dune');
    await t.press('#send');
    await rest(200);
    assert.deepEqual(
      t.sent.map(s => [s.key, s.text]),
      [['text', 'dune']],
    );
    await t.p.setViewportSize({ width: 412, height: 850 });
    await rest(150);
    assert.equal(await t.p.isVisible('#foot'), true, 'the bar is back');
    await t.press('#to-find');
    await rest(100);
    await t.press('#q');
    await t.p.setViewportSize({ width: 412, height: 500 });
    await t.p.keyboard.type('tetris');
    await rest(700);
    await t.tap(200, 450);
    await rest(150);
    assert.equal(await t.p.evaluate(() => document.getElementById('sheet').open), true, 'a result behind the bar');
    await t.done();
    const m = await page({ state: { now: menu, job: null, tv: { paired: false } } }, 760);
    await m.press('#to-pad');
    await rest(100);
    await m.press('#tv-ask');
    await rest(150);
    await m.p.setViewportSize({ width: 412, height: 410 });
    await rest(150);
    await m.p.keyboard.type('A1B2C3');
    await m.press('#tv-enter .go');
    await rest(150);
    assert.deepEqual(
      m.sent.map(s => s.code),
      [undefined, 'A1B2C3'],
    );
    await m.done();
  },
  async '3 a double tap on Play stops nothing'() {
    // what is on says every answer from then on
    const world = {
        api: (name, body) => {
          if (name === 'start' && !body.stop) {
            world.state = { ...world.state, now: zelda };
            return [409, { now: zelda }];
          }
        },
      },
      t = await page(world);
    await t.press('.row');
    await rest(500);
    const at = await t.middle('#play');
    await t.tap(...at);
    await rest(150);
    await t.tap(...at);
    await rest(200);
    assert.deepEqual(
      t.sent.map(s => s.stop),
      [''],
    );
    assert.equal(await t.p.textContent('#play'), 'Stop it and play');
    await rest(600);
    await t.tap(...at);
    await rest(150);
    assert.deepEqual(
      t.sent.map(s => s.stop),
      ['', 'game:/z'],
    );
    await t.done();
  },
  async '4 a slow TV gets every tap, and the text stays until it has arrived'() {
    const t = await page({
      api: async (name, body) => {
        if (name === 'key') {
          await rest(150);
          if (body.key === 'text') return [502, { error: 'No text field is open' }];
        }
      },
    });
    await t.press('#to-pad');
    await rest(100);
    const at = await t.arrow('right');
    for (let i = 0; i < 6; i++) await t.tap(...at);
    await t.press('[data-key=home]');
    await t.p.fill('#words', 'dune');
    await t.press('#send');
    await rest(1700);
    assert.deepEqual(t.keys(), [...Array(6).fill('right'), 'home', 'text']);
    assert.equal(await t.p.inputValue('#words'), 'dune');
    await t.done();
  },
  async '5 on the disc the finger may slide, and the next finger counts'() {
    const t = await page();
    await t.press('#to-pad');
    await rest(100);
    const [ux, uy] = await t.arrow('up'),
      [rx, ry] = await t.arrow('right');
    await t.down(ux, uy);
    await rest(60);
    await t.move(ux + 8, uy + 4);
    await rest(700);
    const inside = t.keys();
    assert.ok(inside.length >= 3 && inside.every(k => k === 'up'), 'a shake goes on: ' + inside);
    await t.move(ux, uy - 80);
    await rest(80);
    const off = t.keys().length;
    await rest(500);
    assert.equal(t.keys().length, off, 'beside the disc nothing goes on');
    await t.move(rx, ry);
    await rest(80);
    assert.equal(t.keys().at(-1), 'right');
    await t.up();
    await rest(80);
    const n = t.keys().length;
    await rest(500);
    assert.equal(t.keys().length, n);
    t.sent.length = 0;
    await t.down(ux, uy, 1);
    await rest(50);
    await t.down(rx, ry, 2);
    await rest(50);
    await t.up(1);
    await rest(600);
    await t.up(2);
    await rest(80);
    const two = t.keys();
    assert.deepEqual(two.slice(0, 2), ['up', 'right']);
    assert.ok(two.length > 2 && two.slice(1).every(k => k === 'right'), 'the second is held: ' + two);
    await t.done();
  },
  async '6 a list that did not come is fetched when the box answers again'() {
    let there = false;
    const t = await page({ api: name => (name === 'recent' && !there ? 'gone' : undefined) });
    assert.equal(await t.p.textContent('#found'), 'The box does not answer');
    there = true;
    await rest(2300);
    assert.equal(await t.p.locator('.shelf .row').count(), 3);
    await t.done();
  },
  async '7 the remote fits on 640 px, and pulling the page presses nothing'() {
    const t = await page({}, 640);
    await t.press('#to-pad');
    await rest(150);
    assert.deepEqual(
      await t.p.evaluate(() => [
        document.documentElement.scrollHeight <= innerHeight,
        [...document.querySelectorAll('#pad button')].filter(
          b => b.offsetParent && (b.offsetWidth < 48 || b.offsetHeight < 48),
        ).length,
      ]),
      [true, 0],
    );
    await t.p.setViewportSize({ width: 412, height: 560 });
    await rest(150);
    const [x, y] = await t.middle('[data-key=home]');
    await t.down(x, y);
    for (let i = 1; i <= 6; i++) {
      await t.move(x, y - 12 * i);
      await rest(16);
    }
    await t.up();
    await rest(150);
    assert.deepEqual(t.keys(), []);
    await t.p.evaluate(() => scrollTo(0, 0));
    await t.press('[data-key=home]');
    await rest(100);
    assert.deepEqual(t.keys(), ['home']);
    await t.done();
  },
  async '8 a long message does not move the disc'() {
    const t = await page({
      api: (name, body) =>
        name === 'key'
          ? [
              409,
              {
                now: {
                  ...zelda,
                  name: 'Advanced Dungeons & Dragons - Eye of the Beholder II - The Legend of Darkmoon',
                },
              },
            ]
          : undefined,
    });
    await t.press('#to-pad');
    await rest(150);
    const before = await t.p.locator('#cross').boundingBox();
    await t.press('[data-key=home]');
    await rest(150);
    assert.match(await t.p.textContent('#pad-says'), /^Advanced Dungeons.*… is on$/);
    assert.deepEqual(await t.p.locator('#cross').boundingBox(), before);
    await t.done();
  },
  async '10 the volume of the box goes one by one'() {
    let now = 0,
      most = 0;
    const t = await page({
      state: { now: menu, job: null, tv: { ...tv, on: false } },
      api: async name => {
        if (name !== 'control') return;
        most = Math.max(most, ++now);
        await rest(300);
        now--;
        return [200, { volume: 40 }];
      },
    });
    await t.down(...(await t.middle('#louder')));
    await rest(1500);
    await t.up();
    assert.equal(most, 1);
    assert.ok(t.sent.length >= 3 && t.sent.length <= 6, String(t.sent.length));
    await t.done();
  },
  async '11 the colours: at the end of the page, each dot large enough, nothing else moves'() {
    const colours = {
      forest: ['#187542', '#2FA866', '#125A33'],
      teal: ['#0E7274', '#29A4A6', '#0D5859'],
      blue: ['#2C66B8', '#4894FF', '#214E8D'],
      violet: ['#7653B7', '#A87BFD', '#5A408C'],
      rose: ['#A8436F', '#EB669F', '#813355'],
      red: ['#B43F39', '#F96258', '#8A302B'],
      amber: ['#8F5E10', '#C78725', '#6C470B'],
      slate: ['#5C6B78', '#8397A8', '#44505A'],
    };
    const t = await page({
      api: (name, body) =>
        name === 'settings'
          ? settings()(name, body)
          : name !== 'look'
            ? undefined
            : body?.accent === 'red'
              ? [502, { error: 'The box did not save it' }]
              : [
                  200,
                  { accent: body?.accent || 'forest', now: colours[body?.accent || 'forest'], colours, menu: true },
                ],
    });
    const places = () =>
        t.p.evaluate(() =>
          [...document.querySelectorAll('#foot button')].map(b => {
            const r = b.getBoundingClientRect();
            return [r.x, r.y, r.width, r.height];
          }),
        ),
      before = await places();
    await t.p.evaluate(() => scrollTo(0, 1e6));
    await rest(100);
    await t.press('#to-look');
    await rest(450);
    await t.press('.line >> nth=0');
    await rest(450);
    const green = () => t.p.evaluate(() => getComputedStyle(document.querySelector('#play')).backgroundColor);
    const dots = await t.p.evaluate(() =>
      [...document.querySelectorAll('#dots button')].map(b => {
        const r = b.getBoundingClientRect();
        return [
          r.width,
          r.height,
          b.getAttribute('aria-label'),
          r.left >= 0 && r.right <= innerWidth && r.bottom <= innerHeight,
        ];
      }),
    );
    assert.equal(dots.length, 8);
    for (const [w, h, name, whole] of dots) assert.ok(w >= 48 && h >= 48 && name && whole, String([w, h, name, whole]));
    const high = await t.p.evaluate(() => document.getElementById('look').offsetHeight);
    await t.press('[data-name=blue]');
    await rest(300);
    assert.equal(await green(), 'rgb(44, 102, 184)');
    assert.equal(await t.p.locator('#dots [aria-pressed=true] .icon').isVisible(), true);
    assert.equal(await t.p.textContent('#look-says'), 'After the next start');
    await t.press('[data-name=red]');
    await rest(300);
    assert.equal(await green(), 'rgb(44, 102, 184)');
    assert.equal(await t.p.textContent('#look-says'), 'The box did not save it');
    assert.equal(
      await t.p.evaluate(() => document.getElementById('look').offsetHeight),
      high,
      'the sheet keeps its height',
    );
    await t.tap(200, 40);
    await rest(400);
    assert.deepEqual(
      await t.p.evaluate(() => [
        document.getElementById('look').open,
        document.getElementById('settings').open,
        document.querySelector('.line .is').innerText,
      ]),
      [false, true, 'Blue\nAfter the next start'],
    );
    await t.press('.line >> nth=0');
    await rest(450);
    assert.equal(
      await t.p.evaluate(() => document.getElementById('look').contains(document.activeElement)),
      true,
      'the focus stays on the sheet',
    );
    await t.tap(200, 40);
    await rest(400);
    assert.deepEqual(await places(), before);
    await t.done();
  },
  async '12 a name is only ever text, wherever it stands'() {
    const bad = '<img src=x onerror="globalThis.bad=1"><script>bad=1</script>',
      evil = { kind: 'game"><b>', id: '"><b>', name: bad, under: bad, picture: 'javascript:globalThis.bad=1' },
      on = { ...zelda, name: bad };
    const t = await page({
      recent: [evil],
      state: { now: on, job: { name: bad, text: bad, state: 'failed', age: 1 }, tv },
      api: (name, body) =>
        name === 'search'
          ? [200, { want: bad, groups: [{ label: bad, kind: 'game', best: 1, rows: [evil] }] }]
          : body && name !== 'cancel'
            ? [name === 'key' ? 409 : 502, { error: bad, now: on }]
            : undefined,
    });
    const clean = async where => {
      await rest(150);
      assert.deepEqual(
        await t.p.evaluate(() => [globalThis.bad, document.querySelectorAll('img[onerror], body script, b').length]),
        [undefined, 0],
        where,
      );
    };
    await clean('the first page');
    await t.p.fill('#q', 'x');
    await rest(500);
    await clean('the list');
    assert.equal(await t.p.textContent('#found h2'), bad);
    await t.press('.row');
    await rest(450);
    await clean('the sheet');
    await t.press('#ready');
    await clean('an error');
    assert.equal(await t.p.textContent('#trouble'), bad);
    await t.p.evaluate(() => document.getElementById('sheet').close());
    await t.press('#to-pad');
    await t.press('[data-key=home]');
    await clean('the remote');
    await t.done();
  },
  async '13 every language fits on a small phone, and says every word'() {
    for (const locale of ['en-US', 'de-DE', 'es-ES', 'fr-FR']) {
      const films = true,
        state = { now: { ...zelda, name: 'Zelda' }, job: null, tv: { ...tv, input: null }, films };
      let on = state;
      const t = await page(
        {
          api: (name, body) =>
            name === 'state' || body?.works
              ? [200, on]
              : name === 'input'
                ? [200, { input: null, found: 2, ways: 3 }]
                : undefined,
        },
        640,
        360,
        locale,
      );
      const fits = async where => {
        await rest(150);
        assert.deepEqual(
          await t.p.evaluate(() => {
            const wide = [...document.querySelectorAll('button, h2, label, p')]
              .filter(b => b.offsetParent && b.scrollWidth > b.clientWidth + 1)
              .map(b => b.id || b.textContent);
            return [
              document.documentElement.scrollWidth <= innerWidth,
              wide,
              [...document.querySelectorAll('button')]
                .filter(b => b.offsetParent && !b.textContent.trim() && !b.getAttribute('aria-label'))
                .map(b => b.id),
            ];
          }),
          [true, [], []],
          locale + ': ' + where,
        );
      };
      assert.equal(await t.p.evaluate(() => document.documentElement.lang), locale.slice(0, 2));
      await fits('the first page');
      await t.press('#to-pad');
      await fits('the remote, a game on');
      on = { ...state, now: menu };
      await rest(2100);
      await fits('the remote');
      await t.press('#to-hdmi');
      await rest(450);
      await fits('the input');
      await t.press('[data-port="2"]');
      await fits('the question');
      await t.press('#right-yes');
      await rest(400);
      on = { ...state, tv: { paired: false, near: true } };
      await rest(2100);
      await fits('connect');
      await t.press('#to-find');
      await t.press('.row');
      await rest(450);
      await fits('the sheet');
      await t.done();
    }
  },
  async '14 a home without a TV to connect and without films: what is there fits together'() {
    const t = await page(
      { state: { now: menu, job: null, tv: { paired: false, near: false }, films: false }, recent: [] },
      640,
    );
    assert.deepEqual(
      await t.p.evaluate(() => [
        document.querySelectorAll('.tries .row').length,
        document.getElementById('q').placeholder,
        document.body.innerText.match(/movie|TMDB|Kodi/i),
      ]),
      [1, 'Game', null],
    );
    await t.press('#to-pad');
    await rest(150);
    assert.deepEqual(
      await t.p.evaluate(() =>
        [...document.querySelectorAll('#places button')]
          .filter(b => b.offsetParent)
          .map(b => [b.textContent, getComputedStyle(b).borderRadius]),
      ),
      [['Games', '12px']],
    );
    assert.deepEqual([await t.p.isVisible('#head'), await t.p.isVisible('#write')], [false, false]);
    await t.press('[data-key=home]');
    await rest(100);
    assert.equal(t.sent.at(-1).to, 'box');
    await t.done();
  },
  async '15 letters 1.4 times as large, and a long name: nothing is cut off, and all of it can be reached'() {
    chosen = { ...chosen, name: 'Wohnzimmer hinten links' };
    letters = 1.4;
    try {
      for (const [locale, width] of [
        ['en-US', 360],
        ['de-DE', 360],
        ['es-ES', 412],
        ['fr-FR', 360],
      ]) {
        let on = { now: { ...zelda, name: 'Zelda' }, job: null, tv, films: true, kodi: true };
        const t = await page(
          {
            api: name =>
              name === 'state' ? [200, on] : name === 'show' ? [200, { seasons: [[1, 12]], next: [1, 10] }] : undefined,
            recent: [{ ...row(1), kind: 'show' }, row(2), row(3)],
          },
          640,
          width,
          locale,
        );
        const fits = async where => {
          await rest(200);
          if (process.env.PICTURES)
            await t.p.screenshot({ path: path.join(process.env.PICTURES, `${locale}-${where}.png`) });
          assert.deepEqual(
            await t.p.evaluate(
              width => [
                [...document.querySelectorAll('button, input, select, strong')]
                  .filter(b => b.offsetParent && b.getBoundingClientRect().right > width)
                  .map(b => b.id || b.textContent),
                [...document.querySelectorAll('button:not([data-to]), h1, h2, label, p, #says, dialog[open]')]
                  .filter(
                    b =>
                      b.offsetParent &&
                      (b.scrollWidth > b.clientWidth + 1 ||
                        (!b.closest('.art, .shelf') && b.scrollHeight > b.clientHeight + 2)),
                  )
                  .map(b => b.id || b.textContent),
              ],
              width,
            ),
            [[], []],
            locale + ': ' + where,
          );
        };
        await fits('first');
        await t.press('#to-pad');
        await fits('remote');
        on = { ...on, job: { name: 'Zelda', text: 'x', state: 'working', age: 1 } };
        await rest(2100);
        await fits('working');
        await t.press('#to-find');
        await t.press('.row');
        await rest(500);
        await fits('sheet');
        await t.done();
      }
    } finally {
      chosen = { ...chosen, name: 'Attic' };
      letters = 1;
    }
  },
  async '16 where somebody left off: a row that a finger pushes along, and a tap that opens'() {
    const half = { kind: 'movie', id: 5, name: 'Five', under: '1999', picture: '', at: 46 },
      again = [
        { label: 'Continue watching', rows: [half] },
        { label: 'Continue playing', rows: Array.from({ length: 8 }, (_, n) => row(n)) },
      ];
    const t = await page({ api: name => (name === 'recent' ? [200, { recent: [], again }] : undefined) }, 850, 360);
    const reel = () => t.p.evaluate(() => document.querySelectorAll('.reel')[1].scrollLeft);
    const [x, y] = await t.middle('.reel >> nth=1 >> .row >> nth=2');
    await t.down(x, y);
    for (let i = 1; i <= 10; i++) {
      await t.move(x - 18 * i, y);
      await rest(16);
    }
    await t.up();
    await rest(500);
    assert.ok((await reel()) > 100, 'it goes along');
    assert.deepEqual(
      await t.p.evaluate(() => [
        document.getElementById('sheet').open,
        scrollX,
        document.documentElement.scrollWidth <= 360,
      ]),
      [false, 0, true],
    );
    assert.ok(
      await t.p.evaluate(() => {
        const bar = document.querySelector('.at span').getBoundingClientRect(),
          all = document.querySelector('.at').getBoundingClientRect();
        return Math.abs(bar.width / all.width - 0.46) < 0.02;
      }),
    );
    await t.press('.reel .row');
    await rest(450);
    assert.equal(await t.p.textContent('#play'), 'Resume');
    await t.press('#play');
    await rest(150);
    assert.equal(t.sent.at(-1).resume, true);
    assert.ok((await reel()) > 100, 'and stays where it was');
    await t.done();
  },
  async '17 the filter: nothing moves from games to films, all of it fits and can be hit, in every language and size'() {
    const filters = {
      consoles: [
        ['gb', 'Game Boy'],
        ['ngpc', 'Neo Geo Pocket Color'],
      ],
      players: true,
      watched: true,
    };
    try {
      for (const [locale, width, size] of [
        ['en-US', 412, 1],
        ['de-DE', 320, 1],
        ['fr-FR', 320, 1],
        ['es-ES', 360, 1.4],
        ['fr-FR', 360, 1.4],
        ['de-DE', 360, 1.4],
      ]) {
        letters = size;
        const t = await page({ api: name => (name === 'filters' ? [200, filters] : undefined) }, 640, width, locale),
          where = `${locale} ${width} ${size}`;
        const top = () =>
            t.p.evaluate(() =>
              ['sift-show', 'kinds', 'q', 'to-sift'].map(id => document.getElementById(id).getBoundingClientRect().top),
            ),
          before = await t.p.evaluate(() => document.getElementById('q').getBoundingClientRect().top);
        await t.press('#to-sift');
        await rest(500);
        const at = await top();
        assert.equal(at[2], before);
        const fits = async what =>
          assert.deepEqual(
            await t.p.evaluate(
              width =>
                [...document.querySelectorAll('#sift, #sift button, #sift select, #sift h2, #sifted, #to-sift')]
                  .filter(b => b.offsetParent || b.id === 'sift')
                  .filter(b => {
                    const r = b.getBoundingClientRect();
                    return (
                      r.right > width ||
                      r.left < 0 ||
                      (b.id !== 'sift' && b.scrollWidth > b.clientWidth + 1) ||
                      (b.tagName === 'BUTTON' && (r.height < 44 || r.width < 44))
                    );
                  })
                  .map(b => b.id || b.textContent),
              width,
            ),
            [],
            `${where}: ${what}`,
          );
        await fits('games');
        await t.press('[data-players="4"]');
        await t.press('[data-kind=movie]');
        await rest(150);
        assert.deepEqual(await top(), at, where);
        await fits('films');
        await t.press('#short');
        await t.press('[data-kind=show]');
        await rest(100);
        assert.deepEqual(await top(), at, where);
        await t.press('[data-kind=movie]');
        await t.press('#sift-show');
        await rest(500);
        await fits('on');
        assert.equal(await t.p.isVisible('#sifted'), true);
        assert.equal((await top())[2], before);
        await t.press('#sifted');
        await rest(200);
        assert.equal(await t.p.isVisible('#sifted'), false);
        await t.done();
      }
    } finally {
      letters = 1;
    }
  },
  async '18 whatever is on, whatever is said: no button of the bar moves, and no line of it is cut off, in every language and size'() {
    const box = l => JSON.parse(fs.readFileSync(path.join(here, `../remote/words/${l}.json`), 'utf8')).box,
      film = { place: 'kodi', name: 'Dune', key: 'f', paused: true };
    try {
      for (const [locale, width, height, size] of [
        ['en-US', 390, 844, 1],
        ['de-DE', 360, 640, 1.4],
        ['fr-FR', 360, 640, 1.4],
        ['es-ES', 360, 640, 1],
        ['de-DE', 844, 390, 1],
        ['fr-FR', 740, 360, 1],
        ['de-DE', 640, 360, 1.4],
        ['de-DE', 600, 480, 1.4],
        ['de-DE', 568, 320, 1],
      ]) {
        letters = size;
        const say = box(locale.slice(0, 2)),
          job = (state, text) => ({ name: 'Dune', state, text, age: 1 }),
          where = `${locale} ${width} ${size}`,
          world = { state: { now: menu, job: null, tv } },
          t = await page(world, height, width, locale);
        const places = () =>
            t.p.evaluate(() =>
              [...document.querySelectorAll('#keys button, nav button, nav .icon')].map(b => {
                const r = b.getBoundingClientRect();
                return [r.x, r.y, r.width, r.height].map(Math.round).join();
              }),
            ),
          before = await places();
        for (const [now, doing] of [
          [zelda, null],
          [film, null],
          [{ place: '', key: '', name: '' }, null],
          [menu, job('working', say.starting)],
          [menu, job('waiting', say.waiting)],
          [zelda, job('waiting', say.waiting)],
          ...['cancel_not', 'play_not', 'game_gone', 'kodi_stock'].map(k => [menu, job('failed', say[k])]),
        ]) {
          world.state = { now, job: doing, tv };
          await t.p.evaluate(() => poll());
          await rest(60);
          assert.deepEqual(await places(), before, where);
          assert.deepEqual(
            await t.p.evaluate(() => {
              const how = document.getElementById('how'),
                range = document.createRange(),
                stop = document.getElementById('stop').getBoundingClientRect();
              range.selectNodeContents(document.getElementById('stop'));
              const word = range.getBoundingClientRect();
              const all = document.createRange();
              all.selectNodeContents(how);
              const box = document.getElementById('cancel').getBoundingClientRect(),
                under = [...document.querySelectorAll('#keys button')].some(b => {
                  const r = b.getBoundingClientRect();
                  return (
                    box.width && r.left < box.right && r.right > box.left && r.top < box.bottom && r.bottom > box.top
                  );
                });
              return [
                (all.getBoundingClientRect().width <= how.clientWidth || innerWidth === 640) && !under,
                parseFloat(getComputedStyle(how).fontSize) >= 13,
                word.left - stop.left >= 4 && stop.right - word.right >= 4,
              ];
            }),
            [true, true, true],
            `${where}: ${doing?.text} ${now.name}`,
          );
        }
        await t.press('#to-pad');
        await rest(100);
        assert.deepEqual(await places(), before, where + ': the other tab');
        await t.done();
      }
    } finally {
      letters = 1;
    }
  },
  async '19 the phone on its side: the whole remote above the bar, and what a sheet is for in sight'() {
    for (const [width, height] of [
      [844, 390],
      [740, 360],
      [640, 360],
    ]) {
      const t = await page(
        { api: name => (name === 'filters' ? [200, { consoles: [], players: true, watched: true }] : undefined) },
        height,
        width,
      );
      await t.press('#to-pad');
      await rest(150);
      assert.deepEqual(
        await t.p.evaluate(() => {
          const top = document.getElementById('foot').getBoundingClientRect().top;
          return [
            document.documentElement.scrollHeight <= innerHeight,
            [...document.querySelectorAll('#pad button, #words')].filter(
              b => b.offsetParent && b.getBoundingClientRect().bottom > top,
            ).length,
            [...document.querySelectorAll('button')]
              .filter(b => b.offsetParent && (b.offsetWidth < 44 || b.offsetHeight < 44))
              .map(b => b.id),
          ];
        }),
        [true, 0, []],
        width + ' wide',
      );
      await t.press('#to-find');
      await t.press('#to-sift');
      await rest(450);
      const [, y] = await t.middle('#sift-show');
      assert.ok(y < height - 20, 'Show can be seen');
      if (width > 640)
        assert.equal(
          await t.p.evaluate(() => {
            const s = document.getElementById('sift');
            return s.scrollHeight <= s.clientHeight;
          }),
          true,
          width + ': all of the filter at once',
        );
      await t.done();
    }
    /* A sheet that is higher than the page goes with the finger, and what has the focus is not behind its buttons. */
    letters = 1.4;
    try {
      const t = await page(
        { api: name => (name === 'filters' ? [200, { consoles: [], players: true, watched: true }] : undefined) },
        500,
        360,
      );
      await t.press('#to-sift');
      await rest(500);
      await t.down(100, 300);
      for (let i = 1; i <= 8; i++) {
        await t.move(100, 300 - 20 * i);
        await rest(16);
      }
      await t.up();
      await rest(300);
      assert.ok((await t.p.evaluate(() => document.getElementById('sift').scrollTop)) > 20, 'it scrolls');
      await t.p.evaluate(() => {
        document.getElementById('sift').scrollTop = 0;
      });
      for (const id of ['console', 'never-played']) {
        await t.p.focus('#' + id);
        await rest(100);
        assert.ok(
          await t.p.evaluate(
            id =>
              document.getElementById(id).getBoundingClientRect().bottom <=
              document.querySelector('#sift .choose').getBoundingClientRect().top + 1,
            id,
          ),
          id,
        );
      }
      await t.done();
    } finally {
      letters = 1;
    }
  },
  async '20 a code: with the keyboard up Continue can be hit, and a wrong one moves nothing'() {
    try {
      for (const [locale, size] of [
        ['en-US', 1],
        ['de-DE', 1.4],
        ['fr-FR', 1.4],
        ['es-ES', 1.4],
      ]) {
        letters = size;
        const say = JSON.parse(
          fs.readFileSync(path.join(here, `../remote/words/${locale.slice(0, 2)}.json`), 'utf8'),
        ).box;
        let what = 'code_wrong';
        const t = await page(
          {
            shut: true,
            api: name => (name === 'state' ? [401, {}] : name === 'code' ? [403, { error: say[what] }] : undefined),
          },
          640,
          360,
          locale,
        );
        await t.press('#allow');
        await rest(150);
        const places = () =>
            t.p.evaluate(() =>
              ['code', 'allow'].map(id => Math.round(document.getElementById(id).getBoundingClientRect().top)),
            ),
          before = await places();
        for (what of ['code_wrong', 'code_old', 'code_day']) {
          await t.p.fill('#code', '123456');
          await t.press('#enter .go');
          await rest(150);
          assert.equal(await t.p.textContent('#wrong'), say[what]);
          assert.deepEqual(await places(), before, `${locale}: ${say[what]}`);
        }
        assert.equal(await t.p.getAttribute('#code', 'aria-label'), locale === 'es-ES' ? 'Código' : 'Code');
        await t.p.focus('#code');
        await t.p.setViewportSize({ width: 360, height: 340 });
        await rest(150);
        const b = await t.p.locator('#enter .go').boundingBox();
        assert.ok(b.y >= 0 && b.y + b.height <= 340, `${locale}: ${b.y} ${b.height}`);
        await t.p.setViewportSize({ width: 740, height: 360 });
        await rest(100);
        await t.p.focus('#code');
        await t.p.setViewportSize({ width: 740, height: 180 });
        await rest(150);
        const low = await t.p.locator('#enter .go').boundingBox();
        assert.ok(low.y >= 0 && low.y + low.height <= 180, `${locale}, on its side: ${low.y} ${low.height}`);
        await t.done();
      }
    } finally {
      letters = 1;
    }
  },
  async '21 covers: the ring of the one with the focus is whole, no name of a console is torn apart, large letters have large covers'() {
    try {
      for (const size of [1, 1.4]) {
        letters = size;
        const rows = ['GameCube', 'Nintendo 64', 'Super Nintendo Entertainment System', 'Windows'].map((under, n) => ({
            ...row(n),
            name: 'Bookworm ' + n,
            under,
          })),
          t = await page(
            {
              api: name =>
                name === 'recent' ? [200, { recent: [], again: [{ label: 'Continue playing', rows }] }] : undefined,
            },
            640,
            360,
          );
        for (let i = 0; i < 3; i++) await t.p.keyboard.press('Tab');
        const said = await t.p.evaluate(() => {
          const b = document.activeElement,
            s = getComputedStyle(b),
            r = b.getBoundingClientRect(),
            all = b.closest('.reel').getBoundingClientRect(),
            more = parseFloat(s.outlineWidth) + parseFloat(s.outlineOffset),
            line = e => parseFloat(getComputedStyle(e).lineHeight);
          const lines = [...document.querySelectorAll('.shelf small')].map(e => Math.round(e.offsetHeight / line(e)));
          return [
            b.className,
            more > 0 && r.top - more >= all.top && r.bottom + more <= all.bottom && r.left - more >= 0,
            lines[0],
            Math.max(...lines),
          ];
        });
        assert.deepEqual(said, ['row', true, 1, 2], 'letters ' + size);
        await t.done();
      }
    } finally {
      letters = 1;
    }
  },
  async '22 the search field says all of what can be looked for'() {
    try {
      for (const locale of ['en-US', 'de-DE', 'es-ES', 'fr-FR'])
        for (const size of [1, 1.4]) {
          letters = size;
          const t = await page({}, 640, 360, locale);
          assert.ok(
            await t.p.evaluate(() => {
              const q = document.getElementById('q'),
                s = getComputedStyle(q),
                c = document.createElement('canvas').getContext('2d');
              c.font = getComputedStyle(q, '::placeholder').fontSize + ' Forest';
              return (
                c.measureText(q.placeholder).width <=
                q.offsetWidth - 2 - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight)
              );
            }),
            `${locale} ${size}`,
          );
          await t.done();
        }
    } finally {
      letters = 1;
    }
  },
  async '23 for a screen reader: how many were found, no line twice, and whether the TV is on'() {
    const world = { state: { now: menu, job: null, tv } },
      t = await page(world);
    await t.p.evaluate(() => {
      globalThis.again_ = 0;
      new MutationObserver(all => {
        again_ += all.length;
      }).observe(document.getElementById('says'), { childList: true, characterData: true, subtree: true });
    });
    await rest(4300);
    assert.equal(await t.p.evaluate(() => again_), 0, 'the same is not said again');
    await t.p.fill('#q', 'tetris');
    await rest(600);
    assert.deepEqual(
      [await t.p.textContent('#heard'), await t.p.locator('#found[aria-live]').count()],
      ['Games: 12', 0],
    );
    assert.equal(await t.p.getAttribute('#power', 'aria-pressed'), 'true');
    world.state = { ...world.state, tv: { ...tv, on: false } };
    await t.p.evaluate(() => poll());
    await rest(60);
    assert.equal(await t.p.getAttribute('#power', 'aria-pressed'), 'false');
    await t.done();
  },
  async '24 a first page that is long in coming turns its wheel, one that is quick does not'() {
    const t = await page({
      api: async name => {
        if (name === 'recent') await rest(1200);
      },
    });
    const wheel = () => t.p.evaluate(() => +getComputedStyle(document.getElementById('ask'), '::before').opacity);
    await rest(400);
    assert.equal(await wheel(), 1);
    await rest(900);
    assert.equal(await wheel(), 0);
    assert.equal(await t.p.locator('.shelf .row').count(), 3);
    await t.done();
  },
  async '25 the sheet: a tile where there is no picture, and a field that waits still says what it is'() {
    const t = await page({
      recent: [{ ...row(1), kind: 'show' }],
      api: async name => {
        if (name === 'show') await rest(3000);
      },
    });
    await t.press('.row');
    await rest(450);
    assert.deepEqual(
      await t.p.evaluate(() => [
        getComputedStyle(document.querySelector('#poster .art')).backgroundColor !==
          getComputedStyle(document.getElementById('sheet')).backgroundColor,
        getComputedStyle(document.getElementById('season')).opacity,
      ]),
      [true, '1'],
    );
    await t.done();
  },
  async '26 the settings: all lines in every language and size, nothing cut off, nothing jumps, and a finger scrolls them'() {
    try {
      for (const [locale, width, height, size] of [
        ['en-US', 390, 844, 1],
        ['de-DE', 360, 640, 1],
        ['de-DE', 360, 640, 1.4],
        ['es-ES', 360, 640, 1.4],
        ['fr-FR', 360, 640, 1.4],
        ['fr-FR', 740, 360, 1],
      ]) {
        letters = size;
        const now = {},
          language = locale.slice(0, 2),
          answer = settings(now, language),
          t = await page(
            {
              api: async (name, body) => {
                if (name === 'settings') await rest(400);
                return answer(name, body);
              },
            },
            height,
            width,
            locale,
          ),
          where = `${locale} ${width} ${size}`;
        await t.p.evaluate(() => scrollTo(0, 1e6));
        await rest(100);
        await t.press('#to-look');
        await rest(350);
        const top = () =>
            t.p.evaluate(() =>
              ['settings', 'settings-close'].map(id =>
                Math.round(document.getElementById(id).getBoundingClientRect().top),
              ),
            ),
          before = await top();
        await rest(400);
        assert.deepEqual(await top(), before, where);
        assert.equal(await t.p.locator('.line').count(), 20, where);
        const cut = () =>
          t.p.evaluate(() =>
            [...document.querySelectorAll('#settings h2, #settings h3, .line, .line .called, .is > *')]
              .filter(
                e =>
                  e.offsetParent &&
                  (e.scrollWidth > e.clientWidth + 1 ||
                    e.getBoundingClientRect().right > innerWidth ||
                    (e.className === 'line' && e.offsetHeight < 48) ||
                    parseFloat(getComputedStyle(e).fontSize) < 13),
              )
              .map(e => e.textContent),
          );
        assert.deepEqual(await cut(), [], where);
        const high = await t.p.evaluate(() => [...document.querySelectorAll('.line')].map(e => e.offsetTop));
        await t.p.selectOption('.line select >> nth=0', 'large');
        await t.p.selectOption('.line select >> nth=1', 'less');
        await t.p.selectOption('#lines select >> nth=5', 'month first');
        await rest(1500);
        if (size === 1.4) await t.p.evaluate(() => document.documentElement.style.setProperty('--letters', 1.4));
        else await t.p.evaluate(() => document.documentElement.style.setProperty('--letters', 1));
        await rest(100);
        assert.deepEqual(await cut(), [], where + ': with the second word');
        assert.deepEqual(
          await t.p.evaluate(() => [...document.querySelectorAll('.line')].map(e => e.offsetTop)),
          high,
          where + ': no line moves',
        );
        assert.equal(await t.p.locator('.is small:visible').count(), 3);
        await t.p.evaluate(() => {
          document.getElementById('settings').scrollTop = 0;
        });
        await t.down(100, height - 60);
        for (let i = 1; i <= 8; i++) {
          await t.move(100, height - 60 - 15 * i);
          await rest(16);
        }
        await t.up();
        await rest(900);
        assert.ok(
          (await t.p.evaluate(() => document.getElementById('settings').scrollTop)) > 40,
          where + ': it scrolls',
        );
        assert.equal((await top())[1], before[1], 'the way out stays');
        await t.press('#settings-close');
        await rest(400);
        assert.equal(await t.p.evaluate(() => document.getElementById('settings').open), false);
        await t.done();
      }
    } finally {
      letters = 1;
    }
  },
  async '27 the settings count at once: letters, motion, another language; and what the box refuses goes back'() {
    const now = {};
    let language = 'en',
      refuse = false,
      lose = true;
    const t = await page({
      api: (name, body) =>
        name === 'settings' && body && refuse
          ? [502, { error: 'The box did not save it' }]
          : name === 'settings' && body?.name === 'phone_days' && lose && !body.sure
            ? [409, { lose: 2 }]
            : name === 'settings' && body?.name === 'language'
              ? ((now.language = body.value), (language = 'de'), settings(now, 'de')(name))
              : settings(now, language)(name, body),
    });
    const open = async () => {
        await t.p.evaluate(() => scrollTo(0, 1e6));
        await t.press('#to-look');
        await rest(450);
      },
      line = name => t.p.locator('.line', { has: t.p.getByText(name, { exact: true }) }).first(),
      of = () =>
        t.p.evaluate(() => [
          getComputedStyle(document.documentElement).getPropertyValue('--letters').trim(),
          document.documentElement.className,
        ]);
    await open();
    await line('Text size').locator('select').selectOption('large');
    await rest(150);
    await line('Motion').locator('select').selectOption('less');
    await rest(150);
    assert.deepEqual(await of(), ['1.2', 'calm']);
    assert.deepEqual(
      t.sent.filter(s => s.name !== 'x').map(s => [s.name, s.value]),
      [
        ['text', 'large'],
        ['motion', 'less'],
      ],
    );
    refuse = true;
    const buzz = line('Vibration');
    await buzz.click();
    await rest(200);
    assert.equal(await buzz.getAttribute('aria-checked'), 'true');
    assert.equal(await t.p.textContent('#settings-says'), 'The box did not save it');
    refuse = false;
    await buzz.click();
    await rest(200);
    assert.deepEqual(
      [
        await buzz.getAttribute('aria-checked'),
        await t.p.textContent('#settings-says'),
        await t.p.evaluate(() => BOX.vibrate),
      ],
      ['false', '', false],
    );
    const days = line('New code after').locator('select');
    await days.selectOption('30');
    await rest(500);
    assert.equal(await t.p.textContent('#sure-what'), 'Phones that need a new code: 2');
    await t.press('#sure-no');
    await rest(400);
    assert.equal(await days.inputValue(), '365');
    await days.selectOption('30');
    await rest(620);
    await t.press('#sure-yes');
    await rest(400);
    assert.deepEqual([t.sent.at(-1).sure, await days.inputValue()], [true, '30']);
    const row = line('Covers in a row').locator('select');
    await row.selectOption('0');
    await rest(500);
    assert.equal(await t.p.textContent('#sure-what'), 'Forget what was started?');
    await t.press('#sure-no');
    await rest(400);
    assert.equal(await row.inputValue(), '8');
    await line('Name of the box').click();
    await rest(400);
    await t.p.fill('#called', 'Den');
    await t.press('#calls .go');
    await t.p.waitForLoadState();
    await rest(900);
    assert.deepEqual(
      [
        now.name,
        await t.p.evaluate(() => document.getElementById('settings').open),
        await t.p.evaluate(() => location.hash),
      ],
      ['Den', true, ''],
    );
    assert.match(await line('Text size').innerText(), /After the next start/, 'what waits still says so');
    assert.equal(await line('Text size').locator('select').getAttribute('aria-describedby'), 'after-text');
    assert.equal(await t.p.evaluate(() => document.activeElement.id), 'settings-title');
    await t.done();
  },
  async '30 settings changed quickly, one after the other: each arrives, none goes back by itself, and the page begins anew only after the last one'() {
    const now = {};
    let language = 'en',
      bad = false;
    const t = await page({
      api: async (name, body) => {
        if (name !== 'settings') return;
        const old = { ...now };
        if (body) {
          if (bad) {
            await rest(200);
            return [502, { error: 'The box did not save it' }];
          }
          now[body.name] = body.value;
          if (body.name === 'language') language = 'de';
        }
        const said = settings(body ? now : old, language)(name);
        await rest(250);
        return said;
      },
    });
    await t.p.evaluate(() => scrollTo(0, 1e6));
    await t.press('#to-look');
    await rest(700);
    const put = (name, value) =>
        t.p.evaluate(
          ([name, value]) => {
            change(LINES.get(name), value);
          },
          [name, value],
        ),
      shown = (...names) => t.p.evaluate(names => names.map(n => LINES.get(n).value), names);
    await t.p.evaluate(() => {
      globalThis.first = 1;
    });
    for (const [name, value] of [
      ['language', 'de'],
      ['ready', 30],
      ['clock', '24'],
      ['vibrate', false],
    ])
      await put(name, value);
    await rest(300);
    assert.deepEqual(
      await shown('ready', 'clock', 'vibrate'),
      [30, '24', false],
      'an answer from before does not take them back',
    );
    assert.equal(await t.p.evaluate(() => globalThis.first), 1);
    await rest(2600);
    assert.deepEqual(now, { language: 'de', ready: 30, clock: '24', vibrate: false });
    assert.deepEqual(
      [await t.p.evaluate(() => globalThis.first), await t.p.evaluate(() => document.getElementById('settings').open)],
      [undefined, true],
      'it has begun anew',
    );
    language = 'en';
    await rest(400);
    t.sent.length = 0;
    for (const v of [true, false, true]) await put('vibrate', v);
    await rest(1100);
    assert.deepEqual([now.vibrate, ...(await shown('vibrate')), t.sent.length <= 2], [true, true, true]);
    bad = true;
    await put('ready', 60);
    await put('ready', 15);
    await put('vibrate', false);
    await put('vibrate', true);
    await rest(1200);
    assert.deepEqual(await shown('ready', 'vibrate'), [30, true], 'what the box has');
    bad = false;
    await t.press('#settings-close');
    await rest(350);
    await t.p.evaluate(() => {
      openSettings();
      change(LINES.get('motion'), 'less');
    });
    await rest(900);
    assert.deepEqual([now.motion, ...(await shown('motion'))], ['less', 'less'], 'reading does not overtake');
    await t.done();
  },
  async '31 a box that is silent: the sheet says so, and fills itself when it answers'() {
    let silent = true;
    const t = await page({
      api: async (name, body) =>
        name !== 'settings' ? undefined : silent ? (await rest(700), 'gone') : settings()(name, body),
    });
    await t.p.evaluate(() => scrollTo(0, 1e6));
    await t.press('#to-look');
    await rest(550);
    assert.equal(
      await t.p.evaluate(() => +getComputedStyle(document.getElementById('lines'), '::before').opacity),
      1,
      'the wheel',
    );
    await rest(500);
    assert.equal(await t.p.textContent('#settings-says'), 'The box does not answer');
    silent = false;
    await rest(2600);
    assert.deepEqual([await t.p.locator('.line').count(), await t.p.textContent('#settings-says')], [20, '']);
    await t.done();
  },
  async '32 the phones: who was let in, another name, and out, in every language and size'() {
    try {
      for (const [locale, width, size] of [
        ['en-US', 390, 1],
        ['de-DE', 360, 1.4],
        ['fr-FR', 360, 1.4],
        ['es-ES', 360, 1],
      ]) {
        letters = size;
        const all = PHONES(),
          t = await page({ api: people(all) }, 640, width, locale),
          where = `${locale} ${size}`;
        await t.p.evaluate(() => scrollTo(0, 1e6));
        await t.press('#to-look');
        await rest(500);
        await t.p.evaluate(() => {
          document.getElementById('settings').scrollTop = 1e6;
        });
        await rest(100);
        const last = t.p.locator('#lines .line').last();
        assert.match(await last.innerText(), /3$/);
        await last.click();
        await rest(450);
        const rows = t.p.locator('#let-in .line');
        assert.equal(await rows.count(), 3);
        assert.deepEqual(
          await t.p.evaluate(() =>
            [...document.querySelectorAll('#phones h2, #phones .line, #phones .line span, #phones small')]
              .filter(
                e =>
                  (e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline') ||
                  e.getBoundingClientRect().right > innerWidth ||
                  (e.className === 'line' && e.offsetHeight < 48),
              )
              .map(e => e.textContent),
          ),
          [],
          where,
        );
        await rows.nth(1).click();
        await rest(450);
        assert.equal(await t.p.isVisible('#call-forget'), true);
        if (size === 1 && width === 390) {
          await t.p.fill('#called', 'Ana');
          await t.press('#calls .go');
          await rest(450);
          assert.match(await rows.nth(1).innerText(), /^Ana/);
          await rows.nth(1).click();
          await rest(400);
          await t.press('#call-forget');
          await rest(400);
          assert.equal(await t.p.textContent('#sure-what'), 'Forget Ana?');
          await t.press('#sure-no');
          await rest(400);
          assert.equal(all.length, 3);
          await t.press('#call-forget');
          await rest(620);
          await t.press('#sure-yes');
          await rest(500);
          assert.deepEqual(
            [all.length, await rows.count(), await t.p.evaluate(() => document.getElementById('call').open)],
            [2, 2, false],
          );
          await rows.nth(0).click();
          await rest(400);
          await t.press('#call-forget');
          await rest(620);
          assert.equal(await t.p.textContent('#sure-what'), 'Forget this phone? It will need a new code');
          await t.press('#sure-yes');
          await rest(400);
          assert.equal(t.sent.at(-1).here, true);
          assert.equal(await t.p.textContent('#lines .line >> nth=-1'), 'Phones1After the next start');
          await t.p.evaluate(() => {
            for (const s of ['phones', 'settings']) document.getElementById(s).close();
            rename({ value: 'x' });
          });
          assert.equal(await t.p.isVisible('#call-forget'), false, 'the box cannot be forgotten');
        }
        await t.done();
      }
    } finally {
      letters = 1;
    }
  },
  async '33 a new phone: said once when the page is opened, above the list from the start, and what is tapped away moves nothing'() {
    const news = [{ id: 'b'.repeat(16), name: 'Pixel 7' }],
      t = await page({ api: people(PHONES(), news) });
    await rest(200);
    const top = () => t.p.evaluate(() => document.querySelector('.shelf').getBoundingClientRect().top),
      before = await top();
    assert.equal(await t.p.textContent('.news'), 'New phone: Pixel 7');
    assert.deepEqual(
      t.sent.map(s => [s.name, s.seen]),
      [['phones', ['b'.repeat(16)]]],
    );
    assert.deepEqual(
      await t.p.evaluate(
        () =>
          [...document.querySelectorAll('.news button')].filter(b => b.offsetHeight < 44 || b.offsetWidth < 44).length,
      ),
      0,
    );
    await t.press('.news button >> nth=1');
    await rest(100);
    assert.equal(await t.p.isVisible('.news button'), false);
    assert.equal(await top(), before);
    await t.p.evaluate(() => recent());
    await rest(200);
    assert.equal(await top(), before);
    await t.p.fill('#q', 'tetris');
    await rest(600);
    assert.equal(await t.p.locator('.news').count(), 0);
    await t.done();
    const u = await page({ api: people(PHONES(), [{ id: 'b'.repeat(16), name: 'Pixel 7' }]) });
    await rest(200);
    await u.press('.news button');
    await rest(500);
    assert.equal(await u.p.evaluate(() => document.getElementById('phones').open), true);
    assert.equal(await u.p.locator('#let-in .line').count(), 3);
    await u.done();
  },
  async '34 no row of quick taps puts a phone out, and coming back nothing moves away from under a finger'() {
    for (const [width, size] of [
      [390, 1],
      [360, 1.4],
    ])
      try {
        letters = size;
        const all = PHONES(),
          t = await page({ api: people(all) }, 640, width);
        await t.p.evaluate(() => {
          openPhones();
        });
        await rest(500);
        for (const pause of [80, 150, 300, 450]) {
          const at = await t.middle('#let-in .line >> nth=2');
          for (let i = 0; i < 4; i++) {
            await t.tap(...at);
            await rest(pause);
          }
          await rest(500);
          assert.equal(all.length, 3, `${width}, ${pause} ms on a row`);
          await t.p.evaluate(() => {
            for (const s of ['sure', 'call']) document.getElementById(s).close();
            if (!document.getElementById('phones').open) openPhones();
          });
          await rest(450);
        }
        await t.press('#let-in .line >> nth=1');
        await rest(450);
        const at = await t.middle('#call-forget');
        for (let i = 0; i < 4; i++) {
          await t.tap(...at);
          await rest(180);
        }
        await rest(600);
        assert.equal(all.length, 3, 'on Forget');
        await t.done();
      } finally {
        letters = 1;
      }
    const news = [],
      t = await page({
        api: async (...what) => {
          if (what[0] === 'recent') await rest(150);
          return people(PHONES(), news)(...what);
        },
      });
    await rest(300);
    news.push({ id: 'b'.repeat(16), name: 'Pixel 7' });
    await t.p.evaluate(() => {
      slept = Date.now() - 61000;
      document.onvisibilitychange();
    });
    const [x, y] = await t.middle('.shelf .row');
    await t.tap(x, y);
    await rest(60);
    assert.equal(
      await t.p.evaluate(() => document.getElementById('sheet').open),
      false,
      'not before it is known what stands above',
    );
    await rest(300);
    assert.equal(await t.p.textContent('.news'), 'New phone: Pixel 7');
    await t.press('.shelf .row');
    await rest(200);
    assert.equal(await t.p.evaluate(() => document.getElementById('sheet').open), true);
    await t.done();
  },
  async '35 too many codes, or none that the TV can show: there is a field for the one from the box; and an error is said below a new phone, too'() {
    const t = await page({
      shut: true,
      api: name =>
        name === 'state'
          ? [401, {}]
          : name === 'pair'
            ? [429, { error: 'Try again in ten minutes', by_hand: '/x code' }]
            : undefined,
    });
    await t.press('#allow');
    await rest(200);
    assert.deepEqual(
      [await t.p.isVisible('#code'), await t.p.textContent('#wrong'), await t.p.textContent('#by-hand code')],
      [true, 'Try again in ten minutes', '/x code'],
    );
    await t.done();
    let silent = false;
    const news = [{ id: 'b'.repeat(16), name: 'Pixel 7' }],
      u = await page({ api: (...what) => (silent ? 'gone' : people(PHONES(), news)(...what)) });
    await rest(200);
    await u.p.fill('#q', 'tetris');
    await rest(600);
    silent = true;
    await u.p.fill('#q', '');
    await rest(700);
    assert.match(await u.p.textContent('#found'), /The box does not answer/);
    await u.done();
  },
  async '28 the button for the TV: on, off and silent look different, not by colour alone; Mute shows that it is muted'() {
    const world = { state: { now: menu, job: null, tv: { ...tv, muted: true } } },
      t = await page(world),
      look = async said => {
        if (said) {
          world.state = { ...world.state, tv: { ...tv, ...said } };
          await t.p.evaluate(() => poll());
          await rest(60);
        }
        return t.p.evaluate(() => {
          const b = document.getElementById('power');
          return [
            document.getElementById('power-icon').getAttribute('href'),
            b.className,
            b.getAttribute('aria-label'),
            b.disabled,
          ];
        });
      };
    await t.press('#to-pad');
    await rest(100);
    assert.deepEqual(await look(), ['#i-power', 'on', 'TV on or off', false]);
    assert.equal(await t.p.getAttribute('#mute', 'aria-pressed'), 'true');
    assert.deepEqual(await look({ on: false }), ['#i-power-off', 'off', 'TV on or off, TV off', false]);
    assert.deepEqual(
      await look({ there: false }),
      ['#i-power-off', 'off', 'TV on or off, TV off', false],
      'a line that is gone for a moment says nothing',
    );
    await t.p.evaluate(() => {
      heard -= 8000;
    });
    assert.deepEqual(await look({ there: false }), [
      '#i-power-gone',
      'gone',
      'TV on or off, TV does not answer',
      false,
    ]);
    assert.deepEqual((await look({ muted: false }))[1], 'on');
    assert.equal(await t.p.getAttribute('#mute', 'aria-pressed'), 'false');
    const seen = await t.p.evaluate(() => {
      const b = document.getElementById('power'),
        say = how => {
          b.className = how;
          b.style.transition = 'none';
          const s = getComputedStyle(b);
          return [s.color, s.backgroundColor];
        },
        lum = c => {
          const f = c
            .match(/[\d.]+/g)
            .slice(0, 3)
            .map(v => ((v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
          return 0.2126 * f[0] + 0.7152 * f[1] + 0.0722 * f[2];
        };
      return ['off', 'gone'].map(how => {
        const [a, z] = say(how).map(lum);
        return (Math.max(a, z) + 0.05) / (Math.min(a, z) + 0.05);
      });
    });
    assert.ok(
      seen.every(c => c >= 4.5),
      String(seen),
    );
    await t.done();
  },
  async '29 the line that the app puts at the end of the first page has its place after Settings and TV input'() {
    const t = await page();
    await t.p.evaluate(() => {
      const b = document.createElement('button'),
        like = document.getElementById('to-look');
      b.id = 'to-lock';
      b.className = 'more';
      b.innerHTML = '<svg class="icon"><use href="#i-remote"/></svg><span>Lock screen</span>';
      document.getElementById('to-input').after(b);
      new MutationObserver(() => {
        b.hidden = like.hidden;
      }).observe(like, { attributes: true, attributeFilter: ['hidden'] });
    });
    const at = () =>
      t.p.evaluate(() =>
        ['to-look', 'to-input', 'to-lock'].map(id => {
          const b = document.getElementById(id),
            r = b.getBoundingClientRect(),
            w = b.querySelector('span').getBoundingClientRect();
          return b.offsetParent ? [Math.round(r.top), Math.round(r.height), Math.round(w.left)] : null;
        }),
      );
    const [a, b, c] = await at();
    assert.ok(a[0] < b[0] && b[0] < c[0]);
    assert.ok(a[1] === c[1] && a[2] === b[2] && b[2] === c[2], String([a, b, c]));
    await t.p.fill('#q', 'tetris');
    await rest(700);
    assert.deepEqual(await at(), [null, null, null]);
    await t.done();
  },
};
let bad = 0; const began = Date.now();
const asked = Object.entries(tests).filter(([name]) => name.startsWith(process.env.ONLY || ''));
for (const [name, test] of asked)
  try {
    await test();
    console.log('ok   ' + name);
  } catch (e) {
    bad++;
    console.log('FAIL ' + name + '\n     ' + e.message.split('\n').slice(0, 12).join('\n     '));
  }
await browser.close();
server.close();
console.log(`${asked.length - bad} of ${asked.length}, ${((Date.now() - began) / 1000).toFixed(0)} s`);
process.exit(bad ? 1 : 0);
