# Estado P2: núcleo, agenda e integración de interfaz

Revisión del código actual de root y regresiones adicionales sin imports de motores, hardware, UI ni persistencia productiva. No se modifica el informe principal, PLAN_GESTOS ni los P1 pendientes.

| ID | Estado y comportamiento final | Evidencia focal |
| --- | --- | --- |
| K53 | Implementado. Las órdenes del reloj se encolan con origen programado y pasan por el despachador normal; la ventana solo muestra un aviso. | abre spotify llama una vez al controlador y no al brain; preparación no ejecuta todavía. |
| K54 | Implementado y reforzado tras revisión. El scheduler conserva tareas en vuelo; solo registra fecha/completa una vez con ack positivo. Los fallos quedan pendientes con pausa de 30 s. Macros esperan el resultado. Trabajos académicos/guías difieren ack y estado terminal; una tupla False, error, cancelación o retorno False del manejador no produce éxito. | Señal sin consumo, ack duplicado ignorado, tarea diaria no archivada, fallo/retry; macro éxito/fallo y nombre literal; ejecución diferida sin ack temprano; falla, cancelación y error devuelto por controlador/terminal/academia. |
| K57 | Implementado por root, confirmado en revisión. El freno comprueba motor del HUD dentro de _freno_de_emergencia, no en otro except. | Motor HUD grabando recibe detener_escucha y se informa en el widget. |
| K58 | Implementado. Trabajo académico y guía reservan turno antes de arrancar hilo, marcan pensando y descartan resultado o error si el turno expiró. | Event retiene trabajo; invalidación apaga pensando; al liberar no se responde tarde. |
| K59 | Implementado y reforzado. El resumen de archivos verifica el turno tanto en éxito como en error y devuelve False cuando falla o fue cancelado. | Generate invalida el turno antes de devolver/levantar; ambas rutas se descartan y no confirman éxito. |
| K61 | Implementado por root en Settings, revisado en diff. Aplica carpeta/límite de scripts mediante dev_agent.actualizar_config y actualiza tope_seguridad del piloto. | Validación dinámica global/focal de Settings a cargo de root; este archivo registra la inspección del código. |
| K62 | Implementado. El nombre de activación se retira del texto original antes de construir texto_lower, alineando índices y contenido literal. | Kalix, Kalix con coma y Kálix con dos puntos copian exactamente Hola ANA y NASA. Terminal conserva ECHO NASA. |
| K63 | Implementado. El corte rápido comparte _sin_nombre y admite puntuación entre nombre y cancelación. | Kalix, cancelar mientras piensa invalida turno y no entra en cola. |
| K64 | Implementado y reforzado. Comparación normalizada y recorte original con límite de palabra; prefiere prefijos largos y admite tildes descompuestas al final. Escena película y activate coinciden con intención. | traduceme conserva Hola ANA; modo pelicula/mode película usan cine; activate reanuda; Jose seguido de tilde combinada, escribe API conserva API; Kalixiano no se recorta como Kalix. |
| K65 | Implementado. Escritura, recuerdo, creación de archivo y argumentos académicos usan original; se eliminó también pérdida de case en ejercicios/citas detectada en revisión. | Hola ANA y NASA, iPhone API CamelCase, README, mi API es NASA, X + x y NASA/John Smith llegan exactos a los colaboradores. |
| K67 | Implementado por root/voz, revisado en diff Settings. Probar voz usa motor.probar_voz con parámetros aislados; no sobrescribe ni restaura atributos compartidos del motor. | Regresiones del motor de voz corresponden a audio_vision; comprobación de integración global a root. |
| K70 | Implementado por root en Settings, revisado en diff. Consultas de modelos/voces/prueba se hacen en hilo; operacion_finalizada devuelve resultados a Qt y descarta callbacks si se cerró el panel. | Regresiones específicas de Settings/global a cargo de root. |
| K71 | Implementado. Run recibe comando serializado con intérprete actual y script absoluto en fuente; en frozen conserva únicamente ejecutable. | Registro simulado verifica ambos modos y quoting de ruta con espacios; no se escribe registro real. |
| K74 | Implementado por root en spec, revisado en diff. Incluye modelos/gesture_recognizer.task y rechaza empaquetado si falta; recursos opcionales de detector facial preservados. | Comprobación de spec/empaquetado a cargo de root; no se generó paquete en esta revisión. |
| K75 | Implementado en escucha/núcleo. stop invalida turno, cancela escucha y limita wait a 2000 ms. run no encola ni responde cuando la escucha vuelve después del stop. | Doble de voz/wait prueba cancelación y límite. Regresión de timeout del recognizer corresponde a audio_vision. |

## Integración adicional coordinada

- K48: BucleDeGestos ahora entrega al_fallar. Neural desarma gestos_activos y emite aviso por señal; revisa error al retornar del arranque para no reactivarse por una carrera. Dos tests prueban pérdida tardía y fallo entre primer frame y retorno. El bucle/cámara pertenecen a audio_vision.
- K52 (P1): la duplicidad desaparece incidentalmente al hacer la ventana solo informativa en K53/K54. El test confirma que el handler de ventana no ejecuta macros. No se modificaron otros P1.
- K72: por coordinación de root se ancló también load_dotenv de llm_router y verify_env con data_path('.env'); ningún test leyó el archivo real.

## Verificación y handoff

- tests/test_prioridad_media_nucleo.py: **48 casos**, todos aprobados.
- Núcleo48 + servicios48 + regresiones P3servicios13: **109 passed en 2.60 s**.
- Extracción AST carga código real sin ejecutar imports ni constructores pesados; las señales, motores y DB son dobles. Los archivos que prueban servicios usan directorios temporales.
- git diff --check de los archivos revisados sin errores de whitespace.
- Archivos de núcleo y servicios estables; root puede realizar el handoff final y cerrar su suite global. Settings/spec/paths/test_interfaz siguen siendo propiedad de root.
