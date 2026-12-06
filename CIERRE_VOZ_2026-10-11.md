# Conversación abierta de KALIX

Uso final del EXE comprobado posteriormente: pregunta reconocida y voz
audible, incluso conviviendo con gestos y centinela. El paquete omitía el
modelo VAD de Whisper; ahora se incluye y ejecuta en el diagnóstico.
El servicio neuronal devolvía HTTP 403; se añadió respaldo local español,
anunciado en HUD/chip y reproducido por el mismo dueño de audio/AEC.
La voz neuronal elegida se conserva para cuando el servicio funcione.
1426 pruebas aprobadas y una omitida. Estado completo:
`PRUEBAS_USO_FINAL_GESTOS_2026-10-11.md`.

Decisión del usuario: mientras KALIX habla, cualquier pregunta o petición
nueva debe cortar la respuesta anterior y sustituirla. No exigir Hey Kalix,
Hey Jarvis ni otra llamada. El eco propio se descarta antes de autorizar
la interrupción. «Para» corta sin iniciar una respuesta nueva.

La palabra se retiró del flujo y del panel; los ajustes antiguos activos
no pueden reinstalarla. La prueba 56 tuvo repeticiones confirmadas por el
usuario y no se aprueba como uso cómodo, aunque sus checks de cancelación
y descarte de turno viejo pasaran. No habrá otra tanda de palabra.

Este equipo usa ahora el AEC continuo ya comprobado en las tomas 34–43,
guardado como Voice.audio_backend=aec_continuo. El producto no guarda
audio del micrófono; las grabaciones de sondas permanecen en el proyecto.
El backend se elige al arrancar, mantiene entrada/salida con un dueño y
usa reconocimiento pareado de las mismas muestras por confianza. La
transcripción sigue teniendo tiempo de captura/procesamiento; no es un
corte instantáneo al primer sonido. Si falta la biblioteca seleccionada,
se informa del error en vez de degradarse silenciosamente al modo anterior.

Para abrir el código actualizado en este proyecto, ejecutar
`INICIAR_KALIX.cmd`. Usa el launcher ligero de Windows y recupera los
ajustes guardados; no necesita flags de laboratorio.
**EXE actualizado después por encargo del usuario:** `dist/KALIX/KALIX.exe`.
Paquete comprobado: Qt y su plataforma, MediaPipe nativo/modelo, Whisper,
ChromaDB, AEC nativo y spawn/cierre del audio simulado; cero errores.
La comprobación de paquete no abre micrófono ni cámara y no sustituye un
arranque con hardware de la ventana completa. Se conservaron ajustes,
credenciales locales, memoria, base de macros y scripts. El anterior está
en `kalix_backups/distribucion_anterior_2026-10-11/KALIX`.
Ver `ACTUALIZACION_EXE_2026-10-11.md` para correcciones y pendientes.

Verificación tras los cambios: 402 tests afectados aprobados, incluidos
conversación abierta, AEC, configuración, cola, transcripción y gestos.
Preguntas («qué hora es»), órdenes («abre el navegador») y peticiones
libres cancelan voz y turno previo por listen y núcleo reales con hardware
sustituido. El eco conserva el turno. No sustituye pruebas físicas: la
ruta natural fue comprobada en la ventana real en toma 42 y se conserva.

Gestos pendientes: los dos extras de preparación de toma 49 ocurrieron
con LLAVE Open_Palm y permiso vigente, según todos sus fotogramas.
El sistema no distingue intención de preparación si se deja permiso
abierto. Cerrar LLAVE al recolocar es el contrato; no subir umbrales
para esconder esa condición. No afirmar que los dos extras se debieron
al único olvido reconocido por el usuario. Uso deliberado con manos
levantadas; teclado/ratón con ACTORA fuera del encuadre cierran permiso.

Se conservan deslizamientos/pellizcos, puño y freno aprobados. Las acciones
reales sobre otras ventanas aún no se validaron: la salida de macros de
43 era aislada. Ese pendiente no bloquea el cambio de voz, pero impide
declarar todo el control del escritorio terminado. No repetir lo aprobado
ni comenzar otra prueba física automáticamente.
