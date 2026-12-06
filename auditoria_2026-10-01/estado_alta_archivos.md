# Archivos P1: K10, K11 y K12

Estado: implementados y validados. Archivos de aplicación estables: `file_controller.py` y `file_processor.py`. Se preservaron las correcciones anteriores de carpetas desconocidas y búsqueda ambigua. No se editaron Neural, el informe principal ni PLAN_GESTOS.

| ID | Corrección | Evidencia funcional |
| --- | --- | --- |
| K10 | Crear rechaza homónimos antes de abrir y usa modo exclusivo `x` | Un archivo existente y uno aparecido justo antes de abrir conservan sus bytes; la creación nueva funciona con Unicode |
| K11 | Mover comprueba destino y usa `os.rename`, que rechaza reemplazos en Windows de forma atómica | Origen/destino conservan sus bytes ante homónimo inicial o creado dentro de la llamada rename; un movimiento válido se completa |
| K12 | ffmpeg usa `-n` en una carpeta temporal privada; solo se publica con rename sin reemplazo tras éxito y salida verificada | Homónimo inicial impide ffmpeg; destino creado durante conversión o publicación se conserva; fallos no publican ni dejan temporales |

La misma protección se aplicó a renombrar: rechazo de homónimos y preservación cuando origen/destino apuntan al mismo archivo. Los diagnósticos de colisión indican que no se sobrescribió nada y proponen usar un nombre distinto. Se rechaza usar una ruta como extensión de conversión para mantener la salida dentro de la carpeta temporal.

Pruebas nuevas: `tests/test_prioridad_alta_archivos.py`: **23 passed**. Compatibilidad con `test_prioridad_media_acciones`, `test_prioridad_baja_acciones` y `test_navegador`: **95 passed, 1 skipped**. Se verifica también que un fallo al publicar la salida se diagnostique como error de archivo, sin confundirlo con ffmpeg ausente. El omitido pertenece a la prueba P2 previa de symlink, porque Windows no permite crearlo en este entorno. `git diff --check` de los archivos asignados pasó.

Las pruebas usaron exclusivamente archivos temporales. Se probó rename real dentro de esos temporales, incluida la colisión concurrente Windows; ffmpeg fue simulado. No se hicieron conversiones reales, operaciones sobre documentos personales, red ni hardware. No se añadieron confirmaciones ni sustituciones automáticas.

Límites: se conserva el comportamiento previo de fallo al mover entre volúmenes, ya que rename no realiza copias entre unidades. La publicación sin reemplazo utiliza el contrato de Windows, la plataforma de Kalix; las pruebas de carrera de rename se identifican como Windows para no afirmar ese contrato en POSIX.
