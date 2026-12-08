// Ajustes › Escritorio › Micrófono › «Reconocer tu voz» (companion/voiceprint.py): bajar el modelo, grabar tu voz
// leyendo cuatro frases (por el WebSocket, con el micrófono de la conversación), encender el filtro y borrar la
// huella. La huella nunca llega aquí: solo si la hay. En las ediciones que no lo tienen (teléfono emparejado,
// Companion Live) /api/voiceprint no responde y el ajuste se queda oculto. Todo el contenido dinámico va con textContent.
const $ = (id) => document.getElementById(id);
const ORDINAL = ['primera', 'segunda', 'tercera', 'cuarta', 'quinta', 'sexta'];

export function voiceText(st) {
  const p = st.progress || {};
  if (p.status === 'descargando') return `Descargando el modelo… ${p.percent || 0} %`;
  if (p.error) return p.error;
  if (!st.installed) return `Hace falta un modelo de ${st.size_mb} MB que se descarga una vez.`;
  if (!st.has_print) return 'Graba tu voz para empezar: son cuatro frases.';
  return st.on ? 'Solo contesta a tu voz.' : 'Tu voz está guardada, pero el filtro está apagado.';
}

// Lo que se dice mientras grabas: `step` es la frase que toca (o todas: se está guardando).
export function enrollText(ev, total) {
  if (ev.step >= total) return 'Guardando tu voz…';
  if (ev.short) return 'Esa se oyó muy corta: lee la frase entera.';
  if (ev.step === 0) return 'Lee en voz alta la primera frase, con tu voz de siempre.';
  return `Bien. Ahora la ${ORDINAL[ev.step] || 'siguiente'}.`;
}

export function initVoiceprint({ toast, send, micIssue, ptt }) {
  const box = $('voiceprint-set');
  if (!box) return { refresh() {}, onEnroll() {} };
  const on = $('voiceprint-on');
  const list = $('voiceprint-phrases');
  let st = null;
  let step = -1;                       // grabando: la frase que toca (-1: no se graba)
  let note = '';
  let poll = 0;

  function render() {
    if (!st) return;
    box.hidden = false;
    const recording = step >= 0;
    const downloading = (st.progress || {}).status === 'descargando';
    on.checked = !!st.on;
    on.disabled = !st.has_print || !st.installed || recording;
    $('voiceprint-row').classList.toggle('disabled', on.disabled);
    $('voiceprint-install').hidden = st.installed || downloading;
    $('voiceprint-record').hidden = !st.installed || recording;
    $('voiceprint-record').textContent = st.has_print ? 'Grabar otra vez' : 'Grabar mi voz';
    $('voiceprint-cancel').hidden = !recording;
    $('voiceprint-forget').hidden = !st.has_print || recording;
    list.hidden = !recording;
    [...list.children].forEach((li, i) => {
      li.classList.toggle('now', i === step);
      li.classList.toggle('done', i < step);
    });
    $('voiceprint-state').textContent = recording ? note : voiceText(st);
  }

  async function refresh() {
    try {
      const r = await fetch('/api/voiceprint');
      if (!r.ok) { box.hidden = true; return; }
      st = await r.json();
      if (!list.children.length) {
        for (const text of st.phrases || []) {
          const li = document.createElement('li');
          li.textContent = text;
          list.append(li);
        }
      }
      render();
      clearTimeout(poll);
      if ((st.progress || {}).status === 'descargando') poll = setTimeout(refresh, 1000);
    } catch {
      box.hidden = true;
    }
  }

  async function call(method, path, body) {
    const r = await fetch(path, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : {},
      body: body ? JSON.stringify(body) : undefined,
    });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'No se pudo.');
    return data;
  }

  async function act(fn) {
    try {
      st = await fn();
      render();
    } catch (e) {
      toast(e.message, true);
    }
    refresh();
  }

  on.onchange = () => act(() => call('POST', '/api/voiceprint', { on: on.checked }));
  $('voiceprint-install').onclick = () => act(() => call('POST', '/api/voiceprint/install'));
  $('voiceprint-forget').onclick = () => {
    if (confirm('¿Borrar tu voz guardada? El filtro se apaga hasta que la grabes otra vez.')) {
      act(() => call('DELETE', '/api/voiceprint'));
    }
  };
  $('voiceprint-record').onclick = () => {
    const issue = micIssue();
    if (issue) { toast(issue, true); return; }
    step = 0;
    note = 'Preparando…';
    render();
    send({ type: 'voice_enroll', on: true });
    if (ptt()) toast('Mantén pulsada tu tecla de hablar mientras lees cada frase.');
  };
  $('voiceprint-cancel').onclick = () => {
    send({ type: 'voice_enroll', on: false });
    step = -1;
    render();
  };

  // Lo que manda el servidor mientras grabas: {step, of, short?}, {done} o {error}.
  function onEnroll(ev) {
    if (ev.error) {
      step = -1;
      toast(ev.error, true);
      refresh();
      return;
    }
    if (ev.done) {
      step = -1;
      toast('Listo: desde ahora solo contesta a tu voz.');
      refresh();
      return;
    }
    if (step < 0) return;                // se canceló aquí antes de que llegara
    const total = ev.of || list.children.length;
    step = Math.min(ev.step, total);
    note = enrollText(ev, total);
    render();
  }

  refresh();
  return { refresh, onEnroll };
}
