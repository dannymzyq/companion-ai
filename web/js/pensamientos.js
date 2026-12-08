// «Pensamientos en pantalla» (Ajustes › Personaje): el interruptor y la burbuja con lo que piensa sin decirlo
// ([pensar: …], que el servidor manda como {type: 'thought'}: companion/session.py `_think`). La burbuja se va sola;
// en el modo flotante, mientras está, los subtítulos se ven aunque no hable (body.thought-out).
const $ = (id) => document.getElementById(id);

// Lo que dura a la vista: 2,5 s más casi medio segundo por palabra, entre 4 y 9 s.
export function thoughtMs(text) {
  const words = String(text || '').trim().split(/\s+/).filter(Boolean).length;
  return Math.min(9000, Math.max(4000, 2500 + words * 450));
}

export function initThoughts({ toast = () => {} } = {}) {
  const chk = $('thoughts-on');
  const row = $('thoughts-row');
  const line = $('thought-line');
  let timer = 0;

  function hide() {
    clearTimeout(timer);
    if (line) { line.hidden = true; line.textContent = ''; }
    document.body.classList.remove('thought-out');
  }

  function show(text) {
    if (!line || !text) return;
    clearTimeout(timer);
    line.textContent = String(text);
    line.hidden = false;
    line.classList.remove('pop');
    void line.offsetWidth;                       // vuelve a empezar la animación de entrada (una vez, no por cuadro)
    line.classList.add('pop');
    document.body.classList.add('thought-out');
    timer = setTimeout(hide, thoughtMs(text));
  }

  if (chk) {
    chk.onchange = async () => {
      try {
        const r = await fetch('/api/setup', {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ thoughts: chk.checked }),
        });
        const data = await r.json().catch(() => ({}));
        if (!r.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'No se pudo guardar.');
        if (!chk.checked) hide();
      } catch (e) {
        chk.checked = !chk.checked;
        toast(e.message, true);
      }
    };
  }

  return {
    show,
    hide,
    // Sin `thoughts` en la configuración (teléfono, Companion Live) el ajuste no haría nada: la fila empieza oculta en
    // index.html y sale con la primera configuración que lo trae.
    applyConfig(cfg) {
      if (!chk || !cfg || cfg.thoughts === undefined) return;
      chk.checked = !!cfg.thoughts;
      if (row) row.hidden = false;
    },
  };
}
