// Recostada (LEAN) y las actividades largas de la mascota de escritorio: andar, que la lleven, caer, sentarse y
// trabajar en una ventana.
// Sale de avatar.js (5 dic 2026), que lo importa.

import { applyLayer } from '../clips.js';
import { ARMS } from './hands.js';
import { SIDES } from './pose.js';
import { lerp } from './util.js';

// Recostada (lean, 17 nov 2026): se sienta y se recuesta (la animación de levantarse del suelo, al revés, parada en
// LEAN.base), con una pierna estirada y la otra doblada, y mira una tablet o un móvil; con el rato le entra sueño,
// baja la pantalla al pecho y se duerme. Flotando lo hace en una esquina de la pantalla, con la espalda contra el
// borde (desktop/pet.js la lleva). Los valores se pueden tocar en vivo: (await import('/js/avatar.js')).LEAN.
export const LEAN = {
  base: 0.28,                      // instante de lay_up: recostada sobre la espalda con las rodillas dobladas
  watch: [70, 110],                // segundos mirando la pantalla antes de que le entre sueño
  drowsy: 25,                      // segundos cabeceando con la pantalla en la mano
  legOut: [0.75, 0, 0], kneeOut: [-1.6, 0, 0],    // la pierna estirada (izquierda), sumado a la animación
  legSide: -0.05,                  // la tendida apunta recta hacia delante (hacia su lado se acercaba a la cámara y parecía levantada)
  legReach: 0.88,                  // y no del todo estirada: la rodilla algo levantada (del todo, a 0,97, se veía rígida)
  // Apoyada sobre un codo (17 nov 2026, imagen de referencia del usuario): se gira sobre el costado que queda lejos de
  // la cámara y se apoya en ese codo; la pierna de ese lado, casi estirada en el suelo; la otra, con la rodilla alta y
  // el pie apoyado. Escrito para apoyarse en el costado IZQUIERDO; para el derecho se refleja.
  roll: { hips: [0, 0.1, -0.35], spine: [0, 0.08, -0.08], chest: [0, 0.04, -0.04] },
  prop: { u: [0.1, 0.3, -1.25], l: [0, -1.6, 0], h: [-0.3, 0, 0.2], hs: 'relax' },    // punto de partida del brazo de apoyo
  topLeg: { up: [0, 0, 0], lo: [0, 0, 0] },
  // Puntos del IK (en largos de pierna): la pantalla delante del pecho, las manos a sus lados, el codo de apoyo hacia el
  // suelo detrás, y el pie de la pierna alta junto a la rodilla de la otra.
  ik: { screenFwd: 0.3, screenUp: 0.22, handGap: 0.07, elbowOut: 0.32, elbowDown: 0.55, elbowBack: 0.12,
    footBeside: 0.12, footBack: -0.22, kneeUp: 1.0 },      // footBack < 0: el pie, por delante de la rodilla
  hold: { u: [-0.55, -0.45, -1.05], l: [0, -2.05, 0], h: [-0.45, 0, 0.1], hs: 'relax' },        // tablet con las dos manos
  phone: { u: [-0.6, -0.25, -1.0], l: [0, -2.25, 0], h: [-0.3, 0, 0.15], hs: 'relax' },         // móvil con la derecha
  rest: { u: [-0.45, -0.6, -1.15], l: [0, -1.25, 0], h: [0.2, 0, 0], hs: 'relax' },          // manos al pecho, dormida
  head: 0.32,                      // mirar hacia abajo, a la pantalla
  yaw: 1.15,                       // casi de perfil, como la referencia (se le ve la cara), con la espalda hacia la pared
  shift: 0.05,                     // flotando: centra el cuerpo recostado en la ventana (la espalda, cerca del borde)
  rise: 0.07,                      // flotando: todo el cuerpo algo más arriba, para que la pierna tendida no se corte (m)
  lift: 0.12,                      // sube la cadera (en alturas de cadera): la animación la deja a ~3 cm del suelo y
                                   // el trasero y el arranque de faldas y abrigos atravesaban el suelo (el hueso va a ~10 cm)
  // Posturas (17 nov 2026, «más posiciones… y animaciones en las que se queda dormida»). Cada una: instante de lay_up
  // despierta (base) y dormida (sleepBase), giro, si estira una pierna (extend) o planta los dos pies, dónde sostiene la
  // pantalla (screen: desde chest o head, en largos de pierna), dónde quedan pantalla y manos dormida (rest), y la
  // cabeza (head despierta, sleepHead dormida). float: false = no cabe en la ventana flotante.
  variants: {
    // Apoyada en un codo (la de la referencia). Al dormirse se desliza hasta quedar tumbada, con la pantalla al pecho.
    codo: { base: 0.28, sleepBase: 0.1, yaw: 1.15, roll: 1, extend: true, raise: 'low', screen: { from: 'chest', fwd: 0.3, up: 0.22 },
      rest: { from: 'chest', fwd: 0.1, up: 0.0 }, head: 0.32, sleepHead: [0.12, 0.22], float: true },
    // Sentada con la espalda contra el borde y las rodillas dobladas, la tablet sobre las rodillas. Al dormirse abraza
    // las rodillas y apoya la cabeza en ellas.
    rodillas: { base: 0.62, sleepBase: 0.62, yaw: 0.95, roll: 0, extend: false, raise: 'both', knees: 0.3,
      screen: { from: 'chest', fwd: 0.38, up: 0.06 }, rest: { from: 'knees', fwd: -0.1, up: 0.04 }, head: 0.35,
      sleepHead: [0.55, 0.1], float: true },
    // Tumbada boca arriba con las rodillas dobladas y el móvil sobre la cara. Al dormirse lo deja en el pecho y ladea
    // la cabeza. Tumbada a lo largo no cabe en la ventana flotante.
    tumbada: { base: 0.02, sleepBase: 0.0, yaw: 1.3, roll: 0, extend: false, raise: 'both', knees: 0.42,
      screen: { from: 'head', fwd: 0.04, up: 0.34 }, rest: { from: 'chest', fwd: 0.06, up: 0.05 }, head: -0.1,
      sleepHead: [0.0, 0.35], float: false, phoneBoth: true },
  },
};

// ---------------------------------------------------------------- mascota de escritorio (solo flotando)
// Actividades largas que pone desktop/pet.js: andar, que la lleven en brazos, caer, sentarse sobre una ventana y
// trabajar de espaldas en una ventana (las acciones «controlar»). run(p, t, w, a): w = cuánto está dentro.
export const WORK_POSE = { u: [-0.5, -0.35, -1.12], l: [0, -1.35, 0], h: [0.25, 0, 0], c: 0.35 };     // manos al teclado
export const WALK_HZ = 0.95;             // ciclos de marcha por segundo (dos pasos por ciclo)
export const ACTIVITIES = {
  // Andar (16 nov 2026, revisado): ciclo de marcha de verdad. La pierna que avanza dobla la rodilla en el aire y
  // apoya primero el talón; la cadera gira con ella y cae un poco del lado que va en el aire; el tronco gira al
  // revés, la cabeza se queda estable y los brazos oscilan al contrario que las piernas, doblando el codo al ir
  // hacia delante. El cuerpo baja cuando las dos piernas están abiertas y sube al pasar sobre la de apoyo.
  walk(p, t, w, a) {
    // Con las animaciones grabadas (17 nov 2026), el ciclo de marcha de verdad, al ritmo de WALK_HZ.
    // Con 100STYLE, el estilo de andar va con la emoción y la personalidad (alegre, triste, tímido…).
    if (a.lib && a.lib.has('walk')) {
      a._styled(p, 'walk', w, a.walkPhase / (Math.PI * 2));
      // Estilo anime: pisa más hacia la línea del centro (rodillas juntas) y la cadera se mece algo más. La marcha
      // de Quaternius es de personaje de acción y lo necesita entero; las de 100STYLE (gente real), solo un toque.
      const s = Math.sin(a.walkPhase), k = a.lib.has('walk_neutro') ? 0.35 : 1;
      for (const [side, z] of [['left', 1], ['right', -1]]) {
        const r = p.r[side + 'UpperLeg'];
        r[2] = lerp(r[2], r[2] * 0.35 - 0.045 * z, w * k);
      }
      p.add('hips', [0, 0.05 * s, 0.03 * Math.cos(a.walkPhase)], w * k);
      p.add('spine', [0, -0.04 * s, 0], w * k);
      p.add('head', [-0.03, 0, 0], w);
      return;
    }
    const ph = a.walkPhase, s = Math.sin(ph), c = Math.cos(ph);
    const swingL = Math.max(0, c), swingR = Math.max(0, -c);              // qué pierna va por el aire
    p.both(ARMS.rest, w);
    p.add('leftUpperLeg', [-0.36 * s - 0.06 - 0.12 * swingL, 0, 0.02], w);
    p.add('rightUpperLeg', [0.36 * s - 0.06 - 0.12 * swingR, 0, -0.02], w);
    p.add('leftLowerLeg', [0.08 + 0.85 * Math.pow(swingL, 1.6) + 0.1 * Math.max(0, s) * (1 - swingL), 0, 0], w);
    p.add('rightLowerLeg', [0.08 + 0.85 * Math.pow(swingR, 1.6) + 0.1 * Math.max(0, -s) * (1 - swingR), 0, 0], w);
    // Tobillo: talón delante (punta arriba) al apoyar, punta abajo al despegar.
    p.add('leftFoot', [-0.18 * Math.max(0, s) + 0.32 * Math.max(0, -s) * (1 - swingL) + 0.15 * swingL, 0, 0], w);
    p.add('rightFoot', [-0.18 * Math.max(0, -s) + 0.32 * Math.max(0, s) * (1 - swingR) + 0.15 * swingR, 0, 0], w);
    p.add('hips', [0.02, 0.1 * s, 0.045 * c], w);
    p.shift += 0.012 * c * w;
    p.add('spine', [0.05, -0.08 * s, -0.03 * c], w);
    p.add('chest', [0, -0.06 * s, 0], w);
    p.add('neck', [0, 0.06 * s, 0.01 * c], w);
    p.add('head', [-0.02, 0.05 * s, 0.015 * c], w);
    p.add('leftUpperArm', [0.34 * s, 0, 0.04], w);                       // los brazos, al revés que las piernas
    p.add('rightUpperArm', [-0.34 * s, 0, -0.04], w);
    p.add('leftLowerArm', [0, -0.18 - 0.4 * Math.max(0, -s), 0], w);       // el codo se dobla al ir hacia delante
    p.add('rightLowerArm', [0, 0.18 + 0.4 * Math.max(0, s), 0], w);
    p.add('leftHand', [0.1 * s, 0, 0], w);
    p.add('rightHand', [-0.1 * s, 0, 0], w);
    p.curl.left = p.curl.left + (0.4 - p.curl.left) * w;
    p.curl.right = p.curl.right + (0.4 - p.curl.right) * w;
    p.lift += (0.006 - 0.016 * Math.abs(s)) * w;
  },
  carried(p, t, w) {                                  // en brazos: las piernas cuelgan y se balancean
    const sw = Math.sin(t * 2.3);
    p.both({ u: [-0.2, -0.05, -0.7], l: [0, -0.6, 0], h: [0, 0, 0.1], c: 0.25, sp: 0.4 }, w);
    p.shoulders(0.24, w);
    p.add('leftUpperLeg', [-0.2 + 0.2 * sw, 0, 0.14 + 0.05 * sw], w);
    p.add('rightUpperLeg', [-0.2 - 0.2 * sw, 0, -0.14 + 0.05 * sw], w);
    p.add('leftLowerLeg', [0.4 + 0.18 * sw, 0, 0], w);
    p.add('rightLowerLeg', [0.4 - 0.18 * sw, 0, 0], w);
    p.add('leftFoot', [0.35, 0, 0], w);
    p.add('rightFoot', [0.35, 0, 0], w);
    p.add('head', [0.05, 0, 0.06 * Math.sin(t * 1.1)], w);
    p.add('spine', [-0.03, 0, 0.03 * sw], w);
  },
  fall(p, t, w, a) {                                  // cayendo o de viaje por el aire
    const fl = Math.sin(t * 9);
    const clip = a.lib && a.lib.has('jump_loop');
    if (clip) { a._L.fall.t = t; applyLayer(p, a.lib, a._L.fall, w, a.hipsY); }
    p.both(ARMS.startle, w * (clip ? 0.6 : 1));
    p.both({ u: [0.1 * fl, 0, 0.35] }, w, 'add');
    if (!clip) for (const side of SIDES) {
      p.add(side + 'UpperLeg', [-0.5, 0, 0], w);
      p.add(side + 'LowerLeg', [0.9, 0, 0], w);
    }
    p.add('head', [-0.12, 0, 0], w);
  },
  // Sentada en el borde de una ventana, de costado (16 nov 2026: de frente, con los muslos hacia la cámara, la falda
  // y la chaqueta atravesaban las piernas). El cuerpo gira (yaw, ver _petTick), la cabeza se vuelve hacia ti, las
  // manos se apoyan en el borde, un poco por detrás, y las piernas cuelgan juntas columpiándose.
  sit(p, t, w, a) {
    const k = Math.sin(t * 1.3), side = (a.act.opts && a.act.opts.side) || 1;
    // Muslos algo caídos (no horizontales): con faldas y vestidos largos, la tela atravesaba las piernas.
    p.add('leftUpperLeg', [-1.02, 0, 0.02], w);
    p.add('rightUpperLeg', [-1.02, 0, -0.02], w);
    p.add('leftLowerLeg', [1.05 + 0.15 * k, 0, 0], w);
    p.add('rightLowerLeg', [1.05 - 0.15 * k, 0, 0], w);
    p.add('leftFoot', [0.35, 0, 0], w);
    p.add('rightFoot', [0.35, 0, 0], w);
    p.both({ u: [0.26, -0.06, -1.36], l: [0, -0.2, 0], h: [0.8, 0, 0.05], c: 0.3, sp: 0.4 }, w);  // manos en el borde, detrás
    p.add('spine', [-0.08, 0, 0], w);
    p.add('chest', [-0.03, 0, 0], w);
    p.add('neck', [0, -0.22 * side, 0], w);
    p.add('head', [0.02, -0.42 * side, 0.04 * side], w);
  },
  work(p, t, w, a) {                                  // de espaldas, trabajando en la ventana
    if (a.act.opts && a.act.opts.point) return pointerWork(p, t, w, a);
    const m = a.workW;
    p.add('spine', [0.1, 0, 0], w);
    p.add('head', [0.1, 0.12 * Math.sin(t * 0.8) * m.read, 0], w);
    p.both(WORK_POSE, w);
    const tap = (ph) => 0.28 * Math.max(0, Math.sin(t * 15 + ph));
    p.add('leftHand', [tap(0), 0, 0], w * m.type);
    p.add('rightHand', [tap(Math.PI * 0.8), 0, 0], w * m.type);
    p.add('leftLowerArm', [0, -0.08 * Math.sin(t * 7.5), 0], w * m.type);
    p.arm('right', { u: [-1.2, -0.05, -1.02], l: [0, -0.22, 0], h: [0, 0, 0], c: 0.85, ix: 1 }, w * Math.max(m.click, m.scroll));
    p.add('rightLowerArm', [0, -0.25 * Math.max(0, Math.sin(t * 6)), 0], w * m.click);       // toca la pantalla
    p.add('rightUpperArm', [0.2 * Math.sin(t * 3.2), 0, 0], w * m.scroll);                  // arrastra arriba y abajo
  },
};
export const ACT_NAMES = Object.keys(ACTIVITIES);
export const STANCES = ['stand', 'crouch', 'kneel', 'reach'];

// Trabajar «con la mano de puntero» (16 nov 2026, flotando): desktop/pet.js lleva la ventana para que su mano
// derecha quede sobre el punto que maneja cada paso; aquí la postura según dónde está ese punto en la pantalla:
// de pie, en cuclillas o de rodillas si está abajo, estirándose de puntillas si está arriba. De espaldas a ti.
// Con la mano: tocar (click), teclear (type), deslizar (scroll) o mirar (read).
function pointerWork(p, t, w, a) {
  const m = a.workW, s = a.stanceW, legLen = a.hipsY || 0.9;
  // Piernas y altura de la cadera de cada postura: con las animaciones grabadas, las de agacharse y arrodillarse
  // (17 nov 2026); si no, las escritas aquí.
  const C = a.lib && a.lib.has('crouch') ? 1 : 0, K = a.lib && a.lib.has('kneel_work') ? 1 : 0;
  if (C && s.crouch > 0.01) { a._L.crouch.t = a.act.t; applyLayer(p, a.lib, a._L.crouch, w * s.crouch, a.hipsY); }
  if (K && s.kneel > 0.01) { a._L.kneel.t = a.act.t; applyLayer(p, a.lib, a._L.kneel, w * s.kneel, a.hipsY); }
  const cr = s.crouch * (1 - C), kn = s.kneel * (1 - K);
  for (const [side, z] of [['left', 1], ['right', -1]]) {
    p.add(side + 'UpperLeg', [-1.85 * cr - 0.08 * kn, 0, 0.28 * z * cr + 0.06 * z * kn], w);
    p.add(side + 'LowerLeg', [2.35 * cr + 1.75 * kn, 0, 0], w);
    p.add(side + 'Foot', [-0.5 * cr + 0.75 * kn + 0.55 * s.reach, 0, 0], w);
  }
  p.lift += (-0.6 * cr - 0.5 * kn + 0.05 * s.reach) * legLen * w;
  p.add('spine', [0.28 * s.crouch + 0.1 * s.kneel - 0.1 * s.reach + 0.08 * s.stand, 0, 0], w);
  p.add('chest', [0.08 * s.crouch - 0.06 * s.reach, 0, 0], w);
  p.add('head', [0.12 - 0.35 * s.reach + 0.05 * s.crouch, 0.1 * Math.sin(t * 0.7) * m.read, 0], w);
  // Brazo izquierdo: apoyado en la rodilla agachada, o relajado / al teclado.
  p.arm('left', { u: [-0.7, -0.35, -1.05], l: [0, -1.0, 0], h: [0.3, 0, 0], c: 0.4 }, w * (s.crouch + s.kneel) * (1 - m.type));
  p.arm('left', ARMS.rest, w * (s.stand + s.reach) * (1 - m.type));
  p.arm('left', WORK_POSE, w * m.type);
  // Brazo derecho: estirado hacia el punto (más alto de puntillas, más bajo agachada), con el índice como puntero.
  const up = -1.25 - 0.95 * s.reach + 0.25 * (s.crouch + s.kneel);
  const point = { u: [up, -0.1, -0.95 + 0.2 * s.reach], l: [0, -0.12, 0], h: [0.1, 0, 0], c: 0.85, ix: 1 };
  p.arm('right', point, w * (1 - m.type));
  p.arm('right', WORK_POSE, w * m.type);
  const tap = Math.max(0, Math.sin(t * 7));
  p.add('rightLowerArm', [0, -0.35 * tap, 0], w * m.click);                      // toca
  p.add('rightHand', [0.35 * tap, 0, 0], w * m.click);
  p.add('rightUpperArm', [0.22 * Math.sin(t * 3.4), 0, 0], w * m.scroll);       // desliza arriba y abajo
  const key = (ph) => 0.3 * Math.max(0, Math.sin(t * 15 + ph));
  p.add('leftHand', [key(0), 0, 0], w * m.type);
  p.add('rightHand', [key(2.4), 0, 0], w * m.type);
}
