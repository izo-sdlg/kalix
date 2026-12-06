# Kalix · Cinco futuros

Investigación y prototipos del 20 de octubre de 2026.

Abre **index.html** en tu navegador, o haz doble clic en **ABRIR_MAQUETAS.cmd**. No necesitas instalar paquetes ni usar un servidor. Las referencias están enlazadas en la propia maqueta mediante «Referencias». **animaciones.html** compara los cinco motores en vivo, simultáneamente; **comparativa.html** presenta las cinco composiciones mediante capturas.

## Qué cambia respecto a la primera exploración

La primera ronda preservaba gran parte del modelo actual: espectro, conversación, indicadores y ajustes. Esta ronda explora cinco modelos de interacción. No se ha añadido otra paleta a la misma composición: las escenas principales, la jerarquía, las acciones y el movimiento cambian entre conceptos.

| Concepto | Modelo de interacción | Presencia y movimiento | Paletas |
| --- | --- | --- | --- |
| Materia | Escena editorial asimétrica. Una escultura a la izquierda; intención y controles a la derecha. | Superficie de cintas con volumen simulado, giro, deformación y orientación por cursor. | Nácar, Cobre, Glaciar |
| Enjambre | Espacio inmersivo, estado arriba, datos periféricos y entrada flotante. | Nube de partículas con proyección 3D. Esfera, toro de procesamiento, ondas al responder y dispersión de error. | Bioluz, Violeta, Fotones |
| Trama | Un espacio de trabajo con bloques de entrada, petición y resultado. | Rutas con señales móviles; bloques arrastrables mediante ratón y movibles con teclado. | Plano, Blueprint, Kraft |
| Umbral | Lanzador de acciones. Busca, filtra y ejecuta desde una ventana temporal. | Despliegue de la ventana y onda procedural de voz; la respuesta aparece debajo de la búsqueda. | Prisma, Obsidiana, Marfil |
| Mimo | Un compañero con rostro y un cuaderno de acciones. | Mirada que sigue el cursor, parpadeo, boca, expresiones por estado, rebote y saludo táctil. | Mango, Cereza, Cobalto |

Los colores tienen combinaciones completas de fondo, panel, texto, bordes y acentos. No solo cambia el brillo del indicador.

## Referencias consultadas

Estas son fuentes primarias: repositorios de sus autores y páginas de los propios proyectos. Se consultaron para estudiar modelos de interacción y movimiento. **No se descargaron, instalaron ni ejecutaron proyectos externos. No se copió código de esas bibliotecas.** Las maquetas usan implementaciones propias en JavaScript, CSS y Canvas 2D, sin dependencias de red.

| Proyecto y enlace | Qué se estudió | Cómo se interpreta para Kalix |
| --- | --- | --- |
| [React Bits · Aurora](https://reactbits.dev/backgrounds/aurora) y [repositorio React Bits](https://github.com/DavidHDev/react-bits) | Luz ambiental y respuesta al cursor. | Materia explora profundidad, continuidad y una presencia que ocupa una escena propia. No reproduce Aurora. |
| [WebGL Fluid Simulation](https://github.com/PavelDoGreat/WebGL-Fluid-Simulation) | Fluidez visual y reacción a fuerzas. | Referencia perceptual. Materia es una superficie procedural de cintas; no es una simulación física de fluidos. |
| [React 3D AI Assistant](https://github.com/Ibrahim-dvp/react-3d-ai-assistant) | Material iridiscente, mirada, partículas y reacción al toque. | Se separan dos ideas: Enjambre para partículas y Mimo para expresión. Ninguno usa sus shaders o sus recursos. |
| [React Flow / xyflow](https://github.com/xyflow/xyflow), [ejemplos](https://reactflow.dev/examples) | Nodos personalizados, arrastre, conexiones animadas y organización espacial. | Trama convierte entrada, intención y resultado en objetos del espacio de trabajo. Los conectores son ilustrativos; no existe un editor de automatizaciones real detrás. |
| [Raycast](https://www.raycast.com/) | Lanzador de acciones y uso del teclado como entrada principal. | Umbral cambia la premisa de una ventana siempre abierta por un acceso temporal a acciones de Kalix. |
| [cmdk](https://github.com/dip/cmdk) | Menú de comandos, búsqueda y selección. | Búsqueda normalizada con acentos, categorías, flechas, Enter y foco con Ctrl+K. Se implementó sin React. |
| [Rive Editor](https://www.rive.app/editor), [runtime Rive](https://github.com/rive-app/rive-wasm) | Animaciones y personajes que responden a entradas y estados. | Mimo tiene una matriz de puntos generada por código. Sus ojos y boca cambian según el estado de conversación. No es un archivo `.riv` ni un pet de ChatGPT. |
| [Motion](https://github.com/motiondivision/motion) | Transiciones, continuidad y movimiento elástico. | Referencia para el despliegue del lanzador y entradas de vistas. No se cargó la librería. |
| [React Bits · Pixel Transition](https://reactbits.dev/animations/pixel-transition) | Lenguaje pixelado y transiciones por bloques. | Referencia de personalidad visual para Mimo. El prototipo dibuja el rostro directamente; no implementa ese componente. |

Los proyectos ilustran posibilidades. Su tecnología, apariencia o documentación no prueban su rendimiento dentro de Kalix, ni implican que debamos migrar la aplicación a React.

## Qué puedes probar

- Cinco conceptos, catorce superficies cada uno: **70 combinaciones de concepto y superficie**.
- Quince paletas, tres por concepto.
- Seis estados: disponible, escuchando, pensando, respondiendo, error y silenciado.
- Ciclo automático de estados, pausa, velocidad e intensidad.
- Materia: orientación y deformación mediante cursor.
- Enjambre: desviación del campo al acercar el cursor y transición geométrica entre estados.
- Trama: arrastrar los encabezados; enfocarlos y usar flechas; añadir un bloque de ejemplo y reorganizar.
- Umbral: filtrar acciones, cambiar categoría, navegar con ↑/↓ y ejecutar con Enter. Ctrl+K enfoca la entrada dentro de la maqueta.
- Mimo: seguir el cursor y saludar mediante clic sobre el rostro o el botón «Saludar a Kalix».
- Recorridos simulados de órdenes, macros con nombre obligatorio, gestos con permiso, proveedores, calibración, conexión Google, selección de rutas, avisos, diálogos y bandeja.
- Notas y votos separados por concepto y superficie. Exportación a JSON.

## Cobertura de la aplicación actual

| Superficie | Alcance de la maqueta | Origen en Kalix |
| --- | --- | --- |
| Conversación | Entrada, respuesta, estado y navegación. En Trama la conversación pasa a bloques; en Umbral pasa a lanzador. | `kalix_window.py` |
| HUD | Cinco composiciones: ventana material, cápsula de partículas, herramienta horizontal, franja de comandos y compañero. | `kalix_overlay.py` |
| Gestos | Vista ilustrada de mano llave y actora, permiso, sensibilidad, seis comandos, falta de manos y error de cámara. | `gestos_menu.py`, `gestos_vista.py` |
| Bitácora | Línea temporal de acciones, filtro de avisos y detalle técnico. | Cajón de `kalix_window.py` |
| Macros | Inicio, contador, parada, nombre obligatorio y descarte. | `kalix_overlay.py` |
| Apariencia | Presencia, movimiento, texto, densidad, opacidades, fondo y HUD. | `kalix_settings.py` |
| IA y claves | Proveedores, modelo, claves de ejemplo, personalidad, memoria y conexión. | `kalix_settings.py` |
| Voz | TTS, velocidad, volumen, micrófono, ruido/eco, STT y su configuración. | `kalix_settings.py` |
| Sistema | Confirmación, nivel de seguridad, límites y arranque. | `kalix_settings.py` |
| Rutas y servicios | Descargas, capturas, scripts, clima, Google e IoT. | `kalix_settings.py` |
| Notificaciones | Éxito, progreso y recuperación de fallo. | `kalix_widgets.py` |
| Diálogos | Confirmar, reiniciar, restablecer, error, archivos y color. | Diálogos de Qt en `kalix_settings.py` y `kalix_overlay.py` |
| Bandeja | Mostrar/ocultar, inicio con Windows y cierre. | `kalix_window.py` |
| Biblioteca de movimiento | Comparación simultánea de seis estados en la presencia de cada concepto. | Propuesta para el espectro y estados actuales |

Los módulos sin ventana propia siguen representándose mediante acciones, conversación, actividad y avisos. No se han inventado interfaces funcionales para correo, calendario, archivos, multimedia o hardware.

## Honestidad de las simulaciones

La señal no procede de tu audio. Cámara, voz, conexiones, archivos, macros, notificaciones y operaciones del equipo son ejemplos. No se guardan preferencias en el Kalix real ni se leen credenciales. Los campos de claves son transitorios: no introduzcas secretos reales.

Los campos de ajustes permiten explorar la disposición del formulario. Solo los controles de diseño del inspector, la selección de concepto y el movimiento modifican la presencia visual. Los proveedores y motores muestran sus campos condicionales; los demás campos no cambian el funcionamiento de Kalix.

Notas y votos se guardan en `localStorage`, bajo `kalix.radical.v2`, junto a las selecciones del estudio. No se guardan valores escritos en campos de credenciales. La exportación contiene las notas y selecciones del estudio.

## Movimiento y recursos

El motor usa un reloj compartido y un límite de dibujo de aproximadamente 30 fotogramas por segundo. No se ha medido el rendimiento dentro de la aplicación nativa. Las escenas fuera del área visible dejan de animarse; una pestaña oculta suspende el ciclo; la pausa mantiene disponibles los controles. Se respeta `prefers-reduced-motion` al iniciar y se puede reanudar manualmente.

Los canvas pequeños reducen la cantidad de partículas. Enjambre utiliza 600 puntos en una escena grande y 160 en vistas pequeñas. Esa cantidad es una elección del prototipo, no una métrica del sistema.

No hay WebGL en esta implementación. La proyección de Enjambre y el volumen de Materia son cálculos de Canvas 2D. Tampoco se ha simulado una física real ni un material óptico físicamente correcto.

## Viabilidad en PyQt6

Estas son propuestas de implementación, no funciones ya incorporadas:

- **Umbral:** la estructura del lanzador puede construirse con widgets Qt, un modelo filtrable y animaciones de geometría/opacidad. Es la opción más directa para explorar un cambio de interacción sin efectos gráficos complejos.
- **Trama:** `QGraphicsScene` y `QGraphicsView` son una vía posible para bloques, arrastre y rutas. El modelo de bloques debe conectarse con estados reales de órdenes; no hace falta inventar otro motor de automatización.
- **Mimo:** el rostro matricial se puede dibujar con `QPainter`, con un reloj y estados compartidos con el núcleo. Su geometría procedural permite cambiar escala sin imágenes nuevas.
- **Materia:** se puede empezar con una versión de curvas dibujadas; una versión con materiales y sombreado más complejos requeriría evaluar renderizado acelerado. Conviene medirla mientras Kalix escucha y habla.
- **Enjambre:** conviene evaluar primero la carga de una versión con menos puntos. Si se desea una nube más densa, habrá que escoger una ruta acelerada y medir su interacción con audio, gestos y empaquetado.

Referencia técnica primaria para esas opciones: [documentación de Qt 6 / Graphics View](https://doc.qt.io/qt-6/graphicsview.html), [QPainter](https://doc.qt.io/qt-6/qpainter.html) y [Animation Framework](https://doc.qt.io/qt-6/animation-overview.html). La aplicación actual ya usa Qt, hilos y señales; su lógica debe seguir separada del dibujo.

La decisión útil ahora es elegir la forma de interacción, la presencia y el ritmo que te gustan. Se pueden combinar piezas: por ejemplo, Umbral para trabajar, Mimo como HUD y Enjambre en modo de conversación.

## Archivos y verificación

`index.html`, `estudio.css`, `estudio.js` y `movimiento.js` forman el prototipo. `preview-*.png` son capturas de referencia. `verificar.cjs` ejecuta las comprobaciones opcionales con Playwright y Edge; `verificacion.json` registra el resultado obtenido, sus límites y cualquier fallo.

Para ejecutar la comprobación usa Node con Playwright disponible, o indica el módulo con `KALIX_PLAYWRIGHT_MODULE`. No hay dependencias de producción que instalar para abrir la maqueta.

La verificación automatizada comprueba dibujo variable en los cinco motores, inmovilidad al pausar, respuesta a estados, tamaños de pantalla, navegación, campos condicionales, recorridos, persistencia y ausencia de peticiones externas. El barrido de composición revisa 5 conceptos × 14 superficies × 5 anchos (1500, 1000, 768, 390 y 320 px) = **350 renderizados**. Las transiciones de entrada se desactivan durante esa medición para no confundir el desplazamiento temporal de un objeto con un desbordamiento final; los motores de animación se comprueban aparte con movimiento activo. No es una medición de fotogramas por segundo ni una prueba de la aplicación PyQt6.
