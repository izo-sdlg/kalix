# K60: aplicación de seguridad y privacidad

Revisión independiente e integración completadas. Los cambios principales de recarga y guardia de historial fueron realizados por root; esta revisión añadió regresiones y corrigió el fallo de persistencia ocultado por ConfigManager.

Verificado con dos instancias reales de ConfigManager sobre JSON temporal:

- El Panel publica los ajustes en la instancia neural.config existente, conservando su identidad compartida. Seguridad de terminal, guardar historial y opciones/timeout de confirmación reflejan los valores persistidos.
- La confirmación directa y la genérica releen el nivel de seguridad. Un pendiente armado en normal no llega a ejecutar el colaborador real tras pasar a estricto.
- Una consulta de IA retenida mientras se desactiva y guarda el historial entrega su respuesta sin archivar. Un hilo de persistencia encolado previamente revalida la opción al ejecutarse; running=False también impide el guardado. Con permiso vigente, la persistencia funciona.
- Un error de recarga se propaga antes de anunciar aplicación; el Panel advierte reiniciar sin afirmar «No hace falta reiniciar».

Complemento corregido por este agente: save_config, set, set_many y reset_category devuelven True después de publicar el JSON y False ante fallo. Se conservaron el lock, el merge entre instancias, la escritura atómica y el snapshot actualizado únicamente tras éxito. Settings._save_settings comprueba el False de set_many y advierte «Preferencias no guardadas», conservando los ajustes activos anteriores; devuelve antes de guardar .env, aplicar cambios o mostrar éxito.

Las pruebas fuerzan fallo de os.replace para los cuatro métodos: conservan los bytes del JSON anterior y el snapshot, devuelven False y limpian el temporal. La prueba integrada del Panel deja el núcleo en normal/con historial activo, no llama a aplicación en caliente, no modifica entorno ni crea .env y no anuncia éxito. Las cuatro operaciones devuelven True y se leen desde otra instancia cuando realmente se publican.

Revisión final K60: se comprobó otra ruta concreta. Si se guardaba el JSON pero fallaba crear .env, el error impedía llegar a la aplicación en caliente y el núcleo seguía con seguridad/privacidad anteriores. Se movió la aplicación y su manejo de error inmediatamente después del JSON exitoso. Un fallo de creación de .env o de set_key ahora avisa que las preferencias se guardaron/aplicaron y que las claves fallaron, sin anuncio de éxito total ni cierre del Panel. Se conserva el flujo de proveedor/modelo y reinicio cuando el guardado de claves funciona.

Validación: `tests/test_prioridad_alta_ajustes.py` contiene **23 casos**. La corrida previa de 18 casos junto con `test_prioridad_media_ajustes.py` y `test_prioridad_media_servicios.py` pasó **75 pruebas**. La corrida final con `test_prioridad_alta_nucleo.py` pasó **40 pruebas**, cubriendo también K55/K56. Dos regresiones usan PermissionError al crear el entorno o guardar una clave y dos ConfigManager: tanto JSON como núcleo siguen en estricto/historial desactivado pese al fallo, y no se anuncia éxito total. Otras tres comprueban la selección de modelo por proveedor y la oferta de reinicio para Gemini/OpenRouter/Ollama. Solo JSON/entornos temporales y memoria, terminal/IA y diálogos simulados; sin secretos, red, hardware ni comandos reales. No se modificaron Neural, PLAN_GESTOS ni el informe principal por este agente.

El estado de archivos P1 se reubicó en `auditoria_2026-10-01/estado_alta_archivos.md`; se eliminó la carpeta audito al quedar vacía.
