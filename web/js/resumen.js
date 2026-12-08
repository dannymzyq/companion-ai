// Resumen de la mañana (Ajustes › Personaje): el interruptor y, opcionales, la ciudad para el tiempo y el enlace
// privado del calendario (companion/briefing.py). El enlace nunca vuelve del servidor, solo `has_calendar`: el campo
// se vacía al guardarlo y en su lugar sale «Calendario conectado».
const $ = (id) => document.getElementById(id);

async function postSetup(body) {
  const r = await fetch('/api/setup', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'No se pudo guardar.');
  return data;
}

export function initBriefing({ toast = () => {} } = {}) {
  const chk = $('morning-briefing');
  const box = $('briefing-extra');
  const city = $('briefing-city');
  const citySave = $('briefing-city-save');
  const ics = $('briefing-ics');
  const icsSave = $('briefing-ics-save');
  const icsRow = $('briefing-ics-row');
  const icsOn = $('briefing-ics-on');
  const icsRemove = $('briefing-ics-remove');
  let savedCity = '';
  // Solo la PC y el Mac traen `briefing` en la configuración. Sin él (teléfono, Companion Live) nadie guardaría la
  // ciudad ni el calendario, así que la tarjeta no sale: empieza oculta en index.html. Una respuesta sin `briefing`
  // no la vuelve a esconder.
  let supported = false;
  const showBox = () => { if (box) box.hidden = !(supported && chk && chk.checked); };

  // `force`: tras guardar se pone lo guardado aunque el campo tenga el foco (con Intro no lo pierde).
  function apply(cfg, force = false) {
    if (!cfg) return;
    if (chk && cfg.morning_briefing !== undefined) chk.checked = !!cfg.morning_briefing;
    const b = cfg.briefing;
    if (b) supported = true;
    showBox();
    if (!b) return;
    savedCity = b.city || '';
    if (city && (force || document.activeElement !== city)) city.value = savedCity;
    if (icsRow) icsRow.hidden = !!b.has_calendar;
    if (icsOn) icsOn.hidden = !b.has_calendar;
  }

  async function save(body, button, done) {
    if (button) button.disabled = true;
    try {
      const cfg = await postSetup({ briefing: body });
      apply(cfg, true);
      toast(done(cfg.briefing || {}));
    } catch (e) {
      toast(e.message, true);
    } finally {
      if (button) button.disabled = false;
    }
  }

  if (chk) {
    chk.onchange = async () => {
      showBox();
      try { await postSetup({ morning_briefing: chk.checked }); } catch (e) { toast(e.message, true); }
    };
  }
  if (citySave && city) {
    citySave.onclick = () => {
      const name = city.value.trim();
      if (name === savedCity) return;
      save({ city: name }, citySave,
        (b) => (b.city ? `El tiempo del resumen será el de ${b.city}.` : 'El resumen ya no trae el tiempo.'));
    };
    city.onkeydown = (e) => { if (e.key === 'Enter') { e.preventDefault(); citySave.click(); } };
  }
  if (icsSave && ics) {
    icsSave.onclick = () => {
      const url = ics.value.trim();
      if (!url) { toast('Pega el enlace privado de tu calendario, el de formato iCal.', true); return; }
      save({ ics: url }, icsSave, () => { ics.value = ''; return 'Calendario conectado: te dirá lo que tienes cada día.'; });
    };
    ics.onkeydown = (e) => { if (e.key === 'Enter') { e.preventDefault(); icsSave.click(); } };
  }
  if (icsRemove) icsRemove.onclick = () => save({ remove_ics: true }, icsRemove, () => 'Calendario quitado: se borró su enlace.');

  return { applyConfig: apply };
}
