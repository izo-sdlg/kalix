# Revisión independiente de K55, K56, K60 y K66

Estado final: corregidos y comprobados con regresiones aisladas. No se cargaron modelos, UI, micrófono, cámara, servicios externos, .env, credenciales ni bases productivas. No hubo comandos reales ni envíos. Sin commits.

| ID | Resultado verificado | Evidencia |
| --- | --- | --- |
| K55 | El corte rápido, la cancelación normal y el freno descartan la confirmación irreversible, el comando de terminal y el correo. Cancelar dentro del propio aviso no deja la acción armada. | Pruebas con TerminalAgent y CommsManager reales, transportes simulados y acción ficticia; confirmar después no ejecuta ni envía. |
| K56 | El freno invoca el mismo descarte de los tres gestores antes de detener motores. | Regresión del freno con los tres pendientes simultáneos; confirmaciones específica y general posteriores no actúan. |
| K60 | Settings recarga la instancia viva de configuración y sincroniza el nivel de TerminalAgent. Confirmar terminal vuelve a consultar el nivel vigente; persistencia diferida comprueba privacidad al comenzar el worker. | Dos ConfigManager sobre JSON temporal; modo estricto, save_history=False y timeout=9 se publican. Pendiente peligroso de nivel normal se rechaza tras cambiar a estricto. Historial no se guarda si la preferencia cambió o el núcleo se detuvo. |
| K66 | Todas las intenciones de texto tienen un prefijo de petición; menciones dentro de preguntas, negaciones y contenido no ejecutan la acción citada. Las compuertas de silencio/reanudación también exigen inicio explícito. | Preguntas de suspensión/energía/WiFi/RGB/RetroArch/macros/terminal; escritura, recuerdo, resumen, música y búsquedas con acciones citadas; pruebas positivas de los nueve grupos especiales. |

## Ajustes adicionales derivados de la revisión de K66

La primera versión de prefijos especiales todavía dejaba que una orden distinta ganase por un verbo genérico. Se ajustaron únicamente las regiones coordinadas con root:

- RGB usa verbo y objetivo concretos. Un título musical como «apaga las luces rgb» ya no apaga la iluminación. Su handler decide entre apagar/encender/color por el inicio de la orden.
- RetroArch usa verbo y objetivo concretos y conserva consultas de estado, guardar/cargar, avance rápido y «RetroArch: pausa». Su handler no toma «pausa» o «reinicia» de un nombre o explicación como otra acción.
- Agendar/eliminar/ver macros usan prefijos completos. «Elimina el archivo llamado macro 3» conserva la acción de archivo.
- Envío exige que PATRON_ENVIO coincida al inicio. Se conserva «escribe un correo/email/mensaje/whatsapp» y no se prepara un envío citado dentro de otra orden.
- Control de ventana conserva «de» y «del», con recorte del prefijo más largo. El nuevo límite de palabra había rechazado «cierra la ventana del navegador»; la regresión comprueba también el objetivo entregado al controlador.
- Cortesía y wake word se recortan sobre el original; se preservan «Hola API» y «por favor» dentro del contenido escrito.

No se modificó el API de Registro ni se exigieron prefijos a Intencion de terceros por defecto; los prefijos se asignan al construir el registro de la aplicación. No se cambió el informe maestro, inventario, golden, PLAN_GESTOS ni los helpers de cancelación/Settings/stop coordinados por root.

## Validación

`python -B -m pytest tests/test_prioridad_alta_intenciones.py tests/test_prioridad_media_nucleo.py -q -p no:cacheprovider`: **117 passed en 3.64 s** (69 nuevas P1 y 48 P2 previas).

`git diff --check` de Neural y pruebas nuevas: sin errores de whitespace.

Se ejecutó también la caracterización existente: 145 passed / 17 failed antes de la corrección de «del». Una falla era esa regresión real, corregida y cubierta después; las restantes correspondían al inventario de números de línea obsoleto. Root regenerará solamente ese inventario y ejecutará la suite global; no se alteró el golden.

Límite de cancelación revisado: una acción que ya consumió su pendiente y comenzó a ejecutarse no se revierte al pulsar freno, como documenta cancelar_en_curso. Las pruebas verifican pendientes aún armados, que son los disparadores originales de K55/K56. No se detectó otra carrera concreta en ese alcance con los gestores actuales.
