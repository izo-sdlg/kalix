# Uso final del EXE: catálogo básico aprobado

Fecha del usuario: 11/10/2026, America/Lima.

## Cierre de la sesión

El usuario aprobó en Opera ambos cambios de pestaña, un clic por pellizco
y ventana al otro monitor. También aprobó los ensayos con menos luz,
20–30 cm más de distancia respecto de su posición habitual y la ACTORA
ligeramente girada. Son comprobaciones físicas informadas por el usuario,
sin medida instrumental de lux/ángulos ni grabación nueva de landmarks.
No equivalen a una garantía para todas las aplicaciones o condiciones.

Se encontraron dos fallos de voz durante la ampliación:

- Faltaba `faster_whisper/assets/silero_vad_v6.onnx` en el paquete. Añadir
  ese modelo recuperó la pregunta «qué hora es» en el EXE abierto; la
  bitácora mostró la intención y su respuesta. El spec ahora incluye el
  modelo y falla si no existe. El diagnóstico ejecuta su inferencia nativa.
- `edge-tts` 7.2.8 devolvió HTTP 403 al generar una frase no personal de
  prueba. La versión ya correspondía a la última publicada en las
  [releases del mantenedor](https://github.com/rany2/edge-tts/releases).
  Se añadió respaldo con la voz española local de Windows. SAPI genera
  un archivo, nunca reproduce directamente en altavoces; PyAV lo decodifica
  y se usa el mismo dueño de audio y referencia AEC. La voz neuronal elegida
  se conserva. HUD/chip indican respaldo local; la recuperación del
  servicio retira ese indicador. Cancelar durante la generación local
  no reproduce audio tardío ni deja el temporal al terminar el hilo COM.

**EXE final instalado:** 75 922 710 bytes, SHA-256
`B21CCC7FEF9E6A9541D58F6F243595488DA839C621403FFADE051D41230BA8E4`.
Respaldo íntegro: `kalix_backups/distribucion_antes_voz_gestos_2026-10-11/KALIX`.
Datos locales preservados; archivos raíz comparados por SHA-256.
La suite final pasó **1426 pruebas, una omitida** por enlaces simbólicos
en Windows: `kalix_backups/pruebas_hud_voz_final_2026-10-11.xml`.
El primer intento de suite tuvo un único fallo en el entorno simulado
del spec, que aún no prestaba `get_package_paths`; se corrigió y se añadió
la comprobación de fallo si falta VAD. La segunda suite completa pasó.

Diagnóstico final: `kalix_backups/diagnostico_exe_voz_gestos_2026-10-11.json`,
código 0 y cero errores. Incluye VAD nativo, MediaPipe, Qt, Whisper,
ChromaDB, AEC/import y cierre simulado del dueño de audio, más generación
SAPI y decodificación de **34945 muestras** sin dispositivos.

En el EXE final, el usuario confirmó **respuesta audible** a «qué hora es»
y **voz, centinela y gestos funcionando juntos**, con HUD armado al mantener
LLAVE abierta y ACTORA con índice arriba. La bitácora confirmó el arranque
del centinela. Al terminar, confirmó **centinela desactivado** por voz.
KALIX permanece abierto; los gestos pueden seguir encendidos para su uso.
El asistente no envió entradas de ratón/teclado a Windows.

El catálogo básico y la ampliación pedida están cerrados. Puntero continuo
y grabación/mapeo de gestos personalizados siguen siendo etapas futuras,
no prestaciones ya implementadas.

## Historial de la preparación del HUD

## Resultado más reciente

Se añadieron al HUD «Activar gestos»/«Desactivar gestos», siguiendo el
estado del núcleo y pasando por la cola normal de comandos. Funciona
también con micrófono silenciado, sin inventar una activación mientras
se espera a la cámara. Se agregó `--mostrar` para hacer visible la ventana
principal sin cambiar la preferencia de iniciar minimizado.
48 pruebas de interfaz/integración y ocho de arranque aprobadas (56 en
total). No se repitió la suite completa previa de 1416.

Primer EXE con este HUD instalado y comprobado sin hardware: cero errores.
SHA-256: `D1BF79CE948F54B46690D592767A0586E34CD77B189BB310AD7621FE5FC0E8AC`.
Respaldo: `kalix_backups/distribucion_antes_hud_2026-10-11/KALIX`.
Datos locales conservados y archivos raíz comparados por SHA-256.

El arranque visible permitió leer «Escucha Full-Duplex ACTIVADA» y la
configuración de umbral manual 500 en la aplicación real. El usuario
pulsó «Activar gestos» y confirmó «esperando palma y otra mano»; se observó
también ese indicador y el botón «Desactivar gestos» en la captura del HUD.
Esto prueba activación de cámara/detector en el EXE; la etiqueta de escucha
por sí sola no prueba comprensión de voz.

Se abrió una ventana independiente de Opera con A/B/C del archivo local.
El usuario confirmó **ambas direcciones**, **un clic por pellizco** y
**traslado de la ventana al otro monitor con V**. La bitácora nativa
capturada también mostró cinco emisiones de siguiente y seis de anterior
durante sus ensayos. Se conservan los resultados como evidencia de uso
real en Opera; no afirmar cero acciones adicionales ni extrapolar a todas
las aplicaciones. La ventana identificada para esta prueba es 4328556.
No hubo entradas de ratón o teclado por las herramientas del asistente.

El usuario pidió esperar diez minutos y preguntar de nuevo, pero volvió
antes para responder. Los intentos de crear el recordatorio fallaron;
no quedó una automatización creada ni hay recordatorios que cancelar.

Al observar la ventana principal se hallaron dos rótulos adicionales
«DI KALIX». Se corrigieron en el código y se compiló otro paquete con
esa corrección puramente visual. Su comprobación y sustitución están
pendientes; no se cambió el EXE durante las pruebas del usuario.
Quedan voz real en este EXE con cámara activa, convivencia con centinela
y ampliación de condiciones de luz/distancia/orientación.

## Historial previo a la activación del HUD

Se abrió `dist/KALIX/KALIX.exe` para ampliar las validaciones conservadas.
La herramienta de observación no expuso una ventana de KALIX y detuvo
la captura del navegador al no poder comprobar su URL. Esto no demuestra
un fallo de acciones de KALIX en el navegador.

La captura aportada por el usuario muestra el HUD con «ESCUCHANDO» y
«Gestos · apagados». El usuario confirmó que decir «activa los gestos»
no cambió ese indicador. Todavía no se validó reconocimiento ni efectos
en una aplicación externa. El estado del HUD por sí solo tampoco prueba
que la escucha de comandos funcione.

Durante el diagnóstico se detectaron dos aplicaciones principales,
cada una con un hijo de audio aislado. Se cerró únicamente la segunda
instancia creada para la prueba (16952 y su hijo 8880), comprobando
su ejecutable y parentesco. Se conservó 10944 con su hijo 30292.
Las preferencias leídas del instalado: voz habilitada, inicio minimizado,
AEC continuo y Whisper small. No se leyeron credenciales.

El HUD aún decía «di kalix para despertarme», pese a la conversación
abierta acordada. Se corrigieron las dos cadenas en `kalix_overlay.py`
a «puedes hablar directamente» y se añadió al tooltip la orden de
activación de gestos. La sintaxis del módulo pasó `py_compile`.
Esta corrección está en el código fuente; aún no en el EXE instalado.

Se pidió abrir «Mostrar la consola» para obtener la evidencia de arranque
y de la orden. Falta esa evidencia antes de atribuir una causa al audio
o al motor de gestos.

Se preparó `herramientas/prueba_gestos_navegador.html`: tres pestañas
identificables y un contador de clics, local y sin peticiones de red.
La página aún no se ha usado para validar gestos. No se enviaron entradas
de ratón o teclado mediante las herramientas de automatización.

Las validaciones previas se mantienen según `ESTADO_GESTOS_2026-10-11.md`.
Siguen pendientes uso final en EXE/otras aplicaciones y variaciones de
luz, distancia y orientación. No aprobar esas ampliaciones por el mero
hecho de que el HUD sea visible.
