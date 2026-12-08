// Ajustes › Estado › «Copiar informe» (companion/diagnostics.py, 5 dic 2026): el servidor arma el texto ya limpio
// (sin claves, recuerdos, conversación, tu nombre ni direcciones IP) y aquí se le añade lo de esta ventana: si es la
// app de escritorio o un navegador, la tarjeta con la que dibuja y la pantalla. «Ver qué lleva» enseña exactamente lo
// que se copia. En las ediciones sin /api/diagnostics (teléfono emparejado, Companion Live) no aparece.
const $ = (id) => document.getElementById(id);

// Las líneas de esta ventana. `ua`: el userAgent; `renderer`: lo que dice WebGL de la tarjeta (o '').
export function clientLines({ ua = '', desktop = false, floating = false, renderer = '', width = 0, height = 0, scale = 1 }) {
  const electron = (ua.match(/Electron\/([\d.]+)/) || [])[1];
  const chrome = (ua.match(/Chrome\/(\d+)/) || [])[1];
  const firefox = (ua.match(/Firefox\/(\d+)/) || [])[1];
  const safari = !chrome && (ua.match(/Version\/([\d.]+).*Safari/) || [])[1];
  const browser = chrome ? `Chrome ${chrome}` : firefox ? `Firefox ${firefox}` : safari ? `Safari ${safari}` : 'otro navegador';
  const lines = [desktop || electron
    ? `Interfaz: app de escritorio${electron ? ` (Electron ${electron}, ${browser})` : ''}${floating ? ' · flotando' : ''}`
    : `Interfaz: navegador (${browser})`];
  if (renderer) lines.push(`Gráficos: ${renderer}`);
  if (width && height) lines.push(`Pantalla: ${width}×${height} · escala ${String(Math.round(scale * 100) / 100).replace('.', ',')}`);
  return lines;
}

function webglRenderer() {
  try {
    const gl = document.createElement('canvas').getContext('webgl');
    if (!gl) return 'sin WebGL';
    const ext = gl.getExtension('WEBGL_debug_renderer_info');
    const name = ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
    gl.getExtension('WEBGL_lose_context')?.loseContext();
    return String(name || '');
  } catch {
    return '';
  }
}

export function initReport({ toast, isDesktop, isFloating }) {
  const row = $('report-row');
  if (!row) return { refresh() {} };
  const pre = $('report-text'), note = $('report-note');

  async function build() {
    const r = await fetch('/api/diagnostics');
    if (!r.ok) throw new Error(String(r.status));
    const { text } = await r.json();
    const client = clientLines({
      ua: navigator.userAgent, desktop: isDesktop(), floating: isFloating(), renderer: webglRenderer(),
      width: screen.width, height: screen.height, scale: devicePixelRatio || 1,
    });
    // Lo de la ventana va con lo del sistema, antes de las líneas del registro.
    const parts = text.split('\n\n');
    parts[1] = [parts[1], ...client].filter(Boolean).join('\n');
    return parts.join('\n\n');
  }

  async function copy(text) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      pre.hidden = false;                       // sin permiso para el portapapeles: se selecciona para copiarlo a mano
      pre.textContent = text;
      const range = document.createRange();
      range.selectNodeContents(pre);
      getSelection().removeAllRanges();
      getSelection().addRange(range);
      return document.execCommand && document.execCommand('copy');
    }
  }

  $('report-copy').onclick = async () => {
    let text;
    try { text = await build(); } catch { toast('No se pudo preparar el informe.', true); return; }
    if (!pre.hidden) pre.textContent = text;
    toast(await copy(text) ? 'Informe copiado: pégalo donde pidas ayuda.' : 'Selecciónalo abajo y cópialo con Ctrl+C.', false);
  };
  $('report-show').onclick = async () => {
    if (!pre.hidden) { pre.hidden = true; $('report-show').textContent = 'Ver qué lleva'; return; }
    try { pre.textContent = await build(); } catch { toast('No se pudo preparar el informe.', true); return; }
    pre.hidden = false;
    $('report-show').textContent = 'Ocultar';
  };

  return {
    async refresh() {                           // solo pregunta si el servidor lo tiene (armarlo tarda)
      try {
        const r = await fetch('/api/diagnostics?probe=1');
        row.hidden = note.hidden = !r.ok;
      } catch {
        row.hidden = note.hidden = true;
      }
    },
  };
}
