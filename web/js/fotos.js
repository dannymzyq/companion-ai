// Fotos que te manda (5 dic 2026): si le pides una foto suya, el servidor manda {type: 'photo', pose, scene, emotion}
// (companion/session.py `_photo`) y aquí se hace con la cabina de fotos (photo.js): cuando termina de hablar, posa con
// ese gesto y esa cara, se pone la luz del fondo que eligió, se captura en PNG y sale en una tarjeta con «Guardar» y
// «Cerrar». La foto se hace y se queda en este equipo: no va al servidor ni a ningún modelo.
import { SCENES } from './photo.js';
import { GESTURES } from './avatar/gestures.js';

const $ = (id) => document.getElementById(id);
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

// Cuándo se toma: a mitad del gesto (donde la pose se ve más clara), entre 0,4 y 2,5 s.
export function snapDelay(pose) {
  const g = GESTURES[pose];
  return Math.round(Math.min(2500, Math.max(400, (g ? g.dur : 1.2) * 500)));
}

// Espera a que el gesto llegue a ese punto en el reloj del propio personaje, no en el de la pared: cada cuadro avanza
// como mucho 0,05 s (avatar.js), así que con pocos cuadros por segundo (jugando) el gesto va más lento y la foto salía
// antes de la pose. Si el gesto ya terminó, no espera; si su reloj no avanza (ventana oculta), como mucho `cap` ms.
export async function waitForPose(av, pose, cap = 5000, step = 50) {
  const goal = snapDelay(pose) / 1000;
  if (!av || !Array.isArray(av.gestures) || !GESTURES[pose]) return sleep(goal * 1000);
  const until = Date.now() + cap;
  while (Date.now() < until) {
    const g = av.gestures.find((x) => x.name === pose);   // avatar.js cambia el array en cada cuadro: se lee cada vez
    if (!g || g.t >= goal) return;
    await sleep(step);
  }
}

export function photoFileName(name, date = new Date()) {
  const safe = String(name || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '')
    .replace(/[^a-z0-9_-]+/g, '-').replace(/^-+|-+$/g, '') || 'companion';
  return `${safe}-foto-${date.toISOString().slice(0, 19).replace(/[:T]/g, '-')}.png`;
}

export function initSentPhotos({ getAvatar, getName = () => '', isTalking = () => false, restoreScene = () => {}, toast = () => {} }) {
  const card = $('sent-photo');
  const img = $('sent-photo-img');
  const title = $('sent-photo-title');
  const saveBtn = $('sent-photo-save');
  const closeBtn = $('sent-photo-close');
  let pending = null;
  let busy = false;
  let url = '';
  const who = () => getName() || 'Tu personaje';

  function close() {
    if (card) card.hidden = true;
    if (img) img.removeAttribute('src');
    if (url) URL.revokeObjectURL(url);
    url = '';
  }

  async function take(req) {
    const av = getAvatar();
    if (!av || !av.capturePng || !card || !img) {
      toast(`${who()} quería mandarte una foto, pero hace falta el personaje en 3D.`, true);
      return;
    }
    busy = true;
    try {
      const spec = SCENES[req.scene] || SCENES.estudio;
      if (req.emotion && av.setEmotion) av.setEmotion(req.emotion);
      if (req.pose && av.playGesture) av.playGesture(req.pose);
      if (av.setLighting) av.setLighting(spec);
      await waitForPose(av, req.pose);
      const shot = await av.capturePng({ transparent: false, bgTop: spec.bgTop, bgBottom: spec.bgBottom, glow: spec.glow });
      if (!shot) throw new Error('No salió la foto.');
      close();
      url = URL.createObjectURL(shot);
      img.src = url;
      if (title) title.textContent = `${who()} te mandó una foto`;
      card.hidden = false;
    } catch (e) {
      toast(e.message || 'No salió la foto.', true);
    } finally {
      restoreScene();                                    // vuelve la luz del ambiente que elegiste
      busy = false;
    }
  }

  function flush() {
    if (!pending || busy) return;
    const req = pending;
    pending = null;
    take(req);
  }

  if (saveBtn) {
    saveBtn.onclick = () => {
      if (!url) return;
      const a = document.createElement('a');
      a.href = url;
      a.download = photoFileName(getName());
      document.body.append(a);
      a.click();
      a.remove();
      toast('Foto guardada en tus descargas.');
    };
  }
  if (closeBtn) closeBtn.onclick = close;

  return {
    // Llega al acabar de escribir la respuesta: se hace cuando deje de hablar (o enseguida si no suena nada).
    receive(req) {
      pending = req;
      setTimeout(() => { if (!isTalking()) flush(); }, 1200);
    },
    onPlaybackEnd() { setTimeout(flush, 250); },
    cancel() { pending = null; },                        // la interrumpiste: ya no posa
    close,
  };
}
