# Correcciones P2 de servicios

Estado: implementadas y verificadas las 11 incidencias asignadas. Sin commits, cambios P1, datos productivos, lectura de secretos ni llamadas reales a servicios externos.

| ID | Estado y decisión |
| --- | --- |
| K31 | Corregido. Cada guardado relee el JSON actual y fusiona solo los cambios locales. Un RLock compartido por ruta normalizada serializa las instancias del proceso; el temporal es único y se reemplaza tras flush/fsync. set/set_many conservan la intención incluso si el nuevo valor coincide con el snapshot antiguo; reset_category sustituye toda su categoría. |
| K32 | Corregido. content nulo, vacío o de tipo inválido en OpenRouter produce ErrorProveedor y permite el respaldo, sin añadir un turno inválido al historial. |
| K33 | Corregido. JSON ilegible o contenido inválido de Ollama produce ErrorProveedor y permite el respaldo. |
| K34 | Corregido. Los reintentos reciben la identidad del proveedor original: solo ese proveedor conserva el modelo explícito; los alternativos usan su propio modelo. |
| K35 | Corregido. Un error de conexión de un endpoint no descarta los demás proveedores cloud. Si ambos fallan sigue disponible el respaldo local. |
| K36 | Corregido. Para olvidar se exige distancia coseno finita entre 0 y 0.25, equivalente a similitud >= 0.75. Consultas vacías, ausencia de distancias o vecinos insuficientemente similares no borran datos. Se filtra cada candidato antes de delete. El umbral es conservador por tratarse de borrado; puede rechazar una paráfrasis poco similar. |
| K37 | Corregido. Cualquier intento de preparar otro envío invalida el borrador anterior antes de validar el nuevo; un intento fallido ya no deja un mensaje distinto confirmable. |
| K38 | Corregido. Los dateTime se convierten a la zona local con astimezone antes de formatear día y hora. Los eventos date continúan diciendo todo el día. |
| K39 | Corregido. Drive escapa primero barras inversas y luego comillas simples del valor, conservando el filtro name contains y trashed = false. |
| K43 | Corregido. El veredicto y código de salida se basan en el resultado del router y sus errores, no en la presencia de variables. Ollama cuenta solo si su consulta existente devuelve modelos. No se añade ninguna consulta real a modelos cloud. |
| K72 | Corregido en los módulos asignados. ConfigManager, KalixDatabase, MemoryBank y GoogleAgent usan data_path para sus rutas por defecto; las rutas explícitas se conservan. verify_env comprueba archivos mediante la misma raíz. Sin traslado automático de datos ni migración de esquema. kalix_paths.py pertenece a root. |

## Verificación

- `tests/test_prioridad_media_servicios.py`: 48 casos aislados mediante clases AST, APIs falsas y bases temporales. Cubre ocho escritores concurrentes de preferencias, historial, respaldo/modelos/reintentos, umbral de olvido, invalidación de borradores, fecha local con cambio de día, escaping, veredictos y cambio de cwd.
- Nueva suite P2 junto a `tests/test_prioridad_baja_servicios.py`: **61 passed en 0.72 s**.
- Router/personalidades existentes más las dos suites de servicios, con `dotenv.load_dotenv` bloqueado: **153 passed en 5.51 s**.
- Se actualizaron con autorización ampliada el test existente que exigía omitir la otra nube y el test P3 que exigía la hora UTC antes de K38.
- No se ejecutó GoogleAgent.authenticate real, ChromaDB.PersistentClient real, servicios externos ni acceso a bases/preferencias productivas en estas pruebas.

La suite global corresponde a root. Los tests UI deben inyectar una raíz temporal o dobles de persistencia: cambiar cwd ya no desvía por sí solo las rutas por defecto tras K72.
