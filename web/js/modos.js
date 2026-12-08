// Ajustes › Modo de funcionamiento: un solo selector (En vivo, Nube + voz en tu PC, Solo nube, 100 % en tu PC) y,
// debajo, solo los ajustes del modo elegido: el proveedor «En vivo» (Live API), «solo nube», el oído y la clave de Groq.
// Antes lo mismo se decidía en cuatro sitios (modo rápido, «en vivo», «solo nube» y «dónde piensa»); ahora hay un
// solo selector y debajo solo se ven los ajustes del modo elegido (21 nov 2026, «más fácil de entender»).
const $ = (id) => document.getElementById(id);
// Lo que pone main.js (initModes): la configuración actual, aplicarla o volver a pedirla, y avisar.
let ctx = { getConfig: () => null, applyConfig() {}, refreshConfig() {}, toast() {} };

const MODE_NAMES = { live: 'En vivo', hybrid: 'Nube + voz en tu PC', cloud: 'Solo nube', local: '100 % en tu PC' };
let modePending = null;            // modo elegido que aún no se puede activar (le falta la clave)
export const currentMode = (cfg) => (cfg.gemini_live ? 'live' : cfg.cloud_only ? 'cloud' : cfg.llm.provider === 'local' ? 'local' : 'hybrid');
export function drawModes(cfg) {
  if (!$('modes') || !cfg) return;
  const active = currentMode(cfg);
  if (modePending === active) modePending = null;
  const shown = modePending || active;
  for (const b of $('modes').querySelectorAll('[data-mode]')) {
    b.classList.toggle('on', b.dataset.mode === active);
    b.classList.toggle('preview', b.dataset.mode === shown && shown !== active);
    b.setAttribute('aria-checked', String(b.dataset.mode === active));
  }
  for (const el of document.querySelectorAll('#mode-settings [data-modes]')) el.hidden = !el.dataset.modes.split(' ').includes(shown);
  $('mode-settings-title').textContent = `Ajustes de «${MODE_NAMES[shown]}»`;
  const lv = cfg.live || {};
  const nowParts = {
    live: ['En uso: En vivo', ` con ${lv.name || 'Gemini Live'}. Te oye, piensa y habla en la nube; tu tarjeta gráfica queda libre.`],
    hybrid: ['En uso: Nube + voz en tu PC.', ` Piensa con ${cfg.cloud.name}${cfg.cloud.has_key ? '' : ' (falta la clave)'} y habla con ${cfg.voice || 'su voz'} desde tu PC.`],
    cloud: ['En uso: Solo nube.', ` Cerebro (${cfg.cloud.name}), oído y voz por internet; nada se carga en tu tarjeta.`],
    local: ['En uso: 100 % en tu PC.', ` Piensa con ${cfg.local_model} en Ollama; nada sale de tu PC.`],
  }[active];
  const wait = shown !== active
    ? (shown === 'live' ? `Para activar «En vivo» falta la clave de ${lv.providers ? (lv.providers.find((p) => p.id === $('live-provider').value) || {}).name : 'su proveedor'}: escríbela abajo y pulsa «Guardar y activar».`
      : `Para activar «${MODE_NAMES[shown]}» falta la clave del cerebro en la nube: pulsa «Cambiar».`)
    : '';
  const modeNowEl = $('mode-now');
  modeNowEl.replaceChildren();
  modeNowEl.classList.toggle('warn', !!wait);
  if (wait) {
    modeNowEl.textContent = wait;
  } else if (nowParts) {
    const b = document.createElement('b');
    b.textContent = nowParts[0];
    modeNowEl.append(b, document.createTextNode(nowParts[1]));
  }
  $('live-save').textContent = shown === 'live' && active !== 'live' ? 'Guardar y activar' : 'Guardar';
}
async function chooseMode(m) {
  const cfg = ctx.getConfig();
  if (!cfg || m === currentMode(cfg)) { modePending = null; drawModes(cfg); return; }
  const done = (msg) => { modePending = null; ctx.toast(msg); restartHint(); };
  if (m === 'live') {
    // Con otro proveedor elegido en la lista (sin guardar) se activaría el anterior: primero hay que guardarlo.
    const picked = $('live-provider').value;
    if (!(cfg.live && cfg.live.has_key) || (picked && picked !== cfg.live.provider)) {
      modePending = 'live'; drawModes(cfg); $('live-key').focus(); return;
    }
    if (await postSetup({ gemini_live: true })) done('Modo «En vivo» activado.');
  } else if (m === 'hybrid' || m === 'cloud') {
    if (!cfg.cloud.has_key) { modePending = m; drawModes(cfg); return; }
    const body = m === 'cloud' ? { gemini_live: false, cloud_only: true }
      : { gemini_live: false, cloud_only: false, provider: 'gemini', voice_engine: 'completa', ear: { engine: 'local' } };
    if (await postSetup(body)) done(`Modo «${MODE_NAMES[m]}» activado.`);
  } else if (m === 'local') {
    if (await postSetup({ gemini_live: false, cloud_only: false, provider: 'local', ear: { engine: 'local' } })) done('Modo «100 % en tu PC» activado.');
  }
}

async function postSetup(body, fail = 'No se pudo guardar.') {
  const r = await fetch('/api/setup', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  if (r.ok) { ctx.applyConfig(await r.json()); return true; }
  let msg = fail;
  try { msg = (await r.json()).detail || fail; } catch { /* sin detalle */ }
  ctx.toast(msg, true);
  ctx.refreshConfig();
  return false;
}
const restartHint = () => { if (ctx.getConfig().stt.restart_frees) ctx.toast('Listo. Para devolver toda la memoria que usaba el oído local, reinicia el companion.'); };

// ---------------------------------------------------------------- proveedor en vivo (Live API)
let liveCfg = null;
export function drawLive(lv, provider = null) {
  liveCfg = lv;
  const sel = $('live-provider');
  if (!sel) return;
  if (!sel.options.length) {
    sel.replaceChildren(...lv.providers.map((p) => new Option(`${p.name}${p.free ? ` · ${p.free}` : ''}`, p.id)));
  }
  if (document.activeElement && $('live-box').contains(document.activeElement) && !provider) return;   // está escribiendo
  const id = provider || lv.provider;
  sel.value = id;
  const p = lv.providers.find((x) => x.id === id) || lv.providers[0];
  const same = id === lv.provider;
  $('live-key').value = '';
  $('live-key').placeholder = same && lv.has_key
    ? (lv.own_key ? 'Clave guardada (escribe otra para cambiarla)' : 'Usa la clave de Gemini del cerebro')
    : `Clave de ${p.name}`;
  $('live-url').hidden = $('live-url-label').hidden = id !== 'custom';
  if (id === 'custom') $('live-url').closest('details').open = true;
  $('live-url').value = same ? (lv.url || '') : '';
  $('live-models').replaceChildren(...(p.models || []).map((m) => new Option(m, m)));
  $('live-model').value = same ? lv.model : ((p.models || [])[0] || '');
  $('live-voice').replaceChildren(new Option('Automática (según el personaje)', ''), ...(p.voices || []).map((v) => new Option(v, v)));
  $('live-voice').value = same ? (lv.voice || '') : '';
  $('live-keys').hidden = !p.keys;
  if (p.keys) $('live-keys').href = p.keys;
  $('live-note').textContent = p.note || '';
  $('live-state').textContent = same ? (lv.has_key ? `En uso: ${p.name}.` : `Falta la clave de ${p.name}.`) : 'Sin guardar.';
  $('qmode-live-name').textContent = `${lv.name} · 0 GB GPU`;
  if (modePending === 'live' && ctx.getConfig()) drawModes(ctx.getConfig());
}

export function initModes({ getConfig, applyConfig, refreshConfig, toast }) {
  ctx = { getConfig, applyConfig, refreshConfig, toast };
  if ($('modes')) for (const b of $('modes').querySelectorAll('[data-mode]')) b.onclick = () => chooseMode(b.dataset.mode);
  $('cloud-only').onchange = async () => { if (await postSetup({ cloud_only: $('cloud-only').checked })) restartHint(); };
  if ($('live-provider')) {
    $('live-provider').onchange = () => liveCfg && drawLive(liveCfg, $('live-provider').value);
    $('live-save').onclick = async () => {
      const body = { provider: $('live-provider').value, model: $('live-model').value.trim(), voice: $('live-voice').value };
      const key = $('live-key').value.trim();
      if (key) body.key = key;
      if (body.provider === 'custom') body.url = $('live-url').value.trim();
      const activate = modePending === 'live';
      if (await postSetup(activate ? { live: body, gemini_live: true } : { live: body })) {
        $('live-key').value = '';
        if (activate) modePending = null;
        ctx.toast(activate ? 'Modo «En vivo» activado.' : 'Proveedor en vivo guardado.');
        drawModes(ctx.getConfig());
      }
    };
  }

  if ($('gemini-live')) $('gemini-live').onchange = async () => { if (await postSetup({ gemini_live: $('gemini-live').checked })) restartHint(); };
  for (const b of $('ear').children) b.onclick = async () => { if (await postSetup({ ear: { engine: b.dataset.value } })) restartHint(); };
  $('groq-save').onclick = async () => {
    const key = $('groq-key').value.trim();
    if (!key) { ctx.toast('Pega primero la clave de Groq.', true); return; }
    $('groq-save').disabled = true;
    if (await postSetup({ ear: { groq_key: key } })) { $('groq-key').value = ''; ctx.toast('Clave de Groq guardada.'); }
    $('groq-save').disabled = false;
  };
}
