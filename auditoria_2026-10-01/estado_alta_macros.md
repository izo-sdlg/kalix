# K17 — cancelación de macros y piloto

**Corregido en el motor.** Detener el piloto corta la macro en curso y la pausa entre ciclos. El freno puede cancelar las reproducciones normales, incluso durante la carga de datos, antes de arrancar su hilo o mientras esperan turno.

Contrato para la integración:

- `MacroEngine.cancelar_reproduccion(cancelacion=None) -> bool`: sin argumento marca todos los encargos presentes; con un Event marca solo esa ejecución. Devuelve True si marcó al menos una cancelación nueva.
- `MacroEngine.reproduciendo`: incluye encargos cargando datos, esperando turno, ejecutándose y liberando entradas.
- `MacroEngine.esperar_liberacion(timeout=0.5) -> bool`: espera acotadamente a que termine la sección de ejecución/limpieza. Útil tras cancelar y antes de salir del proceso; el freno normal no necesita esperar.
- `_reproducir(eventos, cancelacion=None) -> bool`: False indica cancelación o eventos fallidos. `ejecutar_macro(..., esperar=True)` conserva `(bool, detalle)` e informa la cancelación.

Cada ejecución normal crea y registra su Event antes de cargar la macro o lanzar el hilo; cada generación del piloto recibe un Event nuevo. Un corte no invalida encargos solicitados después. Los ciclos del mismo piloto comparten su Event, por lo que un freno en un ciclo también impide todos los ciclos posteriores. La cancelación específica del piloto no afecta otra ejecución; el freno global llama al motor sin argumento.

Los retrasos y la pausa entre ciclos usan `Event.wait`, y cada envío de tecla/botón/posición comprueba cancelación bajo el mismo lock que marca el corte. Al volver del corte no se envían más eventos de la secuencia cancelada; las liberaciones de seguridad siguen ejecutándose en `finally`. Las secuencias del mismo motor se serializan hasta completar esa limpieza.

Se preservaron K16 (liberación final de teclas/botones y reintento de release fallido) y K18 (no iniciar otro piloto mientras el hilo anterior siga vivo). Un ciclo cancelado o fallido no se contabiliza como completado.

Regresiones nuevas con Event y entradas ficticias: parada durante delay, durante pausa, desde el primer evento y entre posición/clic; cancelación durante carga DB, antes del arranque asíncrono y de toda la cola; nuevo encargo después del corte; rechazo de reinicio durante cleanup; cancelación específica y contratos booleanos. No se enviaron entradas al sistema.

Validación final: **54 pruebas aprobadas y 1 omitida** con `validar_medias.py`, incluyendo `tests/test_prioridad_alta_macros.py` (12 regresiones) y `tests/test_prioridad_media_acciones.py`. La omisión corresponde al permiso de enlaces simbólicos del entorno, ajeno a macros. `git diff --check` limpio.

Integración del freno/cierre en Neural, ventana y motor HUD coordinada con el agente principal; este trabajo no editó esos archivos. Para cierre inmediato con `os._exit`, cancelar primero y esperar la liberación acotada evita adelantarse al finally de los trabajadores.

No se editaron PLAN_GESTOS.md ni el informe de revisión. No se crearon commits.
