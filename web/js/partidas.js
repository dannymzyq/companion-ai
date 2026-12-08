// Ajustes › Escritorio › «Tus partidas» (companion/gamestate.py): un interruptor por juego y qué comenta.
// Encender CS2 o Dota 2 escribe su archivo .cfg en la carpeta del juego; LoL no necesita nada. En las ediciones que no
// tienen esto (teléfono, Companion Live) /api/games no existe y la tarjeta se queda oculta.
// Todo el contenido dinámico va con textContent / createElement.
const $ = (id) => document.getElementById(id);

async function jfetch(url, opts) {
  const r = await fetch(url, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'No se pudo cambiar.');
  return data;
}

export function stateText(g) {
  if (!g.found) return 'No lo encontré en tus bibliotecas de Steam.';
  if (!g.enabled) return 'Apagado.';
  if (g.receiving) return 'Conectado: le llegan los datos de la partida.';
  if (!g.connected) return 'Hay que conectarlo otra vez: apágalo y vuelve a encenderlo.';
  return g.id === 'lol' ? 'Encendido: comentará en cuanto empiece una partida.'
    : 'Conectado: abre el juego (si estaba abierto, reinícialo) para que mande datos.';
}

export function initGames({ toast }) {
  const card = $('games-card');
  if (!card) return { refresh() {} };
  let busy = false;

  function render(st) {
    $('games-list').replaceChildren(...(st.games || []).map((g) => {
      const row = document.createElement('label');
      row.className = 'row set';
      const span = document.createElement('span');
      const name = document.createElement('b');
      name.textContent = g.name;
      const line = document.createElement('small');
      line.className = 'state-line';
      line.textContent = stateText(g);
      span.append(name, line);
      const chk = document.createElement('input');
      chk.type = 'checkbox';
      chk.className = 'switch';
      chk.checked = !!g.enabled;
      chk.disabled = !g.found;
      chk.setAttribute('aria-label', `Comentar las partidas de ${g.name}`);
      chk.onchange = () => save({ game: g.id, enabled: chk.checked }, chk);
      row.append(span, chk);
      return row;
    }));
    $('games-level').value = st.level || 'normal';
    const dota = (st.games || []).find((g) => g.id === 'dota2');
    $('games-dota-note').hidden = !(dota && dota.enabled);
    $('sum-partidas').textContent = (st.games || []).filter((g) => g.enabled).map((g) => g.name).join(' · ');
  }

  async function save(body, chk = null) {
    if (busy) return;
    busy = true;
    try {
      render(await jfetch('/api/games', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      }));
    } catch (e) {
      if (chk) chk.checked = !chk.checked;
      toast(e.message);
    } finally {
      busy = false;
    }
  }

  async function refresh() {
    try {
      const r = await fetch('/api/games');
      card.hidden = !r.ok;
      if (r.ok) render(await r.json());
    } catch {
      card.hidden = true;
    }
  }

  $('games-level').onchange = () => save({ level: $('games-level').value });
  refresh();
  return { refresh };
}
