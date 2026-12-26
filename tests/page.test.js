// node --test --test-force-exit tests/page.test.js
const test = require('node:test'),
  assert = require('node:assert'),
  fs = require('node:fs'),
  vm = require('node:vm'),
  path = require('node:path');
const words = language => ({
  lang: language,
  ...JSON.parse(fs.readFileSync(path.join(__dirname, `../remote/words/${language}.json`), 'utf8')).page,
});
function page(fetch, patience, keys = [], ports = [], box = {}, more = {}) {
  const made = {},
    element = id =>
      (made[id] ??= {
        id,
        hidden: false,
        textContent: '',
        value: '',
        disabled: false,
        children: [],
        classList: {
          toggle(n, on) {
            this[n] = on;
          },
          add(n) {
            this[n] = true;
          },
          remove(n) {
            this[n] = false;
          },
        },
        dataset: {},
        setAttribute(n, v) {
          this[n] = v;
        },
        removeAttribute() {},
        append() {},
        replaceChildren(...k) {
          this.children = k;
        },
        focus() {
          world.document.activeElement = this;
        },
        blur() {},
        select() {},
        setPointerCapture() {},
        getBoundingClientRect: () => ({ top: 600 }),
        offsetHeight: 300,
        style: {
          setProperty(n, v) {
            this[n] = v;
          },
          removeProperty(n) {
            delete this[n];
          },
        },
        remove() {},
        addEventListener() {},
        showModal() {
          this.open = true;
        },
        close() {
          this.open = false;
          this.onclose?.();
        },
      });
  let world;
  world = {
    navigator: {},
    document: {
      getElementById: element,
      querySelectorAll: what => (what === '[data-key]' ? keys : what === '[data-port]' ? ports : more[what] || []),
      createElement: () => element('new' + Math.random()),
      hidden: false,
      body: element('body'),
      documentElement: element('root'),
    },
    fetch,
    setTimeout,
    clearTimeout,
    URLSearchParams,
    AbortController,
    DOMException,
    Date,
    Math,
    console,
    confirm: () => true,
  };
  vm.createContext(world);
  vm.runInContext(
    `const WORDS = ${JSON.stringify(words('en'))}, BOX = ${JSON.stringify({ name: 'Living room', volume: 'tv', vibrate: true, motion: 'full', ...box })}`,
    world,
  );
  let code = fs.readFileSync(path.join(__dirname, '../remote/page/page.js'), 'utf8');
  if (patience) code = code.replace('state: 7000', 'state: ' + patience);
  vm.runInContext(code, world); world.$ = element; world.run = s => vm.runInContext(s, world); return world;
}
const answer = (body, status = 200) => Promise.resolve({ ok: status < 300, status, json: () => Promise.resolve(body) });
const menu = { place: 'menu', name: '', key: '', paused: false },
  zelda = { place: 'game', name: 'Zelda', key: 'game:/z', paused: false },
  rest = ms => new Promise(r => setTimeout(r, ms));
const quiet = body => url => answer(url.includes('recent') ? { recent: [] } : body);

test('an older answer does not replace a newer one', async () => {
  const p = page(quiet({ now: menu, job: null })); await rest(20);
  p.run(
    `take({ now: ${JSON.stringify(menu)}, job: { name: 'Tetris', text: 'Starting', state: 'working', age: 0 } }, 50); take({ now: ${JSON.stringify(menu)}, job: null }, 49)`,
  );
  assert.equal(p.$('what').textContent, 'Tetris'); assert.equal(p.$('cancel').hidden, false); p.document.hidden = true;
});
test('a failure shows while something is on', async () => {
  const p = page(
    quiet({ now: zelda, job: { name: 'Tetris', text: 'The game did not close', state: 'failed', age: 3 } }),
  );
  await rest(20);
  assert.equal(p.$('how').textContent, 'The game did not close'); p.document.hidden = true;
});
test('the controls stay while a Ready waits', async () => {
  const p = page(
    quiet({ now: zelda, job: { name: 'Tetris', text: 'Waiting for a controller', state: 'waiting', age: 3 } }),
  );
  await rest(20);
  assert.deepEqual(
    [
      p.$('what').textContent,
      p.$('how').textContent,
      p.$('stop').disabled,
      p.$('cancel').hidden,
      p.$('louder').disabled,
    ],
    ['Zelda', 'Next: Tetris', false, false, false],
  );
  p.document.hidden = true;
});
test('a silent box is said to be silent', async () => {
  const p = page(
    (_, how) =>
      new Promise((_, no) => how.signal.addEventListener('abort', () => no(new DOMException('', 'AbortError')))),
    50,
  );
  await rest(150);
  assert.equal(p.$('how').textContent, 'The box does not answer'); p.document.hidden = true;
});
test('Ready never asks for something to be stopped, Play does', async () => {
  const sent = [];
  const p = page((url, how) => {
    if (how.body) sent.push(JSON.parse(how.body));
    return answer(url.includes('recent') ? { recent: [] } : { now: zelda, job: null });
  });
  await rest(20);
  p.run(`open({ kind: 'game', id: 'a', name: 'Tetris' })`);
  await p.run('start(true)');
  p.run(`open({ kind: 'game', id: 'a', name: 'Tetris' })`);
  await p.run('start(false)');
  assert.deepEqual(sent.map(s => [s.ready, s.stop]), [[true, ''], [false, 'game:/z']]); p.document.hidden = true;
});
test('volume goes to the TV while it is on, else to the box', async () => {
  const sent = [];
  let on = true;
  const p = page((url, how) => {
    if (how.body) sent.push([url, JSON.parse(how.body)]);
    return answer(
      url.includes('recent') ? { recent: [] } : { now: menu, job: null, tv: { paired: true, there: true, on } },
    );
  });
  await rest(20);
  await p.run("volume('louder', false)"); on = false; await p.run('poll()'); await p.run("volume('louder', false)");
  assert.deepEqual(
    sent.map(s => [s[0], s[1].key || s[1].what]),
    [
      ['/api/key', 'louder'],
      ['/api/control', 'louder'],
    ],
  );
  p.document.hidden = true;
});
test('a held key does not get ahead of the TV', async () => {
  let sent = 0;
  const p = page((url, how) =>
    how.body
      ? (sent++, new Promise(r => setTimeout(() => r({ ok: true, status: 200, json: () => Promise.resolve({}) }), 40)))
      : answer(url.includes('recent') ? { recent: [] } : { now: menu, job: null }),
  );
  await rest(20);
  for (let i = 0; i < 20; i++) p.run("press('tv', 'up', {}, true)"); await rest(300); assert.equal(sent, 3);
  // but every single press is sent p.document.hidden = true;
  for (let i = 0; i < 6; i++) p.run("press('tv', 'up')"); await rest(500); assert.equal(sent, 9);
});
test('two fingers on a button, and a page that goes away, end the repeating', async () => {
  const p = page(quiet({ now: menu, job: null }));
  await rest(20);
  const b = p.$('b');
  let n = 0;
  b.act = () => n++;
  p.run("hold($('b'), () => $('b').act())");
  b.onpointerdown({ button: 0, pointerId: 1 });
  b.onpointerdown({ button: 0, pointerId: 2 });
  await rest(700);
  assert.ok(n > 1);
  b.onpointerup({ pointerId: 1 });
  b.onpointerup({ pointerId: 2 });
  const then = n;
  await rest(400);
  assert.equal(n, then);
  b.onpointerdown({ button: 0, pointerId: 3 });
  await rest(500);
  p.document.hidden = true;
  p.document.onvisibilitychange();
  const last = n;
  await rest(400);
  assert.equal(n, last);
});
test('Power says which of the two it wants, and an old state is not believed', async () => {
  const sent = [];
  const p = page((url, how) => {
    if (how.body) sent.push(JSON.parse(how.body));
    return answer(
      url.includes('recent') ? { recent: [] } : { now: menu, job: null, tv: { paired: true, there: true, on: true } },
    );
  });
  await rest(20);
  await p.$('power').onclick();
  p.document.hidden = true;
  p.document.onvisibilitychange();
  await p.$('power').onclick();
  assert.deepEqual(
    sent.map(s => s.on),
    [false, true],
  );
});
test('every button keeps its place: grey, never gone', async () => {
  const p = page(quiet({ now: zelda, job: null }));
  await rest(20);
  const ids = ['quieter', 'mute', 'louder', 'pause', 'stop'],
    look = said => {
      p.run(`take(${JSON.stringify(said)}, ++asked)`);
      return ids.map(i => (p.$(i).hidden ? 'gone' : p.$(i).disabled ? 0 : 1));
    };
  assert.equal(p.$('stop').textContent, 'Quit game');
  const tv = { paired: true, there: true, on: true },
    film = { place: 'kodi', name: 'Dune', key: 'film:Dune' };
  assert.deepEqual(look({ now: film, job: null, tv }), [1, 1, 1, 1, 1]); assert.equal(p.$('stop').textContent, 'Stop');
  // the line blinks: nothing jumps
  assert.deepEqual(look({ now: film, job: null, tv: { ...tv, there: false, on: false } }), [1, 1, 1, 1, 1]);
  assert.deepEqual(look({ now: menu, job: null, tv: { ...tv, on: false } }), [1, 0, 1, 0, 0]);
  assert.deepEqual(
    look({ now: menu, job: { name: 'Dune', state: 'working', text: 'Opening Kodi', age: 1 }, tv }),
    [1, 1, 1, 0, 0],
  );
  p.document.hidden = true;
});
test('Quit game asks on the page, and ends only what the question named', async () => {
  const sent = [];
  let now = zelda;
  const p = page((url, how) => {
    if (how.body) sent.push(JSON.parse(how.body));
    return answer(url.includes('recent') ? { recent: [] } : { now, job: null });
  });
  await rest(20);
  p.$('stop').onclick();
  assert.equal(p.$('sure').open, true);
  assert.equal(p.$('sure-what').textContent, 'Quit Zelda?');
  p.$('sure-no').onclick();
  await rest(10);
  assert.deepEqual(sent, []);
  p.$('stop').onclick();
  now = { ...zelda, name: 'Tetris', key: 'game:/t' };
  await p.run('poll()');
  p.$('sure-yes').onclick();
  await rest(10);
  assert.deepEqual(sent, [], 'a tap that was meant for what stood there before');
  await rest(520);
  p.$('sure-yes').onclick();
  await rest(10);
  assert.deepEqual(sent, [{ what: 'stop', stop: 'game:/z' }]);
  p.document.hidden = true;
});
test('a sheet follows the finger; far or fast closes it, a small pull or one that stops does not', async () => {
  const p = page(quiet({ now: menu, job: null }));
  await rest(20);
  const s = p.$('sheet'),
    at = (y, t, type) => ({ pointerId: 1, clientY: y, timeStamp: t, type, target: { closest: () => null } });
  const pull = (...steps) => {
    s.open = true;
    s.onpointerdown(at(600, 0));
    let t = 0;
    for (const [y, ms] of steps) s.onpointermove(at(y, (t += ms)));
    const held = s.style.transform;
    s.onpointerup(at(0, t + 10, 'pointerup'));
    return [held, s.open];
  };
  assert.deepEqual(pull([610, 50], [630, 200]), ['translateY(20px)', true]);
  assert.deepEqual(pull([610, 50], [730, 900]), ['translateY(120px)', false]);
  assert.deepEqual(pull([610, 10], [650, 20], [690, 20]), ['translateY(80px)', false]);
  assert.deepEqual(pull([590, 10], [510, 100]), ['translateY(-10px)', true]);
  s.onclick({ target: s, clientY: 100 }); assert.equal(s.open, true);          // the end of a pull is no tap beside it
  s.onpointerdown(at(100, 0));
  s.onpointerup(at(100, 20, 'pointerup'));
  s.onclick({ target: s, clientY: 700 });
  assert.equal(s.open, true);
  s.onclick({ target: s, clientY: 100 });
  assert.equal(s.open, false);
  p.document.hidden = true;
});
test('a TV that is off takes no key but Power; for the box they stay', async () => {
  const keys = ['up', 'home', 'hdmi1'].map(key => ({
      dataset: key === 'hdmi1' ? { key, for: 'tv' } : { key },
      classList: { add() {}, remove() {} },
    })),
    sent = [];
  let on = false;
  const p = page(
    (url, how) => {
      if (how.body) sent.push(JSON.parse(how.body));
      return answer(
        url.includes('recent') ? { recent: [] } : { now: menu, job: null, tv: { paired: true, there: true, on } },
      );
    },
    0,
    keys,
  );
  await rest(20);
  const off = () => keys.map(k => k.disabled);
  assert.deepEqual([...off(), p.$('words').disabled, p.$('power').disabled], [true, true, true, true, false]);
  p.run("to = 'box'; hands()");
  assert.deepEqual([...off(), p.$('words').disabled], [false, false, true, false]);
  on = true;
  await p.run('poll()');
  assert.deepEqual(off(), [false, false, false]);
  keys[2].onclick();
  await rest(10);
  assert.equal(sent[0].to, 'tv');
  p.document.hidden = true;
});
test('a button that is grey does nothing, and one that goes grey ends its repeating', async () => {
  const p = page(quiet({ now: menu, job: null }));
  await rest(20);
  const b = p.$('b');
  let n = 0;
  b.act = () => n++;
  p.run("hold($('b'), () => $('b').act())");
  b.disabled = true;
  b.onpointerdown({ button: 0, pointerId: 1 });
  assert.equal(n, 0);
  b.disabled = false;
  b.onpointerdown({ button: 0, pointerId: 1 });
  assert.equal(b.classList.down, true);
  b.disabled = true;
  await rest(700);
  assert.deepEqual([n, b.classList.down], [1, false]);
  p.document.hidden = true;
});
test('before anything was started the page shows what can be said; after a silence it asks again', async () => {
  let there = true,
    rows = [];
  const p = page(url =>
    !there
      ? Promise.reject(new TypeError())
      : answer(url.includes('recent') ? { recent: rows } : { now: menu, job: null }),
  );
  await rest(20);
  const label = () => p.$('found').children[0].textContent;
  assert.equal(label(), 'Try');
  there = false;
  await p.run('poll()');
  assert.equal(p.$('how').textContent, 'The box does not answer');
  // what stood there stays rows = [{ kind: 'game', id: 'a', name: 'Tetris' }]; await p.run('poll()'); await rest(10);
  // assert.equal(label(), 'Recent'); p.document.hidden = true;
  await p.run('recent()'); assert.equal(label(), 'Try'); there = true;
});
test('the field shows that it is looking until both answers are there', async () => {
  let films;
  const p = page(url =>
    url.includes('in=films')
      ? new Promise(r => {
          films = () => r({ ok: true, status: 200, json: () => Promise.resolve({ want: null, groups: [] }) });
        })
      : answer(
          url.includes('recent')
            ? { recent: [] }
            : url.includes('search')
              ? {
                  want: null,
                  groups: [
                    { label: 'Games', kind: 'game', best: 1, rows: [{ kind: 'game', id: 'a', name: 'Tetris' }] },
                  ],
                }
              : { now: menu, job: null },
        ),
  );
  await rest(20);
  p.$('q').value = 'tetris';
  const done = p.run('search()');
  assert.deepEqual([p.$('remote').classList.looking, p.$('found').classList.old], [true, true]);
  await rest(950);
  assert.deepEqual([p.$('remote').classList.looking, p.$('found').classList.old], [true, false]);
  films(); await done; assert.equal(p.$('remote').classList.looking, false); p.document.hidden = true;
});
test('a list that failed late does not replace what was found since, and a search that failed is done again', async () => {
  let fail,
    there = false;
  const row = { kind: 'game', id: 'a', name: 'Tetris' },
    games = { want: null, groups: [{ label: 'Games', kind: 'game', best: 1, rows: [row] }] };
  const p = page(url =>
    url.includes('recent')
      ? new Promise((_, no) => {
          fail = () => no(new TypeError());
        })
      : url.includes('search')
        ? there
          ? answer(url.includes('games') ? games : { want: null, groups: [] })
          : Promise.reject(new TypeError())
        : answer({ now: menu, job: null }),
  );
  await rest(20);
  const label = () => p.$('found').children[0].textContent;
  p.$('q').value = 'tetris';
  await p.run('search()');
  assert.equal(label(), 'The box does not answer');
  there = true;
  await p.run('poll()');
  await rest(20);
  assert.equal(label(), 'Games');
  fail();
  await rest(10);
  assert.equal(label(), 'Games');
  p.document.hidden = true;
});
test('movies that come later go below the games that stand there', async () => {
  let there = false; const part = (label, kind) => ({ want: 'movie', groups: [{ label, kind, best: 9, rows: [] }] });
  const p = page(url =>
    url.includes('films')
      ? there
        ? answer(part('Movies', 'movie'))
        : Promise.reject(new TypeError())
      : answer(
          url.includes('recent')
            ? { recent: [] }
            : url.includes('games')
              ? part('Games', 'game')
              : { now: menu, job: null },
        ),
  );
  await rest(20);
  const labels = () =>
    p
      .$('found')
      .children.filter(c => c.textContent)
      .map(c => c.textContent);
  p.$('q').value = 'dune';
  await p.run('search()');
  assert.deepEqual(labels(), ['Games']);
  there = true;
  await p.run('poll()');
  await rest(20);
  assert.deepEqual(labels(), ['Games', 'Movies']);
  p.document.hidden = true;
});
test('a tap on Play that was meant for what stood there before does nothing', async () => {
  const sent = [];
  let on = menu;
  const p = page((url, how) => {
    if (how.body) {
      const s = JSON.parse(how.body);
      sent.push(s.stop);
      return s.stop === on.key ? answer({ now: menu, job: null }) : answer({ now: on }, 409);
    }
    return answer(url.includes('recent') ? { recent: [] } : { now: menu, job: null });
  });
  await rest(20);
  p.run(`open({ kind: 'game', id: 'a', name: 'Tetris' })`);
  p.$('play').onclick();
  assert.deepEqual(sent, []);
  await rest(420);
  on = zelda;
  p.$('play').onclick();
  await rest(20);
  assert.equal(p.$('play').textContent, 'Stop it and play');
  p.$('play').onclick();
  await rest(20);
  assert.deepEqual(sent, ['']);
  // same words, another game
  await rest(700);
  on = { ...zelda, key: 'game:/t', name: 'Tetris 2' };
  p.run(`take({ now: ${JSON.stringify(on)}, job: null }, ++asked)`);
  p.$('play').onclick();
  await rest(20);
  assert.deepEqual(sent, ['']);
  await rest(720);
  p.$('play').onclick();
  await rest(20);
  assert.deepEqual(sent, ['', 'game:/t']);
  p.document.hidden = true;
});
test('what was typed stays until it has arrived', async () => {
  let ok = false,
    sent = 0;
  const p = page((url, how) =>
    how.body
      ? (sent++, ok ? answer({}) : answer({ error: 'No text field is open' }, 502))
      : answer(
          url.includes('recent')
            ? { recent: [] }
            : { now: menu, job: null, tv: { paired: true, there: true, on: true } },
        ),
  );
  await rest(20);
  const send = () => p.$('write').onsubmit({ preventDefault() {} });
  p.$('words').value = 'dune';
  const first = send();
  send();
  assert.equal(p.$('send').disabled, true);
  await first;
  assert.deepEqual(
    [sent, p.$('words').value, p.$('pad-says').textContent, p.$('send').disabled],
    [1, 'dune', 'No text field is open', false],
  );
  ok = true; await send(); assert.equal(p.$('words').value, ''); p.document.hidden = true;
});
test('the volume of the box stands in the same line, one request at a time', async () => {
  let now = 0,
    most = 0,
    sent = 0;
  const p = page((url, how) =>
    how.body
      ? (sent++,
        (most = Math.max(most, ++now)),
        new Promise(r =>
          setTimeout(() => {
            now--;
            r({ ok: true, status: 200, json: () => Promise.resolve({ volume: 40 }) });
          }, 60),
        ))
      : answer(url.includes('recent') ? { recent: [] } : { now: menu, job: null }),
  );
  await rest(20);
  for (let i = 0; i < 20; i++) p.run("volume('louder', true)");
  await rest(260);
  assert.deepEqual([sent, most, p.$('how').textContent], [3, 1, 'Volume 40']);
  p.document.hidden = true;
});
test('the bar gives way to the keyboard by the height, not by the focus', async () => {
  const p = page(quiet({ now: menu, job: null }));
  await rest(20);
  const at = (h, tag) => {
    p.innerWidth = 412;
    p.innerHeight = h;
    p.document.activeElement = { tagName: tag };
    p.onresize();
    return p.document.body.classList.typing;
  };
  assert.deepEqual(
    [at(850, 'BODY'), at(500, 'INPUT'), at(480, 'INPUT'), at(850, 'INPUT'), at(500, 'BODY')],
    [false, true, true, false, false],
  );
  p.document.hidden = true;
});
const LOOK = {
  accent: 'forest',
  now: ['#187542', '#2FA866', '#125A33'],
  colours: {
    forest: ['#187542', '#2FA866', '#125A33'],
    blue: ['#2C66B8', '#4894FF', '#214E8D'],
    red: ['#B43F39', '#F96258', '#8A302B'],
  },
  menu: true,
};
const looks = async post => {
  const sent = [],
    p = page((url, how) => {
      if (how.body) {
        const { accent } = JSON.parse(how.body);
        sent.push(accent);
        return post(accent);
      }
      return answer(url.includes('recent') ? { recent: [] } : url.includes('look') ? LOOK : { now: menu, job: null });
    });
  await rest(20);
  assert.equal(p.$('to-look').hidden, false); await p.run('openLook()'); const dots = p.$('dots').children;
  return {
    p,
    sent,
    tap: name => dots.find(b => b.dataset.name === name).onclick(),
    seen: () => [
      p.$('root').style['--green'],
      p.$('root').style['--pressed'],
      dots
        .filter(b => b['aria-pressed'] === 'true')
        .map(b => b['aria-label'])
        .join(),
      p.$('look-name').textContent,
      p.$('look-says').textContent,
    ],
  };
};
test('a colour is seen at once, and says when the games menu has it', async () => {
  const { p, sent, tap, seen } = await looks(accent => rest(30).then(() => answer({ ...LOOK, accent })));
  assert.deepEqual(seen(), ['#187542', '#125A33', 'Forest', 'Forest', '']);
  const done = tap('blue');
  assert.deepEqual(seen(), ['#2C66B8', '#214E8D', 'Blue', 'Blue', '']);
  await done;
  assert.deepEqual([sent, seen()[4]], [['blue'], 'After the next start']);
  await tap('blue');
  assert.deepEqual(sent, ['blue']);
  p.document.hidden = true;
});
test('when the box says no, the colour goes back to the one it has', async () => {
  const { p, tap, seen } = await looks(accent =>
    accent === 'blue' ? answer({ ...LOOK, accent }) : answer({ error: 'The box did not save it' }, 502),
  );
  await tap('blue');
  await tap('red');
  assert.deepEqual(seen(), ['#2C66B8', '#214E8D', 'Blue', 'Blue', 'The box did not save it']);
  assert.equal(p.$('look-says').classList.failed, true);
  await tap('forest');
  assert.equal(seen()[2], 'Blue');
  p.document.hidden = true;
});
test('of colours tapped one after the other the last one stays, one request at a time', async () => {
  let now = 0,
    most = 0;
  const { p, sent, tap, seen } = await looks(accent => {
    most = Math.max(most, ++now);
    return rest(30).then(() => {
      now--;
      return answer({ ...LOOK, accent });
    });
  });
  const done = tap('blue');
  tap('forest');
  tap('blue');
  tap('red');
  await done;
  assert.deepEqual([sent, most, seen()[2]], [['blue', 'red'], 1, 'Red']);
  p.document.hidden = true;
});
test('a colour of your own is none of the dots; the way to the colours is not among what was found', async () => {
  const p = page(url =>
    answer(
      url.includes('recent')
        ? { recent: [] }
        : url.includes('look')
          ? { ...LOOK, accent: '#2A5FB0', now: ['#2A5FB0', '#4C93FF', '#224D8C'] }
          : url.includes('search')
            ? { want: null, groups: [] }
            : { now: menu, job: null },
    ),
  );
  await rest(20);
  await p.run('openLook()');
  assert.deepEqual(
    [
      p.$('look-name').textContent,
      p.$('dots').children.filter(b => b['aria-pressed'] === 'true').length,
      p.$('root').style['--green'],
    ],
    ['Your own', 0, '#2A5FB0'],
  );
  p.$('q').value = 'dune';
  await p.run('search()');
  assert.equal(p.$('to-look').hidden, true);
  p.$('q').value = '';
  p.run('search()');
  await rest(10);
  assert.equal(p.$('to-look').hidden, false);
  p.document.hidden = true;
});
const PORTS = () => [1, 2, 3, 4].map(n => ({ dataset: { port: String(n) }, setAttribute(k, v) { this[k] = v; } }));
test('the input of the TV: each way is tried until one is right, and that one is kept', async () => {
  const sent = [],
    ports = PORTS();
  let tv = { paired: true, there: true, on: true, input: null };
  const marked = () =>
    ports
      .filter(b => b['aria-pressed'] === 'true')
      .map(b => b.dataset.port)
      .join();
  const p = page(
    (url, how) => {
      if (how.body) {
        const s = JSON.parse(how.body);
        sent.push(s);
        if (s.works) {
          tv = { ...tv, input: 2 };
          return answer({ now: menu, job: null, tv });
        }
        return answer({ ways: 3 });
      }
      return answer(
        url.includes('recent')
          ? { recent: [] }
          : url.endsWith('input')
            ? { input: null, found: 3 }
            : { now: menu, job: null, tv },
      );
    },
    0,
    [{ dataset: { key: 'input', for: 'tv' }, classList: { add() {}, remove() {} } }],
    ports,
  );
  await rest(20);
  // the one that the cable is in
  assert.equal(p.$('to-hdmi').textContent, 'HDMI');
  assert.equal(p.$('input').open, undefined);
  await p.$('to-input').onclick();
  assert.deepEqual([p.$('input').open, marked(), p.$('right-yes').disabled], [true, '3', true]);
  await ports[1].onclick();
  assert.deepEqual(
    [marked(), p.$('input-says').textContent, p.$('right-yes').disabled, ports[0].disabled],
    ['2', 'Is the box on the TV?', false, false],
  );
  await p.$('right-no').onclick();
  await p.$('right-yes').onclick();
  assert.deepEqual(sent, [{ input: 2, way: 0 }, { input: 2, way: 1 }, { works: true }]);
  assert.deepEqual([p.$('input').open, p.$('to-hdmi').textContent], [false, 'HDMI 2']);
  p.document.hidden = true;
});
test('a TV that takes no way is not asked about again, and an input that worked stays', async () => {
  for (const [input, last] of [[null, { works: false }], [1, { input: 4, way: 1 }]]) {
    const sent = [],
      ports = PORTS(),
      tv = { paired: true, there: true, on: true, input },
      p = page(
        (url, how) => {
          if (how.body) {
            sent.push(JSON.parse(how.body));
            return answer(sent.at(-1).input ? { ways: 2 } : { now: menu, job: null, tv: { ...tv, input: 0 } });
          }
          return answer(
            url.includes('recent')
              ? { recent: [] }
              : url.endsWith('input')
                ? { input, found: null }
                : { now: menu, job: null, tv },
          );
        },
        0,
        [],
        ports,
      );
    await rest(20);
    await p.run('choosePort()');
    await ports[3].onclick();
    await p.$('right-no').onclick();
    await p.$('right-no').onclick();
    assert.deepEqual(sent.at(-1), last);
    assert.deepEqual(
      [p.$('input-says').textContent, p.$('right-no').disabled, ports[0].disabled],
      ['This TV does not take it', true, false],
    );
    p.document.hidden = true;
  }
});
test('a box from before there was a choice is on HDMI 1', async () => {
  const p = page(quiet({ now: menu, job: null, tv: { paired: true, there: true, on: true } }));
  await rest(20);
  assert.equal(p.$('to-hdmi').textContent, 'HDMI 1');
  assert.equal(p.$('to-input').hidden, false);
  p.document.hidden = true;
});
test('without films the page is one for games; without an Android TV it is one for the box', async () => {
  const asked = [],
    sent = [],
    keys = ['up', 'input'].map(key => ({
      dataset: key === 'input' ? { key, for: 'tv' } : { key },
      classList: { add() {}, remove() {} },
    }));
  let films = false,
    tv = { paired: false, near: false };
  const p = page(
    (url, how) => {
      asked.push(url);
      if (how.body) sent.push(JSON.parse(how.body));
      return answer(
        url.includes('recent')
          ? { recent: [] }
          : url.includes('search')
            ? { want: null, groups: [] }
            : { now: menu, job: null, tv, films },
      );
    },
    0,
    keys,
  );
  await rest(20);
  assert.deepEqual(
    [
      p.$('q').placeholder,
      p.$('to-kodi').hidden,
      p.$('tmdb').hidden,
      p.$('to-input').hidden,
      p.$('head').hidden,
      p.$('to-hdmi').hidden,
      p.$('meet').hidden,
      p.$('hands').hidden,
    ],
    ['Game', true, true, true, true, true, true, false],
  );
  p.$('q').value = 'dune';
  await p.run('search()');
  assert.ok(asked.some(u => u.includes('in=games')) && !asked.some(u => u.includes('in=films')));
  keys[0].onclick({ detail: 0 });
  await rest(10);
  assert.equal(sent[0].to, 'box');
  p.$('q').value = '';
  await p.run('search()');
  films = true;
  tv = { paired: false, near: true };
  await p.run('poll()');
  assert.deepEqual(
    [p.$('q').placeholder, p.$('to-kodi').hidden, p.$('tmdb').hidden, p.$('head').hidden, p.$('meet').hidden],
    ['Game, movie or show', false, false, false, false],
  );
  p.document.hidden = true;
});
test('a TV that cannot show a code: the box says one by hand', async () => {
  const p = page(url =>
    url.endsWith('state') ? answer({}, 401) : answer({ error: 'The TV cannot show a code', by_hand: '/x code' }, 502),
  );
  await rest(20);
  const code = (p.$('by-hand').lastElementChild = {
    replaceChildren(...k) {
      this.said = k.filter(x => typeof x === 'string').join('');
    },
  });
  p.$('by-hand').hidden = p.$('enter').hidden = true;
  await p.$('allow').onclick();
  assert.deepEqual(
    [p.$('wrong').textContent, p.$('by-hand').hidden, code.said, p.$('enter').hidden],
    ['The TV cannot show a code', false, '/x code', false],
  );
});
test('what the owner has chosen: the name, whose volume, no buzz', async () => {
  for (const [box, name, asks, sent, buzz] of [
    [{}, 'Living room', 'Is the box on the TV?', 'key', 1],
    [{ name: 'Den', volume: 'box', vibrate: false }, 'Den', 'Is the box on the TV?', 'control', 0],
  ]) {
    const did = [],
      ports = PORTS(),
      key = { dataset: { key: 'home' }, classList: { add() {}, remove() {} } };
    let buzzed = 0;
    const p = page(
      (url, how) => {
        if (how.body) {
          did.push(url.slice(5));
          return answer(url.includes('input') ? { ways: 1 } : { volume: 5 });
        }
        return answer(
          url.includes('recent')
            ? { recent: [] }
            : url.endsWith('input')
              ? { input: 1 }
              : { now: menu, job: null, tv: { paired: true, there: true, on: true, input: 1 } },
        );
      },
      0,
      [key],
      ports,
      box,
    );
    await rest(20);
    p.navigator.vibrate = () => {
      buzzed++;
    };
    assert.deepEqual(
      [p.$('what').textContent, key.disabled, p.$('mute').disabled, p.$('louder').disabled],
      [name, false, name === 'Den', false],
    );
    await p.run("volume('louder', false)");
    assert.deepEqual([did, buzzed], [[sent], buzz]);
    await p.run('choosePort()');
    await ports[0].onclick();
    assert.equal(p.$('input-says').textContent, asks);
    p.document.hidden = true;
  }
});
test('a Kodi without films can be opened and written in; a game that is there is the one to try', async () => {
  const p = page(url =>
    answer(
      url.includes('recent')
        ? { recent: [], game: 'F-Zero' }
        : { now: menu, job: null, tv: { paired: false, near: false }, films: false, kodi: true },
    ),
  );
  await rest(20);
  assert.deepEqual(
    [p.$('to-kodi').hidden, p.$('write').hidden, p.$('q').placeholder, p.run('tries().join()')],
    [false, false, 'Game', 'F-Zero'],
  );
  p.run('films = true; sample = null');
  assert.equal(p.run('tries()[0]'), 'Tetris on the Game Boy');
  p.document.hidden = true;
});
const HALF = { kind: 'show', id: 50, name: 'Jo', under: '2012', picture: '', at: 20, season: 5, episode: 15 },
  FILM = { kind: 'movie', id: 5, name: 'Five', under: '1999', picture: '', at: 46 },
  AGAIN = {
    recent: [{ kind: 'game', id: 'a', name: 'Tetris' }],
    again: [{ label: 'Continue watching', rows: [HALF, FILM] }],
  };
test('the first page goes on where somebody left off, in the place of Recent; without anything it is Recent', async () => {
  let said = AGAIN;
  const p = page(url => answer(url.includes('recent') ? said : { now: menu, job: null }));
  await rest(20);
  const labels = () =>
    p
      .$('found')
      .children.filter(c => c.textContent)
      .map(c => c.textContent);
  // the same is not drawn again: the row keeps its place
  assert.deepEqual(labels(), ['Continue watching']);
  const stood = p.$('found').children;
  await p.run('recent()');
  assert.equal(p.$('found').children, stood);
  said = { recent: AGAIN.recent, again: [] };
  await p.run('recent()');
  assert.deepEqual(labels(), ['Recent']);
  p.document.hidden = true;
});
test('Resume goes on, and says so only for the episode that was stopped', async () => {
  const sent = [];
  let now = menu;
  const p = page((url, how) => {
    if (how.body) {
      sent.push(JSON.parse(how.body));
      return answer({ now, job: null });
    }
    return answer(
      url.includes('show?')
        ? { seasons: [[5, 20]], next: [5, 1] }
        : url.includes('recent')
          ? AGAIN
          : { now, job: null },
    );
  });
  await rest(20);
  const play = () => p.$('play').textContent;
  p.run(`open(${JSON.stringify(FILM)})`);
  assert.deepEqual([play(), p.$('under').textContent], ['Resume', '1999 · 46%']);
  await rest(420);
  p.$('play').onclick();
  await rest(10);
  assert.equal(sent[0].resume, true);
  p.$('ready').onclick();
  await rest(10);
  assert.deepEqual([sent[1].resume, sent[1].ready], [true, true]);
  p.run(`open(${JSON.stringify(HALF)})`);
  await rest(20);
  p.$('season').options = p.$('number').options = [1];
  p.$('season').value = '5';
  p.$('number').value = '15';
  p.$('number').onchange();
  assert.equal(play(), 'Resume');
  p.$('number').value = '3';
  p.$('number').onchange();
  assert.equal(play(), 'Play');
  assert.ok(!p.$('under').textContent.includes('%'), 'how far it was is not said of another one');
  await rest(420);
  p.$('play').onclick();
  await rest(10);
  assert.deepEqual([sent[2].resume, sent[2].episode], [undefined, 3]);
  now = zelda;
  p.run(`open(${JSON.stringify(FILM)})`);
  await p.run('poll()');
  assert.equal(play(), 'Stop it and play');
  p.run(`open({ kind: 'movie', id: 9, name: 'New' })`);
  p.document.hidden = true;
});
const button = dataset => ({ dataset, setAttribute(k, v) { this[k] = v; } });
const sifting = async (more = {}) => {
  const asked = [],
    kinds = ['game', 'movie', 'show'].map(kind => button({ kind })),
    players = ['2', '3', '4', '5'].map(n => button({ players: n }));
  const p = page(
    url => {
      asked.push(url.replace('/api/', ''));
      return answer(
        url.includes('recent')
          ? { recent: [], game: null }
          : url.includes('filters')
            ? {
                consoles: [
                  ['gb', 'Game Boy'],
                  ['snes', 'Super Nintendo'],
                ],
                players: true,
                watched: true,
              }
            : url.includes('search')
              ? {
                  want: null,
                  groups: [
                    { label: 'Games', kind: 'game', best: 0, rows: [{ kind: 'game', id: 'a', name: 'Tetris' }] },
                  ],
                }
              : { now: menu, job: null, films: true, ...more },
      );
    },
    0,
    [],
    [],
    {},
    { '[data-kind]': kinds, '[data-players]': players },
  );
  await rest(20);
  return {
    p,
    kinds,
    players,
    searches: () => asked.filter(u => u.startsWith('search')),
    open: () => p.$('to-sift').onclick(),
    show: async () => {
      p.$('sift-show').onclick();
      await rest(20);
    },
    chip: () => p.$('sifted').hidden === false && p.$('sifted-says').textContent.replaceAll('\u00a0', ' '),
  };
};
test('a filter counts once Show is tapped, needs no word, and one tap ends it', async () => {
  const { p, players, searches, open, show, chip } = await sifting();
  await open();
  players[2].onclick();
  p.$('console').value = 'gb';
  p.$('console').onchange();
  p.$('never-played').onclick();
  assert.deepEqual([searches(), chip(), players[2]['aria-pressed']], [[], false, 'true']);
  await show();
  assert.deepEqual(searches(), ['search?q=&filter=1&kind=game&players=4&system=gb&never=1&in=games']);
  assert.equal(chip(), 'Games · Players: 4 · Game Boy · Never played');
  assert.equal(p.$('to-sift').classList.on, true);
  assert.equal(p.$('to-sift')['aria-label'], 'Filter: Games · Players: 4 · Game Boy · Never played');
  assert.equal(p.$('to-look').hidden, true);
  // the word goes, the filter stays
  p.$('q').value = 'tetris & co';
  await p.run('search()');
  assert.equal(searches()[1], 'search?q=tetris+%26+co&filter=1&kind=game&players=4&system=gb&never=1&in=games');
  p.$('clear').onclick();
  await rest(20);
  assert.equal(searches().length, 3);
  p.$('sifted').onclick();
  await rest(20);
  assert.deepEqual(
    [chip(), p.$('to-sift').classList.on, searches().length, p.$('found').children[0].textContent],
    [false, false, 3, 'Try'],
  );
  p.document.hidden = true;
});
test('each kind has its own filters, and what does not fit is not sent', async () => {
  const { p, kinds, searches, open, show, chip } = await sifting();
  await open();
  kinds[1].onclick();
  p.$('short').onclick();
  p.$('unwatched').onclick();
  p.$('decade').value = '1980';
  p.$('decade').onchange();
  assert.deepEqual(
    [p.$('of-games').classList.off, p.$('of-films').classList.off, p.$('short').disabled],
    [true, false, false],
  );
  await show();
  assert.equal(searches()[0], 'search?q=&filter=1&kind=movie&decade=1980&never=1&short=1&in=films');
  assert.equal(chip(), 'Movies · 1980s · Under 100 min · Unwatched');
  await open();
  assert.equal(p.$('short')['aria-pressed'], 'true');
  kinds[2].onclick();
  assert.equal(p.$('short').disabled, true);
  p.$('decade').value = '1940';
  p.$('decade').onchange();
  await show();
  assert.equal(searches()[1], 'search?q=&filter=1&kind=show&decade=1940&never=1&in=films');
  assert.equal(chip(), 'TV Shows · Before 1950 · Unwatched');
  await open();
  p.$('sift-clear').onclick();
  await rest(20);
  assert.deepEqual([chip(), p.$('sift').open], [false, false]);
  p.document.hidden = true;
});
test('a sheet that is only pulled away changes nothing; without films there are games only', async () => {
  const { p, players, searches, open, chip } = await sifting({ films: false });
  await open();
  assert.equal(p.$('kinds').hidden, true);
  players[0].onclick();
  p.$('sift').close();
  assert.deepEqual([searches(), chip()], [[], false]);
  await open();
  assert.equal(players[0]['aria-pressed'], 'false');
  p.run("sift({ kind: 'movie' })"); await p.run('poll()'); assert.equal(chip(), false); p.document.hidden = true;
});
test('an episode that is not there any more: Play, not Resume, before anything is tapped', async () => {
  const p = page(url =>
    answer(
      url.includes('show?')
        ? { seasons: [[1, 6]], next: [1, 1] }
        : url.includes('recent')
          ? AGAIN
          : { now: menu, job: null },
    ),
  );
  await rest(20);
  p.$('season').options = [1];
  p.$('season').value = p.$('number').value = '1';
  p.run(`open(${JSON.stringify(HALF)})`);
  await rest(20);
  assert.equal(p.$('play').textContent, 'Play');
  p.document.hidden = true;
});
test('after the filter nothing moves until the first list is there', async () => {
  let slow = false;
  const p = page(url =>
    url.includes('recent')
      ? rest(slow ? 60 : 0).then(() => answer(AGAIN))
      : answer(url.includes('search') ? { want: null, groups: [] } : { now: menu, job: null, films: true }),
  );
  await rest(20);
  p.run("sift({ kind: 'game' })");
  await rest(20);
  assert.equal(p.$('sifted').hidden, false);
  slow = true;
  p.$('sifted').onclick();
  await rest(20);
  assert.deepEqual(
    [p.$('sifted').hidden, p.$('sifted').classList.gone, p.$('found').classList.old],
    [false, true, true],
  );
  await rest(80);
  assert.deepEqual([p.$('sifted').hidden, p.$('found').classList.old], [true, false]);
  p.document.hidden = true;
});
test('an older answer for the first page that comes last does not replace the newer one', async () => {
  const of = name => answer({ recent: [{ kind: 'game', id: name, name, under: '' }] });
  let first = true, asked = [];
  const p = page(url => {
    if (!url.includes('recent')) return answer({ now: menu, job: null });
    asked.push(url);
    return first ? of('Zelda') : asked.length % 2 ? rest(80).then(() => of('Zelda')) : of('Tetris');
  });
  await rest(20);
  first = false; asked.length = 0;
  // the phone was woken, and something was started before the list was there
  const woken = p.run('opened = true; recent()'), started = p.run('recent()');
  await started; await woken;
  assert.match(p.run('stood'), /Tetris/);
  // the older one asked for new phones, and that is asked again
  assert.equal(p.run('opened'), true);
  p.document.hidden = true;
});
test('a TV that does not answer does not hold up the keys for the box', async () => {
  const sent = [];
  const p = page((url, how) => {
    if (!how.body) return answer(url.includes('recent') ? { recent: [] } : { now: menu, job: null, tv: { paired: true, there: false } });
    const body = JSON.parse(how.body); sent.push(body.to || body.what);
    return body.to === 'tv' ? rest(200).then(() => answer({ error: 'The TV does not answer' }, 502)) : answer({ volume: 40 });
  });
  await rest(20);
  p.run("press('tv', 'louder'); press('tv', 'louder'); press('tv', 'louder', {}, true); press('box', 'up'); press('box', 'up')");
  await rest(100);
  assert.deepEqual(sent, ['tv', 'box', 'box']);
  // to the TV itself still one after the other
  await rest(250); assert.deepEqual(sent, ['tv', 'box', 'box', 'tv']);
  p.document.hidden = true;
});
test('Stop that is tapped twice is said once: the second one is not told that something is starting', async () => {
  let sent = 0;
  const film = { place: 'kodi', name: 'Dune', key: 'film:Dune', paused: false };
  const p = page((url, how) => {
    if (url.includes('recent')) return answer({ recent: [] });
    if (!how.body) return answer({ now: film, job: null });
    return ++sent > 1 ? rest(20).then(() => answer({ error: 'Still starting' }, 423))
      : rest(10).then(() => answer({ now: film, job: { name: 'Dune', text: 'Stopping', state: 'working', age: 0 } }));
  });
  await rest(20);
  // a button that is grey takes no tap
  for (let i = 0; i < 2; i++) if (!p.$('stop').disabled) p.$('stop').onclick();
  await rest(60);
  assert.deepEqual([sent, p.$('how').textContent], [1, 'Stopping']);
  p.document.hidden = true;
});
