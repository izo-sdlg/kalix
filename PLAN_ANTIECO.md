# KALIX se oye a sí mismo — ruta de solución

El bucle: KALIX habla, el micrófono capta sus propios altavoces, Whisper lo
transcribe, entra en la cola como orden nueva, KALIX contesta, y vuelta a
empezar.

Este documento traza la ruta completa. La regla que manda en todas las fases:

> **Nada de lo que se puede hacer hoy mientras KALIX habla se puede perder.**

## Estado

**Último estado de la continuación:** ver
`PRUEBAS_ANTIECO_CONTINUO_2026-10-04.md`. Actualización posterior a la pausa:
selección STT pareada por confianza preparada; ventana real 42 valida
pregunta, para, turno tardío descartado, karaoke y orbe. 43 valida puño y
freno con voz/motor de macro de controladores aislados. Palabra clave sigue
PENDIENTE: 44–48 fallaron; repetir no aprueba comodidad. Crudo conserva
mejor la palabra en 46/47 y residual en 48. Variante de laboratorio pareada
con contextos separados preparada, sin otro lector; offline 3/3 muestras
positivas y cero en 416 s de contraste, pendiente prueba física nueva.
Sin cambiar preferencias. Arranque AEC opcional integrado en
kalix_arranque.py; backend normal sigue pygame. 325 pruebas afectadas
aprobadas después de los cambios finales. Los párrafos
siguientes conservan estados históricos de esta continuación.

**Estado anterior:** ver
`PRUEBAS_ANTIECO_CONTINUO_2026-10-04.md`. AEC continuo experimental en
proceso aislado: toma 34 sin eco ni autocortes, silencio confirmado;
toma 35 con seis cortes cómodos, una vez y desde posición habitual,
pero solo cuatro textos correctos. Las muestras crudas reconocen las dos
órdenes perdidas y las residuales las cambian: pendiente corregir esa
pérdida. Retardos 0/20/60/120 ms no la resuelven. En ventana real, toma 33
confirmó que puño conserva voz y freno físico la corta. 278 tests aprobados.
El backend sigue limitado a sondas: pygame/preferencias normales intactos.
Los párrafos siguientes documentan pasos anteriores de esta continuación.

**Continuación del 04/10/2026 (este chat):** se protegió la primera lectura
de Whisper frente a la segunda pasada: un fragmento ya reconocido como eco
no se convierte en una orden por las hotwords. No cambia la contención ni
las frases de corte. Los cinco ecos confirmados de 17/18/21 siguen pasando
en reproducción textual; este blindaje no se presenta como su solución.
Fixture e informe: `tests/fixtures/eco_confirmado_2026-10-04.json` y
`kalix_backups/medidas_gestos/diagnostico_textual_2026-10-04_22.json`.

Las tomas 23/24 guardaron audio local con autorización. La 23 tuvo un eco
y un autocorte, con silencio confirmado; 35,70 s de reproducción y 436
inferencias con permiso. La 24 contó 5/6 cortes y 2/6 textos correctos, pero
el usuario repitió y se acercó: el encuadre de manos lo había colocado más
lejos del micrófono que su posición habitual. No aprueba comodidad.

Se evaluó `pywebrtc-audio==0.2.0` en una carpeta aislada (sin cambiar el
venv ni requirements). AEC offline por clips reduce energía, pero pierde
«qué hora es» y Whisper alucina con algunos residuos. **Descartado como
arreglo del producto.** Se prepara una sonda AEC **continua** con un stream
duplex PyAudio: PCM real de salida como referencia, micrófono residual
antes de SpeechRecognition/Whisper. Solo se activa en la herramienta con
`--aec-biblioteca`; el producto conserva pygame y su puerta original.
El ensayo continuo usa puerta residual 500, sin persistir preferencias.
La toma 25 está destinada a silencio desde la posición habitual; aún no
declarar validación completa de eco/interrupciones ni convivencia en KALIX.

Verificación actual: 231 tests afectados aprobados. Tres fallos iniciales
de `test_transcripcion` eran rangos obsoletos del inventario guardado; su
fixture ahora calcula el inventario desde la fuente, sin modificar el JSON
existente. Siguen los avisos de deprecación de aifc/audioop.

**Actualización del 04/10/2026: reaparece eco con altavoces.** Las pruebas
de convivencia con gestos detectaron dos transcripciones durante tres
respuestas, tanto con cámara como en otro proceso sin cámara ni MediaPipe.
El usuario confirmó silencio en ambas tomas. Los resultados históricos
que siguen describen sus condiciones originales; ya no bastan para declarar
resuelto el problema en las condiciones actuales.

Con el umbral manual del Panel en 500 y multiplicador temporal 3 (puerta
1500 mientras habla), una toma de tres respuestas dio cero transcripciones
de eco y cero autocortes. La interrupción posterior dio 6/6 cortes y 5/6
transcripciones correctas, con gestos activos. El usuario aclaró que tuvo
que repetir y acercarse al micrófono: **1500 queda descartado como ajuste
definitivo por comodidad**. Una puerta intermedia de 1250 devolvió
«incluida la mesa» tras la segunda respuesta, en vez de su final
«incluida la nuestra»; el usuario confirmó silencio también durante las
pausas. **1250 tampoco aprueba por eco**. El multiplicador del producto
sigue en 2; subir la puerta no resolvió a la vez eco y comodidad.
Detalles: [tomas 17–21 del 04/10](PRUEBAS_GESTOS_2026-10-04.md).

### Estado histórico anterior a esta repetición

**Fase 0 (medir) hecha. El problema medido era el umbral de escucha**, que la
calibración de arranque pisaba: KALIX escuchaba con 179 en vez de con los 500
que el usuario tenía puestos en el Panel. Con 500, y en la misma sala y al
mismo volumen, el eco desaparece del todo y la interrupción mejora.

Eso reordena el plan entero: la Fase 1 pasa de higiene a ser el arreglo, y las
Fases 2 y 3 quedan condicionadas a una medición pendiente (volumen alto). El
detalle está en el VEREDICTO, más abajo, con lo que la medición **no**
demuestra.

| | |
|---|---|
| Fase 0 · el banco de pruebas | ✅ hecha |
| Fase 1.0 · respetar el umbral del Panel | ✅ hecha |
| Fase 1.0b · suelo del modo automático | ✅ hecha |
| Fase 1.0c · calibrar contra la propia voz | ✅ hecha |
| Fase 1.1 · por qué tarda en oírte | ✅ cerrada, sin cambios |
| Fase 1.2 · el blindaje | ✅ hecha |
| Fases 2 y 3 | 🗄️ archivadas |

**El bucle está resuelto y verificado en el producto**, incluso con el
sintetizador a volumen máximo: FC = 0,0 en todas las condiciones medidas tras
la Fase 1. Y blindado: si vuelve, KALIX lo detecta, lo dice y se protege sin
dejar de poder callarse.

Y el último número adivinado —el suelo de 300— deja de mandar: con el botón
«Contra mi voz» del Panel, el umbral sale del eco real de tus altavoces en tu
sala. El suelo se queda como red por si nadie calibra nunca.

## El contrato: lo que no se rompe

Esto es lo que hoy funciona mientras KALIX está hablando. Cualquier fase que
lo degrade se revierte, por bien que salgan los números del eco.

| # | Capacidad | Dónde vive |
|---|---|---|
| C1 | Cortarlo con una frase de corte (`para`, `cállate`, `silencio`…) | [voice_engine.py:73](voice_engine.py#L73), `FRASES_DE_CORTE` |
| C2 | Cortarlo con **cualquier** orden: hablarle mientras habla es interrumpirlo | [kalix_neural.py:2702](kalix_neural.py#L2702) |
| C3 | Hacerle otra pregunta encima y que se conteste esa, no la anterior | `_invalidar_turno()`, [kalix_neural.py:2775](kalix_neural.py#L2775) |
| C4 | Que lo que ya estaba generado y en cola **no** arranque tras el corte | `_corte_id`, [voice_engine.py:511](voice_engine.py#L511) |
| C5 | Karaoke: palabra a palabra, al ritmo real del audio | `posicion_ms()`, `speech_id`, `palabras` → [kalix_window.py:1591](kalix_window.py#L1591) |
| C6 | El orbe se mueve con el micrófono de verdad | [kalix_audio_nivel.py](kalix_audio_nivel.py) |
| C7 | Freno de emergencia por atajo global | [kalix_hotkeys.py](kalix_hotkeys.py) |
| C8 | La palabra de activación también corta | [voice_engine.py:901](voice_engine.py#L901) |
| C9 | La herramienta de medida construye un motor hueco con `__new__` | [herramientas/comparar_stt.py](herramientas/comparar_stt.py) |
| C10 | `listen(continuous=True)` sigue siendo la única puerta que usa el hilo neural | [kalix_neural.py:2990](kalix_neural.py#L2990) |

Los tests que vigilan este contrato: `test_interrupcion.py`, `test_cola.py`,
`test_voz_limpia.py`, `test_palabra_clave.py`, `test_transcripcion.py`.

## Por qué el filtro de hoy no puede ganar

La defensa es **enteramente textual**: `_es_eco()` compara la transcripción
contra el guion. Eso tiene un techo, y ya chocamos con él: en
[INFORME_REVISION.md](INFORME_REVISION.md) la contención subió de 0.2 a 0.75
**para poder interrumpir**. Es el mismo mando: cuanto más fácil es
interrumpir, más fácil es que el eco pase por orden. No hay número que
resuelva las dos cosas.

Y por debajo hay un problema que ningún umbral arregla: **el eco no se
transcribe igual que el guion**. Llega reverberado y degradado, y ahí Whisper
inventa —`PLAN_TRANSCRIPCION.md` documenta `cállate` → `gracias`—. Si el eco
sale con palabras que no estaban en el guion, la contención es 0 y el filtro
textual no tiene nada que comparar.

### Los cuatro agujeros concretos

**A1 — La gracia se mide después de transcribir.** En
[voice_engine.py:968](voice_engine.py#L968):

```python
texto = self._transcribir(audio)     # Whisper small en CPU: 1-4 s
en_gracia = (time.time() - self.speech_end_time) < self._ventana_gracia
```

`time.time()` ahí es el final de la **transcripción**, no el de la captura. Con
gracia de 2.5 s y Whisper tardando 3, un audio grabado en pleno eco llega con
la gracia caducada: no se comprueba nada. Es la causa del carácter
intermitente del bucle —depende de lo que tarde Whisper, que depende de lo
largo que sea el clip—.

**A2 — Solo se compara contra la última frase.** `last_speech_text`
([voice_engine.py:521](voice_engine.py#L521)) se sobrescribe en cada
`speak_blocking()`. Una captura de 12 s puede abarcar dos frases seguidas; se
compara contra la segunda y la contención se hunde.

**A3 — La foto de `hablando` se toma antes de grabar.**
[voice_engine.py:930](voice_engine.py#L930). Con la cola de comandos, lo normal
es que el trabajador conteste **mientras el bucle ya está grabando**: entonces
`hablando` vale `False`, no se sube el umbral, y el `phrase_time_limit` es 12 s
en vez de 4. Se graban doce segundos de la propia voz de KALIX.

**A4 — Las frases de corte están exentas por diseño**
([voice_engine.py:464](voice_engine.py#L464)). Correcto para C1, pero si el eco
degradado se transcribe como `para`, **KALIX se interrumpe a sí mismo**.

### Y una funcionalidad que hoy ya está a medias

Cuando interrumpes, Whisper recibe **tu voz mezclada con la de KALIX**. Aunque
el filtro te deje pasar, la transcripción sale mal a menudo. Y el
`phrase_time_limit=4` mientras habla corta por la mitad cualquier pregunta
larga que le hagas encima. Es decir: C2 y C3 existen, pero funcionan peor de
lo que parece. La ruta no solo tiene que no romperlas — tiene que arreglarlas.

---

## Fase 0 — El banco de pruebas · HECHA

[herramientas/medir_eco.py](herramientas/medir_eco.py), con sus tests en
[tests/test_medir_eco.py](tests/test_medir_eco.py). Igual que `comparar_stt.py`:
con tu voz, tu micrófono y tu habitación, y llamando a los **mismos** métodos
que usa KALIX (`listen()` y `speak_blocking()` de verdad, con altavoces), no a
una copia de la lógica.

```
venv\Scripts\python.exe herramientas/medir_eco.py --todo --etiqueta base-altavoces
```

Cuatro números:

| Métrica | Cómo se mide |
|---|---|
| **FC** | KALIX dice 6 respuestas largas, nadie habla. Falsos comandos por minuto de habla |
| **TIE** | 6 intentos de cortarlo hablando normal. Cuántos cortan — separando frases de corte (C1) de órdenes normales (C2), que van por caminos distintos |
| **TBI** | De esos, cuántos se transcriben **bien** |
| **Autocortes** | Cuántas frases cortó su propio eco (el agujero A4), leído del contador `_corte_id` |

### Resultados

Micrófono predeterminado de Windows, Whisper small (int8), palabra clave
inactiva, voz `es-MX-DaliaNeural` a volumen +0.

| Condición | FC | TIE | TBI | Autocortes | Tardó en callarse | Habló |
|---|---|---|---|---|---|---|
| auriculares (control: el techo de lo posible) | **0.0/min** | 6/6 | **5/6** | 0/6 | 6,9 s | 97 s |
| altavoces, umbral real de KALIX (179) | **2.9/min** | 6/6 | **3/6** | **3/6** | 14,2 s | 63 s |
| altavoces, forzando `--umbral 500` | **0.0/min** | 6/6 | **5/6** | 0/6 | 10,1 s | 94 s |
| altavoces, **tras la Fase 1** (sin forzar nada) | **0.0/min** | 6/6 | 4/6 | 0/6 | 9,7 s | 93 s |
| altavoces **al máximo** (`--volumen 30`) | **0.0/min** | 6/6 | ≥5/6 † | 0/6 | 6,7 s | 94 s |

† Esa sesión corrió **sin la segunda pasada** —la carga de la tabla de
intenciones falló— así que su TBI es un suelo, no el número real. No afecta a
FC, que cuenta capturas y no texto.

La tercera fila es la misma habitación, el mismo micrófono y el mismo volumen
de altavoz que la segunda. **Lo único que cambia es el umbral de escucha.**

El control se midió en dos pasadas: FC en la primera, TIE/TBI en la segunda
(`auriculares-2`), ya con la segunda pasada cableada. El único fallo real de
TBI fue `cállate` → `suscríbete`.

**Dos defectos de la propia herramienta, encontrados midiendo:**

1. El motor se montaba sin `comprobar_orden`, así que `_merece_segunda_pasada()`
   devolvía False siempre y TBI se medía **sin la relectura con el
   vocabulario** — justo la que rescata las órdenes cortas, que es lo que TBI
   mide. El mismo error que ya documentaba `comparar_stt.py`.
2. `cancela` → `cancelar` se contaba como fallo. Son la misma orden. La métrica
   que decide es «¿dispara la orden correcta?», no «¿la transcripción es
   exacta?». Ahora se compara la **intención**, con un límite: solo para las
   órdenes de vocabulario cerrado (`modo="exacto"`). Las que llevan argumento
   se comparan letra por letra, porque `abre spotify` y `abre esposito`
   resuelven a la misma intención y abren cosas distintas.

### Lectura del control

Con auriculares el eco **no existe**: 97 segundos de KALIX hablando, cero
capturas, cero autocortes. Confirma que el bucle es acústico y no un fallo de
lógica — y fija el listón: cualquier fase que no llegue a 0.0/min con altavoces
se queda corta de lo que ya se consigue con un cable.

Y aparecen dos cosas que **no** dependen del eco, porque salen ya en el caso
ideal:

1. **Tarda ~4,8 s en callarse** (mediana de las rondas limpias; la media, 6,8 s,
   la infla una ronda de 13,7). De esos segundos, una parte es reacción humana,
   pero el resto es la tubería: `pause_threshold` de 0,8 s esperando a que
   termines de hablar, más 1-3 s de Whisper. Ninguna fase anti-eco lo baja; lo
   baja la Fase 3, que trocea el audio en vez de esperar a la frase entera.

2. **Las órdenes cortas siguen fallando en el caso ideal**: `cállate` →
   `suscríbete`, `cancela` → `canzella`. No es eco ni mezcla de voces: es lo que
   ya documenta `PLAN_TRANSCRIPCION.md` (H3). El eco no lo causa y el AEC no lo
   arregla.

3. **La segunda ronda tarda siempre el triple**, en las **tres** sesiones:

   | Sesión | R1 | **R2** | R3 | R4 | R5 | R6 |
   |---|---|---|---|---|---|---|
   | auriculares | 4,5 | **15,9** | 5,8 | — | 6,5 | — |
   | altavoces 179 | 7,0 | **13,7** ‡ | — | — | — | 20,7 |
   | altavoces 500 | 10,6 | **22,0** | — | 6,6 | 6,2 | 4,3 |

   ‡ de la primera sesión con auriculares, misma posición.

   Tres de tres, siempre la ronda 2 y nunca otra, con el resto entre 4,3 y
   10,6. Ya no es casualidad. Dos mecanismos posibles, los dos reales:

   - **La captura en vuelo.** `hablando` se fotografía *antes* de grabar (A3),
     así que una captura que arranca con KALIX callado se queda con
     `phrase_time_limit=12`. La ronda 1 termina con el usuario hablando y
     KALIX ya cortado: condiciones exactas para dejar una captura larga en
     vuelo, y mientras dura, **el micrófono no oye nada más**.
   - **La carga de Whisper.** El modelo se carga en la primera transcripción
     de verdad, dentro del hilo de escucha, y tarda entre 10 y 20 segundos.
     Ese hilo es el mismo que tendría que oír la ronda 2.

   Sea cual sea, el síntoma es el mismo y es grave: **tras la primera
   interrupción, KALIX se queda sordo entre 10 y 20 segundos.** Eso es
   exactamente el patrón de "cortarle y preguntarle otra cosa", que es una de
   las cosas que el contrato no puede perder. Separar los dos mecanismos es
   barato y va en la Fase 1.

El umbral efectivo salió **187** con 500 puesto en el Panel: el fallo de la
calibración, confirmado en uso real.

### Lectura de la medición con altavoces

**El bucle está medido: 3 de 6 frases fueron cortadas por su propio eco.** En
uso real eso es KALIX empezando a contestar, callándose solo a media frase, y
mandando a la IA una pregunta que nadie hizo.

Y lo importante es **qué** se oyó a sí mismo:

| Lo que decía KALIX | Lo que entendió de su propio eco |
|---|---|
| "Nikola Tesla fue un ingeniero e inventor…" | `nico va a chasar con un ingeniero e invento` |
| "huevos, cebolla si te gusta" | `cuevos, cebollas y te gusta` |
| "El teorema de Pitágoras…" | `el toremo de pitagüe` |

**Aquí se ve por qué el filtro no lo para.** Compara palabras: exige que el 75%
de las oídas estén en el guion. De `el toremo de pitagüe` solo `el` y `de`
están → 0,5 < 0,75 → *no es eco* → pasa. El eco llega reverberado, Whisper lo
destroza, y el filtro se queda sin nada que comparar.

Y no tiene arreglo por ahí: bajar la contención a 0,5 para cazar `toremo` es
volver al 0,2 del informe anterior, o sea romper la interrupción otra vez.
**El filtro textual no puede ganar esta.** Lo que sí se puede es que el eco no
llegue nunca hasta él — ver el veredicto.

### Y lo que no se esperaba: interrumpir se transcribe fatal

TBI cae de 5/6 a **3/6** solo por quitar los auriculares. Los fallos no son
ruido, son la voz de KALIX colándose en tu orden:

| Le dijiste | Transcribió |
|---|---|
| "cállate" | `tierra y mate` ← *"la **Tierra y Marte**"*, de la propia frase de KALIX |
| "abre el navegador" | `y a su alrededor giran 8 planetas abren navegador` |
| "qué hora es" | `bueno, ahí es` |

El segundo es el caso de libro: **el guion de KALIX y tu orden, concatenados en
la misma transcripción**. Whisper recibe las dos voces mezcladas y transcribe
las dos.

Consecuencia práctica: TIE dice 6/6, pero eso solo mide que se calló. La mitad
de las veces la orden se pierde — y peor, se convierte en otra cosa que sí
entra en la cola. C2 y C3 del contrato están medio rotas con altavoces.

**Y la tercera medición explica por qué, que no era lo que yo pensaba.** Con el
umbral en 500, TBI vuelve a 5/6: el mismo techo que con auriculares. La mezcla
de voces no venía de que las dos sonaran a la vez, sino de **cuándo empieza a
grabar**. Con el umbral en 179 la grabación se dispara con el eco, así que para
cuando el usuario habla la captura ya lleva segundos de KALIX dentro, y Whisper
transcribe el conjunto. Con 500 la grabación no arranca hasta que hablas tú, y
lo que entra es casi solo tu voz.

Es una corrección a lo que decía este plan antes: para esto **no** hacía falta
el AEC.

### VEREDICTO

**Todo el problema medido era el umbral.** Con 500 —el número que el usuario ya
tenía puesto en el Panel de Control y que la calibración de arranque le estaba
borrando— el eco desaparece entero:

| | umbral 179 | umbral 500 | control con auriculares |
|---|---|---|---|
| Falsos comandos | 2.9/min | **0.0/min** | 0.0/min |
| Frases cortadas por su eco | 3/6 | **0/6** | 0/6 |
| Orden entendida al interrumpir | 3/6 | **5/6** | 5/6 |

Con altavoces y el umbral respetado, KALIX se comporta **igual que con
auriculares**. Y no es que hablara menos: habló 94 s frente a los 97 s del
control, así que la exposición al eco fue la misma.

El mecanismo es simple: el eco de los altavoces llega al micrófono con una
energía por debajo de 500. Con el umbral en 179 dispara la grabación; con 500
no la dispara, así que el filtro anti-eco —que no sabría reconocerlo, ver
arriba— nunca llega a tener que decidir.

**Lo que esto cambia en el plan:**

- La Fase 1 pasa de "higiene" a **ser el arreglo**, y su punto 0 (respetar el
  umbral del Panel) es una línea de código con efecto medido.
- La Fase 2 (referencia acústica) y la Fase 3 (AEC) pasan a **condicionales**.
  Ya no hay un problema que justifique escribirlas hoy.
- Aparece un problema nuevo que ahora es el más grave de los que quedan: la
  sordera de 10-20 s tras la primera interrupción.

**Lo que esto NO demuestra**, y conviene tenerlo escrito antes de dar nada por
cerrado:

1. **Es una defensa de nivel, y por tanto frágil.** Funciona porque el eco
   llega por debajo de 500. Sube el volumen de los altavoces, acerca el
   micrófono o cambia de sala y vuelve a estar por encima. No hay nada en el
   código que se entere de eso; simplemente vuelve el bucle. **Falta medirlo**
   con el volumen alto: es lo que decide si la Fase 2 se escribe o se archiva.
2. **Debajo sigue todo roto.** El filtro textual no reconoce su propio eco
   (`el toremo de pitagüe`), y eso no ha cambiado. Lo único que se ha
   conseguido es que no le llegue.
3. **Una sesión de 6 frases por condición.** FC=0 en 94 s es buena señal, no es
   una garantía. Por eso el fusible de la Fase 1 sigue teniendo sentido: es lo
   que convierte "vuelve el bucle" en "KALIX avisa y se protege".

### La Fase 1, verificada en el producto

La cuarta fila se midió **sin `--umbral`**: el arreglo dentro de KALIX, no un
número forzado desde fuera. La cabecera dice `500 (del Panel de Control)` y el
resultado es el mismo que forzándolo. FC en 0,0 con 93 segundos de habla, cero
autocortes.

TBI da 4/6 en vez de 5/6, y con 6 rondas por sesión esa diferencia es ruido.
Lo que sí cambió, y es lo que importa, es **de qué tipo son los fallos**:

| | Lo que se colaba |
|---|---|
| umbral 179 | `tierra y mate` (la voz de KALIX), `y a su alrededor giran 8 planetas abren navegador` (las dos voces) |
| tras la Fase 1 | `y ahora es`, `abre en navegador` (tu voz, mal transcrita) |

Ya no entra la voz de KALIX en la transcripción. Lo que queda es Whisper
fallando con la voz del usuario, que es H3 de `PLAN_TRANSCRIPCION.md` y otro
problema.

(Comprobado que `abre en navegador` merece contar como fallo: resuelve a
`abrir_programa` igual que `abre el navegador`, pero con el argumento cambiado
—intentaría abrir un programa llamado "en navegador"—. Y `y ahora es` no
resuelve a nada.)

### La traza refuta las dos hipótesis de la sordera

Esto es lo que dice la traza de `listen()` de esa sesión:

```
     0.0      1.1     1.1   ''          <- el latido normal
     8.5     12.9     4.4   'abre spotify'
    25.8     28.5     2.8   'para'
    ...
```

**Todas las llamadas duran 1,1 s salvo las que capturan voz, que duran entre
2,8 y 4,4.** Ni una llamada larga en 244 segundos. Por tanto:

- ❌ **La captura en vuelo (A3) queda refutada.** No hay capturas de 12 s. El
  `phrase_time_limit` largo no llegó a dispararse ni una vez.
- ❌ **La carga de Whisper queda refutada.** La llamada de la ronda 1, que es
  la que carga el modelo, duró 4,4 s en total.

Y entonces, ¿de dónde salen los 12,4 s de la ronda 2? De aquí:

```
    16.1   <- se te pide que le cortes
    16.1 .. 25.8   nueve llamadas de 1,1 s, todas vacías
    25.8   <- por fin te oye
    28.5   <- devuelve 'para' y le manda callar
```

**El micrófono estaba libre, escuchando, y no te oyó durante 9,7 segundos.**
KALIX no estaba ocupado: estaba sordo a tu voz. Los huecos equivalentes en las
otras rondas: 1,4 · 9,7 · 5,4 · 7,5 · 9,8 · 5,3 segundos.

El sospechoso ya no es la tubería sino la **puerta de energía**:
`UMBRAL_MULTIPLICADOR_HABLANDO = 2.0` significa que, mientras KALIX habla, tu
voz tiene que superar 500 × 2 = **1000**. Ese multiplicador se puso cuando el
umbral base era 179 (la puerta real era 358); con el umbral arreglado, la
puerta se ha ido al doble sin que nadie lo decidiera.

**Lo que hay que medir para confirmarlo** (ya está en la herramienta):
`--multiplicador 1.0`, y comparar el «tardó en oírte». Si baja, el
multiplicador sobra: su trabajo —separar el eco de tu voz por volumen— ya lo
hace el umbral base, y el filtro de texto detrás.

### El volumen alto no rompe la defensa · Fases 2 y 3 ARCHIVADAS

Era la medición que decidía si había que escribir la referencia acústica. Con
el TTS a `+30` —el tope del rango— y todo lo demás igual: **FC = 0,0 en 94
segundos de habla, cero autocortes, cero capturas.**

La defensa de nivel aguanta el volumen máximo del sintetizador en esta sala.
Con eso, las Fases 2 y 3 se quedan sin problema que resolver: no se escriben.

Queda dicho lo que esto sigue sin cubrir: otra sala, otro micrófono, o subir el
volumen de Windows por encima de lo probado. La red de seguridad para eso no es
la Fase 2, es el **fusible** de la Fase 1.2 — que KALIX se dé cuenta y lo diga.

### La puerta de energía: hipótesis mía, REFUTADA

Propuse bajar `UMBRAL_MULTIPLICADOR_HABLANDO` de 2.0 a 1.0, con el argumento de
que al arreglar el umbral base la puerta se había ido a 1000 sin que nadie lo
decidiera. La medición dice que no. Dos sesiones, misma semilla, mismas frases
en el mismo orden:

| | puerta 500 (x1.0) | puerta 1000 (x2.0) |
|---|---|---|
| TIE | 6/6 | 6/6 |
| **TBI** | **3/6** | **6/6** |
| tardó en oírte | 5,8 s | 5,4 s |
| tardó en entenderte | 4,6 s | 3,1 s |

Dos conclusiones, las dos claras:

1. **Bajar la puerta no mejora el "tardó en oírte"** (5,8 contra 5,4). Era mi
   premisa y era falsa: la puerta no es lo que hace que tarde en oírte.
2. **Bajar la puerta deja entrar el eco otra vez.** Lo que se coló con x1.0:

   | Le dijiste | Transcribió |
   |---|---|
   | "para" | `39% de la` ← *"noventa y nueve por ciento **de la** masa"* |
   | "qué hora es" | `y a su alrededor giran ocho planetas ¿qué hora es` |

   Esa es la voz de KALIX dentro de la captura. El multiplicador está haciendo
   exactamente el trabajo para el que está, y **se queda en 2.0**.

Y una corrección importante al veredicto: la defensa que mató el bucle no es
"umbral 500", es **500 × 2 = 1000 mientras habla**. Las mediciones con
`--umbral 500` llevaban el multiplicador puesto. Lo que falló antes no era 179,
era 179 × 2 = 358.

### 1.1 · Por qué tarda en oírte · CERRADA sin cambios

Con la puerta descartada, la descomposición dice lo que queda:

| | en oírte | en entenderte |
|---|---|---|
| altavoces al máximo | 2,8 s | 3,9 s |
| puerta x2.0, semilla 7 | 5,4 s | 3,1 s |

"En oírte" varía entre 2,8 y 5,8 segundos **con la misma configuración**: es
tiempo de reacción humana, no un defecto. Y "en entenderte" se queda en 3-4 s,
que es el suelo de esta arquitectura: `pause_threshold` de 0,8 s esperando a
que termines la frase, más Whisper. Bajarlo de ahí exige trocear el audio, que
es la Fase 3, que está archivada por falta de motivo.

La "sordera de 10-20 s" de la que hablaba este plan era una lectura de más:
orden fijo de frases y muestras de 6 rondas. No existe.

### Un fallo de método de la herramienta, corregido

El orden de las frases de corte era fijo, así que «la ronda 2 es lenta» y «esa
frase es lenta» eran indistinguibles: `para` cae siempre en la segunda ronda.
Con `--semilla N` se baraja. Sin eso, cuatro sesiones seguidas apuntando a la
ronda 2 no significan nada.

Y la latencia ahora se parte en dos, porque sumadas no dicen nada:

- **tardó en oírte** — tu voz cruzando la puerta de energía
- **tardó en entenderte** — grabar la frase y transcribirla

Son dos problemas con dos arreglos opuestos. La traza de esta sesión solo se
pudo leer separándolos a mano.

### Notas de método

- Los 2.9/min son un **suelo**, no el número real: como 3 frases se cortaron a
  la mitad, KALIX solo habló 63 s frente a los 97 s del control. Menos tiempo
  hablando es menos oportunidad de oírse.
- Cortarle cuesta **el doble con altavoces** (14,2 s frente a 6,9). Las rondas
  con eco de por medio tardaron ~17 s. Encaja con la sordera de la nota 3 de
  arriba: mientras el micrófono está capturando y transcribiendo su propio eco,
  no puede oírte a ti.

Entre una medición y otra **no se toca nada**: ni el volumen de Windows, ni la
posición del micrófono, ni la del portátil. Lo único que cambia es
`--etiqueta`. Se repite entera después de cada fase.

**El criterio, en una línea:** un arreglo solo vale si baja FC **sin** bajar
TIE ni TBI.

### Lo que salió por el camino: el umbral no es el que crees

`Voice.energy_threshold` del Panel de Control se aplica al construir el motor
(`aplicar_config`, [voice_engine.py:245](voice_engine.py#L245))… y
`adjust_for_ambient_noise()` lo **pisa** en el arranque
([kalix_neural.py:2976](kalix_neural.py#L2976)): esa función escribe
`energy_threshold` sin mirar si el ajuste dinámico está apagado
(`speech_recognition/__init__.py`, línea 393). Con `duration=1` el valor manual
conserva un ~15% de peso: en la práctica, se pierde.

Encima, `_avisar_si_el_umbral_es_bajo()` calla precisamente cuando hay valor
manual —"es cosa suya"—, así que quien pone 600 a mano se queda sin su número
**y** sin el aviso de que está escuchando con 180.

Esto alimenta el bucle directamente: cuanto más bajo el umbral, más fácil es
que el eco dispare una captura. Va a la Fase 1. La herramienta, mientras tanto,
replica el comportamiento de KALIX tal cual —medir otra cosa sería mentir— pero
imprime siempre el umbral **efectivo** y de dónde sale.

## Fase 1 — El arreglo

Sin dependencias nuevas. No toca la arquitectura de audio. Los puntos van en
orden de efecto medido, no de dificultad.

### 1.0 · Respetar el umbral del Panel · ✅ HECHA

Calibrar el entorno pasa a ser cosa del motor de voz, que es quien sabe si el
usuario fijó su número: `VoiceEngine.calibrar_entorno()`. Con umbral manual no
calibra nada y devuelve el valor vigente; en automático calibra y aplica el
suelo. `run()` ya no toca el reconocedor: llama y cuenta el resultado.

Efecto medido: FC 2.9 → 0.0, autocortes 3/6 → 0/6, TBI 3/6 → 5/6.

Comprobado en el arranque real con la configuración del usuario: `umbral_manual
= 500`, `calibrar_entorno() → (False, None, 500.0)`, ajuste dinámico apagado.

### 1.0b · Suelo del modo automático · ✅ HECHA · *opción (b)*

Cubre a quien tenga `energy_threshold: 0`, que es el valor de fábrica y el que
midió 179.

Y hay un detalle que obligó a implementarlo distinto de como estaba planteado:
**no basta con poner un suelo al calibrar.** El ajuste dinámico de
speech_recognition vuelve a arrastrar el umbral hacia `ruido × 1.5` en **cada**
escucha (`speech_recognition/__init__.py:505`), y converge en un segundo. Por
eso `_aplicar_suelo_de_umbral()` se llama dentro de `listen()`, en cada vuelta.
Sigue subiendo si la sala es ruidosa; lo único que no puede es bajar de 300.

Y la pega legítima de esta opción —lógica escondida: el Panel dice "Automático"
y hay un mínimo invisible— se resuelve **diciéndolo**:

> `[MICRÓFONO] Tu habitación mide 179, por debajo del mínimo de 300. Escucho
> con 300.`

Las tres alternativas que se valoraron y por qué no:

| | Por qué no |
|---|---|
| (a) solo avisar | El valor de fábrica sigue siendo el que produce el bucle |
| (c) fábrica a 500 | `_fusionar_defaults()` nunca pisa una clave existente, así que **no arregla a nadie que ya tenga KALIX instalado**. Y 500 es un valor duro medido en una sala concreta, peor que un mínimo |

El argumento que decidió: quedarse sordo se nota al primer intento y se arregla
en el Panel; el bucle lleva semanas sin atribuirse a su causa.

### 1.0c · Calibrar contra su propia voz · ✅ HECHA

El arreglo de fondo. Todo lo demás calibra contra el **silencio** de la
habitación, y el silencio no es lo que hay que superar: lo que hay que superar
es el eco de los propios altavoces. Medir una cosa para protegerse de la otra
obliga a adivinar la distancia entre las dos, y esa distancia era el suelo de
300 — un número que funciona en esta sala y del que nadie sabe si funciona en
la siguiente.

`VoiceEngine.calibrar_contra_mi_voz()` no adivina: KALIX habla unos segundos,
se escucha por el micrófono, y el umbral sale del eco real. Botón **«Contra mi
voz»** en el Panel de Control, al lado del «Medir» de siempre.

**La aritmética, que es lo que importa.** Se propone `eco × 0.75`, y parece
poco hasta que se recuerda que la puerta que un sonido tiene que cruzar
*mientras KALIX habla* no es el umbral, es `umbral ×
UMBRAL_MULTIPLICADOR_HABLANDO`. Así:

```
eco medido        800
umbral propuesto  600   (eco x 0.75)
puerta al hablar 1200   (umbral x 2.0)  ->  el eco queda un 50% por debajo
```

Proponer el eco entero saldría caro por el otro lado: subiría el umbral en
reposo hasta el nivel de los altavoces y habría que hablarle fuerte incluso con
KALIX callado, cuando no hay ningún eco del que protegerse.

Dos detalles medidos, no supuestos:

- Se toma el **percentil 90** del eco, no el máximo. Con el máximo, un
  chasquido o una sílaba fuerte dejaría el umbral alto para siempre.
- El suelo y el ruido de la sala siguen contando: el umbral queda por encima de
  los tres (eco, ruido, suelo). Con auriculares en una sala con jaleo, manda el
  ruido.

Con esto, el único número adivinado que quedaba deja de mandar: sigue ahí como
suelo, pero solo actúa si nadie ha calibrado. Y se readapta — que es justo lo
que la defensa de nivel no sabía hacer sola.

### 1.1 · Por qué tarda en oírte · ✅ CERRADA SIN CAMBIOS

Se propuso bajar `UMBRAL_MULTIPLICADOR_HABLANDO` de 2.0 a 1.0. **Se midió y
salió mal**: no mejora el tiempo en oírte y deja entrar el eco otra vez. El
multiplicador se queda. Ver «La puerta de energía: hipótesis mía, REFUTADA».

Lo que queda del tiempo es reacción humana (2,8-5,8 s, con la misma
configuración) y 3-4 s de tubería. No hay defecto que arreglar.

**La lección de método:** este punto nació de ver la ronda 2 lenta en tres
sesiones seguidas, con el orden de frases fijo y seis rondas por sesión. Se
construyó un mecanismo plausible —la captura en vuelo— para un patrón que no
existía. La traza y la semilla lo desmontaron.

### 1.2 · El blindaje · ✅ HECHA

El eco ya no llega al filtro, pero esa defensa es de nivel: depende de que el
eco entre por debajo del umbral. Cambia la sala, el micrófono o el volumen de
Windows y vuelve a estar por encima — y hasta ahora nada en el código se
enteraba. Esto es lo que se entera.

**1. El sello de la captura (A1).** `fin_captura = time.time()` se toma al
volver de `recognizer.listen()`, y `inicio_captura` se calcula restando la
duración real del audio (`_duracion_de()`). Antes la gracia se comparaba
contra el reloj **después** de Whisper, que tarda de 1 a 4 s: un audio grabado
en pleno eco llegaba con la gracia caducada y no se comprobaba nada.

**2. El registro de lo dicho (A2 y A3).** `speak_blocking()` apunta cada frase
ya sonada como `(t_inicio, t_fin, texto, gracia)`, y `_lo_que_sonaba()`
devuelve todo lo que solapa con la captura. Lo que decide ya no es una bandera
booleana leída en un instante —que puede ser el equivocado por los dos lados—
sino el solapamiento real de dos intervalos. Una captura que abarca dos frases
se contrasta contra las dos.

**3. El fusible.** Cinco capturas **seguidas** nacidas dentro de la voz de
KALIX y que el filtro no reconoce como eco: salta, y lo dice.

```
[MICRÓFONO] 🔁 Me estoy oyendo a mí mismo: cinco órdenes seguidas han
salido de mi propia voz.
    A partir de ahora, MIENTRAS HABLO solo atenderé «para», «cállate» o
    «cancela».
    Cuando esté callado te escucho igual que siempre. Si esto te
    sorprende, sube el «Umbral de escucha» o baja el volumen.
```

Tres decisiones de diseño que valen más que el código:

- **Cinco, y seguidas.** Interrumpir varias veces es normal; lo que no es
  normal es que *nunca* haya una captura nacida en silencio. Eso solo pasa
  cuando no hay nadie hablando — que es exactamente un bucle. Una sola captura
  limpia rompe la cadena, y a los dos minutos sin sospechas se olvida la
  cuenta.
- **No se queda sordo.** Al saltar, mientras habla solo atiende las frases de
  corte. Poder mandarle callar (C1) es la propiedad que no se puede perder, y
  a la vez corta el bucle de raíz: su eco casi nunca se transcribe como
  "cállate". Con KALIX callado no cambia nada.
- **Lo dice.** Un cambio de comportamiento en silencio es exactamente el error
  que hizo falta medir para encontrar la primera vez.

**Lo que NO se hizo, y por qué.** El plan traía un punto 3, "el límite de frase
decidido por el solapamiento". Se cayó al mirar la traza: `phrase_time_limit=12`
**no se disparó ni una vez** en 244 segundos —todas las capturas duraron entre
2,8 y 4,4 s—. Era un arreglo para un problema que no se da. Y el límite hay
que elegirlo antes de grabar, así que tampoco se puede decidir por
solapamiento.

**Contrato:** C1-C10 intactos, con C2 y C3 degradados **solo** después de que
el fusible salte, y solo mientras KALIX habla.

## Fase 2 — La referencia acústica · 🗄️ ARCHIVADA

> **Estado:** no se escribe. La medición que la decidía —volumen del
> sintetizador al máximo— dio FC = 0,0: la defensa de nivel de la Fase 1
> aguanta. Esta fase se queda escrita, no ejecutada, porque el día que cambie
> la sala, el micrófono o los altavoces, el diagnóstico y el camino ya están
> hechos. Lo que avisará de ese día es el fusible de la Fase 1.2.

Aquí está el salto de calidad, y es más barato de lo que parece porque **la
señal de referencia ya la tenemos**: KALIX genera el MP3 que suena.

Aquí está el salto de calidad, y es más barato de lo que parece porque **la
señal de referencia ya la tenemos**: KALIX genera el MP3 que suena.

Y se decodifica **sin dependencias nuevas** — faster-whisper trae PyAV dentro:

```python
from faster_whisper.audio import decode_audio
referencia = decode_audio(self.current_audio_file, sampling_rate=16000)
# float32 mono a 16 kHz: exactamente el mismo formato que sale del micro
# en _transcribir_con_whisper (voice_engine.py:808)
```

Pasos:

1. El registro de la Fase 1 guarda también el PCM de la referencia y el
   instante real en que arrancó (`sono_desde`). 30 s a 16 kHz son 1,9 MB.
2. `_es_eco_acustico(captura, registro)`: se recorta el tramo de referencia que
   corresponde por reloj **con ±400 ms de margen**, se busca el desfase real
   por correlación cruzada (no fiarse del reloj: el mixer bufferiza), y se
   mide, tramo a tramo de 30 ms, **qué fracción de la energía de voz capturada
   queda explicada por la referencia**.
3. La decisión:

   | Situación | Fracción explicada | Qué se hace |
   |---|---|---|
   | Eco puro | >90% | Descartar, sin mirar el texto |
   | Barge-in | hay tramos con voz **no** explicada | **Pasa siempre**, diga lo que diga |
   | Sin solapamiento | no aplica | Como hoy |

4. `_es_eco()` textual deja de ser el único juez y pasa a ser el segundo voto,
   para la zona gris.

**Esto es lo que rompe el compromiso.** Hoy interrumpir y que te confundan con
el eco son la misma señal porque solo se mira el texto. Con la referencia son
dos señales distintas: tu voz **no está** en el MP3 que KALIX generó, por mucho
que digas las mismas palabras que él. C2 y C3 dejan de depender de un umbral.

**Riesgo:** la alineación. Mitigado buscando el desfase por correlación en vez
de confiar en el reloj. Se mide con Fase 0 antes de dar la fase por buena.

## Fase 3 — Cancelación real y tubería única · 🗄️ ARCHIVADA

> **Estado:** no se escribe. Se planteó porque el TBI de 3/6 parecía mezcla de
> voces irreparable sin AEC, y **resultó no serlo**: con el umbral respetado
> llega a 6/6. El argumento que quedaba —bajar los 3-4 s de «tardó en
> entenderte»— es una mejora de comodidad, no un fallo, y cuesta una semana de
> cirugía sobre el karaoke, el corte y el orbe.

Una semana, y es cirugía mayor.

Hoy hay tres streams de audio que no se conocen entre sí: el de comandos
(speech_recognition), el del orbe ([kalix_audio_nivel.py](kalix_audio_nivel.py),
que abre un **segundo** micrófono) y la salida por pygame. La Fase 3 los
unifica en uno duplex —PyAudio ya es dependencia, no hace falta añadir nada
para la captura— con fotogramas de 10 ms:

```
micro ──┐
        ├─→ APM (AEC + supresión de ruido) ──→ residual ──┬─→ openWakeWord
altavoz ┘   process_reverse_stream(lo que va a sonar)     ├─→ VAD (corte de frase)
                                                          ├─→ Whisper
                                                          └─→ orbe (C6)
```

Librería del APM, por orden de preferencia:

| Opción | A favor | En contra |
|---|---|---|
| [pywebrtc-audio](https://github.com/strands-labs/pywebrtc-audio) | `pip install`, ruedas para Windows, API mínima (`process(near, far)`) | v0.1.0 de mayo 2026, un solo release |
| [livekit](https://docs.livekit.io/reference/python/livekit/rtc/index.html) (`rtc.apm`) | El mismo WebRTC APM, maduro y muy desplegado | Arrastra el SDK nativo entero |
| [speexdsp-python](https://github.com/xiongyihui/speexdsp-python) | Probado, ligero | Compilar en Windows es un vía crucis |

Lo que hay que rehacer, y es donde está el riesgo del contrato:

- **C5 (karaoke):** pygame deja de reproducir, así que `posicion_ms()` pasa a
  contar muestras ya enviadas al dispositivo. Sale **más** exacto que
  `get_pos()`, pero hay que reescribirlo y volver a pasar `test_voz_limpia.py`.
- **C4 (`_corte_id`) y `stop_audio()`:** cortar pasa a ser "vaciar el búfer de
  salida". Más inmediato que hoy, pero es código nuevo.
- **C6:** el orbe se alimenta del residual y `kalix_audio_nivel` deja de abrir
  su propio micrófono. Un problema de driver menos.
- **C8:** `_esperar_palabra_clave()` deja de leer `source.stream` y consume la
  misma cola de fotogramas.
- **C10:** `listen(continuous=True)` **conserva la firma**. El hilo neural no
  se entera de nada.

**Lo que se gana, más allá del eco:** Whisper recibe tu voz **limpia** cuando
interrumpes, no mezclada. Sube TBI. Y con el VAD haciendo el corte de frase
desaparece el `phrase_time_limit=4`: puedes hacerle una pregunta larga encima.

**Riesgo real:** deriva de reloj si el micro y el altavoz son dispositivos
distintos. Es el modo de fallo clásico del AEC. Mitigaciones: `stream_delay_ms`
calibrado en la Fase 0, y una bandera de configuración
`Voice.audio_pipeline: "clasica" | "aec"` para volver atrás sin desinstalar
nada.

## Fase 4 — Red de seguridad (opcional)

La voz del TTS es **fija y conocida** (`es-MX-DaliaNeural`). Se precalcula una
vez su huella de locutor y se descarta lo que se le parezca. Funciona aunque
Whisper alucine, porque mira el timbre y no las palabras. Cuesta una
dependencia (resemblyzer o ECAPA de speechbrain) y solo tiene sentido si tras
la Fase 3 todavía se cuela algo.

---

## Orden y criterio de parada · revisado tras medir

El plan original iba Fase 1 → 2 → 3 dando por hecho que el filtro había que
arreglarlo. La medición dice otra cosa: el eco ni siquiera tenía que llegar al
filtro.

```
Fase 0 (medir)  ·  HECHA
      │
      └─ veredicto: el problema era la puerta de energía (179x2 = 358)
                │
      Fase 1.0  (respetar el umbral del Panel)     ✅  FC 2.9 -> 0.0
      Fase 1.0b (suelo del modo automático)        ✅
      Fase 1.1  (la puerta mientras habla)         ✅  medida: se queda en x2.0
                │
                └─→ medido con el volumen AL MÁXIMO
                            │
                            └─ FC sigue en 0.0  ->  Fases 2 y 3 ARCHIVADAS
                                        │
                            Fase 1.2 (fusible + agujeros del filtro)
                                        └─ lo único que queda, y es red de
                                           seguridad, no arreglo
```

Cuatro mediciones tras la Fase 1 —volumen normal, volumen máximo y dos de
puerta— dan **FC = 0,0** en todas. El bucle está resuelto.

**El atajo que no es código:** con auriculares el problema desaparece entero, en
cualquier fase. Está medido y es la referencia de "esto es lo mejor que puede
salir" — y a partir de la Fase 1.0, con altavoces se consigue lo mismo.

## Fuentes

- [Uberi/speech_recognition#748](https://github.com/Uberi/speech_recognition/issues/748) — el mismo problema, abierto y sin solución; quien lo abrió se estrelló justo en la sincronización con los altavoces, que es la razón de que la Fase 2 empiece por la referencia
- [strands-labs/pywebrtc-audio](https://github.com/strands-labs/pywebrtc-audio) · [LiveKit rtc APM](https://docs.livekit.io/reference/python/livekit/rtc/index.html) · [speexdsp-python](https://github.com/xiongyihui/speexdsp-python)
- [Cómo funciona WebRTC AEC3](https://switchboard.audio/hub/how-webrtc-aec3-works/) — el estimador de desfase y por qué la alineación lo es todo
- [rhasspy/wyoming-satellite](https://github.com/rhasspy/wyoming-satellite) — el satélite de Home Assistant usa el mismo esquema: AEC de WebRTC + palabra de activación
- [PyAudioWPatch](https://github.com/s0d3s/PyAudioWPatch) — plan B para la referencia (bucle de retorno WASAPI) si algún día KALIX reproduce audio que no ha generado él
