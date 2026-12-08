"""Calibra la memoria por significado (companion/meaning.py) con frases inventadas: recuerdos y resúmenes de «Leo» y
mensajes suyos que tratan de lo mismo sin repetir sus palabras, más charla que no tiene que ver con ninguno.

Puntúa igual que el servidor (meaning.query_vector: su mensaje menos la charla genérica) y, para cada umbral, imprime
cuántos mensajes encuentran lo suyo (entre los MEMORY_HITS / SUMMARY_HITS primeros), cuántos textos que no tocan se
colarían por mensaje y en cuántas frases de charla se colaría alguno. Se elige un umbral con muy pocos colados: un
recuerdo que no viene a cuento confunde más de lo que ayuda uno que falta (la búsqueda por palabras sigue ahí).

    .venv\\Scripts\\python.exe scripts\\herramientas\\calibrar_significado.py

Necesita el modelo en models\\significado (instalar.ps1 o Ajustes › Memoria). No lee ni escribe datos del usuario.
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="calibrar-")     # nada de data\ real
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import numpy as np  # noqa: E402

from companion import meaning  # noqa: E402

MEMORIES = [
    "A Leo le encanta el ramen picante del local de su barrio",            # 0
    "Leo tiene una gata que se llama Luna",
    "Leo trabaja como diseñador gráfico en una agencia",
    "Leo tiene migrañas cuando duerme poco",
    "La hermana de Leo se llama Carla y vive en Valencia",
    "Leo juega al Counter-Strike con sus amigos los viernes por la noche",  # 5
    "Leo está aprendiendo a tocar la guitarra",
    "Leo quiere viajar a Japón el próximo verano",
    "A Leo le dan miedo las arañas",
    "Leo es alérgico a los cacahuetes",
    "Leo corre 5 kilómetros cada mañana antes de trabajar",                 # 10
    "El cumpleaños de Leo es el 14 de marzo",
    "Leo se mudó a Madrid hace dos años",
    "A Leo le gusta el café solo sin azúcar",
    "Leo ve anime de temporada y su favorito es Frieren",
    "Leo tiene una entrevista de trabajo el lunes",                          # 15
    "Leo estudió ingeniería informática pero lo dejó",
    "El mejor amigo de Leo se llama Marcos",
    "A Leo no le gusta el frío y prefiere el verano",
    "Leo colecciona figuras de Gundam",
    "Leo cocina paella los domingos para su familia",                       # 20
    "La madre de Leo está enferma del corazón",
    "Leo tiene un coche viejo que se avería a menudo",
    "Leo lee novelas de ciencia ficción, sobre todo de Asimov",
    "Leo se rompió el brazo jugando al fútbol de pequeño",
    "Leo quiere adoptar un perro grande",                                    # 25
    "Leo trabaja desde casa los martes y jueves",
    "A Leo le encanta el metal y su grupo favorito es Metallica",
    "Leo ahorra para comprarse una RTX nueva",
    "Leo tiene insomnio cuando está estresado",
    "Leo va al gimnasio tres veces por semana",                              # 30
    "La novia de Leo se llama Sara y es enfermera",
    "A Leo le gusta pintar acuarelas los fines de semana",
    "Leo odia madrugar",
    "Leo habla inglés y está aprendiendo japonés",
    "Leo perdió a su abuelo el año pasado",                                  # 35
    "Leo es fan del Real Betis",
    "Leo tiene un huerto en la terraza con tomates",
    "Leo bebe demasiados refrescos y quiere dejarlos",
    "Leo hace streams en Twitch de vez en cuando",
]

# mensaje → índices de los recuerdos que un buen amigo traería a la cabeza
ASKS = [
    ("esta noche quedé con los colegas para echar unas partidas", {5}),
    ("me muero de hambre, ¿qué ceno?", {0, 9, 20}),
    ("la michi no para de maullar", {1}),
    ("otra vez me va a estallar la cabeza", {3}),
    ("mañana tengo que ir a ver a mi hermana", {4}),
    ("estoy practicando acordes nuevos", {6}),
    ("he visto billetes baratos a Tokio", {7, 34}),
    ("había un bicho enorme de ocho patas en el baño", {8}),
    ("casi me como un snack con maní", {9}),
    ("hoy no he salido a trotar", {10, 30}),
    ("se acerca mi cumple", {11}),
    ("echo de menos mi ciudad de antes", {12}),
    ("necesito un expreso ya", {13}),
    ("acabo de terminar el último capítulo de la elfa", {14}),
    ("estoy nervioso por lo del lunes", {15}),
    ("a veces me arrepiento de no haber terminado la carrera", {16}),
    ("qué frío hace hoy, odio el invierno", {18}),
    ("me ha llegado una maqueta nueva del robot", {19}),
    ("este domingo toca arroz con la familia", {20}),
    ("mi madre tiene revisión con el cardiólogo", {21}),
    ("el coche me ha dejado tirado otra vez", {22}),
    ("estoy leyendo una de robots y viajes espaciales", {23}),
    ("he visto un pastor alemán en adopción", {25}),
    ("he descubierto un grupo de thrash buenísimo", {27}),
    ("las tarjetas gráficas han bajado de precio", {28}),
    ("llevo tres noches sin pegar ojo por el estrés", {29}),
    ("hoy toca pierna en el gym", {30}),
    ("mi chica tiene turno de noche en el hospital", {31}),
    ("he comprado pinceles y papel nuevo", {32}),
    ("el despertador ha sonado a las seis, qué horror", {33}),
    ("he aprendido a escribir mi nombre en katakana", {34}),
    ("hoy hace un año que se fue el abuelo", {35}),
    ("¿has visto el partido del domingo? ganamos dos a cero", {36}),
    ("ya han salido los primeros tomates", {37}),
    ("llevo una semana sin coca-cola", {38}),
    ("esta noche hago directo", {39}),
]

SUMMARIES = [
    "Leo contó que el viernes jugó un torneo de Counter-Strike con sus amigos y perdieron en la final por un punto. "
    "Estaba frustrado con su puntería y pensó en cambiar la sensibilidad del ratón.",
    "Hablaron de la entrevista de trabajo de Leo en una agencia de diseño. Leo estaba nervioso; repasaron juntos su "
    "portafolio y las preguntas típicas.",
    "Leo explicó que su madre ingresó en el hospital por un problema de corazón. Estaba preocupado y pasó la noche "
    "allí; Mika lo animó a descansar.",
    "Planearon el viaje de Leo a Japón: Tokio, Kioto y Osaka en dos semanas. Leo quería visitar tiendas de figuras y "
    "comer ramen auténtico.",
    "Leo se quejó de que su coche volvió a averiarse en la autopista y tuvo que llamar a la grúa. Pensó en venderlo y "
    "comprarse uno de segunda mano.",
    "Leo estuvo practicando una canción de Metallica con la guitarra y le costaba el solo. Mika le sugirió bajar el "
    "tempo y practicar por partes.",
    "Leo celebró su cumpleaños con Sara y Marcos en un restaurante coreano. Le regalaron una figura de Gundam de "
    "edición limitada.",
    "Leo habló de su abuelo, que le enseñó a cultivar tomates. Ese día hacía un año que murió y se sentía triste.",
    "Leo estuvo leyendo Fundación de Asimov y comentaron la idea de la psicohistoria. Le gustó tanto que quiere leer "
    "la saga entera.",
    "Leo hizo su primer directo en Twitch jugando a un juego de terror; tuvo doce espectadores y se puso muy contento.",
]

SUMMARY_ASKS = [
    ("otra vez hemos perdido la partida decisiva", {0}),
    ("mañana me llaman de la empresa para la segunda ronda", {1}),
    ("a mi madre le dan el alta hoy", {2}),
    ("ya tengo el pasaporte para el viaje", {3}),
    ("el mecánico dice que el arreglo cuesta 800 euros", {4}),
    ("por fin me sale el solo", {5}),
    ("he empezado el segundo libro de la saga", {8}),
    ("esta noche repito directo", {9}),
]

# charla que no tiene que ver con ningún recuerdo ni resumen: aquí todo lo que pase del umbral está de más (ninguna
# frase está en meaning.GENERIC, la charla que se resta)
CHAT = [
    "¿cuánto es siete por ocho?", "dime algo bonito", "¿te gusta tu vestido nuevo?", "abre el bloc de notas",
    "¿de qué color es el cielo?", "explícame qué es un agujero negro", "¿tú sueñas?", "vale, perfecto",
    "repite lo último que dijiste", "¿qué opinas de la inteligencia artificial?", "baja el volumen un poco",
    "qué guapa estás hoy", "¿qué hora es?", "cuéntame un chiste", "jaja qué risa me das",
    "¿qué tiempo hará mañana?", "eres muy graciosa", "no te entiendo", "¿puedes hablar más despacio?",
    "estoy cansado", "qué día más largo", "¿tienes hambre?", "me gusta tu voz", "silencio un rato", "¿y ahora qué?",
]


def table(name, passages, asks, chat, thresholds, top, current):
    assert not set(chat) & set(meaning.GENERIC)
    pv = meaning.encode(passages)
    qa = np.stack([meaning.query_vector(q) for q, _ in asks])
    qc = np.stack([meaning.query_vector(q) for q in chat])
    pos = [float(qa[i] @ pv[j]) for i, (_, rel) in enumerate(asks) for j in rel]
    neg = [float(qa[i] @ pv[j]) for i, (_, rel) in enumerate(asks) for j in range(len(passages)) if j not in rel]
    neg += [float(x) for x in (qc @ pv.T).ravel()]
    print(f"\n== {name}: {len(passages)} textos, {len(asks)} mensajes con su texto, {len(chat)} de charla")
    print(f"parecido con el suyo:   mín {min(pos):.3f}  p10 {np.percentile(pos, 10):.3f}  mediana {np.median(pos):.3f}")
    print(f"parecido con los demás: p90 {np.percentile(neg, 90):.3f}  p99 {np.percentile(neg, 99):.3f}  máx {max(neg):.3f}")
    print(f"umbral  encuentra  colados/mensaje  charla con colados   (como mucho {top} por mensaje)")
    for th in thresholds:
        found = colados = 0
        for i, (_, rel) in enumerate(asks):
            sims = qa[i] @ pv.T
            best = [j for j in np.argsort(-sims)[:top] if sims[j] >= th]
            found += bool(rel & set(best))
            colados += sum(j not in rel for j in best)
        chat_bad = 0
        for i in range(len(chat)):
            sims = qc[i] @ pv.T
            chat_bad += bool((sims >= th).any())
        mark = "  <- en uso" if abs(th - current) < 1e-9 else ""
        print(f"{th:.3f}  {found:3d}/{len(asks):<3d}    {colados / len(asks):5.2f}           {chat_bad:2d}/{len(chat)}{mark}")
    for i, (q, rel) in enumerate(asks):          # los que quedan por debajo de su mejor rival
        sims = qa[i] @ pv.T
        best_rel = max(sims[j] for j in rel)
        rival = max(sims[j] for j in range(len(passages)) if j not in rel)
        if best_rel <= rival:
            print(f"  (gana otro) {q!r}: el suyo {best_rel:.3f}, otro {rival:.3f}")


def main():
    if not (meaning.files_present() and meaning.runtime_ok()):
        sys.exit("Falta el modelo en models\\significado (instalar.ps1 o Ajustes › Memoria).")
    ths = sorted({round(0.14 + 0.02 * i, 2) for i in range(11)} | {meaning.MIN_MEMORY, meaning.MIN_SUMMARY})
    table("Recuerdos", MEMORIES, ASKS, CHAT, ths, meaning.MEMORY_HITS, meaning.MIN_MEMORY)
    table("Resúmenes", SUMMARIES, SUMMARY_ASKS, CHAT, ths, meaning.SUMMARY_HITS, meaning.MIN_SUMMARY)


if __name__ == "__main__":
    main()
