// Las piernas del personaje: colisionadores para la falda, las medidas de las piernas y la IK que deja los pies en el
// suelo (y la de la postura recostada). Sale de avatar.js (7 dic 2026), que la añade a Avatar con addLegs: son
// métodos de Avatar, con el mismo `this`.

import * as THREE from 'three';
import { VRMSpringBoneCollider, VRMSpringBoneColliderShapeCapsule, VRMSpringBoneColliderShapePlane, VRMSpringBoneColliderShapeSphere } from '@pixiv/three-vrm';
import { LEAN } from './activities.js';
import { SIDES } from './pose.js';
import { clamp, lerp } from './util.js';

// Pools estáticos reutilizables para IK (_legIK, _ikChain, _leanIK): cero asignaciones por fotograma.
const _IK_V = Array.from({ length: 18 }, () => new THREE.Vector3());
const _IK_Q = Array.from({ length: 10 }, () => new THREE.Quaternion());

class Legs {
  // Faldas y vestidos (17 nov 2026): muchos VRM no traen colisionadores en las piernas, así que al sentarse,
  // recostarse, andar o levantar la rodilla la falda (una cadena de físicas colgada de la cadera) atraviesa los
  // muslos o se queda tiesa enseñando lo de debajo. Se añaden cápsulas en muslos y espinillas (en los huesos de
  // verdad, que son los que usan las físicas) a toda cadena de físicas que quede por debajo del pecho: la falda se
  // apoya en la pierna y cae por encima de la rodilla. Se mide en la pose en T, recién cargado.
  _legColliders(vrm) {
    const sb = vrm.springBoneManager, hum = vrm.humanoid;
    if (!sb || !hum || !sb.joints || !sb.joints.size) return;
    vrm.scene.updateMatrixWorld(true);
    const raw = (n) => hum.getRawBoneNode(n);
    const chestNode = raw('upperChest') || raw('chest') || raw('spine');
    if (!chestNode) return;
    const chestY = chestNode.getWorldPosition(new THREE.Vector3()).y;
    const colliders = [];
    for (const side of SIDES) {
      const up = raw(side + 'UpperLeg'), lo = raw(side + 'LowerLeg'), ft = raw(side + 'Foot');
      if (!up || !lo || !ft) continue;
      const pU = up.getWorldPosition(new THREE.Vector3()), pL = lo.getWorldPosition(new THREE.Vector3()), pF = ft.getWorldPosition(new THREE.Vector3());
      const thigh = pU.distanceTo(pL), shin = pL.distanceTo(pF);
      // Cápsula del muslo (un poco más gruesa arriba, como la pierna) y de la espinilla, en el espacio del hueso.
      for (const [bone, from, to, r] of [[up, pU, pL, 0.2 * thigh], [lo, pL, pF, 0.15 * shin]]) {
        const shape = new VRMSpringBoneColliderShapeCapsule({
          offset: new THREE.Vector3(), tail: bone.worldToLocal(to.clone()), radius: r,
        });
        const c = new VRMSpringBoneCollider(shape);
        c.name = 'companion_leg';
        bone.add(c);
        colliders.push(c);
      }
    }
    if (!colliders.length) return;
    // El suelo: tumbada o recostada, la falda y el pelo largo caen sobre él en vez de atravesarlo.
    const floor = new VRMSpringBoneCollider(new VRMSpringBoneColliderShapePlane({ offset: new THREE.Vector3(0, 0.005, 0), normal: new THREE.Vector3(0, 1, 0) }));
    floor.name = 'companion_floor';
    vrm.scene.add(floor);
    colliders.push(floor);
    // Esferas suaves en las palmas para que al tocarse el pelo o la falda las manos aparten los mechones.
    const handCols = [];
    for (const side of SIDES) {
      const hd = raw(side + 'Hand');
      if (!hd) continue;
      const hc = new VRMSpringBoneCollider(new VRMSpringBoneColliderShapeSphere({ offset: new THREE.Vector3(0, 0.03, 0), radius: 0.055 }));
      hc.name = 'companion_hand';
      hd.add(hc);
      handCols.push(hc);
    }
    const upperGroup = { colliders: [floor, ...handCols], name: 'companion_upper' };
    const group = { colliders: [...colliders, ...handCols], name: 'companion_legs' };
    let n = 0;
    for (const j of sb.joints) {
      if (j.bone.getWorldPosition(new THREE.Vector3()).y > chestY) {
        j.colliderGroups.push(upperGroup);
        continue;
      }
      if (j.colliderGroups.includes(group)) continue;
      j.colliderGroups.push(group);
      n++;
    }
    sb._isSortedJointsDirty = true;                              // las dependencias cambiaron: que las reordene
    this.legColliders = n;
  }

  // Piernas en la pose en T (recién cargado): dónde está el suelo (la altura del tobillo de pie) y cuánto miden, en
  // el espacio del modelo (vrm.scene). Con eso _legIK deja los pies en el suelo, sea cual sea el modelo.
  _measureLegs(vrm) {
    vrm.scene.updateMatrixWorld(true);
    const b = this.bones, inv = vrm.scene.matrixWorld.clone().invert();
    const loc = (n) => n.getWorldPosition(new THREE.Vector3()).applyMatrix4(inv);
    this.ik = null;
    if (!SIDES.every((s) => b[s + 'UpperLeg'] && b[s + 'LowerLeg'] && b[s + 'Foot'])) return;
    const leg = {};
    for (const s of SIDES) {
      const h = loc(b[s + 'UpperLeg']), k = loc(b[s + 'LowerLeg']), a = loc(b[s + 'Foot']);
      leg[s] = { ground: a.y, len: h.distanceTo(k) + k.distanceTo(a), x: a.x };
    }
    this.ik = { leg, len: (leg.left.len + leg.right.len) / 2, feet: {}, plant: 0, walk: 0, lean: 0, inv: new THREE.Matrix4(),
      v: [0, 1, 2, 3, 4, 5, 6].map(() => new THREE.Vector3()), q: [0, 1, 2, 3, 4].map(() => new THREE.Quaternion()) };
  }

  // Pies en el suelo (IK de dos huesos, 17 nov 2026). Al mezclar animaciones y mover la cadera (el peso, respirar,
  // hablar) los pies resbalan o se hunden. De pie, cada pie se queda CLAVADO donde está; si la animación lo lleva
  // lejos de ahí, da un pasito corto hasta el sitio nuevo (de uno en uno, como una persona al cambiar el peso).
  // Andando solo se corrige la altura: no se hunde en el suelo ni flota en el apoyo. Se hace sobre los huesos ya
  // girados (después de los muelles), sin estado salvo dónde está clavado cada pie; el pie conserva su giro.
  _legIK(dt) {
    const ik = this.ik, vrm = this.vrm;
    if (!ik || !vrm || !this.ikOn) return;
    const plant = ik.plant, walk = ik.walk, lean = ik.lean || 0;
    if (plant < 0.02 && walk < 0.02 && lean < 0.02) { ik.feet = {}; return; }
    const [H, K, A, T, u, v2, n] = ik.v, [q0, q1, q2, q3, q4] = ik.q;
    const want = _IK_V[0], goal = _IK_V[1], walkGoal = _IK_V[2], target = _IK_V[3], hl = _IK_V[4], lg = _IK_V[5], flat = _IK_V[6], fwd = _IK_V[7];
    const Rh = _IK_Q[0], parW = _IK_Q[1], tmpQ = _IK_Q[2];
    this.bones.hips.updateWorldMatrix(true, true);
    ik.inv.copy(vrm.scene.matrixWorld).invert();
    fwd.set(0, 0, this.isV0 ? -1 : 1).applyQuaternion(vrm.scene.getWorldQuaternion(q4));
    const len = ik.len;
    for (const side of SIDES) {
      const up = this.bones[side + 'UpperLeg'], lo = this.bones[side + 'LowerLeg'], ft = this.bones[side + 'Foot'];
      const L = ik.leg[side];
      up.getWorldPosition(H); lo.getWorldPosition(K); ft.getWorldPosition(A);
      const al = T.copy(A).applyMatrix4(ik.inv);
      want.set(al.x, L.ground + Math.max(0, al.y - L.ground - 0.025 * len), al.z);
      let st = ik.feet[side];
      if (!st || !dt || plant < 0.05) {
        if (!st) st = ik.feet[side] = { lock: want.clone(), from: new THREE.Vector3(), to: new THREE.Vector3(), u: 1 };
        else { st.lock.copy(want); st.u = 1; }
      }
      if (st.u < 1) {
        st.u = Math.min(1, st.u + dt / 0.3);
        const e = st.u * st.u * (3 - 2 * st.u);
        st.to.lerp(want, 0.25);
        goal.lerpVectors(st.from, st.to, e);
        goal.y += Math.sin(Math.PI * st.u) * 0.045 * len;
        if (st.u >= 1) st.lock.copy(st.to);
      } else {
        const other = ik.feet[side === 'left' ? 'right' : 'left'];
        const dx = want.x - st.lock.x, dz = want.z - st.lock.z;
        if (Math.hypot(dx, dz) > 0.085 * len && !(other && other.u < 1)) {
          st.from.copy(st.lock); st.to.copy(want); st.u = 0;
        }
        goal.copy(st.lock);
        goal.y = want.y;
      }
      walkGoal.set(al.x, al.y < L.ground + 0.02 * len ? L.ground : al.y, al.z);
      target.copy(al).lerp(walkGoal, walk).lerp(goal, plant);
      if (lean > 0.02) {
        hl.copy(H).applyMatrix4(ik.inv);
        if (side === ik.leanDown) {
          const h = Math.max(0, hl.y - L.ground), reach = LEAN.legReach * (H.distanceTo(K) + K.distanceTo(A));
          const f = this.isV0 ? -1 : 1;
          flat.set(LEAN.legSide * f * (side === 'left' ? 1 : -1), 0, f).normalize();
          flat.multiplyScalar(Math.sqrt(Math.max(0, reach * reach - h * h)));
          lg.set(hl.x + flat.x, L.ground, hl.z + flat.z);
        } else lg.set(al.x, L.ground + 0.01 * len, al.z);
        target.lerp(lg, lean);
      }
      T.copy(target).applyMatrix4(vrm.scene.matrixWorld);
      if (T.distanceToSquared(A) < 1e-8) continue;
      const a = H.distanceTo(K), b = K.distanceTo(A);
      const d = clamp(H.distanceTo(T), Math.abs(a - b) + 1e-4, a + b - 1e-4);
      u.subVectors(H, K); v2.subVectors(A, K);
      const cur = u.angleTo(v2), wantK = Math.acos(clamp((a * a + b * b - d * d) / (2 * a * b), -1, 1));
      n.crossVectors(u, v2);
      let ang = wantK - cur;
      if (n.lengthSq() < 1e-10 * a * b) {
        n.crossVectors(v2, fwd).negate();
        ang = cur - wantK;
      }
      n.normalize();
      const footW = ft.getWorldQuaternion(q0);
      const footLocal = q4.copy(ft.quaternion);
      const loW = lo.getWorldQuaternion(q1);
      const upW = up.getWorldQuaternion(q2);
      const Rk = q3.setFromAxisAngle(n, ang);
      loW.premultiply(Rk);
      A.sub(K).applyQuaternion(Rk).add(K);
      Rh.setFromUnitVectors(u.subVectors(A, H).normalize(), v2.subVectors(T, H).normalize());
      upW.premultiply(Rh);
      loW.premultiply(Rh);
      up.parent.getWorldQuaternion(parW);
      up.quaternion.copy(parW.invert().multiply(upW));
      lo.quaternion.copy(tmpQ.copy(upW).invert().multiply(loW));
      if (lean > 0.5 && side === ik.leanDown) ft.quaternion.copy(footLocal);
      else ft.quaternion.copy(tmpQ.copy(loW).invert().multiply(footW));
      up.updateWorldMatrix(false, true);
    }
  }

  // IK de dos huesos general sin asignaciones por fotograma (usa pools _IK_V[8..17], _IK_Q[3..9]).
  _ikChain(up, lo, end, T, pole, w = 1) {
    if (w < 0.01) return;
    const H = up.getWorldPosition(_IK_V[8]), K = lo.getWorldPosition(_IK_V[9]);
    const A = end.getWorldPosition(_IK_V[10]);
    const q0u = _IK_Q[3].copy(up.quaternion), q0l = _IK_Q[4].copy(lo.quaternion);
    const a = H.distanceTo(K), b = K.distanceTo(A);
    const d = clamp(H.distanceTo(T), Math.abs(a - b) + 1e-4, a + b - 1e-4);
    const u = _IK_V[11].subVectors(H, K), v = _IK_V[12].subVectors(A, K);
    const cur = u.angleTo(v), want = Math.acos(clamp((a * a + b * b - d * d) / (2 * a * b), -1, 1));
    const n = _IK_V[13].crossVectors(u, v);
    if (n.lengthSq() < 1e-12) n.set(1, 0, 0);
    n.normalize();
    const upW = up.getWorldQuaternion(_IK_Q[5]), loW = lo.getWorldQuaternion(_IK_Q[6]);
    const Rk = _IK_Q[7].setFromAxisAngle(n, want - cur);
    loW.premultiply(Rk);
    A.sub(K).applyQuaternion(Rk).add(K);
    const Rh = _IK_Q[8].setFromUnitVectors(u.copy(A).sub(H).normalize(), v.copy(T).sub(H).normalize());
    upW.premultiply(Rh); loW.premultiply(Rh);
    if (pole) {
      const axis = _IK_V[14].copy(T).sub(H).normalize();
      const k2 = _IK_V[15].copy(K).sub(H).applyQuaternion(Rh);
      const kp = _IK_V[16].copy(k2).addScaledVector(axis, -k2.dot(axis));
      const pp = _IK_V[17].copy(pole).sub(H);
      pp.addScaledVector(axis, -pp.dot(axis));
      if (kp.lengthSq() > 1e-10 && pp.lengthSq() > 1e-10) {
        let ang = kp.angleTo(pp);
        if (u.crossVectors(kp, pp).dot(axis) < 0) ang = -ang;
        const Rp = _IK_Q[9].setFromAxisAngle(axis, ang);
        upW.premultiply(Rp); loW.premultiply(Rp);
      }
    }
    const parW = up.parent.getWorldQuaternion(_IK_Q[9]);
    up.quaternion.copy(parW.invert().multiply(upW));
    lo.quaternion.copy(Rk.copy(upW).invert().multiply(loW));
    if (w < 0.999) {
      up.quaternion.slerpQuaternions(q0u, Rh.copy(up.quaternion), w);
      lo.quaternion.slerpQuaternions(q0l, Rh.copy(lo.quaternion), w);
    }
    up.updateWorldMatrix(false, true);
  }

  // Recostada sobre un codo (LEAN.ik): las manos a la pantalla, el codo de apoyo hacia el suelo detrás, y el pie de
  // la pierna alta junto a la rodilla de la otra (la de abajo ya la apoyó _legIK).
  _leanIK() {
    const ik = this.ik, sl = this.sleep, vrm = this.vrm;
    if (!ik || !vrm || !this.ikOn || sl.mode !== 'lean' || !(ik.lean > 0.02)) return;
    const b = this.bones, L = LEAN.ik, Lg = ik.len, w = ik.lean, V = ik.leanV || LEAN.variants.codo;
    const low = sl.side > 0 ? 'right' : 'left', top = low === 'left' ? 'right' : 'left';
    const f = this.isV0 ? -1 : 1;
    const sq = vrm.scene.getWorldQuaternion(new THREE.Quaternion());
    const fwd = new THREE.Vector3(0, 0, f).applyQuaternion(sq), up = new THREE.Vector3(0, 1, 0);
    const leftDir = new THREE.Vector3(f, 0, 0).applyQuaternion(sq);
    const lat = (s) => leftDir.clone().multiplyScalar(s === 'left' ? 1 : -1);
    const pos = (n) => n.getWorldPosition(new THREE.Vector3());
    b.hips.updateWorldMatrix(true, true);
    const ground = (s) => vrm.scene.localToWorld(new THREE.Vector3(0, ik.leg[s].ground, 0)).y;
    // Piernas con la rodilla alta y el pie en el suelo: en «codo», la de apoyo, delante de la rodilla de la tendida;
    // en las demás, las dos, a `knees` largos de pierna por delante de la cadera.
    const raise = V.raise === 'both' ? [low, top] : V.raise === 'low' ? [low] : [];
    for (const s of raise) {
      let foot;
      if (V.extend) {
        foot = pos(b[top + 'LowerLeg']).addScaledVector(lat(low), L.footBeside * Lg).addScaledVector(fwd, -L.footBack * Lg);
      } else {
        foot = pos(b[s + 'UpperLeg']).addScaledVector(fwd, V.knees * Lg * 1.4).addScaledVector(lat(s), 0.06 * Lg);
      }
      foot.y = ground(s);
      const hip = pos(b[s + 'UpperLeg']);
      const kneePole = hip.clone().lerp(foot, 0.5).addScaledVector(up, L.kneeUp * Lg).addScaledVector(fwd, 0.3 * Lg);
      this._ikChain(b[s + 'UpperLeg'], b[s + 'LowerLeg'], b[s + 'Foot'], foot, kneePole, w);
    }
    // Manos a la pantalla; dormida, pantalla y manos a su sitio de descanso (pecho, o rodillas abrazadas).
    if (!b.leftHand || !b.rightHand) return;
    const rest = clamp(sl.rest || 0);
    const from = (o) => (o.from === 'head' ? pos(b.head) : o.from === 'knees'
      ? pos(b.leftLowerLeg).add(pos(b.rightLowerLeg)).multiplyScalar(0.5) : pos(b.upperChest || b.chest));
    const awakeP = from(V.screen).addScaledVector(fwd, V.screen.fwd * Lg).addScaledVector(up, V.screen.up * Lg);
    const restP = from(V.rest).addScaledVector(fwd, V.rest.fwd * Lg).addScaledVector(up, V.rest.up * Lg);
    const screen = awakeP.lerp(restP, rest);
    this._restPoint = restP;
    const phone = this.device && this.device.kind === 'phone' && !V.phoneBoth;
    for (const s of [top, low]) {
      if (phone && s === low) continue;                          // con el móvil, la de abajo solo apoya
      const hand = screen.clone().addScaledVector(lat(s), (V.rest.from === 'knees' ? 0.12 * rest + L.handGap * (1 - rest) : L.handGap) * Lg);
      const sh = pos(b[s + 'UpperArm']);
      const pole = s === low && V.extend
        ? sh.clone().addScaledVector(lat(s), L.elbowOut * Lg).addScaledVector(up, -L.elbowDown * Lg).addScaledVector(fwd, -L.elbowBack * Lg)
        : sh.clone().addScaledVector(lat(s), L.elbowOut * Lg).addScaledVector(up, -0.3 * Lg);
      this._ikChain(b[s + 'UpperArm'], b[s + 'LowerArm'], b[s + 'Hand'], hand, pole, w);
    }
  }
}

// Copia los métodos en la clase, sin pisar uno que ya tenga.
export function addLegs(Target) {
  for (const name of Object.getOwnPropertyNames(Legs.prototype)) {
    if (name === 'constructor') continue;
    if (Object.prototype.hasOwnProperty.call(Target.prototype, name)) throw new Error(`Avatar ya tiene ${name}`);
    Object.defineProperty(Target.prototype, name, Object.getOwnPropertyDescriptor(Legs.prototype, name));
  }
}
