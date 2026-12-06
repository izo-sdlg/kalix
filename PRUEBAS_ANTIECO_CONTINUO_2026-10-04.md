# Anti-eco continuo: continuación del 04/10/2026

Estado: **candidato experimental, no activado por defecto en KALIX**.
Se conserva la puerta del producto (500 × 2) y sus preferencias. La sonda
AEC utiliza 500 sobre el residual, sin guardar cambios. Sin commits.

## Cambios y evidencia

- `voice_engine.py`: la primera lectura de Whisper se contrasta con el
  contexto de ESTA captura antes de permitir hotwords. Los cortes nuevos
  siguen pudiendo usar segunda pasada. No se cambia contención global ni
  se añaden frases prohibidas. Los cinco ecos de 17/18/21 siguen pasando
  en el diagnóstico textual 22: no se atribuye solución acústica al blindaje.
- `TextoEscuchado`, compatible con `str`, conserva el solapamiento con voz.
  El núcleo invalida el turno anterior aunque `listen()` ya haya callado.
  Se corrige también el caso de un corte que podría terminar en la cola.
- Registro local optativo autorizado por el usuario: capturas WAV, TTS MP3;
  desde la toma 28 también micrófono crudo, referencia de salida y residual
  continuos. Los tres WAV comparten muestras; no son estimaciones por reloj.
- Biblioteca `pywebrtc-audio==0.2.0`, rueda Windows comprobada e instalada
  **aisladamente** en `kalix_backups/aec_laboratorio/pywebrtc_0_2_0`.
  No modifica venv ni requirements. API comprobada en su documentación:
  https://github.com/strands-labs/pywebrtc-audio
- AEC offline reiniciado por clip: reduce energía pero pierde «qué hora es»
  y deja alucinaciones de Whisper. Descartado como arreglo del producto.
- `audio_duplex_experimental.py`: un stream PyAudio para entrada/salida;
  el PCM realmente enviado es la referencia, AEC continuo antes de la puerta
  de SpeechRecognition y de Whisper. Mantiene filtros entre frases. No
  sustituye el bucle neural ni ejecuta transcripciones de las sondas.
- La salida inyectable conserva `_corte_id`, generación/cancelación y tiempos
  por palabra. El orbe puede tomar PCM real compartido sin abrir otro stream.
  Las preferencias normales siguen usando pygame y el lector anterior.

## Tomas (informes en kalix_backups/medidas_gestos)

| Toma | Condición | Resultado y límite |
|---|---|---|
| 23 | Puerta original, audio local, gestos | 1 eco y 1 autocorte; 35,70 s de reproducción, 436 inferencias con permiso. Silencio confirmado. |
| 24 | Interrupciones, puerta original | 5/6 cortes, 2/6 textos correctos. El usuario repitió y se acercó: el encuadre lo había alejado de su posición habitual. No aprueba comodidad. |
| 25 | AEC continuo, puerta residual 500 | 0 ecos, 0/3 autocortes; 45,15 s de reproducción, 555 inferencias con permiso. Oyó las tres respuestas completas y guardó silencio también en pausas. |
| 26 | AEC, seis interrupciones | 6/6 cortes, 5/6 textos correctos. «qué hora es» → «caraes». Usuario confirmó una vez por frase, tono normal, posición habitual y comodidad. |
| 27 | AEC, preguntas | 3/3 cortes, 1/3 textos exactos. Las primeras dos fueron completas y cómodas. La última NO se veía entera en pantalla: no valida captura de pregunta larga. |
| 28 | AEC, aviso dividido en líneas | 2/2 cortes, 1/2 textos exactos. Ambas frases completas, una vez y cómodas. Marie Curie correcta; pregunta larga llega completa con errores de STT. Comparación de las mismas muestras crudas/residuales guardada. |
| 29 | Arranque automático en ventana real | Falló por desbordamiento PyAudio 6 antes de reproducción; cerrado con cámara/listener inactivos. No se cuenta como acierto. |
| 30 | Arranque automático corregido | Cierre sin error, stream cerrado, cámara/listener/gestos inactivos. Sin reproducción ni captura de órdenes: solo valida arranque/limpieza. |
| 31 | Puño/freno en ventana con voz | No aprueba audio: el aviso del puño llegó antes de reproducción y después falló PyAudio 6 durante cambios de cámara. Los cinco checks de gestos/teclado sí terminaron, sin certificar convivencia de audio. Cierre completo. |
| 32 | Arranque con audio en proceso aislado | Arranque y cierre sin error; proceso terminado. Sin exposición acústica. |
| 33 | Ventana real, audio aislado, puño/freno | 5/5 checks; reproducción real: el puño conserva voz y Ctrl+Shift+Q la corta. Ambas cosas confirmadas por el usuario. Sin escucha de comandos ni macros. Proceso, cámara y listener cerrados. |
| 34 | Silencio con AEC aislado actual | 0 ecos, 0/3 autocortes; 45,53 s de reproducción y 480 inferencias con permiso durante audio. Usuario confirmó tres respuestas completas y silencio también en pausas. Audio local guardado; cierre correcto. |
| 35 | Seis interrupciones, AEC aislado | 6/6 cortes, 4/6 textos correctos; usuario confirmó una vez, tono normal, posición habitual y comodidad. 46,13 s de reproducción, 537 inferencias con permiso. Crudo reconoce «abre Spotify» y «qué hora es»; residual cambia ambas. No aprueba precisión del backend. |
| 36 | Silencio, puerta residual y relectura cruda pareada | 0 ecos, 0/3 autocortes; 45,51 s de reproducción, 513 inferencias con permiso. Usuario confirmó respuestas completas y silencio también en pausas. |
| 37 | Interrupciones pareadas, espera antigua de la sonda | 6/6 cortes. Recuento automático 0/6 INVÁLIDO: consultó antes de volver la relectura. Los registros reales de escucha contienen las primeras cinco órdenes correctas; la limpieza canceló la sexta relectura pendiente. No declarar 6/6 textos ni repetir las primeras cinco por este defecto. |
| 38 | Pareado, espera corregida: cancela y dos preguntas | 3/3 cortes, 2/3 textos correctos: cancela y pregunta larga exactos. Marie Curie contiene errores tanto en residual como crudo. Usuario confirmó tres frases completas, una vez, normales y cómodas. Cierre sin error. |
| 39 | Preguntas en gracia | INTERRUMPIDA por pausa solicitada para comer; Ctrl+C antes de completar. Sin informe final, no cuenta como validación. No reutilizar carpeta de audio parcial. |
| 40 | Preguntas después de voz, pareado crudo fijo | Atendió ambas, 1/2 textos exactos. «Qué hora es» no registra contexto de gracia; Marie Curie sí, residual correcto pero crudo empeora a «quién fue el maricurí». Usuario confirmó completas y una vez. Cierre correcto. No aceptar elección cruda incondicional. |
| 41 | Gracia, selección por confianza | Ambas capturas registran gracia. Atendió ambas; 1/2 textos exactos. Qué hora es correcta; Marie Curie equivocada igual en crudo/residual. Seleccionó residual en ambas. Usuario confirmó completas, una vez y cómodas. 12,49 s de reproducción, 91 inferencias con permiso durante voz; cierre correcto. |
| 42 | Conversación controlada en ventana/núcleo reales | Nueva pregunta invalidó turno 0→1, resultado tardío se generó con turno caducado y no se publicó. «Para» fue corte neural, no entró en cola; voz no reinició durante 5 s. Backend instalado desde configuración de arranque, lector orbe disponible. Audio sin errores; proceso, escucha, cámara y listener cerrados. Usuario confirmó corte cómodo, respuesta anterior cancelada, karaoke acompañando voz y orbe reaccionando al hablar. |
| 43 | Gestos/voz/macro aislada en ventana | 5 checks de gestos/freno más voz y macro aprobados. Puño conserva voz y macro; freno cancela ambos. Sin pulsaciones posteriores al freno ni entradas retenidas al cerrar. Usuario confirmó comportamiento y reactivación/cierre. Controladores de macro aislados: motor real, sin teclas/clics al sistema. No acredita acciones externas reales. Audio, cámara, gestos y listener cerrados. |
| 44 | Hey Jarvis sobre residual AEC | FALLÓ comodidad/cancelación: usuario repitió porque no cortaba; activó tarde y llegó a publicarse resultado pendiente. Cierre completo. No aprueba palabra clave. |
| 45 | Hey Jarvis sobre PCM crudo, 0,50 | FALLÓ, usuario repitió porque no cortaba. Sin activación registrada; agotó 125 s. WAV ausentes por carpeta no creada. El campo palabra_cancela_turno=true procedía del cierre: falso positivo del arnés, NO detección. |
| 46 | PCM crudo 0,50, grabación/telemetría corregidas | Una vez normal confirmada; no detectó, fin acotado tras 12 s. Tres WAV de 22,70 s. Modelo real offline: máximo crudo con VAD 0,3613; residual 0,0579. Native sin errores, hijo/cámara/escucha/listener cerrados. BrokenPipe del hilo TTS al liberar IPC cerrado: corregido posteriormente con regresión del borrado de MP3. |
| 47 | PCM crudo 0,30 temporal | Una vez normal confirmada; no detectó. WAV de 22,30 s. Máximo offline crudo con VAD 0,1321; residual 0,0268. Sin excepción TTS al cerrar. No aprueba palabra clave. |
| 48 | PCM crudo 0,10 temporal, muestra nueva | FALLÓ; una vez habitual confirmada. WAV de 22,60 s. Máximo offline crudo con VAD 0,0170 y residual 0,2768. El ajuste no generaliza a esta nueva muestra. Cierre sin errores; no aprobar ni guardar este umbral. |

### Diagnóstico posterior de palabra clave

`herramientas/evaluar_palabra_grabada.py` reproduce el PCM en el modelo real
local y registra puntuación antes/después del VAD; no abre micrófono ni
ejecuta acciones. Dos tomas de silencio confirmado (34/36) y tres con
órdenes/preguntas (35/38/41): 416 s de contraste, máximo con VAD 0,01335.
Ningún fotograma alcanza 0,10; las dos palabras reales de 46/47 sí.
Esto permite ensayar 0,10 temporal en 48, pero no demuestra fiabilidad con
otros ruidos, voces o pronunciaciones ni autoriza cambiar el valor normal.
Los audios residuales pierden puntuación: palabra lee crudo emparejado del
mismo dueño, STT sigue residual/selección, un único consumidor.

48 matiza ese resultado: residual preserva mejor la palabra en esta toma,
al contrario que 46/47. No concluir que crudo sea universalmente superior.
Contrastes residuales reales 34/36/35/38/41: máximo con VAD 0,02089,
ningún fotograma alcanza 0,10. Comparación preparada para futura variante
con dos contextos de modelo, uno por PCM, sin segundo consumo del stream.
Variante de laboratorio implementada después: DetectorPalabraClavePareado
mantiene modelos y VAD independientes, lectura pareada única a 16000 Hz;
no mezcla PCM entre contextos. Sonda explícita `--solo-palabra
--palabra-pareada --umbral-palabra 0.1`; no se ha ejecutado físicamente.
Regresiones comprueban ambos modelos avanzando sin cortocircuito, rechazo
de desalineación, reset de ambos y cancelación neural por residual sin
segundo consumo. Comparación offline: 3/3 muestras conocidas y 0/5
contrastes (416 s). Tres positivos no bastan para fijar un umbral general.
Palabra clave PENDIENTE. Suite afectada final: **325 tests aprobados**.

Se corrigió la carpeta optativa: creación exclusiva antes de abrir audio,
sin sobrescribir tomas, tres WAV alineados al cerrar. La cancelación de
limpieza ya no marca reconocimiento. La sonda acaba tras 12 s sin palabra,
evitando esperas largas. Última suite afectada completa: 318 aprobados;
51 dirigidos después del último arreglo de cierre, incluido hilo TTS sin
excepción y eliminación de MP3 con IPC cerrado. Avisos aifc/audioop.

Las tomas 23–28 cerraron cámara, bucle gestual, hilos de escucha/medición y
suscripciones; 25–28 cerraron también el stream duplex. No ejecutaron órdenes
en otras aplicaciones. Las latencias desde el aviso incluyen reacción y STT;
no equivalen a latencia acústica ni a demora pura del detector.

La pregunta larga de 28 tiene errores también en audio crudo (sin AEC).
El residual introduce algunas diferencias adicionales; no declarar paridad
perfecta de transcripción, ni sumar tomas diferentes en una única tasa.

## Configuración posterior a 28 y pendiente de exposición

La carga inicial del núcleo dio el fallo 29. Para el candidato actual:
callback de 20 ms (WebRTC divide internamente en 10 ms); retardo AEC tomado
de latencias de PyAudio, 120 ms en el dispositivo actual; posición karaoke
descuenta los 100 ms de salida y espera el vaciado audible al terminar.
Solo se rearma un desbordamiento previo a toda escucha/reproducción.
Durante escucha o tras cualquier salida, se invalida la sonda; no se
ocultan huecos ni se aprueba un supuesto silencio con stream detenido.

**25–28 usaron la configuración previa (callback 10 ms, retardo indicado
20 ms). Repetir eco y comodidad con la configuración actual antes de aceptarla.**

La sonda de ventana real admite `--aec-biblioteca`: síntesis real durante
puño/freno, sin escucha de comandos ni clics. El puño debe apagar SOLO
gestos y conservar la voz; el freno global sí debe cortarla y anular colas.
Tras 31, el dueño de audio pasa a un **proceso aislado**
(`audio_duplex_aislado.py`) para que Qt/Torch/MediaPipe no detengan su
callback Python. IPC con generaciones de captura descarta entregas viejas;
cierre exige que termine el proceso. La sonda mantiene la ACTORA relajada
hasta observar reproducción real antes de mostrar el aviso de actuar.
No atribuir las tomas 25–28 a esta nueva configuración.

La convivencia de puño/freno con síntesis quedó comprobada en 33. La toma
34 valida silencio con la versión aislada actual; la comodidad quedó
confirmada en 35. No extrapolar la precisión de 26.

La comparación de las mismas muestras de 35 localiza dos pérdidas después
del AEC, no en la voz del usuario. Reprocesar el stream completo con
retardos 0/20/60/120 ms no recupera ambas órdenes. Informes
`comparacion_aec_aislado_2026-10-04_35.json` y `retardos_aec_2026-10-04_35.json`.
El segundo es diagnóstico offline con estado continuo, no otra prueba
física ni autorización para activar una configuración alternativa.

VAD desactivado y ganancia x4 tampoco recuperan ambas órdenes; generan
«Suscríbete» en clips sin habla. Se conservan VAD y ganancia normales.
Se prepara otra variante SOLO de sonda (`--stt-crudo-validado`): AEC para
puerta y primera lectura; únicamente después de superar filtro/fusible y
cortar voz se releen las mismas muestras crudas. Ambas lecturas se
contrastan contra el guion. PCM pareado por generación de captura y
alineación inequívoca, memoria limitada a 30 s; una alineación ambigua no
habilita la relectura. Freno durante relectura descarta el resultado.
Esto no garantiza por sí solo que nunca entre eco; exige otra toma de
silencio e interrupciones. Verificación dirigida: 91 tests aprobados;
no sumar este recuento al de la suite anterior.
Suite afectada completa posterior a la variante: **284 tests aprobados**,
dos avisos aifc/audioop. Sustituye el recuento anterior de 278.
Tras 37, la sonda espera de forma acotada el texto pendiente antes de
iniciar otra ronda o cancelar escucha. Test que entrega texto después del
corte, junto con la suite de medición/relectura: 47 aprobados. En 38 se
repite solo «cancela» y se comprueban dos preguntas, con esta espera.
El usuario confirmó también comodidad y una sola vez en 37. La toma 39
comprueba dos preguntas tras terminar voz: no exigir otro corte cuando
ya está callada. La sonda separa retorno del texto y sello de stop_audio;
el sello no es una medida acústica del último sonido del altavoz.

Quedan comprobaciones físicas de karaoke, orbe, preguntas en gracia,
palabra clave y cancelación de tareas/macros. No declarar cerrado anti-eco
ni retomar ampliaciones de gestos como si ya estuviera resuelto.

Tras 40, seleccionar siempre el crudo queda descartado. Comparación offline
35/38/40: logprob media ponderada por tokens de la primera pasada SIN sesgo
prefiere crudo en las dos órdenes perdidas y en la pregunta larga; prefiere
residual para Marie Curie de 40. No tratar confianza como garantía de verdad.
Selección experimental nueva: mayor logprob; residual ante empate o
confianza ausente. Mantiene ambos filtros, puerta residual y freno.
La lectura residual vacía nunca habilita la cruda (38 contiene una
alucinación Amara en crudo con residual vacío). Informe
`confianza_duplex_2026-10-04_40.json`. Pendiente comprobación física.

Verificación afectada más reciente: 278 tests aprobados, incluidos IPC,
cierre del proceso, rearme limitado, cancelación y orbe compartido;
dos avisos de deprecación aifc/audioop.

La integración del backend como opción normal sigue pendiente.
`kalix_arranque.py` es la nueva entrada ligera y el spec la usa; llama
freeze_support antes de importar ventana/modelos. `kalix_window.main()`
conserva el arranque anterior. Prueba Windows spawn simulada sin dispositivos:
proceso cerrado, error nulo, ningún módulo Qt/núcleo/Torch cargado en hijo.
No se compiló EXE ni se activa AEC en el arranque normal todavía. Lanzar
directamente `kalix_window.py` sigue teniendo imports pesados en spawn;
usar la entrada ligera al integrar el backend.

Integración opcional preparada después de 41: `kalix_arranque.py
--aec-biblioteca kalix_backups/aec_laboratorio/pywebrtc_0_2_0` configura
solo ese arranque. VoiceEngine instala el dueño duplex antes de iniciar
escucha; orbe usa sus muestras, puerta residual 500 y captura hasta 12 s.
Sin guardado de preferencias, pygame sigue por defecto. Cambiar de
micrófono en esta variante exige reiniciar; releer otros ajustes conserva
el dueño actual. Suite afectada completa: **292 tests aprobados**.
Toma 42 preparada con ventana, listen/encolar/worker reales y respuestas
controladas: pregunta durante voz debe invalidar turno, el resultado
anterior tardío debe descartarse, «para» debe llegar a cancelar_en_curso,
y la voz no debe reiniciar. Sin handlers de acciones externas ni IA remota.

Al revisar palabra clave, se conservó evidencia de interrupción al cortar
antes de capturar la frase y se conectó el reconocimiento de palabra a
cancelar_en_curso: descarta el turno aunque no siga otra frase. No se
activa la preferencia de palabra clave. 46 tests dirigidos aprobados;
sonda física temporal hey_jarvis preparada (modelos locales ya presentes).
44 falló: siguiente variante lee palabra clave sobre crudo del mismo
stream, conservando entrada anterior al AEC; no crea otro lector ni consume
dos veces. STT sigue residual/pareado y sus filtros. 44 tests dirigidos
aprobados después del cambio; 45 guarda streams continuos locales y pide
una sola activación. La prueba fallida no cambia la preferencia del usuario.
