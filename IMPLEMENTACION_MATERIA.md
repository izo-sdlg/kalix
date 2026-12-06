# Kalix · Materia y Mimo

Actualización de HUD, bitácora, preferencias y personalidad de la mascota:
[Superficies auxiliares y personalidad de Mimo](ACTUALIZACION_MATERIA_SUPERFICIES.md).

Primera implementación nativa de la dirección aprobada: composición de Materia,
presencia Enjambre, mascota Mimo y paletas Nácar y Glaciar. Se integra en PyQt6,
en el mismo proceso que el núcleo de Kalix.

## Abrir

- **Kalix real:** `INICIAR_KALIX.cmd`. Usa el entorno `venv` existente y el código
  actualizado. Si había otra instancia abierta, apágala desde la bandeja antes
  de iniciar esta versión para evitar dos motores de voz simultáneos.
- **Probar solo el diseño y las ventanas:** `PREVISUALIZAR_NUEVO_KALIX.cmd`.
  Esta vista nativa usa datos temporales y no inicia voz, cámara, consultas de
  red ni atajos globales. No es una segunda copia del asistente funcionando.

El ejecutable que ya existía en `dist/` no se reemplaza en esta entrega. Los
cambios están integrados en el arranque desde código. Los módulos nuevos son
importaciones de Python normales y no necesitan sprites ni recursos web.

## Mascota de escritorio

Mimo tiene una ventana transparente independiente, sin marco ni botón propio
en la barra de tareas, por encima de otras ventanas. Se dibuja con QPainter.
Parpadea, mueve la mirada y refleja los estados de escucha, voz y trabajo.

- Arrastrar: moverla; la posición se guarda al soltar.
- Doble clic: mostrar Kalix.
- Clic derecho: abrir Kalix, trabajar con texto copiado, alternar micrófono,
  volver a una esquina u ocultar la mascota.
- **Mostrar u ocultar:** navegación de Kalix, menú de la bandeja de Windows y
  Ajustes → Apariencia → Mimo. La elección se guarda entre arranques.
- Tamaño y animación: ajustes de apariencia. Ocultarla detiene su temporizador.

Cerrar, minimizar u ocultar la ventana principal deja la mascota visible si
está habilitada. **Kalix debe continuar en segundo plano**; «Apagar Kalix»
también cierra la mascota. No se instala un proceso adicional ni se modifica
el inicio automático de Windows.

La posición se limita al área disponible de las pantallas, por encima de la
barra de tareas, y se recupera si la pantalla anterior ya no existe.

## Recorridos conectados

| Superficie | Qué funciona en esta implementación |
| --- | --- |
| Inicio | Composición editorial, enjambre de 420 partículas, conversación y órdenes del núcleo, voz, accesos a los recorridos y detalles de equipo/red/atajos. |
| Aquí mismo | Incorporar texto copiado o escrito, indicar fuente, pedir explicación/resumen/preguntas al proveedor configurado, trabajar en una ventana flotante y guardar o continuar el fragmento. |
| Un resultado | Objetivo, archivos TXT/MD/CSV/PDF/DOCX elegidos, plan editable, tres pasos de generación, versiones guardadas, pausa entre consultas, cancelación, reintento, revisión y exportación atómica a Markdown. |
| Donde lo dejé | Momentos guardados expresamente, fecha y fuente, búsqueda, exclusión/restauración, eliminación y continuación con el contexto seleccionado. |
| Mira cómo lo hago | Grabación de teclado/clics mediante MacroEngine, control flotante para detener, revisión/reordenación/retirada de eventos, comprobación sin ejecutarlos y guardado en la base real de macros. Las rutinas se ejecutan mediante las órdenes de voz ya existentes. |

Los encargos de esta versión preparan **entregas escritas**. No ejecutan un
plan general de acciones sobre el ordenador. Al pausar se deja terminar la
consulta ya enviada, sin iniciar el siguiente paso; al cancelar se descarta
su respuesta tardía. Un encargo interrumpido puede retomarse desde su historial.

La selección de contexto es explícita mediante el portapapeles; no se observa
continuamente la pantalla. La exclusión de un momento impide retomarlo desde
esta colección y no modifica recuerdos guardados por otros motores de Kalix.
El taller sigue trabajando con eventos y coordenadas: la comprensión semántica
de una demostración y los nuevos disparadores personalizados siguen siendo
capacidades futuras, no controles simulados.

## Persistencia e integración

- `kalix_config.json`: nueva categoría `Mascota`; visibilidad, tamaño,
  movimiento y posición. Al primer arranque se aplica la identidad aprobada
  y se conserva la apariencia anterior en `GUI.apariencia_anterior`.
- `kalix_espacio.db`: encargos y momentos, en el directorio de datos de Kalix.
- `kalix_logic.db`: las macros siguen en su base existente.
- Cada consulta del espacio usa una sesión de router propia y un hilo de
  trabajo; la ventana recibe el resultado por señales de Qt. No se comparte
  la sesión de conversación mutable del motor de voz.
- El enjambre deja de repintarse al ocultarse y permite movimiento quieto.
  La animación de Mimo se controla por separado.

## Verificación

La regresión de interfaz, ajustes, widgets, macros y persistencia completó
**118 pruebas**, con núcleo, hardware e IA aislados. Incluye el ciclo de vida
de la mascota, visibilidad guardada, contexto flotante, procedencia y exclusión,
pausa/reanudación, errores, cancelación, exportación y revisión de rutinas.

También se ejecutó una comprobación con ventanas nativas de Windows:
**8 comprobaciones correctas** de visibilidad, ventana superior, ausencia de
botón de tareas y continuidad tras ocultar/minimizar/cerrar la principal.
Resultado: `disenos/kalix-futuros/implementacion/verificacion-escritorio.json`.

Capturas reales de Qt, en ambas paletas:
`disenos/kalix-futuros/implementacion/`. Los textos de ejemplo de esas capturas
pertenecen a la vista previa aislada. No se han enviado materiales personales
a un proveedor para validar el diseño.

```powershell
.\venv\Scripts\python.exe herramientas/previsualizar_materia.py
.\venv\Scripts\python.exe herramientas/previsualizar_materia.py --verificar-escritorio
.\venv\Scripts\python.exe -m pytest tests/test_materia.py tests/test_interfaz.py tests/test_prioridad_baja_widgets.py tests/test_prioridad_media_ajustes.py tests/test_prioridad_alta_macros.py tests/test_prioridad_alta_ajustes.py -q --basetemp .pytest-materia-verificacion
```
