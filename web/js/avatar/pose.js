// La pose de un cuadro (giro de cada hueso, dedos, mirada) y su reflejo izquierda ↔ derecha.
// Sale de avatar.js (5 dic 2026), que lo importa.

import { FIVE, HANDS } from './hands.js';
import { lerp } from './util.js';

export const SIDES = ['left', 'right'];
export const BONES = ['hips', 'spine', 'chest', 'upperChest', 'neck', 'head',
  ...SIDES.flatMap((s) => ['Shoulder', 'UpperArm', 'LowerArm', 'Hand', 'UpperLeg', 'LowerLeg', 'Foot'].map((b) => s + b))];
export const FINGERS = ['Thumb', 'Index', 'Middle', 'Ring', 'Little'];

export class Pose {
  constructor() {
    this.r = {};
    for (const b of BONES) this.r[b] = [0, 0, 0];
    this.gaze = [0, 0];
    this.curl = { left: 0, right: 0 };     // dedos: 0 mano abierta · 1 puño
    this.index = { left: 0, right: 0 };    // índice estirado aunque los demás se cierren (señalar, contar)
    this.spread = { left: 0, right: 0 };   // dedos separados (palma abierta, susto)
    this.fingers = {};                      // dedos de las animaciones grabadas (clips.js), hueso → giro
    // Postura de mano con cada dedo por separado (HANDS): cuánto se cierra cada uno y cuánto manda la postura.
    this.shape = { left: { Thumb: 0, Index: 0, Middle: 0, Ring: 0, Little: 0, fan: null }, right: { Thumb: 0, Index: 0, Middle: 0, Ring: 0, Little: 0, fan: null } };
    this.shapeW = { left: 0, right: 0 };
    this.reset();
  }
  reset() {
    for (const b of BONES) { const v = this.r[b]; v[0] = v[1] = v[2] = 0; }
    this.gaze[0] = this.gaze[1] = 0;
    this.lift = 0;                          // sube o baja el cuerpo (m)
    this.shift = 0;                         // lo desplaza de lado (m)
    this.fwd = 0;                           // lo adelanta o atrasa (m)
    this.fingerW = 0;                       // cuánto mandan los dedos de las animaciones grabadas
    this.handSet = 0;                       // cuánto ha puesto el código los dedos a propósito (puño, señalar…)
    this.curl.left = this.curl.right = 0.3;
    this.index.left = this.index.right = 0;
    this.spread.left = this.spread.right = 0.15;
    this.shapeW.left = this.shapeW.right = 0;
    this.shape.left.fan = this.shape.right.fan = null;
    this.shake = 0;                         // temblor (susto)
  }
  // Postura de mano (HANDS) con su peso: cada dedo a su sitio (OK, pulgar arriba, paz, pinza, mano suave…).
  hand(side, name, w = 1) {
    const h = HANDS[name], sh = this.shape[side];
    if (!h || w <= 0) return;
    const k = this.shapeW[side] > 0 ? w : 1;               // la primera postura se toma entera; las siguientes, mezcladas
    for (const f of FIVE) sh[f] = lerp(sh[f], h[f], k);
    if (h.sp !== undefined) this.spread[side] = lerp(this.spread[side], h.sp, w);
    if (h.fan) sh.fan = h.fan; else if (w > 0.5) sh.fan = null;
    this.shapeW[side] = Math.max(this.shapeW[side], w);
    this.handSet = Math.max(this.handSet, w);
  }
  add(bone, v, w = 1) { const r = this.r[bone]; r[0] += v[0] * w; r[1] += v[1] * w; r[2] += v[2] * w; }
  set(bone, v, w = 1) { const r = this.r[bone]; r[0] = lerp(r[0], v[0], w); r[1] = lerp(r[1], v[1], w); r[2] = lerp(r[2], v[2], w); }
  addXYZ(bone, x, y, z, w = 1) { const r = this.r[bone]; r[0] += x * w; r[1] += y * w; r[2] += z * w; }
  setXYZ(bone, x, y, z, w = 1) { const r = this.r[bone]; r[0] = lerp(r[0], x, w); r[1] = lerp(r[1], y, w); r[2] = lerp(r[2], z, w); }
  // Brazo entero escrito para el izquierdo; `side` lo refleja sin reservar arrays intermedios.
  arm(side, { u, l, h, c, ix, sp, hs }, w = 1, mode = 'set') {
    const s = side === 'left' ? 1 : -1;
    const fn = mode === 'add' ? 'addXYZ' : 'setXYZ';
    if (u) this[fn](side + 'UpperArm', u[0], u[1] * s, u[2] * s, w);
    if (l) this[fn](side + 'LowerArm', l[0], l[1] * s, l[2] * s, w);
    if (h) this[fn](side + 'Hand', h[0], h[1] * s, h[2] * s, w);
    if (hs && mode === 'set') this.hand(side, hs, w);     // hs = postura de mano (HANDS)
    if (c !== undefined || ix !== undefined || sp !== undefined) this.handSet = Math.max(this.handSet, mode === 'set' ? w : 0);
    if (c !== undefined) this.curl[side] = lerp(this.curl[side], c, w);
    if (ix !== undefined) this.index[side] = lerp(this.index[side], ix, w);
    if (sp !== undefined) this.spread[side] = lerp(this.spread[side], sp, w);
  }
  both(pose, w = 1, mode = 'set') { this.arm('left', pose, w, mode); this.arm('right', pose, w, mode); }
  shoulders(up, w = 1) { this.addXYZ('leftShoulder', 0, 0, up, w); this.addXYZ('rightShoulder', 0, 0, -up, w); }
}

// La pose reflejada (izquierda ↔ derecha): se cambian los huesos de cada lado y se invierten los giros en Y y Z.
export function mirrorPose(p) {
  for (const b of BONES) {
    if (b.startsWith('left')) {
      const o = 'right' + b.slice(4), l = p.r[b], r = p.r[o];
      if (!r) continue;
      const lx = l[0], ly = l[1], lz = l[2];
      l[0] = r[0]; l[1] = -r[1]; l[2] = -r[2];
      r[0] = lx; r[1] = -ly; r[2] = -lz;
    } else if (!b.startsWith('right')) { const v = p.r[b]; v[1] = -v[1]; v[2] = -v[2]; }
  }
  p.shift = -p.shift;
}
