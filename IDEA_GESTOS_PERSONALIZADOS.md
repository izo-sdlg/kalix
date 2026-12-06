# Gestos personalizados y tabla de acciones

Idea acordada el 3 de octubre de 2026. Retomar después de validar en vivo
el candado y los cinco gestos actuales. Esta función todavía no está implementada.

## Qué quiere el usuario

Lanzar una herramienta que grabe el movimiento de su mano, pregunte qué
quiere hacer con ese movimiento y guarde la asociación. Al terminar,
mostrar una tabla: «Mapeo 1 → acción X», «Mapeo 2 → acción Y», etc.
Una acción puede ser ejecutar una macro existente o usar una herramienta de KALIX.

## Flujo previsto

1. Crear un gesto y darle un nombre.
2. Grabar varias repeticiones del movimiento, con una vista para verificar la captura.
3. Elegir una acción: macro existente, herramienta de KALIX, abrir un programa
   o control de ventanas.
4. Probar el reconocimiento y detectar conflictos con otros gestos.
5. Guardar el mapeo y mostrarlo en una tabla editable.

| Mapeo | Gesto | Acción asignada | Estado |
|---|---|---|---|
| 1 | Círculo con la mano | Macro «Preparar escritorio» | Activo |
| 2 | Movimiento hacia arriba | Abrir una herramienta | Activo |
| 3 | Movimiento en L | Macro «Modo estudio» | Desactivado |

Los ejemplos son ilustrativos; no son acciones creadas ni macros comprobadas.
La tabla permitirá renombrar, cambiar la acción, volver a grabar,
desactivar y eliminar cada mapeo.

## Base existente y trabajo pendiente

- Aprovechar `gestos_registro.py` y `herramientas/reproducir_gestos.py`
  para guardar y comparar secuencias de puntos y tiempos sin ejecutar acciones.
- Reconocer primero movimientos sencillos y claramente distintos.
- Evaluar variaciones de velocidad, tamaño, posición y mano utilizada;
  una sola grabación no basta para validar el reconocimiento.
- Emitir intenciones por el despachador de KALIX y reutilizar `MacroEngine`;
  no crear otro ejecutor paralelo de teclas.
- Mantener el candado y las confirmaciones que requiera la acción elegida.
- Diseñar almacenamiento versionado de gestos y mapeos, editor y detección
  de conflictos. La técnica de reconocimiento aún no está decidida.

## Cuándo retomarlo

Después de las pruebas de silencio, pellizco, deslizamientos con dos manos,
condiciones de luz y convivencia con voz y centinela descritas en `PLAN_GESTOS.md`.
Completar esas pruebas antes de ampliar el catálogo de gestos.
