# Correcciones P2: acciones y automatización

Asignación: K05, K06, K07, K08, K09, K13, K14, K15, K16, K18, K19, K20, K21, K22, K23, K24, K29, K30, K73.

Estado final: los 19 IDs están implementados y validados. Se preservan P3 y P2 previamente corregidos. No se modificaron PLAN_GESTOS, el informe principal ni los P1 pendientes.

| ID | Corrección | Regresión principal |
| --- | --- | --- |
| K05 | compile valida el contexto antes de escribir, sin ejecutar código | return, break y continue no sobrescriben originales |
| K06 | Solo se anuncia rollback si realmente se restauró; de lo contrario se indica la copia para recuperación | Fallo de escritura y fallo de verificación con rollback fallido |
| K07 | Se preserva la copia elegida durante el backup preventivo y la poda | Restauración de la más antigua con diez copias retenidas |
| K08 | Orden temporal con sufijo numérico, generación monotónica dentro del mismo segundo | Catorce backups con el mismo reloj; orden/poda correctos |
| K09 | Restauración abortada cuando falla el backup del estado actual | Archivo actual conserva su contenido |
| K13 | Coincidencia exacta global prioritaria; ambigüedad rechazada con rutas para precisar | Coincidencia parcial temprana, exacta posterior y dos exactas |
| K14 | Carpeta desconocida rechazada; aliases conocidos o rutas absolutas explícitas | Crear/mover no llaman makedirs ni replace ante carpeta desconocida |
| K15 | Registro con reloj monotónico y lock; admisión cerrada antes del drenado y eventos ordenados | Cola con timestamps invertidos termina sin teclas retenidas |
| K16 | Limpieza final de teclas y botones presionados; libera también tras fallo de release | Macro incompleta y liberación que falla una vez |
| K18 | Inicio/detención serializados; no se reinicia mientras vive el hilo anterior | Hilo bloqueado, detener/reiniciar rechazado, nueva ejecución posterior |
| K19 | Pynput escribe Unicode conservando literales y sin tocar el portapapeles | Dictado y Spotify conservan acentos, ñ, saltos y emoji |
| K20 | Energía/sesión verifican returncode; se propagan fallos y se conserva el éxito real | Cuatro operaciones con error Windows y salida vacía |
| K21 | Un navegador conocido nombrado explícitamente tiene prioridad sobre el alias genérico | Firefox/Chrome/Edge abren y cierran el pedido; genérico conserva Brave |
| K22 | Templates de audio/video incluyen el ID del contenido | Dos títulos iguales guardan contenidos distintos en dos rutas |
| K23 | ARP y netsh usan el codec OEM de Windows | Tabla ARP española OEM devuelve el vecino |
| K24 | La división propaga el fallo real de cualquiera de los movimientos | Fallos de ventana izquierda y derecha |
| K29 | Se elige modo compatible, verifica modo activo y se informa fallo parcial por dispositivo | Static, NONE/RANDOM, error de modo y modo no actualizado; color y apagado |
| K30 | save_script exige rutas relativas confinadas mediante resolución real y commonpath | Traversal y rutas absolutas rechazados; caso de symlink omitido por permiso Windows |
| K73 | Frozen descubre y valida Python externo; filtra Kalix.exe y aliases Store, con diagnóstico si falta | Configurado, PATH Python, launcher py -3, candidato Python 2 y ausencia de intérprete |

Integraciones coordinadas: DevAgent usa kalix_paths para scripts/backups y resolución del proyecto; actualizar_config permite aplicar carpeta y timeout en vivo. SystemController y RGBController cargan .env mediante data_path, sin haber leído valores reales. MacroEngine._reproducir devuelve bool y ejecutar_macro(nombre, esperar=True) entrega el resultado final; el modo asincrónico por defecto conserva el contrato previo de inicio aceptado.

Validación final: `python -m pytest tests/test_prioridad_media_acciones.py tests/test_prioridad_baja_acciones.py tests/test_navegador.py -q -p no:cacheprovider` → **72 passed, 1 skipped**. Las pruebas usan archivos temporales y colaboradores simulados; no realizan acciones de teclado/ratón, red real, descargas, energía, RGB ni accesos a archivos personales. El caso omitido requiere crear un symlink en Windows; las comprobaciones de traversal/rutas absolutas sí se ejecutaron.

Limitaciones materiales: no se construyó ni arrancó un ejecutable PyInstaller real; su selección de intérprete se validó con proceso y entorno frozen simulados. Los dispositivos RGB/teclado y la red Windows se validaron mediante mocks. K17 permanece pendiente: detener el piloto sigue sin cancelar una macro a mitad del ciclo, conforme al alcance que conserva los P1.
