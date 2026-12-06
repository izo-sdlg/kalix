# Isla de Kalix

## Probar en el escritorio

Abrir `PREVISUALIZAR_ISLA.cmd` desde la raíz del proyecto. La muesca aparece en el centro del borde superior del monitor principal. Un clic abre las tarjetas. **Plegar** o **Esc** devuelve la isla a sus 102 × 29 píxeles lógicos. Para terminar, usar **×** en el panel o **Cerrar la isla** con clic derecho.

En **Actividad → Probar encargo**, la isla se pliega, cambia de expresión y muestra el resultado durante tres segundos. Repetirlo con **Sistema → Modo juego** activado para comparar. El reloj y la cuenta atrás usan el tiempo real. El correo, los textos copiados, el volumen y las métricas de la vista previa son ejemplos. Soltar un archivo conserva su nombre en memoria durante la sesión.

**Spotify.** La tarjeta toma la carátula, canción, artista y posición de la sesión que la aplicación de escritorio publica en Windows. Su botón circular permite reproducir o pausar. Pulsar la carátula abre el reproductor con anterior, siguiente y progreso. Spotify determina qué controles están disponibles. En ausencia de sesión, la vista previa permite probar tres pistas identificadas como **Demo**. La isla conectada muestra el estado de espera. Los dispositivos reales se eligen en Spotify.

## Usar Kalix desde la isla

Iniciar `INICIAR_KALIX.cmd`. Un clic en la muesca superior despliega los widgets y la entrada de texto. **Enviar** abre la conversación con el mismo núcleo que atiende la voz. **Espacio** da acceso a conversación, contexto, encargos, momentos, rutinas, bitácora y Mimo. **Voz y gestos** reúne el micrófono, las capturas, la lectura de pantalla, los modos, las macros y el control de manos. El selector superior cambia de herramienta. Tanto las preferencias de la isla como las cinco secciones de ajustes de Kalix se editan dentro de la misma ventana.

**Plegar** libera el escritorio y conserva la página y sus datos. **‹ Isla** vuelve a los widgets. La bandeja permite volver a mostrar la isla si se configuró el inicio oculto. **Apagar Kalix** está disponible en la bandeja y en el menú contextual de la isla. Los selectores de archivos y las confirmaciones del sistema siguen siendo diálogos transitorios.

**Escritorio** permite consultar el correo con Kalix, traer el texto copiado al editor de contexto o añadir documentos al encargo actual. Soltar documentos locales sobre la muesca abre el borrador con los materiales adjuntos. **Preparar entrega** inicia el procesamiento cuando el objetivo y el plan están listos.

En **Sistema → Volumen**, la tarjeta muestra la salida predeterminada de Windows. Puedes silenciarla, reactivar el sonido o ajustar su nivel al soltar el deslizador. Los cambios del teclado o del mezclador se reflejan mientras la tarjeta o el control están visibles.

En **Ajustes → Audio y baile**, reproducir sonido en una aplicación de Windows y elegir su ejecutable. La lista se actualiza automáticamente. El medidor muestra el pico de sus sesiones de salida y la cara reacciona a su intensidad. Las pestañas que comparten un ejecutable de navegador cuentan como una sola aplicación. **Aplicar** recuerda la elección en `.kalix-preview/preferencias-isla.ini`; **Cancelar** recupera la selección anterior. La isla reanuda la detección si el programa se cierra y vuelve a reproducir. Para parar la detección, elegir **Desactivado** y aplicar.

## Referencias y cobertura

| Reel | Referencia identificada | Presente en esta primera prueba | Pendiente |
|---|---|---|---|
| [Widgets de escritorio](https://www.instagram.com/reel/DflA253Icca/) | La publicación enumera expresiones, CPU/RAM, modo juego, correo, copiados, reproducción en el teléfono y color de la canción. | Tarjetas de ejemplo, bandeja, fragmentos, modo juego manual, selector de dispositivo y color por pista. | Datos reales, detección de juegos, transmisión de música y composición de todas las tarjetas en una sola vista. |
| [Expresiones](https://www.instagram.com/reel/DflcUKtGSgW/) | Ojos luminosos en una muesca negra. La publicación describe reacciones a música, tareas, regreso, siesta y toques. | La isla y la vista previa incluyen siesta, regreso y toque, además del parpadeo y los estados del asistente. Se pueden probar en **Apariencia**. [Muestra animada](kalix-expresiones.gif) | Contrastar poses y tiempos con el vídeo original. |
| [Flujo de trabajo](https://www.instagram.com/reel/DeZRJkXyH56/) | Panel desplegado con tarjetas hacia 00:14. La publicación describe progreso, confirmaciones y soltar archivos. | Actividad y resultados de las órdenes en la isla conectada. La vista previa permite practicar con ejemplos. | Revisión de confirmaciones y entrega de archivos al flujo de contexto elegido. |
| [Configuración](https://www.instagram.com/reel/DfK0j0oyZFH/) | Hacia 00:24 se distingue una ventana oscura con navegación lateral y controles en tarjetas. | Apariencia, Audio y baile, Actividad y Spotify con vistas previas y guardado independiente. | Adaptar las cinco secciones de preferencias de Kalix. El vídeo solo permite identificar la distribución. |
| [Música y enfoque](https://www.instagram.com/reel/DfF_ipuSiDh/) | Hacia 00:06 se ven tres tarjetas, incluida la de música con un control de reproducción y el tiempo de enfoque. La publicación también menciona volumen. | Spotify de escritorio con carátula y controles reales, temporizador con pausa y volumen de Windows en la isla conectada. | Selección del dispositivo de reproducción de Spotify. |

Las dimensiones, la duración de la transición y el reparto en tres pestañas son decisiones de la maqueta para evaluar el espacio que ocupa. Los tiempos indicados en la tabla corresponden a fotogramas revisados.

## Integración por etapas

1. **Comprobar comodidad y acceso.** Probar con las aplicaciones habituales, al cambiar el escalado de Windows y con varios monitores. Acordar si la isla debe abrirse por clic o al acercar el puntero. El prototipo usa clic para evitar aperturas accidentales.
2. **Mostrar actividad en modo de solo lectura.** Conectar la señal de comandos, los estados de voz y las métricas del monitor que ya recibe `KalixWindow`. Comprobar que plegar y desplegar la isla durante una orden mantiene una sola ejecución. La isla debe poder cerrarse sin cerrar el núcleo.
3. **Conectar controles por separado.** Usar el controlador de micrófono y las órdenes existentes de volumen y Spotify. Kalix ya puede buscar y reproducir en Spotify, pero la lectura de carátula, estado de reproducción y dispositivos necesita una integración específica. El gestor de Google ya lee correo y el controlador nativo lee el portapapeles actual. Un historial continuo requiere definir cuándo capturar y cuándo borrar. Mantener el temporizador en un único propietario para que no se duplique al cambiar de vista.
4. **Trasladar Preferencias.** Reutilizar la carga, el guardado y la aplicación en caliente de Apariencia, IA y claves, Voz, Sistema y Rutas y servicios. Probar Cancelar, Guardar, restablecimiento de una sección y reinicio solicitado, con configuración temporal.
5. **Ensayar el inicio opcional.** Inventariar por intención y por punto de entrada antes de activar el nuevo arranque. Verificar voz y texto, controles del HUD, captura y lectura de pantalla, gestos y freno de emergencia, macros, agenda, contexto, encargos, momentos, rutinas, bitácora, descargas, Mimo y servicios configurados. Mantener el acceso de bandeja al espacio completo y probar el retorno al arranque anterior.

## Referencia para volver atrás

La copia de partida está en `kalix_backups/antes_isla/20261110-232615.zip`. Contiene los 309 archivos existentes que Git seguía o mostraba como nuevos y no ignorados al iniciar esta etapa. Se verificaron el índice y el CRC del ZIP. Su alcance es el código, las pruebas y los recursos de proyecto; el entorno virtual, las credenciales y las bases locales ignoradas quedan fuera. La vista previa tiene un lanzador propio y no carga la configuración ni las bases de Kalix.

Antes de conectar componentes reales se ejecutaron `test_interfaz.py`, `test_materia.py` y `test_superficies_materia.py` con Qt fuera de pantalla. Pasaron 74 de 75 en conjunto. La prueba que redimensiona la bitácora falló en el grupo y pasó al repetirla por separado. Conviene volver a comprobarla antes de cambiar la ventana principal.
