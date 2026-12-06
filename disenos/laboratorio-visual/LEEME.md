# Kalix · laboratorio de rediseño

Abre **index.html** con tu navegador. Funciona sin instalación, servidor, internet ni dependencias externas.

Esta exploración propone una identidad completa para la aplicación de escritorio. No modifica el código de PyQt6, los archivos de configuración, las cuentas, las macros ni las credenciales de Kalix.

## Tres direcciones

| Dirección | Jerarquía y composición | Carácter |
| --- | --- | --- |
| Órbita | Espectro central, conversación debajo, datos a la derecha, HUD vertical | Oscuro, violeta suave, superficies redondeadas |
| Lino | Saludo y conversación primero, espectro lateral pequeño, datos en franja inferior, HUD con acciones en dos columnas | Claro, cálido, saludo con serif, acento terracota |
| Terminal | Indicador compacto junto al título, respuesta arriba, controles densos, datos técnicos a la derecha | Verde sobrio, monoespaciado, esquinas rectas |

Cada dirección se aplica a todas las vistas. No son solamente tres paletas. Las composiciones de conversación y HUD cambian, y la tipografía, espaciado, superficies y controles se propagan al resto del sistema.

## Cómo explorar

1. Cambia entre Órbita, Lino y Terminal con los tres selectores superiores.
2. Recorre las 16 vistas con la navegación izquierda.
3. Usa «Estado de prueba» o «Reproducir flujo» para comparar escucha, reposo, respuesta, ejecución con cola, silencio y error de conexión.
4. Prueba los ocho recorridos de la sección «Pruebas de recorrido».
5. Marca lo que te gusta y escribe observaciones. Cada combinación de diseño y pantalla tiene sus propias notas.
6. Exporta las notas para compartirlas y decidir la siguiente iteración.

Las notas, votos, dirección y estado se guardan en `localStorage` de este navegador, bajo `kalix.design-lab.v1`. Los formularios de ajustes son ejemplos transitorios y no persisten. El archivo exportado contiene tus notas; no contiene contraseñas ni valores escritos en las credenciales de ejemplo. Si el navegador no permite guardar preferencias para archivos locales, aparece un aviso para exportar antes de cerrar.

## Cobertura de la interfaz actual

El inventario se obtuvo de las clases Qt y de los puntos de construcción de ventanas, menús y diálogos. Incluye el estado de trabajo actual del repositorio, que ya contenía cambios locales. No se importaron ni ejecutaron los módulos del asistente durante el análisis.

| Vista del laboratorio | Superficies y controles cubiertos | Código de origen |
| --- | --- | --- |
| Conversación | Barra superior, estado, proveedor, espectro, entrada de texto, micrófono, respuesta, indicadores de máquina y red, atajos, cola | `kalix_window.py:265` |
| HUD flotante | Estado, grabación, micrófono, gestos, captura, lectura, estudiante, trabajo, consola | `kalix_overlay.py:174` |
| Control por gestos | Cámara, permiso de palma llave, mano actora, sensibilidad, última acción, seis comandos | `gestos_menu.py:14`, `gestos_vista.py:14` |
| Bitácora | Historial y consola técnica, separación visual de resultados y errores | Cajón de `kalix_window.py:465` |
| Grabación de macros | Inicio, contador, parada, nombre obligatorio, descarte y confirmación | `kalix_overlay.py:451` |
| Apariencia | Identidad, forma y tamaño del espectro, respuesta completa/progresiva/karaoke, movimiento, opacidades, fondo, densidad, tema, HUD, colores individuales | `kalix_settings.py:730` |
| IA y claves | Gemini, OpenRouter y Ollama; respaldo, personalidad, credenciales, modelos, memoria y resultados de conexión | `kalix_settings.py:1037` |
| Voz y escucha | TTS, velocidad, volumen, micrófono, umbral, medición de ruido y eco, nombre opcional, espectro reactivo, STT, modelo/cómputo, interrupción | `kalix_settings.py:1329` |
| Sistema | Seguridad, confirmaciones y su validez, ciclos del piloto, tiempo de scripts, freno, inicio minimizado | `kalix_settings.py:1716` |
| Rutas y servicios | Descargas, capturas, scripts, ciudad, importación de credenciales, conexión Google, IFTTT y dispositivos | `kalix_settings.py:1782` |
| Notificaciones | Inicio, éxito, fallo, descarga, progreso y cierre | `kalix_widgets.py:11` |
| Diálogos | Confirmación, reinicio, restablecimiento parcial/total, error y detalle técnico, selector de archivo/carpeta y color | `QMessageBox`, `QFileDialog`, `QColorDialog` en `kalix_settings.py`; nombre de macro en `kalix_overlay.py` |
| Bandeja y modo fantasma | Mostrar/ocultar, iniciar con Windows, apagar, aviso de segundo plano | `kalix_window.py:1928`, `kalix_window.py:1996` |
| Espectro y estados | Indicadores reutilizables y diferencias entre voz, ejecución, silencio y fallo | `kalix_espectro.py:34`, `kalix_espectro.py:460`, `kalix_neural.py:171` |
| Pruebas de recorrido | Ocho tareas guiadas para comparar los diseños | Herramienta del laboratorio |
| Mapa de cobertura | Inventario navegable y contexto de cada superficie | Herramienta del laboratorio |

Las primeras catorce vistas representan superficies, componentes o recorridos de la aplicación. Las últimas dos son herramientas de evaluación. En total hay **42 combinaciones de diseño y superficie de producto**, además de las seis combinaciones del laboratorio.

## Hallazgos del análisis

- **Ya existe una base visual compartida.** `kalix_paletas.py` centraliza colores para ventana, HUD, espectro y ajustes. Es un buen punto de partida para llevar una dirección elegida a Qt.
- **Los gestos forman una familia aparte.** `gestos_menu.py` declara tres diseños propios y sus colores. El rediseño debería conectarlos al mismo sistema de identidad de Kalix, preservando sus controles de cámara y sensibilidad.
- **El espectro tiene mucho peso en las propuestas anteriores.** `rediseno_interfaz.html`, `rediseno_parte2_circular.html` y `fusion_configurable.html` exploran vidrio, instrumentos, círculos, texto y personalización. Este laboratorio amplía la cobertura al resto de la interfaz y mantiene esas propuestas intactas.
- **La jerarquía se puede simplificar.** La ventana repite indicadores de CPU y RAM entre el riel y las tarjetas. Las propuestas concentran los datos en una zona para dar más espacio a la conversación.
- **Los estados son dos sistemas diferentes.** El espectro usa reposo, escuchando y hablando. La cola usa encolado, ejecutando, terminado, cancelado y fallido. La propuesta los muestra con etiquetas distintas, sin equiparar silencio con ausencia de tareas.
- **Los ajustes reales tienen cinco secciones.** La descripción histórica de la clase menciona seis, pero `SettingsWindow.SECCIONES` agrupa rutas y servicios. Se tomó la estructura construida actualmente como referencia.
- **La consola y la bitácora comparten implementación.** No hace falta inventar otra ventana técnica. La maqueta propone una presentación legible, conservando el formato de consola como detalle.
- **No todo módulo necesita una pantalla.** Archivos, inventario, correo, calendario, multimedia, RGB, RetroArch, terminal y automatización devuelven información por conversación, bitácora o avisos. `native_ui.py` es un controlador de ventanas de Windows, no una interfaz propia de Kalix.
- **Los selectores nativos conviene preservarlos.** El laboratorio ilustra su contexto, sin proponer reemplazar las funciones del selector de Windows.
- **La legibilidad merece una prueba propia.** Las variantes permiten comparar superficies sólidas y una jerarquía estable sin depender de la foto de fondo. Un futuro fondo personalizable no debería reducir el contraste de los textos.

## Cambios propuestos, diferenciados de lo existente

El filtro de errores de la bitácora, los mensajes de recuperación en línea, la presentación gráfica de una confirmación de acción y el pequeño editor IoT son **propuestas**. En la aplicación actual varios de esos resultados llegan como texto, diálogos genéricos o un editor externo. Los botones del laboratorio permiten valorar ese cambio, sin afirmar que exista ya en Kalix.

El panel real de gestos dispone de diseños propios y una cámara real; en el laboratorio una ilustración y estados seleccionables reemplazan la cámara para comparar la composición. No son fotogramas ni mediciones del usuario.

## Alcance de las pruebas

Todo el contenido de producto es ilustrativo: cifras de CPU y red, modelos mostrados, grabaciones, descargas, conexiones, calibraciones y respuestas. El campo de orden usa respuestas deterministas. No se solicita cámara o micrófono, no se envían mensajes, no se consulta ninguna API y no se controla el sistema operativo.

Los ajustes se pueden manipular para comprobar su disposición, pero no todos alteran la maqueta: la dirección cambia el diseño completo; la forma cambia la miniatura del espectro; los deslizadores actualizan sus valores; el proveedor y motor STT cambian sus campos. Los demás controles representan el formulario y el estado que habría que conectar al núcleo durante una implementación posterior.

Las pruebas del laboratorio verifican la maqueta en el navegador. No sustituyen las pruebas de PyQt6, del audio, de la cámara o de la aplicación empaquetada.

Verificación realizada: **16 vistas × 3 direcciones × 4 anchos (1440, 768, 390 y 320 px) = 192 renderizados**, sin errores de JavaScript ni desbordamientos horizontales detectados. Pasaron nueve grupos de comprobaciones de interacción: estados y texto seguro; macros; gestos; proveedores; transcripción y calibración; Google y rutas; diálogos; bandeja; persistencia y exportación de notas. Se inspeccionaron las capturas de las tres conversaciones, el panel de gestos y la versión estrecha.

## Archivos

- `index.html`: punto de entrada.
- `laboratorio.css`: tres sistemas visuales y adaptación a pantallas estrechas.
- `laboratorio.js`: vistas, interacciones simuladas y notas locales.
- `verificar.cjs`: comprobación automatizada opcional con Playwright y Edge.
- `verificacion.json`: resultados de la última verificación completada, cuando está presente.
- `preview-*.png`: capturas de la última comprobación visual, cuando están presentes.

Para ejecutar la comprobación, usa un entorno de Node con Playwright disponible. Puedes indicar su ubicación mediante `KALIX_PLAYWRIGHT_MODULE`. El navegador por defecto es Edge; se puede cambiar con `KALIX_BROWSER_CHANNEL`.

## Siguiente decisión de diseño

Primero elegir jerarquía de conversación y tamaño de presencia; después revisar HUD y ajustes en esa dirección. Se pueden mezclar decisiones concretas: por ejemplo, conversación Lino, HUD Órbita y densidad Terminal. Las notas por superficie permiten hacerlo sin imponer una elección global prematura.

La migración a PyQt6 debe hacerse después de esa revisión: tokens de color/tipografía/espaciado, componentes reutilizables, ventana principal, HUD y gestos, ajustes, y finalmente estados y diálogos. Los hilos y señales de voz, gestos y núcleo deben mantenerse fuera de la capa de estilo.
