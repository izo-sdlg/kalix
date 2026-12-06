# Correcciones de prioridad media: audio, visión y gestos

Estado del motor: K44, K45, K46, K47, K48, K49, K50, K51 y lado voz de K75 corregidos.

| ID | Corrección | Evidencia automatizada |
| --- | --- | --- |
| K44 | Convierte PCM nativo a mono de 16 bits/16 kHz con estado de remuestreo y entrega bloques exactos de 1280 muestras. | Señal de 1500 Hz a 16, 44.1 y 48 kHz mantiene frecuencia y longitud esperadas. |
| K45 | Registra/cancela el Future TTS al interrumpir o apagar. El dueño del event loop cancela y recoge las tareas antes de cerrarlo; los encargos posteriores al cierre se descartan. | Generación retenida con Event: corte y shutdown terminan hablante, liberan candado, cancelan corutina y nunca llaman a play. |
| K46 | Separa generación (`is_speaking`) de reproducción real (`is_playing`); la calibración espera play y descarta la lectura que cruza el final del habla. | Fallo del TTS produce el error de ausencia de audio; generación retenida no toma muestras y reproducción mide eco 600. |
| K47 | Señal de cierre bajo lock; cada hilo limpia solo su generación y, tras release, reinicia si llegó una nueva alta durante join. | Captura bloqueada, baja y alta intercaladas: nuevo consumidor recibe la segunda cámara, abierta después de liberar la primera. |
| K48 | Arranque espera primer frame, comunica apertura/pérdida, cancela un intento que agota su espera y evita altas tardías o éxito falso al reintentar. Bajas del bucle ocurren una sola vez. | Cámara inaccesible, primer frame demorado, desconexión posterior y modelo demorado tras timeout; error y limpieza comprobados. |
| K49 | Mano conserva coordenadas normalizadas y tamaño del frame; pellizco escala ambos ejes a píxeles. Runtime y herramientas pasan ancho/alto, sin cambiar umbrales. | Mano con razón 0.60 en 640×480, 480×640 y 1920×1080 coincide con calibración y no genera clic falso. |
| K50 | Generación de configuración Whisper protegida por lock corto; una carga obsoleta no publica modelo ni fallo y se descarta antes de cargar la preferencia vigente. | Modelo small retenido, Guardar medium vuelve sin esperar, carga final y cache contienen medium. |
| K51 | Capturas de pantalla/región usan temporales únicos; OCR limpia su propia ruta en finally, también ante error o lector ausente. Cleanup histórico sin ruta es local al hilo. | Dos lecturas concurrentes conservan contenidos distintos; todos sus temporales se eliminan. Cleanup de un hilo no borra captura del otro ni una captura anterior si no se pudo crear otro temporal. |
| K75 | Recognizer tiene operation_timeout=10 s; cancelar_escucha impide capturas nuevas y descarta resultados tardíos. Shutdown llama a esa cancelación. | Captura cancelada no transcribe y resultado Google retenido se descarta tras cancelar. Stop acotado del NeuralThread corresponde al trabajo del agente principal. |

Acoplamiento K48: `BucleDeGestos(..., al_fallar=callback)` informa un error terminal posterior al primer frame desde el hilo de gestos. El callback se ejecuta antes de cerrar detector/cancelar bus; sus excepciones no impiden limpieza. Integración en Neural coordinada con `core_services`.

Apoyo a K67: `VoiceEngine.probar_voz(texto, voz, rate, volume)` usa opciones locales por petición, también en el fallback TTS, y permite la muestra con respuesta por voz deshabilitada. No muta ni restaura preferencias. Una prueba retiene la generación, guarda otros parámetros y verifica que sobreviven al final de la muestra.

Rutas: modelo de gestos y cascade de rostros usan `project_root()`; MP3 del motor usa `data_path()`. Se conservaron las correcciones P3 anteriores.

Validación final del motor: **201 pruebas aprobadas** mediante `auditoria_2026-10-01/validar_medias.py`, con almacenamiento temporal, `.env` deshabilitado y cámara, micrófono, reproducción, OCR, red y modelos simulados. Se incluyeron el archivo nuevo `tests/test_prioridad_media_audio_vision.py` y las suites existentes de cámara, gestos, calibración, eco, interrupción de voz, segunda pasada y herramienta de medición. Las dos advertencias son deprecaciones preexistentes de aifc/audioop en SpeechRecognition.

No se abrió hardware real, no se descargaron modelos ni se leyeron credenciales. No se editaron PLAN_GESTOS.md, el informe de revisión ni módulos Neural/ventana/ajustes. No se crearon commits.
