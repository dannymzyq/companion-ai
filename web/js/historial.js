// Ajustes › Memoria › «Historial de conversaciones» (store.history, 5 dic 2026): cada mensaje, del más nuevo al más
// viejo y de 50 en 50, con búsqueda por palabras (por el principio y sin mirar tildes, como la del servidor). Con una
// búsqueda, pulsar un resultado abre lo que se dijo justo antes y después. En las ediciones sin /api/history (teléfono
// emparejado, Companion Live) la tarjeta se queda oculta. Todo el contenido dinámico va con textContent.
const $ = (id) => document.getElementById(id);
const WORD = /[\p{L}\p{N}]/u;

// Una letra sin tilde y en minúscula, siempre de un solo carácter para que las posiciones casen con el texto original;
// lo que no se puede reducir así (emojis…) nunca coincide.
function fold(ch) {
  if (ch.length !== 1) return '\u0000';
  const base = ch.normalize('NFD')[0].toLowerCase();
  return base.length === 1 ? base : '\u0000';
}

// Trozos de `text` con las palabras buscadas marcadas: [{ text, hit }]. Sin mirar tildes ni mayúsculas y por el
// principio de cada palabra, como la búsqueda del servidor («cancion» marca «Canción» y «canciones», no «acción»).
export function marks(text, terms) {
  const chars = [...(text || '')];
  const words = (terms || []).map((t) => [...t].map(fold).join('')).filter((t) => t.length >= 2);
  if (!chars.length || !words.length) return [{ text: chars.join(''), hit: false }];
  const folded = chars.map(fold);
  const hit = new Array(chars.length).fill(false);
  for (let i = 0; i < chars.length; i++) {
    if (i > 0 && WORD.test(chars[i - 1])) continue;        // solo al empezar una palabra
    for (const w of words) {
      if (i + w.length > chars.length) continue;
      let ok = true;
      for (let k = 0; k < w.length && ok; k++) ok = folded[i + k] === w[k];
      if (ok) hit.fill(true, i, i + w.length);
    }
  }
  const out = [];
  for (let i = 0; i < chars.length; i++) {
    const last = out[out.length - 1];
    if (last && last.hit === hit[i]) last.text += chars[i];
    else out.push({ text: chars[i], hit: hit[i] });
  }
  return out;
}

const sameDay = (a, b) => a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();

// «Hoy», «Ayer» o la fecha («jueves, 3 de diciembre», con el año si no es este). `ts` en segundos, como el servidor.
export function dayLabel(ts, now = Date.now()) {
  const d = new Date(ts * 1000), today = new Date(now), yesterday = new Date(now - 86400000);
  if (sameDay(d, today)) return 'Hoy';
  if (sameDay(d, yesterday)) return 'Ayer';
  const opts = { weekday: 'long', day: 'numeric', month: 'long', ...(d.getFullYear() !== today.getFullYear() ? { year: 'numeric' } : {}) };
  const s = d.toLocaleDateString('es', opts);
  return s.charAt(0).toUpperCase() + s.slice(1);
}

export const timeLabel = (ts) => new Date(ts * 1000).toLocaleTimeString('es', { hour: '2-digit', minute: '2-digit' });

export function initHistory({ getName }) {
  const card = $('history-card');
  if (!card) return { refresh() {} };
  const list = $('history-list'), search = $('history-search'), more = $('history-more'), meta = $('history-meta');
  let query = '', terms = [], last = null, lastDay = '', timer = 0, seq = 0;

  const who = (role) => (role === 'user' ? 'Tú' : role === 'assistant' ? (getName() || 'Ella') : role);

  function row(m, { focus = false } = {}) {
    const el = document.createElement('div');
    el.className = 'hist-row' + (focus ? ' focus' : '');
    el.dataset.role = m.role;
    const head = document.createElement('b');
    head.textContent = `${timeLabel(m.ts)} · ${who(m.role)}`;
    const text = document.createElement('span');
    for (const part of marks(m.text, terms)) {
      if (part.hit) { const mk = document.createElement('mark'); mk.textContent = part.text; text.append(mk); }
      else text.append(document.createTextNode(part.text));
    }
    el.append(head, text);
    return el;
  }

  async function context(el, m) {
    const open = el.nextElementSibling;
    if (open && open.classList.contains('hist-context')) { open.remove(); return; }
    let data;
    try { data = await (await fetch(`/api/history/${m.id}`)).json(); } catch { return; }
    const box = document.createElement('section');
    box.className = 'hist-context';
    box.setAttribute('aria-label', 'La conversación alrededor');
    for (const c of data.items || []) box.append(row(c, { focus: c.id === m.id }));
    el.after(box);
  }

  function append(items) {
    for (const m of items) {
      const day = dayLabel(m.ts);
      if (day !== lastDay) {
        const h = document.createElement('p');
        h.className = 'hist-day';
        h.textContent = day;
        list.append(h);
        lastDay = day;
      }
      const el = row(m);
      if (terms.length) {
        el.tabIndex = 0;
        el.title = 'Ver la conversación alrededor';
        el.onclick = () => context(el, m);
        el.onkeydown = (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); context(el, m); } };
      }
      list.append(el);
    }
  }

  async function load(reset) {
    const mine = ++seq;
    const params = new URLSearchParams({ q: query });
    if (!reset && last) params.set('before', String(last));
    let data;
    try {
      const r = await fetch(`/api/history?${params}`);
      if (!r.ok) throw new Error(String(r.status));
      data = await r.json();
    } catch {
      if (reset) card.hidden = true;           // edición sin historial, o el servidor se está reiniciando
      return;
    }
    if (mine !== seq) return;                  // llegó tarde: ya se pidió otra búsqueda
    card.hidden = false;
    if (reset) { list.replaceChildren(); lastDay = ''; }
    terms = data.terms || [];
    append(data.items || []);
    last = data.items && data.items.length ? data.items[data.items.length - 1].id : last;
    more.hidden = !data.more;
    if (reset && !(data.items || []).length) {
      const empty = document.createElement('p');
      empty.className = 'hist-day';
      empty.textContent = query ? 'Ningún mensaje coincide con tu búsqueda.' : 'Todavía no hay conversaciones guardadas.';
      list.append(empty);
    }
    meta.textContent = query ? 'Pulsa un mensaje para ver la conversación alrededor' : 'Cada mensaje, guardado solo en esta PC';
  }

  search.oninput = () => {
    clearTimeout(timer);
    timer = setTimeout(() => { query = search.value.trim(); last = null; load(true); }, 250);
  };
  more.onclick = () => load(false);
  return { refresh: () => { query = search.value.trim(); last = null; return load(true); } };
}
