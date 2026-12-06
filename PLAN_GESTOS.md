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

Ampliación de uso final cerrada: EXE probado en Opera (ambas pestañas,
pellizco y ventana), menos luz, más distancia y ACTORA algo girada;
voz audible y convivencia con centinela confirmadas por el usuario.
Se corrigieron VAD faltante y ausencia de audio por servicio TTS 403,
con respaldo local español que usa el mismo canal AEC. Suite final:
1426 aprobadas, una omitida. Ver `ESTADO_GESTOS_2026-10-11.md` y
`PRUEBAS_USO_FINAL_GESTOS_2026-10-11.md` para distribución y evidencias actuales.
Puntero continuo y gestos personalizados permanecen como fases futuras.

Cierre básico del 11/10: **los cinco gestos tienen validación conservada**.
Pestaña anterior (73), siguiente (80), clic y ventana al otro monitor (83)
ejecutaron sus efectos nativos en la guía; puño/apagado conserva 14/43.
1416 tests aprobados, uno omitido por permiso de Windows. EXE instalado y
comprobado después de autorización explícita, con perfil y respaldo intactos.
Queda ampliar luz/distancia/orientación y uso final del EXE en otras aplicaciones;
no volver a comenzar las pruebas de los gestos básicos.

Última revisión del 11/10: ver [pruebas pendientes y diagnóstico de la guía](ESTADO_GESTOS_2026-10-11.md).
La cámara requirió salir del entorno restringido; las tomas 64–66 ya
conservan trayectorias reproducibles. La guía muestra papeles, prepara
sin LISTO, admite cualquier primera dirección y pausa al perder foco.
No confundir reconocimiento con un efecto aprobado en otra ventana.

Prioridad vigente 11/10: el usuario retiró Hey Kalix tras tener que
repetirlo. Conversación abierta: cualquier pregunta/orden interrumpe con
anti-eco. AEC guardado en este equipo, sin bandera de sonda; 402 tests
afectados aprobados. Ver [cierre de voz y pendientes reales](CIERRE_VOZ_2026-10-11.md).
La toma 49 conserva dos movimientos de preparación con llave abierta;
cerrar permiso al recolocar es necesario, no repetir manos en escritorio.
Las acciones reales en otras ventanas siguen sin validar. Los párrafos
anteriores del 04/10 describen el estado histórico, no reinstalar palabra.

Actualización vigente del 04/10 al cerrar la tanda: conservar las pruebas
aprobadas de gestos/voz/freno y consultar la continuidad antes de repetir.
El modo deliberado requiere manos levantadas; con la ACTORA fuera o
cortada al usar teclado/ratón, el permiso cerrado es el comportamiento
esperado. No exigir asignar manos apoyadas con un encuadre que no lo permite.
No lanzar más pruebas físicas ahora. Quedan dos extras de preparación,
condiciones de uso deliberado y acciones reales en entorno controlado;
no confundir estas pendientes con repetir todos los gestos.
La llamada ahora es Hey Kalix: [implementación y límites](PRUEBAS_HEY_KALIX_2026-10-04.md).
Jarvis se conserva solo en mediciones históricas; la llamada nueva tiene
pruebas de código/reproducción, todavía no validación con la voz del usuario.

Para continuar en otro chat: [estado completo y próximos pasos](CONTINUACION_GESTOS_ANTIECO_2026-10-04.md).

Idea para la siguiente etapa: [gestos personalizados y tabla de acciones](IDEA_GESTOS_PERSONALIZADOS.md).

Sesión en vivo del 03/10/2026: [resultados, tomas y corrección del parpadeo con candado](PRUEBAS_GESTOS_2026-10-03.md).
Continuación del 04/10/2026: [silencio con apertura confirmada y deslizamientos](PRUEBAS_GESTOS_2026-10-04.md).
Silencio alternado: cinco minutos sin intenciones, con 88,3 % de permiso
en los tramos activos. Deslizamientos con candado: ampliación 5/8 detectó
intercambio de identidad y problemas de regreso. Tras corregir identidad y
medir el reposo de 1,5 s, la nueva toma completó 2/2 ciclos de ida/regreso,
sin otras intenciones y con llave cerrada al colocar. Los tres pellizcos con
identidad nueva emitieron un clic cada uno. La toma 14 aprobó apagado por
puño, dos reactivaciones y freno/cierre con teclado físico en la ventana
de KALIX, usando modo de prueba sin acciones de ratón/teclado, voz ni agenda.
El worker y reconocimiento facial reales del centinela compartieron cámara
con gestos en ambos órdenes, manteniendo al consumidor restante al apagar
el otro. La voz mostró eco también sin cámara. Un ajuste temporal de la
puerta de escucha dio cero eco en tres respuestas y 6/6 interrupciones
(5/6 transcripciones correctas), pero el usuario tuvo que repetir y acercarse
al micrófono: ese ajuste se descartó como definitivo. La puerta intermedia
de 1250 dejó pasar un eco en la pausa después de la segunda respuesta,
con silencio confirmado. Ninguno de los dos ajustes temporales aprueba
eco y comodidad a la vez. No se modificó el ajuste guardado.
Falta ampliar ciclos, condiciones y probar tareas/acciones reales.

| | |
|---|---|
| Fase 0 · medir antes de escribir | ✅ hecha |
| Fase 1 · un solo dueño de la cámara | ✅ bus físico y centinela real en ambos órdenes · voz medida, eco pendiente de cierre |
| Fase 2 · gestos discretos, armados a mano | ✅ escrita · los 5 probados en vivo, deslizamientos 8/8 |
| Fase 3 · el candado | 🔄 integrado con HUD y registro v2 · silencio alternado: 0 en 5 minutos; ida/regreso 2/2; pellizcos 3/3; apagado/reactivación/freno físico 5/5 en modo de prueba; falta ampliar condiciones |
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

## Lo que midió la ronda del deslizamiento

Ocho golpes guiados, cuatro por lado, con `--deslizar`. Esta medida es
distinta de las anteriores: no puntúa al clasificador, sino que pone a correr
**el intérprete de KALIX de verdad** -importado, no copiado- a sus 15 fps y
anota qué emite. La toma en crudo se guarda con `--guardar`, así que todo lo
de abajo se puede volver a analizar sin pedirle a nadie que se plante otra vez
delante de la cámara.

**El umbral no era el problema, y bajarlo habría sido peor.** Los golpes bien
dados midieron entre **0,44 y 0,74** de ancho de cuadro, mediana 0,53, contra
un umbral de 0,25. Sobra más del doble. La primera sospecha que anotaba este
plan -"si no pasa nada, baja el umbral a 0,15"- era falsa.

**Lo que fallaba era un parpadeo del seguimiento.** Un golpe de 0,74 a 0,26 en
0,3 s -de manual- no disparó nada porque a mitad del recorrido faltó **un solo
fotograma**. Sin mano en cuadro, `observar()` llamaba a `_olvidar_actor()` y
eso limpiaba la traza del movimiento: al volver la mano no quedaba nada contra
lo que medir el desplazamiento. Quitando ese fotograma de la grabación, el
mismo golpe dispara.

**El seguimiento se cae mucho más con la mano en marcha.** La Fase 0 midió
99,7 % de cobertura con la mano quieta en el centro. Durante los golpes hubo
**12 parpadeos en 251 fotogramas**, y su reparto es limpio:

| duración del parpadeo | veces | qué era |
|---|---|---|
| 1 a 3 fotogramas (67-200 ms) | 10 | el detector perdiendo una mano que sigue ahí |
| 9 y 17 fotogramas (600 y 1133 ms) | 2 | la mano fuera del encuadre de verdad |

De ese hueco sale `tolerancia_mano=3`: 200 ms sin mano no borran nada, más sí.
La traza está acotada por tiempo, así que lo viejo caduca solo. De propina
protege al pellizco, que al reiniciarse en un parpadeo daba por nuevo un
cierre que ya había hecho clic.

**La vuelta de la mano dispara el gesto contrario.** En 4 de los 8 golpes, el
viaje de vuelta cruzó el umbral dentro de la misma ventana de medida, y entre
paso y paso se colaron 9 disparos más. Deslizar a la derecha y devolver el
brazo son, para el detector, dos deslizamientos opuestos. `reposo_deslizamiento`
tapa 0,8 s; una vuelta más lenta que eso pasa por debajo.

### La segunda toma, con el arreglo puesto

**8 de 8**, cero al revés, cero dobles, y la mano en cuadro el 100 % del
tiempo en los ocho pasos. Con eso, el deslizamiento queda comprobado en vivo
de punta a punta.

Dos matices que no conviene maquillar.

**Esta toma no ejerce el arreglo del parpadeo.** Tuvo 0 parpadeos en 252
fotogramas, así que la tolerancia no llegó a hacer falta. Lo que verifica el
arreglo es la reproducción de la toma anterior -donde el golpe perdido dispara
al ponerla- y los tres tests. La tolerancia sigue mereciendo estar: el uso real
no es tan disciplinado como un guion.

**Los parpadeos venían de deslizar demasiado grande**, no de deslizar deprisa:

| | recorrido del golpe | fotogramas sin mano |
|---|---|---|
| toma 1, hasta los bordes | 0,44 a 0,74 | **17 %** |
| toma 2, la mano entera dentro | 0,30 a 0,45 | **0 %** |

El seguimiento no se cae por la velocidad: se cae en los bordes del encuadre.
Un golpe que se queda dentro se sigue perfecto.

**Y por eso el margen del umbral es más fino de lo que parecía.** El golpe
natural -el que no se sale del cuadro- midió entre 0,30 y 0,45. Contra un
umbral de 0,25 quedan **0,05** en el más corto, no el doble que sugería la
primera toma. Sigue valiendo, pero es el primer número que mirar si algún día
el gesto se siente duro.

**Y una mano que solo deambula cruza el umbral.** En un paso, la mano derivó de
0,430 a 0,171 en 0,56 s -reposicionando el brazo, sin ánimo de deslizar- y
emitió `gesto_pestana_anterior`. Es un falso positivo con el modo armado, que
es exactamente el criterio de parada de la Fase 2.

## Lo que midió el silencio

La pregunta contraria a la de los otros guiones. Aquellos preguntan «¿sale el
gesto cuando lo hago?»; este pregunta la que decide si esto se puede dejar
encendido: **¿sale cuando NO lo hago?**

Tres tomas de cinco minutos de vida normal delante del ordenador, con
`--silencio`, sin tocar KALIX: la sonda habla con el intérprete, que solo
devuelve nombres.

| | mano en cuadro | disparos | por hora | **por minuto de mano** |
|---|---|---|---|---|
| sin candado | 50 s de 300 | **58** | 696 | **70,2** |
| con candado | 228 s de 300 | **5** | 60 | **1,3** |
| con candado corregido, 01/10/2026 | ~36 s de 300 | **2** | 24 | **3,4** |

El tiempo de mano visible se estima a partir de la proporción de fotogramas
con mano; las tasas por hora extrapolan cinco minutos, no una hora medida.
Las dos primeras tomas tuvieron exposiciones distintas -17 % y 76 %-, y su
tasa por minuto de mano fue aproximadamente **54 veces menor con candado**.
La tercera tuvo un 12 % de exposición: el total bajó de cinco a dos, pero la
tasa estimada por minuto de mano subió de 1,3 a 3,4. No demuestra una mejora
global del último arreglo; sí demuestra que todavía hay activaciones no pedidas.

**El sospechoso no era el que parecía.** El plan apuntaba al deslizamiento,
que es movimiento puro y no tiene pose que lo distinga. Aportó 8 de 58. Los
otros 49 fueron **clics**, y en 47 de ellos el clasificador no reconocía
ninguna pose: decía `None`. El pellizco es geometría pura sin puerta de pose
-la yema del pulgar cerca del índice basta- y eso es exactamente lo que hace
una mano escribiendo, sujetando el ratón o apoyada en la mesa. El umbral de
cierre es 0,48 y la mediana de los falsos fue **0,37**.

Uno de los 58 fue `gesto_parar`: los gestos se habrían apagado solos.

### El agujero del candado: una mano se armaba a sí misma

Los cinco disparos de la primera prueba con candado llevaron a encontrar este
fallo, que se reproduce en cuatro fotogramas sin cámara. La grabación no tiene
la traza completa para atribuir todos los disparos a esta misma causa:

```
fot 0  Open_Palm conf 0,72  -> es la llave, ARMA, no hay mano actora
fot 1  Open_Palm conf 0,53  -> cae del corte 0,60 y deja de ser llave...
                              ...con lo que pasa a ser la mano ACTORA,
                              con el candado todavía armado. Clic.
```

El candado dice «cualquier mano en palma abierta ARMA; cualquier **otra** mano
que haga un gesto es la que ACTÚA». Las dos manos son constitutivas, pero el
código solo comprobaba que esta mano **no fuera la llave en ese fotograma**, y
eso no es lo mismo: una sola palma abierta cuya confianza baila alrededor del
corte es la llave en un fotograma y su propia actora en el siguiente. Se grabó
con `Open_Palm 0,53` haciendo clic.

La tolerancia sigue existiendo para lo que se creó -que el seguimiento pierda
la llave a mitad de una orden no cancele la orden-, pero ahora solo se aplica
**si la pareja llegó a verse**: con una sola mano en cuadro no hay nada que
tolerar, porque nunca hubo dos.

La ronda de dos manos había medido «0 % de armado falso» y no lo vio, porque
probó la mano suelta haciendo puño y victoria. Nunca probó la mano suelta
haciendo **la llave**, que es la que se arma a sí misma.

### Reanudación del 1 de octubre de 2026

Se repitió `--silencio 5 --con-candado` con el arreglo del commit `4b63db1`.
Resultado: **dos activaciones en 300 s**, con 377 de 3175 fotogramas con alguna
mano (11,9 %), a una cadencia real de ~10,6 fps:

| instante | intención | manos detectadas |
|---|---|---|
| 65,9 s | `gesto_clic` | 2 |
| 66,3 s | `gesto_pestana_anterior` | 1 |

La sonda solo contó intenciones: no ejecutó clics ni atajos. La toma está en
[silencio_candado_2026-10-01_b11d954d.json](kalix_backups/medidas_gestos/silencio_candado_2026-10-01_b11d954d.json).

El criterio de cero no se cumple. Los retratos guardan la primera mano de la
lista de MediaPipe, que puede ser distinta de la actora elegida por el motor;
tampoco guardan la llave ni la secuencia completa de fotogramas. Por eso no
permiten atribuir estos disparos a un armado accidental, un cambio de actora
o la tolerancia tras perder la llave. Antes de otra toma hay que registrar
ambas manos, el estado del candado y una traza que permita reproducir el caso.

Las 51 pruebas de `test_gestos.py` y `test_gestos_camara.py` pasan al retomar.
La Fase 3 sigue abierta; el candado aún no está activado en KALIX y falta su
indicador visible y la prueba de los deslizamientos con dos manos.

### La lección del protocolo

Tres veces en esta ruta se sacó una conclusión falsa de una medición mal
guiada, y las tres se cayeron al repetir con protocolo:

| Conclusión falsa | De dónde salió | Qué era en realidad |
|---|---|---|
| «el clasificador de fábrica no sirve» | 20 s alternando gestos a ojo | seis de siete entre 85 y 100 % |
| «el pellizco rompe el candado» | pasos con instrucción ambigua | 100 % de armado |
| «el puño se degrada con dos manos» | había que soltar una mano para pulsar una tecla | 100 % de acierto |
| «este golpe fue hacia la izquierda» | la sonda tomaba el mayor recorrido **sin signo** de los 3 s de medida | era la vuelta de la mano, no el golpe |

El patrón siempre es el mismo: **cuando no se sabe qué se estaba haciendo en
cada fotograma, un fallo del modelo y una postura mal hecha son el mismo
dato.** Ninguna medida de esta ruta vale sin su guion, y por eso los guiones
viven en la sonda y no en la cabeza de quien mide.

La cuarta ocurrió **dentro de la sonda**, que es el aviso de que esto no se
cura con disciplina: la primera tabla del deslizamiento daba un golpe con
avance -0,74 que había disparado `siguiente`, y no era una contradicción del
intérprete. En los 3 s de medida caben el golpe y la vuelta, y el máximo sin
signo se quedaba con la vuelta. El instrumento medía el viaje de vuelta y lo
llamaba golpe.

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
que ser exactamente cero. La primera medida con candado dio cinco disparos y
permitió reproducir el fallo de una mano que se habilitaba sola. La repetición
del 01/10/2026, con esa corrección, dio dos: el criterio sigue pendiente y hace
falta registrar las dos manos y el estado del candado para diagnosticarlo.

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

| Gesto | Estado |
|---|---|
| Pellizco → clic | ✅ funciona |
| `Victory` → ventana a la otra pantalla | ✅ funciona |
| `Closed_Fist` → apagar | ✅ funciona |
| Deslizar derecha → siguiente pestaña | ✅ funciona · 8/8 medido |
| Deslizar izquierda → anterior | ✅ funciona · 8/8 medido |

Los cinco gestos de la Fase 2 están probados en vivo.

Llegar ahí costó dos arreglos, no uno. La primera toma medida dio **3 aciertos
de 8**, y las cinco fallas tenían tres causas distintas:

| Causa | Cuántas | Estado |
|---|---|---|
| Un parpadeo del seguimiento borraba la traza | 1 clara, y contaminaba el resto | ✅ arreglado con `tolerancia_mano=3` |
| La vuelta de la mano dispara el gesto contrario | 2 al revés, 1 doble | ⬜ es la Fase 3 |
| La mano fuera del encuadre | 1 | ✅ protocolo: no salirse del cuadro |

La segunda toma, con el arreglo puesto y sin salirse del encuadre, dio 8 de 8.

### El fallo del parpadeo, y por qué no lo vio ningún test

Es hermano exacto del anterior, y por el mismo motivo.

Los tests de deslizamiento fabricaban la mano **visible en todos los
fotogramas**, que no es como pasa de verdad: durante un golpe rápido el
detector la pierde a menudo -12 veces en 251 fotogramas-. Un fotograma sin
mano llamaba a `_olvidar_actor()`, que limpia la traza, y el desplazamiento se
quedaba sin nada contra lo que medirse.

El test anterior se escapó por deslizar con gesto `"None"` en vez de con la
mano abierta. Este, por deslizar sin perder un solo fotograma. Los dos son la
misma lección con otra ropa: **una prueba que no reproduce las condiciones
reales no prueba el gesto real**, y las condiciones reales incluyen que el
detector falle de vez en cuando.

Se añaden tres tests: el golpe con un parpadeo dentro dispara, el golpe con
una ausencia de verdad no, y un parpadeo no repite el clic. La suite pasa de
722 a 725.

### La prueba pendiente

La Fase 2 está cerrada: los cinco gestos funcionan. La prueba del silencio dio
**58 falsos positivos en cinco minutos** -696 a la hora- y con eso se dispara
el criterio de parada de la fase, que dice literalmente que se para y se va a
la Fase 3 sin añadir un gesto más. Es donde estamos.

**1. Registro completo y reproducción: implementados el 02/10/2026.**
La repetición del 01/10/2026 dio dos activaciones, pero sus retratos no
permiten reconstruirlas. Las tomas nuevas guardan todos los fotogramas de
inferencia, incluso vacíos, los 21 puntos de ambas manos, dimensiones,
confianza, lateralidad, llave, actora, estado del candado, intenciones y
tiempos sin redondear. No guardan imágenes de la webcam.

Después de corregir una causa reproducible, repetir cinco minutos de vida
normal con:

```
venv\Scripts\python.exe herramientas/probar_gestos.py --silencio 5 --con-candado --guardar kalix_backups/medidas_gestos/silencio_v2.json
```

El objetivo es cero; todavía no se ha logrado.

Reproducir esa toma no necesita cámara, MediaPipe ni intervención humana:

```
venv\Scripts\python.exe herramientas/reproducir_gestos.py kalix_backups/medidas_gestos/silencio_v2.json --verificar
```

`--guardar informe.json` exporta eventos, transiciones y diferencias.
`--config parametros.json` aplica parámetros alternativos para compararlos.
Con `--verificar`, código 1 significa intenciones distintas de las grabadas;
código 2 significa toma inválida. Los JSON antiguos se rechazan explícitamente:
una lista de retratos no contiene la secuencia necesaria para reproducirlos.

**2. Pellizco: diagnóstico anterior a la corrección del 03/10/2026.** 47 de los
49 clics falsos salieron con el clasificador diciendo `None`: no hay ninguna
comprobación de que la mano esté haciendo algo parecido a un gesto, solo de
que el pulgar esté cerca del índice. El candado lo tapa mientras está
desarmado, pero **no** mientras lo tienes armado a propósito: si en ese
momento la otra mano está sobre el teclado, sigue haciendo clic.

La mediana de los falsos fue 0,37 contra un umbral de 0,48. El clic se emite
con `valor <= umbral_cierre`: para exigir un cierre más estrecho habría que
**bajar** ese umbral. No está demostrado que un único número separe todos los
falsos del gesto deseado. Antes de tocarlo hay que medir el pellizco **hecho a
propósito** con `--guiado` y comprobar cuánto hueco queda.

**3. Candado e indicador: integrados el 02/10/2026, sin validación en vivo.**
KALIX construye el intérprete con `exigir_candado=True`. El HUD muestra
apagado, esperando palma y otra mano, o armado; se muestra al activar el
control. Los cambios llegan mediante señales de Qt y no tocan widgets
desde el hilo de captura. Apagado, fallo de cámara y cierre desarman el control.

Correcciones verificadas con manos y cámara simuladas:

- Sin pareja visible se suspenden las órdenes inmediatamente. La tolerancia
  conserva brevemente histéresis y poses, pero nunca autoriza una mano sola.
- Los papeles se mantienen por proximidad de muñecas entre fotogramas,
  sin depender de `Left`/`Right` ni del orden del resultado. Un cruce ambiguo
  suspende las acciones. Es asociación local de roles, no seguimiento
  persistente para controlar dos aplicaciones independientes.
- Dos palmas al empezar no se asignan al azar. Primero mostrar una llave y
  una actora que no sea palma; después la actora puede abrirse para deslizar.
- Armar con el pellizco cerrado no hace clic. Hay que abrir la actora antes
  de cerrarla. Los umbrales 0,48/0,83 siguen intactos.
- Retirar la llave invalida también las intenciones encoladas que lleguen
  al despachador mientras no hay permiso; un aviso tardío no rearma el HUD.
- El arranque espera la primera inferencia correcta, además de la imagen.
- La sonda libera cámara y detector si falla la preparación; una toma
  cortada conserva su registro y anota que no se completó.

Estas correcciones no prueban la causa de los dos disparos del 01/10 ni
demuestran cero falsos positivos reales. Esa conclusión necesita otra toma.

Ojo con una consecuencia que la medida deja clara: con el candado echado, la
mano que desliza **no puede ser la de la palma abierta**, así que el
deslizamiento pasa a ser un gesto de dos manos. Los otros cuatro ya se
probaron así en la ronda de dos manos y salieron al 100 %; el deslizamiento,
nunca. Es un cambio de ergonomía, no solo de seguridad, y hay que probarlo
antes de darlo por bueno.

La sonda ya permite ese protocolo de dos manos y guarda los tiempos de
cada intención tanto durante el golpe como al regresar:

```
venv\Scripts\python.exe herramientas/probar_gestos.py --deslizar --con-candado --guardar kalix_backups/medidas_gestos/deslizamiento_v2.json
```

Quedan para la sesión con el usuario: silencio de cinco minutos seguido
de una sesión más larga, pellizcos voluntarios frente a teclado/ratón,
deslizamientos con llave y regreso del brazo, cambios de luz y distancia,
comodidad, centinela con cara real y anti-eco durante captura y voz.

Medición del 03/10/2026: la sonda de pellizco permite distinguir pasos de
apertura, movimiento sin clic, cierre sostenido y suelta. No ejecuta acciones:

```
venv\Scripts\python.exe herramientas/probar_pellizco.py --repeticiones 3 --guardar kalix_backups/medidas_gestos/pellizco_guiado_v2.json
```

La primera toma incluyó varios pellizcos por aviso, según el usuario, y no
valida un único clic sostenido. En la segunda, dos cierres válidos emitieron
una vez cada uno, sin clics en movimiento ni apertura; el tercero perdió
permiso y quedó bloqueado al rearmar con la actora cerrada. Los dos registros
se reproducen sin diferencias y los umbrales siguen intactos. La muestra es
corta: falta repetir ese ciclo y probar teclado/ratón con candado armado.
Detalles y archivos en `PRUEBAS_GESTOS_2026-10-03.md`.

Continuación del 03/10/2026: usar el ratón físico con llave sostenida produjo
14 clics gestuales no pedidos en veinte segundos. Bajar el cierre a 0,16
eliminaba esos eventos en reproducción, pero otra toma todavía dio un clic
en ratón: ese ajuste se descartó. KALIX conserva 0,48/0,83 y exige ahora
medio, anular y meñique extendidos (ángulo mínimo 150 grados y puntas más
alejadas de la muñeca que las articulaciones). Perder esa postura exige una
nueva apertura. Se mantienen las poses de puño/parar y victoria/ventana.

La puerta de postura rechaza las 15 muestras de eventos de ratón guardadas
como regresión y conserva los dos cierres sostenidos válidos. La última
toma en cámara dio cero clics en el paso de ratón, con un 85,8 % de cobertura
de pareja; el pellizco perdió llave y se reconoció después, en suelta.
Falta completar cierres dentro de su aviso, confirmar actividad de teclado
y ampliar luz/distancia y silencio. No se da por cerrada la validación.

La sonda pausa pasos gestuales cuando falta permiso; para pasos de teclado
y ratón usa tiempo real y cuenta actividad de su propia ventana, sin
guardar caracteres. El guion breve actualizado se ejecuta con:

```
venv\Scripts\python.exe herramientas/probar_pellizco.py --solo-cierre-raton --guardar kalix_backups/medidas_gestos/pellizco_postura_v2.json
```

111 pruebas del motor/cámara/registro/sondas y cinco de integración aprueban
la corrección. Las tomas v2 antiguas sin campo de postura se reproducen con
su regla original; para compararlas se puede usar un archivo `--config`
con `{"exigir_pose_pellizco": true}`. Las nuevas guardan esa regla y su ángulo.

La continuación con `--confirmar-cierre` espera primero el clic y luego
mide tres segundos sostenido, con seis segundos para apertura y suelta:

```
venv\Scripts\python.exe herramientas/probar_pellizco.py --repeticiones 3 --confirmar-cierre --teclado-raton --guardar kalix_backups/medidas_gestos/pellizco_confirmado_v2.json
```

La toma 07 completó los tres cierres con un clic por paso. El usuario
confirmó un cuarto pellizco en suelta; no se cuenta como falso positivo.
Se recibieron 107 teclas y 74 movimientos de ratón, sin intenciones en esos
pasos. En ratón solo se veía la llave: eso valida suspensión al faltar
actora, no ratón armado con dos manos. La sonda ahora espera la primera
tecla antes de medir teclado y anota cantidades por fotograma, sin texto.
119 pruebas relevantes aprobaron el recorrido confirmado y sus esperas.

El silencio alternado posterior cubrió cinco minutos de medida: 91,1 % de
fotogramas habilitados en los tramos de dos manos. Registró un falso clic,
confirmado por el usuario, tras una apertura de un solo fotograma. El motor
exige ahora tres fotogramas consecutivos de apertura para preparar/reabrir
el clic (`confirmacion_apertura=3`), cortando el conteo parcial si falta permiso
o postura. Los umbrales de distancia se conservan. En reproducción se elimina
ese evento y se conservan los tres cierres de la toma 07. La repetición en
cámara del 04/10 completó cinco minutos alternando manos y descanso, sin
intenciones; hubo 1408/1594 fotogramas habilitados en los tramos activos
(88,3 %). Ese cero se limita a la toma y sus condiciones.
122 pruebas relevantes aprueban, incluida la secuencia real de sesenta
fotogramas y apertura espuria durante un pellizco sostenido. Las nuevas
tomas guardan el parámetro; las anteriores sin él se reproducen con el
valor histórico 1. Se puede comparar con `{"confirmacion_apertura": 3}`.

La toma 05 del 04/10 completó un golpe por lado con candado: 2/2 en cámara,
dos intenciones totales y ninguna durante colocación. La sonda ahora marca
las muñecas LLAVE/ACTORA y espera tres lecturas con permiso y ACTORA en
INICIO antes de dar el aviso. Mantiene el intérprete durante preparación
y mide pérdidas de seguimiento en tiempo real. Derecha avanzó +0,274 e
izquierda −0,331, con 100 %/96,9 % de cobertura; se conserva 0,25 como
umbral. Falta ampliar muestras y regreso rápido; los resultados anteriores
mostraron que un regreso puede emitir la dirección contraria.
Siete pruebas de la sonda aprueban la colocación, límite de espera y limpieza.
Detalles en [pruebas del 04/10](PRUEBAS_GESTOS_2026-10-04.md).

La ampliación a ocho golpes dio 5/8, con dos eventos de colocación. Encontró
un intercambio de papeles al perder confianza de la llave durante cinco
fotogramas, aunque ambas manos seguían visibles. El motor conserva ahora
identidad posicional en ese caso, sin conservar permiso ni traza; dos palmas
sin papeles no se asignan por diferencia de confianza. La nueva configuración
`identidad_pareja_estricta=true` se guarda en tomas; las anteriores sin ese
campo se reproducen con `false`. Un recorte de 39 fotogramas reales y tres
regresiones sintéticas verifican la corrección; 129 pruebas relevantes
aprobaron motor, cámara, registro, sondas e integración.

La sonda permite `--con-regreso` para distinguir el golpe de volver a INICIO.
Su primer guion mostró que la preparación podía producir otra intención
y empezar la medida durante el reposo del motor. Ahora espera ese reposo
antes de dar «MUEVE AHORA» y muestra «VUELVE AHORA» al llegar a FINAL.
Registra tres segundos completos de regreso sin reiniciar el intérprete.
Once pruebas de sonda aprueban estas transiciones. No se cambia sensibilidad
ni reposo a partir de esas tomas.

La toma 10 del 04/10 registró dos acciones de regreso, a 1,504 y 1,232 s del
golpe. Se compararon reposos 0,8 / 1,0 / 1,2 / 1,5: 1,5 elimina ambos sin
perder las idas y conserva los cinco aciertos de la ronda ampliada. El
valor por defecto pasa a 1,5 s, con menor cadencia máxima de deslizamientos;
no altera clic ni poses. Dos recortes reales de ida/regreso quedan como
regresión y las 137 pruebas relevantes aprueban.

La nueva toma 11, ya con identidad estricta y reposo 1,5 s, completó 2/2
ciclos: ambos golpes y regresos amplios, permiso en todos los fotogramas de
medida y solo dos intenciones en toda la grabación. Cerrar LLAVE al colocar
evitó eventos de preparación. No se convierte ese resultado en garantía
de regresar tarde con permiso abierto ni en prueba de sesión larga.
La nueva toma 12 validó tres cierres sostenidos con la identidad nueva:
un clic por cierre y ninguno en apertura, liberación o movimiento lento.
La intención de parar durante la segunda liberación corresponde al puño
que confirmó el usuario. La sonda contó esa orden sin ejecutarla; dentro
de KALIX habría desactivado gestos. Reproducción de 1875 fotogramas y
cuatro intenciones sin diferencias.

La revisión de apagado reprodujo un clic antiguo que sobrevivía en la cola
de Qt hasta una reactivación. Los avisos llevan ahora la sesión de origen;
apagar, frenar, fallar el arranque o perder cámara la invalida. Cada
activación usa un bucle nuevo. Regresiones verifican clics, estados y fallos
tardíos, incluida entrega encolada mediante Qt real fuera de pantalla.
233 pruebas relevantes aprueban gestos, cámara, sondas, integración,
núcleo y atajo. Las comprobaciones físicas de apagado y freno se documentan
a continuación; falta ampliar las condiciones y convivencia con voz/centinela.

La verificación física del bus y detector completó seis estados de captura
compartida: 5/15 fps, apagar gestos conservando otro consumidor, liberar
al salir el último, reabrir y liberar de nuevo. Ninguna acción ejecutada;
cámara inactiva y cero suscriptores al terminar. Informe 13 del 04/10 y
herramienta `herramientas/verificar_camara_gestos.py`. El otro consumidor
fue una suscripción de diagnóstico; centinela/voz siguen pendientes.

La toma 14 del 04/10 completó cinco comprobaciones con manos y teclado
físicos en la ventana real de KALIX: puño apaga, reactivación recupera
permiso, Ctrl+Shift+Q una vez frena sin cerrar, segunda reactivación y
dos pulsaciones seguidas solicitan cierre. Cámara liberada en cada corte;
al finalizar quedaron cero suscriptores, gestos apagados y listener global
detenido. Guion e informe: `herramientas/probar_apagado_gestos.py` y
`kalix_backups/medidas_gestos/apagado_kalix_2026-10-04_14.json`.
La herramienta conserva cámara, detector, núcleo, Qt y HUD reales, cuenta
las acciones gestuales sin ejecutarlas y deja voz/agenda/red fuera del
guion. Usa la limpieza real, pero sale por Qt para guardar el informe.
No valida cancelación de voz/macros en uso simultáneo ni centinela facial.

### Verificación automática del 02/10/2026

400 pruebas relevantes aprobadas en grupos: 93 de gestos, sonda, registro y
cámara; 110 de integración, núcleo y audio; 197 de interfaz e intenciones.
Qt se probó fuera de pantalla y los motores de hardware se simularon.
El inventario se regeneró y las 159 frases del corpus conservaron sus
destinos. El arnés del corpus ya no carga MediaPipe al clasificar «modo gestos».

El entorno virtual existente funciona: el fallo inicial de ejecución era
del aislamiento de esta sesión. No se reconstruyó ni se cambió su Python.

**Antes de probar nada en KALIX:** el pellizco hace clic **donde esté el
ratón** -la mano no mueve el cursor hasta la Fase 4-, así que conviene dejar
el puntero sobre algo inofensivo. El freno sigue siendo `Ctrl`+`Shift`+`Q`.

### Deudas anotadas, ninguna urgente

- **G4 en vivo.** Los 99 tests del fusible anti-eco pasan con MediaPipe
  cargado, pero la medición que de verdad importa es
  `herramientas/medir_eco.py` con el bucle de gestos **capturando** mientras
  KALIX habla. Ahora ya se puede hacer: enciende «modo gestos» y mide.
- **Reposo del deslizamiento medido el 04/10.** El anterior de 0,8 s permitió
  acciones de regreso. El nuevo de 1,5 s elimina esas dos en reproducción
  y una nueva toma completa 2/2 ciclos sin adicionales. Falta ampliar
  repeticiones y vueltas más tardías; colocar exige suspender la llave.
- **Registro y tiempos:** resuelto en las tomas v2. Las grabaciones antiguas
  siguen teniendo sus límites originales.
- **`Thumb_Up` y `Thumb_Down` están sin usar.** Acertaron el 100 %, pero no se
  les encontró acción natural. Están libres.
