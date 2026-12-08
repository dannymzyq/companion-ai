"""Calibra «Reconocer tu voz» (companion/voiceprint.py) sin micrófono: las voces de Piper (models\\piper) hacen de
personas distintas. Con cada voz se graba una huella (las frases de voiceprint.PHRASES) y se comparan otras frases
de la misma voz (tienen que pasar de MATCH) y de las demás (no tienen que pasar).

    .venv\\Scripts\\python.exe scripts\\herramientas\\calibrar_voz.py

Ojo: las voces sintéticas son más limpias y más distintas entre sí que las de verdad; esto sirve para ver que el
fbank y el modelo van bien y tener un orden de magnitud, no para afinar al milímetro. Necesita models\\piper y el
modelo de la voz (Ajustes › Escritorio › Micrófono › Reconocer tu voz). No usa el micrófono ni datos del usuario.
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="calibrar-voz-")     # nada de data\ real
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from companion import voiceprint  # noqa: E402

VOICES = [("es_MX-claude-high", None), ("es_AR-daniela-high", None), ("es_ES-davefx-medium", None),
          ("es_MX-ald-medium", None), ("es_ES-sharvard-medium", 0), ("es_ES-sharvard-medium", 1)]
TESTS = (
    "Oye, ¿qué tiempo va a hacer mañana por la tarde?",
    "Pon algo de música tranquila mientras trabajo un rato.",
    "No me puedo creer que hayamos perdido esa ronda.",
    "Cuéntame qué tal te ha ido el día, que yo he estado liado.",
    "Mañana tengo que madrugar, así que me voy pronto a dormir.",
    "¿Has visto dónde dejé las llaves del coche?",
)
SHORT = ("Sí, vale.", "Para.", "¿Qué hora es?", "Pon música.", "Cuéntame algo.", "No me digas.")


def synth(voice, text):
    from piper import PiperVoice, SynthesisConfig
    model, speaker = voice
    if model not in synth.cache:
        synth.cache[model] = PiperVoice.load(ROOT / "models" / "piper" / f"{model}.onnx")
    parts, sr = [], 22050
    for chunk in synth.cache[model].synthesize(text, syn_config=SynthesisConfig(speaker_id=speaker)):
        parts.append(chunk.audio_int16_array.astype(np.float32) / 32768.0)
        sr = chunk.sample_rate
    x = np.concatenate(parts)
    n = int(len(x) * voiceprint.SR / sr)
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)


synth.cache = {}


def main():
    if not voiceprint.files_present():
        sys.exit("Falta el modelo en models\\reconocer_voz (Ajustes › Escritorio › Micrófono › Reconocer tu voz).")
    names = [f"{m}{'' if s is None else f'#{s}'}" for m, s in VOICES]
    enroll = {n: [synth(v, t) for t in voiceprint.PHRASES] for n, v in zip(names, VOICES)}
    tests = {n: [voiceprint.embed(synth(v, t)) for t in TESTS] for n, v in zip(names, VOICES)}
    genuine, impostor = [], []
    print(f"{'huella de':28s} se parecen  misma voz (mín)  otra voz (máx)")
    for n in names:
        worst = voiceprint.enroll(enroll[n])
        ref = voiceprint.stored()
        same = [float(e @ ref) for e in tests[n]]
        other = [float(e @ ref) for m in names if m != n for e in tests[m]]
        genuine += same
        impostor += other
        print(f"{n:28s} {worst:6.3f}      {min(same):6.3f}           {max(other):6.3f}")
    g, i = np.array(genuine), np.array(impostor)
    print(f"\nmisma voz: mín {g.min():.3f}  p10 {np.percentile(g, 10):.3f}  mediana {np.median(g):.3f}")
    print(f"otra voz:  máx {i.max():.3f}  p99 {np.percentile(i, 99):.3f}  mediana {np.median(i):.3f}")
    for th in (0.30, 0.35, 0.40, 0.45, 0.50, 0.55, 0.60):
        mark = "  <- en uso" if abs(th - voiceprint.MATCH) < 1e-9 else ""
        print(f"umbral {th:.2f}: rechaza {np.mean(g < th) * 100:5.1f} % de la suya, acepta {np.mean(i >= th) * 100:5.1f} % de otras{mark}")
    # frases cortas: cuánto baja la propia voz y cuánto sube otra (de ahí MIN_CHECK_S)
    shorts = {}                                           # (voz, frase) → (segundos, huella)
    for m, w in zip(names, VOICES):
        for t in SHORT:
            a = synth(w, t)
            shorts[m, t] = (len(a) / voiceprint.SR, voiceprint.embed(a))
    rows = []                                             # (segundos, misma voz, parecido)
    for n in names:
        voiceprint.enroll(enroll[n])
        ref = voiceprint.stored()
        rows += [(secs, m == n, float(e @ ref)) for (m, _), (secs, e) in shorts.items()]
    print(f"\nfrases cortas ({', '.join(SHORT)}):")
    for lo, hi in ((0.0, 0.8), (0.8, 1.2), (1.2, 9.0)):
        same = [s for d, g, s in rows if g and lo <= d < hi]
        other = [s for d, g, s in rows if not g and lo <= d < hi]
        if same and other:
            print(f"  {lo:.1f}–{hi:.1f} s: misma voz mín {min(same):.3f} (mediana {np.median(same):.3f}), "
                  f"otra voz máx {max(other):.3f}; con {voiceprint.MATCH:.2f} se rechaza el "
                  f"{np.mean(np.array(same) < voiceprint.MATCH) * 100:.0f} % de la suya y pasa el "
                  f"{np.mean(np.array(other) >= voiceprint.MATCH) * 100:.0f} % de otras")


if __name__ == "__main__":
    main()
