# Kalix · De una interfaz a otras formas de trabajar

Esta ronda parte de una elección concreta: **composición de Materia + presencia de Enjambre + una mascota como Mimo + paletas Nácar y Glaciar**.

Abre `index.html` o haz doble clic en `ABRIR_MAQUETAS.cmd`. La pestaña **Tu mezcla** reúne esa elección. Las otras cuatro pestañas son propuestas de producto, con recorridos que puedes completar. Todo funciona localmente en el navegador, sin instalación ni servidor.

## La pregunta cambió

Las primeras rondas preguntaban cómo debía verse Kalix. Esta pregunta es diferente: **¿en qué momento, en qué lugar y con qué resultado debería intervenir?**

Por eso no se vuelve a vestir el mismo conjunto de conversación, espectro, ajustes y HUD. Se exploran cuatro modelos:

| Experiencia | Punto de entrada | Superficie principal | Qué puedes terminar |
| --- | --- | --- | --- |
| Aquí mismo | Una selección en tu aplicación | Documento y acciones contextuales | Poner un resultado junto a su fuente y convertirlo en un encargo |
| Un resultado | Un objetivo y sus materiales | Plan visible y entrega | Revisar, ejecutar, recuperar un paso y descargar un documento ficticio |
| Donde lo dejé | Una idea que quieres retomar | Momentos de trabajo y sus fuentes | Elegir contexto útil y continuar con él |
| Mira cómo lo hago | Una demostración | Escena de ensayo y receta editable | Corregir el orden, comprobarlo y nombrar una rutina de ejemplo |

Son alternativas que pueden convivir. No hace falta convertirlas en cuatro aplicaciones ni elegir una nueva identidad para cada una.

## Investigación de proyectos parecidos a Kalix

Se revisaron los README y la documentación pública de estos ocho repositorios. Son proyectos de asistentes, trabajo con agentes, contexto o compañía de escritorio, no bibliotecas de efectos visuales. Las funcionalidades descritas aquí son las declaradas por sus autores; no se instalaron ni se ejecutaron sus aplicaciones.

| Repositorio primario | Cercanía con Kalix | Aporte a las maquetas |
| --- | --- | --- |
| [NOVA](https://github.com/wasmiester/NOVA) | Asistente de voz para Windows, herramientas sobre aplicaciones y una presencia flotante. Su README describe tamaños de overlay que comparten estado. | La ayuda puede aparecer sobre el trabajo y cambiar cuánto espacio ocupa. Influyó en **Aquí mismo**. |
| [Interpreter Workstation](https://github.com/openinterpreter/interpreter-workstation) | Entorno de trabajo para agentes sobre el ordenador, con archivos, modelos configurables y separación entre interfaz y runtime. Documenta objetivos persistentes. | Un encargo merece materiales y entregables propios. Influyó en **Un resultado**. |
| [UI-TARS Desktop / Agent TARS](https://github.com/bytedance/UI-TARS-desktop) | Agentes que interactúan con aplicaciones, navegador y ordenador. La documentación muestra estado y retroalimentación de las acciones. | La interfaz debe explicar qué paso actúa y sobre qué superficie. Influyó en **Aquí mismo**, **Un resultado** y el ensayo del **Taller**. |
| [Leon](https://github.com/leon-ai/leon) | Asistente personal con herramientas, contexto, memoria y diferentes modos de ejecución. El README distingue la vista previa de desarrollo de su arquitectura anterior. | Distinguir una intención, una acción controlada y una secuencia revisable. Influyó en encargos, memoria y rutinas. |
| [Screenpipe](https://github.com/screenpipe/screenpipe) | Contexto del trabajo sobre el ordenador, búsqueda y línea temporal. Su documentación describe historial de pantalla y transcripciones. | Retomar un momento mediante sus fuentes, en lugar de buscar solo un mensaje. Influyó en **Donde lo dejé**. La maqueta propone momentos elegidos, no captura continua. |
| [Khoj](https://github.com/khoj-ai/khoj) | Asistente personal con búsqueda sobre documentos, agentes y herramientas; admite modelos locales o servicios. | Recuperar materiales relacionados y dar procedencia a una respuesta. Influyó en las fuentes de **Donde lo dejé**. |
| [Project AIRI](https://github.com/moeru-ai/airi) | Compañero con voz y presencia de personaje, con versiones web y de escritorio; el repositorio describe avatares, mirada y animaciones. | La compañía puede tener un lugar independiente del área de trabajo. Influyó en el papel de la mascota. |
| [Open-LLM-VTuber](https://github.com/Open-LLM-VTuber/Open-LLM-VTuber) | Asistente conversacional con voz, interrupción y avatar. Documenta alternancia entre ventana y compañero de escritorio transparente. | Separar presencia, conversación y compañía manteniendo un mismo contexto. Influyó en **Aquí mismo** y la mezcla elegida. |

### Fuentes específicas que sostienen esas observaciones

- [NOVA / README](https://github.com/wasmiester/NOVA/blob/main/README.md), especialmente «The Overlay» y su descripción de herramientas.
- [Interpreter Workstation / README](https://github.com/openinterpreter/interpreter-workstation/blob/main/README.md), arquitectura, objetivos y flujo de documentos.
- [UI-TARS Desktop / README](https://github.com/bytedance/UI-TARS-desktop), presentación de Agent TARS, eventos e interfaz de acciones.
- [Leon / README](https://github.com/leon-ai/leon), estado del proyecto, modos de ejecución y capas de memoria.
- [Screenpipe / README](https://github.com/screenpipe/screenpipe), búsqueda y «Timeline view».
- [Khoj / README](https://github.com/khoj-ai/khoj), «Overview» y búsqueda de documentos.
- [AIRI / README](https://github.com/moeru-ai/airi/blob/main/README.md), compañero de escritorio, avatares, mirada y expresiones.
- [Open-LLM-VTuber / README](https://github.com/Open-LLM-VTuber/Open-LLM-VTuber), modos de escritorio, voz y avatar.

Las composiciones y los recorridos de esta ronda son una **interpretación propia** de esos patrones para Kalix. No se copió código, se descargaron recursos de personajes ni se importaron interfaces de los proyectos consultados.

## Tu elección se convierte en una identidad compartida

- **Materia** aporta espacio, composición asimétrica y títulos editoriales. Su escultura de cintas deja de ser la presencia de Kalix.
- **Enjambre** aporta el indicador de actividad. En la mezcla elegida conserva su nube; en el contexto se recoge en el borde; entre herramientas se convierte en una señal que viaja; en memoria puede agrupar materiales.
- **Mimo** se mantiene como compañía procedural, con rostro y mirada. Sus mensajes se refieren a lo que está pasando en el recorrido. No sustituye a la entrega ni a los controles.
- **Nácar y Glaciar** son las únicas paletas de producto de esta ronda. Se pueden cambiar sin reiniciar el recorrido ni perder las decisiones que llevas tomadas.

La nube y la mascota son dos cosas distintas: **actividad del asistente** y **compañía**. Puedes pausar el movimiento o esconder la mascota por separado. No se usa la mascota para obligarte a pasar por una conversación.

## Recorridos completos

### Aquí mismo

1. Elige Apuntes, Fuentes o Pendientes en el documento de ejemplo.
2. Pulsa un fragmento para seleccionarlo.
3. Pide una explicación breve o tres preguntas.
4. Coloca el resultado junto a la fuente. «Deshacer» lo devuelve a la lente contextual.
5. Continúa esa selección como un encargo, o guarda el punto para retomarlo.

La aplicación representada ocupa el centro. La nube aparece en el borde y la ayuda se ancla al contexto. Es una propuesta de ayuda sobre otras aplicaciones, no una captura de tu escritorio real.

### Un resultado

1. Elige exposición, orden de descargas o sesión de estudio.
2. Revisa materiales y cambia el texto de los tres pasos con el icono de edición.
3. Inicia el trabajo, páusalo o simula un bloqueo.
4. Recupera el paso y observa la entrega mientras se completa.
5. Revisa el documento, compara antes/después y descarga el archivo ficticio.

La entrega tiene una superficie propia y su procedencia se conserva. La ejecución simulada no se presenta como razonamiento interno del modelo: son pasos de trabajo visibles.

### Donde lo dejé

1. Busca «mapa», «repaso» o una exposición en la colección ilustrativa.
2. Elige un momento para ver el material y lo que quedó pendiente.
3. Abre sus fuentes para saber de dónde procede cada pista.
4. Excluye un momento del contexto de la maqueta; puedes volver a usarlo después.
5. Retoma y continúa como un encargo con esa procedencia.

La propuesta no presupone grabar continuamente la pantalla. El modelo inicial consiste en conservar puntos elegidos del trabajo, con fuentes visibles y control sobre lo que se reutiliza.

### Mira cómo lo hago

1. Activa la demostración.
2. Abre «Apuntes de clase.md», crea un resumen y guárdalo en la segunda ventana.
3. Revisa la receta registrada. Puedes cambiar el orden o retirar pasos.
4. Ensaya: un orden incorrecto se señala; un orden válido recorre apertura, resumen y guardado. Puedes pausar y continuar.
5. Pon un nombre y elige un disparador propuesto de voz, gesto o atajo.
6. Guarda la rutina de ejemplo.

«Si falta la carpeta, crearla» propone una condición visible. El ensayo y la validación son deterministas: la maqueta no entrena un modelo ni observa tus acciones fuera de las ventanas dibujadas.

## Relación con el Kalix actual

El análisis local de esta ronda revisó las interfaces existentes y los puntos de entrada de `MacroEngine`, `TaskSimplifier`, `AutopilotEngine`, `MemoryBank` y `KalixScheduler`. La propuesta distingue lo que ya tiene una base de lo que requeriría capacidades nuevas.

| Experiencia | Base que existe | Trabajo necesario para convertirla en función real |
| --- | --- | --- |
| Ayuda en contexto | Overlay, lectura de pantalla, control de ventanas y acciones | Definir cómo se selecciona el contexto, cómo se identifica la aplicación y cómo se ancla una acción o resultado. No basta con cambiar estilos del HUD. |
| Encargos con entrega | Guía por pasos en `task_simplifier.py`, estados de órdenes, herramientas de archivos y automatización | Modelo de encargo persistente, eventos de progreso, referencias a materiales, recuperación y revisión de artefactos. La reproducción de macros no equivale a un ejecutor general de objetivos. |
| Retomar trabajo | Búsqueda y conversaciones en `kalix_memory.py` | Guardar puntos de trabajo con tiempo, procedencia y estado; ofrecer selección y exclusión. La memoria vectorial actual no equivale a una línea temporal visual del escritorio. |
| Enseñar rutinas | Captura de eventos y reproducción en `macro_engine.py`; gestos y atajos existentes | Traducir eventos a pasos editables, validar dependencias, ensayar y añadir condiciones/disparadores. No se puede asumir que un clic grabado ya comprende una intención. |
| Compañía | Estados de voz y overlays existentes | Componente de mascota que escuche el mismo estado del núcleo, con foco, tamaño y espacio propios. La gráfica procedural se puede estudiar sin depender de recursos de terceros. |

Los encuadres de documentos y aplicaciones dibujados aquí ilustran el producto futuro. No afirman que Kalix pueda hoy observar, editar o reconstruir esos contextos con esos controles.

## Qué se conserva y qué no cambia en el repositorio

Esta ronda se guarda en `disenos/kalix-futuros/`. Los módulos del asistente, las credenciales, la configuración y los diseños de las rondas anteriores permanecen como estaban. No se importó ni arrancó el núcleo de Kalix para producir estas maquetas.

No se conectan cuentas, se consulta tu historial, se encienden cámara o micrófono ni se registran teclas globales. Los archivos de las escenas son ficticios. Las descargas son archivos de ejemplo generados por el propio prototipo. La única persistencia del estudio es la elección de paleta, movimiento, mascota y tus notas/votos en `localStorage`, bajo `kalix.product-futures.v3`.

Las notas se separan por experiencia y se pueden exportar a JSON. La navegación de las experiencias cancela los temporizadores activos y conserva los estados pausados dentro de la sesión de la maqueta.

## Verificación

`verificar.cjs` usa Playwright y Edge para comprobar las maquetas. Puede indicarse la ubicación del módulo mediante `KALIX_PLAYWRIGHT_MODULE`.

El barrido revisa cinco vistas —la mezcla elegida y cuatro experiencias— en dos paletas y cinco anchos (1500, 1100, 768, 390 y 320 px): **50 composiciones**. Las animaciones se comprueban por separado: el dibujo cambia mientras corre y queda estable al pausar. Se respeta la preferencia de movimiento reducido.

Los recorridos comprueban selección contextual, deshacer, transferencia de contexto a un encargo, validación del plan, pausa, recuperación, revisión y descarga; fuentes, exclusión y reanudación; demostración, orden inválido, corrección, ensayo, nombre obligatorio y guardado; además de mascota, notas y exportación.

La primera ejecución detectó que el globo de la mascota interfería con la continuación de una tarea. Se reservó un lugar propio para la compañía en las superficies de trabajo y se volvió a verificar el recorrido.

`verificacion.json` conserva los resultados. Las capturas `preview-*.png` muestran estados iniciales y recorridos completados. Estas pruebas verifican un prototipo de navegador, no el rendimiento de voz, visión o renderizado de una implementación nativa.

## Propuesta de dirección

La combinación que más sentido tiene explorar primero es **Aquí mismo como acceso cotidiano y Un resultado como espacio al que se expande el trabajo**. Donde lo dejé aporta continuidad; Mira cómo lo hago aporta personalización. Eso permite que Kalix crezca alrededor del trabajo del usuario sin convertir cada capacidad en otra ventana permanente.

Es una recomendación de producto para discutir mediante las maquetas. Antes de implementarla en PyQt6, conviene elegir un recorrido real pequeño y comprobarlo con los motores existentes.
