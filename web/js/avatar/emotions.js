// Cada emoción: cara, cabeza, mirada y cuerpo, y cómo anda y se mueve con ella. Una emoción nueva va también
// en companion/prompt.py y orb.js (y sus efectos en effects.js).
// Sale de avatar.js (5 dic 2026), que lo importa.

import { applyLayer } from '../clips.js';
import { ARMS } from './hands.js';

// ---------------------------------------------------------------- emociones
// Cara (expresiones VRM), cabeza, mirada y cuerpo. Los efectos visibles (rubor, corazones…) están en effects.js.
//   hands: la postura ocupa las manos, así que no gesticula al hablar · blink: parpadea más o menos seguido
export const EMOTIONS = {
  neutral:     { face: {} },
  // Pesos medidos con el modelo de VRoid: «happy» por encima de ~0,5 cierra los ojos y abre la boca del todo.
  feliz:       { face: { happy: 0.42 }, body(p, t, w) { p.add('chest', [-0.02, 0, 0], w); p.add('head', [0, 0, 0.03 * Math.sin(t * 1.6)], w); } },
  emocionada:  { face: { happy: 0.75 }, head: [-0.05, 0, 0], body(p, t, w, a) {
    p.both(ARMS.ready, w * 0.8);
    p.both({ l: [0, -0.5, 0], c: 0.8 }, w, 'add');
    p.lift += 0.012 * Math.abs(Math.sin(t * 5.2)) * w * (0.4 + 0.6 * a.stateW.speaking);
    p.shoulders(0.05, w);
  } },
  timida:      { face: { relaxed: 0.45 }, head: [0.14, 0.14, 0.05], gaze: [-0.25, -0.14], hands: true, body(p, t, w) {
    p.both(ARMS.front, w);
    p.shoulders(0.1, w);
    p.add('spine', [0.03, 0.06 * Math.sin(t * 0.9), 0], w);
    p.add('chest', [0.03, 0, 0], w);
  } },
  sonrojada:   { face: { relaxed: 0.5, happy: 0.2 }, head: [0.1, -0.12, -0.05], gaze: [0.22, -0.12], hands: true, body(p, t, w) {
    p.arm('left', ARMS.front, w);
    p.arm('right', ARMS.chest, w * 0.9);
    p.shoulders(0.08, w);
    p.add('hips', [0, 0.05 * Math.sin(t * 1.1), 0], w);
  } },
  triste:      { face: { sad: 0.8 }, head: [0.1, 0, 0.04], gaze: [0, -0.25], hands: true, blink: 0.7, body(p, t, w) {
    p.both(ARMS.limp, w);
    p.shoulders(-0.07, w);
    p.add('spine', [0.08, 0, 0], w);
    p.add('chest', [0.07, 0, 0], w);
    p.lift -= 0.012 * w;
  } },
  molesta:     { face: { angry: 0.7 }, head: [0.08, 0, -0.05], hands: true, body(p, t, w, a) {
    // Con las animaciones grabadas, se cruza de brazos; si no, puños apretados.
    if (a.lib && a.lib.has('fold_arms')) { a._L.fold.t = a.emoAge; applyLayer(p, a.lib, a._L.fold, w, a.hipsY); }
    else p.both(ARMS.fists, w);
    p.shoulders(0.06, w);
    p.add('spine', [0.04, 0, 0], w);
    p.add('chest', [-0.03, 0, 0], w);
  } },
  sorprendida: { face: { surprised: 0.65 }, head: [-0.09, 0, 0], blink: 0.4, body(p, t, w, a) {
    const jolt = Math.max(0, 1 - a.emoAge * 2.2);                 // respingo al sentirla
    p.both(ARMS.startle, w * (0.75 + 0.25 * jolt));
    p.shoulders(0.08 + 0.1 * jolt, w);
    p.add('spine', [-0.05 - 0.05 * jolt, 0, 0], w);
    p.lift += 0.02 * jolt * w;
  } },
  pensativa:   { face: { relaxed: 0.2 }, head: [-0.05, 0.12, 0.08], gaze: [0.3, 0.25], hands: true, body(p, t, w) {
    p.arm('right', ARMS.chin, w * 0.9);
    p.arm('left', ARMS.front, w * 0.5);
  } },
  carinosa:    { face: { relaxed: 0.5, happy: 0.25 }, head: [0.03, 0, 0.1], body(p, t, w) {
    p.add('hips', [0, 0.04 * Math.sin(t * 1.0), 0], w);
    p.add('spine', [0.02, 0, 0.02 * Math.sin(t * 1.0)], w);
  } },
  enamorada:   { face: { happy: 0.4, relaxed: 0.45 }, head: [0.02, 0, 0.13], gaze: [0, 0.03], hands: true, blink: 1.3, body(p, t, w) {
    p.both(ARMS.chest, w);
    p.shoulders(0.07, w);
    p.add('hips', [0, 0.07 * Math.sin(t * 1.3), 0.02 * Math.sin(t * 1.3)], w);
    p.add('spine', [0, -0.04 * Math.sin(t * 1.3), 0], w);
    p.lift += 0.006 * Math.sin(t * 2.6) * w;
  } },
  nerviosa:    { face: { sad: 0.25, surprised: 0.15 }, head: [0.05, 0, 0], hands: true, blink: 2.4, dart: 1, body(p, t, w) {
    p.both(ARMS.front, w);
    p.add('leftHand', [0.25 * Math.sin(t * 6.3), 0, 0.1 * Math.sin(t * 5.1)], w);      // se retuerce las manos
    p.add('rightHand', [0.25 * Math.sin(t * 6.3 + 2), 0, 0.1 * Math.sin(t * 4.7)], w);
    p.shoulders(0.12 + 0.02 * Math.sin(t * 4), w);
    p.add('hips', [0, 0.04 * Math.sin(t * 2.3), 0.015 * Math.sin(t * 3.1)], w);
    p.add('head', [0, 0.07 * Math.sin(t * 1.9), 0], w);
  } },
  asustada:    { face: { surprised: 0.6, sad: 0.35 }, head: [-0.02, 0, 0], hands: true, blink: 0.3, dart: 0.5, body(p, t, w, a) {
    const jolt = Math.max(0, 1 - a.emoAge * 2);
    p.both(ARMS.guard, w);
    p.shoulders(0.2, w);
    p.add('spine', [-0.07 - 0.05 * jolt, 0, 0], w);
    p.add('chest', [0.06, 0, 0], w);
    p.add('head', [0.06, 0, 0], w);
    p.lift += (0.02 * jolt - 0.015) * w;
    p.shake = Math.max(p.shake, w);
  } },
  confundida:  { face: { surprised: 0.22, sad: 0.15 }, head: [0, 0.08, 0.2], gaze: [0.15, 0.12], body(p, t, w) {
    p.arm('right', ARMS.explain, w * 0.75);
    p.add('rightShoulder', [0, 0, -0.14], w);
    p.add('spine', [0, 0, -0.03], w);
  } },
};


// Estilos grabados de 100STYLE (17 nov 2026): clips walk_<estilo> e idle_<estilo> (scripts/herramientas/convertir_animaciones.py).
// Cada emoción anda y está de pie a su manera; sin emoción marcada, manda la personalidad (setTemper). Si un clip no
// está, se usa el de siempre (walk / idle, de Quaternius).
export const EMO_STYLE = { feliz: 'alegre', emocionada: 'alegre', timida: 'timido', sonrojada: 'timido', triste: 'triste',
  molesta: 'enfado', pensativa: 'pensar', carinosa: 'ligero', enamorada: 'ligero', nerviosa: 'nervioso', asustada: 'nervioso' };
// Cuánto se marca el movimiento (clips.js, amp): algo más que la captura, como en el anime; más con alegría.
export const EMO_AMP = { emocionada: 1.3, feliz: 1.2, carinosa: 1.15, enamorada: 1.15, triste: 0.9, pensativa: 1, timida: 1.05 };
