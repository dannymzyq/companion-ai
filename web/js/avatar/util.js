// Cuentas pequeñas para animar: límites, mezclas, suavizados, ondas y ruido suave.
// Sale de avatar.js (5 dic 2026), que lo importa.

export const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
export const lerp = (a, b, t) => a + (b - a) * t;
export const ease = (t) => t * t * (3 - 2 * t);
export const damp = (rate, dt) => 1 - Math.exp(-rate * dt);
export const wave = (t, hz) => Math.sin(t * Math.PI * 2 * hz);
export const rand = (a, b) => a + Math.random() * (b - a);
export const pick = (list, not) => { const l = list.filter((x) => x !== not); return l[Math.floor(Math.random() * l.length)]; };
// Ruido suave (-1..1): para los movimientos ociosos, que con senos puros se notan repetitivos.
export const hash = (n) => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return (x - Math.floor(x)) * 2 - 1; };
export const noise = (t, seed = 0) => { const i = Math.floor(t), f = t - i; return lerp(hash(i + seed * 57.3), hash(i + 1 + seed * 57.3), ease(f)); };

export function envelope(t, dur, edge = 0.22) {
  return ease(clamp(Math.min(t / (dur * edge), (dur - t) / (dur * edge))));
}
