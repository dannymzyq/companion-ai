// Pruebas de la lógica de la interfaz sin navegador: node tests/js/pruebas_web.mjs (en la PC sin Node las corre
// tests/test_web_js.py con el Node de Electron, ELECTRON_RUN_AS_NODE=1). Solo módulos que no tocan el DOM ni three.js
// al cargarse: los textos de las tarjetas de Ajustes, qué modo se ve y las tablas del personaje. De las tablas, que
// cada emoción y gesto que el modelo puede escribir (companion/prompt.py) tenga su animación en el 3D, en la esfera y
// en los efectos; que existan las posturas a las que se refieren, y que cada animación corra sin fallar ni dar NaN,
// con y sin las animaciones grabadas (web/anim/clips.bin). orb.js y effects.js importan three.js: de ellos se lee el
// texto.
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';

const root = new URL('../../', import.meta.url);
const web = (p) => import(new URL(`web/js/${p}`, root).href);
const text = (p) => readFile(new URL(p, root), 'utf8');

let fallos = 0;
async function prueba(nombre, fn) {
  try { await fn(); console.log('ok  ', nombre); } catch (e) { fallos++; console.log('FALLO', nombre, '\n     ', e.message); }
}

// ---------------------------------------------------------------- textos de Ajustes
const { voiceText, enrollText } = await web('tuvoz.js');
const { byNameText } = await web('nombre.js');
const { meaningText } = await web('significado.js');
const { stateText } = await web('partidas.js');
const { currentMode } = await web('modos.js');

await prueba('Reconocer tu voz: cada estado tiene su texto, y la descarga y el error van primero', () => {
  assert.equal(voiceText({ installed: true, progress: { status: 'descargando', percent: 40 } }), 'Descargando el modelo… 40 %');
  assert.equal(voiceText({ installed: false, progress: { status: 'descargando' } }), 'Descargando el modelo… 0 %');
  assert.equal(voiceText({ installed: false, size_mb: 25, progress: { error: 'Sin conexión.' } }), 'Sin conexión.');
  assert.match(voiceText({ installed: false, size_mb: 25 }), /25 MB/);
  assert.match(voiceText({ installed: true, has_print: false, on: true }), /Graba tu voz/);
  assert.match(voiceText({ installed: true, has_print: true, on: true }), /Solo contesta a tu voz/);
  assert.match(voiceText({ installed: true, has_print: true, on: false }), /apagado/);
});

await prueba('Reconocer tu voz: lo que dice mientras grabas las cuatro frases', () => {
  assert.match(enrollText({ step: 0 }, 4), /primera frase/);
  assert.equal(enrollText({ step: 1 }, 4), 'Bien. Ahora la segunda.');
  assert.equal(enrollText({ step: 3 }, 4), 'Bien. Ahora la cuarta.');
  assert.equal(enrollText({ step: 4 }, 4), 'Guardando tu voz…');
  assert.equal(enrollText({ step: 9 }, 4), 'Guardando tu voz…');
  assert.match(enrollText({ step: 2, short: true }, 4), /muy corta/);
  assert.equal(enrollText({ step: 7 }, 10), 'Bien. Ahora la siguiente.');      // más frases que ordinales
});

await prueba('Solo si la nombras: el texto usa su nombre y dice si hay llamada', () => {
  assert.match(byNameText({ mode: 'always' }, 'Aiko'), /«Aiko»/);
  assert.match(byNameText({ mode: 'always' }, ''), /«ella»/);
  assert.match(byNameText({ mode: 'call', in_call: true }, 'Aiko'), /Ahora hay una llamada.*«Aiko»/);
  assert.match(byNameText({ mode: 'call', in_call: false }, 'Aiko'), /no hay ninguna llamada/);
  assert.equal(byNameText({ mode: 'off' }, 'Aiko'), '');
});

await prueba('Memoria por significado: cada estado tiene su texto, en orden', () => {
  assert.equal(meaningText({ installed: true, enabled: true, progress: { status: 'descargando', percent: 7 } }), 'Descargando el modelo… 7 %');
  assert.equal(meaningText({ installed: false, progress: { error: 'Falló la descarga.' } }), 'Falló la descarga.');
  assert.match(meaningText({ installed: false, size_mb: 118 }), /118 MB/);
  assert.match(meaningText({ installed: true, failed: true, enabled: true }), /No se pudo cargar/);
  assert.match(meaningText({ installed: true, enabled: false }), /^Apagado/);
  assert.match(meaningText({ installed: true, enabled: true }), /^Encendido/);
});

await prueba('Tus partidas: cada estado tiene su texto y LoL no pide reiniciar el juego', () => {
  assert.match(stateText({ id: 'cs2', found: false, enabled: true }), /No lo encontré/);
  assert.equal(stateText({ id: 'cs2', found: true, enabled: false }), 'Apagado.');
  assert.match(stateText({ id: 'dota2', found: true, enabled: true, receiving: true }), /le llegan los datos/);
  assert.match(stateText({ id: 'cs2', found: true, enabled: true, connected: false }), /conectarlo otra vez/);
  assert.match(stateText({ id: 'cs2', found: true, enabled: true, connected: true }), /reinícialo/);
  assert.doesNotMatch(stateText({ id: 'lol', found: true, enabled: true, connected: true }), /reinícialo/);
});

await prueba('Modo de funcionamiento: «en vivo» manda sobre «solo nube», y esta sobre el cerebro local', () => {
  const cfg = (o) => ({ gemini_live: false, cloud_only: false, llm: { provider: 'gemini' }, ...o });
  assert.equal(currentMode(cfg({})), 'hybrid');
  assert.equal(currentMode(cfg({ llm: { provider: 'local' } })), 'local');
  assert.equal(currentMode(cfg({ cloud_only: true, llm: { provider: 'local' } })), 'cloud');
  assert.equal(currentMode(cfg({ gemini_live: true, cloud_only: true })), 'live');
});

const { marks, dayLabel } = await web('historial.js');
const { clientLines } = await web('informe.js');

await prueba('Historial: marca lo buscado sin mirar tildes ni mayúsculas, y solo al empezar una palabra', () => {
  const hits = (text, terms) => marks(text, terms).filter((p) => p.hit).map((p) => p.text);
  assert.deepEqual(hits('¿Te acuerdas de la Canción de ayer?', ['cancion']), ['Canción']);
  assert.deepEqual(hits('canciones y acción', ['cancion']), ['cancion']);           // «acción» no empieza así
  assert.deepEqual(hits('Niño, NIÑO y niños', ['nino']), ['Niño', 'NIÑO', 'niño']);
  assert.deepEqual(hits('canción de ayer', ['canción', 'ayer']), ['canción', 'ayer']);
  assert.deepEqual(hits('a b c', ['a']), []);                                         // una letra no cuenta
  for (const text of ['🎵 canción 🎵', 'İstanbul y ß', '', 'sin nada que marcar']) {
    assert.equal(marks(text, ['cancion', 'istan']).map((p) => p.text).join(''), text);   // nunca cambia el texto
  }
  assert.deepEqual(hits('🎵 canción 🎵', ['cancion']), ['canción']);
  assert.deepEqual(marks('hola', []), [{ text: 'hola', hit: false }]);
});

await prueba('Historial: «Hoy», «Ayer» o la fecha, con el año si no es este', () => {
  const now = new Date(2026, 11, 5, 15, 0).getTime();
  const ts = (...d) => new Date(...d).getTime() / 1000;
  assert.equal(dayLabel(ts(2026, 11, 5, 0, 1), now), 'Hoy');
  assert.equal(dayLabel(ts(2026, 11, 4, 23, 59), now), 'Ayer');
  const older = dayLabel(ts(2026, 11, 3, 12, 0), now);
  assert.match(older, /^[A-ZÁÉÍÓÚ]/);
  assert.match(older, /3/);
  assert.doesNotMatch(older, /2026/);
  assert.match(dayLabel(ts(2025, 6, 1, 12, 0), now), /2025/);
});

await prueba('Informe: las líneas de la ventana (escritorio o navegador, gráficos y pantalla)', () => {
  const electron = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) companion/0.11.2 Chrome/140.0.7339.0 Electron/45.3.0 Safari/537.36';
  assert.deepEqual(clientLines({ ua: electron, desktop: true, floating: true, renderer: 'ANGLE (NVIDIA)', width: 2560, height: 1440, scale: 1.5 }),
    ['Interfaz: app de escritorio (Electron 45.3.0, Chrome 140) · flotando', 'Gráficos: ANGLE (NVIDIA)', 'Pantalla: 2560×1440 · escala 1,5']);
  assert.deepEqual(clientLines({ ua: 'Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0' }), ['Interfaz: navegador (Firefox 140)']);
  assert.deepEqual(clientLines({ ua: 'Mozilla/5.0 (Macintosh) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/19.1 Safari/605.1.15' }), ['Interfaz: navegador (Safari 19.1)']);
});

const { snapDelay, waitForPose, photoFileName } = await web('fotos.js');
const { SCENES, PHOTO_POSES } = await web('photo.js');
const poses = PHOTO_POSES.map((p) => p.id).filter(Boolean);
const gestureTable = (await web('avatar/gestures.js')).GESTURES;   // la tabla completa se carga más abajo

await prueba('Fotos que te manda: las mismas poses y fondos que el servidor, y la foto a mitad del gesto', async () => {
  const py = await text('companion/prompt.py');
  const tuple = (name) => [...py.match(new RegExp(`${name} = \\(([^)]*)\\)`))[1].matchAll(/"([^"]+)"/g)].map((m) => m[1]);
  assert.deepEqual(tuple('PHOTO_POSES'), poses);
  assert.deepEqual(tuple('PHOTO_SCENES'), Object.keys(SCENES).filter((k) => k !== 'auto'));
  for (const p of poses) assert.ok(gestureTable[p], `la pose ${p} no es un gesto`);
  assert.equal(snapDelay('paz'), Math.round(gestureTable.paz.dur * 500));
  assert.equal(snapDelay('no-existe'), 600);
  for (const p of poses) assert.ok(snapDelay(p) >= 400 && snapDelay(p) <= 2500);
  const at = new Date(Date.UTC(2026, 11, 5, 9, 30, 0));
  assert.equal(photoFileName('Mika', at), 'mika-foto-2026-12-05-09-30-00.png');
  assert.equal(photoFileName('Él Ñandú', at), 'el-nandu-foto-2026-12-05-09-30-00.png');
  assert.equal(photoFileName('', at), 'companion-foto-2026-12-05-09-30-00.png');
});

await prueba('Fotos que te manda: espera a la pose en el reloj del personaje, con tope', async () => {
  const goal = snapDelay('paz') / 1000;
  const av = { gestures: [{ name: 'paz', t: 0 }] };
  let frames = 0;
  const clock = setInterval(() => { frames++; av.gestures = [...av.gestures]; av.gestures[0].t += goal / 4; }, 5);
  await waitForPose(av, 'paz', 3000, 2);                       // a pocos cuadros por segundo, espera a los cuatro
  clearInterval(clock);
  assert.ok(av.gestures[0].t >= goal && frames >= 4, `t=${av.gestures[0].t} cuadros=${frames}`);
  let t0 = Date.now();
  await waitForPose({ gestures: [{ name: 'paz', t: 0 }] }, 'paz', 60, 5);   // su reloj no avanza: el tope
  assert.ok(Date.now() - t0 >= 50);
  t0 = Date.now();
  await waitForPose({ gestures: [] }, 'paz', 3000, 5);        // el gesto ya terminó: no espera
  assert.ok(Date.now() - t0 < 40);
});

const { thoughtMs } = await web('pensamientos.js');

await prueba('Pensamientos: la burbuja dura más cuanto más larga, entre 4 y 9 s', () => {
  assert.equal(thoughtMs(''), 4000);
  assert.equal(thoughtMs('qué nervios'), 4000);
  assert.equal(thoughtMs('ojalá se quede un rato más hoy'), 5650);
  assert.equal(thoughtMs('palabra '.repeat(40)), 9000);
  assert.equal(thoughtMs(null), 4000);
});

await prueba('Resumen y pensamientos: sin un servidor que los guarde (teléfono, Companion Live) no salen', async () => {
  const els = {};
  const el = (id, props = {}) => (els[id] = { id, hidden: false, checked: false, value: '', textContent: '', ...props });
  const before = globalThis.document;
  globalThis.document = { getElementById: (id) => els[id] || null, activeElement: null,
    body: { classList: { add() {}, remove() {} } } };
  try {
    // Como en index.html: el interruptor del resumen empieza encendido y la tarjeta, oculta.
    el('morning-briefing', { checked: true });
    el('briefing-extra', { hidden: true });
    const { initBriefing } = await web('resumen.js');
    const brief = initBriefing();
    brief.applyConfig({ cloud_only: false });                 // la del teléfono: sin morning_briefing ni briefing
    assert.equal(els['briefing-extra'].hidden, true);
    brief.applyConfig({ morning_briefing: true, briefing: { city: '', has_calendar: false } });
    assert.equal(els['briefing-extra'].hidden, false);
    brief.applyConfig({ morning_briefing: false, briefing: { city: '', has_calendar: false } });
    assert.equal(els['briefing-extra'].hidden, true);
    brief.applyConfig({ morning_briefing: true });            // una respuesta sin `briefing` no la esconde
    assert.equal(els['briefing-extra'].hidden, false);

    el('thoughts-on');
    el('thoughts-row', { hidden: true });
    const thoughts = (await web('pensamientos.js')).initThoughts();
    thoughts.applyConfig({ cloud_only: false });
    assert.equal(els['thoughts-row'].hidden, true);
    thoughts.applyConfig({ thoughts: true });
    assert.equal(els['thoughts-row'].hidden, false);
    assert.equal(els['thoughts-on'].checked, true);
  } finally {
    globalThis.document = before;
  }
});

// ---------------------------------------------------------------- tablas del personaje
const { Pose, BONES, mirrorPose } = await web('avatar/pose.js');
const { ARMS, HANDS, TALK } = await web('avatar/hands.js');
const { EMOTIONS, EMO_STYLE, EMO_AMP } = await web('avatar/emotions.js');
const { GESTURES, DANCES, IDLE_GESTURES, HOBBIES } = await web('avatar/gestures.js');
const { ACTIVITIES } = await web('avatar/activities.js');
const { envelope } = await web('avatar/util.js');
const { ClipLib, Layer, applyLayer, decodeClipsBin } = await web('clips.js');

// Las listas de companion/prompt.py (lo que el modelo puede escribir en [emo:…] y [gesto:…]).
const promptPy = await text('companion/prompt.py');
function pyList(name) {
  const m = promptPy.match(new RegExp(`^${name} = \\[([\\s\\S]*?)\\]`, 'm'));
  assert.ok(m, `no encuentro ${name} en prompt.py`);
  return [...m[1].replace(/#.*$/gm, '').matchAll(/"([^"]+)"/g)].map((x) => x[1]);
}
// Las claves de una tabla `const NOMBRE = { … };` de un archivo que no se puede importar aquí (usa three.js).
function jsKeys(src, name, keyRe = /^ {2}([a-z_]\w*)\s*[:(]/gm) {
  const start = src.search(new RegExp(`const ${name} = \\{`));
  assert.ok(start >= 0, `no encuentro ${name}`);
  const block = src.slice(start, src.indexOf('\n};', start));
  return [...block.matchAll(keyRe)].map((x) => x[1]);
}
const same = (a, b, msg) => assert.deepEqual([...new Set(a)].sort(), [...new Set(b)].sort(), msg);

const PY_EMOTIONS = pyList('EMOTIONS');
const PY_GESTURES = pyList('GESTURES');
const orbJs = await text('web/js/orb.js');
const effectsJs = await text('web/js/effects.js');
const DRAW = jsKeys(effectsJs, 'DRAW', /^ {2}([a-z]\w*)\(g\)/gm);

await prueba('cada emoción del modelo está en el 3D, en la esfera y en los efectos (y ninguna de más)', () => {
  assert.ok(PY_EMOTIONS.length >= 10);
  same(Object.keys(EMOTIONS), PY_EMOTIONS, 'web/js/avatar/emotions.js');
  same(jsKeys(orbJs, 'FEEL'), PY_EMOTIONS, 'FEEL de web/js/orb.js');
  same(jsKeys(effectsJs, 'FEELINGS'), PY_EMOTIONS, 'FEELINGS de web/js/effects.js');
  for (const e of [...Object.keys(EMO_STYLE), ...Object.keys(EMO_AMP)]) assert.ok(e in EMOTIONS, `EMO_STYLE/EMO_AMP: ${e}`);
});

await prueba('cada gesto del modelo tiene su animación (y los internos empiezan por «_»)', () => {
  assert.ok(PY_GESTURES.length >= 10);
  same(Object.keys(GESTURES).filter((g) => !g.startsWith('_')), PY_GESTURES, 'web/js/avatar/gestures.js');
  for (const g of [...IDLE_GESTURES, ...HOBBIES]) assert.ok(g in GESTURES, `IDLE_GESTURES/HOBBIES: ${g}`);
  for (const [name, def] of Object.entries(GESTURES)) {
    assert.ok(Number.isFinite(def.dur) && def.dur > 0, `${name}: dur`);
    assert.equal(typeof def.run, 'function', `${name}: run`);
  }
});

await prueba('las posturas, manos, efectos y gestos a los que se refiere el código existen', async () => {
  const files = ['avatar.js', 'main.js', 'avatar/emotions.js', 'avatar/gestures.js', 'avatar/activities.js', 'avatar/hands.js', 'avatar/pose.js'];
  const src = (await Promise.all(files.map((f) => text(`web/js/${f}`)))).join('\n');
  const refs = (re) => [...new Set([...src.matchAll(re)].map((x) => x[1]))];
  const missing = (list, table) => list.filter((x) => !(x in table));
  assert.deepEqual(missing(refs(/ARMS\.([A-Za-z_]\w*)/g), ARMS), [], 'ARMS');
  assert.deepEqual(missing(refs(/TALK\.([A-Za-z_]\w*)/g), TALK), [], 'TALK');
  assert.deepEqual(missing(refs(/\bhs: '(\w+)'/g), HANDS), [], 'HANDS (hs)');
  assert.deepEqual(missing(refs(/\.hand\([^,()]+, '(\w+)'/g), HANDS), [], 'HANDS (hand)');
  assert.deepEqual(missing(refs(/playGesture\('(\w+)'/g), GESTURES), [], 'GESTURES (playGesture)');
  const kinds = [...refs(/\.burst\('(\w+)'/g), ...[...effectsJs.matchAll(/(?:burst|stream): \['(\w+)'|hold: '(\w+)'/g)].map((x) => x[1] || x[2])];
  assert.deepEqual(kinds.filter((k) => !DRAW.includes(k)), [], 'DRAW de effects.js');
});

await prueba('las poses se escriben para el brazo izquierdo: el derecho es su reflejo', () => {
  for (const [name, arm] of Object.entries(ARMS)) {
    const l = new Pose(), r = new Pose();
    l.arm('left', arm);
    mirrorPose(l);
    r.arm('right', arm);
    for (const b of BONES) assert.deepEqual(l.r[b].map((v) => +v.toFixed(12) || 0), r.r[b].map((v) => +v.toFixed(12) || 0), `${name} · ${b}`);
  }
});

await prueba('reflejar dos veces deja la pose como estaba', () => {
  const p = new Pose();
  BONES.forEach((b, i) => { p.r[b] = [Math.sin(i + 1), Math.cos(i * 2.3), Math.sin(i * 0.7) - 0.3]; });
  p.shift = 0.04;
  const before = JSON.stringify(p.r);
  mirrorPose(p);
  assert.notEqual(JSON.stringify(p.r), before);
  mirrorPose(p);
  assert.equal(JSON.stringify(p.r), before);
  assert.equal(p.shift, 0.04);
});

// Un personaje de mentira con lo que las tablas leen del de verdad (web/js/avatar.js): lo justo para correrlas.
function fakeAvatar(lib) {
  const layers = {};
  const layer = (name, mask = {}) => layers[name] || (layers[name] = new Layer(name, { mask }));
  return {
    lib, hipsY: 0.9, faceX: null, walkPhase: 0.7, emoAge: 0.4, spinYaw: 0.5, musicBpm: 0, sleepAsked: false,
    workW: { read: 0.4, type: 0.3, click: 0.2, scroll: 0.1 },
    stanceW: { stand: 0.4, crouch: 0.3, kneel: 0.2, reach: 0.1 },
    stateW: { idle: 0.4, listening: 0.1, thinking: 0.2, speaking: 0.3 },
    act: { name: 'none', opts: {}, t: 0 },
    effects: { burst() {} },
    _L: {
      fall: new Layer('jump_loop'), crouch: new Layer('crouch'), kneel: new Layer('kneel_work'),
      fold: new Layer('fold_arms'), land: new Layer('jump_land'),
    },
    _hob(name, mask) { return this.lib && this.lib.has(name) ? layer(name, mask) : null; },
    _styled(p, kind, w, at) {
      const c = this.lib && this.lib.clips[kind];
      if (!c) return;
      const L = layer(kind);
      L.t = (((at % c.cycles) + c.cycles) % c.cycles) * (c.dur / c.cycles);
      applyLayer(p, this.lib, L, w, this.hipsY);
    },
    _notes() {},
    _rpsPose(p, t, w, shape) { p.arm('right', { u: [-0.6, -0.25, -1.0], l: [0, -1.5, 0], hs: shape }, w); },
    _drinkShow: 0, _dance: null, _danceT: 0,
  };
}

function notFinite(p) {
  const bad = [];
  const walk = (v, path) => {
    if (typeof v === 'number') { if (!Number.isFinite(v)) bad.push(path); }
    else if (Array.isArray(v) || ArrayBuffer.isView(v)) Array.from(v).forEach((x, i) => walk(x, `${path}[${i}]`));
    else if (v && typeof v === 'object') for (const [k, x] of Object.entries(v)) walk(x, `${path}.${k}`);
  };
  walk(p, 'p');
  return bad;
}

const bin = await readFile(new URL('web/anim/clips.bin', root));
const clips = new ClipLib(decodeClipsBin(bin.buffer.slice(bin.byteOffset, bin.byteOffset + bin.byteLength)));

await prueba('las animaciones grabadas se leen y traen las que usan las tablas', () => {
  assert.ok(Object.keys(clips.clips).length >= 10);
  for (const name of ['dance', 'walk', 'jump_land', 'jump_loop', 'fold_arms', 'crouch']) assert.ok(clips.has(name), name);
});

for (const [label, lib] of [['sin animaciones grabadas', null], ['con las animaciones grabadas', clips]]) {
  await prueba(`cada gesto corre de principio a fin sin NaN (${label})`, () => {
    for (const [name, def] of Object.entries(GESTURES)) {
      for (const side of [1, -1]) {
        const a = fakeAvatar(lib), p = new Pose();
        for (let i = 0; i <= 12; i++) {
          const t = (def.dur * i) / 12;
          p.reset();
          def.run(p, t, envelope(t, def.dur), side, a);
          const bad = notFinite(p);
          assert.deepEqual(bad, [], `${name} (lado ${side}, t=${t.toFixed(2)})`);
        }
      }
    }
    for (const [name, dance] of Object.entries(DANCES)) {
      if (name === 'clip' && !lib) continue;                   // el baile grabado solo se elige si está
      const a = fakeAvatar(lib), p = new Pose();
      for (let t = 0; t < 4; t += 0.37) { p.reset(); dance(p, t, 1, 1, a); assert.deepEqual(notFinite(p), [], `baile ${name}`); }
    }
  });

  await prueba(`cada emoción y cada actividad corren sin NaN (${label})`, () => {
    for (const [name, emo] of Object.entries(EMOTIONS)) {
      if (emo.head) assert.ok(emo.head.length === 3 && emo.head.every(Number.isFinite), `${name}: head`);
      assert.equal(typeof emo.face, 'object', `${name}: face`);
      if (!emo.body) continue;
      const a = fakeAvatar(lib), p = new Pose();
      for (const t of [0, 0.3, 1.1, 2.6, 7.9]) {
        a.emoAge = t;
        p.reset();
        emo.body(p, t, 1, a);
        assert.deepEqual(notFinite(p), [], `emoción ${name} (t=${t})`);
      }
    }
    for (const [name, act] of Object.entries(ACTIVITIES)) {
      for (const opts of [{}, { side: -1 }, { point: true }]) {           // point: trabajar con la mano de puntero
        const a = fakeAvatar(lib), p = new Pose();
        for (const t of [0, 0.4, 1.3, 3.1, 9.7]) {
          a.act = { name, opts, t };
          p.reset();
          act(p, t, 1, a);
          assert.deepEqual(notFinite(p), [], `actividad ${name} (t=${t})`);
        }
      }
    }
  });
}

console.log(fallos ? `\n${fallos} pruebas fallaron` : '\nTodas bien');
process.exit(fallos ? 1 : 0);
