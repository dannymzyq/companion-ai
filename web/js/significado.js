// Ajustes › Memoria › «Recordar también por significado» (companion/meaning.py): el interruptor, en qué estado está y,
// si falta el modelo (una instalación anterior a 0.11.2), el botón para bajarlo. En las ediciones que no lo tienen
// (teléfono emparejado, Companion Live) /api/meaning no responde y la fila se queda oculta.
// Todo el contenido dinámico va con textContent.
const $ = (id) => document.getElementById(id);

async function jfetch(url, opts) {
  const r = await fetch(url, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'No se pudo cambiar.');
  return data;
}

export function meaningText(st) {
  const p = st.progress || {};
  if (p.status === 'descargando') return `Descargando el modelo… ${p.percent || 0} %`;
  if (p.error) return p.error;
  if (!st.installed) return `Falta su modelo (${st.size_mb} MB, se queda en esta PC).`;
  if (st.failed) return 'No se pudo cargar el modelo: busca solo por palabras.';
  if (!st.enabled) return 'Apagado: busca los recuerdos antiguos solo por palabras.';
  return 'Encendido: busca por palabras y por significado.';
}

export function initMeaning({ toast }) {
  const row = $('meaning-row');
  if (!row) return { refresh() {} };
  let timer = null;

  function render(st) {
    row.hidden = false;
    $('meaning-state').textContent = meaningText(st);
    $('meaning-on').checked = !!st.enabled;
    $('meaning-on').disabled = !st.installed;
    const downloading = (st.progress || {}).status === 'descargando';
    $('meaning-install-row').hidden = st.installed;
    $('meaning-install').disabled = downloading;
    $('meaning-install').textContent = `Descargar el modelo (${st.size_mb} MB)`;
    clearTimeout(timer);
    if (downloading) timer = setTimeout(refresh, 1000);
  }

  async function refresh() {
    try {
      const r = await fetch('/api/meaning');
      if (!r.ok) { row.hidden = true; $('meaning-install-row').hidden = true; return; }
      render(await r.json());
    } catch {
      row.hidden = true;
    }
  }

  $('meaning-on').onchange = async () => {
    const want = $('meaning-on').checked;
    try {
      render(await jfetch('/api/meaning', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ enabled: want }),
      }));
    } catch (e) {
      $('meaning-on').checked = !want;
      toast(e.message);
    }
  };

  $('meaning-install').onclick = async () => {
    try {
      render(await jfetch('/api/meaning/install', { method: 'POST' }));
      timer = setTimeout(refresh, 800);
    } catch (e) {
      toast(e.message);
    }
  };

  refresh();
  return { refresh };
}
