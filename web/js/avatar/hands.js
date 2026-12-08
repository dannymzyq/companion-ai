// Manos y brazos: posturas de mano con cada dedo, posturas de brazo con nombre y los gestos al hablar.
// Sale de avatar.js (5 dic 2026), que lo importa.

// ---------------------------------------------------------------- posturas de mano (17 nov 2026)
// Cada dedo por separado (0 estirado · 1 cerrado; en el pulgar, 0 al lado y 1 sobre la palma). Ideas de los gestos
// de TalkingHead (MIT, met4citizen: ok, pulgar arriba, señalar); los valores son propios, para el esqueleto de VRM.
// sp = separación en abanico; fan = abanico propio de algún dedo (la V de la paz).
export const FIVE = ['Thumb', 'Index', 'Middle', 'Ring', 'Little'];
export const HANDS = {
  relax: { Thumb: 0.3, Index: 0.2, Middle: 0.3, Ring: 0.4, Little: 0.5 },
  grace: { Thumb: 0.12, Index: 0.02, Middle: 0.14, Ring: 0.26, Little: 0.4, sp: 0.4 },          // mano suave, de anime
  open: { Thumb: -0.1, Index: -0.08, Middle: -0.06, Ring: -0.04, Little: 0, sp: 1 },
  fist: { Thumb: 0.85, Index: 1, Middle: 1, Ring: 1, Little: 1, sp: 0 },
  point: { Thumb: 0.75, Index: -0.05, Middle: 0.95, Ring: 1, Little: 1, sp: 0 },
  ok: { Thumb: 0.85, Index: 0.72, Middle: -0.05, Ring: 0.06, Little: 0.14, sp: 0.7 },
  pinch: { Thumb: 0.85, Index: 0.55, Middle: 0.45, Ring: 0.55, Little: 0.62, sp: 0.1 },             // precisar algo al hablar
  thumb: { Thumb: -0.15, Index: 1, Middle: 1, Ring: 1, Little: 1, sp: 0 },
  peace: { Thumb: 0.9, Index: -0.05, Middle: -0.05, Ring: 1, Little: 1, sp: 0, fan: { Index: -1.8, Middle: 1.4 } },
};
// Cascada natural: aunque la mano entera se cierre igual, el índice va algo más abierto y el meñique más cerrado.
export const CASCADE = { Index: -0.07, Middle: 0, Ring: 0.06, Little: 0.12 };
// Cada dedo llega a su ritmo (el índice primero, el meñique el último): la mano no se mueve como un bloque.
export const FINGER_RATE = { Thumb: 12, Index: 14, Middle: 11.5, Ring: 10, Little: 8.5 };
export const FINGER_SEED = { Thumb: 31, Index: 32, Middle: 33, Ring: 34, Little: 35 };
// Oposición del pulgar (pinza, OK, puño): cuánto gira, por eje, lo que pasa de 0,5 de cierre (medido con primeros
// planos: en Y negativo cruza hacia la punta del índice; en Z lo pasaría por encima de los dedos).
export const THUMB = { x: 0, y: -2.4, z: 0, zd: 1 };

// ---------------------------------------------------------------- posturas de brazos
export const ARMS = {
  rest:    { u: [0.05, -0.12, -1.27], l: [0, -0.36, 0], h: [0, 0, -0.06], c: 0.3 },     // colgando, codo algo doblado
  ready:   { u: [-0.06, -0.2, -1.22], l: [0, -0.75, 0], h: [0, 0, 0], c: 0.22 },       // antebrazos algo levantados
  explain: { u: [-0.24, -0.25, -1.18], l: [0, -1.4, 0], h: [-1.5, 0, 0.12], c: 0.1, sp: 0.5, hs: 'grace' }, // una mano delante, palma hacia arriba
  open:    { u: [-0.14, 0.02, -1.2], l: [0, -1.25, 0], h: [-0.7, 0, 0.16], c: 0.05, sp: 0.8, hs: 'open' },  // antebrazos delante, palmas abiertas
  chest:   { u: [-0.3, -0.5, -1.22], l: [0, -1.95, 0], h: [0.1, 0, 0.12], c: 0.18, sp: 0.3, hs: 'grace' },  // mano al propio pecho (no al hombro)
  point:   { u: [-0.42, -0.3, -1.16], l: [0, -1.55, 0], h: [0, 0, 0.12], c: 0.85, ix: 1, hs: 'point' },      // mano delante, índice arriba (contar)
  front:   { u: [-0.16, -0.55, -1.24], l: [0, -1.4, 0], h: [0, 0, 0.1], c: 0.35 },      // manos juntas delante
  guard:   { u: [-0.42, -0.6, -1.12], l: [0, -2.3, 0], h: [0, 0, 0.1], c: 0.75, hs: 'fist' },       // encogida, puños al pecho
  chin:    { u: [-0.55, 0, -1.05], l: [0, -2.0, 0], h: [0, 0, 0], c: 0.55 },            // mano a la barbilla
  fists:   { u: [0.12, -0.1, -1.31], l: [0, -0.45, 0], h: [0, 0, 0], c: 0.95, hs: 'fist' },         // brazos tensos, puños
  startle: { u: [-0.15, -0.2, -1.17], l: [0, -1.95, 0], h: [0, 0, 0], c: -0.1, sp: 1, hs: 'open' }, // manos arriba, dedos abiertos
  limp:    { u: [0.02, -0.2, -1.33], l: [0, -0.2, 0], h: [0, 0, -0.1], c: 0.4 },        // caídos, sin fuerza
};

// ---------------------------------------------------------------- gestos al hablar
// Mientras habla va encadenando estos gestos (uno cada pocos segundos) y los marca con el ritmo de la voz.
// run(p, side, w, beat, t): w = cuánto está «dentro» del gesto, beat = golpe de voz del momento.
export const TALK = {
  explica(p, side, w, beat) {
    p.arm(side, ARMS.explain, w);
    p.add(side + 'LowerArm', [0, (side === 'left' ? -1 : 1) * 0.2 * beat, 0], w);
    p.add('spine', [0, (side === 'left' ? -1 : 1) * 0.04, 0], w);
  },
  abre(p, side, w, beat) {
    p.both(ARMS.open, w);
    p.shoulders(0.05 + 0.04 * beat, w);
    p.add('head', [0, 0, 0.04], w);
  },
  pecho(p, side, w, beat) {
    p.arm(side, ARMS.chest, w);
    p.add('head', [0.04, 0, (side === 'left' ? 1 : -1) * 0.05], w);
    p.add('chest', [0.02 + 0.02 * beat, 0, 0], w);
  },
  cuenta(p, side, w, beat) {
    p.arm(side, ARMS.point, w);
    p.add(side + 'LowerArm', [0, (side === 'left' ? -1 : 1) * 0.22 * beat, 0], w);      // marca cada punto con el índice
    p.add(side + 'Hand', [-0.15 * beat, 0, 0], w);
    p.add('head', [-0.03, (side === 'left' ? 1 : -1) * 0.06, 0], w);
  },
  ambas(p, side, w, beat, t) {
    p.both(ARMS.explain, w);
    const s = 0.14 * Math.sin(t * 3.1);
    p.add('leftLowerArm', [0, -0.16 * beat + s, 0], w);
    p.add('rightLowerArm', [0, 0.16 * beat + s, 0], w);
  },
  // Precisar algo: la mano delante en pinza (pulgar con índice) o haciendo «OK», marcando el ritmo con la muñeca.
  precisa(p, side, w, beat) {
    p.arm(side, { u: [-0.3, -0.3, -1.15], l: [0, -1.6, 0], h: [-0.55, 0, 0.1], hs: side === 'left' ? 'ok' : 'pinch' }, w);
    p.add(side + 'Hand', [-0.3 * beat, 0, 0], w);
    p.add('head', [-0.02, (side === 'left' ? 1 : -1) * 0.04, 0], w);
  },
  encoge(p, side, w) {
    p.both(ARMS.open, w * 0.8);
    p.shoulders(0.16, w);
    p.add('head', [0, 0, (side === 'left' ? 1 : -1) * 0.1], w);
  },
};
export const TALK_NAMES = Object.keys(TALK);
