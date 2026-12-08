# Notas técnicas de Companion (historial de decisiones)

Detalle por tema de cómo y por qué está hecho cada parte, con fechas y mediciones. Lo escribían las sesiones de
Claude Code en `CLAUDE.md`; desde el 23 nov 2026 `CLAUDE.md` lleva solo las reglas y el mapa, y esto queda aquí.
Al cambiar una pieza, actualiza su apartado.

Companion de escritorio (solo esta PC, RTX 5070 Ti 16 GB, Windows 11) derivado de waifuv3 (`D:\waifuv3\waifu`).
Conversación por voz en tiempo real con Mika (avatar VRM). Ver `README.md` para el flujo y los ajustes.

## Cómo correr
- Todo vive en esta carpeta: `instalar.ps1` (o `bash instalar.sh`) trae uv y Python 3.13 a `runtime\`, crea
  `.venv` y `voz\.venv`, y baja las librerías 3D (`web\vendor`), Electron, Whisper (`models\whisper`), Piper
  (`models\piper`) y F5-TTS (`voz\modelos`). Solo Ollama queda fuera (programa del sistema). El Python 3.15 del
  sistema no tiene ruedas de CTranslate2; no hay Node en esta PC (la interfaz es ES modules sin compilar).
  En esta PC `.venv` sigue hecho con el Python de ComfyUI: `instalar.ps1` sin `-NoRehacer` lo rehace con el
  propio, pero para eso detiene el companion (hazlo solo si el usuario lo pide).
- Releases (15 nov 2026): `VERSION` + `CHANGELOG.md`; la etiqueta `vX.Y.Z` dispara `.github/workflows/release.yml`,
  que crea `dist\Companion-Setup-X.Y.Z.exe` con `scripts\instalacion\crear_instalador.ps1` (lanzador `instalador\Lanzador.cs`
  compilado con el csc.exe de Windows + `paquete.zip` con `manifest.json`: huella y tamaño de cada archivo de git).
  El .exe abre `ventana_instalar.ps1 -Paquete`: carpeta por defecto `C:\Program Files\Companion` (o la de
  `InstallLocation` en HKCU), admin una sola vez para crearla y dar Modificar al usuario (la app escribe ahí sus
  datos), luego `instalar_paquete.ps1` → `copiar_programa.ps1` (solo lo cambiado; borra lo que la versión anterior
  instaló y la nueva no trae; nunca toca lo que no está en un manifiesto) → `instalar.ps1` de la carpeta.
  Nunca escribe en una carpeta con `.git`. Prueba: `scripts\pruebas\prueba_instalador.py --paquete`.
  Antivirus (18 nov 2026): Defender marcó la 0.8.6 al descargarla como Trojan:Win32/Wacatac.B!ml (heurística !ml,
  archivo nuevo sin firma). Desde la 0.8.7 el lanzador abre PowerShell con `-ExecutionPolicy RemoteSigned` y SIN
  `-WindowStyle Hidden` (CreateNoWindow basta), y lleva `instalador\app.manifest` (asInvoker) y Version.cs (versión,
  empresa) que genera `crear_instalador.ps1`. No vuelvas a poner Bypass ni Hidden en el lanzador. Lo definitivo es
  firmarlo (sin certificado todavía). Publicar una
  etiqueta es publicar un Release: solo cuando el usuario lo pida. Si el título de la versión en `CHANGELOG.md`
  dice «(solo Windows)», el Release no crea la app para Mac.
- PyTorch de la voz completa (15 nov 2026): `instalar.ps1` lee en `nvidia-smi` el CUDA que admite el driver; con 13
  o más pone `+cu130` (las RTX 50 lo necesitan), con menos `+cu126` (con cu130, un driver anterior al 580 daba
  `cudaErrorNotSupported` en la laptop de la RTX 3050). `voz\servidor.py` no carga en el procesador si hay tarjeta
  NVIDIA que PyTorch no ve: da error y `tts.stream_speech` dice la frase con la voz ligera.
- App para Mac con Apple Silicon (15 nov 2026, decisión del usuario: «básico primero», sin firma de Apple):
  `scripts\instalacion\crear_app_mac.sh` (solo en macOS) crea `dist\Companion-X.Y.Z-mac.dmg`: Electron darwin-arm64 con
  `desktop\` en `Resources/app` (arranca por `desktop\mac.js`) y lo de git + `manifest.json` en `Resources/programa`.
  `mac.js` copia solo lo cambiado a `~/Library/Application Support/Companion` (o `COMPANION_HOME`), ejecuta
  `instalar.sh` con `COMPANION_UI=1` en `instalando.html` (mismas marcas que `instalar.ps1`), arranca
  `iniciar.sh --sin-ventana` y carga `main.js` (`COMPANION_BOOTED=1`: el candado es suyo). Versiones fijas:
  `requirements-mac.lock` y `voz\requirements-mac.lock` (macOS 14, de los locks de Windows con `fijar_versiones.ps1`).
  En el Mac: memoria unificada (`llm._mac_memory`: dos tercios de la RAM para la GPU), oído en la GPU (CTranslate2
  `device="mps"`, 0,7 s por 4 s de habla; si falla, procesador con 10 hilos), voz completa en MPS (16 nov 2026:
  `voz_proc` pone `VOZ_NFE=16`, `VOZ_REF_CORTA=1` y `VOZ_LARGA=90`; `servidor.py` pasa F5 a float16 en MPS y usa el
  tramo `short` del .json de la muestra, de `scripts\herramientas\recortar_muestras.py` / `voice_import.add_short`; primer audio
  ~3 s, antes 33 s de media; en la PC la muestra corta no gana nada) y sin la comprobación con Whisper (solo se hace
  con el oído en CUDA; sin comprobación, `Session._say` manda el audio según llega),
  acciones con `open` y `osascript`. No hay `controlar`, `multimedia` ni sonido de lo compartido (`CAN_AUDIO`).
  Cerebro local en el Mac (15 nov 2026, petición del usuario): Gemma 4 MLX de Ollama (`profile.MAC_MODELS`, RUNNER
  mlx en `ollama ps`); `config.for_this_pc` traduce los nombres de PC (`MLX_EQUIV`) en `.env` y en lo guardado. En
  MLX el E4B ocupa más que el 12B: el catálogo va por capacidad, no por memoria. Medidos con
  `scripts\herramientas\medir_modelos_locales.py` en la MacBook del usuario (M5 Pro, 24 GB); `scripts\pruebas\prueba_mlx.py` prueba el
  companion aislado con ellos (solo en el Mac).
  Se prueba en `.github\workflows\mac.yml` (macos-15; `release.yml` lo llama y adjunta el .dmg al Release). Nadie
  lo ha probado aún en un Mac con micrófono: el usuario lo probará.
  Pruebas de Electron en el Mac (17 nov 2026): `_prueba.ELECTRON` usa `desktop/electron/Electron.app` (Electron
  darwin-arm64 de la misma versión, o `COMPANION_ELECTRON`) y `_prueba.cerrar` cierra los procesos en los dos
  sistemas. macOS devuelve a la pantalla las ventanas creadas en x=-4000 y deja a 2 cuadros por segundo las que
  da por tapadas: con `COMPANION_TEST=1` en el Mac, main.js y mac.js usan `enableLargerThanScreen` (la flotante,
  sin marco), `showInactive` + `setPosition`, opacidad 0 y sin clics para las que tienen marco, y apagan el
  frenado de ventanas tapadas. `crear_app_mac.sh` copia todos los .js y .html de `desktop/`.
- Instalar y desinstalar con ventana (14 nov 2026): `Instalar.bat` → `scripts\instalacion\ventana_instalar.ps1` (WPF) que ejecuta
  `instalar.ps1` con `COMPANION_UI=1` y lee sus marcas (`::paso::`, `::progreso::`, `::omitido::`, `::error::`,
  `::fin::`, de `scripts\instalacion\comun_instalacion.ps1` y `preparar_recursos.py`). `Desinstalar.bat` →
  `scripts\instalacion\ventana_desinstalar.ps1` → `desinstalar.ps1`. Si añades un paso al instalador, márcalo y añádelo a
  `$definicion` de la ventana. Pruébalas con `scripts\pruebas\prueba_instalador.py` (ventanas fuera de pantalla y capturas;
  `--real` instala de verdad en una copia de `data\`, `--desinstalar` en una copia temporal). Nunca abras la ventana
  ni ejecutes el desinstalador contra esta carpeta sin que el usuario lo pida.
- Servidor: `.venv\Scripts\python.exe -m companion` (puerto 8200, o el `PORT` de `.env`: si otro programa usa el 8200,
  `instalar.ps1` e `iniciar.ps1` eligen uno libre con `Puerto-Libre` de `scripts\instalacion\comun_instalacion.ps1`). `iniciar.ps1`
  lleva un candado (mutex) para que dos arranques a la vez no lancen dos servidores. `iniciar.ps1 -SinVentana` lo arranca sin abrir la ventana.
- Pruebas rápidas (segundos, sin GPU ni servidores, datos en una carpeta temporal): `.venv\Scripts\python.exe -m
  unittest discover -s tests -t .`. Córrelas tras cada cambio; cubren los frenos de acciones y control.
  Desde el 5 dic 2026 incluyen las de JS de la interfaz (`tests/js/pruebas_web.mjs`, por `tests/test_web_js.py`): con
  Node si lo hay y, si no, con el de Electron (`ELECTRON_RUN_AS_NODE=1`); la CI las corre además con Node 22. Solo
  importan módulos que no tocan el DOM ni three.js al cargarse; de `orb.js` y `effects.js` se lee el texto. Las tablas
  del personaje se corren con un `Pose` de verdad y un personaje de mentira (`fakeAvatar`): si una tabla empieza a leer
  otra cosa del personaje, añádela ahí. `main.js` delega en `permisos.js` (tarjetas «¿Permitir?» y Ajustes › Acciones)
  y `modos.js` (modo de funcionamiento y proveedor en vivo): sus funciones se importan por nombre y `initActions` /
  `initModes` les pasan lo que leen de main.js (`config`, `floating`, `send`, `toast`…) como funciones.
- Pruebas sin micrófono: `scripts\pruebas\prueba_componentes.py` y `scripts\pruebas\prueba_ws.py` (ver README).
- Los `.ps1` llevan BOM UTF-8: Windows PowerShell 5.1 lee sin ella los acentos como ANSI. Mantenla al crearlos.
- Versiones fijas: el instalador usa `requirements.lock` y `voz\requirements.lock` (uv 0.13.8 con su SHA-256).
  Tras cambiar dependencias y probar, rehazlos con `scripts\instalacion\fijar_versiones.ps1`.
- Registros: `iniciar.ps1` guarda las tres sesiones anteriores (`data\companion.1.log`…) y `voz_proc` la anterior
  de la voz (`voz.1.log`). Desde la 0.7.0 no llevan lo que se dice (`config.shown`: solo cuántos caracteres;
  `LOG_TEXT=1` en `.env` lo vuelve a escribir). Aun así, no los muestres ni los subas.
  «Copiar informe» (Ajustes › Estado, 5 dic 2026, `companion/diagnostics.py`, `GET /api/diagnostics`, solo esta PC y
  en `PAIRED_BLOCKED`): versión, sistema, tarjeta (nvidia-smi), modo y cada pieza, funciones encendidas (nunca qué
  contienen: ni el registro de acciones ni los nombres de servidores MCP), cuántos mensajes y recuerdos hay y las
  últimas 25 líneas WARNING/ERROR de `data\companion.log` (los tracebacks no: su última línea puede llevar datos).
  Todo texto que no escribe el propio módulo pasa por `scrub`: claves guardadas (por `secret.reveal`, en memoria) y
  tokens, enlaces con `pair=`/`token=`…, formas de clave (`AIza…`, `gsk_…`, `sk-…`, 32+ alfanuméricos), correos,
  `C:\Users\<nombre>` y `/Users/<nombre>`, MAC e IP (salvo 127.0.0.1 y 0.0.0.0; las horas y versiones con puntos no se
  tocan) y tu nombre como palabra suelta. Con `LOG_TEXT=1` no entra ninguna línea del registro. La interfaz
  (`web/js/informe.js`) solo pregunta `?probe=1` al abrir Ajustes, porque armarlo tarda; al copiar añade la ventana
  (escritorio o navegador, WebGL, pantalla). Sin permiso de portapapeles selecciona el texto para Ctrl+C.
  La ventana (17 nov 2026) escribe `data\ventana.log` (anterior: `ventana.1.log`; en pruebas `data\prueba`): errores
  y avisos de la consola de la página, «no responde» y caídas de la página o de la tarjeta gráfica. El bucle de
  dibujo (`tick` en main.js) nunca se para por un error (`tickPart`), las cargas de modelo van de una en una
  (`loadSeq`, 90 s como mucho) y tras perder el contexto WebGL se recarga el modelo (`onContextRestored`).
  Fluidez (19 nov 2026, «tirones a pantalla completa»): `_readProbe` (readPixels) solo si el ratón se movió o cada
  150 ms; `resize` limita los píxeles a `MAX_PIXELS` (3,7 M) y `_frameWatch` baja la resolución un 20 % si 3 s
  van a menos de 40 fps; `setLevel` (main.js) solo escribe `--level` si cambia; `updateHit` con el ratón quieto
  mira cada 120 ms. No vuelvas a leer píxeles ni a escribir estilos en cada cuadro.
- El panel de navegador de Claude bloquea el micrófono: ahí la interfaz se prueba escribiendo; el avatar,
  con `scripts\pruebas\maniqui_vrm.py` (maniquí VRM 1.0 o `--v0`) y `window.companion.avatar` en la consola.
  Para el micrófono de verdad, `scripts\pruebas\prueba_navegador.py` (Chrome oculto y en silencio, con un micrófono simulado).
- Modelos incluidos (decisión del usuario, 13 nov 2026): `avatar1` (`models\avatar1.vrm`, por defecto), `avatar2`
  y `avatar3` (la esfera), con nombres genéricos sin género. El modelo de Mika está retirado: no lo vuelvas a
  ofrecer. `models.LEGACY` traduce lo guardado antes (default/chica/chico/esfera). `mika.vrm`, `mika_base.vrm`,
  `chica.vrm` y `chico.vrm` siguen en disco sin usarse; no los borres sin que el usuario lo pida.
  No abras la ventana del companion sin avisar: el usuario suele estar jugando.
- Ventana y flotante (16 nov 2026): `desktop/main.js` tiene UNA página (`WebContentsView`) y al cambiar de modo la
  pasa de un `BaseWindow` a otro sin recargarla (`open`), y avisa a la página con `companion:mode`
  (`setMode` en `web/js/main.js`: `floating` cambia en caliente). Así no se corta la voz ni la conversación. No
  vuelvas a abrir una página nueva por modo. Cámara libre (`OrbitControls` sin límites de ángulo, con
  desplazamiento y zoom hacia el cursor); flotando: izquierdo mueve la ventana, derecho gira, central desplaza,
  Ctrl + rueda acerca (`avatar.zoom`), doble clic `avatar.resetView`. «Desvanecer los pies al flotar»
  (`companion.float.fade` en localStorage; apagado = `body.no-fade` + `avatar.setFullBody`, cuerpo entero).
  Prueba: `scripts\pruebas\prueba_flotante.py` (sin cerebro: suena un tono y cambia de modo dos veces).
- Mascota de escritorio (16 nov 2026, solo flotando; Ajustes › «Escritorio (modo flotante)», `companion.pet` en
  localStorage): `desktop/pet.js` mueve la ventana (gravedad hasta la barra de tareas, paseos, sentarse sobre la
  ventana activa y seguirla, ir al lado de la ventana de una acción «controlar» y volver) y manda a la página
  `pet:event` (cursor, activity, workmode, gesture); la página pone las animaciones (`avatar.setActivity`:
  walk | carried | fall | sit | work, `ACTIVITIES` en `web/js/avatar/activities.js` y su versión en orb.js; gestos internos `_toque` y
  `_aterrizar`) y le manda los puntos del personaje (`avatar.anchors`: pies, asiento, cabeza), el estado y las
  acciones. La ventana activa la da `GET /api/desktop/scene` (`companion/desktop_scene.py`: solo posición y estado,
  nunca título ni contenido; el sondeo no va al registro). `control_start`/`control_step` llevan `window` (dónde
  está) y `kind`/`point` del paso. Con algo a pantalla completa no pasea ni salta. Mientras trabaja, el modelo no
  recibe clics (los reales del control lo atravesarían). Mover la ventana flotante SIEMPRE con `setBounds` y el
  tamaño guardado: con escalado 150 %, `setPosition` o `getBounds` la hacen crecer en cada llamada (medido).
  Prueba: `scripts\pruebas\prueba_mascota.py` (pantalla y ventanas inventadas en x=-4000, nunca las reales; hoja de
  poses en `data\prueba\mascota_poses.png`). Poses con cada modelo, incluidos los VRM propios del usuario (se copian
  solo a `data\prueba`): `scripts\pruebas\hoja_modelos.py`. Sentada va DE COSTADO (`opts.side`) y con los muslos algo caídos:
  de frente y con muslos horizontales, faldas y vestidos atravesaban las piernas (16 nov 2026). Andar: `WALK_HZ`
  (avatar.js y pet.js, el mismo) y la ventana avanza según el largo de la pierna, para que no patine.
  Transparencia al flotar (`alpha` en `companion.pet`, `--pet-opacity`): con `.hover` (ratón encima o agarrándola)
  vuelve a opaca.
  Fluidez (17 nov 2026): en el proceso principal de Electron en Windows, `setInterval(16)` da un cuadro cada 31 ms
  (medido; el mínimo es 15,6 ms). Mientras algo se mueve, pet.js pide cuadros (`frames`) y la página llama a
  `desktop.pet.frame()` en cada requestAnimationFrame (`pageFrame` → `frame`); el temporizador de 8 ms es solo
  respaldo. Todo movimiento nuevo de la ventana va por `animate` o por `frame` con dt, nunca con su propio
  temporizador. Sentada, la escena se mira cada 150 ms y `followSeat` la sigue. `moving` → `body.pet-moving`
  (barra y subtítulos escondidos; `#asks` y `#control` nunca). `insets` → `--pet-cut-*` (lo que queda fuera del área
  de trabajo: la barra sube). Con los pies por debajo de la ventana, `A().feet` es el borde de abajo. `fitBar` (main.js)
  encoge la barra con `zoom` para que quepa en la ventana (mínimo 220 px de ancho).
  `prueba_mascota.py` mide los fps (`lastMoveFps`) y la barra con zoom (8b).
- Animación (`web/js/avatar.js`, con sus tablas en `web/js/avatar/` desde el 5 dic 2026: poses, manos y brazos,
  emociones, gestos y actividades; y desde el 7 dic, las piernas en `avatar/legs.js`: colisionadores de la falda,
  `_measureLegs`, `_legIK`, `_ikChain` y `_leanIK`, que `addLegs(Avatar)` copia en la clase como métodos con el mismo
  `this`): muelles por hueso (`SPRING`), ruido suave en lo ocioso, dedos por separado
  (`ix` índice, `sp` abanico en `ARMS`). Para probar poses desde la consola: `await import('/js/avatar.js')` da
  `ARMS` editable en vivo; `avatar.sheet([...])` hace la hoja de contactos.
- Animaciones grabadas (17 nov 2026, petición del usuario: «como ZZZ»): `web/anim/clips.json` (Quaternius UAL 1 y 2,
  CC0, `web/anim/CREDITOS.md`) hecho con `scripts/herramientas/convertir_animaciones.py` (giros respecto a la pose en T =
  espacio normalizado de three-vrm, en Euler XYZ). `web/js/clips.js` las muestrea; `applyLayer` las pone con
  máscara por zonas ANTES de lo procedural (reposo/hablar en `_buildPose`, andar, agacharse/arrodillarse en
  `pointerWork`, caer, `_aterrizar`, enfado = brazos cruzados). Solo clips CC0 o equivalentes: Mixamo no deja
  repartir sus archivos y Bandai Namco es no comercial. En la hoja: `{clip: 'walk', clipT}` muestra un clip y
  `{clips: false}` lo de antes; `avatar.clipOn = false` las apaga en vivo. Flotando, `_inertia` mueve las puntas
  de los muelles del VRM lo contrario a la ventana (`_currentTail`/`_prevTail` de three-vrm). `anchors().step`
  da el largo del paso a pet.js. Probado con los 3 incluidos y los 4 VRM del usuario (copias en `data\prueba`).
  Estilos (17 nov 2026, «aplica todo lo que se pueda»): `walk_<estilo>`/`idle_<estilo>` de 100STYLE (CC BY 4.0: hay
  que citar «The 100STYLE Dataset - Ian Mason»; Zenodo 8127870), con `--estilos` y `scripts/herramientas/anim_bvh.py` (bucle
  recortado de cada toma, sin recorrido ni giro, cuello −15°). `EMO_STYLE`/`EMO_AMP`, `_styleNow` (emoción o
  personalidad), `styleW` (fundido), `_styled` (marcha a la par por `cycles`), `gait()` → `anchors().hz/speed` →
  pet.js. Pies: `_legIK` al final de `_applyPose` (clavados de pie con pasito, solo altura al andar; `ikOn`).
  Descartados por licencia: Bandai Namco, LAFAN1, ai4anim-webgpu (no comerciales).
- Cara ARKit (17 nov 2026, «lo añades»): `face.addParts` busca primero las 52 formas de ARKit (`ARKIT_NEED`, sin
  importar mayúsculas ni prefijos) y arma cada parte (`brw…`, `eye…`, `mth…`) con varias (`ARKIT_PARTS`), más partes
  propias `ak…` (media sonrisa, una ceja, labios apretados, mejillas, nariz, `LIP_PARTS` de los labios al hablar:
  `_face` las mueve con `mouth.oh/ou` y `lipClose`). `parts.kind` = 'arkit' | 'vroid'. Probado con Test-Chan (CC0,
  solo en `data\prueba`). Ningún VRM del usuario ni los incluidos tienen ARKit.
- Dedos y cara (17 nov 2026, «utiliza los repositorios… que se adapten mejor»): `HANDS`/`hs`/`p.hand` (cada dedo,
  `CASCADE`, `FINGER_RATE`, oposición del pulgar `THUMB`: en Y negativo, medido con primeros planos); gestos
  `pulgar` y `paz` (también en prompt.py y orb.js). `web/js/face.js`: partes de VRoid como expresiones `p_…`
  (`addParts`, solo si hay cejas, ojos y boca) + `EMO_PARTS` + `Micro` (ideas de TalkingHead, MIT; ninguno de los
  VRM del usuario tiene ARKit, así que Audio2Face y las caras de TalkingHead no sirven). `web/js/lipsync.js` adapta
  wawa-lipsync (MIT: el aviso va en `web/js/CREDITOS.md`). Primeros planos en la consola: proyectar un hueso dentro de
  `renderer.render` durante `sheet` y recortar. Triste: `idle_triste` con `spine` 0,4 y `head` 0,25.
- Bailes y vuelta (18 nov 2026, «más animaciones y bailes»): `DANCES` en `web/js/avatar/gestures.js` (clip, twist, ola, robot,
  saltitos; `_bailar` elige uno sin repetir con `a._dance`), `_girar` con `SPIN_PREP/TURN/END` (impulso al revés,
  giro quíntico en `_petTick`, passé y cabeza que «mira al frente»), pasatiempos nuevos `_ninja`, `_zombi`,
  `_llamar`, `_boxear`, `_concentrar` (públicos sin «_», `concentrarse`; en prompt.py, play.py y orb.js) con clips
  nuevos de UAL (`convertir_animaciones.py --anadir` añade a clips.json sin rehacer los de 100STYLE). Esfera
  flotando: `frame` la sube y `anchors().feet` es el borde de abajo de la ventana.
  Coquetos (petición del usuario): `_sensual`, `_posar`, `_beso`, `_melena` (públicos sin «_»), sugerentes y nunca
  explícitos; NO van en HOBBIES. En play.py «sensual» va antes que «bailar».
- Pasatiempos y rubor (17 nov 2026): `HOBBIES`/`BORED_AFTER` (gestures.js) y `wake`/`endHobby` (avatar.js) (gestos `_…` largos;
  clip `spell` añadido a `WANTED`), interruptor «Se entretiene sola» (`companion.hobby`). Las pruebas que miran
  posiciones ponen `avatar.hobbyOn = false` (prueba_mascota). Rubor: `effects.attachBlush` (planos hijos de la
  cabeza, con profundidad) y `_onSkin` (rayo a la piel); la esfera sigue con los carteles.
- Sueño y peticiones (17 nov 2026): `SLEEP_AFTER`, `sleepNow`/`_sleepPose`. Lo normal es `lean` (petición del
  usuario: «que se recueste en la esquina… con una tablet o un celular hasta que se duerme»): `_leanPose` + `LEAN`
  (editable en vivo) + `web/js/props.js` (`Device`, `_placeDevice` después de `vrm.update`). Flotando espera a
  `restAt`: `onSleep(on, mode)` → `desktop.pet.rest` → pet.js `rest`/`walkTo` (va a la esquina aunque esté «dormida»)
  → evento `rest`. `body.sleeping` quita el degradado de pies. `nod` (seiza) y `nap` (`lay_up` al revés) quedan para
  la ventana. Postura (imagen de referencia del usuario, apoyada sobre un codo): base `lay_up` en `LEAN.base` 0,28,
  reflejada con `mirrorPose` para `side < 0` (la animación no es simétrica), `LEAN.roll` hacia el costado de apoyo, y
  `_leanIK` con `_ikChain` (IK de dos huesos con polo): manos a la pantalla delante del pecho (dormida, al pecho), codo
  de apoyo hacia el suelo detrás, pie de la pierna alta delante de la rodilla de la tendida (`LEAN.ik`). La tendida es
  la que da a la cámara (`ik.leanDown`), con la rodilla fijada algo hacia delante (si no, se doblaba al revés).
  Variantes (`LEAN.variants`: codo, rodillas, tumbada; `sl.variant`, al azar sin repetir; `float: false` = no en la
  ventana flotante): base y base dormida de `lay_up`, piernas (`extend`/`raise`/`knees`), puntos de pantalla y de
  descanso (`screen`/`rest`, desde chest, head o knees) y cabeza; `_leanIK` y `_placeDevice` (`_restPoint`) las usan.
  `hipsY`/`headY` se miden en la pose en T al cargar (medidas con el modelo anterior dormido salían mal).
  Recostada: `_legIK` con `ik.lean` (pierna izquierda tendida a ras de suelo hacia delante y algo hacia
  su lado, `LEAN.legSide`, con el pie siguiendo a la pierna; antes seguía a la animación y en algunos modelos quedaba
  cruzada bajo la otra; la derecha pisando). `LEAN.legReach` 0,75: la rodilla algo levantada (petición del usuario).
  Al dormirse se cierra el chat (`onSleep` → `showKeyboard(false)`); `pet-moving` no esconde `#text-form`.
  `LEAN.lift` (cadera a ~10 cm) y, flotando, `LEAN.rise` (todo el cuerpo algo arriba, que la pierna no se corte).
  Ropa: `_legColliders` (cápsulas en muslos y espinillas + suelo, en los huesos de verdad; `sb._isSortedJointsDirty`).
  Prueba: `prueba_mascota.py` 8d (captura en `data\prueba\mascota_recostada.png`). `onSleep` →
  `pet.state('sleep')`. Gestos públicos en `GESTURES` (alias de
  los `_…`) + `dormir`; en prompt.py `GESTURES` y la frase «Tienes cuerpo en la pantalla…»; `companion/play.py`
  (`guess`: imperativo, o «puedes/quiero que…» + infinitivo o subjuntivo; negaciones fuera) y `Session._speak` lo
  añade a la primera frase. Solo mueve al personaje: no es una acción en la PC.

- **El usuario puede tener el companion abierto.** No reinicies ni apagues el servidor real (puerto 8200): pídele
  que lo haga él (`detener.ps1`, o `Companion.bat`, que lo reinicia solo si el código o `.env` son más nuevos).
  Nunca llames a `DELETE /api/memory` contra él: borra su conversación y sus recuerdos. Las pruebas van
  contra el servidor aislado de `scripts\pruebas\_prueba.py` (puerto 8201, `data\prueba`); con `--local` usan Ollama.
- Tarjetas pequeñas (18 nov 2026, «optimizar para 4-6 GB»), medido en esta PC: voz completa 1,03 GB en reposo y
  1,12 de pico (F5 ya va en float16 en CUDA); Whisper en GPU int8_float16: turbo 1,29 GB / 1,4 % de palabras
  perdidas, small 0,53 / 3-5 %, base 0,14 / 6-9 % (small en el procesador: 1,8 s por frase). `profile.ear_model`:
  small por debajo de `SMALL_EAR_BELOW` (6,5 GB) si está en `models\whisper\small` (lo trae `preparar_recursos.py
  --oido`, no en el Mac); `STT_MODEL` en `.env` manda. `EAR_MODELS`/`ear_gb()` en las cuentas. Avatar: los
  incluidos traen 8 texturas de 4096 px (~430 MB de vídeo); `avatar.setQuality` + `_shrinkTextures` (createImageBitmap
  al cargar) y `QUALITY`/`qualityNow` en main.js (≥7,8 GB alta, ≥5,5 media 2048 px, si no baja 1024 px; sin dato de
  tarjeta, media; `companion.quality` en localStorage, Ajustes › «Calidad del personaje»). Nube saturada: `Overloaded`
  (5xx, «high demand», sin respuesta) y `CLOUD_FIRST_S` 4,5 s al primer texto si quedan otros modelos → `_busy` (al
  final `CLOUD_BUSY_S` 10 min); la mirada en vivo calla si está saturado; `stt_cloud._busy` 5 min. Medido el 18 nov:
  gemini-3.6-flash daba 503 tras 8-49 s y Flash-Lite contestaba en 1 s. El plan Google AI Pro no sube los límites de
  la API (solo AI Studio). Herramientas para medir: no se guardaron en scripts (eran de una sesión).
  Laptop del usuario (RTX 3050 4 GB, i5-12500H, 16 GB; probada el 18 nov 2026 por Remote Control con la 0.8.3): F5
  tardaba 5,4–6,6 s por frase (GPU al 100 %); con 16 pasos + muestra corta + VOZ_LARGA 90, ~1,9 s y más rápido que
  tiempo real. `voz/servidor.py _medir_tarjeta`: tras calentar mide una frase corta; si pasa de `LENTA_S` (2,5 s,
  `VOZ_LENTA_S`) entra en modo rápido (`/health` → `fast`, `phrase_s`), salvo VOZ_NFE/VOZ_REF_CORTA fijados.
  `voz_proc.fast()` → `Session._checks_voice` no comprueba con Whisper en modo rápido. Todo junto ahí (turbo + voz
  + avatar + Brave): ~2,1 GB de 4; con la 0.8.4 (small), 1,3 GB. `STT_MODEL=large-v3-turbo` (el de los .env
  antiguos) cuenta como automático. La voz da `/health` tts=f5 solo con `estado["listo"]` (tras medir): con la 0.8.4
  la primera respuesta se pidió durante la medida y el primer audio llegó a los 30 s. Con la 0.8.5 allí: primera
  frase ~1,3 s y primer audio ~4,1 s (voz ~2,9 s), pero con pausas a mitad de respuesta; `Session._speak` en modo
  rápido junta frases de menos de `FAST_MERGE` (60) hasta `FAST_MERGE_MAX` (90) letras (`pending` guarda la que no
  cabe). Pruebas: `tests/test_voz_juntar.py`. Con la 0.8.7 allí (6 turnos): primera frase 1,1-2,5 s, primer audio
  2,6-3,9 s (voz ~1,4 s), sin pausas a mitad de respuesta, 1,3 GB de vídeo; Defender no marcó el instalador. El
  primer turno sin «Primer audio» es el saludo cortado porque el usuario habla enseguida (esperado).
- Memoria de vídeo (16 GB): voz completa ~1 GB (`voz\servidor.py`) + Whisper ~1,3 GB + escritorio ~2,5 GB. El modelo local tiene que
  caber en lo que queda: `gemma4:e4b-it-qat` (4,8 GB, el recomendado) con respaldo `gemma4:e2b-it-qat`.
  `gemma4:12b` (10,6 GB) cabe desde que la voz es la propia (58–93 tokens/s, 13 nov 2026) y está en el catálogo
  con `recommend: False` (con un juego abierto no cabe); el usuario lo tiene elegido. `llm.py` mide la velocidad
  de cada turno y baja de modelo si va lento (12B → E4B → E2B, `llm.local_models`).
- Estado del servidor de voz: `tts.stream_speech` espera a que cargue (503) y `voz_proc.recover` lo relanza si
  se cayó. Los temporizadores viven en el servidor (`session._start_timer`), no en la conexión.
- El servidor rechaza peticiones cuyo Host no sea `127.0.0.1`/`localhost` (`TrustedHostMiddleware`, contra DNS
  rebinding). Un cliente de pruebas tiene que usar uno de esos nombres.
- Compartir pantalla: `desktop\main.js` abre `picker.html` (pantallas y ventanas). En las pruebas se comparte
  la ventana `desktop\tarjeta-prueba.html`, nunca una ventana real.
  Sonido de lo compartido (15 nov 2026): interruptor en `picker.html`. La imagen se comparte sola y DESPUÉS
  `vision.addDesktopSound` pide aparte `audio: 'loopback'` (toda la PC, junto a una pantalla cuya imagen se para;
  `companion:share-audio-next` evita el selector). Si el sonido falla, la imagen sigue y se avisa con el motivo
  (juntos, un fallo del sonido tumbaba también la imagen). → `audio.startScreen` (trozos de 1 s, nunca mientras
  suena Mika) → `screen_audio` → `companion/screen_audio.py` (Whisper `transcribe_media` cada ~6 s, solo en GPU) →
  nota de texto ajeno en el último mensaje y freno de acciones. El texto oído no va al registro. Prueba:
  `scripts\pruebas\prueba_sonido_pantalla.py` (sin cerebro; con dispositivos simulados, que también simulan el sonido de la
  PC: la captura real de Windows solo se ha probado en la PC del usuario).
- App de escritorio: `desktop\` (Electron descargado por `scripts\instalacion\instalar_escritorio.ps1`). `scripts\pruebas\prueba_escritorio.py`
  la prueba con `COMPANION_TEST=1`: ventanas fuera de pantalla, sin sonido, micrófono y cámara simulados.
  No envíes a ningún LLM una captura real de la pantalla del usuario en una prueba.
- Cuota: la capa gratuita de Gemini da 20 peticiones al día por modelo en `gemini-3.6-flash`; cada prueba de
  conversación gasta varias. `llm.py` hace el relevo de modelos (`GEMINI_FALLBACK`: Flash-Lite y luego
  `gemma-4-26b-a4b-it`, con la misma clave) y, al final, a Ollama. El trabajo de fondo (resúmenes y pasos del
  control) va con `background=True`: primero `BACKGROUND_MODEL` (`gemma-4-26b-a4b-it`), luego el relevo.
  Con la nube elegida (15 nov 2026, tarjeta de 6 GB del usuario): el trabajo de fondo nunca cae al modelo local, y
  el respaldo de la charla va a la tarjeta solo si cabe en lo libre (`llm._fallback_place`); si no, al procesador
  (`num_gpu: 0`), para no quitarle memoria a la voz completa. Se descarga al volver la nube y al arrancar en nube.
- Memoria: los 8 resúmenes más recientes van en el prompt de sistema; los antiguos que comparten dos palabras con
  el mensaje van en el último mensaje (`store.relevant_summaries`). El resumen también saca líneas «DATO:»
  (`session.split_summary`, que descarta lo que parece privado).
- Memoria por significado (`companion/meaning.py`, 4 dic 2026; solo PC y Mac):
  - Qué hace: además de por palabras (FTS5), busca entre los recuerdos antiguos (los no fijados más allá de los 35
    recientes, que ya van en el prompt) y los resúmenes más allá de los 8 recientes los que tratan de lo mismo que el
    mensaje. Se mezclan con los de palabras por rangos recíprocos (RRF, k = 60): lo que sale por las dos va primero.
    Lo usan `meaning.related_memories` / `related_summaries` desde `Session._messages`; van en el último mensaje,
    como antes.
  - Modelo: `paraphrase-multilingual-MiniLM-L12-v2` de sentence-transformers (Apache 2.0), revisión
    `e8f8c211…`, archivo `onnx/model_quint8_avx2.onnx` (118 MB) más `tokenizer.json` (9 MB), en
    `models\significado`, con su SHA-256 comprobado. onnxruntime en el procesador con 2 hilos; media de la última
    capa y vector normalizado de 384 números; corta a 128 tokens.
  - Elección (con `scripts/herramientas/calibrar_significado.py`: 40 recuerdos y 10 resúmenes inventados, 36 + 8
    mensajes que tratan de lo mismo sin repetir palabras y 25 frases de charla):
    - multilingual-e5-small (cuantizado de Xenova) comprime todo entre 0,78 y 0,87. Un umbral fijo encuentra
      12 de 36 recuerdos con 0,28 colados por mensaje.
    - granite-embedding-97m-multilingual-r2 (cuantizado para AVX2) da resultados parecidos o peores: AUC 0,86.
    - MiniLM, al ser de paráfrasis, separa mejor las frases cortas: AUC 0,93.
    - Los cuantizados para AVX-512 se descartaron porque en procesadores sin él (Ryzen 5800X) pueden saturar.
  - Puntuación: al vector del mensaje se le resta el vector medio de 30 frases de charla genérica
    (`meaning.GENERIC`). Así bajan los recuerdos que se parecen a cualquier cosa. Con eso, y como mucho 2 recuerdos y
    1 resumen por mensaje:
    - `MIN_MEMORY` 0,25 encuentra 18 de 36, cuela 0,08 por mensaje y solo en 1 de 25 frases de charla entra algo.
    - `MIN_SUMMARY` 0,22 encuentra 2 de 8 sin colados; los resúmenes, largos, ya los encuentran bien las palabras.
    - Las frases de calibración no están en `GENERIC`, y el script lo comprueba.
  - Medido en esta PC (Ryzen 7 5800X): carga 1 s; el mensaje, 5 ms en otro hilo (`meaning.prepare`, mientras se
    decide la acción; el turno lo espera como mucho 0,5 s y si no, va solo por palabras); la búsqueda, menos de 1 ms;
    16 recuerdos, unos 70 ms.
  - Vectores: tabla `vectors` de `companion.db`. La clave es el SHA-256 del modelo más el texto, así que otro modelo
    o un texto editado dan otra clave. Los vectores entran en la copia diaria y se borran con «olvidar todo» y con
    «Restablecer mis datos» (`meaning.forget` vacía también lo que hay en memoria).
  - Los calcula un hilo de fondo al arrancar (`meaning.warm`, solo si hay algo que buscar) y cuando falta alguno.
    Va por tandas de 16 con pausas: suele haber un juego abierto. Quita los de recuerdos que ya no están.
  - Nunca frena un turno: sin modelo, con él apagado, si falla al cargar (`_failed`, no se reintenta) o si aún
    carga, se busca solo por palabras. Los textos nunca van al registro, solo cuántos vectores hizo.
  - Ajustes › Acciones y memoria: «Recordar también por significado» (`state["meaning"]`, encendido por defecto). Si falta el
    modelo, porque la instalación es anterior o falló la descarga, aparece un botón que lo baja
    (`POST /api/meaning/install`). Un teléfono emparejado no lo ve (`PAIRED_BLOCKED`).
  - Instalador: paso `significado` en `instalar.ps1`, `instalar.sh`, la ventana y `desktop/instalando.html`. Si
    falla, la instalación sigue. El desinstalador lo quita con «Programa». En las pruebas rápidas
    `COMPANION_MEANING=0` impide cargar el modelo de verdad; `tests/test_significado.py` usa uno de juguete.
- Partidas (`companion/gamestate.py`, 4 dic 2026; solo PC):
  - CS2 y Dota 2 por la Game State Integration de Valve:
    - Un archivo `gamestate_integration_companion.cfg` en su carpeta `cfg` hace que el juego mande su estado a
      `POST /api/gamestate/<juego>` con un token de 32 bytes que solo está en ese archivo.
    - El servidor rechaza lo que no llega de la propia PC, lo que trae `Origin` (una página web), los cuerpos de
      más de 500 KB y un token que no coincide (`hmac.compare_digest`).
    - Las bibliotecas de Steam salen del registro y de `libraryfolders.vdf`.
    - Dota 2 necesita además `-gamestateintegration` en sus opciones de lanzamiento (la tarjeta lo explica).
  - LoL: la API local de la partida (`https://127.0.0.1:2999/liveclientdata/allgamedata`) cada 2 s en partida y
    cada 10 s fuera. Su certificado es de Riot y se acepta solo por ser la propia PC.
  - Sucesos con peso: 3 importante, 2 normal, 1 menor (este nunca se comenta solo). `gamestate.pick` junta hasta
    3 de tipos distintos en una frase.
  - Ritmo (`Session.game_event`):
    - Entre comentarios, 20 s (75 s con la nube, y entonces solo lo importante, por la cuota gratuita); lo
      importante puede ir a los 6 s.
    - Nunca habla mientras alguien habla, piensa o espera una tarjeta. Lo importante espera hasta 25 s a que haya
      hueco.
    - Va como instrucción (`GAME` en `prompt.py`), así que nunca dispara acciones. En vivo va por
      `_live_send_text`. Un teléfono emparejado no lo recibe.
  - Al prompt solo pasan datos del propio usuario, nunca nombres de otros jugadores: los escribe cualquiera.
  - Ajustes › Dispositivos › «Tus partidas» (`web/js/partidas.js`). Al encender un juego se escribe su archivo y al
    apagarlo se borra; al arrancar, `refresh_cfgs` lo rehace si cambió el puerto.
  - En las pruebas de la interfaz, no enciendas esos interruptores: escribirían en la carpeta real del juego.
    `tests/test_partidas.py` usa una biblioteca falsa.
- Solo si la nombras (`companion/byname.py`, 5 dic 2026; PC, y en el Mac sin el modo de llamada):
  - Modos (`state["by_name"]`): `off`, `call` (solo mientras otra aplicación usa el micrófono) y `always`.
  - Llamada: el registro de privacidad de Windows (`CapabilityAccessManager\ConsentStore\microphone`, las de la
    tienda y `NonPackaged`). Una app con `LastUsedTimeStart` y sin `LastUsedTimeStop` tiene el micrófono abierto. No
    cuentan el propio companion (lo que cuelga de su carpeta) ni los navegadores. Se mira como mucho cada 3 s.
  - Nombrarla (`byname.mentions`): el primer nombre del personaje, comparado por cómo suena (c/k/qu, z/s, v/b, ll/y,
    sin h, sin letras dobles). Con 5 letras o más perdona una; los cortos, iguales. Después de nombrarla, 12 s
    (`FOLLOW_S`) sin hacer falta, y otros 12 desde que termina de contestar.
  - En la sesión: con el filtro, una voz no la interrumpe mientras habla y cada frase se transcribe aparte
    (`Session._gated_turn`): lo que no es para ella ni se guarda ni se contesta, y el registro solo dice el motivo y
    cuánto duró. En el modo «durante una llamada» avisa al empezar y al acabar la llamada. Solo con el micrófono de
    la PC y fuera de «En vivo» (ahí el audio va directo al proveedor).
- Reconocer tu voz (`companion/voiceprint.py`, 5 dic 2026; PC y Mac):
  - Modelo: WeSpeaker ResNet34 de VoxCeleb (`Wespeaker/wespeaker-voxceleb-resnet34`, Apache 2.0), 26 MB en
    `models\reconocer_voz`, revisión fijada y SHA-256 comprobado. No lo trae el instalador: se baja desde Ajustes
    (`POST /api/voiceprint/install`, con `companion/downloads.py`, la misma descarga que la memoria por significado).
  - Entrada: el fbank de Kaldi hecho con numpy (80 bandas mel de 20 a 8000 Hz, ventanas de 25 ms cada 10 ms,
    Hamming, preénfasis 0,97, sin la media de cada banda), como lo da torchaudio a WeSpeaker. Salida: 256 números.
  - Grabar (WebSocket `{"type": "voice_enroll", "on": true}`): las 4 frases siguientes de al menos 1,5 s de voz no
    van al modelo; la huella es la media de las cuatro y solo se guarda si se parecen entre sí (`SELF_MATCH` 0,5).
    Si en 4 minutos no termina, se deja. Las grabaciones no se guardan.
  - La huella es un dato biométrico: va cifrada en settings.json como las claves (`("voiceprint", "print")` en
    `secret.KEYS`), nunca vuelve a la interfaz, no va en la Mochila y se borra con «Borrar mi voz» o con
    «Restablecer mis datos».
  - Con el filtro encendido, cada frase se compara solo con sus tramas con voz (las que marca Silero en
    `Session._frame`) y solo sus 3 primeros segundos, antes de Whisper: si no es tu voz no se transcribe (la tele no
    gasta la tarjeta). Por debajo de 0,6 s de voz no se fía: vale solo justo después de hablar con ella o si la
    nombras. Con «solo si la nombras» también encendido hacen falta las dos cosas.
  - Mientras ella habla sí se escucha (a diferencia de «solo si la nombras»): si es tu voz, la corta; su propia
    voz, que se cuela por los altavoces, no pasa el filtro.
  - Medido (Ryzen 7 5800X, dos hilos): unos 75 ms por frase de 3 s; con un hilo, 35 ms por segundo de audio.
  - Umbral (`MATCH` 0,40), con `scripts/herramientas/calibrar_voz.py` (6 voces de Piper hacen de personas):
    - Frases normales: la misma voz da 0,72–0,95 (mediana 0,89) y otra como mucho 0,30.
    - Frases cortas, de menos de 0,8 s de audio: la misma voz da 0,39–0,7 y otra como mucho 0,24.
    - Las voces sintéticas son más limpias y más distintas que las reales. Se eligió un umbral bajo porque que no te
      conteste molesta más que alguna frase de la tele.
  - `tests/test_tu_voz.py` usa huellas de mentira: no hace falta el modelo ni el micrófono.

## Dependencias externas
- Voz completa: servidor propio `voz\servidor.py` (F5-TTS, puerto 8210, sin token, solo 127.0.0.1), con su
  entorno `voz\.venv`. Lo arranca y lo para el companion (`companion/voz_proc.py`) según la voz elegida; lee las
  muestras de `voices\` directamente. Ya no se usa el nodo de waifuv3 (puerto 8100): no lo toques ni lo edites,
  es otro proyecto del usuario.
- Cerebro: Gemini por su API compatible con OpenAI, u Ollama local.

- Bienvenida y ajustes guardados: `companion/profile.py` + `state.py` → `data/settings.json` (perfil, proveedor
  y clave, modelo local, voz). Lo guardado manda sobre `.env`. La clave nunca se devuelve a la interfaz ni se
  imprime en las pruebas (ni siquiera sus últimos caracteres). `_prueba.Servidor()` arranca con la bienvenida
  hecha; `Servidor(nuevo=True)` la deja pendiente.
  Auditoría (16 nov 2026, 0.7.0): `state.save` escribe en un temporal y lo cambia de una vez (con copia
  `settings.json.bak`, que `load` usa si el bueno está roto). Las claves (`cloud.key`, `ear.groq_key`) van cifradas
  con `companion/secret.py`: DPAPI en Windows (`dpapi:…`), Llavero en el Mac (`llavero:<cuenta>`, una entrada por
  carpeta de datos; las pruebas ponen `COMPANION_KEYCHAIN=0`). Para leer la clave en un script, `secret.reveal`
  sobre el json, nunca el json a mano. `state.protect_keys` cifra al arrancar las guardadas en claro.
  `TIMEZONE` vacío (o el `America/Lima` que copiaba el instalador) = la hora del sistema.
  Aviso de versión nueva: `companion/update.py` (`GET /api/update`, Releases de GitHub cada 12 h, solo etiquetas
  vX.Y.Z con el instalador de ese sistema; `UPDATE_CHECK=0` lo apaga, y las pruebas rápidas lo apagan).
  Textos en el Mac: `web/js/platform.js` adapta «esta PC», «tarjeta gráfica», «memoria de vídeo»… al Mac en toda
  la página (también lo que se escribe después); un texto nuevo de la interfaz no necesita nada más.
  Nube lenta (como en iOS): si un modelo tarda más de 8 s en dar el primer texto dos turnos seguidos, se empieza
  por el siguiente del relevo 30 min (`llm._note_wait`, `_by_speed`). En el Mac, un turno local es lento si cae por
  debajo del 45 % de lo mejor que ha ido ese modelo (`llm.slow_limit`); en la PC sigue `SLOW_TPS`.
  `abrir_carpeta` rechaza rutas de red (`\\servidor`, `//`, `smb://`, unidades de red) ANTES de comprobar si
  existen: comprobarlo ya conectaba con el servidor y Windows le daba una huella de la contraseña.
- El personaje se llama como la voz elegida (`profile.character`): `personas/mika.json` es la ficha común y su
  `name` solo sirve para el archivo del modelo por defecto. Voces y personajes no llevan etiquetas de género en
  la interfaz (decisión del usuario, 12 nov 2026); `speaks` en `voices.json` solo decide cómo habla de sí.
  Nunca llames a `POST /api/setup/reset` contra el servidor real: con `data` borra todo lo del usuario.
- Cambio de personalidad (17 nov 2026, «se queda pegada»): la interfaz enseña `#personality-busy` («Ajustando…»)
  y bloquea la sección mientras dura (`adjusting` en personality.js, 30 s como mucho); el servidor, con el cerebro
  local y la sesión libre, hace que Ollama lea ya el prompt nuevo (`Session.prime` → `llm.prime_local`, un token,
  mismo `num_ctx`; `_personality_ready` espera 20 s como mucho). Pruebas: `tests/test_personalidad.py` (Reajuste).
- Prompt «más persona» (17 nov 2026, petición del usuario): `personality_block` lleva opiniones (`opinions`) y
  reacciones (`reactions`) de la personalidad, «Antes de responder, lee el mensaje» (tono, intención, confianza) y
  «Tienes criterio» (permiso para discrepar, nunca condescendiente); «Cómo hablas» prohíbe frases de plantilla, la
  pregunta forzada al final y abusar de las muletillas; «Memoria viva» con ejemplos. Medido con gemma4 E4B contra el
  prompt anterior (casos fijos: tierra plana, día fatal, piropo, prisa, hambre, dejar el trabajo).
- Personalidades (16 nov 2026, Ajustes › Personalidad): `companion/personality.py` + `personas/personalidades.json`;
  `personality.apply` pone sobre la ficha rasgos, estilo, gustos y ejemplos (nunca nombre, edad, voz, límites ni
  +18) y `prompt.personality_block` los lleva al prompt de sistema (fijo mientras no se cambie). Las propias (`c_…`)
  en `settings.json`; personalizar una incluida la copia. Textos de la interfaz sin género (emociones como
  sustantivos: `EMOTION_NAMES` en `web/js/personality.js`). Ánimo entre turnos: `companion/mood.py` (va en
  `turn_context`, nunca en el prompt de sistema). Pruebas: `tests/test_personalidad.py`.
- Órdenes dentro de una aplicación (24 nov 2026):
  - Fallo: el filtro nuevo de `actions.guess` contra títulos de ventana pedía el nombre entero, así que «en el
    reproductor…» o «en mi Word» ya no se reconocían. Arreglo: se quita el artículo y basta una palabra de 4 letras o
    más del nombre.
  - Seguir en la misma app: tras `abrir_app`, durante 10 minutos, «pon X», «reproduce X» o «busca X» van a esa app
    (`actions.follow_up`, `Session._recent_app`). Va en los dos caminos, normal y Gemini Live. Así el modelo pequeño no
    elige Apple Music por copiar el ejemplo del prompt.
  - `prueba_control.py` y `prueba_acciones.py` pasan con gemma4:e4b-it-qat. `_prueba.Servidor` cierra antes la base
    de prueba si la prueba importó `companion.store`.
- Kokoro (24 nov 2026):
  - `kokoro-onnx==0.6.1` en `requirements.txt` y en los dos locks. Trae espeakng-loader, phonemizer, joblib,
    cloudpickle y dlinfo; el resto de versiones no cambió. Los locks se resolvieron con el lock anterior como
    restricción, sin `fijar_versiones.ps1`, porque `.venv` en esta PC es el de ComfyUI.
  - Archivos del Release `model-files-v1.0` con su SHA-256 en `tts_kokoro.FILES`. Una descarga que no coincide se
    borra y no se usa (`tests/test_kokoro.py`).
  - Medido en un entorno aparte: ef_dora y em_alex hablan español en la CPU, 2,9 s de audio en 0,6 s ya cargado.
  - `models/kokoro/` está en `.gitignore`.
- MCP: un servidor nuevo NO es de solo lectura (con tarjeta siempre) y `readOnlyHint` no cuenta. Lo que devuelve
  una herramienta no va al registro.
  - Home Assistant (5 dic 2026): `mcp_client._valid_local_url` admite también tu red de casa (`_home_host`: IP
    privada IPv4 o ULA IPv6, o un nombre `*.local`; no 169.254.x, ni 0.0.0.0, ni nombres de internet como
    `192.168.1.50.nip.io`, ni usuario:clave en la dirección) y sigue sin redirecciones ni proxies, y nunca con el
    puerto del propio companion ni el de la voz. Cada servidor puede llevar una clave: va en `mcp_tokens`
    ({id: token}), cifrada con la entrada comodín `("mcp_tokens", "*")` de `secret.KEYS` (`secret.fields` la expande;
    también la usa `diagnostics._secrets`), sale como `Authorization: Bearer …` (también en el saludo) y a la interfaz
    solo llega `has_token`. Quitar el servidor borra su clave. Un servidor de la red nunca es de solo lectura
    (`config()` lo fuerza: `lan`), así que `Session._ask` siempre saca la tarjeta. 401/403 dicen si falta la clave o
    está mal. Home Assistant usa `/api/mcp` (Streamable HTTP).
- Modo En Casa (27 nov 2026, `companion/pairing.py` y `server._client_kind`):
  - El fallo: `_paired_request_ok` daba por local cualquier petición con `Host: localhost`. Con `HOST=0.0.0.0` (lo
    que hacía falta para usarlo), un equipo de la red exportaba los recuerdos, cambiaba ajustes y leía el token.
  - Ahora es local solo si la dirección de quien llama es de esta PC (`pairing.is_loopback`) y el Host es uno de
    `LOCAL_HOSTS`. Desde la red hace falta En Casa encendido, una IP privada o de Tailscale, el Host igual a una IP
    de la PC (`pairing.lan_hosts`) y el token.
  - Escucha: `pairing.start_lan` abre un segundo `uvicorn.Server` en el mismo bucle, con sockets propios en cada IP
    privada y el mismo puerto (`SO_EXCLUSIVEADDRUSE` en Windows). Va sin lifespan, sin cabeceras de proxy, sin
    registro de accesos (las direcciones llevan el token) y sin tocar las señales del principal (`capture_signals`).
    Si uvicorn sale con `sys.exit`, se captura. `server._lan_sync` lo abre al arrancar y lo sigue al interruptor. Con
    `HOST=0.0.0.0` no se abre (`WIDE`).
  - Teléfono emparejado (`kind == "paired"`): solo GET, sin `PAIRED_BLOCKED` (mochila, emparejamiento, MCP,
    actualización, partidas, memoria por significado, «Solo si la nombras», tu voz, historial e informe). Su WebSocket crea `Session(remote=True)`: `actions_on()` da False, así que no hay acciones,
    control de ventanas ni MCP, y el prompt no las ofrece.
  - Apagar o renovar: `stop_lan` y `_drop_paired` cierran los WebSocket de los teléfonos. El `?pair=` de una página se
    cambia por la cookie con una redirección 303.
  - `https` (27 nov 2026): el navegador del teléfono no da micrófono fuera de un contexto seguro.
    - `pairing.tls_cert` hace un certificado propio, sin depender de otro programa:
      - clave EC P-256, SHA-256 y 397 días (el máximo de Safari);
      - SAN con las IP de la PC, `CA:FALSE` y EKU `serverAuth`.
    - Se guarda en `data\en_casa` y se reutiliza mientras cubra las IP y le quede más de un mes. La huella SHA-256 va a
      Ajustes, para compararla con el aviso del teléfono.
    - Lo usa la escucha en la red (`ssl_certfile`/`ssl_keyfile`). El principal sigue por http en 127.0.0.1. La cookie
      va con `Secure` por https.
    - Paquetes nuevos: `cryptography==50.0.2`, `cffi==2.1.1` y `pycparser==3.12`, en `requirements.txt` y en los dos
      locks.
      - Resueltos con el lock anterior como restricción. Para el Mac, hay que quitar las líneas `nvidia` de
        `requirements.txt` y poner `MACOSX_DEPLOYMENT_TARGET=14.0`: si no, uv busca macOS 13 y onnxruntime no tiene
        rueda.
      - El resto de versiones no cambió.
    - Sin `cryptography` (instalaciones viejas) va por http y Ajustes lo dice.
  - Código QR (28 nov 2026, el usuario: «ahora es difícil sincronizarlo»):
    - `companion/qr.py` es un codificador propio, sin dependencias: modo byte, nivel M, versión mínima, Reed-Solomon y
      máscara con menos penalización. Su salida es un SVG con fondo blanco y margen de 4 módulos.
    - `GET /api/pairing/qr.svg?i=N` devuelve el código del enlace N de `pair_urls`. Solo para esta PC (`_is_local`); a
      un teléfono emparejado lo cierra `PAIRED_BLOCKED`. Sin escucha da 404, y va con `no-store`.
    - En la interfaz, `showPairingQr` (en `extras.js`): con varias IP sale «Red» para elegir. Al renovar el enlace o
      cambiar la IP, `v` cambia y se pide el código otra vez.
    - Huella en el enlace (28 nov 2026, para abrir En Casa dentro de la app del teléfono):
      - Con https, `pair_urls` termina en `#fp=` y el SHA-256 del certificado (DER, 64 cifras hexadecimales en
        mayúsculas, sin `:`). Es la misma huella que enseña Ajustes.
      - Va en el fragmento: el navegador no lo manda al servidor y la interfaz no lo usa. La app lo compara con el
        certificado que recibe y, si coincide, conecta sin el aviso de «no es de confianza».
      - El código pasa de la versión 5 a la 8 (49 módulos), así que se enseña a 200 px. El enlace visible no lleva la
        huella, pero «Copiar enlace» sí.
    - Pruebas: `tests/test_qr.py` tiene tres capas.
      - Valores de la norma: Reed-Solomon de «HELLO WORLD» 1-M, bits de formato L/M/Q/H con máscara 0, versión 7 y
        40, alineación y capacidades.
      - Lectura de vuelta (`read_back`), con las 8 máscaras.
      - `zbarimg`, que solo existe en la CI de Linux (`ci.yml` instala `zbar-tools`); en Windows esa prueba se salta.
    - Para verlo en la interfaz sin escuchar en la red: un servidor aislado con `pairing.local_ips` cambiado a
      127.0.0.2 (y 127.0.0.3 para el selector). Probado así en el panel del navegador.
  - Cambio de IP (28 nov 2026; antes había que apagarlo y encenderlo): `server._housekeeping` llama cada minuto a
    `pairing.follow_ips`.
    - Si las IP de la PC ya no son las de `_lan["wanted"]` (las que se intentaron al abrir), cierra la escucha y la
      vuelve a abrir en las de ahora. Si la red se cae, se queda cerrada hasta que vuelve.
    - Si no está abierta (arrancó sin red, puerto ocupado, se cerró sola) y hay IP, reintenta como mucho cada
      `RETRY_LAN` (5 min), para no llenar el registro.
    - El certificado se rehace si no cubre la IP nueva, así que el teléfono vuelve a avisar.
  - Pruebas: `tests/test_en_casa.py` (`SigueLaIP` con `local_ips` simulado). La escucha se prueba en 127.0.0.1; en una
    IP de la red saltaría el aviso del cortafuegos.
- Cliente MCP (27 nov 2026, `companion/mcp_client.py`):
  - El fallo: mandaba `tools/list` sin `initialize`, sin `Accept: application/json, text/event-stream` y sin leer
    SSE, y los servidores de los SDK oficiales lo rechazaban (406 o 400). Además, fuera de En vivo `_mcp_tools` nunca
    se llenaba, y en En vivo el prompt no tenía la lista.
  - Ahora sigue la especificación 2025-06-18:
    - `initialize` y `notifications/initialized`, con `Mcp-Session-Id` y `MCP-Protocol-Version` en lo siguiente;
    - respuestas JSON o SSE (hasta el `id` pedido, como mucho 1 MB);
    - si la sesión se pierde (404, o 400 con sesión), un solo saludo nuevo;
    - sin proxies ni redirecciones;
    - nunca el puerto del companion ni el de la voz.
  - `Session.load_mcp` las carga al abrir la ventana y `POST /api/mcp` las refresca. `prompt.mcp_block` las pone con
    sus argumentos (de `inputSchema`) en los dos modos.
  - Pruebas: `tests/test_mcp.py`, con un servidor falso que exige lo mismo que el SDK.
  - Probado además contra el SDK oficial (paquete `mcp` 2.3.0 en un entorno aparte, `MCPServer` con
    `streamable-http`): con sesión y SSE, con sesión y JSON, y sin sesión. Herramientas con sus argumentos, llamadas,
    error de una herramienta que no existe y sesión nueva tras reiniciar el servidor: todo bien. El cliente de la
    0.11.0, contra el mismo servidor, recibía `400 Bad Request: Missing session ID` y ninguna herramienta.
- Actualizador (27 nov 2026, `update.download_and_verify`):
  - Si no hay `SHA256SUMS.txt`, o no trae la línea de ese instalador, no se descarga ni se abre. Antes se abría sin
    comprobar.
  - La suma viene del mismo Release, así que solo detecta descargas rotas. Contra un Release manipulado haría falta
    firmar el `.exe` (Authenticode) y notarizar el `.dmg`, que hoy lleva una firma ad hoc.
  - Pruebas: `tests/test_actualizacion.py`.
- Mochila (28 nov 2026; `pairing.import_backpack`, `movil/core/api.js`, `rust-live/src/server.rs` y
  `web/js/extras.js`):
  - Fallos que había:
    - La PC marcaba el archivo con `format` y el teléfono y Companion Live con `schema`, así que ninguna aceptaba la
      mochila de otra edición. Además, la PC solo leía `fact` y las otras escribían `content`.
    - Importar cambiaba sin preguntar el perfil (también el año de nacimiento, que decide el +18) y la personalidad
      elegida. En la PC, además, cada personalidad propia importada quedaba elegida (`save_custom`).
    - Los perfiles de personaje: la PC podía dejar fuera los de aquí al pasar de 24, y el teléfono los sustituía todos.
    - En el teléfono y en Companion Live, un `merge: false` en el archivo vaciaba los recuerdos.
    - Companion Live exportaba siempre la lista de personalidades vacía (leía una clave que no existe).
  - Ahora, en las tres:
    - aceptan las dos marcas y los dos nombres del recuerdo, y exportan las dos marcas y `fact`;
    - nunca borran ni sustituyen nada;
    - las personalidades propias se añaden si no hay una con el mismo contenido, sin cambiar la elegida (`activate`), y
      `mapping` traduce sus id para la elegida y para los perfiles de personaje;
    - el perfil y la elegida solo cambian con `use_profile` / `use_personality` en el cuerpo de la petición.
  - La interfaz abre un `<dialog>` propio (`askImport`; el `confirm()` no sale en el WKWebView del iPhone) con lo que
    trae y dos casillas sin marcar. Lo que no se marca ni se manda, así que una edición de la 0.11.1, que aplicaba
    todo lo que llegaba, tampoco lo cambia. También quita `merge`.
  - Companion Live: `clean_profile` (las mismas reglas que la PC) en la mochila y en `/api/setup`. La bienvenida manda
    el año como texto y antes no se guardaba.
  - Pruebas: `tests/test_mochila.py`, `movil/core/pruebas.mjs` y las de `rust-live` (`store.rs`, `server.rs`).
    Probada en el panel del navegador contra el servidor aislado.
- Copias de seguridad (28 nov 2026, `store.backup`):
  - Antes la única copia era la de deshacer la limpieza de recuerdos, dentro del mismo `companion.db`.
  - Ahora `server._housekeeping` (cada minuto) copia la base en `data\copias\companion-AAAAMMDD-HHMMSS.db` si la última
    tiene más de 20 h, y se quedan las 7 últimas.
  - Usa la API de copia de SQLite desde una conexión aparte (sale coherente con la base en uso y sin el `_lock`). Se
    escribe a un `.tmp` y se renombra al final. Si falla, se reintenta a la hora.
  - `forget_all` («Olvidar todo», y también restablecer) borra las copias.
  - Pruebas: `tests/test_copias.py`.
  - Companion Live (7 dic 2026): `MemoryStore::backup` copia `live_memory.json` en
    `data\copias\live_memory-AAAAMMDD-HHMMSS.json` al arrancar y tras cada mensaje si toca (20 h, 7 copias);
    `forget_all` las borra. Pruebas en `rust-live/src/store.rs`.
- Historial en el teléfono y en Companion Live (7 dic 2026): mismas respuestas que `/api/history` y
  `/api/history/{id}` de la PC, sin FTS5 (buscan en memoria: términos de `search_terms`, por el principio de palabra y
  sin tildes). El teléfono guarda ~600 mensajes y Companion Live 400: el historial llega hasta ahí. Los mensajes de
  Companion Live llevan `id` desde ahora (los guardados antes reciben uno al abrir).
- Teléfono, 7 dic 2026: «Pensamientos en pantalla» (`tags.js` `takeThought`, `Session._think`, uno cada 40 s, apagado
  por defecto) y los proveedores de pago de `profile.PRESETS` (`llm.cloudBody`). La app nativa solo manda la clave
  a sus dominios fijos o al host de `cloud.base` guardado, así que los nuevos no necesitan cambios nativos.
  `tests/test_movil.py` corre `movil/core/pruebas.mjs` y exige que cada id que nombra `movil/core` exista en
  `web/index.html` (o lo cree el teléfono).
- Dependencias y vulnerabilidades (28 nov 2026):
  - `scripts/herramientas/revisar_dependencias.py` consulta OSV con los cinco locks. La CI lo pasa cada lunes
    (`dependencias.yml`).
  - Lo aceptado, con su motivo, va en `dependencias_aceptadas.txt`: por id, o «paquete==versión», que vuelve a salir
    al cambiar la versión.
  - Voz: `setuptools` 78.1.0 → 81.0.0 en los dos locks y en `voz\.venv`. PyTorch 2.12.1 pide `<82`, y la voz no lo
    carga (comprobado con `sys.modules` tras importar `servidor`).
  - Pillow 13 no se puede: F5-TTS 1.1.22 fija `gradio==6.31.0` (`pillow<13`). filelock 4 tampoco: `cached-path`
    pide `<4` en todas sus versiones. Forzarlas rompería `uv pip install -r` en el instalador.
  - Companion Live: `cookie` 0.18.2 → 0.18.3. glib, rand, chrono, fxhash y proc-macro-error son avisos informativos
    de RustSec.
- Ideas de Animama (23 nov 2026; su código es AGPL: solo se tomaron ideas, nada de código):
  - Cara de reposo: `reply_end` lleva `mood` (`Session._rest`, la emoción más cercana al ánimo de `mood.py`).
    `main.js` vuelve a ella a los 7 s de callarse, en lugar de a neutral.
  - Reacciones: `REACTIONS` en `web/js/main.js`. Cuando llega una emoción nueva sin gesto del modelo, un gesto
    pequeño al azar con probabilidad 0,45, sin repetir el anterior y como mucho uno cada 25 s.
  - Orden de recuerdos: `Session._tidy` (prompt `TIDY`). Corre en un rato de calma cuando hay 30 datos o más y 10
    nuevos desde la última vez. `tidy_facts` descarta la lista si es más larga, si queda por debajo del 40 % o si
    lleva datos privados. `store.replace_memories` guarda una sola copia en `memory_backups`;
    `POST /api/memory/undo` la restaura y conserva lo recordado después. «Olvidar todo» también borra esa copia.
    Pruebas: `tests/test_memoria.py`.
  - No se trajo: detectar el fin de turno por la voz (Smart Turn de Pipecat), porque hay que descargar su modelo,
    ni el editor de gestos, ni el conversor de VRChat.
- Recursos: `profile.resources` reparte la memoria de vídeo (escritorio 2 GB + oído 1,1 GB + voz) y recomienda
  voz y modelo local; `profile.LOCAL_MODELS` es el catálogo (12B, E4B, E2B, Qwen 3 1.7B, Gemma 3 1B; los dos
  últimos no ven imágenes; `TOP_RECOMMENDED` es el mayor que se llega a recomendar). El modelo local que elige el usuario es el que se carga (`llm.choose_local`): no lo cambies
  por otro «que quepa» sin avisar; solo `_too_slow` baja de modelo, y lo dice. Prueba: `scripts\pruebas\prueba_recursos.py`.
- Dos motores de voz (`settings.voice_engine`): `completa` = `voz\servidor.py` · `ligera` = Piper en el procesador
  (`companion/tts_light.py`, modelos en `models\piper`, sin memoria de vídeo). Una voz nueva en `voices.json`
  necesita también su `light`.
  Cambio automático (15 nov 2026, `voice_auto`, encendido por defecto): `settings.voice_engine` es el motor que
  suena; el elegido es `profile.voice_engine()`. `profile.engine_now` pasa a la ligera si la completa no cabe junto
  al modelo local (cuenta por el total de la tarjeta), y `llm._free_voice` lo hace antes de bajar de modelo cuando
  el local va lento por memoria (`profile._squeezed`; se borra al cambiar de cerebro o de modelo). El instalador
  pone las dos voces desde 4 GB (`profile.measured_others`: lo que ocupan los demás programas se MIDE con
  nvidia-smi, restando lo nuestro; la estimación fija de 2 GB hacía que en la laptop de 4 GB del usuario, una RTX
  3050, la completa nunca pareciera caber, 15 nov 2026). Salida de audio y volumen: `audio.js` (`setSinkId`; `companion.output` y
  `companion.volume` en localStorage; Electron permite `speaker-selection`).
- Ajustes › Cerebro y voz (21 nov 2026, «más fácil de usar»): un solo selector de modo (`#modes`: live, hybrid,
  cloud, local; `currentMode`/`chooseMode`/`drawModes` en main.js) y debajo solo los ajustes de ese modo
  (`[data-modes]`). Sustituye al modo rápido, los interruptores «en vivo» y «solo nube» y «Dónde piensa» (siguen en
  el DOM escondidos). Sin clave, el modo queda «pendiente» (`modePending`) hasta guardarla («Guardar y activar»).
  En vivo, Dispositivos › Oído se ve bloqueado con el motivo; con las acciones apagadas, sus otros dos interruptores.
  Con otro proveedor elegido en la lista sin guardar, la tarjeta «En vivo» también queda pendiente. `public_cloud`
  ya no da `key_hint` (enseñaba los 4 últimos caracteres de la clave): la interfaz dice «clave guardada».
- Icono (21 nov 2026): `scripts\instalacion\crear_icono.py` dibuja la esfera con ojos, sin estrella y algo más grande (`STYLE`, elegido
  por el usuario tras varias pruebas), sobre un cuadrado redondeado (cada tamaño
  aparte; en 16-24 px sin brillo) → `desktop\icono.ico` (accesos, instalador, ventanas WPF),
  `desktop\icono.png` (1024 px: .icns del Mac) y `web\`/`docs\icono.png` (pestaña). Las ventanas de Electron llevan
  `icon: ICON` y `app.setAppUserModelId('Companion.Desktop')`; `instalar.ps1` pone el mismo id en el acceso
  «Companion» (`Fijar-IdApp`), así la barra de tareas los agrupa y anclar la ventana ancla el companion, no Electron.
- Ajustes (15 nov 2026): secciones `<details name="ajustes">` (una abierta a la vez) con resumen en la cabecera
  (`sum-…`) y una «i» por opción (`.info[data-tip]` abre su `.tip`; dentro de un interruptor no lo cambia). El
  botón de flotar está en la barra de abajo, junto a compartir pantalla.
- Acciones en la PC (`companion/actions.py`, decisión del usuario del 13 nov 2026): el modelo solo las PIDE con
  `[accion: nombre | dato]`; se ejecutan tras «Permitir» en la tarjeta, un «sí» del usuario o «permitir siempre».
  Catálogo cerrado y de poco riesgo: no añadas borrar, enviar, comprar, cambiar ajustes ni comandos libres sin
  que el usuario lo pida. Solo cuentan las de turnos con mensaje del usuario (nunca de la mirada en vivo, el
  saludo o un resultado). `actions.guess` reconoce órdenes claras del usuario. Prueba: `scripts\pruebas\prueba_acciones.py`
  con `COMPANION_ACTIONS_DRY=1` (no abre nada). Nunca pruebes acciones reales en la PC del usuario sin pedírselo.
- Autorización (decisión del usuario, 13 nov 2026): su orden basta, sin tarjeta (`actions.config()["ask"]`
  apagado por defecto). Se mantienen: confirmar pasos delicados que la orden no pedía (`control.task_allows`) y
  tarjeta si la acción la eligió el modelo con pantalla o cámara compartidas. No quites esos dos frenos.
  Excepciones del usuario (16 nov 2026): «controlar» también admite «permitir siempre», y «Acceso total»
  (`actions.config()["full"]`, opcional, apagado por defecto) quita todas las tarjetas, también la segunda. Aun con
  acceso total se mantienen el catálogo cerrado, que solo cuenten turnos con mensaje suyo y la confirmación de pasos
  delicados (`task_allows`).
- Toques, miradas y mano de puntero (16 nov 2026): `avatar.react(zone)` por partes del cuerpo (`zoneAt`, con los
  huesos proyectados; en la ventana normal `pickAt` lee el píxel en el siguiente cuadro) y sube de tono al repetir
  (nivel 1-3, `setTemper` con la personalidad). `_watchView` detecta cara/pecho/piernas de cerca, desde abajo, por
  la espalda y giros. Ambos pueden mandar `touch`/`look` (solo un tipo fijo, nunca texto) y `Session._poke` lo
  comenta con `prompt.POKE` como mucho cada `POKE_GAP` (60 s con la nube). Flotando, cada paso de «controlar» con
  punto lleva la punta del índice derecho (`anchors().hand`) a él con postura según su altura (`pointerWork`:
  stand/crouch/kneel/reach). Chat flotante: `#text-form` como cápsula. Pruebas: `tests/test_toques.py` y
  `scripts/pruebas/prueba_mascota.py` (7b, 9b).
- Usar ventanas (`companion/control.py` las piezas, `companion/control_task.py` el bucle de pasos; acción
  `controlar`): EN SEGUNDO PLANO (decisión del usuario, 13 nov:
  puede estar jugando). Cada paso escala por `attempt`: accesibilidad → mensajes a la ventana (PostMessage) →
  teclado y ratón reales solo si el usuario no los usa (`real_input`: 4 s sin tocar nada, nada a pantalla
  completa). Nunca traigas la ventana al frente al empezar. La captura es PrintWindow (la propia ventana, nunca
  la pantalla con el juego). Windows ignora SetForegroundWindow desde segundo plano: `bring_front` lo resuelve y
  lo comprueba. Solo con E4B, modelos mayores o la nube (`llm.can_control`).
  `scripts\pruebas\prueba_control_real.py --si` usa el teclado y ratón reales: solo cuando el usuario lo pida.
  Pruébalo SOLO con `scripts\pruebas\prueba_control.py`: ventana propia fuera de pantalla, `COMPANION_CONTROL_ONLY`
  (solo esa ventana) y `COMPANION_CONTROL_NO_INPUT=1` (sin teclado ni ratón reales; una vez se probó sin él y
  trajo la ventana al frente, quitándole el foco al usuario). Gemma 4 E4B cae en el texto trampa de la ventana:
  la confirmación de pasos delicados es la red de seguridad, no la quites.
- Voz fiel al subtítulo (13 nov 2026): `Session._say_checked` genera la frase entera, la escucha con Whisper
  (`voicecheck`, compara por cómo suena: «Danny»=«Dani», «cinco»=«5») y la repite si falta una palabra.
  `voz\servidor.py`: NFE 32, ritmo 0,9, duración mínima para frases cortas. Para medir cambios de voz usa un
  servidor aparte en el puerto 8211 (`TTS_URL`), nunca el 8210 del usuario.
- Pronunciación (13 nov 2026): `pronounce.for_voice` reescribe solo el texto de la voz (inglés → escrito a la
  española según `voices\pronunciacion.json`; «qu»+e/i → «k»). Whisper no sirve para juzgar si algo suena a
  inglés (corrige hacia la marca): `calibrar_pronunciacion.py` solo comprueba que se entienda. Una vocal con
  tilde al principio («Ápel») hace que F5 se la coma: mejor sin tilde («Apel»).
- Voces nuevas a partir de grabaciones: `scripts\herramientas\importar_voces.py <carpeta>` y luego `scripts\herramientas\grabar_muestras.py`.
- Voces propias del usuario (14 nov 2026): Ajustes › Voz › «Añadir una voz propia» → `POST /api/voices/custom`
  (`companion/voice_import.py`, mismas piezas que `importar_voces.py`). Viven en `data\voces` (ids `p_…`, fuera de
  git: no las subas) y `voz\servidor.py` las busca allí (`VOICES_CUSTOM_DIR`, que pasa `voz_proc`). Su voz ligera
  sale del tono (`LIGHT_BASES`, medido). La transcripción usa el Whisper del oído con su candado.
- El nodo de voz se queda con memoria de vídeo por cada voz que llega a usar (medido el 12 nov 2026: de ~5 a
  9,5 GB tras probar 15 voces) y no la suelta hasta reiniciarse; con la tarjeta llena, cada frase pasa de 1 s a
  14 s. Por eso: las muestras ▶ son archivos pregrabados (`voices\previews`, sin pasar por el nodo), al nodo solo
  se copia la voz elegida (`profile.install_voice`) y las muestras de referencia duran unos 8 s. No pruebes
  muchas voces contra el nodo mientras el usuario conversa. Las frases de una sola cláusula muy corta
  («Hola,») el nodo las dice mal: evítalas en textos fijos.
- Voces: catálogo en `voices.json`; muestras en `voices\` (`<voz>_es.wav` + `.json` con `ref_text`), que el
  servidor de voz lee en cada petición. Origen y licencias en `voices\CREDITOS.md`.
- Personajes incluidos: `models.BUILTIN` (avatar1, avatar2, avatar3 = la esfera). La esfera no es un VRM:
  `web/js/orb.js`; una emoción o gesto nuevo hay que añadirlo también ahí.
- Arranque y cierre (15 nov 2026, `companion/lifecycle.py`): `iniciar.ps1` arranca el servidor y abre Electron SIN
  esperar (`COMPANION_SERVER_PID`); `desktop\main.js` enseña `cargando.html` hasta que responde y registra su pid
  (`POST /api/owner`: si muere, el servidor se apaga solo). La interfaz enseña `web/js/loading.js` con
  `GET /api/loading` al abrir y cuando cambia el oído, la voz o el cerebro. `detener.ps1` hace `POST /api/shutdown`,
  luego cierra el árbol (solo procesos de esta carpeta con «-m companion» o «servidor:app») y Ollama si está en
  `data\ollama.pid`. El apagado solo descarga los modelos que cargó ESE proceso (`llm._ours`): uno de prueba no
  debe tocar el Ollama del usuario. Pruebas: `scripts\pruebas\prueba_carga.py`, que usa `detener.ps1 -PuertoPrueba 8201
  -SoloServidor`. PowerShell no distingue mayúsculas: un parámetro nunca puede llamarse como una variable del
  script (con `-Puerto` y `$puerto`, la prueba apagó el companion real del usuario, 15 nov 2026).
- Solo nube (15 nov 2026, `profile.cloud_only`, Ajustes › Cerebro): cerebro, oído (`ear.engine` «nube»,
  `stt_cloud.py`: Groq con `ear.groq_key` y luego Gemini `EAR_GEMINI_MODELS` con la clave del cerebro; si fallan,
  `Transcriber.local_model()` en CPU) y voz (motor «nube», `tts_cloud.py` con edge-tts; sin red cae a la ligera). Al
  encenderlo guarda `before_cloud_only` y al apagarlo lo devuelve; elegir algo local lo apaga (`profile.apply`).
  Quita el respaldo local del cerebro (`settings.local_fallback`). La clave de Groq nunca se devuelve a la interfaz.
  `scripts\pruebas\prueba_nube.py` mide RAM, procesador y vídeo (`--turnos 0` no gasta cuota). La clave de Groq no se ha
  probado de verdad (no había una): solo con peticiones simuladas en `tests\test_nube.py`.
- Gemini Live (0.9.0, `companion/gemini_live.py`, `profile.gemini_live`, Ajustes › Cerebro y voz): WebSocket directo
  (micrófono 16 kHz, imágenes, voz 24 kHz) y acciones por la herramienta `ejecutar_accion`. Frenos (21 nov 2026):
  la herramienta solo vale en turnos que empezó el usuario (`_live_user`; saludo, mirada, toques y temporizadores la
  rechazan) y, como Gemini recibe el micrófono y el sonido de la pantalla por el mismo canal, si la pantalla sonó en
  los últimos 4 s (`_live_screen_heard` → `_live_mixed`) un «sí» oído no aprueba tarjetas y toda acción va con tarjeta
  (`_ask(card=True)`, también con acceso total). Prueba real: `scripts\pruebas\prueba_gemini_live.py` (datos aislados; córrela con
  `COMPANION_ACTIONS_DRY=1`: Gemini llegó a pedir abrir una app de verdad).
  Varios proveedores en vivo (21 nov 2026): `companion/realtime.py` (`LIVE_PROVIDERS`: gemini, openai, xai, qwen,
  custom; `RealtimeClient` habla el protocolo de OpenAI Realtime, «ga» u «beta», con la misma interfaz que
  `GeminiLiveClient`). `settings.live` {provider, key (cifrada, `secret.KEYS`), model, voice, url};
  `profile.live`/`live_ready`/`public_live`; Gemini usa la clave del cerebro si no hay una propia. Solo Gemini está
  probado con clave real. En vivo `ear_engine()` es «nube» y `engine_now()` no da la completa: ni Whisper ni F5
  (`lifecycle.loading` enseña solo «La conversación en vivo»).
  Personalidad y emociones en vivo: herramienta `expresar` (NON_BLOCKING + respuesta SILENT en Gemini: no frena la
  voz; llega a los 3-4 s, ya hablando) → `express` a la interfaz; antes, `guess_emotion` sobre el texto que llega.
  `live_recap` repite la personalidad al final del prompt y `_live_context` mete la hora y el ánimo en el prompt al
  conectar: mandarlos como mensaje aparte (turnComplete false) hacía responder de más y desfasaba un turno.
  `mood.feel` al acabar cada respuesta. Gemini 3.1 Flash Live rechaza `enableAffectiveDialog` (1007).
  Cerebro en la nube: `PRESETS` con Anthropic, xAI, DeepSeek, Qwen, Cerebras y Together (sin probar con clave real;
  `tests/test_presets_nube.py` comprueba la petición de cada uno). `llm.cloud_body` no manda `temperature` ni `top_p`
  a api.anthropic.com (los modelos actuales dan 400 con ellos) y un 429 respeta `Retry-After` (7 dic 2026). Ollama propios:
  `llm.local_info` (fuera los de embeddings; los «-cloud» no piden vídeo).
- Memoria: `store.py` (messages, memories, summaries con modo WAL, `RLock` e índice SQLite FTS5 `memories_fts` /
  `summaries_fts`, recuerdos fijados `pinned` y filtro `_PRIVATE` contra contraseñas, claves API y tarjetas); los
  resúmenes los hace `Session._summarize` en ratos de calma.
  - Historial de conversaciones (5 dic 2026): `messages_fts` (FTS5, `remove_diacritics 2`) con el texto de cada
    mensaje SIN etiquetas (`store.plain_message` quita `[accion: …]`, que se guarda con la respuesta): así buscar
    «abrir» no encuentra la etiqueta. Por eso no hay triggers de SQLite: lo mantienen `add_message`, `delete_message`
    y `forget_all`, y `_sync_fts` lo rehace entero al arrancar si los recuentos no casan (la primera vez, o tras volver
    a una copia). `store.history` busca con todas las palabras por prefijo (`search_terms` quita los signos, así no
    entra sintaxis de FTS5) de 50 en 50 hacia atrás (`before`), y `history_around` da el contexto de un resultado.
    `GET /api/history` y `/api/history/{id}` (`api_memory.py`) están en `PAIRED_BLOCKED`. La interfaz
    (`web/js/historial.js`) marca lo buscado con la misma regla (sin tildes, al empezar palabra: `marks`).
- Resumen matutino con el tiempo y el calendario (5 dic 2026, `companion/briefing.py`, interfaz en `web/js/resumen.js`):
  - El saludo (`Session._build_greeting`, ya `async`) solo lo arma tras ≥8 h sin hablar. `briefing.notes()` pide el
    tiempo y el calendario a la vez y se queda con lo que llegue en `WAIT_S` (3,5 s; lo que tarda se cancela). Lo
    guarda 30 min (el tiempo) y 15 min (el calendario), con la fecha en la clave. Por esa espera el saludo va en su
    propia tarea (`Session._greet`): `on_message` corre en el mismo bucle que recibe el audio del WebSocket.
  - Ajustes: `POST /api/setup {briefing: {city, ics, remove_ics}}`. La ciudad se busca en la geocodificación de
    Open-Meteo al guardarla (lat/lon a 2 decimales). El enlace se prueba antes de guardarlo (`parse_ics`), así el error
    sale en Ajustes; `webcal://` pasa a `https://` y `http://` solo vale en la red local. El enlace va cifrado
    (`("briefing", "ics")` en `secret.KEYS`, y por eso `diagnostics._secrets` también lo tapa) y a la interfaz solo
    llega `briefing.config()` = `{city: etiqueta, has_calendar}`. Su campo es de contraseña, como las claves: no se ve
    al pegarlo (por si compartes pantalla). La tarjeta (`#briefing-extra`) empieza oculta y solo sale si la
    configuración trae `briefing` y el interruptor está encendido: el teléfono y Companion Live no lo traen y no tienen
    quién guarde la ciudad ni el enlace (antes salía igual, porque el interruptor empieza marcado y el teléfono no manda
    `morning_briefing`). La mochila lleva una lista cerrada de campos: no lo lleva. El registro dice
    «sin tiempo (ConnectError)», nunca el enlace ni los títulos. Comprobado contra Open-Meteo de verdad (geocodificar y
    pronóstico) el 5 dic 2026.
  - Lector de iCal propio, sin dependencias: deshace las líneas dobladas, ignora lo que va dentro de un VALARM (su
    SUMMARY no es el título) y entiende DTSTART/DTEND en UTC, con TZID (las zonas con nombre de Windows cuentan como
    hora local) o flotantes, días enteros (el DTEND no cuenta), RRULE DAILY/WEEKLY/MONTHLY/YEARLY con INTERVAL, BYDAY
    (también `1MO`, `-1FR`), BYMONTHDAY (también negativos), BYMONTH, UNTIL y COUNT, EXDATE, RECURRENCE-ID y
    STATUS:CANCELLED. Las repeticiones se cuentan en la zona del evento (`_shift`: los lunes a las 03:00 UTC son
    domingos en México). Un evento que acaba justo a medianoche no sigue al día siguiente; uno que viene de ayer sale
    como «hasta las HH:MM».
  - Pruebas: `tests/test_resumen_manana.py`, sin red: Open-Meteo y el calendario se simulan con `briefing._get`.
- Mejoras técnicas y nuevos módulos (24 nov 2026):
  - **Seguridad y aislamiento**: filtro de Host propio (`security_and_cache_middleware`, `127.0.0.1` / `localhost`; desde
    el 27 nov 2026 decide por la dirección de quien llama, ver «Modo En Casa» arriba) y token `HttpOnly` de *Modo En
    Casa* en `companion/pairing.py`; claves de
    Gemini enviadas siempre por cabecera `x-goog-api-key` (en Python, `rust-live`, iOS y Android, nunca `?key=` en URL);
    protección anti-ZipSlip en `instalador/Lanzador.cs`; `ShellExecuteW` y DPAPI en `rust-live`; e IPC ReplayKit en iOS
    cifrado con `ChaChaPoly` de 256 bits sobre puerto efímero en App Group Keychain (`ReceptorPantalla.swift` /
    `SampleHandler.swift`). En la web se eliminó todo `innerHTML` con datos dinámicos en favor de construcción DOM segura.
  - **Voz, oído y lip-sync**: tercer motor local `companion/tts_kokoro.py` (`kokoro-onnx` 82M CPU/ONNX, 24 kHz);
    `voz/servidor.py` con `torch.inference_mode()`, fundidos de 10 ms/25 ms y guardián de PID padre + Job Object Win32
    (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`) en `voz_proc.py`; filtro FIR antialiasing de 5 tomas en `web/js/mic-worklet.js`;
    y `web/js/lipsync.js` con buffer circular sin asignaciones y centroides de 24 kHz para sibilantes/fricativas.
  - **Gráficos 3D y animaciones**: `scripts/herramientas/convertir_animaciones.py --empaquetar-bin` genera
    `web/anim/clips.bin` (`CLPB` binario ~3,5× menor que JSON) tras canonicalizar ramas Euler XYZ y desenrollar saltos de
    $\pm 2\pi$; `avatar.js` incorpora luz de contorno (*rim light*), sombra radial de contacto, colisionadores esféricos en
    manos para SpringBones, micro-brisa en pelo, lectura PBO sin fugas de `fenceSync` y compilación asíncrona de shaders.
  - **Nuevas funciones interactivas**: `web/js/music.js` (detector de pulsos musicales sobre audio compartido),
    `web/js/photo.js` (cabina de fotos 2K PNG), `companion/focus.py` (Pomodoro con racha diaria), `companion/games.py`
    (Piedra-papel-tijera 1-2-3, Trivia, 20 preguntas, Veo-veo), `companion/mcp_client.py` (cliente MCP por HTTP local, opt-in, con
    confirmación obligatoria), `web/js/extras.js` (presets, accesorios 3D en `props.js`, diario FTS5 y Mochila
    `companion-backpack-v1`), y `update.py` con descarga verificada contra `SHA256SUMS.txt`.

## Reglas
- Personaje siempre adulto. Los temas +18 solo existen con el LLM local, y ahí van implícitos, sin interruptor
  (`prompt.adult_active`: cerebro local + `adult.enabled` en la ficha + usuario mayor de edad según el año de
  nacimiento de la bienvenida; decisión del usuario del 11 nov 2026).
  Nunca los actives para la nube (tampoco cuando la nube cae al modelo local por cuota) ni quites los límites
  de `ADULT_HARD_LIMITS`.
- Nunca subas ni muestres `.env`, modelos `.vrm` ni `data/`. Excepción (decisión del usuario, 15 nov 2026):
  `models/avatar1.vrm` y `avatar2.vrm` (muestras de VRoid, licencia con redistribución) sí van en git, para que
  el instalador los traiga. `mika.vrm`, `chica.vrm`, `chico.vrm` y `mika_base.vrm` siguen fuera.
- Las poses de `web/js/avatar/` están en convención VRM 1.0; los VRM 0.x se corrigen invirtiendo X y Z al aplicar.
- Etiquetas del LLM: `[emo:…]`, `[gesto:…]`, `[recordar: …]`, `[accion: …]`, `[pensar: …]`. Si añades una emoción o
  gesto, hazlo en `companion/prompt.py` y en `web/js/avatar/emotions.js` o `gestures.js` a la vez (y los efectos de la
  emoción, en `web/js/effects.js`).
  - `[pensar: …]` (5 dic 2026, «Pensamientos en pantalla», `profile.thoughts()`, apagado por defecto): el prompt solo
    lo explica con la opción encendida (`prompt.THOUGHTS` en el bloque de formato; nunca en vivo, donde lo escrito se
    oye) y la mirada en vivo añade `OBSERVE_THOUGHT` («[silencio] [pensar: …]»). `TagStream` lo saca como cualquier
    etiqueta (`thoughts`, `take_thought` da el primero una sola vez) y `Session._think` lo manda como
    `{type: "thought"}` uno cada `THOUGHT_GAP` (40 s). El enseñado se guarda con la respuesta (`… [pensar: …]`, como
    las acciones: si el historial nunca los tiene, un modelo pequeño deja de escribirlos); `store.plain_message` lo
    quita para el historial y su búsqueda. Uno pensado en silencio no se guarda: va a `comments` para no repetirlo.
    La burbuja es `#thought-line` (`web/js/pensamientos.js`, `body.thought-out` la deja ver en el flotante). El
    interruptor (`#thoughts-row`) empieza oculto y sale con la primera configuración que trae `thoughts`: en el teléfono
    y en Companion Live, que no lo tienen, no aparece.
  - `[foto: pose | fondo]` (5 dic 2026, fotos que te manda): solo vale en el turno en que se la pides
    (`play.guess_photo`, que exige que sea para ella: «envíame la foto que te pasé» no cuenta). Ese turno añade
    `prompt.PHOTO` a tu mensaje (nunca al prompt de sistema) con las poses (`PHOTO_POSES` = gestos de la cabina) y los
    fondos (`PHOTO_SCENES` = ambientes de `web/js/photo.js`; la prueba de JS comprueba que coinciden). Si el modelo
    olvida la etiqueta, `Session._photo` elige la pose por la emoción (`PHOTO_BY_EMOTION`) y el fondo por la hora. Se
    manda `{type: "photo", pose, scene, emotion}` y se guarda con la respuesta. `web/js/fotos.js` espera a que acabe de
    hablar (`onPlaybackEnd`, o 1,2 s si no suena nada), hace el gesto, pone la luz del fondo (`setLighting`), captura
    con `capturePng` y la enseña en `#sent-photo` (clicable también en el flotante: `updateHit`). Interrumpirla la
    cancela. La captura espera a que el gesto llegue a su mitad en el reloj del propio personaje (`waitForPose`, tope
    5 s), no en el de la pared: cada cuadro avanza como mucho 0,05 s, así que a pocos cuadros por segundo (jugando, o
    en el panel de navegador oculto) la foto salía antes de la pose.
- Poses del avatar: se revisan con `window.companion.avatar.sheet([...])` (hoja de contactos) en el panel de
  navegador contra el servidor de prueba. Los brazos se escriben para el izquierdo y se reflejan.
- El prompt de sistema no debe llevar nada que cambie por turno (hora, lo que ve): eso va en `turn_context` y en
  las notas de imagen del último mensaje, para que el modelo local reutilice su caché.
- No arranques el servidor con `STT_MODEL` distinto de los instalados (`models\whisper`: large-v3-turbo y small):
  faster-whisper descarga cualquier otro solo de Hugging Face.
- La interfaz se sirve con `Cache-Control: no-cache` y Electron vacía su caché al arrancar. Si una prueba se
  comporta como el código anterior, sospecha primero de JavaScript en caché (pasó el 11 nov 2026).
- Micrófono y cámara reales: `scripts\pruebas\prueba_dispositivos.py` (Electron oculto con `COMPANION_TEST_REAL_MEDIA=1`,
  sin cerebro: nada llega a un modelo). Úsala solo cuando el usuario pida probar su dispositivo físico. La Brio
  deja mudo su micrófono al cerrar el vídeo: no cierres y reabras la cámara sin `audio.heal()`.
- Ollama tiene una sola cola (`-np 1`) y no aborta una petición hasta leer sus imágenes: toda petición en
  segundo plano (la mirada en vivo) tiene que ser ligera. No midas modelos en Ollama mientras el usuario
  conversa en local: le frena los turnos.
