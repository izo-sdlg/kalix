# Controlar KALIX con la mano — ruta de construcción

La idea de partida era "controlar el PC con la cámara": mover el ratón,
hacer clic, cambiar de pestaña y colocar ventanas moviendo la mano delante
de la webcam.

La Fase 0 ya está medida, y lo primero que dejó claro es que esa idea son
**dos cosas con dificultad muy distinta**, y que la fácil es la que de
verdad se quería:

> **Cambiar de pestaña y colocar ventanas no necesita puntero.** Necesita
> gestos mapeados a atajos, y los atajos ya existen en KALIX. El puntero
> continuo -la mano como ratón- es la parte cara, cansada e imprecisa, y va
> al final del todo o no va.

La regla que manda en todas las fases, heredada de [PLAN_CUERPO.md](PLAN_CUERPO.md):

> **Con los gestos apagados, KALIX tiene que funcionar exactamente igual
> que hoy.** Los gestos suman; nunca se convierten en un punto de fallo
> nuevo.

## Estado

| | |
|---|---|
| Fase 0 · medir antes de escribir | ✅ hecha |
| Fase 1 · un solo dueño de la cámara | ✅ hecha · 2 comprobaciones en vivo pendientes |
| Fase 2 · gestos discretos, armados a mano | ⬜ pendiente |
| Fase 3 · el candado | ⬜ pendiente |
| Fase 4 · puntero continuo | 🗄️ condicionada a la Fase 2 |

## La arquitectura, en una frase

Un único hilo posee la cámara y reparte fotogramas; un intérprete convierte
manos en **intenciones**; el despachador que ya existe convierte intenciones
en acciones.

### La decisión que protege el futuro

**Los gestos emiten intenciones, no teclas.**

Un gesto reconocido produce el nombre de una intención
(`gesto_siguiente_pestana`) y entra por la misma tabla que la voz y el
texto, [kalix_intenciones.py:183](kalix_intenciones.py#L183). No pulsa
`ctrl+tab` directamente.

Si esto se hace mal ahora -el detector llamando a `pyautogui` a pelo- queda
un segundo sistema de control paralelo al que ya existe: dos sitios donde
cambiar qué hace cada cosa, dos sitios donde poner las confirmaciones, y
ninguna forma de que una orden por voz y un gesto compartan el mismo
camino. Es la única decisión de la Fase 2 que no se puede corregir barato
después.

## Lo que midió la Fase 0

Todo con esta cámara, esta luz y este escritorio. La sonda es
[herramientas/probar_gestos.py](herramientas/probar_gestos.py) y los
números se reproducen con `--guiado`.

| Medida | Valor | Lectura |
|---|---|---|
| Cobertura con la mano en cuadro | **99,7 %** | el seguimiento no se cae |
| Latencia de inferencia | **7,5 ms** (p95: 8,0) | sin picos |
| Mano → acción | **~40 ms** | umbral perceptivo: ~100 ms |
| CPU a 29 fps | **30-34 %** de un núcleo | a 15 fps baja a ~17 % |
| Captura de la webcam | 640x480 a 31 fps | el techo lo pone la cámara |

**Acierto del clasificador de fábrica**, 120 muestras por gesto:

| Gesto | Acierto | Confianza |
|---|---|---|
| `Closed_Fist` puño cerrado | 100 % | 0,83 |
| `Pointing_Up` señalar arriba | 100 % | 0,79 |
| `Thumb_Down` pulgar abajo | 100 % | 0,95 |
| `Victory` victoria | 100 % | 0,84 |
| `Thumb_Up` pulgar arriba | 100 % | 0,65 |
| `Open_Palm` palma abierta | 85 % | 0,66 |
| `ILoveYou` | descartado | pose incómoda, no fallo del modelo |

El 85 % de `Open_Palm` no es error de clasificación: 16 de sus 120
fotogramas fueron sin mano en cuadro. Con mano visible es ~98 %.
`Thumb_Up` acierta el 100 % pero con la confianza más baja de las seis:
si alguna se degrada con otra luz, será esa.

**El pellizco**, que es el clic:

```
cerrado llega hasta 0,13    abierto baja hasta 1,20
umbral de cierre 0,48       umbral de apertura 0,83
```

La distancia pulgar-índice va **dividida por el ancho de la palma**. Sin
normalizar, acercar la mano a la cámara agranda la separación en píxeles y
el umbral deja de valer; normalizado, el número significa lo mismo a 30 cm
que a un metro.

### Lo que se probó y se descartó

**Un venv aparte para MediaPipe.** Era la salida prevista si `mediapipe`
forzaba un downgrade de numpy, como avisa el comentario de TensorFlow en
[requirements.txt](requirements.txt). El `--dry-run` demostró que no lo
hace: numpy 2.4.6, torch 2.13.0, easyocr y opencv quedan intactos. El
módulo vive dentro del proceso de KALIX.

**Construirlo todo sobre geometría, ignorando el clasificador.** Se
descartó el clasificador tras una primera medida de 20 segundos sin guion,
donde el usuario alternaba gestos a ojo y el informe solo decía
`Open_Palm x404, None x149`. Esa conclusión era falsa: sin saber qué se
estaba haciendo en cada fotograma, un fallo del modelo y una pose mal hecha
son indistinguibles. Con el guion, seis de siete gestos van al 85-100 %.
De ahí sale el modo `--guiado` de la sonda, y la lección: **una medida sin
protocolo no es una medida.**

## El contrato: lo que no se rompe

Esto funciona hoy. Cualquier fase que lo degrade se revierte, por bien que
salgan los demás números.

| # | Capacidad | Dónde vive |
|---|---|---|
| G1 | Con los gestos apagados, KALIX funciona exactamente como hoy | todo el módulo detrás de un interruptor |
| G2 | El Modo Centinela sigue detectando presencia y pausando la música | `_sentinel_worker()`, [kalix_neural.py:2601](kalix_neural.py#L2601) |
| G3 | El freno de emergencia sigue parándolo todo, y ahora también los gestos | `AtajoDeEmergencia`, [kalix_hotkeys.py:92](kalix_hotkeys.py#L92) |
| G4 | El fusible anti-eco sigue armado con MediaPipe cargado en el proceso | `_fusible_deja_pasar()`, [voice_engine.py:732](voice_engine.py#L732) |
| G5 | Ninguna acción destructiva se dispara por un gesto sin confirmación | el mismo camino que la voz |
| G6 | Al desarmar los gestos, la cámara queda libre para el resto del sistema | `cancelar()`, [vision_engine.py:117](vision_engine.py#L117) |

G4 no es paranoia decorativa: `mediapipe` arrastra `sounddevice`, que carga
su propio PortAudio en el proceso. Se comprobó que PyAudio sigue viendo sus
31 dispositivos y resolviendo entrada y salida, pero **cargar la librería no
es lo mismo que convivir con el fusible funcionando**, y eso solo se sabe
con KALIX en marcha.

---

## Fase 0 · Medir antes de escribir ✅

Cuesta cero y decide si el resto tiene sentido. Ya está: todos los números
de arriba salieron de aquí, sin tocar una línea de KALIX.

**Qué se midió:** conflictos de dependencias, cobertura del seguimiento con
esta cámara y esta luz, latencia, CPU, acierto por gesto y separación del
pellizco.

**Criterio de parada:** si la cobertura hubiera bajado del 70 % o la
latencia hubiera pasado de 200 ms, el problema era el hardware y no se
arreglaba programando. No fue el caso.

## Fase 1 · Un solo dueño de la cámara ✅

Antes, `VisionEngine` abría la webcam con `cv2.VideoCapture(0, CAP_DSHOW)`
y el Modo Centinela la retenía mientras vigilaba. **En Windows, dos
consumidores no pueden abrir la misma cámara**: si el módulo de gestos la
abría por su cuenta, o fallaba él o se quedaba ciego el centinela.

Ahora la posee `CamaraCompartida`
([vision_engine.py:40](vision_engine.py#L40)): un hilo captura y guarda el
último fotograma, y los interesados se suscriben
([vision_engine.py:98](vision_engine.py#L98)). Se abre con el primero y se
suelta con el último. `start_camera()`, `stop_camera()` y
`check_presence()` conservan nombre y firma, así que `kalix_neural` no
cambió en ninguna de sus tres llamadas: lo que cambia es quién es el dueño
del dispositivo, no lo que ve quien vigila.

Cada suscriptor declara su cadencia y el hilo va al máximo pedido. El
centinela pide 5 fps -mira cada tres segundos-, los gestos pedirán 15.
Capturar siempre a 30 costaría un tercio de núcleo para que el centinela
tire 89 de cada 90 fotogramas.

**Comprobado con la webcam real:** un solo dispositivo, dos consumidores,
ambos con fotograma de 640x480; la cadencia sube a 15 al entrar los gestos
y vuelve a 5 al salir; el dispositivo se libera solo cuando se va el
último.

**Comprobado en la suite:** 16 tests nuevos en
[tests/test_camara_compartida.py](tests/test_camara_compartida.py), con una
cámara de mentira -una suite que necesita una webcam conectada acaba
desactivada-. La suite completa pasa de 658 a 674.

**G4, al nivel que se puede automatizar:** los 99 tests del fusible
anti-eco, la interrupción, la voz limpia y el umbral de escucha pasan con
`mediapipe` y su PortAudio cargados en el mismo proceso.

### Lo que encontró la fase

Un `print` con emoji dentro del hilo de captura **mataba el hilo**, de
forma intermitente, según si el stdout de turno admitía `reconfigure`. Es
exactamente el fallo que [kalix_console.py](kalix_console.py) se escribió
para prevenir, pero aquí el subsistema que se caía era el dueño único de la
webcam: la cámara se quedaba tomada y el centinela dejaba de ver sin decir
nada. Los diagnósticos del hilo pasan por `_avisar()`
([vision_engine.py:18](vision_engine.py#L18)), que no puede propagar una
excepción.

### Lo que queda por comprobar en vivo

Dos cosas que no se pueden automatizar sin una persona delante:

1. **Que el centinela sigue viendo una cara de verdad.** Los tests
   verifican la tubería con un cascade de mentira, porque la única captura
   de referencia del repositorio no tiene ninguna cara detectable. Que
   `check_presence()` diga `True` con alguien sentado delante hay que
   mirarlo.
2. **G4 completo:** `herramientas/medir_eco.py` con KALIX en marcha y el
   módulo de gestos cargado, contra la línea base de PLAN_ANTIECO.

**Criterio de parada:** si el centinela empeora, se para. Un gesto nuevo no
compensa una vigilancia rota.

## Fase 2 · Gestos discretos, armados a mano

Cinco gestos, no veinte. Cada uno emite una intención.

El reparto sale de lo medido, y es híbrido a propósito:

| Qué | Cómo se detecta | Por qué así |
|---|---|---|
| Poses estáticas | clasificador de fábrica | 85-100 % ya medido, cero código |
| Clic | geometría del pellizco | umbrales 0,48 / 0,83 ya medidos |
| Deslizar | muñeca a lo largo de N fotogramas | **no hay gestos de movimiento en el clasificador** |

El clasificador solo conoce poses quietas. Deslizar la mano -que era la
cabecera de la petición original- es movimiento en el tiempo y hay que
construirlo sobre los 21 puntos sí o sí.

**Mapeo propuesto.** Esto es una propuesta, no una decisión tomada: qué hace
cada gesto es cuestión de gusto y de qué se usa a diario.

| Gesto | Intención | Acción |
|---|---|---|
| Deslizar izquierda/derecha | `gesto_cambiar_pestana` | `ctrl+tab` / `ctrl+shift+tab` |
| `Victory` | `gesto_colocar_ventana` | `Win`+flechas, el snap de Windows |
| Pellizco | `gesto_clic` | clic en la posición actual |
| `Closed_Fist` | `gesto_parar` | desarma los gestos, no cierra nada |
| `Open_Palm` sostenida | `gesto_armar` | arma el modo (ver Fase 3) |

`Closed_Fist` va a "parar" y no a "cerrar pestaña" a propósito: es el gesto
con más acierto (100 %, confianza 0,83) y el más natural para frenar, y una
pestaña cerrada por error se recupera mal.

**Qué se mide:** falsos positivos por hora de uso normal con el modo armado.

**Criterio de parada:** si dispara solo mientras se gesticula al hablar, se
para y se va a la Fase 3 antes de añadir un gesto más.

## Fase 3 · El candado

Es la fase que separa un juguete de demo de algo que se puede dejar
encendido.

- **Apagado por defecto**, armado explícito por voz o por atajo.
- **Indicador visible** mientras está armado, en el HUD que ya existe
  ([kalix_overlay.py](kalix_overlay.py)).
- **Histéresis y antirrebote**: un gesto no dispara tres veces.
- **El freno de [kalix_hotkeys.py](kalix_hotkeys.py) desarma los gestos**
  además de todo lo demás (G3).

El riesgo real no es que un gesto no se reconozca: es que se reconozca uno
que no se hizo. Se gesticula al hablar, al leer y al pensar, y un clic en
el sitio equivocado puede ser destructivo.

**Qué se mide:** falsos positivos por hora con el modo **desarmado**. Tiene
que ser exactamente cero.

## Fase 4 · Puntero continuo 🗄️

La mano como ratón, en cualquier píxel. Se archiva a propósito, y solo se
desarchiva si después de usar la Fase 2 todavía se echa en falta.

Por qué se archiva: la mano tiembla y hace falta filtrado; la precisión
efectiva es la de un dedo gordo sobre una pantalla táctil; y el brazo en el
aire se cansa en dos o tres minutos (*gorilla arm*). Sirve para botones
grandes, no para arrastrar el borde de una ventana.

Si se hace, se hace en modo **relativo** -la mano empuja el cursor como un
joystick- y no absoluto: cansa mucho menos y es más preciso.

## Riesgos, dichos en voz alta

**El clic fantasma.** El que hunde estos proyectos. No se arregla con un
detector más listo, se arregla con el candado de la Fase 3. Por eso la
Fase 3 no es opcional ni va después de "que funcione".

**La cámara ocupada.** Si alguien vuelve a abrir `VideoCapture` por su
cuenta después de la Fase 1, el fallo es intermitente y se diagnostica
fatal: el centinela deja de ver o los gestos no arrancan, según quién llegue
primero.

**La luz.** Todos los números de arriba son con la luz que había ese día. El
clasificador puede degradarse a contraluz o de noche. `--guiado` está para
repetir la medida cuando cambien las condiciones, no solo para la primera vez.

**El coste de CPU.** 34 % de un núcleo a 30 fps compite con Whisper y
EasyOCR. Los gestos discretos se fijan a 15 fps (~17 %) desde el principio;
dejarlo a 30 "porque va bien" es cargarle un núcleo a KALIX sin ganar nada.

## Notas de implementación

Cosas que costaron tiempo en la Fase 0 y que no hace falta volver a
descubrir:

- **`mediapipe.solutions` no existe en MediaPipe 1.0.** El `mp.solutions.hands`
  de todos los tutoriales está eliminado. Solo queda la API de Tasks.
- **Los dos detectores no comparten nombre de método.** `HandLandmarker`
  usa `detect_for_video`; `GestureRecognizer` usa `recognize_for_video`.
- **Modo VIDEO, no IMAGE.** En VIDEO reutiliza la posición del fotograma
  anterior en vez de buscar la mano desde cero: más rápido y más estable.
- **Los modelos `.task` no vienen en el paquete.** Se bajan aparte, ~16 MB,
  y están en `.gitignore`.
- **`drawing_utils` tampoco existe.** La topología de la mano -qué punto se
  une con cuál- está en `HUESOS`, en la sonda.
- Los `W0000 inference_feedback_manager` y `Custom gesture classifier is
  not defined` al arrancar son ruido normal, no fallos.
