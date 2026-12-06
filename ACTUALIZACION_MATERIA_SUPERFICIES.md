# Materia · Superficies auxiliares y personalidad de Mimo

Actualización del 21 de octubre de 2026 sobre la primera versión nativa.

## HUD

La lista vertical se convierte en una tarjeta de presencia con Enjambre, un
título editorial y cuatro acciones frecuentes en mosaico. Las macros, los
comandos de manos y los modos estudiante/trabajo están en «Más herramientas».
El botón «−» pliega el HUD y conserva un acceso al micrófono. El estado plegado
y la apertura de herramientas se recuerdan en la configuración.

Siguen funcionando los mismos botones, atajos F1/F2/F3, señales al núcleo,
grabación de macros, guía de gestos y preferencia de ventana superior. El HUD
se arrastra desde su cabecera y se mantiene dentro del área visible.

## Bitácora

El cajón estrecho se sustituye por un panel lateral derecho de hasta 720 px,
adaptado al ancho de Kalix. Presenta actividad con hora, procedencia y texto
legible. Incluye búsqueda, filtros por conversación/voz/acciones/sistema/avisos,
seguimiento opcional y exportación atómica de la sesión completa a UTF-8.

Filtrar no elimina entradas. Desactivar «Seguir actividad» evita perder el
punto de lectura cuando llegan nuevas líneas. El texto se escapa antes de
dibujarlo como HTML. Se conservan las últimas 2.000 entradas en memoria; la
bitácora es una vista de esta sesión, no un explorador del historial de otras
sesiones. Escape o el botón de cierre retiran completamente el panel.

## Preferencias

Nueva cabecera editorial, navegación horizontal, miniatura de Materia y
tarjetas con el mismo sistema de controles de las otras superficies. Se
elimina la herencia de fondos grises y se limita la transparencia a los
contenedores: ya no borra el fondo de sus controles hijos.

Se conservan los ajustes, la previsualización reversible, los valores de
configuración, las operaciones en segundo plano y el guardado existente.
No se cambian credenciales, conexiones ni parámetros de voz por rediseñar.

## Mimo

- Mirada suavizada hacia el cursor, inclinación de cuerpo y antena, parpadeo y
  cambios de apoyo. Gestos espontáneos de curiosidad, estiramiento, pasos y saludo.
- Voz con boca animada, ojos expresivos, movimiento de brazos y cuerpo. La
  envolvente disponible de voz/micrófono alimenta su animación.
- Al arrastrarlo abre los brazos y cambia la expresión; al soltarlo hace una
  pequeña animación de asentamiento y conserva su temporizador y posición.
- Al pasar el cursor aparece una barra sin tomar el foco: abrir Kalix, usar
  «Aquí mismo», silenciar/activar el micrófono, ocultar a Mimo y saludar.
- La barra se puede recorrer sin que desaparezca al mover el cursor entre
  mascota y botones. Se esconde junto con Mimo y respeta los bordes de pantalla.
- Un clic saluda; el doble clic sigue abriendo Kalix. El menú de clic derecho
  se conserva. Desactivar las animaciones mantiene disponibles las acciones.

## Verificación

**130 pruebas correctas** en interfaz, preferencias, macros, persistencia y
las nuevas superficies. Se verifican, entre otras cosas, fondos de tarjetas
en las dos paletas, navegación por teclado, filtros sin pérdida de entradas,
exportación completa, lectura pausada, plegado del HUD, barra de proximidad,
acciones reales y continuidad de animación después del arrastre. Una prueba
adicional comprueba el fondo opaco de la barra de Mimo y pasa también.

Capturas de las cinco secciones de preferencias, los tres tamaños del HUD y
la bitácora en Nácar y Glaciar:
`disenos/kalix-futuros/implementacion/`.

`mimo-opciones.png` muestra sus acciones y `mimo-saludo.gif` registra un saludo
dibujado por el propio componente de Qt. Las capturas usan datos de prueba y
no requieren cámara, micrófono ni consultas de IA.

La actualización se abre desde `INICIAR_KALIX.cmd`. La vista de pruebas sigue
disponible en `PREVISUALIZAR_NUEVO_KALIX.cmd`; el ejecutable anterior de `dist/`
no se reemplaza.
