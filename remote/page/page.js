'use strict';
const $ = id => document.getElementById(id);
const POLL = 2000, TYPING = 300, GAMES_WAIT = 900, PATIENCE = { state: 7000 }, LONGEST = 20000;
/* What the box said last. tvOff: the TV has said that it is off, and nothing else since. */
let now = { key: '', name: '', place: '' },
  job = null,
  films = true,
  kodi = true,
  tv = { paired: false },
  tvOff = false;
// questions are counted: the newest one, and the newest one whose answer counts
let asked = 0, taken = 0;
let timer = 0, volumeText = 0;           // of the next question; and until when the volume stands in the bar
let looking = null, sample = null;       // the search that goes on, and a game to try
let sifter = null;                       // the filter that counts, or null
let chosen = null, seen = 0;             // what is on the sheet; seen is another number each time it opens or closes
let to = null;                           // whose remote was tapped: 'tv' or 'box'

/* The words are in words.js: the box sends them in the language of the phone. So is BOX, what its owner has chosen:
   name, volume, vibrate, motion. */
const say = (key, more = {}) => WORDS[key].replace(/\{(\w+)\}/g, (_, name) => more[name]);
document.documentElement.lang = WORDS.lang;
/* Less motion: what the phone wants counts, and else what has been chosen for all of Forest. */
const wantsCalm = globalThis.matchMedia?.('(prefers-reduced-motion: reduce)'),
  calm = () => document.documentElement.classList.toggle('calm', !!wantsCalm?.matches || BOX.motion === 'less');
wantsCalm?.addEventListener('change', calm); calm();
for (const e of document.querySelectorAll('[data-w]')) e.textContent = say(e.dataset.w);
for (const e of document.querySelectorAll('[data-w-label]')) e.setAttribute('aria-label', say(e.dataset.wLabel));
for (const e of document.querySelectorAll('[data-w-hint]')) e.placeholder = say(e.dataset.wHint);

/* A line that says the same as before is left alone: a screen reader would read it out again. */
function write(e, text) { if (e.textContent !== text) e.textContent = text; }
/* One line, however long: smaller letters, down to 13 px. What is still too long after that ends in dots, or goes on
   below. */
const tooWide = e => {
  if (!e.clientWidth) return false;
  const all = document.createRange();
  all.selectNodeContents(e);
  return all.getBoundingClientRect().width > e.clientWidth;
};
function fit(e, least = 13) {
  e.style.fontSize = ''; e.style.whiteSpace = 'nowrap';
  for (let size = tooWide(e) ? parseFloat(getComputedStyle(e).fontSize) : 0; size > least && tooWide(e);)
    e.style.fontSize = (size = Math.max(least, size - 1)) + 'px';
  e.style.whiteSpace = '';
}
/* A place for one line of words, in letters that fit. */
const tellAt = (id, text) => { $(id).textContent = text; fit($(id)); };
/* The same on a sheet that has room for two lines: words, and whether they say that something went wrong. */
const saysAt = id => (text, failed = false) => { $(id).textContent = text; $(id).classList.toggle('failed', failed); };
/* What went wrong, in the words of the box where it has any. */
const reason = e => e.message || say('failed');
const percent = at => new Intl.NumberFormat(WORDS.lang, { style: 'percent' }).format(at / 100);

class Answer extends Error {
  constructor(status, said) {
    super(said.error || '');
    this.status = status;
    this.said = said;
  }
}

async function ask(path, body, signal) {
  const how = body
    ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
    : {};
  /* A box that is switched off refuses nothing, it is only silent. */
  const end = new AbortController(),
    late = setTimeout(() => end.abort(), PATIENCE[path] || LONGEST),
    stop = () => end.abort();
  signal?.addEventListener('abort', stop);
  let answer, said;
  try {
    answer = await fetch('/api/' + path, { ...how, signal: end.signal, credentials: 'same-origin' });
    said = await answer.json().catch(e => {
      if (e.name === 'AbortError') throw e;
      return {};
    });
  } catch (e) {
    if (signal?.aborted) throw new DOMException('', 'AbortError');
    throw new Answer(0, { error: say('silent') });
  } finally {
    clearTimeout(late);
    signal?.removeEventListener('abort', stop);
  }
  if (answer.status === 401) { knock(); throw new Answer(401, {}); }
  if (!answer.ok) throw new Answer(answer.status, said);
  return said;
}

function make(tag, props = {}, ...inside) {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...inside);
  return e;
}

/* ---- the list */

/* A cover in its own shape. Until it is there, and without one, a tile with the sign of its kind. */
function art(row, size = 'w342') {
  const box = make('span', {
    className: 'art',
    innerHTML: `<svg class="icon"><use href="#i-${['movie', 'show'].includes(row.kind) ? row.kind : 'game'}"/></svg>`,
  });
  if (row.picture) {
    const img = make('img', {
      alt: '',
      loading: 'lazy',
      decoding: 'async',
      onload: () => box.classList.add('drawn'),
      onerror: () => img.remove(),
    });
    img.src = row.picture.replace('/w342/', `/${size}/`);
    box.append(img);
  }
  if (row.at) {
    const far = make('span');
    far.style.width = row.at + '%';
    box.append(make('span', { className: 'at' }, far));
  }
  return box;
}

function line(row, shelf) {
  const under = row.season ? `S${row.season} E${row.episode}` : row.under;
  const b = make(
    'button',
    { type: 'button', className: 'row' },
    art(row, shelf ? 'w342' : 'w154'),
    make(
      'span',
      { className: 'words' },
      make('span', { textContent: row.name }),
      make('small', { textContent: under || '' }),
    ),
  );
  if (row.at) b.setAttribute('aria-label', [row.name, under, percent(row.at)].filter(Boolean).join(', '));
  b.onclick = () => open(row);
  return make('li', {}, b);
}

/* what stands there before anything was started: things that can be said */
const tries = () => [sample || say('try_game'), ...films ? [say('try_show'), say('try_movie')] : []];
const example = words =>
  make(
    'li',
    {},
    make('button', {
      type: 'button',
      className: 'row',
      textContent: words,
      onclick: () => {
        $('q').value = words;
        search();
      },
    }),
  );

/* The list is the one that was asked for. */
function settled() { $('sifted').hidden = !sifter; $('found').classList.remove('old'); }
function show(groups, otherwise = '', found = false) {
  // for a screen reader: how many, not all of them
  write(
    $('heard'),
    found && groups.length
      ? groups.map(g => `${g.label}: ${g.rows.length}`).join(', ')
      : groups.length
        ? ''
        : otherwise,
  );
  const parts = groups.flatMap(g => [
    make('h2', { textContent: g.label }),
    g.tries
      ? make('ul', { className: 'tries' }, ...g.tries.map(example))
      : make(
          'ul',
          { className: g.reel ? 'shelf reel' : g.shelf ? 'shelf' : '' },
          ...g.rows.map(row => line(row, g.shelf)),
        ),
  ]);
  if (!found && news && parts.length) parts.unshift(news);
  settled();
  $('found').replaceChildren(
    ...(parts.length || !otherwise ? parts : [make('p', { className: 'none', textContent: otherwise })]),
  );
}

/* What fits best comes first, but only while nothing is on the screen yet: a list never moves under a finger. */
function sorted(groups, want) {
  return groups.sort((a, b) => (b.kind === want) - (a.kind === want) || b.best - a.best);
}

/* When to ask again for a list that did not come: at the first answer of the box after that. What stands there stays
   meanwhile. */
let missed = 0, stands = '', left = null, stood = '';
// a box that answers with an error is not asked at every turn
const miss = e => { missed = Date.now() + (e.status ? 10000 : 0); };

async function search(kept = null) {
  const q = $('q').value.trim();
  missed = 0; $('heard').textContent = '';          // so that the same number is said again
  $('clear').hidden = !$('q').value;
  looking?.abort();
  ends(false); $('remote').classList.toggle('looking', !!(q || sifter));
  if (!q && !sifter) { looking = null; return recent(); }
  if (!kept) $('found').classList.add('old');
  const mine = (looking = new AbortController()),
    about = '?' + new URLSearchParams({ q, ...(sifter ? { filter: 1, ...sifter } : {}) });
  const said = { games: null, films: null }, wrong = [];
  let drawn = kept;
  const draw = last => {
    if (mine !== looking) return;
    const had = drawn,
      all = [said.games, said.films].filter(Boolean),
      want = all[0]?.want,
      groups = all.flatMap(s => s.groups);
    if (!drawn) { if (!groups.length && !last) return; drawn = sorted(groups, want); }
    else drawn = [...drawn, ...sorted(groups.filter(g => !drawn.some(d => d.kind === g.kind)), want)];
    if (drawn.length !== had?.length) {
      show(drawn, wrong.length ? reason(wrong[0]) : say('nothing'), true);
      stands = 'search';
    }
    if (last && wrong.length) { left = drawn.length ? drawn : null; miss(wrong[0]); }
    if (!last && !drawn.length) drawn = null;
    if (last || drawn) $('found').classList.remove('old');
    if (last) $('remote').classList.remove('looking');
  };
  const one = kind =>
    ask('search' + about + '&in=' + kind, null, mine.signal).then(
      s => {
        said[kind] = s;
      },
      e => {
        if (e.name !== 'AbortError' && e.status !== 401) wrong.push(e);
      },
    );
  const only = sifter && (sifter.kind === 'game' ? 'games' : 'films'),
    games = only === 'films' ? null : one('games'),
    others = films && only !== 'games' ? one('films') : null;
  await Promise.race([Promise.all([games, others]), new Promise(r => setTimeout(r, GAMES_WAIT))]);
  await games; draw(false);
  await others; draw(true);
}

/* what stands below the first list: the colour, and what goes with this home. The buttons above never move for it */
let below = false;
function ends(there = below) {
  below = there;
  $('to-look').hidden = !there;
  $('to-input').hidden = !there || !tv.paired;
  $('tmdb').hidden = !there || !films;
}

/* Who was let in since this phone was here the last time: said once, above the first list, when that is drawn for an
   opened page and never later. What is tapped away keeps its place until then. */
let news = null, opened = true;
function tell(fresh) {
  news = null; if (!fresh?.length) return;
  const gone = () => news?.classList.add('gone'),
    away = make('button', {
      type: 'button',
      innerHTML: '<svg class="icon" aria-hidden="true"><use href="#i-clear"/></svg>',
      onclick: gone,
    });
  away.setAttribute('aria-label', say('close'));
  news = make(
    'div',
    { className: 'news' },
    make('button', {
      type: 'button',
      textContent: say('new_phone', { name: fresh.map(p => p.name).join(', ') }),
      onclick: () => {
        gone();
        openPhones();
      },
    }),
    away,
  );
  news.setAttribute('role', 'status');
  ask('phones', { seen: fresh.map(p => p.id) }).catch(() => {});
}

let turns = 0;                         // the newest question for it counts
async function recent() {
  if (stands === 'search') $('found').classList.add('old');
  const mine = looking, turn = ++turns,
    here = () => turn === turns && mine === looking && !$('q').value.trim() && !sifter;
  missed = 0;
  if (!stands) $('remote').classList.add('looking');          // nothing is there yet: it says so when it takes long
  try {
    const first = opened; opened = false;
    const {
      recent: rows,
      game,
      again: goOn = [],
      new: fresh,
    } = await ask(first ? 'recent?new=1' : 'recent').catch(e => {
      opened ||= first;
      throw e;
    });
    if (!here()) { opened ||= first; return; }
    sample = game; if (first) { if (news || fresh?.length) stood = ''; tell(fresh); }
    const groups = goOn.length
      ? goOn.map(g => ({ ...g, shelf: true, reel: true }))
      : [rows.length ? { label: say('recent'), rows, shelf: true } : { label: say('try'), tries: tries() }];
    /* The same as stands there is left alone: a row keeps its place. */
    if (stands !== 'recent' || stood !== JSON.stringify(groups)) show(groups); else settled();
    stands = 'recent'; stood = JSON.stringify(groups); ends(true);
  } catch (e) {
    if (e.status === 401 || !here()) return;
    miss(e);
    settled();
    if (stands !== 'recent') { stands = ''; show([], reason(e)); }
  } finally { if (here()) $('remote').classList.remove('looking'); }
}

function again() {
  if (!missed || Date.now() < missed) return;
  if ($('q').value.trim() || sifter) search(left); else recent();
}

/* ---- the sheet */

function open(row) {
  chosen = row; seen++;
  document.activeElement?.blur();
  $('name').textContent = row.name; $('trouble').textContent = '';
  $('poster').replaceChildren(art({ ...row, at: 0 }));
  $('episode').hidden = row.kind !== 'show';
  $('season').disabled = $('number').disabled = true;
  numbers($('season'), []);
  numbers($('number'), []);
  $('play').disabled = $('ready').disabled = row.kind === 'show';
  if (row.kind === 'show') episodes(row, seen);
  offer(true);
  $('sheet').showModal();
}

/* It goes on where it was stopped, unless another episode has been chosen since. */
const goesOn = () =>
  !!chosen.at &&
  (chosen.kind !== 'show' ||
    !$('season').options?.length ||
    (+$('season').value === chosen.season && +$('number').value === chosen.episode));

/* What a tap on Play means right now. When that has just changed, a tap was meant for what stood there before: a moment
   without. */
let offered = '', still = 0;
function offer(first) {
  if (first || offered !== now.key) still = Date.now() + (first ? 400 : 700);
  offered = now.key;
  $('on').hidden = !now.key; $('on').textContent = now.key ? say('is_on', now) : '';
  $('under').textContent = [chosen.under, goesOn() && percent(chosen.at)].filter(Boolean).join(' · ');
  $('play').textContent = now.key ? say('stop_play') : goesOn() ? say('resume') : say('play');
}

const numbers = (select, many, at) =>
  select.replaceChildren(...many.map(n => make('option', { value: n, textContent: n, selected: n === at })));

async function episodes(row, mine) {
  let said;
  try {
    said = await ask('show?id=' + row.id);
  } catch (e) {
    if (mine === seen) $('trouble').textContent = e.message;
    return;
  }
  if (mine !== seen) return;
  if (!said.seasons.length) { $('trouble').textContent = say('no_episodes'); return; }
  const counts = new Map(said.seasons), upTo = n => Array.from({ length: counts.get(n) }, (_, i) => i + 1);
  let [season, episode] = counts.get(row.season) >= row.episode ? [row.season, row.episode] : said.next;
  numbers($('season'), [...counts.keys()], season); numbers($('number'), upTo(season), episode);
  $('season').onchange = () => { numbers($('number'), upTo(+$('season').value), 1); offer(); };
  $('number').onchange = () => offer();
  $('season').disabled = $('number').disabled = $('play').disabled = $('ready').disabled = false; offer();
}

async function start(ready) {
  /* Only Play says that it stops what is on. Ready waits until it is over. */
  const row = chosen, mine = seen, wish = { ...row, ready, stop: ready ? '' : offered }, number = ++asked;
  if (goesOn()) wish.resume = true;
  if (row.kind === 'show') { wish.season = +$('season').value; wish.episode = +$('number').value; }
  $('play').disabled = $('ready').disabled = true; $('trouble').textContent = '';
  try {
    take(await ask('start', wish), number);
    if (!$('q').value.trim() && !sifter) recent();
    if (mine === seen) $('sheet').close();
  } catch (e) {
    if (e.status === 409) now = e.said.now;
    if (mine !== seen) return;
    if (e.status === 409) offer();
    else $('trouble').textContent = reason(e);
    $('play').disabled = $('ready').disabled = false;
  }
}

/* A sheet goes with the finger; thrown down, or let go below a third of its height, it closes. A tap beside it does
   too. */
function drag(it) {
  if (globalThis.ResizeObserver) {
    const size = new ResizeObserver(() => it.classList.toggle('long', it.scrollHeight > it.clientHeight + 1));
    for (const e of [it, ...it.children]) size.observe(e);
  }
  let id = null, from = 0, down = 0, speed = 0, at = 0, moved = false;
  it.onpointerdown = e => {
    if ((id !== null && !e.isPrimary) || e.button || e.target.closest('button, select')) return;
    id = e.pointerId;
    from = e.clientY;
    at = e.timeStamp;
    down = speed = 0;
    moved = false;
  };
  it.onpointermove = e => {
    if (e.pointerId !== id) return;
    if (!moved) {
      if (Math.abs(e.clientY - from) < 8) return;
      moved = true;
      from = e.clientY;
      it.setPointerCapture(id);
      it.classList.add('held');
    }
    const to = e.clientY - from;
    speed = (speed + (to - down) / Math.max(1, e.timeStamp - at)) / 2; down = to; at = e.timeStamp;
    it.style.transform = `translateY(${to < 0 ? to / 8 : to}px)`;
  };
  it.onpointerup = it.onpointercancel = it.onlostpointercapture = e => {
    /* What the finger came down on loses it when the sheet takes it over: that is no end. */
    if (e.pointerId !== id || e.type === 'lostpointercapture' && e.target !== it) return;
    id = null;
    if (!moved) return;
    it.classList.remove('held'); it.style.transform = '';
    if (e.timeStamp - at > 80) speed = 0;
    if (e.type === 'pointerup' && down > 0 && (speed > .3 || speed > -.1 && down > it.offsetHeight / 3)) it.close();
  };
  it.onclick = e => { if (e.target === it && !moved && e.clientY < it.getBoundingClientRect().top) it.close(); };
}

/* A question before something is lost; true for yes. A tap that was meant for what stood there before is no answer. */
let askedAt = 0;
function sure(question, yes) {
  // one at a time: the first one is not taken away from under the finger
  if ($('sure').open) return Promise.resolve(false);
  askedAt = Date.now();
  $('sure-what').textContent = question;
  $('sure-yes').textContent = yes;
  $('sure').returnValue = '';
  return new Promise(said => {
    $('sure').onclose = () => said($('sure').returnValue === 'yes');
    $('sure').showModal();
  });
}

/* ---- the filter. What is chosen on the sheet counts once Show is tapped; it stays for as long as the page is open */

const SIEVES = {
  players: [...document.querySelectorAll('[data-players]')],
  kinds: [...document.querySelectorAll('[data-kind]')],
};
const decadeName = year => +year < 1950 ? say('before', { year: 1950 }) : say('decade', { year });
let draft = { kind: 'game' }, there = null;
const setPressed = (b, on) => b.setAttribute('aria-pressed', String(!!on));
/* of each kind only what can be asked of it */
const FITS = { game: ['players', 'system', 'never'], movie: ['decade', 'never', 'short'], show: ['decade', 'never'] };
const sieve = d =>
  Object.fromEntries(
    Object.entries({ kind: d.kind, ...Object.fromEntries(FITS[d.kind].map(k => [k, d[k]])) }).filter(([, v]) => v),
  );

function drawSift() {
  const game = draft.kind === 'game';
  for (const b of SIEVES.kinds) setPressed(b, b.dataset.kind === draft.kind);
  for (const b of SIEVES.players) {
    setPressed(b, b.dataset.players === draft.players);
    b.disabled = there?.players === false;
  }
  $('kinds').hidden = !films;
  $('of-games').classList.toggle('off', !game); $('of-films').classList.toggle('off', game);
  $('console').value = draft.system || ''; $('decade').value = draft.decade || '';
  setPressed($('never-played'), draft.never);
  $('never-played').disabled = there?.played === false;
  setPressed($('unwatched'), draft.never);
  $('unwatched').disabled = there?.watched === false;
  setPressed($('short'), draft.short && draft.kind === 'movie'); $('short').disabled = draft.kind !== 'movie';
  $('sift-clear').disabled = !sifter && !Object.keys(sieve(draft)).some(k => k !== 'kind');
}

const choices = (select, rows) =>
  select.replaceChildren(
    make('option', { value: '', textContent: say('any') }),
    ...rows.map(([value, text]) => make('option', { value, textContent: text })),
  );
$('to-sift').onclick = async () => {
  draft = sifter ? { ...sifter } : { kind: draft.kind }; if (!films) draft.kind = 'game';
  if (!$('decade').options?.length) {
    const newest = Math.floor(new Date().getFullYear() / 10) * 10;
    choices(
      $('decade'),
      Array.from({ length: (newest - 1940) / 10 + 1 }, (_, i) => String(newest - 10 * i)).map(y => [y, decadeName(y)]),
    );
  }
  if (!there) { choices($('console'), []); $('console').disabled = true; }
  $('q').blur(); drawSift(); $('sift').showModal();
  try {
    const said = await ask('filters'),
      others = JSON.stringify(said.consoles) !== JSON.stringify(there?.consoles);
    there = said;
    if (others) choices($('console'), said.consoles);          // somebody may be choosing already
    $('console').disabled = false; drawSift();
  } catch { /* the consoles come another time, the rest works */ }
};
const flip = (key, value) => { draft[key] = draft[key] === value ? undefined : value; drawSift(); };
for (const b of SIEVES.kinds) b.onclick = () => { draft.kind = b.dataset.kind; drawSift(); };
for (const b of SIEVES.players) b.onclick = () => flip('players', b.dataset.players);
for (const id of ['never-played', 'unwatched']) $(id).onclick = () => flip('never', '1');
$('short').onclick = () => flip('short', '1');
$('console').onchange = () => { draft.system = $('console').value; drawSift(); };
$('decade').onchange = () => { draft.decade = $('decade').value; drawSift(); };

/* what the filter lets through, in a few words */
function sieveSays(s) {
  const kind = { game: say('games'), movie: say('movies'), show: say('shows') }[s.kind];
  return [
    kind,
    s.players && `${say('players')}: ${s.players}${s.players === '5' ? '+' : ''}`,
    s.system && (there?.consoles.find(([id]) => id === s.system)?.[1] || s.system),
    s.decade && decadeName(s.decade),
    s.short && say('short'),
    s.never && say(s.kind === 'game' ? 'never_played' : 'unwatched'),
  ]
    .filter(Boolean)
    .join(' · ');
}

function sift(wish) {
  sifter = wish;
  /* Its place is kept until the list is another one: nothing jumps under the finger. */
  $('to-sift').classList.toggle('on', !!wish);
  $('sifted').classList.toggle('gone', !wish);
  if (wish) $('sifted').hidden = false;
  // no line begins with a dot
  const said = wish ? sieveSays(wish) : ''; $('sifted-says').textContent = said.replaceAll(' · ', '\u00a0· ');
  $('to-sift').setAttribute('aria-label', wish ? `${say('filter')}: ${said}` : say('filter'));
  $('sifted').setAttribute('aria-label', `${say('filter_clear')}: ${said}`);
  search();
}
$('sift-show').onclick = () => { $('sift').close(); globalThis.scrollTo?.(0, 0); sift(sieve(draft)); };
$('sift-clear').onclick = () => {
  draft = { kind: draft.kind };
  if (sifter) {
    $('sift').close();
    sift(null);
  } else drawSift();
};
$('sifted').onclick = () => { draft = { kind: draft.kind }; $('to-sift').focus({ preventScroll: true }); sift(null); };

/* ---- the bar */

const PLACES = { menu: say('in_menu'), kodi: say('in_kodi'), game: say('playing'), '': say('starting') };

/* Answers can overtake each other: the one to the newest question counts. */
function take(said, number) {
  if (number < taken) return;
  taken = number;
  now = said.now;
  job = said.job;
  tv = said.tv || tv;
  if (tv.there) {
    tvOff = !tv.on;
    heard = Date.now();
  }
  films = said.films !== false;
  kodi = said.kodi ?? films;
  if (!films && sifter && sifter.kind !== 'game') sift(null);
  hands();
  ends();
  const working = job?.state === 'working',
    waiting = job?.state === 'waiting',
    failed = job?.state === 'failed' && job.age < (now.key ? 20 : 120);
  const next = waiting && now.key, about = working || failed || waiting && !next;
  write($('what'), about ? job.name : now.key ? now.name : BOX.name);
  write(
    $('how'),
    about
      ? job.text
      : next
        ? say('next', job)
        : now.key
          ? now.paused
            ? say('paused')
            : say('playing')
          : PLACES[now.place],
  );
  $('says').classList.toggle('failed', failed);
  $('bar').classList.toggle('busy', working);
  $('cancel').hidden = !working && !waiting;
  $('quieter').disabled = $('louder').disabled = !tvVolume() && !now.place;
  $('mute').disabled = !tvVolume(); $('mute').setAttribute('aria-pressed', String(tvVolume() && !!tv.muted));
  $('stop').disabled = working || !now.key;
  $('stop').textContent = now.place === 'game' ? say('quit') : say('stop');
  $('pause').disabled = working || now.place !== 'kodi' || !now.key;
  $('pause').setAttribute('aria-label', now.paused ? say('play') : say('pause'));
  $('pause-icon').setAttribute('href', now.paused ? '#i-play' : '#i-pause');
  $('foot').hidden = false; fit($('how'));
  if ($('sheet').open) offer();
}

async function poll() {
  clearTimeout(timer);
  if (document.hidden) return;
  const number = ++asked;
  try {
    const said = await ask('state');
    if (Date.now() > volumeText) take(said, number);
    again();
    if (unread && $('settings').open) readSettings();
  } catch (e) {
    if (e.status === 401) return;
    if (number >= taken) {
      write($('what'), BOX.name);
      write($('how'), reason(e));
      $('says').classList.add('failed');
      $('foot').hidden = false;
      for (const b of $('keys').children) b.disabled = true;
      $('cancel').hidden = true;
      $('bar').classList.remove('busy');
      fit($('how'));
    }
  }
  clearTimeout(timer); timer = setTimeout(poll, POLL);
}

async function control(what, stop = now.key) {
  const number = ++asked;
  try { take(await ask('control', { what, stop }), number); } catch (e) { refused(e); }
}

function refused(e) { if (e.status === 409) now = e.said.now; else if (e.status !== 401) tellAt('how', reason(e)); }

function volume(what, repeat) {
  if (tvVolume()) return press('tv', what, {}, repeat);
  return inLine(
    'box',
    () => ask('control', { what }),
    repeat,
    said => {
      if (said.volume !== null) {
        tellAt('how', say('volume', { level: said.volume }));
        volumeText = Date.now() + 1500;
      }
    },
    refused,
  );
}

/* ---- the remote */

/* The TV's own volume, unless the TV has said that it is off; then the box's. A line that is gone for a second says
   nothing. */
const tvLoud = () => tv.paired && !tvOff, tvVolume = () => BOX.volume !== 'box' && tvLoud();
const ARROWS = ['up', 'down', 'left', 'right'], KEYS = [...document.querySelectorAll('[data-key]')];

let were = 0;
function view(pad) {
  if (pad && $('pad').hidden) were = globalThis.scrollY;
  $('remote').hidden = pad; $('pad').hidden = !pad;
  for (const [b, here] of [
    ['to-find', !pad],
    ['to-pad', pad],
  ])
    here ? $(b).setAttribute('aria-current', 'page') : $(b).removeAttribute('aria-current');
  globalThis.scrollTo?.(0, pad ? 0 : were);
}

/* What the remote shows: for the TV or the box, and whether the TV has let us in. A TV that is off takes no key but
   Power. */
let switching = false, writing = false;
/* A home without an Android TV: then the remote is the one for the box, and nothing is said about another. */
const noTv = () => !tv.paired && tv.near === false, whose = () => noTv() ? 'box' : to || 'tv';
function hands() {
  const box = whose() === 'box', meet = !box && !tv.paired;
  $('head').hidden = $('to-hdmi').hidden = noTv(); $('to-kodi').hidden = !kodi;
  $('to-hdmi').textContent = port() ? 'HDMI ' + port() : 'HDMI';
  $('q').placeholder = films ? say('find') : say('find_game'); $('q').setAttribute('aria-label', $('q').placeholder);
  for (const b of $('who').children) b.setAttribute('aria-pressed', String((b.dataset.to === 'box') === box));
  $('meet').hidden = !meet; $('hands').hidden = meet;
  for (const b of KEYS) b.disabled = !(box && !b.dataset.for) && !tvLoud();
  $('write').hidden = box && !kodi;               // it writes in Kodi only
  $('words').disabled = !box && !tvLoud(); $('send').disabled = writing || $('words').disabled;
  $('power').disabled = switching || !tv.paired; power();
  $('words').placeholder = box ? say('type_kodi') : say('type_tv');
}

/* The button for the TV shows how it is: on, off, or that it does not answer. A line that is gone for some seconds says
   nothing: then it looks as before. */
let heard = Date.now(), looked = '';
function power() {
  const shows = !tv.paired ? '' : tv.there ? tv.on ? 'on' : 'off' : Date.now() - heard > 7000 ? 'gone' : looked;
  looked = shows;
  for (const how of ['on', 'off', 'gone']) $('power').classList.toggle(how, shows === how);
  $('power-icon').setAttribute('href', { off: '#i-power-off', gone: '#i-power-gone' }[shows] || '#i-power');
  if (shows === 'on' || shows === 'off') $('power').setAttribute('aria-pressed', String(shows === 'on'));
  else $('power').removeAttribute('aria-pressed');
  $('power').setAttribute(
    'aria-label',
    [say('power'), { off: say('tv_off'), gone: say('tv_gone') }[shows]].filter(Boolean).join(', '),
  );
}

/* One after the other, in the order they were pressed. Every press is sent; only what a held button repeats is left out
   when the TV is slow, so that it never gets far ahead. The TV and the box have a line each: one that does not answer,
   which takes seconds each time, does not hold up the other. The answer: did it arrive. */
const LANES = { tv: { end: Promise.resolve(), waiting: 0 }, box: { end: Promise.resolve(), waiting: 0 } };
function inLine(where, send, repeat, good, bad) {
  const it = LANES[where];
  if (repeat && it.waiting > 2) return it.end;
  it.waiting++;
  if (BOX.vibrate) navigator.vibrate?.(8);
  return (it.end = it.end
    .then(send)
    .then(
      said => {
        good(said);
        return true;
      },
      e => {
        bad(e);
        return false;
      },
    )
    .then(came => {
      it.waiting--;
      return came;
    }));
}
const press = (where, key, more = {}, repeat = false) =>
  inLine(
    where,
    () => ask('key', { to: where, key, ...more }),
    repeat,
    said => {
      $('pad-says').textContent = '';
      if (said.now) take(said, ++asked);
    },
    trouble,
  );

function trouble(e) {
  const line = $('pad-says');
  if (e.status === 409) {
    now = e.said.now; let { name } = now; line.textContent = say('is_on', now); fit(line, 15);
    // that it is on is what counts
    while (tooWide(line) && name.length > 12) {
      name = name.slice(0, -2);
      line.textContent = say('is_on', { name: name.trimEnd() + '…' });
    }
  } else if (e.status !== 401) { line.textContent = reason(e); fit(line); }
}

/* A button that goes on while it is held. The newest finger counts. On the arrows it may slide: onto another one, that
   one goes on; beside them nothing does. A shake on the line between two changes nothing. */
const HELD = new Map();
let late = 0, finger = null, pressed = null, last = null, slides = false, x = 0, y = 0;
function lift() { clearTimeout(late); pressed?.classList.remove('down'); pressed = null; }
function letGo() { lift(); finger = last = null; }
function push(button, first) {
  const act = HELD.get(button);
  pressed = last = button; button.classList.add('down');
  if (first) act(false);
  const next = () => {
    if (pressed !== button || document.hidden || button.disabled) return letGo();
    act(true);
    late = setTimeout(next, 130);
  };
  late = setTimeout(next, 420);
}
function hold(button, act, arrow = false) {
  HELD.set(button, act);
  button.onpointerdown = e => {
    if (e.button || button.disabled) return;
    letGo(); finger = e.pointerId; slides = arrow; x = e.clientX; y = e.clientY;
    push(button, true);
  };
  button.onpointermove = e => {
    if (e.pointerId !== finger) return;
    const under = document.elementFromPoint(e.clientX, e.clientY)?.closest('button');
    if (under === pressed) return;
    lift();
    if (!slides) return letGo();
    if (under === last) return push(under, false);
    if (ARROWS.includes(under?.dataset.key) && !under.disabled && Math.hypot(e.clientX - x, e.clientY - y) >= 12) {
      x = e.clientX;
      y = e.clientY;
      push(under, true);
    }
  };
  button.onpointerup =
    button.onpointerleave =
    button.onpointercancel =
    button.onlostpointercapture =
      e => {
        if (e.pointerId === finger) letGo();
      };
  button.oncontextmenu = e => e.preventDefault();
  button.onclick = e => { if (e.detail === 0) act(false); };          // the keyboard, or a screen reader
}
globalThis.onblur = letGo;

async function go(where) {
  const on = now, stops = on.key && !(where === 'kodi' && on.place === 'kodi');
  if (stops && !await sure(say('stop_it', on), say('stop'))) return;
  press('box', where, { stop: on.key });
}

/* What does not repeat waits for the finger to lift: a page that is pulled along presses nothing. */
for (const b of KEYS) {
  const act = repeat => press(b.dataset.for || whose(), b.dataset.key, {}, repeat);
  if (ARROWS.includes(b.dataset.key)) hold(b, act, true);
  else b.onclick = () => (b.dataset.key === 'input' && !port() ? choosePort() : act(false));
}
for (const b of document.querySelectorAll('[data-go]')) b.onclick = () => go(b.dataset.go);
for (const b of $('who').children) b.onclick = () => { to = b.dataset.to; $('pad-says').textContent = ''; hands(); };
$('power').onclick = async () => {
  switching = $('power').disabled = true;
  await press('tv', 'power', { on: !(tv.there && tv.on) });
  switching = false;
  hands();
};
/* Search again, on the page where one is already: the field at the top, from where the thumb is. */
$('to-find').onclick = () => { if ($('remote').hidden) return view(false); $('q').focus(); $('q').select?.(); };
$('to-pad').onclick = () => view(true);
/* What was typed stays until it has arrived. */
$('write').onsubmit = async e => {
  e.preventDefault(); const text = $('words').value;
  if (!text || writing) return;
  writing = true; hands();
  if (await press(whose(), 'text', { text }) && $('words').value === text) $('words').value = '';
  writing = false; hands();
};
/* The keyboard takes half of the page, and the bar gives its room away. That goes by the height, which changes after a
   tap; the focus is gone in the middle of one, and the bar would come up under the finger. */
let tall = 0, wide = 0;
globalThis.onresize = () => {
  const typing = document.activeElement?.tagName === 'INPUT';
  if (globalThis.innerWidth !== wide) { wide = globalThis.innerWidth; tall = 0; }
  tall = Math.max(tall, globalThis.innerHeight);
  document.body.classList.toggle('typing', typing && globalThis.innerHeight < tall - 120);
  fit($('how'));
  if (document.activeElement === $('words')) $('words').scrollIntoView({ block: 'nearest' });
};
globalThis.onresize();
// it was measured in another font
if (document.fonts)
  document.fonts.onloadingdone = () => {
    for (const id of ['how', 'wrong', 'tv-wrong', 'pad-says']) fit($(id));
  };
$('tv-ask').onclick = async () => {
  $('tv-wrong').textContent = ''; $('tv-ask').disabled = true;
  try {
    await ask('tv', {});
    $('tv-enter').hidden = false;
    $('tv-ask').textContent = say('new_code');
    $('tv-ask').className = 'quiet';
    $('tv-code').value = '';
    $('tv-code').focus();
  } catch (e) {
    tellAt('tv-wrong', reason(e));
  }
  $('tv-ask').disabled = false;
};
$('tv-enter').onsubmit = async e => {
  e.preventDefault(); $('tv-wrong').textContent = '';
  try { take(await ask('tv', { code: $('tv-code').value }), ++asked); if (tv.input === null) choosePort(); }
  catch (e) { tellAt('tv-wrong', reason(e)); $('tv-code').select?.(); }
};

/* ---- the input of the TV that the box is on. Nobody can ask a TV for it: one is tried, and the person in front of it
   says whether it was right */

/* Undefined: a box from before version 1.0, which knows only HDMI 1. Null: nobody has said it yet; 0: this TV takes
   none. */
const port = () => tv.input === undefined ? 1 : tv.input;
const PORTS = [...document.querySelectorAll('[data-port]')];
let tried = null;
const inputSays = saysAt('input-says');
function ports(busy, asks) {
  for (const b of PORTS) b.disabled = busy;
  $('right-yes').disabled = $('right-no').disabled = !asks;
}
const mark = n => { for (const b of PORTS) b.setAttribute('aria-pressed', String(+b.dataset.port === n)); };

async function choosePort() {
  tried = null; inputSays(''); mark(port()); ports(false, false); $('input').showModal();
  try {
    const { input, found } = await ask('input');
    if (!tried) mark(input || found);
  } catch {
    /* then none is marked */
  }
}

async function tryPort(n, way) {
  const mine = tried = { n, way, ways: 0 }; mark(n); inputSays(''); ports(true, false);
  try {
    mine.ways = (await ask('input', { input: n, way })).ways;
    if (mine !== tried) return;
    inputSays(say('input_right', { box: say('box') }));
    ports(false, true);
  } catch (e) {
    if (mine === tried) {
      if (e.status !== 401) inputSays(reason(e), true);
      ports(false, false);
    }
  }
}

async function rightPort(works) {
  if (!works && tried.way + 1 < tried.ways) return tryPort(tried.n, tried.way + 1);
  ports(true, false);
  try {
    /* What worked before stays when nothing new does. */
    if (works || !port()) take(await ask('input', { works }), ++asked);
    if (works) return $('input').close();
    inputSays(say('input_no'), true);
  } catch (e) { if (e.status !== 401) inputSays(reason(e), true); }
  ports(false, false);
}
for (const b of PORTS) b.onclick = () => tryPort(+b.dataset.port, 0);
$('right-yes').onclick = () => rightPort(true);
$('right-no').onclick = () => rightPort(false);
$('to-input').onclick = choosePort;
$('input').onclose = () => { tried = null; };

/* ---- the colour of the box: seen at once, and as it was before when the box says no */

let colours = {}, own = [], kept = '', wanted = '', saving = false;
function wear(name) {
  const worn = colours[name] || own;
  ['--green', '--ring', '--pressed'].forEach((part, i) => document.documentElement.style.setProperty(part, worn[i]));
  for (const b of $('dots').children) b.setAttribute('aria-pressed', String(b.dataset.name === name));
  $('look-name').textContent = colours[name] ? title(name) : say('own');
}
const title = name => WORDS['color_' + name] || name;
const lookSays = saysAt('look-says');

function dot(name) {
  const b = make('button', {
    type: 'button',
    innerHTML: '<svg class="icon" aria-hidden="true"><use href="#i-check"/></svg>',
    onclick: () => choose(name),
  });
  b.dataset.name = name; b.setAttribute('aria-label', title(name)); b.style.setProperty('--dot', colours[name][0]);
  return b;
}

async function openLook() {
  lookSays(''); $('look').showModal();
  try {
    const said = await ask('look');
    if (saving) return;
    colours = said.colours;
    own = said.now;
    kept = wanted = said.accent;
    // only once: new dots would take the focus with them
    if (!$('dots').children.length) $('dots').replaceChildren(...Object.keys(colours).map(dot));
    wear(kept);
  } catch (e) { if (e.status !== 401) lookSays(reason(e), true); }
}

/* One at a time; of those tapped meanwhile only the last one is sent. */
async function choose(name) {
  wanted = name; lookSays(''); wear(name);
  if (saving) return;
  saving = true;
  while (wanted !== kept) {
    const mine = wanted;
    try {
      const said = await ask('look', { accent: mine });
      kept = mine;
      if (wanted === mine) lookSays((LINES.get('accent')?.later ?? said.menu) ? say('later') : '');
    } catch (e) {
      if (wanted === mine) {
        wanted = kept;
        wear(kept);
        if (e.status !== 401) lookSays(reason(e), true);
      }
    }
  }
  saving = false; accentLine();
}
/* the line in the settings says it too, also when the box needs longer than somebody looks */
function accentLine() {
  const line = LINES.get('accent');
  if (line && kept) {
    line.value = line.had = kept;
    drawLine(line);
  }
}

/* ---- the settings. Which lines there are says the box; here is how they are written and drawn */

const LINES = new Map(), before = {};          // before: what they were when this page first saw them
// each as it calls itself
const TONGUES = {
  cs: 'Čeština',
  da: 'Dansk',
  de: 'Deutsch',
  en: 'English',
  es: 'Español',
  fr: 'Français',
  it: 'Italiano',
  hu: 'Magyar',
  nl: 'Nederlands',
  no: 'Norsk',
  pl: 'Polski',
  pt: 'Português',
  ro: 'Română',
  fi: 'Suomi',
  sv: 'Svenska',
  tr: 'Türkçe',
};
const WRITTEN = {
  accent: v => (colours[v] || WORDS['color_' + v] ? title(v) : say('own')),
  language: v => TONGUES[v] || v,
  clock: v => say('hours', { n: v }),
  temperature: v => '°' + v,
  text_size: v => percent(v),
  volume: v => (v === 'tv' ? say('tv') : say('box').replace(/^./, c => c.toUpperCase())),
  continue: v => (v ? say('go_on_row') : say('recent')),
  recent: v => (v ? String(v) : say('off')),
  ready: v => (v % 60 ? v + ' min' : v / 60 + ' h'),
  phone_days: v => say('days', { n: v }),
  volume_step: String,
  name: String,
  phones: String,
};
const written = (name, value) =>
  value === 'auto' && name !== 'name'
    ? say('auto')
    : WRITTEN[name]
      ? WRITTEN[name](value)
      : say(value.replace(' ', '_'));
const settingsSay = text => tellAt('settings-says', text);

function drawLine(line) {
  const { name, value, later } = line, waits = !!later && before[name] !== value;
  if (line.said) line.said.textContent = written(name, value);
  if (line.after) line.after.hidden = !waits;
  if (line.pick) {
    line.pick.value = String(value);
    if (waits) line.pick.setAttribute('aria-describedby', 'after-' + name);
    else line.pick.removeAttribute('aria-describedby');
  }
  if (line.turn) line.turn.setAttribute('aria-checked', String(value));
}

const arrow = where =>
  make('span', { innerHTML: `<svg class="icon" aria-hidden="true"><use href="#i-${where}"/></svg>` }).firstChild;
function makeLine(line) {
  const { name, value, of } = line,
    called = make('span', {
      className: 'called',
      textContent: say(name === 'accent' ? 'color' : name === 'phones' ? 'phones' : 'line_' + name),
    });
  if (typeof value === 'boolean' && name !== 'continue') {
    line.turn = make(
      'button',
      { type: 'button', className: 'line', onclick: () => change(line, !line.value) },
      called,
      make('span', { className: 'switch' }),
    );
    line.turn.setAttribute('role', 'switch');
    return line.turn;
  }
  line.said = make('span');
  line.after = make('small', { id: 'after-' + name, textContent: say('later') });
  const is = make('span', { className: 'is' }, line.said, line.after);
  if (name === 'accent')
    return make(
      'button',
      { type: 'button', className: 'line', onclick: openLook },
      called,
      is,
      make('span', { className: 'dot' }),
    );
  if (name === 'name' || name === 'phones')
    return make(
      'button',
      { type: 'button', className: 'line', onclick: name === 'name' ? () => rename(line) : openPhones },
      called,
      is,
      arrow('right'),
    );
  const all = name === 'continue' ? [true, false] : of.map(String).includes(String(value)) ? of : [value, ...of];
  line.pick = make(
    'select',
    {
      onchange: () =>
        change(
          line,
          all.find(v => String(v) === line.pick.value),
        ),
    },
    ...all.map(v => make('option', { value: String(v), textContent: written(name, v) })),
  );
  line.pick.setAttribute('aria-label', called.textContent);
  is.setAttribute('aria-hidden', 'true'); called.setAttribute('aria-hidden', 'true');
  return make('div', { className: 'line' }, called, is, arrow('down'), line.pick);
}

/* had: what the box said last. A line that still waits for its own answer keeps what was chosen. */
function drawSettings(said) {
  const groups = said.groups.map(g => ({
      ...g,
      lines: [
        ...g.lines,
        ...(g.name === 'phone' && said.phones ? [{ name: 'phones', value: said.phones, of: [] }] : []),
      ].filter(l => l.name !== 'vibrate' || navigator.vibrate),
    })),
    all = groups.flatMap(g => g.lines);
  // the same lines: they stay, and so does the focus
  if (all.map(l => l.name).join() === [...LINES.keys()].join()) {
    for (const l of all) {
      const line = LINES.get(l.name);
      line.had = l.value;
      if (!line.waits) {
        line.value = l.value;
        drawLine(line);
      }
    }
    return;
  }
  const old = new Map(LINES); LINES.clear();
  $('lines').replaceChildren(
    ...groups.flatMap(g => [
      make('h3', { textContent: say(g.name) }),
      make(
        'div',
        { className: 'group' },
        ...g.lines.map(l => {
          const was = old.get(l.name),
            line = { ...l, had: l.value, waits: was?.waits || 0 };
          if (line.waits) line.value = was.value;
          before[l.name] ??= l.value;
          LINES.set(l.name, line);
          const e = makeLine(line);
          drawLine(line);
          return e;
        }),
      ),
    ]),
  );
}

/* What the page itself goes by counts at once. Its words and its name are all over it: for those it begins anew, and
   comes back here, but not while something is still to be sent. */
function follow(said) {
  if (said.language !== WORDS.lang || said.box.name !== BOX.name) {
    if (!unsent) {
      history.replaceState({ before }, '', '#settings');
      location.reload();
    }
    return;
  }
  Object.assign(BOX, said.box);
  calm();
  document.documentElement.style.setProperty('--letters', said.letters);
  globalThis.onresize();
  poll();
}

/* One question after the other: what is read never overtakes what was changed. */
let changes = Promise.resolve(), unsent = 0, unread = false;
function readSettings() {
  unread = false; $('lines').setAttribute('aria-busy', 'true');
  return changes = changes.then(async () => {
    try {
      drawSettings(await ask('settings'));
      if (!unsent) settingsSay('');
    } catch (e) {
      if (e.status !== 401) {
        unread = true;
        settingsSay(reason(e));
      }
    }
    $('lines').setAttribute('aria-busy', 'false');
  });
}
function openSettings() { settingsSay(''); $('settings').showModal(); return readSettings(); }

/* A line shows the new value at once, and what the box has when it says no. Of a line that is changed again meanwhile
   only the last value is sent. */
async function change(line, value) {
  const { name } = line, current = () => LINES.get(name) || line;
  if (name === 'recent' && !value && !await sure(say('forget'), say('forget_yes'))) return drawLine(current());
  line = current(); line.value = value; line.waits = (line.waits || 0) + 1; unsent++; drawLine(line); settingsSay('');
  return changes = changes.then(async () => {
    let said = null;
    if (current().value === value) try {
      const send = more => ask('settings', { name, value, ...more });
      said = await send().catch(async e => {
        if (e.status !== 409) throw e;
        return (await sure(say('lose', { n: e.said.lose }), say('go_on'))) ? send({ sure: true }) : null;
      });
    } catch (e) { if (e.status !== 401) settingsSay(reason(e)); }
    const it = current(); it.waits--; unsent--;
    if (said) drawSettings(said);
    if (!it.waits) { it.value = it.had; drawLine(it); }
    if (said) latest = said;
    if (!latest) return;
    follow(latest); if (!unsent) latest = null;
    if (said && ['films', 'continue', 'recent', 'text', 'text_size'].includes(name) && !$('q').value.trim() && !sifter)
      recent();
  });
}
let latest = null;          // the last answer with something that the page still has to follow

/* another name, for the box or for a phone; forget: what stands below for a phone */
let called = null;
function call(title, name, save, forget) {
  $('call-title').textContent = title;
  $('called').setAttribute('aria-label', title);
  $('called').value = name;
  $('call-forget').hidden = !forget;
  called = { name, save, forget };
  $('call').showModal();
  // no keyboard over a phone that somebody may only want to put out
  if (forget) $('call-title').focus();
  else $('called').select?.();
}
function rename(line) { call(say('line_name'), line.value, name => change(LINES.get('name'), name)); }
$('calls').onsubmit = e => {
  e.preventDefault();
  const name = $('called').value.trim();
  $('call').close();
  if (name !== called.name) called.save(name);
};
$('call-forget').onclick = () => called.forget();

/* ---- the phones that were let in */

const phonesSay = text => tellAt('phones-says', text);
/* today, yesterday, 3 days ago; what is longer ago by its date */
function day(at, near) {
  const start = t => new Date(t).setHours(0, 0, 0, 0),
    then = at * 1000,
    ago = Math.round((start(Date.now()) - start(then)) / 864e5),
    year = new Date(then).getFullYear() !== new Date().getFullYear();
  return near && ago < 7
    ? new Intl.RelativeTimeFormat(WORDS.lang, { numeric: 'auto' }).format(-Math.max(0, ago), 'day')
    : new Intl.DateTimeFormat(WORDS.lang, {
        day: 'numeric',
        month: 'short',
        ...(year ? { year: 'numeric' } : {}),
      }).format(then);
}
function drawPhones({ phones }) {
  $('let-in').replaceChildren(
    ...phones.map(p =>
      make(
        'button',
        { type: 'button', className: 'line', onclick: () => onePhone(p) },
        make(
          'span',
          { className: 'called', textContent: p.name },
          make('small', {
            textContent: [
              p.since && say('since', { when: day(p.since) }),
              !p.here && say('used', { when: day(p.used, true) }),
            ]
              .filter(Boolean)
              .join(' · ')
              .replace(/^./u, c => c.toUpperCase()),
          }),
        ),
        make('span', { className: 'is' }, make('span', { textContent: p.here ? say('this_phone') : '' })),
        arrow('right'),
      ),
    ),
  );
  const line = LINES.get('phones'); if (line) { line.value = line.had = phones.length; drawLine(line); }
}
async function openPhones() {
  phonesSay(''); $('phones').showModal();
  try { drawPhones(await ask('phones')); } catch (e) { if (e.status !== 401) phonesSay(reason(e)); }
}
async function tellPhone(more) {
  phonesSay('');
  try {
    drawPhones(await ask('phones', more));
  } catch (e) {
    if (e.status !== 401) phonesSay(reason(e));
  }
}
function onePhone(p) {
  call(say('phone_name'), p.name, name => name && tellPhone({ id: p.id, name }), async () => {
    if (!await sure(p.here ? say('forget_here') : say('forget_phone', { name: p.name }), say('forget_yes'))) return;
    // the box does not know it any more: the page asks for a code
    $('call').close(); await tellPhone({ id: p.id, forget: true, ...p.here ? { here: true } : {} }); if (p.here) poll();
  });
}
$('call-no').onclick = () => $('call').close();
$('settings-close').onclick = () => $('settings').close();
$('to-look').onclick = openSettings;

/* ---- a new phone */

function knock() {
  clearTimeout(timer);
  $('remote').hidden = $('pad').hidden = $('foot').hidden = true;
  $('new').hidden = false;
  for (const s of ['sheet', 'sift', 'look', 'input', 'sure', 'call', 'phones', 'settings']) if ($(s).open) $(s).close();
}

function enter() {
  $('new').hidden = true; view(false); search(); poll();
  // in another language, or under another name
  if (globalThis.location?.hash === '#settings') {
    Object.assign(before, history.state?.before);
    history.replaceState(null, '', location.pathname);
    openSettings();
  }
}

$('allow').onclick = async () => {
  $('wrong').textContent = ''; $('allow').disabled = true; $('by-hand').hidden = true;
  const field = () => {
    $('enter').hidden = false;
    $('allow').textContent = say('new_code');
    $('allow').className = 'quiet';
    $('code').value = '';
    $('code').focus();
  };
  try { await ask('pair', {}); field(); }
  catch (e) {
    // the box can say one, too
    if (e.said?.by_hand) {
      field();
      $('by-hand').hidden = false;
      $('by-hand').lastElementChild.replaceChildren(
        ...e.said.by_hand.split(/(?<=\/)/).flatMap(part => [part, make('wbr')]),
      );
    }
    tellAt('wrong', reason(e));
  }
  $('allow').disabled = false;
};
$('enter').onsubmit = async e => {
  e.preventDefault(); $('wrong').textContent = '';
  try { await ask('code', { code: $('code').value.replace(/\D/g, '') }); enter(); }
  catch (e) { tellAt('wrong', reason(e)); $('code').select?.(); }
};

/* ---- */

$('q').oninput = () => {
  missed = 0;
  clearTimeout($('q').late);
  $('q').late = setTimeout(() => search(), TYPING);
  $('clear').hidden = !$('q').value;
};
$('ask').onsubmit = e => { e.preventDefault(); clearTimeout($('q').late); search(); $('q').blur(); };
$('clear').onclick = () => { $('q').value = ''; clearTimeout($('q').late); search(); $('q').focus(); };
$('play').onclick = () => { if (Date.now() >= still) start(false); };
$('ready').onclick = () => start(true);
$('cancel').onclick = () => ask('cancel', {}).then(poll, poll);
/* It ends only what the question named: the box refuses when something else is on by then. */
$('stop').onclick = async () => {
  const on = now;
  if (on.place === 'game' && !await sure(say('quit_it', on), say('quit'))) return;
  $('stop').disabled = true;              // until the box has said something: a second tap would only be refused
  control('stop', on.key);
};
$('pause').onclick = () => control('pause');
for (const what of ['louder', 'quieter']) hold($(what), repeat => volume(what, repeat));
// whether it is muted now says the TV
$('mute').onclick = async () => {
  if ((await volume('mute', false)) && tvVolume()) {
    clearTimeout(timer);
    timer = setTimeout(poll, 300);
  }
};
drag($('sheet'));
drag($('sift'));
drag($('look'));
drag($('input'));
drag($('sure'));
drag($('call'));
drag($('phones'));
drag($('settings'));
$('sure-yes').onclick = () => {
  if (Date.now() - askedAt < 500) return;
  $('sure').returnValue = 'yes';
  $('sure').close();
};
$('sure-no').onclick = () => $('sure').close();
$('sheet').onclose = () => { seen++; };
let slept = 0;
/* What was known of the TV is old when the phone wakes: not known until it is asked. */
document.onvisibilitychange = () => {
  letGo();
  if (document.hidden) { tv = { ...tv, there: false }; hands(); slept = Date.now(); return; }
  if (!$('new').hidden) return;
  heard = Date.now(); poll();          // the TV gets its time to answer
  if (Date.now() - slept < 60000 || $('q').value.trim() || sifter || $('sheet').open) return;
  // something was played meanwhile, or somebody let in: nothing there is pressed until it is known what stands above it
  opened = true; $('found').classList.add('old'); recent();
};
ask('state').then(said => { take(said, ++asked); enter(); }, e => { if (e.status !== 401) enter(); });
