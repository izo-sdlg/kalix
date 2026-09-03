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
| Fase 2 · gestos discretos, armados a mano | ✅ escrita · 3 de 5 gestos probados en vivo |
| Fase 3 · el candado | ⬜ pendiente · mecanismo ya medido |
| Fase 4 · puntero continuo | 🗄️ condicionada a la Fase 2 |
| Fase 4 · cada mano su objetivo | 🗄️ necesita seguimiento posicional |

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

## Lo que midió la ronda de dos manos

Con `--manos 2` y `--candado`, después de la Fase 1.

**El coste sube lo previsto y cabe.** La inferencia pasa de 7,5 ms a 15,3 ms
-el doble clavado, porque la etapa de puntos corre una vez por mano-, y la
cadena entera se queda en ~47 ms, muy por debajo de los 100 ms del umbral
perceptivo. La CPU sube a 60 % de un núcleo **a 29 fps**; a los 15 fps que
esta ruta fija para gestos discretos son ~30 %, lo mismo que una mano a 30.
Dos manos no cuestan más de lo presupuestado: cuestan lo mismo a la mitad de
cadencia.

**La lateralidad no es de fiar.** Sobre 513 fotogramas con dos manos: 3
saltos izquierda↔derecha, 5 fotogramas con las dos manos etiquetadas del
mismo lado -físicamente imposible- y una confianza que en el peor caso bajó
a **0,55**, que es una moneda al aire. `res.handedness` clasifica cada
fotograma por separado; no es un identificador que persiga a la mano.
Además, 357 de 899 fotogramas vieron una sola mano teniendo las dos arriba:
un 40 % de intermitencia.

**El candado funciona, y de forma perfecta.** 120 muestras por paso:

| Paso | manos ok | armado | acción ok |
|---|---|---|---|
| candado + puño | 100 % | 100 % | 100 % |
| candado + señalar | 100 % | 100 % | 100 % |
| candado + victoria | 100 % | 100 % | 100 % |
| candado + pellizco | 100 % | 100 % | `pel 0,13` |
| **sin candado, solo puño** | 100 % | **0 %** | — |
| **sin candado, solo victoria** | 100 % | **0 %** | — |

Cero armados falsos en 242 fotogramas haciendo gestos con una sola mano, y
armado perfecto en 480 sosteniéndolo. El pellizco funciona con el candado
echado, así que el clic no pierde su gesto natural.

### La lección del protocolo

Tres veces en esta ruta se sacó una conclusión falsa de una medición mal
guiada, y las tres se cayeron al repetir con protocolo:

| Conclusión falsa | De dónde salió | Qué era en realidad |
|---|---|---|
| «el clasificador de fábrica no sirve» | 20 s alternando gestos a ojo | seis de siete entre 85 y 100 % |
| «el pellizco rompe el candado» | pasos con instrucción ambigua | 100 % de armado |
| «el puño se degrada con dos manos» | había que soltar una mano para pulsar una tecla | 100 % de acierto |

El patrón siempre es el mismo: **cuando no se sabe qué se estaba haciendo en
cada fotograma, un fallo del modelo y una postura mal hecha son el mismo
dato.** Ninguna medida de esta ruta vale sin su guion, y por eso los guiones
viven en la sonda y no en la cabeza de quien mide.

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
| `Open_Palm` | — | **reservado**: es la llave del candado (Fase 3) |

`Closed_Fist` va a "parar" y no a "cerrar pestaña" a propósito: es el gesto
con más acierto (100 %, confianza 0,83) y el más natural para frenar, y una
pestaña cerrada por error se recupera mal. La ronda de dos manos confirmó
que sigue acertando el 100 % con la otra mano sosteniendo el candado.

`Open_Palm` queda reservado y sin acción: es la llave, y una llave que
además hace cosas no es una llave.

**Cadencia fija: 15 fps.** No es un ajuste que se decida al final. A 30 fps
son 34 % de núcleo con una mano y 60 % con dos, y ese núcleo lo quieren
Whisper y EasyOCR. A 15 se queda en la mitad y los gestos discretos no
notan la diferencia.

**Qué se mide:** falsos positivos por hora de uso normal con el modo armado.

**Criterio de parada:** si dispara solo mientras se gesticula al hablar, se
para y se va a la Fase 3 antes de añadir un gesto más.

### Lo que quedó escrito

| Pieza | Dónde | Qué hace |
|---|---|---|
| El intérprete | [gestos_engine.py](gestos_engine.py) | manos → nombres de intención. Sin MediaPipe dentro |
| El puente | [gestos_camara.py](gestos_camara.py) | cámara compartida + MediaPipe → intérprete, a 15 fps |
| La puerta | `Registro.por_id()`, [kalix_intenciones.py](kalix_intenciones.py) | resolver por id, que es lo que trae un gesto |
| Las intenciones | `_h_gesto_*`, [kalix_neural.py](kalix_neural.py) | las cinco, con `solo_gesto=True` |
| El interruptor | `_h_activa_los_gestos` | "modo gestos". Apagado por defecto |

**Se enciende diciendo «modo gestos»** y se apaga con lo mismo, con el puño
cerrado, o con el freno de emergencia. Nada se construye hasta encenderlo:
si nunca se usa, MediaPipe ni se importa.

`solo_gesto=True` hace que `casa()` devuelva False antes de mirar nada. Es lo
que impide que decir «para» o «haz clic ahí» en mitad de una frase dispare el
gesto. Las cinco están en `SIN_COBERTURA_CONOCIDA` de
[tests/test_intenciones.py](tests/test_intenciones.py) con ese motivo: que no
tengan frase no es un hueco del corpus, tenerla sería el fallo.

Cobertura: 41 tests nuevos entre
[tests/test_gestos.py](tests/test_gestos.py) y
[tests/test_gestos_camara.py](tests/test_gestos_camara.py). La suite pasa de
674 a 718.

## Fase 3 · El candado

Es la fase que separa un juguete de demo de algo que se puede dejar
encendido. El riesgo real no es que un gesto no se reconozca: es que se
reconozca uno que no se hizo. Se gesticula al hablar, al leer y al pensar, y
un clic en el sitio equivocado puede ser destructivo.

### El interruptor de hombre muerto

El mecanismo principal, ya medido:

> **Cualquier mano en palma abierta ARMA. Cualquier otra mano que haga un
> gesto es la que ACTÚA.** Se suelta la palma y KALIX deja de obedecer al
> instante, sin decir nada ni pulsar nada.

Nadie sostiene una mano abierta y quieta por accidente mientras conversa.
Eso convierte los falsos positivos de «el riesgo principal» en «casi
imposible por construcción», y ahorra tener que acordarse de desarmar.

**No mira la lateralidad, a propósito.** La regla no distingue izquierda de
derecha, así que hereda cero de la inestabilidad medida arriba: un salto de
etiqueta no puede desarmarlo. Que sea indiferente al orden está comprobado
con datos sintéticos -`palma+puño` y `puño+palma` dan idéntico resultado- y
con la medición real, con 0 % de armado falso.

Consecuencia de diseño: **`Open_Palm` no puede ser además un gesto de
acción.** Es la llave, y una llave que también hace cosas no es una llave.

El resto de la fase:

- **Apagado por defecto**; el candado gobierna, no sustituye al interruptor.
- **Indicador visible** mientras está armado, en el HUD que ya existe
  ([kalix_overlay.py](kalix_overlay.py)).
- **Histéresis y antirrebote**: un gesto no dispara tres veces.
- **Sostener antes de abrir**: el candado no se da por abierto en cuanto
  desaparece la palma, sino tras N fotogramas sin ella. El seguimiento pierde
  una mano de vez en cuando y sin esto el candado se abriría a mitad de una
  orden.
- **El freno de [kalix_hotkeys.py](kalix_hotkeys.py) desarma los gestos**
  además de todo lo demás (G3).

**Qué se mide:** falsos positivos por hora con el modo **desarmado**. Tiene
que ser exactamente cero.

### Gestos de dos manos, más adelante

Un gesto que exige las dos manos en una pose concreta es casi imposible de
disparar sin querer. Eso los hace candidatos para **las acciones que hoy
exigen confirmación** -cerrar, borrar, lo irreversible-: no son «más
gestos», son gestos de otra categoría de seguridad. Van aquí y no en la
Fase 2.

## Fase 4 · Puntero continuo 🗄️

La mano como ratón, en cualquier píxel. Se archiva a propósito, y solo se
desarchiva si después de usar la Fase 2 todavía se echa en falta.

Por qué se archiva: la mano tiembla y hace falta filtrado; la precisión
efectiva es la de un dedo gordo sobre una pantalla táctil; y el brazo en el
aire se cansa en dos o tres minutos (*gorilla arm*). Sirve para botones
grandes, no para arrastrar el borde de una ventana.

Si se hace, se hace en modo **relativo** -la mano empuja el cursor como un
joystick- y no absoluto: cansa mucho menos y es más preciso.

### Cada mano su objetivo 🗄️

«Spotify con una mano mientras muevo Opera con la otra». No es un gesto de
dos manos: es un modelo de control en el que **cada mano mantiene un vínculo
con un objetivo distinto**, y por eso necesita identidad estable en el
tiempo, que es justo lo que la medición dice que no hay.

No se puede atar el objetivo a la etiqueta `Left`/`Right`: con 3 saltos, 5
fotogramas imposibles y una confianza mínima de 0,55, la mano de Spotify se
pondría a mover Opera. Hace falta **seguir las manos por posición entre
fotogramas** -vecino más cercano- usando la lateralidad solo como pista
inicial, y que el vínculo sobreviva a que una mano desaparezca y vuelva: el
40 % de intermitencia medido no es opcional de tratar.

Es trabajo real, no un muro. Va aquí porque comparte con el puntero la misma
dependencia: seguimiento continuo y estable, no poses sueltas.

### Dos monitores: la trampa de la X negativa

En este equipo el escritorio virtual va de **X = −1920 a X = +1920**, porque
la segunda pantalla está a la izquierda de la principal:

| | posición | tamaño |
|---|---|---|
| pantalla 1 (principal) | (0, 0) | 1920x1080 |
| pantalla 2 | **(−1920, 2)** | 1920x1080 |
| escritorio virtual | (−1920, 0) | **3840x1082** |

Un mapeo escrito como `x_pantalla = x_mano * ancho` -que es como lo hace
todo tutorial- **nunca podría alcanzar el monitor izquierdo**. El mapeo tiene
que ir contra el rectángulo virtual completo, que además mide 1082 de alto y
no 1080 porque la segunda pantalla está dos píxeles más abajo.
`listar_monitores()` ([vision_engine.py](vision_engine.py)) ya da esos datos.

Para las fases 2 y 3 esto no estorba: los atajos no tienen coordenadas, y
**mover ventanas entre pantallas no necesita puntero** -`Win`+`Shift`+flecha
lo hace, y en esta máquina la flecha es la izquierda-.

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
- **El inventario guarda números de línea de `kalix_neural.py`.** Insertar
  código lo desplaza y `tests/test_intenciones.py` falla con frases que
  «cambian de rama» sin que nadie haya tocado ninguna. Se regenera con
  `tests/inventario.py` y luego `tests/generar_golden.py`, comprobando que
  solo cambian las líneas y que ninguna frase cambia de destino.

---

## Por dónde seguir

### Qué se ha probado en vivo, y qué no

Primera sesión con las manos delante de la cámara. Encendiendo con «modo
gestos»:

| Gesto | Estado |
|---|---|
| Pellizco → clic | ✅ funciona |
| `Victory` → ventana a la otra pantalla | ✅ funciona |
| `Closed_Fist` → apagar | ✅ funciona |
| Deslizar derecha → siguiente pestaña | ⚠️ **no probado tras el arreglo** |
| Deslizar izquierda → anterior | ⚠️ **no probado tras el arreglo** |

Los dos deslizamientos **no hacían nada** en esa sesión. La causa está
arreglada y explicada abajo, pero **el arreglo no se ha vuelto a probar
todavía**: no darlo por bueno hasta verlo funcionando.

### El fallo del deslizamiento, y por qué no lo vio ningún test

`observar()` buscaba la llave del candado siempre, también con el candado
apagado. Al deslizar, la mano va **abierta**, el clasificador la da como
`Open_Palm` -que es la llave-, así que esa mano quedaba marcada como llave y
no como actora. Sin mano actora se borraba la traza del movimiento en cada
fotograma y el desplazamiento no podía acumularse nunca.

Los otros tres gestos no lo sufrían porque ninguno es `Open_Palm`. Por eso el
síntoma parecía «los deslizamientos no van» y no «la mano abierta no puede
dar órdenes», que es lo que pasaba.

Los cuatro tests de deslizamiento fabricaban la mano con gesto `"None"`, que
no es como se desliza de verdad. Es un hueco de los que no se ven hasta que
alguien usa la cosa, y la lección se parece mucho a la del protocolo de
medida: **una prueba que no reproduce la postura real no prueba el gesto
real.**

### La prueba pendiente

**1. Que los deslizamientos funcionen.** Encender «modo gestos» -si ya
estaban encendidos, apagar y volver a encender, porque el intérprete se
construye al arrancar el bucle-, poner el foco en un navegador con varias
pestañas y deslizar la mano **abierta** un cuarto del ancho del encuadre en
menos de medio segundo.

- Si no pasa nada, el problema es el umbral: `desplazamiento_minimo=0,25` en
  `ventana_deslizamiento=0,6` s. Bajarlo a 0,15 o, mejor, medir cuánto se
  desplaza la mano de verdad y fijarlo con un número propio, como se hizo con
  el pellizco.
- Si cambia **dos** pestañas de un gesto, lo corto es
  `reposo_deslizamiento=0,8` s.

**2. La prueba del silencio**, que es el criterio de parada de la fase: con
los gestos encendidos, hablar y gesticular normal un par de minutos sin
mirar a la cámara. No debería dispararse nada. Cada gesto imprime su línea en
la consola (`>>> [GESTOS] 🤏 clic`), así que ahí se ve lo que saltó aunque no
se note el efecto.

Si dispara solo mientras se gesticula al hablar, se para y se va a la Fase 3
sin añadir un gesto más.

**Antes de probar:** el pellizco hace clic **donde esté el ratón** -la mano
no mueve el cursor hasta la Fase 4-, así que conviene dejar el puntero sobre
algo inofensivo. El freno sigue siendo `Ctrl`+`Shift`+`Q`.

**3. La Fase 3.** El mecanismo ya está medido y la lógica ya está escrita y
probada: basta con encender `exigir_candado=True` en el `InterpreteDeGestos`
que construye `_arrancar_gestos()`. Queda el indicador visible en el HUD
([kalix_overlay.py](kalix_overlay.py)) y medir los falsos positivos con el
modo **desarmado**, que tienen que ser exactamente cero.

### Deudas anotadas, ninguna urgente

- **G4 en vivo.** Los 99 tests del fusible anti-eco pasan con MediaPipe
  cargado, pero la medición que de verdad importa es
  `herramientas/medir_eco.py` con el bucle de gestos **capturando** mientras
  KALIX habla. Ahora ya se puede hacer: enciende «modo gestos» y mide.
- **El umbral del deslizamiento no está medido.** 0,25 de ancho de cuadro en
  0,6 s es un valor razonado, no medido como lo están los del pellizco. Es el
  único número del sistema que no salió de una medición, y por tanto el
  primer sospechoso si el gesto se siente duro o se dispara de más.
- **`Thumb_Up` y `Thumb_Down` están sin usar.** Acertaron el 100 %, pero no
  se les encontró acción natural. Están libres.
