# Llamada «Hey Kalix»: implementación y límites

## Corrección vigente del 11/10/2026: retirada

La toma 56 terminó con detección de ambas llamadas, pregunta «qué hora
es» conservada, turno viejo descartado, sin reinicio de voz y cierre
limpio de audio/cámara/listener. El informe técnico marca estos checks,
pero el usuario confirmó: «tuve que repetir hey kalix varias veces».
NO aprueba detección al primer intento ni comodidad. El intervalo desde
aviso hasta detección fue 11,688 s y 13,438 s; no atribuirlo enteramente
al procesamiento sin conocer cuándo habló el usuario.

Por petición explícita se retiró la palabra del producto y de los ajustes.
El código ignora incluso una preferencia antigua activa. Se conserva el
anti-eco, el corte con «para» y la sustitución del turno con cualquier
pregunta u orden normal. No entrenar otro modelo ni repetir más llamadas.
Los 402 tests afectados posteriores aprobaron el contrato de conversación
abierta y las regresiones. Las pruebas de la funcionalidad retirada se
sustituyeron por tests de preguntas, órdenes, petición libre, eco y ajustes
antiguos. Lo que sigue describe la implementación histórica del 04/10.

Evidencia conservada: `kalix_backups/medidas_gestos/hey_kalix_cierre_2026-10-11_56.json`
y `audio_2026-10-11_56` en el mismo directorio. Ningún recurso quedó activo.

El usuario pidió terminar pendientes y usar el nombre de KALIX. El
modelo preentrenado hey_jarvis de las tomas 44–48 no sirve para cambiar
la frase a Kalix renombrándolo. Se conserva únicamente para comparación
histórica; no se continúa ajustando sus umbrales para la nueva llamada.

## Comportamiento implementado

- «Hey Kalix» solo cancela voz, TTS pendiente y trabajo IA anterior, aunque
  todavía no haya audio. No se manda el nombre solo a la IA.
- «Hey Kalix, qué hora es» devuelve la orden de esa misma captura.
- La conversación normal y «para» se conservan. En el JSON actual, exigir
  palabra sigue apagado; no se obliga a cambiar la forma habitual de hablar.
- Al activar la exigencia de palabra con hey_kalix, Whisper escucha y
  transcribe localmente antes de autorizar una orden. La llamada sola da
  permiso para una orden durante ocho segundos; se consume una vez.
- Un fallo de Whisper con esa puerta activa no envía el audio a Google
  ni abre la puerta. El log explica la necesidad de revisar Whisper.
- El anti-eco se ejecuta antes de abrir permiso/cancelar. La llamada se
  decide desde la primera lectura sin hotwords. Para audio AEC pareado,
  se valida también el crudo y se conserva la selección por confianza;
  no se corta antes de saber si la lectura elegida autoriza la llamada.
- Se aceptan Hey/Ey + Kalix/Calix/Cálix/Calyx al inicio, con límites de
  palabra. No se acepta Jarvis, Carlos ni menciones dentro del dictado.
  Las grafías del nombre se equiparan también al contrastar el eco.

No se ha entrenado un detector acústico de Kalix. La solución usa Whisper
small existente; la respuesta depende del cierre de la frase y del tiempo
de transcripción. No tiene la latencia de un modelo acústico por fotograma.
La alternativa ONNX propia sigue disponible en ajustes.

## Evidencia sin otra toma del usuario

`herramientas/evaluar_hey_kalix.py` no abre micrófono ni cámara. Genera
opcionalmente WAV mediante SAPI de Windows sin reproducirlos; Whisper
carga solo la caché local. No descarga modelos ni envía audio a servicios.

Informe inicial 54: las grafías Calyx/Kalex causaban rechazos. Se conserva
ese informe, sin sobrescribirlo. La corrección añade solamente Calyx,
observado en la pronunciación española; no se añade Kalex ni similitud
difusa. Informe 55 reproduce los mismos archivos y amplía contrastes:

| Condición | Resultado |
|---|---|
| Sabina, voz española: llamada sola, con pregunta y con «para» | 3/3 llamadas |
| Zira, voz inglesa, esas tres llamadas | 0/3; Whisper devuelve Kalex |
| 8 negativos sintéticos, incluidas menciones y Hey Jarvis/Carlos | 0 activaciones |
| 10 capturas guardadas: silencio/eco y seis interrupciones | 0 activaciones |

Total 21/24 coincidencias con la etiqueta esperada. Las tres que fallan
son las llamadas de voz inglesa; no ocultarlas al presentar el resultado.
Tiempo de transcripción de voz en esta reproducción: aproximadamente
1 s por clip, sin contar carga inicial ni cierre de captura en vivo.

Archivos locales: `kalix_backups/medidas_gestos/hey_kalix_offline_2026-10-04_54.json`,
`hey_kalix_offline_2026-10-04_55.json` y carpeta
`hey_kalix_sintetico_2026-10-04_54` en ese mismo directorio.

Pruebas de código: 419 tests afectados aprobados. Después, 110 de llamada,
ajustes y STT aprobados, incluidos nuevos casos de selección pareada y
freno durante transcripción. Se solapan; no sumarlos. Sintaxis y --help
de la sonda comprobados. `tests/test_hey_kalix.py` usa listen y el núcleo
reales con dispositivos sustituidos, no ejecuta acciones externas.

## Cierre de esta tanda y comprobación pendiente

No se ha abierto ningún dispositivo ni iniciado otra prueba física.
Esta evidencia comprueba el código y el reconocimiento sintético; no
aprueba todavía la pronunciación real del usuario, el corte cómodo de
esta llamada nueva ni su resistencia al eco real de altavoz.

Cuando corresponda, basta una comprobación breve y delimitada de la nueva
variante: llamada sola durante respuesta y llamada con orden. No repetir
las tomas de Jarvis ni las condiciones de gestos ya aprobadas. La sonda
`probar_conversacion_aec.py --solo-palabra` usa Hey Kalix por defecto;
la variante histórica requiere `--modelo-palabra hey_jarvis` explícito.
No arrancar esa comprobación automáticamente tras leer este documento.

Los gestos deliberados se mantienen con manos levantadas. Manos apoyadas
fuera del encuadre son una condición de permiso cerrado, no un motivo
para seguir pidiendo recolocaciones al usuario. Las acciones reales en
entorno controlado y los dos extras de preparación siguen documentados
como pendientes, sin presentar las tomas anteriores como aprobación total.
