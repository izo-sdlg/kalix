# Revisión total de KALIX — 1 de octubre de 2026

**Resultado inicial: 79 hallazgos confirmados. Estado actualizado al 2 de octubre de 2026: los 79 están corregidos (11 de prioridad alta, 56 de prioridad media y 12 de prioridad baja). No quedan hallazgos pendientes en este listado.** Se agrupan variantes con una misma causa y se distinguen los defectos de uso normal, los de API y los de empaquetado. «Confirmado» significa demostrado mediante una reproducción aislada o por un flujo inequívoco del código; no significa que se haya provocado cada fallo en el equipo real.

Recuento original de la auditoría:

| Prioridad | Cantidad | Criterio |
| --- | ---: | --- |
| P1 — Alta | 11 | Acciones no deseadas, protecciones ineficaces o pérdida de datos |
| P2 — Media | 56 | Funciones incorrectas, bloqueos, carreras, integración y API |
| P3 — Baja | 12 | Presentación, degradación opcional o defectos de alcance limitado |

## Correcciones de prioridad baja — 1 de octubre de 2026

| ID | Comportamiento corregido | Código actual |
| --- | --- | --- |
| K25 | Sin pywin32, minimizar/maximizar/restaurar devuelven un diagnóstico controlado. | [native_ui.py](C:/Users/USUARio/Documents/kalix/native_ui.py:189) |
| K27 | Las respuestas académicas conservan fórmulas, identificadores y código. | [student_mode.py](C:/Users/USUARio/Documents/kalix/student_mode.py:118) |
| K28 | El análisis muestra funciones del módulo, incluidas async, sin confundir métodos o funciones anidadas. | [dev_agent.py](C:/Users/USUARio/Documents/kalix/dev_agent.py:342) |
| K40 | Las tareas semanales sin día usan el día de creación, también para registros antiguos con fecha válida. | [kalix_database.py](C:/Users/USUARio/Documents/kalix/kalix_database.py:153), [kalix_scheduler.py](C:/Users/USUARio/Documents/kalix/kalix_scheduler.py:48) |
| K41 | Los eventos de fecha sin hora se presentan como «todo el día». | [google_agent.py](C:/Users/USUARio/Documents/kalix/google_agent.py:185) |
| K42 | Gmail filtra Inbox principal y describe los correos mostrados como una muestra, avisando si hay más páginas. | [google_agent.py](C:/Users/USUARio/Documents/kalix/google_agent.py:334) |
| K68 | Quieto y entrada muestran la cifra y barra finales; los modos con pulso conservan el contador animado. | [kalix_window.py](C:/Users/USUARio/Documents/kalix/kalix_window.py:1638) |
| K69 | Al reabrir los ajustes, una transparencia de cero sigue mostrando cero. | [kalix_settings.py](C:/Users/USUARio/Documents/kalix/kalix_settings.py:833) |
| K76 | Consultar modelos limita la espera HTTP a 10 s y devuelve diagnóstico/código de salida ante fallos. Importar la utilidad no inicia una consulta. | [check_models.py](C:/Users/USUARio/Documents/kalix/check_models.py:10) |
| K77 | Actualizar un aviso durante su desvanecimiento cancela el cierre y recupera su visibilidad. | [kalix_widgets.py](C:/Users/USUARio/Documents/kalix/kalix_widgets.py:161) |
| K78 | El reporte puntual de CPU toma una muestra con intervalo válido; el monitor continuo conserva su lectura sin bloqueo. | [kalix_heart.py](C:/Users/USUARio/Documents/kalix/kalix_heart.py:239) |
| K79 | Los espectros estáticos se repintan al redimensionar los tres prototipos; Fusion también al cambiar su forma. | [Interfaz](C:/Users/USUARio/Documents/kalix/disenos/rediseno_interfaz.html:1628), [Circular](C:/Users/USUARio/Documents/kalix/disenos/rediseno_parte2_circular.html:1276), [Fusion](C:/Users/USUARio/Documents/kalix/disenos/fusion_configurable.html:1240) |

Se añadieron 32 regresiones para servicios, acciones, avisos y el reporte de CPU, usando datos temporales y dependencias simuladas. **La suite completa pasó: 760 pruebas aprobadas en 71,42 s**, con su directorio de trabajo y bases de prueba aislados en una carpeta temporal. Hubo tres advertencias conocidas: aifc/audioop en dependencias y una secuencia de escape de un docstring ya señalada en la auditoría. Las cifras sin pulso y la transparencia cero también se comprobaron con ventana/panel Qt reales fuera de pantalla y configuración temporal. Los scripts JavaScript completos pasaron compilación y escenarios Canvas/DOM simulados para redimensionado, cambio de forma y movimiento normal. Una revisión independiente confirmó los cambios de cifras, transparencia y CPU. No se probaron cuentas Google o dispositivos físicos reales.

El listado que sigue conserva los disparadores y la evidencia de la auditoría inicial. Sus ubicaciones se refieren al código revisado antes de estas correcciones; las referencias de la tabla anterior señalan el código actual.

## Correcciones adicionales de prioridad media — K03, K04 y K26

La confirmación de terminal vuelve a comprobar la clasificación y el nivel de seguridad vigente mediante ejecutar, consumiendo el pendiente una sola vez. Cambiar a estricto bloquea la confirmación anterior; normal y bajo permiten una confirmación válida. Las prohibiciones y la caducidad siguen aplicándose.

Código: [terminal_agent.py](C:/Users/USUARio/Documents/kalix/terminal_agent.py:193). Validación específica: **5 pruebas aprobadas**, con ejecutor simulado y sin comandos reales, en [test_terminal_confirmacion.py](C:/Users/USUARio/Documents/kalix/tests/test_terminal_confirmacion.py). La suite completa de 760 pruebas indicada arriba corresponde a la tanda anterior de correcciones P3.

K04: cambiar_directorio resuelve las rutas relativas desde el directorio actual del agente, conserva destinos absolutos y no modifica el directorio del proceso. Validación: **8 pruebas de terminal aprobadas** (las cinco de K03 y tres nuevas de navegación), con carpetas temporales. Las nuevas regresiones verifican navegación con `..`, carpeta entre comillas, ruta absoluta y destino inexistente: [test_terminal_directorio.py](C:/Users/USUARio/Documents/kalix/tests/test_terminal_directorio.py).

K26: el modo estudiante, los resúmenes de archivos/pantalla y el lector continuo usan los mismos [marcadores de lectura](C:/Users/USUARio/Documents/kalix/kalix_lectura.py). Para archivos reconocen los tres prefijos específicos de fallo; para OCR comparan los mensajes completos del lector. Ya no buscan Error o No detecté dentro del contenido legítimo. Se mantienen los diagnósticos reales. Validación: **36 pruebas específicas aprobadas**, incluidas 20 nuevas regresiones de contenido válido, fallos reales, manejadores del núcleo y lector continuo, sin archivos personales, cámara ni IA reales: [test_lectura_errores.py](C:/Users/USUARio/Documents/kalix/tests/test_lectura_errores.py).

## Cierre de todas las prioridades medias — 1 de octubre de 2026

Se completaron las **53 incidencias P2 pendientes** de esta auditoría. Con K03, K04 y K26 de las tandas anteriores, están corregidas las 56 P2. La integración de ejecución y resultado del reloj también elimina K52: una macro programada tiene un único ejecutor. Al cerrar aquella tanda quedaban otros diez P1, completados en la sección siguiente.

| Grupo | Incidencias corregidas | Detalle y evidencia |
| --- | --- | --- |
| Archivos, acciones y automatización | K05–K09, K13–K16, K18–K24, K29, K30, K73 | [Estado de acciones](C:/Users/USUARio/Documents/kalix/auditoria_2026-10-01/estado_media_acciones.md), [regresiones](C:/Users/USUARio/Documents/kalix/tests/test_prioridad_media_acciones.py). |
| Preferencias, IA, memoria y Google | K31–K39, K43, K72 | [Estado de servicios](C:/Users/USUARio/Documents/kalix/auditoria_2026-10-01/estado_media_servicios.md), [regresiones](C:/Users/USUARio/Documents/kalix/tests/test_prioridad_media_servicios.py). |
| Voz, cámara y gestos | K44–K51 y parte de voz de K75 | [Estado de audio y visión](C:/Users/USUARio/Documents/kalix/auditoria_2026-10-01/estado_media_audio_vision.md), [regresiones](C:/Users/USUARio/Documents/kalix/tests/test_prioridad_media_audio_vision.py). |
| Núcleo, reloj, ajustes e inicio | K53, K54, K57–K59, K61–K65, K67, K70, K71, K74, K75 | [Estado de integración](C:/Users/USUARio/Documents/kalix/auditoria_2026-10-01/estado_media_nucleo.md), [pruebas del núcleo](C:/Users/USUARio/Documents/kalix/tests/test_prioridad_media_nucleo.py), [pruebas de ajustes](C:/Users/USUARio/Documents/kalix/tests/test_prioridad_media_ajustes.py). |

K72 incluye una raíz estable de datos para configuración, memoria, base lógica, inventario, scripts, Google e IoT, y carga/guardado de `.env` en esa misma raíz. En fuente se usa el proyecto; en distribución portátil, la carpeta del ejecutable. Los recursos empaquetados se buscan en el bundle. Las rutas explícitas de configuración/base/memoria/Google conservan su contrato. No se trasladaron datos automáticamente.

Verificación final: **961 pruebas aprobadas, 1 omitida y 2 advertencias en 53,96 s**. Se ejecutó toda la suite mediante [validar_medias.py](C:/Users/USUARio/Documents/kalix/auditoria_2026-10-01/validar_medias.py), con almacenamiento temporal, carga de `.env` bloqueada, Qt fuera de pantalla y colaboradores simulados. La única omisión requiere crear un enlace simbólico sin permisos disponibles en Windows; sí pasaron las pruebas de rutas absolutas y traversal. Las advertencias proceden de aifc/audioop en SpeechRecognition. El inventario de líneas del despachador se actualizó conservando el golden de resultados de comandos.

Los **94 archivos Python actuales** compilan en memoria y `git diff --check` no detecta errores de formato. El modelo de gestos se incluye en la especificación de empaquetado y su búsqueda en frozen se probó de forma aislada. No se construyó ni arrancó un ejecutable PyInstaller real, ni se probaron dispositivos físicos, red, servicios o cuentas reales. No se crearon commits ni se modificó PLAN_GESTOS.md durante estas correcciones; conserva los cambios previos del usuario.

## Cierre de todas las prioridades altas — 2 de octubre de 2026

Se completaron los **diez P1 restantes**. Junto con K52, corregido al integrar el reloj, están resueltos los once hallazgos de prioridad alta de la auditoría inicial.

| ID | Comportamiento corregido | Detalle y evidencia |
| --- | --- | --- |
| K01, K02 | Terminal detecta `&`, otras formas de encadenamiento y sintaxis de shell; distingue consultas de mutaciones por sus parámetros. Estricto bloquea los casos mutadores; normal pide confirmación. | [Estado de terminal](C:/Users/USUARio/Documents/kalix/auditoria_2026-10-01/estado_alta_terminal.md), [112 regresiones](C:/Users/USUARio/Documents/kalix/tests/test_prioridad_alta_terminal.py). |
| K10, K11, K12 | Crear, mover, renombrar y convertir rechazan homónimos. Crear usa apertura exclusiva; mover/publicar usan rename sin reemplazo en Windows. La conversión produce una salida temporal antes de publicarla. | [Estado de archivos](C:/Users/USUARio/Documents/kalix/auditoria_2026-10-01/estado_alta_archivos.md), [23 regresiones](C:/Users/USUARio/Documents/kalix/tests/test_prioridad_alta_archivos.py). |
| K17 | Detener el piloto cancela el ciclo actual y sus pausas; el freno cancela también macros independientes. Núcleo, ventana y HUD cortan sus reproducciones y liberan entradas retenidas. | [Estado de macros](C:/Users/USUARio/Documents/kalix/auditoria_2026-10-01/estado_alta_macros.md), [21 regresiones](C:/Users/USUARio/Documents/kalix/tests/test_prioridad_alta_macros.py). |
| K55, K56 | Cancelar durante el aviso, cancelar normalmente y pulsar freno descartan la confirmación irreversible, el comando de terminal y el borrador de comunicaciones. Confirmar después no ejecuta ni envía lo cancelado. | [Estado del núcleo](C:/Users/USUARio/Documents/kalix/auditoria_2026-10-01/estado_alta_nucleo.md), [17 regresiones del núcleo](C:/Users/USUARio/Documents/kalix/tests/test_prioridad_alta_nucleo.py). |
| K60 | Guardar sincroniza seguridad, privacidad y confirmaciones en la instancia viva del núcleo. La terminal revalida al confirmar y el historial comprueba privacidad al comenzar su trabajo. Un fallo al guardar JSON o claves se comunica sin un anuncio falso de éxito. | [Estado de ajustes](C:/Users/USUARio/Documents/kalix/auditoria_2026-10-01/estado_alta_ajustes.md), [23 regresiones](C:/Users/USUARio/Documents/kalix/tests/test_prioridad_alta_ajustes.py). |
| K66 | Las intenciones de texto exigen una petición al inicio. Preguntas, negaciones y acciones citadas dentro de texto, nombres o búsquedas no activan esa acción. Se mantienen órdenes válidas, cortesía y contenido literal. | [Revisión independiente](C:/Users/USUARio/Documents/kalix/auditoria_2026-10-01/estado_alta_revision_nucleo.md), [69 regresiones de integración](C:/Users/USUARio/Documents/kalix/tests/test_prioridad_alta_intenciones.py). |

La integración final separa cancelar reproducción de detener grabación: un fallo del grabador no omite el corte. El cierre cancela los tres motores antes de esperar su liberación, con un límite de 0,5 s por motor. El apagado hablado emite una señal hacia el cierre de la ventana en Qt, que ejecuta la misma limpieza que cerrar o reiniciar. Se conservan las protecciones anteriores de K16 y K18.

La aplicación de seguridad y privacidad ocurre inmediatamente después de publicar el JSON, antes de guardar las claves. Así un error de creación/escritura de `.env` no deja al núcleo con las preferencias anteriores. Si el JSON no se publica, el Panel conserva los valores activos anteriores y no escribe claves ni anuncia aplicación. La instancia de configuración compartida por el núcleo mantiene su identidad.

La suite completa detectó una incompatibilidad del nuevo reconocimiento de órdenes con los núcleos mínimos de las herramientas de medición. Se corrigió el acceso a configuración para esos objetos sin inicialización de hardware; las tres regresiones de medición vuelven a pasar. El inventario de líneas se regeneró conservando los identificadores y el golden de resultados de órdenes.

**Verificación final: 1 226 pruebas aprobadas, 1 omitida y 2 advertencias en 72,25 s, con salida 0 y limpieza temporal completada.** Se añadieron 265 casos respecto del cierre de prioridades medias. La ejecución completa mediante [validar_medias.py](C:/Users/USUARio/Documents/kalix/auditoria_2026-10-01/validar_medias.py) usó almacenamiento temporal, carga de `.env` desactivada, Qt fuera de pantalla y colaboradores simulados. La omisión sigue correspondiendo a permisos para crear enlaces simbólicos en Windows; las advertencias son aifc/audioop en SpeechRecognition.

Los **100 archivos Python actuales y KALIX.spec** compilan en memoria; `git diff --check` no detecta errores de formato. Las colisiones de archivos se probaron con temporales y rename real en Windows; ffmpeg, entradas de teclado/ratón, comandos, envíos y servicios se simularon. No se construyó un ejecutable nuevo ni se verificó hardware físico o cuentas reales. No se crearon commits y PLAN_GESTOS.md conserva los cambios previos del usuario.

## Alcance y comprobaciones

- Revisión de los 45 módulos Python principales, tres herramientas y tres scripts generados; contraste con los 30 archivos Python de pruebas. Se revisaron integración Qt, despacho de comandos, voz, IA, memoria, Google, archivos, terminal, macros, piloto, hardware, cámara, gestos y configuración.
- Los **81 archivos Python originales**, con **30 161 líneas**, pasaron análisis y compilación sintáctica en memoria. Se inspeccionó KALIX.spec y se comprobaron los tres bloques JavaScript de los prototipos HTML: sintaxis válida.
- Suite existente: **728 pruebas aprobadas**, dos advertencias, en 58,31 s, con Python 3.11.9 del entorno virtual. Comando: `.\venv\Scripts\python.exe -m pytest tests/ -q -p no:cacheprovider`. Las advertencias proceden de dependencias que usan aifc/audioop; no se consideran fallos actuales de Python 3.11.
- Se hicieron reproducciones adicionales con AST, dependencias simuladas y archivos/bases temporales. No se ejecutaron los ejemplos de terminal, entradas de teclado/ratón, apagados, conversiones, envíos o borrados contra datos reales.
- Durante la auditoría inicial no se modificaron módulos de KALIX ni pruebas existentes. Se añadieron este informe y el arnés de evidencia de audio/visión. PLAN_GESTOS.md tenía cambios previos, que se conservaron. Las correcciones autorizadas posteriormente se detallan en la tabla anterior.

Una revisión no puede garantizar que no quede ningún error oculto. No se probaron cámara/micrófono/hardware físicos, cuentas OAuth, proveedores reales, servicios externos ni una compilación .exe nueva. Los puntos de empaquetado describen el spec y el flujo frozen actuales. Se excluyeron copias históricas (_backup_pre_upgrade/backups), build/dist y código de dependencias como objetivos de corrección; algunas dependencias se leyeron para comprobar contratos. No se leyó .env, credenciales, tokens ni contenido de las bases de usuario.

## Hallazgos originales de prioridad alta — todos corregidos

| ID | Hallazgo |
| --- | --- |
| K01 | Encadenamiento con `&` evita la seguridad estricta |
| K02 | Comandos que modifican sistema clasificados como solo consulta |
| K10 | Crear un archivo destruye el contenido del homónimo existente |
| K11 | Mover un archivo destruye un archivo existente en destino |
| K12 | Conversión multimedia sobrescribe el archivo de destino |
| K17 | Detener el piloto no cancela la macro en curso |
| K52 | cada macro programada se reproduce dos veces |
| K55 | decir cancelar durante el aviso de confirmación deja la acción armada |
| K56 | el freno de emergencia conserva pendientes de terminal y correo |
| K60 | guardar seguridad y privacidad en el Panel deja al núcleo con valores anteriores |
| K66 | preguntar por una acción puede ejecutarla |

## Acciones, archivos y automatización

### K01 — P1: Encadenamiento con `&` evita la seguridad estricta — corregido

[terminal_agent.py:130-144](C:/Users/USUARio/Documents/kalix/terminal_agent.py:130). La detección reconoce `&&`, `||`, `;` y `|`, pero omite el separador simple `&` de CMD. `dir & copy a.txt b.txt` se clasifica `SEGURO` y `ejecutar()` devuelve `ok` en modo estricto. `_ejecutar_real()` usa `shell=True` (227), por lo que el segundo comando puede escribir o ejecutar código. Prueba: AST/mocks devolvió `('SEGURO', 'comando de solo consulta'), ok`; no se ejecutó el comando.

### K02 — P1: Comandos que modifican sistema clasificados como solo consulta — corregido

[terminal_agent.py:56-61,142-144](C:/Users/USUARio/Documents/kalix/terminal_agent.py:56). La lista considera seguros `date`, `time`, `route`, `arp` y `chcp` sin examinar argumentos. `date 01-01-2026`, `time 00:00`, `route delete 0.0.0.0` y `arp -d *` pasan como `SEGURO` y llegan al ejecutor en modo estricto. Si el proceso dispone de permisos, alteran reloj o red. Prueba: clasificador y ejecutor ficticio confirmaron los cuatro casos.

### K03 — P2: Confirmaciones pendientes eluden un cambio posterior a estricto — corregido

[terminal_agent.py:201-203,295-299](C:/Users/USUARio/Documents/kalix/terminal_agent.py:201). Tras `ejecutar('del temporal.txt')` en modo normal y cambiar a estricto, `confirmar()` invoca directamente `_ejecutar_real` sin comprobar la política nueva. Prueba: ejecutor simulado recibió `del temporal.txt` estando `nivel_seguridad='estricto'`.

### K04 — P2: Cambio a directorio relativo usa el directorio del proceso — corregido

[terminal_agent.py:274](C:/Users/USUARio/Documents/kalix/terminal_agent.py:274). `cambiar_directorio('..')` resuelve con `os.path.abspath` en vez de `self.directorio`. Estando el agente en `kalix_scripts`, devuelve `C:\Users\USUARio\Documents` cuando debería volver a `C:\Users\USUARio\Documents\kalix`. Prueba: `os.path.isdir` simulado; no hubo acceso a archivos externos.

### K05 — P2: La validación acepta código que no compila — corregido

[dev_agent.py:90-94](C:/Users/USUARio/Documents/kalix/dev_agent.py:90) y consumidores `100,233,259`. `ast.parse('return 1')` devuelve éxito, pero `compile(...,'exec')` da `SyntaxError: 'return' outside function`. También ocurre con `break` fuera de bucle. `self_edit` puede sobrescribir un módulo funcional con código que no puede importarse y la segunda verificación vuelve a aceptarlo. Prueba: `validar_sintaxis('return 1') == (True,'Sintaxis correcta.')`, frente a error de `compile`.

### K06 — P2: Se anuncia restauración aunque restaurar haya fallado — corregido

[dev_agent.py:250-252,264-268](C:/Users/USUARio/Documents/kalix/dev_agent.py:250). Ambas ramas ignoran el booleano de `_restaurar_desde` y aseguran que se restauró/no se perdió nada. Prueba: escritura simulada lanzó `OSError`, restaurador devolvió `False` y `self_edit` respondió `Restauré la versión anterior`. Riesgo: original truncado/corrupto y usuario sin aviso correcto.

### K07 — P2: Restaurar una copia puede borrarla antes de usarla — corregido

[dev_agent.py:310-318](C:/Users/USUARio/Documents/kalix/dev_agent.py:310), poda `211-212`. Con diez backups, seleccionar el más antiguo y respaldar el estado actual provoca que `_podar_backups` borre el backup seleccionado. La restauración falla porque su origen ya no existe. Prueba: filesystem enteramente simulado, `restaurar_backup('mock.py',9)` borró la copia elegida y devolvió error.

### K08 — P2: Las copias del mismo segundo no se ordenan cronológicamente — corregido

[dev_agent.py:192-194,207-212,294](C:/Users/USUARio/Documents/kalix/dev_agent.py:192). Los sufijos `_1`, `_2`, ... `_10` se comparan como texto. Al tener diez sufijos, `listar_backups()[0]` devuelve `_9` por delante de `_10`, por lo que restauración por defecto recupera una versión anterior; la poda también puede descartar versiones más nuevas. Prueba: listado simulado `_1.._10`, resultado inicial `_9`.

### K09 — P2: Restaurar ignora el fallo de la copia preventiva — corregido

[dev_agent.py:315-318](C:/Users/USUARio/Documents/kalix/dev_agent.py:315). `crear_backup(destino)` puede devolver `None`, pero se continúa sobrescribiendo el estado actual. A diferencia de `self_edit` (241-243), se pierde el estado previo aunque no exista una copia válida para deshacer. Confirmación por flujo de código; no se invocó ninguna copia real.

### K10 — P1: Crear un archivo destruye el contenido del homónimo existente — corregido

[file_controller.py:41-43](C:/Users/USUARio/Documents/kalix/file_controller.py:41). `open(...,'w')` trunca archivos existentes sin comprobación ni backup. El manejador de voz llama directamente ( [kalix_neural.py:2311](C:/Users/USUARio/Documents/kalix/kalix_neural.py:2311) ). Prueba con filesystem en un diccionario: `notas.txt='IMPORTANTE'` pasó a `'REEMPLAZADO'` y se informó `creado`.

### K11 — P1: Mover un archivo destruye un archivo existente en destino — corregido

[file_controller.py:84-85](C:/Users/USUARio/Documents/kalix/file_controller.py:84). `os.replace` sobrescribe el homónimo en la carpeta destino sin aviso ni copia. El manejador llama directamente ([kalix_neural.py:2339](C:/Users/USUARio/Documents/kalix/kalix_neural.py:2339)). Prueba con filesystem simulado: destino `'OTRO IMPORTANTE'` fue reemplazado por contenido `'NUEVO'`.

### K12 — P1: Conversión multimedia sobrescribe el archivo de destino — corregido

[file_processor.py:28,35](C:/Users/USUARio/Documents/kalix/file_processor.py:28). La ruta se construye con el mismo nombre base y ffmpeg lleva `-y`; si ya existe `audio.mp3`, convertir `audio.wav` a mp3 lo sustituye sin comprobación/backup. Confirmación por argumentos de subprocess; no se ejecutó ffmpeg.

### K13 — P2: Búsqueda difusa puede actuar sobre otro archivo incluso dictando el nombre exacto — corregido

[file_reader.py:43-57](C:/Users/USUARio/Documents/kalix/file_reader.py:43) y consumidores CRUD/conversión. Se devuelve la primera coincidencia parcial sin priorizar igualdad ni detectar ambigüedad. Prueba con listas simuladas: al pedir `informe.docx`, devuelve `Desktop\viejo informe.docx` antes que `Documents\informe.docx`. Eliminar, renombrar, mover o convertir reciben esa ruta equivocada.

### K14 — P2: Carpeta de destino desconocida se convierte silenciosamente en Documentos — corregido

[file_controller.py:28](C:/Users/USUARio/Documents/kalix/file_controller.py:28) y mensaje de éxito `86`. Solicitar mover a `videos` o a una ruta no incluida escribe en Documentos y responde que lo movió al destino solicitado. Confirmación por función pura y caller; no se movieron archivos.

### K15 — P2: Eventos concurrentes pueden producir retardos negativos y dejar teclas presionadas — corregido

[macro_engine.py:72-76,182-190](C:/Users/USUARio/Documents/kalix/macro_engine.py:72). La cola se procesa en orden de inserción, no por timestamp. Un callback obtiene su timestamp y queda suspendido antes de `put`, permitiendo que otro se inserte primero. Prueba: timestamps `10.2` (press ctrl) y `10.1` (release ctrl) generan `[0.2,-0.1]`; la liberación se omite por error de sleep y el controlador ficticio conserva `ctrl` presionado.

### K16 — P2: La reproducción no libera teclas/botones que quedaron abiertos — corregido

[macro_engine.py:173-210](C:/Users/USUARio/Documents/kalix/macro_engine.py:173). Una grabación detenida mientras se mantiene una tecla/botón o una liberación fallida deja un `press` sin `release`; no se lleva registro ni se hace limpieza final. La misma prueba del punto 15 dejó `{'ctrl'}` retenido. Esto hace que las teclas físicas siguientes puedan convertirse en atajos inesperados.

### K17 — P1: Detener el piloto no cancela la macro en curso — corregido

[autopilot_engine.py:72,85-89](C:/Users/USUARio/Documents/kalix/autopilot_engine.py:72), [macro_engine.py:176-200](C:/Users/USUARio/Documents/kalix/macro_engine.py:176). `detener` solo cambia `activo`; `_reproducir` continúa todos los eventos del ciclo y los sleeps sin consultarlo. Prueba con reproducción simulada: se llamó `detener` en el primer evento, se anunció detenido y se ejecutó el segundo evento después. El freno global llama al mismo detener ([kalix_neural.py:3075-3078](C:/Users/USUARio/Documents/kalix/kalix_neural.py:3075)), por lo que también deja continuar el ciclo. La ventana solo detiene grabación, no reproducción ([kalix_window.py:1224-1229](C:/Users/USUARio/Documents/kalix/kalix_window.py:1224)). No hubo entrada real.

### K18 — P2: Parar y reiniciar antes de que termine el hilo antiguo reactiva ese hilo — corregido

[autopilot_engine.py:38,48,71-82](C:/Users/USUARio/Documents/kalix/autopilot_engine.py:38). El estado `activo` y `ciclos_completados` se comparte entre generaciones y no se espera al hilo anterior. Prueba con Thread simulado: durante el primer ciclo antiguo se llamó detener e iniciar nuevo; el bucle antiguo ejecutó otro ciclo y su finally puso `activo=False` pese a `macro_actual='nuevo'`. En hilos reales puede duplicar ciclos o detener el piloto nuevo.

### K19 — P2: Dictado de caracteres españoles se pierde silenciosamente — corregido

[system_controller.py:296,381](C:/Users/USUARio/Documents/kalix/system_controller.py:296). Se usa `pyautogui.write`, cuyo backend instalado solo registra ASCII ([venv/Lib/site-packages/pyautogui/_pyautogui_win.py:244-247](C:/Users/USUARio/Documents/kalix/venv/Lib/site-packages/pyautogui/_pyautogui_win.py:244)) y `_keyDown` ignora caracteres sin mapping (264-265). `á`, `é`, `ñ`, etc. desaparecen del texto y la búsqueda de Spotify mientras se informa éxito. Prueba: extracción AST de `_keyDown` real con mapping ASCII devuelve antes de cualquier API para `á` y `ñ`.

### K20 — P2: Apagado, reinicio, suspensión y cierre de sesión reportan éxito aun cuando Windows devuelve error — corregido

[system_controller.py:615-616,626-630,637-641,658-659](C:/Users/USUARio/Documents/kalix/system_controller.py:615). Se ignora `returncode`. Prueba: `_run_oculto` simulado devolvió código 1 y `Access denied`; se respondió `Apagado programado`, `Reinicio programado` y `Cerrando sesión`. El problema puede aparecer por permisos o un apagado ya programado.

### K21 — P2: Nombrar un navegador explícito junto a la palabra navegador usa el predeterminado — corregido

[system_controller.py:211-212,252-257](C:/Users/USUARio/Documents/kalix/system_controller.py:211). `abrir_programa('navegador firefox')` abre el predeterminado y `cerrar_programa('navegador chrome')` puede cerrar Brave si ese es el predeterminado. Prueba con default ficticio Brave: apertura devolvió DEFAULT y cierre generó la lista `taskkill /F /IM brave.exe /T` (sin ejecutar).

### K22 — P2: Dos videos distintos con igual título colisionan en el mismo archivo — corregido

[media_downloader.py:63,76](C:/Users/USUARio/Documents/kalix/media_downloader.py:63). El template no incluye ID; dos URLs con título y extensión iguales usan la misma ruta. El yt-dlp instalado trata videos existentes como ya descargados por defecto ([YoutubeDL.py:3473-3477](C:/Users/USUARio/Documents/kalix/venv/Lib/site-packages/yt_dlp/YoutubeDL.py:3473) usa `default_overwrite=False`), por lo que puede informar descarga completa del segundo dejando el primero. Prueba de opciones: dos URLs ficticias generaron `Downloads\Titulo repetido.mp4`.

### K23 — P2: La tabla ARP española se omite al decodificar salida OEM como UTF-8 — corregido

[kalix_scan_ip.py:115,119](C:/Users/USUARio/Documents/kalix/kalix_scan_ip.py:115). En la salida de Windows cp850/cp1252, `dinámico` se convierte en `din�mico`, por lo que no pasa ninguno de los dos filtros. Prueba con texto ARP cp850 decodificado con las opciones existentes y subprocess simulado: `scan_network()` devolvió lista vacía pese al vecino presente. Condicional al encoding OEM usado por esos comandos de Windows; la documentación del propio terminal reconoce ese encoding ([terminal_agent.py:232-235](C:/Users/USUARio/Documents/kalix/terminal_agent.py:232)).

### K24 — P2: Dividir pantalla informa éxito aunque el movimiento falle — corregido

[native_ui.py:262-269](C:/Users/USUARio/Documents/kalix/native_ui.py:262). Solo se propaga `No encontré`; `No pude mover esa ventana` se ignora. Prueba: ambos `mover_ventana` simulados devolvieron fallo y se respondió `las dos ventanas están lado a lado`.

### K25 — P3: La degradación sin pywin32 falla en minimizar/maximizar/restaurar — corregido

[native_ui.py:190,193,196](C:/Users/USUARio/Documents/kalix/native_ui.py:190). Estos métodos evalúan `win32con` antes de llegar a la comprobación de disponibilidad del helper. Si falla la importación opcional (15-21), se obtiene `NameError` en vez de respuesta controlada. Prueba AST con `_WIN32_DISPONIBLE=False`: minimizar lanzó `NameError: name 'win32con' is not defined`.

### K26 — P2: Texto legítimo que contiene Error se confunde con un fallo — corregido

[student_mode.py:99](C:/Users/USUARio/Documents/kalix/student_mode.py:99) (también OCR 109). El protocolo de error se identifica con cualquier prefijo `Error`, no solo `Error_Archivo:`, `Error_Lectura:` y `Error_Formato:`. Prueba: contenido simulado `Error experimental de medición: 0.2` devolvió `(False, contenido)` y no se consultó a la IA.

También afecta al resumen ordinario de archivos ([kalix_neural.py:2360](C:/Users/USUARio/Documents/kalix/kalix_neural.py:2360)) y de pantalla ([kalix_neural.py:2155](C:/Users/USUARio/Documents/kalix/kalix_neural.py:2155)), que rechazan Error en cualquier posición, no solo al principio. Una nota como «Esta sección explica el Error experimental» es contenido válido y se responde que no pudo leerse. Se agrupan porque comparten el protocolo de errores basado en buscar texto dentro del propio contenido.

### K27 — P3: La limpieza de markdown altera respuestas académicas válidas — corregido

[student_mode.py:126](C:/Users/USUARio/Documents/kalix/student_mode.py:126). Se eliminan todos los `_`, `#`, `*` y backticks aun cuando forman parte de fórmula, identificador o contenido literal. Prueba: respuesta simulada `x_1 = #42` se convirtió en `x1 = 42`. Puede corromper ejercicios/programación en modo estudiante.

### K28 — P3: El analizador de código no muestra sus funciones — corregido

[dev_agent.py:362-376](C:/Users/USUARio/Documents/kalix/dev_agent.py:362). Se recopila una lista `funciones`, pero nunca se añade al resultado; además no se asignan padres a los nodos, por lo que el filtro de 362 también mete métodos/nested functions. Un archivo que solo declara `def f(): ...` produce únicamente encabezado (sin f). Confirmación por código; no se leen archivos fuera del proyecto.

### K29 — P2: RGB informa color/apagado aunque el modo del dispositivo no permite escribir colores — corregido

[rgb_controller.py:73-78,91-96](C:/Users/USUARio/Documents/kalix/rgb_controller.py:73). Si un dispositivo no tiene modo `direct`, se ignora el error y se continúa en el modo actual. El `Device.set_color` instalado de OpenRGB ([venv/Lib/site-packages/openrgb/orgb.py:277-281](C:/Users/USUARio/Documents/kalix/venv/Lib/site-packages/openrgb/orgb.py:277)) solo escribe en modos `MODE_SPECIFIC` o `PER_LED`; en `NONE`/`RANDOM` no hace nada. Prueba: función real extraída con AST y dispositivo simulado en `ModeColors.NONE`, sin modo direct: ambos comandos respondieron éxito sin ejecutar ninguna escritura de color. El apagado puede dejar la iluminación encendida; se necesita elegir un modo compatible por dispositivo o avisar el fallo.

### K30 — P2: La API save_script permite salir de su carpeta y sobrescribir módulos protegidos — corregido

- Ubicación: [dev_agent.py:104-107](C:/Users/USUARio/Documents/kalix/dev_agent.py:104); caller actual [kalix_neural.py:2275](C:/Users/USUARio/Documents/kalix/kalix_neural.py:2275).
- Disparador de API: un caller proporciona un nombre `../kalix_window.py` o una ruta absoluta.
- Causa y efecto: se combina el nombre sin validar su confinamiento y se abre con w; se puede sobrescribir un módulo fuera de scripts sin protección de críticos ni backups de self_edit.
- Evidencia: inspección de la API y resolución de rutas; no se escribió ningún archivo de aplicación.
- Alcance: el único caller actual localizado usa el nombre fijo script_autonomo.py. Es un defecto del contrato de la API implementada; no se afirma que la voz actual admita elegir una ruta arbitraria.

## Servicios, memoria y comunicaciones

### K31 — P2: guardar desde otra instancia revierte preferencias anteriores — corregido

- Ubicación principal: [config_manager.py:200-204](C:/Users/USUARio/Documents/kalix/config_manager.py:200), [config_manager.py:231-236](C:/Users/USUARio/Documents/kalix/config_manager.py:231), [config_manager.py:246-250](C:/Users/USUARio/Documents/kalix/config_manager.py:246).
- Ruta concreta: Window y Neural construyen ConfigManager distintos ([kalix_window.py:163](C:/Users/USUARio/Documents/kalix/kalix_window.py:163), [kalix_neural.py:199](C:/Users/USUARio/Documents/kalix/kalix_neural.py:199)). Cambiar carpeta de descargas por voz guarda en el de Neural ([kalix_neural.py:2542](C:/Users/USUARio/Documents/kalix/kalix_neural.py:2542)); cerrar la ventana guarda su tamaño usando el de Window ([kalix_window.py:988](C:/Users/USUARio/Documents/kalix/kalix_window.py:988)) y reescribe la copia antigua del archivo completo.
- Efecto: se pierde la carpeta elegida; el mismo patrón puede revertir otras preferencias guardadas por una instancia diferente.
- Repro ejecutada: primera instancia `set('Paths','download_folder','C:/new-downloads')`; segunda instancia `set_many({'GUI':{'window_width':1111}})`; una tercera instancia lee `download_folder == ''`.

### K32 — P2: content nulo válido de OpenRouter rompe el respaldo — corregido

- Ubicación: [llm_router.py:479](C:/Users/USUARio/Documents/kalix/llm_router.py:479), manejo del router [llm_router.py:658-681](C:/Users/USUARio/Documents/kalix/llm_router.py:658).
- Disparador: HTTP 200 con `choices[0].message.content == null`.
- Efecto: `.strip()` levanta AttributeError, no ErrorLLM; generate aborta sin probar otros proveedores.
- Repro ejecutada: respuesta HTTP simulada con content None; `AttributeError`, llamadas al fallback Ollama: 0.
- Contrato primario: [Referencia oficial de OpenRouter](https://openrouter.ai/docs/api_reference/overview) declara `NonStreamingChoice.message.content: string | null`.

### K33 — P2: respuesta ilegible de Ollama evita el respaldo — corregido

- Ubicación: [llm_router.py:591](C:/Users/USUARio/Documents/kalix/llm_router.py:591); `generate()` solo atrapa ErrorLLM en `658-681`.
- Disparador: `/api/generate` contesta HTTP 200 con cuerpo JSON ilegible (por ejemplo servicio/proxy configurado incorrectamente).
- Efecto: `res.json()` propaga ValueError y se pierde el proveedor alternativo disponible. OpenRouter sí convierte ese fallo en ErrorProveedor (`470-473`).
- Repro ejecutada: respuesta HTTP 200 cuyo `.json()` levanta ValueError; generate levanta ValueError; Gemini de respaldo recibió 0 llamadas.

### K34 — P2: reintentar un proveedor alternativo usa el modelo del principal — corregido

- Ubicación: [llm_router.py:645](C:/Users/USUARio/Documents/kalix/llm_router.py:645), [llm_router.py:727](C:/Users/USUARio/Documents/kalix/llm_router.py:727); contraste con [llm_router.py:653-654](C:/Users/USUARio/Documents/kalix/llm_router.py:653).
- Disparador: `generate(..., model='gemini-only')`, fallo del principal, OpenRouter alternativo responde 429 y se reintenta antes de Ollama.
- Efecto: al alternativo se manda un modelo de otro proveedor; un rescate que habría funcionado falla por modelo inexistente y el proveedor queda en cuarentena 15 minutos.
- Repro ejecutada: llamadas `[('gemini','gemini-only'), ('openrouter',None), ('openrouter','gemini-only'), ('ollama',None)]`; resultado local en vez del rescate OpenRouter.
- Alcance: afecta llamadas de la API con `model` explícito; las llamadas actuales de la interfaz suelen omitirlo.

### K35 — P2: caída de un único servicio de nube se confunde con falta total de Internet — corregido

- Ubicación: [llm_router.py:454-455](C:/Users/USUARio/Documents/kalix/llm_router.py:454), [llm_router.py:628-632](C:/Users/USUARio/Documents/kalix/llm_router.py:628), [llm_router.py:664-669](C:/Users/USUARio/Documents/kalix/llm_router.py:664).
- Disparador: timeout o error de conexión únicamente con el servidor OpenRouter o Gemini, mientras el otro sigue accesible.
- Efecto: se salta el otro proveedor de nube, aunque auto_fallback está activo; puede fallar toda la consulta o degradarse innecesariamente a Ollama.
- Repro ejecutada: OpenRouter simula timeout del endpoint y Gemini disponible; lista de proveedores intentados `['openrouter']`, excepción SinConexion. La política está escrita explícitamente, pero infiere indisponibilidad de toda la red a partir de un solo endpoint.

### K36 — P2: «olvida X» puede borrar un recuerdo sin relación con X — corregido

- Ubicación: [kalix_memory.py:190-201](C:/Users/USUARio/Documents/kalix/kalix_memory.py:190); exposición directa al usuario [kalix_neural.py:1751-1759](C:/Users/USUARio/Documents/kalix/kalix_neural.py:1751).
- Disparador: pedir olvidar algo nunca guardado cuando existe al menos un recuerdo.
- Efecto: la búsqueda devuelve el vecino más cercano aun cuando no sea pertinente; se borra sin umbral de similitud ni revisión previa. Con un único recuerdo siempre borra ese recuerdo.
- Repro ejecutada: consulta de un nombre de gato nunca guardado y único documento «mi direccion es Calle A»; devolvió `(True, 'Olvidé este recuerdo: mi direccion es Calle A')` y llamó delete con su ID.
- Límite de interpretación: el docstring describe literalmente borrar el vecino más cercano; el defecto es el comportamiento destructivo de la orden expuesta «olvida que ...», que no comprueba que lo solicitado exista.

### K37 — P2: un intento inválido de preparar otro mensaje deja activo el anterior — corregido

- Ubicación: [comms_manager.py:102-120](C:/Users/USUARio/Documents/kalix/comms_manager.py:102), asignación solo al final en `122-128`.
- Disparador: preparar correo A válido, intentar reemplazarlo por correo B con destinatario no encontrado o cuerpo vacío, y decir «confirmar envío».
- Efecto: tras informar que B no puede prepararse, la confirmación consume y envía A (el único borrador anterior), aunque el último intento trataba de otro destinatario/mensaje.
- Repro ejecutada (sin enviar): primer preparar_envio devuelve True; segundo inválido devuelve False; `hay_borrador_pendiente()` sigue True y destino guardado es el anterior.

### K38 — P2: Calendar anuncia la hora del huso recibido en vez de la hora del usuario — corregido

- Ubicación: [google_agent.py:215-216](C:/Users/USUARio/Documents/kalix/google_agent.py:215).
- Disparador: evento con start.dateTime en UTC u otro huso distinto del local.
- Efecto: strftime se aplica directamente a la fecha con ese offset sin astimezone(); un evento `2026-10-01T15:00:00Z` se anuncia a las 03:00 PM en Lima, cuando corresponde a las 10:00 AM.
- Repro ejecutada con calendario simulado: «meeting (Thursday 01 a las 03:00 PM)».

### K39 — P2: Drive no escapa comillas ni barras inversas de los nombres — corregido

- Ubicación: [google_agent.py:281](C:/Users/USUARio/Documents/kalix/google_agent.py:281).
- Disparador: buscar nombre con apóstrofo, por ejemplo `O'Brien`.
- Efecto: construye una expresión q mal formada y la API rechaza la búsqueda; un nombre con sintaxis también puede alterar el filtro.
- Repro ejecutada: q enviada al cliente simulado `name contains 'O'Brien' and trashed = false`.
- Contrato primario: [Términos oficiales de búsqueda de Drive](https://developers.google.com/workspace/drive/api/guides/ref-search-terms) exige escapar las comillas simples de los valores.

### K40 — P3: la tarea semanal sin día se ejecuta cada día — corregido

- Ubicación: [kalix_scheduler.py:55-57](C:/Users/USUARio/Documents/kalix/kalix_scheduler.py:55); valor por defecto [kalix_database.py:153](C:/Users/USUARio/Documents/kalix/kalix_database.py:153) y esquema [kalix_database.py:47](C:/Users/USUARio/Documents/kalix/kalix_database.py:47).
- Disparador de API: agregar_tarea(..., repeticion='semanal') omitiendo dia_semana.
- Efecto: se guarda -1 y `_toca_hoy()` devuelve True todos los días; el comentario promete usar el día de creación, pero nunca lo calcula.
- Repro ejecutada: siete fechas consecutivas con repeticion='semanal', dia_semana=-1 devolvieron siete True.
- Alcance: no hay ruta actual de interfaz/voz que cree tareas recurrentes; la ruta [kalix_neural.py:1923-1924](C:/Users/USUARio/Documents/kalix/kalix_neural.py:1923) siempre usa una_vez. Es un fallo del contrato de la API ya implementada.

### K41 — P3: eventos de día completo se anuncian como citas a medianoche — corregido

- Ubicación: [google_agent.py:211-216](C:/Users/USUARio/Documents/kalix/google_agent.py:211).
- Disparador: Calendar devuelve `start.date` para un evento de día completo.
- Efecto: fromisoformat convierte la fecha sin hora a medianoche y la respuesta anuncia «a las 12:00 AM» en vez de reconocer todo el día.
- Repro ejecutada: evento con `start={'date':'2026-10-01'}` -> «all day (Thursday 01 a las 12:00 AM)».

### K42 — P3: resumen Gmail presenta el máximo mostrado como cantidad total y busca fuera del Inbox — corregido

- Ubicación: [google_agent.py:341-351](C:/Users/USUARio/Documents/kalix/google_agent.py:341).
- Disparador: más de cinco correos no leídos, o correos no leídos archivados de categoría principal.
- Efecto: `maxResults=5` limita el resultado, pero se anuncia «Tienes 5 correos sin leer» aunque haya más; la búsqueda `is:unread category:primary` carece de `in:inbox`, por lo que tampoco coincide con la bandeja principal prometida por el método.
- Repro ejecutada: respuesta simulada con cinco resultados, `resultSizeEstimate=50` y nextPageToken; anuncia «Tienes 5 correos sin leer».

### K43 — P2: verify_env emite veredictos que contradicen su comprobación del router — corregido

- Ubicación: [verify_env.py:209-214](C:/Users/USUARio/Documents/kalix/verify_env.py:209), [verify_env.py:234-244](C:/Users/USUARio/Documents/kalix/verify_env.py:234), [verify_env.py:252-263](C:/Users/USUARio/Documents/kalix/verify_env.py:252).
- Disparador: variable OLLAMA_URL/API_KEY existe pero router no tiene proveedores activos, o env omite OLLAMA_URL y Ollama está disponible con la URL por defecto del router.
- Efecto: usa únicamente hay_algun_cerebro basado en existencia de variables, ignora activos/errores del router para su veredicto final y devuelve 0 aun cuando anuncia que no hay cerebro.
- Repros ejecutadas con todo simulado: env OLLAMA_URL definido y activos=[] -> primero «Ningún proveedor ... disponible», después «ENTORNO COMPLETO Y FUNCIONAL» y exit 0; env vacío y activos=['ollama'] -> anuncia «KALIX no tiene ningún cerebro de IA» y exit 0.

## Voz, visión y detección de manos

### K44 — P2: Audio de palabra de activación con frecuencia incorrecta — corregido

- Ubicación principal: [voice_engine.py:1264-1268](C:/Users/USUARio/Documents/kalix/voice_engine.py:1264).
- Referencias: construcción de micrófono [voice_engine.py:209](C:/Users/USUARio/Documents/kalix/voice_engine.py:209), `335`, `346`; formato esperado [wake_word.py:44-45](C:/Users/USUARio/Documents/kalix/wake_word.py:44), `108-118`.
- Disparador: activar palabra de activación con un micrófono cuya tasa predeterminada sea 44,1 o 48 kHz.
- Defecto: los micrófonos se construyen sin `sample_rate`; SpeechRecognition usa `defaultSampleRate` del dispositivo. `_esperar_palabra_clave` manda directamente los bytes del stream al detector que interpreta PCM como 16 kHz. No convierte la frecuencia ni adapta los 1280 samples.
- Efecto: el modelo recibe voz con duración y frecuencias deformadas; la palabra de activación puede no reconocerse aunque el motor ordinario de transcripción funcione. Whisper sí convierte a 16 kHz en `1177`, pero esa conversión ocurre después de la puerta.
- Evidencia local de dependencia: [venv/Lib/site-packages/speech_recognition/__init__.py:71-93](C:/Users/USUARio/Documents/kalix/venv/Lib/site-packages/speech_recognition/__init__.py:71) selecciona `defaultSampleRate` cuando no hay tasa explícita; [venv/Lib/site-packages/openwakeword/model.py:488](C:/Users/USUARio/Documents/kalix/venv/Lib/site-packages/openwakeword/model.py:488) documenta entrada PCM de 16 kHz.
- Reproducción: una señal de 1500 Hz a 48 kHz entra intacta; el detector a 16 kHz la interpreta como 500 Hz (`unchanged_pcm=True`).

### K45 — P2: Apagado de TTS deja un hilo bloqueado y el candado tomado — corregido

- Ubicación principal: [voice_engine.py:965-969](C:/Users/USUARio/Documents/kalix/voice_engine.py:965).
- Referencias: espera sin timeout [voice_engine.py:889-892](C:/Users/USUARio/Documents/kalix/voice_engine.py:889), candado `878`; llamada de UI [kalix_window.py:1997](C:/Users/USUARio/Documents/kalix/kalix_window.py:1997).
- Disparador: cerrar/reiniciar KALIX mientras `speak_blocking` está esperando la generación de audio por red.
- Defecto: `shutdown()` detiene el event loop, pero no cancela ni resuelve la corutina pendiente ni el `Future` en que espera `speak_blocking`. Detener el loop no concluye dicho Future.
- Efecto: el hilo de habla queda permanentemente dentro de `future.result()`, manteniendo `_audio_lock`; otras solicitudes pendientes en ese motor tampoco pueden continuar. La limpieza de `speak_blocking` no se ejecuta. El apagado del loop devuelve normalmente, por lo que la fuga queda oculta.
- Reproducción: corutina simulada pendiente, seguida de `shutdown()`: `tts_running=False`, `speaker_blocked=True`, `audio_lock_held=True`. Se reanudó el loop y canceló la tarea únicamente para limpiar la prueba.
- Límite: esto confirma hilo/candado pendientes. El bloqueo adicional de la ventana por `NeuralThread.stop()` lo revisa el auditor principal por separado.

### K46 — P2: Calibración contra la propia voz puede aprobar una medida sin haber sonado — corregido

- Ubicación principal: [voice_engine.py:521-535](C:/Users/USUARio/Documents/kalix/voice_engine.py:521).
- Referencias: `speak_blocking` pone `is_speaking=True` antes de generar audio en `882-892`; reproducción real empieza en `906-908`.
- Disparador: calibrar contra la propia voz y que la generación MP3 falle o se demore mucho.
- Defecto: la calibración interpreta `is_speaking` como prueba de reproducción real, aunque también significa que el audio se está generando. Empieza a recoger niveles durante el silencio de la generación y considera éxito si hay cualquier nivel capturado.
- Efecto: un fallo completo del TTS puede devolver un umbral aparentemente válido obtenido del ruido ambiente. Una generación larga también contamina el percentil del eco. El ajuste no mide lo anunciado.
- Reproducción: el generador simulado esperó 150 ms y lanzó excepción sin reproducción. El método devolvió `{'ruido': 40.0, 'eco': 40.0, 'propuesto': 300}` en vez del error «no llegué a sonar».
- Cobertura existente: `tests/test_calibrar_contra_mi_voz.py` simula un habla que solo marca `is_speaking` al sonar, de modo que no reproduce la semántica del método real.

### K47 — P2: Suscripción a cámara durante su cierre queda sin cámara — corregido

- Ubicación principal: [vision_engine.py:119-133](C:/Users/USUARio/Documents/kalix/vision_engine.py:119).
- Referencias: inicio de suscripción `106-115`.
- Disparador: quitar al último consumidor y suscribir otro mientras el hilo anterior termina una lectura y `cancelar()` espera su `join`.
- Defecto: `cancelar()` decide que no hay consumidores bajo el candado, pero marca parada y espera fuera de él. La nueva suscripción ve un hilo aún vivo y no crea otro. El cierre borra `_hilo` y `_marco` sin revisar los consumidores que llegaron entretanto.
- Efecto: existe un consumidor inscrito que recibe `None` para siempre y no tiene hilo de captura. Un cambio entre centinela y gestos puede dejar al nuevo consumidor sin visión.
- Reproducción determinista: captura bloqueada simulada, cerrar consumidor `old`, suscribir `new` antes de terminar la lectura, soltar lectura. Resultado: `subscribers=['new']`, `camera_active=False`, `frame=None`.
- No depende de agotar los 3 segundos de timeout ni de abrir un dispositivo real.

### K48 — P2: Gestos se anuncian activos cuando no hay cámara operativa — corregido

- Ubicación principal: [gestos_camara.py:179-187](C:/Users/USUARio/Documents/kalix/gestos_camara.py:179).
- Referencias: `CamaraCompartida` informa error de apertura en [vision_engine.py:189-193](C:/Users/USUARio/Documents/kalix/vision_engine.py:189); activación visible en [kalix_neural.py:2016-2017](C:/Users/USUARio/Documents/kalix/kalix_neural.py:2016), `2003-2006`.
- Disparador: pedir activar gestos con cámara desconectada, ocupada o inaccesible.
- Defecto: el bucle marca `_resuelto` inmediatamente después de suscribirse al bus. La suscripción arranca la cámara de manera asíncrona y todavía no acredita que haya abierto ni entregado un fotograma. El bucle trata `None` como espera normal indefinida y no consulta `camara.error`.
- Efecto: `arrancar()` vuelve con éxito, KALIX anuncia gestos activados y el hilo permanece activo sin poder detectar manos. El error del bus no se refleja en `BucleDeGestos.error`. La misma ausencia de propagación afecta a una cámara que deja de dar imagen durante el uso.
- Reproducción: capturador simulado con `isOpened=False`: `arrancar_returned=True`, `gesture_active=True`, `gesture_error=None`, `camera_error='No pude abrir la cámara 0.'`, `camera_active=False`.
- Causa distinta de K47: aquí falla apertura/lectura; en K47 falla coordinación entre bajas y altas de consumidores.

### K49 — P2: Umbrales del pellizco se miden en una geometría distinta de la usada para hacer clic — corregido

- Ubicación principal: [gestos_engine.py:96-102](C:/Users/USUARio/Documents/kalix/gestos_engine.py:96) y [gestos_camara.py:73](C:/Users/USUARio/Documents/kalix/gestos_camara.py:73).
- Referencias: medición guiada convierte coordenadas a píxeles en [herramientas/probar_gestos.py:525-527](C:/Users/USUARio/Documents/kalix/herramientas/probar_gestos.py:525); conversión `226-227`; umbrales sugeridos `615-623`; decisión de clic [gestos_engine.py:312-323](C:/Users/USUARio/Documents/kalix/gestos_engine.py:312).
- Disparador: usar cámara con imagen rectangular y una separación pulgar/índice orientada de forma diferente de la referencia muñeca/base del índice.
- Defecto: el runtime calcula distancias euclidianas con x e y normalizadas separadamente por ancho y alto. La sonda que originó los umbrales las calcula con píxeles. En una imagen rectangular esa transformación es anisotrópica: las razones no coinciden aunque se invoque la misma fórmula.
- Efecto: los valores de cierre/apertura medidos no se aplican en la misma escala; una mano que la medición considera aún abierta puede emitir clic y viceversa según orientación.
- Reproducción: misma mano en un marco 640×480, palma vertical y separación horizontal: razón en píxeles `0.60`, razón del runtime `0.45`; con cierre `0.48`, runtime emitió `['gesto_clic']`. No se movió cursor ni se ejecutó el clic.

### K50 — P2: Cambio de modelo Whisper durante su carga conserva el modelo anterior — corregido

- Ubicación principal: [voice_engine.py:316-321](C:/Users/USUARio/Documents/kalix/voice_engine.py:316).
- Referencias: carga bajo `_whisper_lock` `1049-1063`.
- Disparador: guardar un modelo/cómputo nuevo en el Panel mientras la primera transcripción está cargando el modelo anterior.
- Defecto: `aplicar_config()` invalida `_whisper` y actualiza sus parámetros sin adquirir el candado de carga. Una carga ya iniciada con los parámetros viejos publica su resultado después de esa invalidación.
- Efecto: la preferencia y los atributos dicen usar el modelo nuevo, pero todas las transcripciones siguientes retornan el modelo anterior porque `_whisper` ya no es `None`. El cambio no se aplica hasta otra invalidación o reinicio.
- Reproducción: construcción simulada de `small` pausada, `aplicar_config` cambia a `medium`, finaliza construcción. Resultado: `configured='medium'`, `actually_loaded='small'`.

### K51 — P2: Lecturas OCR simultáneas mezclan y borran sus capturas — corregido

- Ubicación principal: [vision_engine.py:340-351](C:/Users/USUARio/Documents/kalix/vision_engine.py:340).
- Referencias: ruta única de captura `232`, escritura `306-307`, borrado `332-338`; región también usa ruta fija por defecto en `318`, `356-370`.
- Disparador: lector continuo y comando de lectura de pantalla, o dos tareas visuales, ejecutándose a la vez en la misma instancia de `VisionEngine`.
- Defecto: cada captura de pantalla sobrescribe `self.temp_image_path` y cada `read_screen` borra ese mismo archivo al terminar; no existe exclusión durante captura/OCR/limpieza ni temporales propios de cada operación. Para regiones se repite el mismo patrón cuando no hay destino explícito.
- Efecto: una lectura puede reconocer otra pantalla/otra captura, y su limpieza puede impedir que otra tarea termine. Además la excepción de `readtext` en `read_screen` se propaga.
- Reproducción: lectura A capturó `SCREEN_A`; lectura B sobrescribió con `SCREEN_B` antes de OCR. A devolvió `SCREEN_B`, limpió archivo y B recibió `FileNotFoundError`.

## Integración, interfaz y empaquetado

### K52 — P1: cada macro programada se reproduce dos veces — corregido

- Ubicación: [kalix_window.py:1132-1139](C:/Users/USUARio/Documents/kalix/kalix_window.py:1132), [kalix_window.py:1247](C:/Users/USUARio/Documents/kalix/kalix_window.py:1247), [kalix_neural.py:3531-3536](C:/Users/USUARio/Documents/kalix/kalix_neural.py:3531).
- Disparador: una tarea del reloj con comando `macro:nombre` y una macro existente.
- Causa y efecto: la misma señal se conecta al manejador de la ventana y a `neural.inyectar_pensamiento`. Ambos reproducen los mismos eventos usando motores distintos. Una única tarea produce dos secuencias de teclado/ratón, que además pueden intercalarse y actuar sobre ventanas diferentes.
- Evidencia: conexión de los dos consumidores y ejecución con señal/motores ficticios; una emisión produjo dos llamadas de reproducción. Ningún evento se envió al sistema.

### K53 — P2: las órdenes programadas normales solo generan una respuesta de IA — corregido

- Ubicación: [kalix_neural.py:3540-3549](C:/Users/USUARio/Documents/kalix/kalix_neural.py:3540).
- Disparador: guardar una tarea cuyo comando sea `abre spotify` u otra orden normal del despachador.
- Causa y efecto: el consumidor llama a `brain.generate(prompt=comando_lower)`, sin pasar por el despachador de acciones. La IA contesta al texto, pero el programa solicitado no se abre.
- Evidencia: consumidor ejecutado con colaboradores ficticios; se llamó a generate y no al controlador de programas.

### K54 — P2: el reloj marca completada una tarea que todavía puede fallar — corregido

- Ubicación: [kalix_scheduler.py:95-106](C:/Users/USUARio/Documents/kalix/kalix_scheduler.py:95), [kalix_neural.py:3537-3538](C:/Users/USUARio/Documents/kalix/kalix_neural.py:3537), [kalix_neural.py:3550-3553](C:/Users/USUARio/Documents/kalix/kalix_neural.py:3550).
- Disparador: la macro programada se elimina antes de su hora, o falla la consulta de una tarea normal.
- Causa y efecto: emitir la señal se interpreta como ejecución exitosa; el reloj marca la tarea de una sola vez como completada y registra «Ejecutada» antes de recibir ningún resultado. El consumidor asíncrono informa el fallo después y no puede devolverlo al reloj. La tarea queda perdida sin haberse realizado.
- Evidencia: método run del reloj extraído con AST y señal/base ficticias: emitió, guardó la fecha, completó y registró «Ejecutada» mientras el consumidor todavía no había ejecutado. No se usó la base productiva.

### K55 — P1: decir cancelar durante el aviso de confirmación deja la acción armada — corregido

- Ubicación: [kalix_neural.py:2866-2868](C:/Users/USUARio/Documents/kalix/kalix_neural.py:2866), [kalix_neural.py:2920-2948](C:/Users/USUARio/Documents/kalix/kalix_neural.py:2920), [kalix_neural.py:3019-3053](C:/Users/USUARio/Documents/kalix/kalix_neural.py:3019); contraste con [kalix_neural.py:1297-1303](C:/Users/USUARio/Documents/kalix/kalix_neural.py:1297).
- Disparador: existe una acción irreversible pendiente y se dice `cancelar` mientras KALIX pronuncia su solicitud de confirmación.
- Causa y efecto: por estar hablando, se toma la ruta de corte rápido y se llama a `cancelar_en_curso`; esa función corta audio/cola, pero no descarta la confirmación. Un `confirmar` posterior puede ejecutar la acción que se quiso cancelar. La misma ruta omite el borrador de correo y el comando pendiente de terminal.
- Evidencia: arnés con `is_speaking=True` y confirmación pendiente; tras encolar cancelar, la confirmación seguía presente. El manejador normal de cancelar sí la habría descartado.

### K56 — P1: el freno de emergencia conserva pendientes de terminal y correo — corregido

- Ubicación: [kalix_neural.py:3105-3110](C:/Users/USUARio/Documents/kalix/kalix_neural.py:3105), [kalix_neural.py:1289-1295](C:/Users/USUARio/Documents/kalix/kalix_neural.py:1289).
- Disparador: preparar un comando de terminal o un correo, pulsar el freno global y confirmar posteriormente.
- Causa y efecto: el freno descarta únicamente `_confirmacion_pendiente`; los pendientes internos de TerminalAgent y CommsManager permanecen. La confirmación general les da prioridad y todavía ejecuta/envía lo anterior.
- Evidencia: freno con borrador ficticio; el borrador siguió pendiente y la confirmación llamó al envío simulado. Causa distinta de K55: omisión de los gestores en el propio freno, incluso sin hablar.

### K57 — P2: el freno no detiene la grabación iniciada desde el HUD — corregido

- Ubicación: [kalix_overlay.py:89](C:/Users/USUARio/Documents/kalix/kalix_overlay.py:89), [kalix_window.py:1224-1229](C:/Users/USUARio/Documents/kalix/kalix_window.py:1224), [kalix_neural.py:3082-3085](C:/Users/USUARio/Documents/kalix/kalix_neural.py:3082).
- Disparador: grabar una macro usando el botón del HUD y pulsar el freno global.
- Causa y efecto: el HUD tiene su propio motor de macros; el freno revisa los motores de ventana y núcleo, pero no ese tercer motor. Sigue registrando teclado/ratón después de anunciar el freno.
- Evidencia: inspección de las tres instancias y freno con motor HUD ficticio grabando; permaneció activo y no recibió detener_escucha.

### K58 — P2: las tareas académicas y guías responden después de cancelarlas — corregido

- Ubicación: [kalix_neural.py:3224-3243](C:/Users/USUARio/Documents/kalix/kalix_neural.py:3224), [kalix_neural.py:1657-1668](C:/Users/USUARio/Documents/kalix/kalix_neural.py:1657).
- Disparador: pedir una tarea académica o guía de IA, cancelar mientras se calcula y continuar con otra petición.
- Causa y efecto: los hilos de estas tareas no registran el turno de IA ni comprueban su vigencia antes de responder. Tampoco marcan `pensando` durante la consulta. Invalidar el turno no descarta su salida, por lo que reaparecen respuestas/voz que el usuario había cancelado.
- Evidencia: tarea simulada retenida con un Event; `pensando` permaneció falso y, tras invalidar el turno y soltarla, llamó a `_responder`.

### K59 — P2: el resumen de archivos ignora que su turno fue cancelado — corregido

- Ubicación: [kalix_neural.py:2368-2375](C:/Users/USUARio/Documents/kalix/kalix_neural.py:2368); contraste con el control de turno del chat en [kalix_neural.py:3451](C:/Users/USUARio/Documents/kalix/kalix_neural.py:3451).
- Disparador: pedir un resumen de archivo y cancelar durante la respuesta de IA.
- Causa y efecto: entra en `_pensando_con_ia`, pero no conserva ni verifica el turno obtenido. Siempre entrega el resumen cuando generate termina, aunque haya una petición posterior. Su salida de error tampoco comprueba la vigencia.
- Evidencia: generate ficticio invalidó el turno antes de devolver «respuesta tardía»; el manejador respondió igualmente. Distinto de K58: aquí sí se marca pensando, pero se omite la comprobación final.

### K60 — P1: guardar seguridad y privacidad en el Panel deja al núcleo con valores anteriores — corregido

- Ubicación: [kalix_settings.py:319](C:/Users/USUARio/Documents/kalix/kalix_settings.py:319), [kalix_settings.py:2401-2473](C:/Users/USUARio/Documents/kalix/kalix_settings.py:2401), [kalix_neural.py:199](C:/Users/USUARio/Documents/kalix/kalix_neural.py:199), [kalix_neural.py:1409-1410](C:/Users/USUARio/Documents/kalix/kalix_neural.py:1409), [kalix_neural.py:2716](C:/Users/USUARio/Documents/kalix/kalix_neural.py:2716), [kalix_neural.py:2743](C:/Users/USUARio/Documents/kalix/kalix_neural.py:2743), [kalix_neural.py:3478](C:/Users/USUARio/Documents/kalix/kalix_neural.py:3478).
- Disparador: guardar modo estricto, desactivar guardar historial o cambiar opciones de confirmación con KALIX abierto.
- Causa y efecto: el Panel guarda usando su propia instancia ConfigManager y actualiza voz/brain/otros componentes, pero nunca recarga `neural.config`. El núcleo continúa usando la seguridad, privacidad, timeout de confirmación y otros ajustes anteriores. El Panel puede anunciar «No hace falta reiniciar» ([kalix_settings.py:2351-2357](C:/Users/USUARio/Documents/kalix/kalix_settings.py:2351)).
- Evidencia: aplicación en caliente con configuración nueva y núcleo con copia antigua; el núcleo conservó nivel normal y guardar historial activado. Revisión independiente de las instancias y lectores.

### K61 — P2: límites de piloto/scripts y carpeta de scripts no se aplican al guardar — corregido

- Ubicación: [kalix_neural.py:209-213](C:/Users/USUARio/Documents/kalix/kalix_neural.py:209), [kalix_neural.py:226-229](C:/Users/USUARio/Documents/kalix/kalix_neural.py:226), [kalix_settings.py:2293-2305](C:/Users/USUARio/Documents/kalix/kalix_settings.py:2293), [kalix_settings.py:353-364](C:/Users/USUARio/Documents/kalix/kalix_settings.py:353), [kalix_settings.py:2401-2473](C:/Users/USUARio/Documents/kalix/kalix_settings.py:2401).
- Disparador: reducir ciclos máximos o timeout de scripts, o elegir otra carpeta de scripts desde el Panel.
- Causa y efecto: se capturan en los constructores y no se actualizan en caliente; tampoco se incluyen en la lista que requiere reinicio. Los motores siguen con sus límites/rutas originales aun cuando el Panel dice que no hay que reiniciar. Corregir solo la copia `neural.config` de K60 no cambia estos atributos ya capturados.
- Evidencia: motor ficticio con tope 100 y configuración nueva 3; aplicación en caliente conservó 100. Inspección de timeout, rutas y snapshot de reinicio.

### K62 — P2: anteponer Kalix desplaza los argumentos de comandos — corregido

- Ubicación: [kalix_neural.py:3278-3284](C:/Users/USUARio/Documents/kalix/kalix_neural.py:3278), [kalix_neural.py:1538-1549](C:/Users/USUARio/Documents/kalix/kalix_neural.py:1538), [kalix_neural.py:1401-1407](C:/Users/USUARio/Documents/kalix/kalix_neural.py:1401), [kalix_neural.py:1467-1469](C:/Users/USUARio/Documents/kalix/kalix_neural.py:1467).
- Disparador: `Kalix copia al portapapeles Hola`, o una orden de terminal/estudiante con nombre inicial.
- Causa y efecto: se elimina el nombre únicamente de texto_lower y se mantiene el original; los manejadores usan índices de la cadena acortada para recortar la cadena larga. Se copia o procesa parte del prefijo en vez del argumento solicitado.
- Evidencia: arnés del comando anterior entregó `apeles Hola` al portapapeles ficticio en lugar de `Hola`.

### K63 — P2: Kalix seguido de coma impide reconocer la cancelación rápida — corregido

- Ubicación: [kalix_neural.py:2931-2943](C:/Users/USUARio/Documents/kalix/kalix_neural.py:2931), [kalix_neural.py:3282-3284](C:/Users/USUARio/Documents/kalix/kalix_neural.py:3282).
- Disparador: decir `Kalix, cancelar` mientras espera una consulta de IA; los transcriptores pueden insertar la coma.
- Causa y efecto: solo se elimina el nombre si va seguido inmediatamente de espacio. La coma interna se conserva; la orden no coincide con cancelar y puede quedar descartada por la puerta de pensando. El comentario promete expresamente admitir esa forma.
- Evidencia: arnés con pensando activo: `_es_corte('kalix, cancelar')` devolvió falso y la consulta permaneció vigente.

### K64 — P2: intención sin tilde y manejador literal toman decisiones diferentes — corregido

- Ubicación: [kalix_neural.py:2478-2485](C:/Users/USUARio/Documents/kalix/kalix_neural.py:2478), [kalix_neural.py:1609-1627](C:/Users/USUARio/Documents/kalix/kalix_neural.py:1609), [kalix_neural.py:3261-3268](C:/Users/USUARio/Documents/kalix/kalix_neural.py:3261); normalización en [kalix_intenciones.py:73](C:/Users/USUARio/Documents/kalix/kalix_intenciones.py:73).
- Disparadores y efectos: `modo pelicula` coincide con modo cine, pero el manejador decide «buenos días» por buscar película con tilde; `traduceme Hola` entrega `me Hola` al traductor al recortar únicamente el prefijo `traduce`; `activate` no reactiva el modo silencio, que solo comprueba `actívate`.
- Evidencia: arnés de las tres formas. La tabla sí admite variantes de acentos, pero estas decisiones internas no usan la misma normalización. No se considera equivalente cambiar ñ por n.

### K65 — P2: se destruyen las mayúsculas del contenido dictado — corregido

- Ubicación: [kalix_neural.py:2442-2449](C:/Users/USUARio/Documents/kalix/kalix_neural.py:2442), [kalix_neural.py:2216-2222](C:/Users/USUARio/Documents/kalix/kalix_neural.py:2216), [kalix_neural.py:2295-2311](C:/Users/USUARio/Documents/kalix/kalix_neural.py:2295).
- Disparador: escribir, recordar o crear contenido con nombres, identificadores o siglas, por ejemplo `escribe Hola ANA y NASA`.
- Causa y efecto: se extrae de texto_lower y se aplica capitalize; el contenido original existe, pero se descarta. Se obtiene `Hola ana y nasa`. Puede alterar notas, identificadores y cualquier texto sensible a mayúsculas.
- Evidencia: manejador real con controlador ficticio recibió esa cadena transformada. Es independiente de la pérdida de caracteres Unicode del controlador.

### K66 — P1: preguntar por una acción puede ejecutarla — corregido

- Ubicación: [kalix_intenciones.py:186-187](C:/Users/USUARio/Documents/kalix/kalix_intenciones.py:186), [kalix_neural.py:437-442](C:/Users/USUARio/Documents/kalix/kalix_neural.py:437), [kalix_neural.py:1332-1333](C:/Users/USUARio/Documents/kalix/kalix_neural.py:1332).
- Disparador: una pregunta como `Que significa 'suspende el equipo'?`.
- Causa y efecto: el disparador busca una subcadena en cualquier parte de la oración y gana antes del chat. La pregunta ejecuta el manejador de suspensión sin confirmación, en vez de explicar la frase. Afecta órdenes cuya mención activa una acción directa.
- Evidencia: arnés con controlador de energía ficticio; la intención seleccionada fue suspender y se invocó suspender_pc. No se suspendió el equipo.

### K67 — P2: probar una voz puede deshacer los ajustes guardados después — corregido

- Ubicación: [kalix_settings.py:1690-1715](C:/Users/USUARio/Documents/kalix/kalix_settings.py:1690).
- Disparador: iniciar la prueba de voz y guardar una voz/velocidad/volumen nuevos antes de que termine el audio.
- Causa y efecto: el hilo conserva un snapshot previo y su finally lo restaura incondicionalmente. Sobrescribe en memoria los cambios recién aplicados; configuración persistida y motor dejan de coincidir. Pruebas simultáneas sufren la misma carrera.
- Evidencia: hilo simulado retenido, parámetros nuevos guardados, liberación del hilo: restauró los anteriores.

### K68 — P3: las cifras de las respuestas quedan en cero sin la animación del pulso — corregido

- Ubicación: [kalix_window.py:1638-1667](C:/Users/USUARio/Documents/kalix/kalix_window.py:1638), [kalix_window.py:1669-1697](C:/Users/USUARio/Documents/kalix/kalix_window.py:1669).
- Disparador: seleccionar animación quieto o entrada y obtener una respuesta con una medida, por ejemplo un porcentaje de uso de CPU.
- Causa y efecto: los indicadores numéricos nacen en cero y reciben su valor mediante el pulso; esos modos retornan antes de iniciarlo. Se muestra 0 aunque la medición real sea distinta.
- Evidencia: actualización de CPU ficticia de 80%; objetivo 80 e indicador 0. Apagar la animación es válido; perder la medición numérica es el defecto.

### K69 — P3: la transparencia cero reaparece como 62 al abrir el Panel — corregido

- Ubicación: [kalix_settings.py:831-834](C:/Users/USUARio/Documents/kalix/kalix_settings.py:831); lector que sí admite cero en [kalix_window.py:567-569](C:/Users/USUARio/Documents/kalix/kalix_window.py:567).
- Disparador: guardar transparencia de panel en 0 y volver a abrir los ajustes.
- Causa y efecto: `valor or 0.62` reemplaza cero, aunque es un valor válido de la escala 0–100. El control muestra 62 y un guardado posterior puede sustituir el ajuste legítimo.
- Evidencia: inspección del rango y evaluación de la expresión para 0.

### K70 — P2: operaciones de red del Panel bloquean el hilo de interfaz — corregido

- Ubicación: [kalix_settings.py:2513-2539](C:/Users/USUARio/Documents/kalix/kalix_settings.py:2513), [kalix_settings.py:1212-1230](C:/Users/USUARio/Documents/kalix/kalix_settings.py:1212), [kalix_settings.py:1265-1271](C:/Users/USUARio/Documents/kalix/kalix_settings.py:1265), [kalix_settings.py:1677-1688](C:/Users/USUARio/Documents/kalix/kalix_settings.py:1677).
- Disparador: conectar Google y esperar consentimiento, o consultar modelos/voces con una conexión lenta.
- Causa y efecto: handlers Qt realizan directamente OAuth y llamadas de red síncronas. La ventana no procesa eventos durante la espera; botones, cierre y las señales Qt del freno quedan pendientes. La ruta de conexión Google por voz sí usa un hilo ([kalix_neural.py:1519-1529](C:/Users/USUARio/Documents/kalix/kalix_neural.py:1519)).
- Evidencia: inspección del punto de conexión, llamada bloqueante y ausencia de worker. No se inició una autorización real.

### K71 — P2: inicio con Windows no conserva el intérprete del entorno virtual — corregido

- Ubicación: [kalix_window.py:1917-1924](C:/Users/USUARio/Documents/kalix/kalix_window.py:1917); contraste con reinicio en [kalix_window.py:1084-1088](C:/Users/USUARio/Documents/kalix/kalix_window.py:1084).
- Disparador: habilitar inicio automático al ejecutar el proyecto como kalix_window.py.
- Causa y efecto: la entrada Run contiene solo la ruta .py y omite sys.executable. Depende de la asociación global de archivos Python; puede usar otro Python sin dependencias o no iniciar. El ejecutable empaquetado no tiene este problema concreto.
- Evidencia: registro simulado recibió solo la ruta del script, sin el intérprete de venv. No se escribió el registro real ni se asumió una asociación concreta del equipo.

### K72 — P2: iniciar fuera de la carpeta del proyecto cambia sus datos persistentes — corregido

- Ubicación: [config_manager.py:21](C:/Users/USUARio/Documents/kalix/config_manager.py:21), [kalix_database.py:12](C:/Users/USUARio/Documents/kalix/kalix_database.py:12), [kalix_memory.py:27-31](C:/Users/USUARio/Documents/kalix/kalix_memory.py:27).
- Disparador: abrir el script/ejecutable desde un acceso directo, Run u otro directorio de trabajo.
- Causa y efecto: las rutas por defecto son relativas a cwd y no se anclan al proyecto/directorio de datos. Se abren o crean otros archivos de preferencias, macros y memoria, o se falla por permisos. Las preferencias y recuerdos existentes parecen desaparecer.
- Evidencia: ConfigManager y KalixDatabase reales aislados en dos directorios temporales; el segundo creó preferencias predeterminadas y otra base sin las macros del primero. Se inspeccionó el constructor de MemoryBank; no se abrieron datos productivos.

### K73 — P2: ejecutar scripts desde la versión empaquetada lanza KALIX de nuevo — corregido

- Ubicación: [dev_agent.py:121-127](C:/Users/USUARio/Documents/kalix/dev_agent.py:121), [kalix_window.py:2010-2016](C:/Users/USUARio/Documents/kalix/kalix_window.py:2010); contraste con tratamiento frozen en [kalix_window.py:1084-1088](C:/Users/USUARio/Documents/kalix/kalix_window.py:1084).
- Disparador: generar/ejecutar un script usando el ejecutable construido con KALIX.spec.
- Causa y efecto: execute_script ejecuta `[sys.executable, filepath]`; en frozen sys.executable es KALIX.exe, no Python. Su entry point abre la aplicación y no interpreta filepath como programa Python. Se lanza otra instancia en vez del script solicitado, hasta que el timeout la termine.
- Evidencia: subprocess ficticio recibió KALIX.exe y la ruta del script; el entry point real extraído con AST y clases Qt ficticias creó otra ventana y entró al event loop, sin ejecutar el argumento. Es un defecto de la ruta empaquetada; no se construyó ni ejecutó un .exe.

### K74 — P2: el empaquetado no incluye el modelo externo de gestos — corregido

- Ubicación: [KALIX.spec:4-12](C:/Users/USUARio/Documents/kalix/KALIX.spec:4), [KALIX.spec:18](C:/Users/USUARio/Documents/kalix/KALIX.spec:18), [gestos_camara.py:45](C:/Users/USUARio/Documents/kalix/gestos_camara.py:45), [gestos_camara.py:148](C:/Users/USUARio/Documents/kalix/gestos_camara.py:148).
- Disparador: construir una distribución limpia usando el spec actual y activar gestos con la ruta de modelo por defecto.
- Causa y efecto: el spec agrega datos de chromadb, pero no el archivo local modelos/gesture_recognizer.task. Gestos lo busca relativo al módulo y rechaza la activación cuando no existe. Esa distribución no contiene el recurso requerido por la nueva función.
- Evidencia: entradas datas y resolución/existencia de la ruta inspeccionadas. No se hizo un build; el hallazgo describe el spec actual, sin atribuirlo a un .exe anterior.

### K75 — P2: una transcripción Google sin timeout puede impedir cerrar o reiniciar — corregido

- Ubicación: [voice_engine.py:1214](C:/Users/USUARio/Documents/kalix/voice_engine.py:1214), [kalix_neural.py:3555-3562](C:/Users/USUARio/Documents/kalix/kalix_neural.py:3555), [kalix_window.py:2001-2005](C:/Users/USUARio/Documents/kalix/kalix_window.py:2001).
- Disparador: usar transcripción Google y cerrar/reiniciar mientras la solicitud de red queda retenida.
- Causa y efecto: Recognizer mantiene operation_timeout=None y recognize_google puede esperar indefinidamente. stop llama a QThread.wait sin límite desde el hilo Qt, sin cancelar esa solicitud; la ventana queda esperando al hilo de escucha. Los límites de grabación local no limitan la espera HTTP posterior.
- Evidencia: dependencia instalada contrastada; QThread real con listen simulado bloqueado: stop permaneció esperando hasta soltar la operación. Sin red ni micrófono. Diferente del Future TTS pendiente de la auditoría de audio.

### K76 — P3: consultar modelos puede abortar o quedar esperando sin diagnóstico — corregido

- Ubicación: [check_models.py:17](C:/Users/USUARio/Documents/kalix/check_models.py:17).
- Disparador: ejecutar la utilidad de consulta de modelos cuando falla o se retiene la conexión HTTP.
- Causa y efecto: requests.get no recibe timeout ni está protegido por try/except. Un fallo de conexión termina la utilidad con una excepción antes de su diagnóstico; una espera de red puede durar indefinidamente.
- Evidencia: código real extraído con AST y requests/env ficticios: excepción de conexión no capturada y argumentos HTTP sin timeout. No se consultó la red ni se leyó la clave real. Afecta a la utilidad, no al flujo principal del asistente.

### K77 — P3: actualizar un aviso durante su desaparición no evita que se borre — corregido

- Ubicación: [kalix_widgets.py:167-174](C:/Users/USUARio/Documents/kalix/kalix_widgets.py:167), [kalix_widgets.py:182-186](C:/Users/USUARio/Documents/kalix/kalix_widgets.py:182), [kalix_window.py:1055-1057](C:/Users/USUARio/Documents/kalix/kalix_window.py:1055).
- Disparador: llega otro estado con el mismo título mientras transcurren los 320 ms de animación de cierre del aviso anterior.
- Causa y efecto: la ventana reutiliza el aviso todavía existente. actualizar reinicia el temporizador, pero no cancela la animación de salida ni su conexión finished a deleteLater. El aviso nuevo desaparece igualmente, incluso si su duración es 0 para mantenerse visible.
- Evidencia: métodos reales extraídos con AST, animación/timer ficticios: fade, actualizar con duración 0 y finalizar animación produjo una llamada a deleteLater y conservó la dirección Backward.

### K78 — P3: el primer reporte de CPU por voz usa una muestra sin intervalo válido — corregido

- Ubicación: [kalix_heart.py:53](C:/Users/USUARio/Documents/kalix/kalix_heart.py:53), [kalix_heart.py:242-247](C:/Users/USUARio/Documents/kalix/kalix_heart.py:242), [kalix_neural.py:1363-1364](C:/Users/USUARio/Documents/kalix/kalix_neural.py:1363); contraste con precalentamiento en [kalix_heart.py:209](C:/Users/USUARio/Documents/kalix/kalix_heart.py:209).
- Disparador: primera petición de reporte desde un hilo que aún no ha llamado a psutil.cpu_percent.
- Causa y efecto: el reporte usa directamente cpu_percent(interval=None). La primera muestra carece de un intervalo previo y debe ignorarse; el monitoreo continuo la descarta, pero el reporte puntual no. El contador de la dependencia instalada se conserva por hilo, por lo que tener el monitor de interfaz activo no resuelve la primera consulta desde el trabajador de comandos.
- Evidencia: reporte real con psutil simulado: primera muestra 0 y segunda 80 produjeron informes «CPU al 0%» y «CPU al 80%». Se contrastaron implementación/documentación de psutil instalada. No se afirma que el equipo estuviera físicamente al 80% durante la revisión.

### K79 — P3: los espectros de los prototipos quedan vacíos al redimensionar con movimiento reducido — corregido

- Ubicación: [disenos/rediseno_interfaz.html:1628-1638](C:/Users/USUARio/Documents/kalix/disenos/rediseno_interfaz.html:1628), [disenos/rediseno_parte2_circular.html:1268-1278](C:/Users/USUARio/Documents/kalix/disenos/rediseno_parte2_circular.html:1268), [disenos/fusion_configurable.html:1234-1242](C:/Users/USUARio/Documents/kalix/disenos/fusion_configurable.html:1234); cambio de forma en [disenos/fusion_configurable.html:1273](C:/Users/USUARio/Documents/kalix/disenos/fusion_configurable.html:1273).
- Disparador: abrir uno de esos prototipos con prefers-reduced-motion activo y redimensionar la ventana; en Fusion también cambiar la forma del espectro.
- Causa y efecto: se pinta un fotograma estático inicial y no se activa requestAnimationFrame. medir reasigna width/height del canvas, lo que limpia su bitmap, pero esos callbacks no vuelven a pintar el espectro. Desaparece hasta otro repintado específico o recargar.
- Evidencia: flujo JavaScript y asignaciones de dimensiones inspeccionados; los tres scripts pasaron validación sintáctica. No se hizo una prueba visual en navegador. Este defecto pertenece a los prototipos HTML, sin impacto directo en la aplicación Python.

## Comprobación del entorno y evidencia

`pip check` detectó que easyocr 1.7.2 declara opencv-python-headless como requisito y ese paquete no está instalado. El entorno sí contiene opencv-contrib-python, que proporciona cv2. Se registra como inconsistencia de dependencias, **sin contarlo como fallo funcional confirmado ni recomendar instalar otro OpenCV a ciegas**.

El compilador Python 3.12 de apoyo emitió una advertencia por la secuencia de escape inválida `\D` en una ruta de ejemplo dentro de un docstring de [kalix_settings.py:702](C:/Users/USUARio/Documents/kalix/kalix_settings.py:702). No impidió compilar ni afectó las pruebas con Python 3.11; se registra como advertencia de compatibilidad, fuera del recuento de fallos funcionales.

El arnés [audio_vision_repros.py](C:/Users/USUARio/Documents/kalix/auditoria_2026-10-01/audio_vision_repros.py) conserva las ocho reproducciones de voz/cámara/gestos; se ejecutó con el entorno virtual, sin hardware ni red, y terminó con código 0. Las demás reproducciones se realizaron con AST/mocks o el arnés existente, y su resultado se describe en cada hallazgo. Los defectos del scheduler, preguntas descriptivas, aplicación de ajustes, prueba de voz, espera Google y ejecución frozen también recibieron comprobación independiente.

No se encontraron otros hallazgos confirmados independientes en varios módulos de apoyo, IoT/inventario, personalidades/paletas/iconos, atajos o scripts pequeños. Esto no equivale a una garantía de ausencia de defectos. Los prototipos de diseños no representan pruebas de interfaz del producto final.

Están corregidos los **79 hallazgos de esta auditoría: 11 P1, 56 P2 y 12 P3**. No queda ningún hallazgo pendiente dentro de este listado. Este cierre no equivale a una garantía de ausencia de otros defectos ocultos.
