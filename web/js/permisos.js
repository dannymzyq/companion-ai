// Las acciones en la PC (companion/actions.py y control.py): la tarjeta «¿Permitir?» de cada una y Ajustes ›
// Acciones (encenderlas, cuánto preguntan, lo «siempre permitido» y lo último que pidió).
// El personaje solo PIDE: la acción se hace si la apruebas aquí (o diciendo «sí»). Los textos vienen del
// servidor (nombres de apps, rutas): siempre como texto, nunca como HTML.
const $ = (id) => document.getElementById(id);
// Lo que pone main.js (initActions): enviar por el WebSocket, avisar, el nombre del personaje y si flota.
let ctx = { send() {}, toast() {}, getName: () => '', isFloating: () => false };

export function showAsk(ev) {
  const card = document.createElement('div');
  card.className = 'ask';
  card.dataset.id = ev.id;
  const head = document.createElement('small');
  head.textContent = `${ctx.getName()} quiere: ${ev.title}`;
  const what = document.createElement('p');
  what.textContent = ev.detail;
  card.append(head, what);
  if (ev.note) { const n = document.createElement('p'); n.className = 'ask-note'; n.textContent = ev.note; card.append(n); }
  const buttons = document.createElement('div');
  buttons.className = 'ask-buttons';
  const options = ev.confirm ? [['allow', 'Sí, hazlo', 'yes'], ['deny', 'No', '']]
    : ev.no_always ? [['allow', 'Permitir', 'yes'], ['deny', 'No', '']]           // el control de ventanas, sin «siempre»
      : [['allow', 'Permitir', 'yes'], ['always', 'Permitir siempre', ''], ['deny', 'No', '']];
  for (const [answer, label, cls] of options) {
    const b = document.createElement('button');
    b.textContent = label;
    if (cls) b.className = cls;
    b.title = answer === 'always' ? 'No volverá a preguntar por este tipo de acción (se quita en Ajustes)' : '';
    b.onclick = () => { ctx.send({ type: 'action_answer', id: ev.id, answer }); buttons.remove(); };
    buttons.append(b);
  }
  card.append(buttons);
  $('asks').append(card);
  if (ctx.isFloating()) document.body.classList.add('hover');
}

export function closeAsk(ev) {
  let card = $('asks').querySelector(`[data-id="${CSS.escape(ev.id)}"]`);
  if (!card) {                                         // se hizo sin preguntar («permitir siempre»): solo se avisa
    ctx.toast(ev.text, !ev.ok);
    return;
  }
  card.classList.add('done');
  card.querySelector('.ask-buttons')?.remove();
  const result = document.createElement('p');
  result.className = 'ask-note';
  result.textContent = ev.ok ? `Hecho. ${ev.text}` : ev.text;
  card.append(result);
  setTimeout(() => card.remove(), 4500);
  if ($('settings').hidden === false) refreshActions();
}

export async function refreshActions() {
  let a;
  try { a = await (await fetch('/api/actions')).json(); } catch { return; }
  $('actions-on').checked = a.enabled;
  $('actions-on').disabled = !a.available;
  $('actions-ask').checked = a.ask;
  $('actions-ask').disabled = a.full;
  $('actions-full').checked = a.full;
  // Con las acciones apagadas, los otros dos no hacen nada: se ven apagados. «Pedir permiso» no aplica con acceso total.
  for (const [id, off] of [['actions-ask', !a.enabled || a.full], ['actions-full', !a.enabled]]) {
    $(id).disabled = off || !a.available;
    $(id).closest('.row').classList.toggle('disabled', off || !a.available);
  }
  $('sum-acciones').textContent = !a.available ? 'No disponibles con este modelo'
    : !a.enabled ? 'Apagadas' : a.full ? 'Activadas · acceso total' : a.ask ? 'Activadas · piden permiso' : 'Activadas';
  $('actions-note').textContent = a.available
    ? 'Puede pedir abrir aplicaciones, webs y carpetas, buscar archivos por nombre, poner temporizadores, controlar la música y el volumen, y usar una aplicación abierta con tu ratón y teclado. Solo lo que le pidas; cuánto pregunta antes se elige abajo.'
    : 'El modelo local que usas ahora es demasiado pequeño para pedir acciones con fiabilidad: elige Gemma 4 E2B o E4B, o el cerebro en la nube.';
  const rows = a.always.map((name) => {
    const row = document.createElement('div');
    const s = document.createElement('span');
    s.textContent = `Siempre permitido: ${a.catalog[name] || name}`;
    const x = document.createElement('button');
    x.textContent = 'Quitar';
    x.title = 'Volver a pedir permiso cada vez';
    x.onclick = async () => {
      await fetch('/api/actions', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ forget_always: name }) });
      refreshActions();
    };
    row.append(s, x);
    return row;
  });
  $('actions-always').replaceChildren(...rows);
  $('actions-log').replaceChildren(...(a.history.length ? a.history.slice(0, 12).map((h) => {
    const row = document.createElement('div');
    const when = document.createElement('b');
    when.textContent = h.when.slice(5, 16);
    const s = document.createElement('span');
    s.textContent = `${h.detail} · ${h.decision}${h.result ? ' · ' + h.result : ''}`;
    row.append(when, s);
    return row;
  }) : [Object.assign(document.createElement('div'), { textContent: 'Todavía no ha pedido ninguna acción.' })]));
}

export function initActions({ send, toast, getName, isFloating }) {
  ctx = { send, toast, getName, isFloating };
  $('control-stop').onclick = () => ctx.send({ type: 'control_stop' });
  $('actions-ask').onchange = async () => {
    await fetch('/api/actions', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ask: $('actions-ask').checked }) });
    refreshActions();
  };
  $('actions-full').onchange = async () => {
    const on = $('actions-full').checked;
    if (on && !confirm('¿Dar acceso total? Hará las acciones de su lista sin preguntarte nunca, también las que elija mientras compartes la pantalla. Lo puedes apagar aquí cuando quieras.')) {
      $('actions-full').checked = false;
      return;
    }
    await fetch('/api/actions', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ full: on }) });
    refreshActions();
  };
  $('actions-on').onchange = async () => {
    await fetch('/api/actions', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ enabled: $('actions-on').checked }) });
    refreshActions();
  };
}
