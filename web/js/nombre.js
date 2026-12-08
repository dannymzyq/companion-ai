// Ajustes › Escritorio › Micrófono › «Solo si la nombras» (companion/byname.py): contesta siempre, solo durante una
// llamada (otra app usa el micrófono) o solo cuando la nombras. En las ediciones que no lo tienen (teléfono emparejado,
// Companion Live) /api/byname no responde y el ajuste se queda oculto. Todo el contenido dinámico va con textContent.
const $ = (id) => document.getElementById(id);

export function byNameText(st, name) {
  const who = name || 'ella';
  if (st.mode === 'always') return `Solo contesta cuando dices «${who}» (o justo después de hablar con ella).`;
  if (st.mode === 'call') {
    return st.in_call ? `Ahora hay una llamada: solo contesta si dices «${who}».`
      : 'Ahora no hay ninguna llamada: contesta a todo.';
  }
  return '';
}

export function initByName({ toast, getName }) {
  const box = $('byname-set');
  if (!box) return { refresh() {} };
  const select = $('byname-mode');

  function render(st) {
    box.hidden = false;
    const call = select.querySelector('option[value="call"]');
    if (call) call.hidden = call.disabled = !st.call_supported;
    select.value = st.mode;
    $('byname-state').textContent = byNameText(st, getName ? getName() : '');
  }

  async function refresh() {
    try {
      const r = await fetch('/api/byname');
      if (!r.ok) { box.hidden = true; return; }
      render(await r.json());
    } catch {
      box.hidden = true;
    }
  }

  select.onchange = async () => {
    try {
      const r = await fetch('/api/byname', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ mode: select.value }),
      });
      const data = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'No se pudo cambiar.');
      render(data);
    } catch (e) {
      toast(e.message);
      refresh();
    }
  };

  refresh();
  return { refresh };
}
