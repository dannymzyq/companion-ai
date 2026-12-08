// Módulos extra interactivos (N-02, N-04, N-06, N-07, N-08, N-09, N-10, F-03, F-06):
//   · Compañera de Enfoque (Pomodoro con racha diaria)
//   · Presets de personaje + Accesorios 3D acoplables
//   · Diario de recuerdos con búsqueda instantánea FTS, fijado 📌, edición en línea y lista de recordatorios
//   · Mochila del Compañero (exportar/importar sin secretos) + Modo En Casa (emparejamiento LAN opt-in)
//   · Mini-juegos interactivos (Piedra-papel-tijera 1-2-3, Trivia, 20 preguntas, Veo-veo)
//   · Puente MCP local opt-in + Actualización verificada en 1 clic
// Todo el contenido dinámico usa exclusivamente textContent / createElement (cero innerHTML con datos del servidor).
import { ACCESSORY_LIST } from './props.js';
import { initBriefing } from './resumen.js';

const $ = (id) => document.getElementById(id);
const ACC_KEY = 'companion.accessories';

async function jfetch(url, opts) {
  const r = await fetch(url, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Operación no disponible.');
  return data;
}

function fmtMMSS(sec) {
  const s = Math.max(0, Math.round(Number(sec) || 0));
  const m = Math.floor(s / 60), r = s % 60;
  return `${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}`;
}

export function initExtras({ getAvatar, getConfig, send, toast, reloadAll }) {
  // ================================================================ 1. Accesorios 3D y Presets (N-06)
  let activeAcc = [];
  try { activeAcc = JSON.parse(localStorage.getItem(ACC_KEY) || '[]'); } catch { activeAcc = []; }
  if (!Array.isArray(activeAcc)) activeAcc = [];

  function syncAccessories() {
    try { localStorage.setItem(ACC_KEY, JSON.stringify(activeAcc)); } catch {}
    const av = getAvatar();
    if (av && av.setAccessories) av.setAccessories(activeAcc);
    const box = $('accessory-chips');
    if (!box) return;
    box.replaceChildren(...ACCESSORY_LIST.map((item) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.textContent = item.name;
      b.className = activeAcc.includes(item.id) ? 'on' : '';
      b.onclick = () => {
        activeAcc = activeAcc.includes(item.id) ? activeAcc.filter((x) => x !== item.id) : [...activeAcc, item.id];
        syncAccessories();
      };
      return b;
    }));
  }

  async function refreshPresets() {
    const box = $('preset-list');
    if (!box) return;
    let data;
    try { data = await jfetch('/api/presets'); } catch { return; }
    const presets = data.presets || [];
    if (!presets.length) {
      const empty = document.createElement('small');
      empty.className = 'note';
      empty.textContent = 'Guarda combinaciones de modelo 3D, voz, personalidad y accesorios para cambiar en un clic.';
      box.replaceChildren(empty);
      return;
    }
    box.replaceChildren(...presets.map((p) => {
      const row = document.createElement('div');
      row.className = 'model-row';
      const pick = document.createElement('button');
      pick.type = 'button';
      pick.className = 'pick';
      const b = document.createElement('b');
      b.textContent = p.name;
      const sm = document.createElement('small');
      const parts = [p.voice, p.model_id, p.personality_id].filter(Boolean);
      sm.textContent = parts.join(' · ') || 'Combinación guardada';
      pick.append(b, sm);
      pick.onclick = async () => {
        try {
          await jfetch(`/api/presets/${encodeURIComponent(p.id)}/apply`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({}),
          });
          if (Array.isArray(p.accessories)) {
            activeAcc = [...p.accessories];
            syncAccessories();
          }
          await reloadAll();
          toast(`Preset «${p.name}» aplicado.`);
        } catch (e) { toast(e.message, true); }
      };
      const del = document.createElement('button');
      del.type = 'button';
      del.className = 'del';
      del.title = `Quitar ${p.name}`;
      del.textContent = '✕';
      del.onclick = async () => {
        try {
          await jfetch(`/api/presets/${encodeURIComponent(p.id)}`, { method: 'DELETE' });
          refreshPresets();
        } catch (e) { toast(e.message, true); }
      };
      row.append(pick, del);
      return row;
    }));
  }

  const presetSaveBtn = $('preset-save');
  if (presetSaveBtn) {
    presetSaveBtn.onclick = async () => {
      const input = $('preset-name');
      const cfg = getConfig();
      const name = (input && input.value.trim()) || (cfg ? `${cfg.name} favorito` : 'Mi preset');
      try {
        await jfetch('/api/presets', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ name, accessories: activeAcc }),
        });
        if (input) input.value = '';
        await refreshPresets();
        toast(`Preset «${name}» guardado.`);
      } catch (e) { toast(e.message, true); }
    };
  }

  // ================================================================ 2. Pomodoro / Enfoque (N-02)
  let focusState = { phase: 'idle', remaining_sec: 0, streak: 0, completed_today: 0 };
  let focusSyncedAt = performance.now();

  function renderFocus() {
    const chip = $('focus-chip');
    const statusEl = $('focus-status');
    const elapsed = focusState.phase !== 'idle' ? (performance.now() - focusSyncedAt) / 1000 : 0;
    const baseRem = focusState.remaining_s ?? focusState.remaining_sec ?? 0;
    const rem = Math.max(0, baseRem - elapsed);
    const active = focusState.phase === 'work' || focusState.phase === 'break';

    if (chip) {
      chip.hidden = !active;
      if (active) {
        const tag = focusState.phase === 'work' ? 'Enfoque' : 'Descanso';
        chip.textContent = `${tag} ${fmtMMSS(rem)}${focusState.streak ? ` · 🔥${focusState.streak}` : ''}`;
      }
    }
    if (statusEl) {
      if (active) {
        const label = focusState.phase === 'work' ? 'Concentración en marcha' : 'Pausa de descanso';
        statusEl.textContent = `${label}: quedan ${fmtMMSS(rem)} · Hoy: ${focusState.completed_today || 0} bloques · Racha: ${focusState.streak || 0} días.`;
      } else {
        statusEl.textContent = `Sin sesión activa · Hoy: ${focusState.completed_today || 0} bloques · Racha: ${focusState.streak || 0} días.`;
      }
    }
    const stopBtn = $('focus-stop');
    if (stopBtn) stopBtn.hidden = !active;
  }

  async function refreshFocus() {
    try {
      focusState = await jfetch('/api/focus');
      focusSyncedAt = performance.now();
      renderFocus();
    } catch { /* edición sin endpoint de enfoque */ }
  }

  async function startFocus(workMin, breakMin) {
    try {
      focusState = await jfetch('/api/focus', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action: 'start', work_min: workMin, break_min: breakMin }),
      });
      focusSyncedAt = performance.now();
      renderFocus();
      toast(`Enfoque iniciado (${workMin}/${breakMin} min).`);
    } catch (e) { toast(e.message, true); }
  }

  async function stopFocus() {
    try {
      focusState = await jfetch('/api/focus', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action: 'stop' }),
      });
      focusSyncedAt = performance.now();
      renderFocus();
      toast('Sesión de enfoque detenida.');
    } catch (e) { toast(e.message, true); }
  }

  if ($('focus-25')) $('focus-25').onclick = () => startFocus(25, 5);
  if ($('focus-50')) $('focus-50').onclick = () => startFocus(50, 10);
  if ($('focus-stop')) $('focus-stop').onclick = stopFocus;
  setInterval(() => { if (focusState.phase !== 'idle') renderFocus(); }, 1000);

  function onFocusEvent(ev) {
    focusState = { ...focusState, ...ev };
    focusSyncedAt = performance.now();
    renderFocus();
  }

  // ================================================================ 3. Diario de Recuerdos FTS + Recordatorios (N-07, F-03)
  let memTimer = 0;

  async function refreshMemory(query = null) {
    const box = $('memory-list');
    if (!box) return;
    const q = query !== null ? query : ($('memory-search') ? $('memory-search').value.trim() : '');
    let data = null;
    try {
      data = await jfetch(`/api/memory/diary?q=${encodeURIComponent(q)}`);
    } catch {
      try {
        const legacy = await jfetch('/api/memory');
        data = {
          items: (legacy.facts || []).map((f, idx) => ({ id: idx, content: f, pinned: false, legacy: true })),
          diary: legacy.summaries || [],
          can_undo: !!legacy.can_undo,
        };
      } catch { return; }
    }

    const rows = [];
    if (data.can_undo && !q) {
      const undo = document.createElement('button');
      undo.type = 'button';
      undo.className = 'ghost';
      undo.textContent = 'Deshacer el último orden automático de recuerdos';
      undo.onclick = async () => { await fetch('/api/memory/undo', { method: 'POST' }); refreshMemory(); };
      rows.push(undo);
    }

    for (const item of data.items || []) {
      const itemText = item.fact ?? item.content ?? '';
      const row = document.createElement('div');
      row.className = 'mem-item' + (item.pinned ? ' pinned' : '');
      const text = document.createElement('span');
      text.textContent = itemText;

      if (!item.legacy) {
        const pin = document.createElement('button');
        pin.type = 'button';
        pin.className = 'mem-btn' + (item.pinned ? ' on' : '');
        pin.textContent = '📌';
        pin.title = item.pinned ? 'Quitar fijado' : 'Fijar recuerdo (nunca se resume ni se descarta)';
        pin.onclick = async () => {
          try {
            await jfetch(`/api/memory/item/${item.id}`, {
              method: 'PATCH',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ pinned: !item.pinned }),
            });
            refreshMemory();
          } catch (e) { toast(e.message, true); }
        };

        const edit = document.createElement('button');
        edit.type = 'button';
        edit.className = 'mem-btn';
        edit.textContent = '✎';
        edit.title = 'Editar este recuerdo';
        edit.onclick = () => {
          const inp = document.createElement('input');
          inp.type = 'text';
          inp.className = 'mem-edit-input';
          inp.value = itemText;
          inp.maxLength = 280;
          const save = async () => {
            const val = inp.value.trim();
            if (!val || val === itemText) { refreshMemory(); return; }
            try {
              await jfetch(`/api/memory/item/${item.id}`, {
                method: 'PATCH',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ fact: val }),
              });
              refreshMemory();
            } catch (e) { toast(e.message, true); refreshMemory(); }
          };
          inp.onkeydown = (ev) => {
            if (ev.key === 'Enter') { ev.preventDefault(); save(); }
            else if (ev.key === 'Escape') { ev.stopPropagation(); refreshMemory(); }
          };
          inp.onblur = save;
          row.replaceChildren(inp);
          inp.focus();
        };
        row.append(pin, text, edit);
      } else {
        row.append(text);
      }

      const del = document.createElement('button');
      del.type = 'button';
      del.textContent = '✕';
      del.title = 'Olvidar esto';
      del.onclick = async () => {
        await fetch('/api/memory/forget', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ fact: item.fact || item.content }),
        });
        refreshMemory();
      };
      row.append(del);
      rows.push(row);
    }

    for (const s of (data.summaries || data.diary || []).slice().reverse()) {
      const row = document.createElement('div');
      const date = document.createElement('b');
      date.textContent = s.date || '';
      const text = document.createElement('span');
      text.textContent = s.text || '';
      row.append(date, text);
      rows.push(row);
    }

    if (!rows.length) {
      const empty = document.createElement('div');
      empty.textContent = q ? 'Ningún recuerdo coincide con tu búsqueda.' : 'Todavía no hay recuerdos guardados.';
      rows.push(empty);
    }
    box.replaceChildren(...rows);
  }

  const memSearch = $('memory-search');
  if (memSearch) {
    memSearch.oninput = () => {
      clearTimeout(memTimer);
      memTimer = setTimeout(() => refreshMemory(memSearch.value.trim()), 200);
    };
  }

  async function refreshReminders() {
    const box = $('reminders-list');
    if (!box) return;
    let data;
    try { data = await jfetch('/api/reminders'); } catch { return; }
    const items = data.reminders || [];
    if (!items.length) {
      const empty = document.createElement('div');
      empty.textContent = 'No hay recordatorios ni temporizadores pendientes.';
      box.replaceChildren(empty);
      return;
    }
    box.replaceChildren(...items.map((r) => {
      const row = document.createElement('div');
      const when = document.createElement('b');
      const dt = new Date((r.due_ts || 0) * 1000);
      when.textContent = Number.isNaN(dt.getTime()) ? '' : dt.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
      const txt = document.createElement('span');
      txt.textContent = `${r.kind === 'timer' ? '⏱ ' : '🔔 '}${r.text}`;
      const del = document.createElement('button');
      del.type = 'button';
      del.textContent = '✕';
      del.title = 'Cancelar aviso';
      del.onclick = async () => {
        try {
          await jfetch(`/api/reminders/${r.id}`, { method: 'DELETE' });
          refreshReminders();
        } catch (e) { toast(e.message, true); }
      };
      row.append(when, txt, del);
      return row;
    }));
  }

  // ================================================================ 4. Mochila + Modo En Casa (N-04)
  if ($('backpack-export')) {
    $('backpack-export').onclick = async () => {
      try {
        const pack = await jfetch('/api/backpack');
        const blob = new Blob([JSON.stringify(pack, null, 2)], { type: 'application/json' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        const stamp = new Date().toISOString().slice(0, 10);
        a.href = url;
        a.download = `mochila-companion-${stamp}.json`;
        document.body.append(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 4000);
        toast('Mochila exportada (sin claves ni secretos).');
      } catch (e) { toast(e.message, true); }
    };
  }
  // Importar (28 nov 2026): un diálogo propio dice qué trae la mochila y deja elegir si usar su perfil (con el año de
  // nacimiento, que decide los temas +18) y su personalidad; los dos empiezan sin marcar. El confirm() del navegador
  // no sirve: en la app del iPhone no sale. Lo que no se elige ni se manda, así que tampoco lo cambia una edición sin
  // actualizar (el teléfono o Companion Live de la 0.11.1, que aplicaban todo lo que llegaba).
  const PACK = 'companion-backpack-v1';
  const count = (n, one, many) => (n ? `${n} ${n === 1 ? one : many}` : '');
  const joinEs = (xs) => (xs.length > 1 ? `${xs.slice(0, -1).join(', ')} y ${xs[xs.length - 1]}` : xs[0] || '');
  const adultYear = (y) => Number.isInteger(Number(y)) && Number(y) > 0 && new Date().getFullYear() - Number(y) - 1 >= 18;
  // Las mochilas de todas las ediciones: la PC las marca con `format` y el teléfono y Companion Live con `schema`;
  // el recuerdo es `fact` o `content`, y la personalidad elegida va en `personality.selected` o en `personality_id`.
  const readPack = (raw) => {
    if (!raw || typeof raw !== 'object' || ![raw.format, raw.schema].includes(PACK)) return null;
    const list = (v) => (Array.isArray(v) ? v : []);
    const pers = raw.personality && typeof raw.personality === 'object' ? raw.personality : {};
    const custom = (Array.isArray(pers.custom) ? pers.custom : list(raw.custom_personalities)).filter((c) => c && typeof c === 'object');
    return {
      ...raw, format: PACK, schema: PACK,
      memories: list(raw.memories).map((m) => (m && typeof m === 'object' ? { ...m, fact: m.fact || m.content || '' } : { fact: String(m || '') })),
      summaries: list(raw.summaries), presets: list(raw.presets),
      personality: { selected: typeof (pers.selected || raw.personality_id) === 'string' ? (pers.selected || raw.personality_id) : '', custom },
      custom_personalities: custom,
    };
  };
  const profileChange = (pack) => {
    const p = pack.profile;
    if (!p || typeof p !== 'object' || !String(p.name || '').trim() || !p.birth_year) return null;
    const now = (getConfig() || {}).profile || {};
    const name = String(p.name).trim().slice(0, 40);
    if (name === String(now.name || '').trim() && Number(p.birth_year) === Number(now.birth_year) && String(p.gender || '') === String(now.gender || '')) return null;
    let text = `Usar su perfil: te llamaría «${name}», con año de nacimiento ${p.birth_year}`;
    text += now.name ? ` (ahora: «${now.name}», ${now.birth_year}).` : '.';
    if (adultYear(p.birth_year) !== adultYear(now.birth_year)) text += ' Ese año cambia si se permiten los temas +18.';
    return text;
  };
  const personalityChange = async (pack) => {
    const id = pack.personality.selected;
    const cur = (getConfig() || {}).personality || {};
    if (!id || id === cur.id) return null;
    let name = (pack.personality.custom.find((c) => c.id === id) || {}).name;
    if (!name) {
      try { name = ((await jfetch('/api/personality')).personalities || []).find((p) => p.id === id)?.name; } catch { /* sin nombre */ }
    }
    if (!name) return null;                // una propia de otro equipo que no viene en la mochila: no se puede elegir
    return `Cambiar a su personalidad, «${String(name).slice(0, 40)}»${cur.name ? ` (ahora: «${cur.name}»)` : ''}.`;
  };
  const packBody = (pack, useProfile, usePersonality) => {
    const body = { ...pack, use_profile: useProfile, use_personality: usePersonality };
    delete body.merge;                                   // importar nunca borra lo que ya hay
    if (!useProfile) { delete body.profile; delete body.morning_briefing; }
    if (usePersonality) body.personality_id = pack.personality.selected;
    else { delete body.personality_id; body.personality = { custom: pack.personality.custom }; }
    return body;
  };
  const askImport = (lines, choices) => new Promise((resolve) => {
    const dlg = document.createElement('dialog');
    dlg.className = 'ask';
    const title = document.createElement('h3');
    title.textContent = 'Importar mochila';
    dlg.append(title, ...lines.map((t) => Object.assign(document.createElement('p'), { textContent: t })));
    const boxes = choices.map(({ key, text }) => {
      const label = document.createElement('label');
      const box = Object.assign(document.createElement('input'), { type: 'checkbox' });
      label.append(box, Object.assign(document.createElement('span'), { textContent: text }));
      dlg.append(label);
      return [key, box];
    });
    const row = Object.assign(document.createElement('div'), { className: 'ask-actions' });
    const no = Object.assign(document.createElement('button'), { type: 'button', className: 'ghost', textContent: 'Cancelar' });
    const yes = Object.assign(document.createElement('button'), { type: 'button', className: 'primary', textContent: 'Importar' });
    row.append(no, yes);
    dlg.append(row);
    let closed = false;
    const done = (ok) => {
      if (closed) return;
      closed = true;
      if (dlg.open && typeof dlg.close === 'function') dlg.close();
      dlg.remove();
      resolve(ok ? Object.fromEntries(boxes.map(([key, box]) => [key, box.checked])) : null);
    };
    no.onclick = () => done(false);
    yes.onclick = () => done(true);
    dlg.addEventListener('cancel', (ev) => { ev.preventDefault(); done(false); });     // Esc
    document.body.append(dlg);
    if (typeof dlg.showModal === 'function') dlg.showModal(); else dlg.setAttribute('open', '');
    yes.focus();
  });
  const importedText = (res) => {
    const parts = [count(res.imported_memories || 0, 'recuerdo nuevo', 'recuerdos nuevos'),
      count(res.imported_summaries || 0, 'resumen', 'resúmenes'),
      count(res.imported_personalities || 0, 'personalidad propia', 'personalidades propias'),
      count(res.imported_presets || 0, 'perfil de personaje', 'perfiles de personaje')].filter(Boolean);
    const also = [res.profile_changed && 'el perfil es el de la mochila',
      res.personality_changed && 'la personalidad elegida es la suya'].filter(Boolean);
    return `Mochila importada: ${parts.length ? joinEs(parts) : 'no había nada nuevo'}${also.length ? `; ${joinEs(also)}` : ''}.`;
  };
  if ($('backpack-import-btn') && $('backpack-file')) {
    $('backpack-import-btn').onclick = () => $('backpack-file').click();
    $('backpack-file').onchange = async (e) => {
      const f = e.target.files[0];
      e.target.value = '';
      if (!f) return;
      let pack = null;
      try { pack = readPack(JSON.parse(await f.text())); } catch { /* no es JSON */ }
      if (!pack) { toast('Ese archivo no es una mochila de Companion.', true); return; }
      try {
        const choices = [];
        const prof = profileChange(pack);
        if (prof) choices.push({ key: 'profile', text: prof });
        const pers = await personalityChange(pack);
        if (pers) choices.push({ key: 'personality', text: pers });
        const parts = [count(pack.memories.length, 'recuerdo', 'recuerdos'),
          count(pack.summaries.length, 'resumen de conversaciones', 'resúmenes de conversaciones'),
          count(pack.personality.custom.length, 'personalidad propia', 'personalidades propias'),
          count(pack.presets.length, 'perfil de personaje', 'perfiles de personaje')].filter(Boolean);
        if (!parts.length && !choices.length) { toast('Esa mochila no trae nada que añadir.'); return; }
        const lines = [parts.length ? `Trae ${joinEs(parts)}. Se añade lo que no tengas ya, y no se borra nada.`
          : 'No trae recuerdos ni personalidades.'];
        if (choices.length) lines.push('Tu perfil y tu personalidad se quedan como están, salvo lo que marques:');
        const pick = await askImport(lines, choices);
        if (!pick) return;
        const res = await jfetch('/api/backpack', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(packBody(pack, !!pick.profile, !!pick.personality)),
        });
        await reloadAll();
        toast(importedText(res));
      } catch (err) {
        toast(err.message || 'No se pudo importar la mochila.', true);
      }
    };
  }

  let pairUrlNow = '';
  // Con varias IP (Wi-Fi y Tailscale, por ejemplo) se elige cuál enseñar; el código QR (28 nov 2026) es el de esa.
  let pairIndex = 0;
  let pairKey = '';
  let pairVersion = 0;
  const pickPairUrl = (st) => {
    const list = (st && (st.pair_urls && st.pair_urls.length ? st.pair_urls : st.urls)) || [];
    if (pairIndex >= list.length) pairIndex = 0;
    return list[pairIndex] || (st && st.url) || '';
  };
  const TAILSCALE = /^https?:\/\/100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\./;
  function showPairingQr(st) {
    const box = $('pairing-qr-box');
    const img = $('pairing-qr');
    if (!box || !img) return;
    const links = (st.enabled && st.listening && st.pair_urls) || [];
    box.hidden = !links.length;
    if (!links.length) { img.removeAttribute('src'); return; }
    const key = links.join('|');                  // cambia con la IP o al renovar el enlace: hay que pedir otro
    if (key !== pairKey) { pairKey = key; pairVersion += 1; }
    img.src = `/api/pairing/qr.svg?i=${pairIndex}&v=${pairVersion}`;
    const row = $('pairing-ip-row');
    const sel = $('pairing-ip');
    if (!row || !sel) return;
    row.hidden = links.length < 2;
    if (row.hidden) return;
    sel.replaceChildren(...(st.urls || []).map((u, i) => Object.assign(document.createElement('option'), {
      value: String(i), textContent: `${u.replace(/^https?:\/\//, '').replace(/:\d+$/, '')}${TAILSCALE.test(u) ? ' (Tailscale)' : ''}`,
    })));
    sel.value = String(pairIndex);
    sel.onchange = () => { pairIndex = Number(sel.value) || 0; showPairing(st); };
  }
  // Si escucha en la red (y en qué direcciones), si va cifrado, o por qué no pudo.
  const pairingText = (st) => {
    if (!st.enabled) return '';
    if (!st.listening) return st.error || 'No está escuchando en la red.';
    const urls = (st.urls || []).join(' · ');
    return st.secure ? `Escuchando en tu red, cifrado: ${urls}`
      : `Escuchando en tu red sin cifrar (${urls}): úsalo solo en casa; en el teléfono no habrá micrófono, escríbele.`;
  };
  function showPairing(st) {
    pairUrlNow = pickPairUrl(st);
    if ($('pairing-box')) $('pairing-box').hidden = !st.enabled;
    if ($('pairing-url')) {
      $('pairing-url').textContent = pairUrlNow.replace(/#.*$/, '');      // la huella (#fp=…) se copia, pero no estorba a la vista
      $('pairing-url').hidden = !pairUrlNow;
    }
    if ($('pairing-state')) $('pairing-state').textContent = pairingText(st);
    const fp = $('pairing-fp');
    if (fp) {
      fp.textContent = st.enabled && st.fingerprint ? `Huella del certificado (SHA-256): ${st.fingerprint}` : '';
      fp.hidden = !fp.textContent;
    }
    showPairingQr(st);
  }
  async function refreshPairing() {
    const sw = $('pairing-on');
    const box = $('pairing-box');
    if (!sw || !box) return;
    let st;
    try { st = await jfetch('/api/pairing'); } catch { sw.closest('.set-card')?.setAttribute('hidden', ''); return; }
    sw.checked = !!st.enabled;
    showPairing(st);
  }

  if ($('pairing-on')) {
    $('pairing-on').onchange = async () => {
      try {
        const st = await jfetch('/api/pairing', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ enabled: $('pairing-on').checked }),
        });
        showPairing(st);
        if (!st.enabled) toast('Modo En Casa desactivado: ya no escucha en la red.');
        else if (st.listening) toast('Modo En Casa activado en tu red local.');
        else toast(pairingText(st), true);
      } catch (e) {
        $('pairing-on').checked = !$('pairing-on').checked;
        toast(e.message, true);
      }
    };
  }
  if ($('pairing-copy')) {
    $('pairing-copy').onclick = async () => {
      if (!pairUrlNow) return;
      try {
        await navigator.clipboard.writeText(pairUrlNow);
        toast('Enlace de emparejamiento copiado.');
      } catch { toast(pairUrlNow); }
    };
  }
  if ($('pairing-rotate')) {
    $('pairing-rotate').onclick = async () => {
      try {
        const st = await jfetch('/api/pairing', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ enabled: true, rotate: true }),
        });
        showPairing(st);
        toast('Enlace renovado: el anterior ya no sirve y los teléfonos conectados se desconectaron.');
      } catch (e) { toast(e.message, true); }
    };
  }

  // ================================================================ 5. Mini-Juegos + RPS 1-2-3 (N-08)
  const rpsBar = $('rps-bar');
  for (const b of document.querySelectorAll('[data-game]')) {
    b.onclick = () => {
      const g = b.dataset.game;
      send({ type: 'game', game: g });
      if (rpsBar) rpsBar.hidden = g !== 'rps';
      $('settings').hidden = true;
    };
  }
  if (rpsBar) {
    for (const b of rpsBar.querySelectorAll('[data-rps]')) {
      b.onclick = () => send({ type: 'text', text: b.dataset.rps });
    }
    const closeRps = $('rps-close');
    if (closeRps) closeRps.onclick = () => { rpsBar.hidden = true; };
  }

  function onRpsEvent(ev) {
    if (rpsBar) rpsBar.hidden = false;
    const av = getAvatar();
    const choice = ev.pick || ev.choice;
    if (av && choice) {
      const map = { piedra: '_rps_piedra', papel: '_rps_papel', tijera: '_rps_tijera' };
      const g = map[choice];
      if (g) av.playGesture(g);
    }
  }

  // ================================================================ 6. Puente MCP Local (N-10) & Resumen matutino (N-09)
  async function refreshMcp() {
    const sw = $('mcp-on');
    const list = $('mcp-list');
    if (!sw || !list) return;
    let st;
    try { st = await jfetch('/api/mcp'); } catch { sw.closest('.set-card')?.setAttribute('hidden', ''); return; }
    sw.checked = !!st.enabled;
    const servers = st.servers || [];
    const tools = st.tools || [];
    const rows = servers.map((srv) => {
      const row = document.createElement('div');
      const b = document.createElement('b');
      b.textContent = srv.name || 'MCP';
      const s = document.createElement('span');
      const count = tools.filter((t) => (t.server_id && t.server_id === srv.id) || t.server_name === srv.name || t.server === srv.name).length;
      const detail = srv.command ? [srv.command, ...(srv.args || [])].join(' ') : (srv.url || '');
      const err = st.enabled && (st.errors || {})[srv.id];
      const marks = [srv.lan ? 'tu red, siempre con permiso' : '', srv.has_token ? 'con clave' : ''].filter(Boolean);
      s.textContent = [detail, ...marks, err || `${count} herramientas`].filter(Boolean).join(' · ');
      const del = document.createElement('button');
      del.type = 'button';
      del.textContent = '✕';
      del.onclick = async () => {
        try {
          await jfetch('/api/mcp', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ remove_id: srv.id }),
          });
          refreshMcp();
        } catch (e) { toast(e.message, true); }
      };
      row.append(b, s, del);
      return row;
    });
    if (!rows.length) {
      const empty = document.createElement('div');
      empty.textContent = 'Ningún servidor añadido (de esta PC o de tu red de casa, nunca de internet).';
      rows.push(empty);
    }
    list.replaceChildren(...rows);
  }

  if ($('mcp-on')) {
    $('mcp-on').onchange = async () => {
      try {
        await jfetch('/api/mcp', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ enabled: $('mcp-on').checked }),
        });
        refreshMcp();
      } catch (e) { toast(e.message, true); }
    };
  }
  if ($('mcp-add')) {
    $('mcp-add').onclick = async () => {
      const nameEl = $('mcp-name'), urlEl = $('mcp-url'), tokenEl = $('mcp-token');
      const name = (nameEl && nameEl.value.trim()) || 'local';
      const raw = (urlEl && urlEl.value.trim()) || '';
      const token = (tokenEl && tokenEl.value.trim()) || '';
      if (!raw) { toast('Escribe la dirección del servidor MCP (de esta PC o de tu red, como http://192.168.1.50:8123/api/mcp).', true); return; }
      try {
        const st = await jfetch('/api/mcp', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ enabled: true, add: { name, url: raw, token } }),
        });
        if (nameEl) nameEl.value = '';
        if (urlEl) urlEl.value = '';
        if (tokenEl) tokenEl.value = '';                 // la clave no se queda en la página
        refreshMcp();
        const added = (st.servers || [])[(st.servers || []).length - 1];
        const err = added && (st.errors || {})[added.id];
        if (err) toast(`Servidor MCP «${name}» añadido, pero no da sus herramientas: ${err}`, true);
        else toast(`Servidor MCP «${name}» conectado.`);
      } catch (e) { toast(e.message, true); }
    };
  }

  const briefingUI = initBriefing({ toast });       // resumen matutino, con el tiempo y tu calendario

  syncAccessories();
  refreshFocus();

  return {
    syncAccessories,
    refreshPresets,
    refreshFocus,
    refreshMemory,
    refreshReminders,
    refreshPairing,
    refreshMcp,
    onFocusEvent,
    onRpsEvent,
    applyConfig(cfg) {
      briefingUI.applyConfig(cfg);
    },
  };
}

export function createUpdateApplyButton(updateInfo, toast) {
  if (!updateInfo || !updateInfo.asset_url) return null;
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.className = 'mini primary-mini';
  btn.style.marginLeft = '8px';
  btn.textContent = 'Actualizar ahora';
  btn.onclick = async () => {
    btn.disabled = true;
    btn.textContent = 'Verificando descarga…';
    try {
      const r = await fetch('/api/update/apply', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({}),
      });
      const data = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(data.detail || 'No se pudo descargar la actualización.');
      toast('Instalador verificado (SHA-256) y abierto.');
      btn.textContent = 'Descargado ✓';
    } catch (e) {
      toast(e.message || 'Error al actualizar.', true);
      btn.disabled = false;
      btn.textContent = 'Actualizar ahora';
    }
  };
  return btn;
}
