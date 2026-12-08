# Cambios

Cada versión se publica como un Release en GitHub con su instalador (`Companion-Setup-X.Y.Z.exe`). Para sacar una
nueva: sube la versión en `VERSION`, añade su apartado aquí arriba y publica la etiqueta (`git tag vX.Y.Z` y
`git push origin vX.Y.Z`); GitHub Actions crea el instalador y el Release.

## 0.11.2 — sin publicar

- **Comenta tus partidas** (PC; Ajustes › Dispositivos › «Tus partidas»): Counter-Strike 2 y Dota 2 por la Game State
  Integration de Valve, y League of Legends por la API local de la partida.
  - Usa los datos oficiales del juego, no tu pantalla, y nunca habla encima de ti ni nombra a otros jugadores.
  - Con el cerebro en la nube solo comenta lo importante, para no gastar la cuota.
- **Memoria por significado** (PC y Mac): además de por palabras, trae los recuerdos y resúmenes antiguos que tratan
  de lo mismo que dices aunque no compartan palabras.
  - Usa un modelo pequeño (0,13 GB) en el procesador y nunca hace esperar la respuesta.
  - Lo baja el instalador; si falta, Ajustes › Acciones y memoria tiene un botón para descargarlo.
- **Solo si la nombras** (Ajustes › Dispositivos): para jugar en una llamada de Discord. Solo contesta cuando dices su
  nombre o justo después de hablar con ella; lo demás ni se contesta ni se guarda. En la PC puede activarse solo
  mientras otra aplicación usa el micrófono.
- **Reconocer tu voz** (PC y Mac; Ajustes › Dispositivos): lees cuatro frases y solo contesta a tu voz, no a la tele
  ni a otras personas, y solo tu voz la interrumpe.
  - La huella se guarda cifrada y solo en esta PC; las grabaciones no se guardan.
  - El modelo (25 MB) se descarga desde la tarjeta.
- **Resumen matutino con el tiempo y el calendario** (Ajustes › Personaje): el primer saludo tras 8 horas puede
  traer el tiempo de hoy en tu ciudad y lo que tienes hoy en tu calendario.
  - El tiempo sale de Open-Meteo, sin cuenta. Del calendario basta su enlace privado iCal (Google o Outlook), que se
    guarda cifrado.
  - Sin internet saluda igual, a los 3,5 s como mucho.
- **Pensamientos en pantalla** (Ajustes › Personaje, apagado al principio): de vez en cuando deja ver en una burbuja
  algo que piensa y no dice.
- **Te manda fotos suyas**: pídele una foto («hazte un selfie») y posa con la pose y el fondo que pegan con la charla.
  La foto sale en una tarjeta para guardarla; se hace en tu equipo y solo cuando se la pides.
- **Casa inteligente con Home Assistant**: la tarjeta de MCP admite servidores de tu red de casa con su token, que se
  guarda cifrado y no vuelve a mostrarse. Lo que pide a un servidor de tu red va siempre con tarjeta, también con
  «Acceso total».
- **Historial de conversaciones con buscador** (Ajustes › Acciones y memoria): todos los mensajes con su fecha. Busca
  sin mirar tildes y, al pulsar un resultado, abre lo que se dijo antes y después.
- **Copiar informe** (Ajustes › Estado): un resumen del sistema y de los últimos errores para pedir ayuda, sin claves,
  recuerdos, conversación, tu nombre ni direcciones IP. «Ver qué lleva» enseña lo que se copia.
- **La Mochila añade sin pisar nada**:
  - Antes de importar dice qué trae. Si tiene otro perfil (nombre y año de nacimiento, que decide los temas +18) u otra
    personalidad elegida, pregunta si quieres usarlos; si no los marcas, se quedan los tuyos. Antes se cambiaban sin
    preguntar.
  - Añade recuerdos, resúmenes, personalidades propias y perfiles de personaje que no tengas, y no borra ni sustituye
    ninguno. Antes, en el teléfono y en Companion Live, una mochila podía vaciar los recuerdos o cambiar todos los
    perfiles de personaje.
  - Pasa de verdad de una edición a otra: la del teléfono o Companion Live ya entra en la PC, y al revés.
- **Copia de seguridad diaria de los recuerdos** en `data\copias`, con las de la última semana. «Olvidar todo» las
  borra también. La guía de instalación explica cómo recuperar una.
- **Modo En Casa con código QR**: Ajustes › Estado enseña un código con el enlace. Lo escaneas con la cámara del
  teléfono y se abre en su navegador, sin copiar ni pegar nada. Si la PC tiene varias redes, eliges cuál.
  - El código lleva también la huella del certificado de la PC. Así la app del teléfono puede comprobar que habla con
    tu PC y abrir En Casa dentro de la app, sin el aviso del certificado.
- **Apps de iPhone y Android**:
  - «Abrir PC» tiene «Escanear código» (en el iPhone con la cámara; en Android, de momento, pegando el enlace) y abre
    En Casa dentro de la app, en una vista propia que solo acepta el certificado de tu PC.
  - En el iPhone, «Abrir PC» ya no se iba a Safari sin hacer nada, y la ventana flotante vuelve a mostrar al personaje.
  - También en el teléfono: el historial con buscador, «Pensamientos en pantalla» y los proveedores de pago de la PC
    (Anthropic, xAI, DeepSeek, Qwen, Cerebras y Together).
- **Companion Live**: historial con buscador y copia de seguridad diaria de los recuerdos en `data\copias`, como en la
  PC.
- **Cerebro en la nube con Anthropic**: ya no manda los ajustes de muestreo que sus modelos actuales rechazan, y si un
  proveedor pide esperar (429), espera lo que dice.
- **Modo En Casa sigue a la PC si cambia de IP**: vuelve a abrir la escucha en la nueva en menos de un minuto, sin
  apagarlo y encenderlo.
- **Companion Live guarda el año de nacimiento** de la bienvenida (antes lo perdía) y lo comprueba como la PC.
- **Dependencias**:
  - `setuptools` 81.0.0 en la voz y `cookie` 0.18.3 en Companion Live.
  - Una revisión semanal en la CI avisa si sale una vulnerabilidad nueva en alguna versión fijada, también en las de
    Electron y three.js.
  - Las acciones de GitHub de la CI van fijadas por su commit, y Dependabot propone las versiones nuevas.
  - Pillow y filelock de la voz no se pueden subir hasta actualizar F5-TTS. Sus fallos no afectan a la voz: está
    explicado en `scripts/herramientas/dependencias_aceptadas.txt`.
- **Por dentro**:
  - `server.py`, `session.py`, `main.js` y `avatar.js` se repartieron en módulos más pequeños, sin cambiar lo que
    hacen.
  - Las pruebas rápidas incluyen las de JavaScript de la interfaz (con el Node de Electron) y una revisión del Python
    que encuentra nombres sin definir e imports que sobran.

## 0.11.1 — 2026-11-27

- **Modo En Casa seguro, y ahora funciona**:
  - Un equipo de tu red ya no puede hacerse pasar por la PC. Antes, con el servidor escuchando en la red, le bastaba
    la cabecera `Host: localhost` para saltarse la llave.
  - El interruptor abre y cierra él mismo la escucha en la red: ya no hace falta tocar `HOST` en `.env`.
  - El teléfono emparejado solo conversa: no cambia ajustes, no exporta datos y no hace acciones en la PC.
  - La llave desaparece de la dirección al abrir el enlace, y renovarla desconecta a los teléfonos.
  - Va cifrado (`https`) con un certificado propio de la PC, así que en el teléfono ya funciona el micrófono.
    Necesita el paquete `cryptography`, que ya viene en las versiones fijas.
  - No es un «código de 6 dígitos», como decía la 0.11.0: es un enlace con una llave larga.
- **MCP que conecta de verdad**:
  - El cliente sigue el protocolo (saludo `initialize`, sesión, respuestas en streaming), así que funciona con los
    servidores hechos con los SDK oficiales.
  - El modelo ve las herramientas también fuera del modo En vivo, con sus argumentos.
  - Ajustes dice por qué no responde un servidor, y no se puede apuntar al propio companion.
  - Probado con servidores reales del SDK oficial de MCP: con sesión y streaming, con sesión y JSON, y sin sesión.
- **Actualizar en un clic, solo comprobado**: si una versión no trae la huella SHA-256 de su instalador, ya no se
  descarga ni se abre.
- **Guías al día con los Ajustes de la 0.10.0**: las rutas «Ajustes › …» de las guías nombran las pestañas y tarjetas
  de ahora, y la guía ya no dice que se enseñan los cuatro últimos caracteres de la clave (nunca se enseña nada).

## 0.11.0 — 2026-11-24

- **La cara sigue su ánimo**: al terminar de hablar ya no vuelve a una cara neutra, sino a la de su estado de ánimo.
- **Reacciones pequeñas**: cuando cambia de emoción, a veces reacciona con un gesto (una risita, asentir,
  encogerse…). Elige uno al azar, nunca repite el anterior y no sobreactúa.
- **Recuerdos ordenados**: cuando se acumulan muchos datos, en un rato de calma junta los repetidos y deja el más
  reciente si dos se contradicen. Se puede deshacer en *Ajustes → Acciones y memoria*.
- **Motor de voz intermedio Kokoro-82M (`kokoro-onnx`)**: nuevo motor neural local en CPU/ONNX entre Piper y F5-TTS,
  con voces expresivas en español (`ef_dora`, `em_alex`, `em_santa`), 0 GB de VRAM y descarga opcional bajo demanda.
- **Modo Escuchar Música Juntos, Modo Foto / Cabina y Compañera de Enfoque (Pomodoro)**: detector de tempo musical en
  tiempo real sobre el audio compartido para que el personaje marque el ritmo y baile sin pisar la canción; cabina de
  fotos 2K PNG con encuadres, fondos, poses y cuenta atrás 3-2-1; y bloques Pomodoro 25/5 y 50/10 con racha diaria.
- **Presets de ambiente, accesorios 3D y mini-juegos**: guarda combinaciones de avatar, voz, personalidad y accesorios
  acoplables (gafas, auriculares, taza humeante, gorro de dormir) en un clic; incluye Piedra-papel-tijera 1-2-3, Trivia,
  20 preguntas y Veo-veo (con visión si la cámara o pantalla están activas).
- **Diario de recuerdos con búsqueda instantánea, Mochila del Compañero, Modo En Casa y puente MCP**: motor SQLite FTS5
  con fijado 📌 y edición en línea; exportación/importación portátil (`companion-backpack-v1`) sin claves ni secretos;
  emparejamiento opcional en red local Wi-Fi con código de 6 dígitos; integración opt-in de servidores MCP locales con
  confirmación obligatoria; y actualización verificada con `SHA256SUMS.txt` en un clic.
- **Más fluidez 3D, mejor sincronía labial y refuerzo integral de seguridad**: empaquetado binario `web/anim/clips.bin`
  con desenrollado de gimbal lock Euler, filtro FIR antialiasing en micrófono, `lipsync.js` recalibrado a 24 kHz con
  fricativas activas, luz de contorno + sombra de contacto + micro-brisa en pelo, protección `TrustedHostMiddleware`
  contra DNS rebinding, cabeceras `x-goog-api-key` (nunca claves en URLs), DPAPI y canal ReplayKit cifrado con
  ChaChaPoly-256 en iOS, `ServicioVoz` de micrófono en segundo plano en Android, y paridad completa en `rust-live`.
- **Vuelve a hacer lo que le pides dentro de una aplicación**: «pon La Barca en Apple Music» o «en el Word escribe…»
  ya no se quedaban en nada. Y tras «abre Apple Music», un «pon…» o «busca…» va a esa aplicación.
- **MCP siempre con tarjeta**: un servidor nuevo pide confirmación para cada herramienta, el formulario guarda bien la
  dirección local y lo que devuelve una herramienta no se escribe en el registro.
- **Kokoro instalado con el companion**: viene en las versiones fijas y sus archivos se comprueban con SHA-256 al bajarlos.

## 0.10.0 — 2026-11-22

- **Nueva interfaz estilo Apple**: rediseño visual completo con materiales translúcidos tipo macOS / visionOS, tipografía
  del sistema, dock inferior flotante y panel de *Ajustes* al estilo *Ajustes del Sistema* (barra lateral con iconos por
  categoría, tarjetas agrupadas e interruptores nativos).
- **Audio de pantalla compartida compatible con Discord**: la captura de pantalla ahora solicita vídeo y sonido loopback
  en una sola llamada, evitando el fallo de «solo imagen» cuando Discord ya está compartiendo la ventana de Companion.
- **Bandeja del sistema, atajos globales, inicio automático y Push-to-Talk**: icono en la bandeja con menú rápido y opción
  de minimizar al cerrar; arranque automático con Windows/macOS; atajos globales (`Ctrl+Shift+M` silenciar micrófono,
  `Ctrl+Shift+F` modo flotante, `Ctrl+Shift+S` detener la voz); y modo *Pulsar para hablar* (`Alt derecho`, `F9` o `Bloq Mayús`).
- **Gemini Live más estable y con memoria en vivo**: soporte de `sessionResumption`, `contextWindowCompression` y `goAway`
  para mantener el hilo en sesiones largas sin cortes de contexto, más la herramienta silenciosa `recordar` para guardar
  recuerdos duraderos sin interrumpir la voz.
- **Recordatorios persistentes y portapapeles bajo demanda**: nueva acción `recordatorio` guardada en SQLite que interpreta
  fechas/horas en español (*«mañana a las 9»*, *«en 2 horas»*, *«hoy a las 18:30»*) y avisa a su hora incluso tras reiniciar;
  y nueva acción `portapapeles` para leer, resumir o traducir lo que copiaste solo cuando lo pides.

## 0.9.2 — 2026-11-21

- **Icono nuevo**: la esfera con ojos, más grande y sin estrella, dibujada aparte para cada tamaño (nítida también en
  16 px). Mismo icono en el escritorio, la barra de tareas, las ventanas, el instalador, la app del Mac, la pestaña y la web.
- **La barra de tareas agrupa la ventana con el acceso «Companion»**: anclarla ancla el companion, no Electron.

## 0.9.1 — 2026-11-21

- **Conversación en vivo con más proveedores**: además de Gemini Live (gratis con límite diario), OpenAI Realtime,
  xAI Grok Voice, Qwen Omni Realtime (cuota gratis al empezar) o un servidor propio compatible. Cada uno con su clave
  (guardada cifrada), voz y modelo.
- **Personalidad y emociones en vivo**: el personaje vuelve a actuar según su personalidad y mueve cara y cuerpo
  mientras habla, sin frenar la voz.
- **En vivo no se carga nada en tu tarjeta**: ni el oído (Whisper) ni la voz completa.
- **Más cerebros en la nube**: Anthropic, xAI, DeepSeek, Qwen, Cerebras y Together. Los modelos que ya tengas en
  Ollama aparecen para elegirlos (con aviso de si ven imágenes o van en la nube).
- **Ajustes de «Cerebro y voz» más fáciles**: un solo selector con cuatro modos (En vivo, Nube + voz en tu PC, Solo
  nube, 100 % en tu PC) y debajo solo los ajustes del elegido; si falta una clave, se escribe y se activa en un paso.
- **Más seguridad**: en vivo, las acciones en tu PC solo valen si las pediste tú en ese turno, y si sonaba la
  pantalla compartida siempre piden permiso. La interfaz ya no muestra ningún trozo de tu clave.

## 0.9.0 — 2026-11-20

- **Modo Gemini Live (directo)**: nueva integración oficial por WebSocket con la **Gemini Live API**
  (`gemini-3.1-flash-live-preview`). Con un solo interruptor en *Ajustes › Cerebro y voz*, Gemini se encarga en
  tiempo real del oído (16 kHz), el cerebro, la visión (cámara y pantalla compartida, incluido el sonido de la
  pantalla), la voz nativa (24 kHz) y las acciones en tu PC mediante Function Calling (con auto-apertura de apps como
  Apple Music antes de controlarlas), sin cargar modelos en tu GPU. Incluye soporte de personalidad, toques, mirada en
  vivo, gestos a petición y comandos rápidos por voz («sí», «no», «para»).
- **Sin congelamientos en el modelo 3D (60 fps fluidos)**: corregido un error en los microgestos faciales
  (`web/js/face.js`) que paralizaba el renderizado 1–2 s en modelos sin blendshapes ARKit; lectura de píxel
  asíncrona con WebGL2 PBO en modo flotante, eliminación de reflows por cuadro (`getBoundingClientRect`), prioridad de
  GPU dedicada y flags de Electron para evitar bajones de fps en segundo plano.
- **Nueva interfaz de Configuración y HUD principal**: los 10 acordeones laterales se reorganizaron en un modal
  espacioso con 5 pestañas (*Personaje*, *Cerebro y voz*, *Dispositivos*, *Acciones y memoria*, *Estado*) y 3 perfiles
  rápidos en un clic (*Gemini Live*, *Nube + tu voz*, *100 % Local*). Barra inferior rediseñada en cápsula flotante y
  subtítulos con mejor legibilidad.
- **Página web de presentación**: nueva landing page interactiva en `docs/` con simulador de estados, explorador de
  personalidades y reproductor de muestras de voz.

## 0.8.9 — 2026-11-19

- **Más fluido, en ventana y flotando**: se quitaron tres causas de tirones. Flotando, para saber si el ratón está
  sobre el personaje se leía un píxel de la tarjeta gráfica en cada cuadro, lo que la obligaba a esperar; ahora solo
  cuando el ratón se mueve (y como mucho cada 50-150 ms). A pantalla completa con escalado de Windows se dibujaban
  hasta 8 millones de píxeles por cuadro; ahora como mucho unos 3,7 millones (~1440p), y si los cuadros van lentos
  durante unos segundos baja sola la resolución. Y la página ya no rehace sus estilos 60 veces por segundo cuando
  los niveles de voz y micrófono no cambian.

## 0.8.8 — 2026-11-18

- **Más bailes**: cada vez que baila elige uno distinto, sin repetir el anterior: el baile grabado, twist, «la ola»
  (brazos arriba de lado a lado), robot y pasitos saltando. Cuando se entretiene sola, baila el doble de veces.
- **Una vuelta de verdad**: coge impulso, gira deprisa de puntillas con una pierna doblada y los brazos recogidos,
  la cabeza se queda mirando al frente y luego da el latigazo, como las bailarinas, y acaba con los brazos arriba.
- **Animaciones nuevas** (Quaternius, CC0): salto ninja, hacerse la zombi, llamar con la mano, boxear de broma y
  concentrarse con chispas. Las hace sola cuando se aburre y también se le pueden pedir («haz un salto ninja»,
  «hazte la zombi», «boxea»); también la esfera.
- **Gestos coquetos** (sugerentes, nada explícito): baile sensual (caderas en ocho, ola de cuerpo, mano al pelo),
  posar con la mano en la cadera y un guiño, lanzar un beso con corazones y echarse el pelo atrás. Solo cuando se le
  piden («baila algo sensual», «hazme una pose», «lánzame un beso») o cuando el personaje coquetea; no los hace sola.
- **La esfera, bien encuadrada al flotar**: queda arriba de la ventana y la barra de botones debajo, sin taparla.

## 0.8.7 — 2026-11-18

- **El instalador ya no se parece a un virus**: Windows Defender marcó el `.exe` de la 0.8.6 al descargarlo como
  «Trojan:Win32/Wacatac.B!ml» (una heurística automática, no un virus real; las versiones anteriores no saltaron).
  El instalador ya no abre PowerShell escondido ni con `-ExecutionPolicy Bypass` (usa `RemoteSigned`, que basta
  porque los scripts salen del propio `.exe`), y lleva datos de versión y un manifiesto de Windows (se ejecuta como
  usuario normal). Sin firma digital esto no garantiza que nunca vuelva a saltar con una versión nueva.
- Incluye lo de la 0.8.6 (frases cortas juntas en modo rápido).

## 0.8.6 — 2026-11-18

- **Menos silencios entre frases en tarjetas lentas**: en modo rápido, las frases cortas seguidas (menos de 60
  letras) se juntan en una sola petición a la voz, hasta 90 letras. En la RTX 3050 cada petición cuesta unos 2 s
  fijos y una frase corta dura menos al sonar, así que la siguiente no llegaba a tiempo y quedaban pausas a mitad
  de las respuestas largas. En tarjetas rápidas no cambia nada.

## 0.8.5 — 2026-11-18

- **El primer turno tras arrancar ya no tarda medio minuto en tarjetas lentas**: la voz completa se da por lista
  solo después de medir la tarjeta (antes, la primera respuesta se pedía mientras medía, las dos se frenaban y en la
  RTX 3050 el primer audio llegó a los 30 s), y en modo rápido esa primera frase tampoco se comprueba con Whisper.
  La medida es una sola frase (antes, dos).

## 0.8.4 — 2026-11-18

Probado en una laptop con RTX 3050 de 4 GB (con la 0.8.3 instalada).

- **Voz completa en modo rápido en tarjetas lentas**: al arrancar, la voz mide una frase corta y, si tarda más de
  2,5 s, usa 16 pasos, la muestra de voz corta y frases partidas antes (lo que ya usaba el Mac). En la RTX 3050 el
  primer audio pasa de 5,4–6,6 s a ~1,9 s por frase, y ya habla más rápido de lo que dura. Ahí la frase no se
  vuelve a escuchar con Whisper antes de sonar (cada repetición costaba otros 3–5 s). Se pierde algo de precisión
  (en la 5070 Ti, 9 % de palabras frente a 6 %). En tarjetas rápidas no cambia nada.
- **El oído pequeño se elige de verdad**: el `.env` de las instalaciones traía `STT_MODEL=large-v3-turbo` (de
  `.env.example`) y anulaba la elección automática de la 0.8.3; ese valor cuenta ahora como automático y
  `.env.example` trae `STT_MODEL=auto`.

## 0.8.3 — 2026-11-18

- **La nube ya no se queda esperando a un modelo saturado**: si Gemini responde «503, mucha demanda» o no empieza a
  contestar en 4,5 s, se pasa al siguiente modelo en el acto y el saturado queda al final 10 minutos. Antes se le
  esperaba y reintentaba: medido el 18 nov, gemini-3.6-flash tardaba de 8 a 49 s en dar su 503 mientras Flash-Lite
  contestaba en 1 s, y algunos turnos llegaban a los 17 s. El oído en la nube hace lo mismo (5 min de descanso).
- **Funciona mejor en tarjetas de 4 y 6 GB**:
  - El oído usa Whisper «small» (0,5 GB) en tarjetas de menos de 6,5 GB en vez del «turbo» (1,3 GB): así caben el
    oído y la voz completa a la vez. Entiende algo peor (3-5 % de palabras perdidas frente al 1,4 %), pero va igual
    de rápido. El instalador lo trae ya (unos 480 MB más).
  - El personaje 3D reduce sus texturas y su resolución según la tarjeta (Ajustes › Tú y tu personaje › «Calidad
    del personaje»): los avatares incluidos pasan de ~430 MB de memoria de vídeo a ~170 MB en media y ~45 MB en baja.
  - Las cuentas de memoria usan lo medido (voz completa 1,1 GB en vez de 1,5), así que la voz completa se recomienda
    en más tarjetas.

## 0.8.2 — 2026-11-17

- **Más persona, menos servicio**: el personaje lee cada mensaje (si bromeas, vas en serio, estás mal o coqueteas;
  si buscas ayuda, compañía o desahogarte; cuánta confianza hay) y adapta el largo, el tono y el humor. Reacciona
  antes de responder, no usa frases de plantilla («estoy aquí para ayudarte», «suena difícil»…), no termina siempre
  con una pregunta y no abusa de sus muletillas. Tiene permiso para no darte la razón y te lo dice si algo le parece
  mala idea. Trae de vuelta, cuando encaja, detalles concretos que le contaste.
- **Opiniones y reacciones propias en cada personalidad**: las incluidas traen las suyas y, al crear o personalizar
  una, hay dos campos nuevos («Opiniones fuertes» y «Cómo reacciona a cosas concretas»).
- **Cambiar de modelo no deja la ventana parada**: un error al dibujar ya no congela al personaje, las cargas van de
  una en una (con un límite de 90 s) y, si la tarjeta gráfica pierde el dibujo, el modelo se recarga solo. La
  ventana guarda sus errores en `data\ventana.log`.

## 0.8.1 — 2026-11-17

- **Cara ARKit**: los modelos que traen las 52 formas de ARKit («Perfect Sync», como Test-Chan) usan su cara
  completa: cada lado de la boca, mejillas, cejas y ojos por separado, con media sonrisa, una ceja levantada, labios
  apretados, mejillas hinchadas o la nariz arrugada según la emoción, y los labios redondeándose o apretándose al
  hablar. El companion lo detecta solo al cargar el modelo; los demás siguen igual (VRoid por partes o expresiones).
- **Cambiar de personalidad ya no parece colgado**: mientras se ajusta, una pequeña pantalla «Ajustando su
  personalidad…» encima de la lista (y no se puede pulsar dos veces). Con el cerebro local, el modelo lee ya el prompt
  nuevo durante ese rato, así que la primera respuesta tras el cambio no tarda más. Si algo no contesta en 30 s, se
  deja de esperar y se avisa.

## 0.8.0 — 2026-11-17

Todo lo nuevo funciona igual en Windows y en el Mac (la app del Mac se crea con el mismo código).

- **Animaciones grabadas**: el cuerpo se mueve ahora con animaciones de captura de movimiento (reposo, hablar,
  andar, agacharse, arrodillarse, aterrizar, cruzarse de brazos al enfadarse), adaptadas a cualquier VRM, también a
  los que cargues tú. Encima sigue lo de siempre: respiración, mirada, gestos al hablar, emociones y toques. Andar
  flotando avanza lo que mide su paso, sin patinar. Son de la Universal Animation Library de Quaternius (CC0).
- **Anda y está de pie según cómo se siente**: con alegría da pasos largos y mueve los brazos, triste arrastra
  los pies con la cabeza baja, tímida camina con pasitos cortos, y también enfadada, pensativa (manos a la espalda),
  enamorada (pasos ligeros) o nerviosa (de puntillas). Sin una emoción marcada, anda según su personalidad (más
  tímida u orgullosa). Al cambiar de emoción a media marcha pasa de un estilo a otro sin saltos. Son capturas de
  personas reales de The 100STYLE Dataset - Ian Mason (CC BY 4.0), algo exageradas, como en el anime.
- **Los pies se quedan en el suelo**: de pie ya no resbalan ni se hunden al mover la cadera; si el peso cambia
  mucho, da un pasito para recolocar el pie, como una persona. Andando, el pie de apoyo no atraviesa el suelo.
- **Movimiento fluido en el escritorio**: la caída, los saltos a una ventana, los paseos y el ir y venir de las
  acciones se veían a tirones (unos 30 cuadros por segundo); ahora van al ritmo de tu pantalla. Sentada sobre una
  ventana que mueves, la sigue con suavidad en vez de a saltos, y la mano llega al punto de una acción sin brincos.
- **Solo el personaje mientras se mueve**: al caer, saltar, pasear, cuando la llevas con el ratón o mientras hace una
  acción, se esconden la barra de botones y los subtítulos. Si tienes el chat abierto, se queda abierto (salvo cuando
  se va a dormir: entonces se cierra). Las tarjetas de permiso y el botón «Parar» siguen a la
  vista.
- **Faldas y vestidos que no atraviesan las piernas**: en todos los modelos (también los tuyos) la ropa con
  físicas choca ahora con los muslos y las espinillas y con el suelo: al recostarse, sentarse o levantar la rodilla,
  la falda cae por encima de la pierna en vez de atravesarla o quedarse tiesa, y la falda y el pelo largo se apoyan en
  el suelo en vez de hundirse.
- **Le entra sueño**: a los 3 minutos sin usar la app se recuesta en el suelo de una de tres maneras, hacia el lado
  izquierdo o el derecho de la pantalla: apoyada sobre un codo (al dormirse se desliza hasta quedar tumbada), sentada
  con las rodillas dobladas (al dormirse abraza las rodillas y apoya la cabeza) o tumbada boca arriba con el móvil
  sobre la cara (al dormirse lo baja al pecho; esta, solo en la ventana normal). En la primera, la pierna de
  abajo va casi estirada y la otra con la rodilla alta y saca una tablet o el móvil para ver algo (la pantalla se ve encendida); al rato le entra sueño, cabecea,
  deja la pantalla sobre el pecho y se duerme, con «Z» que suben. Flotando, antes va andando a la esquina de abajo
  más cercana y se recuesta con la espalda hacia el borde de la pantalla. A veces, en la ventana, se sienta sobre los
  talones a cabecear o se tumba a echar la siesta. En cuanto vuelves se despierta, guarda la pantalla, se levanta y a
  veces se despereza.
- **Puedes pedirle que haga cosas**: «¿puedes bailar?», «salta», «date una vuelta», «estírate», «haz un hechizo»,
  «canta algo», «bebe algo», «haz la V», «saluda», «aplaude», «duérmete»… y lo hace mientras te contesta. Si el
  modelo se olvida de hacerlo, el companion reconoce la petición y lo hace igual.
- **Se entretiene sola**: si pasas un rato (unos 50 s) sin hablarle, escribirle ni pasar el ratón por su ventana, de
  vez en cuando hace algo por su cuenta: baila, salta, da una vuelta, se estira y bosteza, tararea con notas
  musicales, hace un pequeño hechizo con destellos, bebe algo o curiosea a su alrededor. En cuanto vuelves, lo deja.
  Se apaga en Ajustes › Tú y tu personaje › «Se entretiene sola».
- **El rubor sigue la cara**: al girar la cabeza, el rubor de las mejillas se quedaba flotando sobre el pelo. Ahora
  está pegado a cada mejilla, gira con la cara, el pelo que cae delante lo tapa y la mejilla que no se ve no lo enseña.
- **Dedos uno a uno**: cada dedo se mueve por su cuenta y llega a su ritmo (el índice primero, el meñique el
  último); en reposo caen en cascada, como una mano de verdad. Posturas nuevas con cada dedo: mano suave al
  explicar, palma abierta, pinza u «OK» al precisar algo, señalar, puño. Dos gestos nuevos que puede hacer:
  pulgar arriba y la V de la paz junto a la cara.
- **Más gestos en la cara**: con los modelos de VRoid (los incluidos y muchos de los tuyos), cejas, ojos y boca se
  mueven por separado, así que cada emoción tiene su cara propia (ojos alegres con media sonrisa, cejas de pena con
  boca pequeña…). Encima hace microgestos: sube las cejas al recalcar algo, entrecierra los ojos, una sonrisita, a
  veces enseña el colmillo. Los demás modelos siguen con sus expresiones de siempre, también con microgestos.
- **La boca sigue mejor lo que dice**: distingue vocales y consonantes (en p, t, k cierra un instante; en s, f, ch
  deja los dientes juntos), con la técnica de wawa-lipsync (MIT).
- **Triste se le ve la cara**: antes se encorvaba tanto que de frente solo se veía la coronilla.
- **Con zoom, la barra se sigue viendo**: si alejas al personaje con Ctrl + rueda, la barra ya no se queda debajo de la
  barra de tareas; y si lo acercas tanto que los pies salen de la ventana, ya no se queda flotando en el aire. Con
  la ventana pequeña (rueda del ratón), la barra encoge para caber entera, sin cortar los botones de los lados.
- **El pelo y la ropa notan el movimiento de la ventana**: al arrastrarla, cuando anda o cae, se quedan atrás y
  vuelven, como si el cuerpo se moviera de verdad.
- **Cambiar a flotante ya no corta nada**: si está hablando, sigue hablando, y la conversación, el micrófono y
  la cámara siguen igual al pasar a flotante y al volver (antes se abría una página nueva y la respuesta se
  cortaba).
- **El modelo entero al flotar**: nueva opción en Ajustes › Tú y tu personaje, «Desvanecer los pies al flotar».
  Apagada, se ve el personaje completo, sin el degradado de abajo.
- **Cámara libre**: el modelo se gira por completo en horizontal y en vertical, se desplaza con el botón derecho
  y la rueda acerca o aleja hacia donde apunta el ratón. Flotando: botón derecho para girarlo, central para
  desplazarlo y Ctrl + rueda para acercar la cámara. Doble clic vuelve al encuadre de siempre.
- **Tu personaje vive en el escritorio** (modo flotante, nuevo apartado Ajustes › «Escritorio»):
  - te sigue con la mirada y reacciona al pasar el ratón, al tocarla (cabeza o cuerpo) y al arrastrarla;
  - gravedad: si la sueltas en el aire cae a la barra de tareas;
  - pasea de vez en cuando por el borde de abajo;
  - se puede sentar sobre la ventana activa y la sigue si la mueves;
  - cuando le pides algo en una aplicación, va al lado de esa ventana y se la ve trabajando de espaldas
    (teclea, señala, desplaza) y al terminar se da la vuelta y vuelve a su sitio.
  Con un juego o un vídeo a pantalla completa se queda quieta. Las ventanas solo se miran por su posición.
  - Sentada sobre una ventana se pone de costado, con las manos en el borde y la cara hacia ti, para que la ropa no
    se vea rara; andar tiene un ciclo de marcha natural y avanza al ritmo de sus pasos.
  - Transparencia al flotar: elige cuánto se transparenta; con el ratón encima o al agarrarla se ve entera.
- La opción «Desvanecer los pies al flotar» pasa a ese apartado.
- La mirada en vivo sin clave de la nube ya no dice que se agotó la cuota.
- **Personalidades** (nuevo apartado Ajustes › Personalidad): ocho incluidas (De confianza, Pura energía, Ironía
  fina, Corazón tímido, Modo profesional, Calma total, Orgullo y ternura, Caos simpático). «Personalizar» copia
  una para ajustarla (nueve rasgos, forma de hablar, muletillas, gustos, ánimo habitual, emociones y frases de
  ejemplo) y también se puede crear una desde cero. Las respuestas siguen la elegida: reacciona antes de ayudar,
  tiene opiniones y no suena genérica.
- **Estado de ánimo**: las emociones que muestra le dejan un ánimo que dura entre turnos y vuelve poco a poco al
  de siempre de su personalidad. Además nota cuánto hace que no hablabais.
- **Toques por partes del cuerpo**, también en la ventana normal (un clic corto sobre el personaje): cabeza,
  pecho, barriga, cadera, piernas, pies, brazos y manos reaccionan distinto, y al repetir sube de tono (corazones
  grandes en la cabeza; sorpresa, rubor, «no, no» y enfado en el pecho o las piernas; cosquillas en la barriga y
  los pies), según su personalidad.
- **Reacciona a cómo la miras** con la cámara libre: de muy cerca a la cara, al pecho o a las piernas, desde abajo,
  por la espalda o haciéndola girar. A veces te lo dice en voz alta, con su personalidad (Ajustes › Personalidad ›
  «Comentar toques y miradas»; como mucho uno por minuto con la nube).
- **Escribirle flotando**: el botón del teclado abre una cápsula bajo el personaje (Intro envía, Esc la cierra).
- **Hace ella las acciones flotando**: en cada paso al usar una aplicación se coloca para que su mano quede sobre
  lo que pulsa o escribe: de pie, en cuclillas o de rodillas si está abajo, de puntillas si está arriba.
- **Permisos**: «Permitir siempre» también para usar una aplicación, y nueva opción **Acceso total** (Ajustes ›
  Acciones en tu PC) para que no pregunte nunca. Los pasos delicados que no pediste se siguen confirmando.

## 0.7.0 — 2026-11-16

Correcciones y mejoras de una revisión general del companion en Windows y en el Mac.

- **Seguridad: «abrir una carpeta» ya no acepta carpetas de red.** Con una ruta como `\\servidor\carpeta`, solo
  comprobar si existía hacía que Windows se conectara a ese servidor y le diera una huella de tu contraseña, antes
  de pedir permiso (por ejemplo, si el modelo la sacaba de un texto que se veía en la pantalla compartida).
- **Las claves de API se guardan cifradas**: en Windows con la protección de tu cuenta (copiadas a otra PC no
  sirven) y en el Mac en el Llavero. Las que ya tenías se cifran solas al arrancar.
- **Los ajustes ya no se pueden perder** si el companion se cierra justo al guardarlos (antes el archivo podía
  quedar a medias y se perdían la clave y la bienvenida). Queda además una copia del anterior.
- **La hora es la de tu PC.** Antes el instalador dejaba fija la de Lima en todas las PC.
- **Si Gemini va lento, pasa al siguiente modelo**: si un modelo tarda más de 8 s en empezar a responder dos
  veces seguidas, avisa y durante media hora empieza por el siguiente de la lista (hay días en que
  `gemini-3.6-flash` tarda 20–30 s y Flash-Lite responde en 3).
- **Aviso de versión nueva**: al abrir, si hay una versión publicada más nueva, lo dice y Ajustes › Estado trae
  el enlace para descargarla (una consulta anónima a GitHub como mucho cada 12 horas; `UPDATE_CHECK=0` la apaga).
- **Mac:** los textos ya hablan del Mac (no de «esta PC», «tarjeta gráfica» o «memoria de vídeo»), el estado
  dice que el oído va en la GPU del Mac (antes decía «CPU»), y un Mac con un chip más modesto ya no baja de modelo
  local sin motivo: allí «lento» se mide contra lo que suele ir ese modelo en ese Mac.
- **Privacidad:** los registros ya no guardan lo que dices ni lo que responde (solo cuántos caracteres;
  `LOG_TEXT=1` lo vuelve a activar), y «Borrar todo» compacta la base de datos para que lo borrado no quede dentro.
- Los resúmenes de la memoria no usan «él» ni «ella» cuando la conversación no deja claro tu género.
- Las ventanas se llaman «Companion» y la de compartir pantalla ya no nombra a un personaje fijo.
- La versión de Windows corre también las pruebas antes de publicarse.

## 0.6.2 — 2026-11-16

- **Mac: respuestas mucho más rápidas.** Con la voz completa, el companion empieza a hablar a los 3–4 s de que
  termines (antes, unos 33 s de media en una MacBook M5 Pro). El oído usa la GPU del Mac (0,3–0,7 s; si no puede,
  el procesador con más núcleos); la voz completa va en float16, con 16 pasos y un tramo de 4–5 s de la muestra de
  cada voz, y suena según se genera, sin esperar a la frase entera. Las frases largas se parten en las comas o antes
  de una conjunción, para que no queden huecos entre frases. En el Mac se vuelve a recomendar la voz completa.
- Las voces propias guardan también su tramo corto (las de antes se preparan solas al arrancar en el Mac).
- En la PC no cambia nada de la voz: allí ya tarda ~1,2 s por frase.

## 0.6.1 — 2026-11-16

- **Mac: modelos MLX.** En un Mac con Apple Silicon el cerebro local usa los Gemma 4 en versión MLX de Ollama
  (12B, E4B y E2B, recomendados en la lista de descarga): el doble de rápidos que los de PC en el mismo Mac y ven
  imágenes. Lo elegido antes con un nombre de PC pasa solo a su versión MLX. Necesita Ollama 0.31 o más reciente
  (si es anterior, el instalador lo dice y descarga la versión de PC).

## 0.6.0 — 2026-11-15

- **Pantallas de carga**: la ventana se abre al momento y enseña «Abriendo Companion» mientras arranca el
  servidor (si no llega a arrancar, dice por qué y deja ver el registro). Después, «Preparando a…» marca el
  oído, la voz, el cerebro y el personaje 3D según van quedando listos, y lo mismo al cambiar un ajuste que
  carga un modelo (el oído local, la voz completa, el modelo local).
- **Al cerrar la app se cierra todo**: el servidor se apaga en orden (para la voz completa y saca el modelo
  local de la memoria), se cierra lo que quede con sus procesos hijos y también Ollama si lo abrió el companion.
  Si la ventana se cuelga o se cierra desde el Administrador de tareas, el servidor lo nota y se apaga solo.
- **Solo nube** (Ajustes › Cerebro): cerebro, oído y voz en la nube, sin modelos en la PC. Medido: el servidor
  pasa de ~630 MB de RAM y 1,3 GB de vídeo a 62 MB y nada de vídeo. Al apagarlo vuelve lo de antes.
- **Oído en la nube** (Ajustes › Micrófono y cámara › Oído): Groq con una clave gratuita (unas 2.000 frases al
  día) o Gemini con la clave del cerebro; si falla, Whisper en el procesador.
- **Voz en la nube**: voces neuronales de Microsoft (Edge), gratis y sin clave. Sin internet suena la ligera.
- Incluye también la corrección de la 0.5.1 (voz completa con drivers de NVIDIA anteriores al 580).

## 0.5.1 — 2026-11-15 (solo Windows)

- **La voz completa arranca con drivers de NVIDIA anteriores a la serie 580** (laptop con RTX 3050). El
  instalador ponía siempre PyTorch para CUDA 13, que esos drivers no admiten: PyTorch no veía la tarjeta
  («cudaErrorNotSupported») y la voz intentaba cargar en el procesador sin llegar a sonar. Ahora mira qué CUDA
  admite el driver y, si es menor que 13, instala PyTorch para CUDA 12.6. Al actualizar se cambia solo.
- Si la voz completa no puede cargar, la frase suena con la voz ligera en vez de quedarse muda, y el registro de
  la voz (`voz.log`) explica el motivo.

## 0.5.0 — 2026-11-15

- **App para Mac con Apple Silicon** (macOS 14 o posterior): `Companion-0.5.0-mac.dmg`. Arrastra Companion a
  Aplicaciones y ábrela. La primera vez instala lo que falta, con una ventana de progreso, y con cada versión nueva
  copia solo lo que cambió. Funcionan:
  - la conversación por voz, el avatar y el modo flotante;
  - las dos voces: la completa usa la GPU del Mac;
  - el cerebro en la nube u Ollama para Mac;
  - compartir pantalla y cámara;
  - abrir apps, webs y carpetas, buscar archivos, temporizadores y volumen.

  Todavía no funcionan en el Mac: usar una aplicación por ti, controlar la música ni escuchar el sonido de lo
  compartido. La app no está firmada por un desarrollador de Apple: la primera vez, Ajustes del Sistema ›
  Privacidad y seguridad › «Abrir igualmente».
- **Voz completa en tarjetas de 4 GB**: para decidir si cabe, el companion ahora mide lo que usan los demás
  programas en la tarjeta (antes suponía 2 GB fijos). En una laptop con una RTX 3050 de 4 GB y el cerebro en la
  nube ya suena la completa; si un juego llena la tarjeta, pasa sola a la ligera. El instalador pone las dos
  voces desde 4 GB.

## 0.4.0 — 2026-11-15

- **Las dos voces se instalan** con cualquier tarjeta NVIDIA de 6 GB o más. Suena la **voz completa** y, si a la
  tarjeta le falta memoria de vídeo (un modelo local grande, o un juego abierto que la llena), **pasa sola a la voz
  ligera**. Con el cerebro en la nube vuelve la completa. Se puede apagar en Ajustes › Voz y sonido.
- Si la voz completa deja de responder a mitad de una respuesta, esa respuesta sigue con la ligera en vez de
  quedarse en texto.
- **Salida de audio y volumen**: elige por dónde suena (altavoces, auriculares…) y el volumen de la voz.
- **Ajustes por secciones**, más sencillos, con una «i» que explica cada opción.
- El botón para **flotar** sobre las ventanas pasa a la barra de abajo, junto a compartir pantalla y la cámara.

## 0.3.0 — 2026-11-15

- **Instalador `.exe`** con la misma ventana de siempre: instala en `C:\Program Files\Companion` (o la carpeta que
  elijas) y, si ya está instalado, lo encuentra y copia solo lo que cambió. Las descargas grandes (Python, el oído,
  las voces, PyTorch) no se repiten.
- Los tres personajes incluidos vienen en el instalador (antes, en otra PC solo aparecía la esfera).
- Compartir pantalla: **escuchar también el sonido** de la PC (interruptor al elegir qué compartir). Si Windows no
  entrega el sonido, se comparte la imagen igual y se avisa del motivo.
- Con el cerebro en la nube, el modelo local ya no le quita la memoria de vídeo a la voz completa.
- Voces propias desde una grabación, puerto libre automático al instalar y arrancar, e instalar y desinstalar con
  ventana y progreso en vivo.
