# Órdenes cortas mal transcritas — diagnóstico y plan

## Cómo se midió

Banco de pruebas con 48 clips: 6 órdenes cortas (`apágate`, `cancelar`,
`confirmar`, `para`, `cállate`, `adelante`) y 2 frases largas de control, en
2 voces, degradadas con ruido blanco a 20 / 10 / 5 dB de SNR. Cada clip pasa
por 6 variantes del decodificador. El audio es **idéntico** entre variantes
(semilla fija), así que toda diferencia es del decodificador.

**Lo que esto mide y lo que no.** Mide propiedades del decodificador, que no
dependen de quién hable. **No** mide tu voz, tu acento ni tu micrófono. Dicho
esto, reprodujo tu fallo exacto —`apágate` → `apárate`— así que lo que se ve
aquí es representativo del problema real.

La métrica que vale no es «¿la transcripción es exacta?» sino **«¿dispara la
orden correcta en KALIX?»**. Las dos aparecen abajo porque no coinciden.

## Resultados

| Variante | Transcripción exacta | **Dispara la orden correcta** | Frases largas |
|---|---|---|---|
| A — lo que KALIX hace hoy | 18/36 | **20/36** | 5/12 |
| B — sin reintento por temperatura | 18/36 | **20/36** | 5/12 |
| C — sin `initial_prompt` | 21/36 | **26/36** | 5/12 |
| D — sin temperatura y sin prompt | 21/36 | **26/36** | 5/12 |
| E — D, además sin VAD | 20/36 | **25/36** | 5/12 |
| F — `hotwords` con el vocabulario de órdenes | 31/36 | **31/36** | **0/12** |

## Veredicto de cada hipótesis

### H1 — El reintento por temperatura · ❌ REFUTADA

Era mi principal sospecha y **estaba equivocada**. A y B dan resultados
idénticos, fallo por fallo. Y la prueba directa: 8 pasadas del mismo audio de
«cancelar» → **1 solo resultado distinto**. El reintento no llega a
dispararse; `log_prob_threshold` no se cruza en estos clips.

Consecuencia: el «a veces» que notas **no es aleatoriedad del decodificador**.
Viene de la variación real de tu audio —distancia al micro, ruido de fondo,
cómo pronuncies esa vez—. Es un dato útil: significa que grabar la misma
orden varias veces y medir sí tiene sentido, porque el motor es determinista.

### H2 — Mi `initial_prompt` · ✅ CONFIRMADA, y es cara

20/36 → 26/36 solo por quitarlo. **Un 30% de mejora relativa**, sin coste en
las frases largas. El prompt que añadí en la tanda anterior estaba haciendo
daño: sesga hacia un vocabulario que no contiene «apágate» ni «cancelar».

### H3 — Whisper es malo con palabras aisladas · ✅ CONFIRMADA

Incluso en el mejor caso sin ayuda (D) se queda en 26/36. Y hay fallos
categóricos, no de matiz: `cállate` → **`gracias`**. Eso no lo arregla ningún
parámetro.

### H5 — El VAD se come el ataque · ❌ REFUTADA

Quitarlo empeora (25 vs 26). Se queda como está.

### `hotwords` — la sorpresa útil, con trampa

31/36 en órdenes cortas, **el mejor resultado con diferencia**. Pero
destroza la dictado libre: **0/12** en frases largas («cómo está el clima
**en** Osaka» → «como está el clima **de** osaka»). No sirve como ajuste
global; sí como **segunda pasada** dedicada a las órdenes.

---

## El hallazgo que no estaba en ninguna hipótesis

Mira los fallos reales de la mejor variante:

```
dijiste 'apágate'  -> oyó 'apagate'  -> KALIX hace: iot_dispositivo
dijiste 'apágate'  -> oyó 'apagate'  -> KALIX hace: iot_dispositivo
dijiste 'apágate'  -> oyó 'apagate'  -> KALIX hace: iot_dispositivo
```

**`apagate` es una transcripción fonéticamente perfecta.** Lo único que falta
es la tilde escrita. Pero el emparejado de KALIX es literal:

```python
if any(c in texto_lower for c in ["apágate", "apagar sistema", ...]):
```

`"apágate" in "apagate"` es `False`. No dispara el apagado… y entonces la
frase cae en `iot_dispositivo` (modo *empieza*, frases `["enciende","prende","apaga"]`),
que intenta apagar un dispositivo de la casa llamado «te».

Es **peor que no entender**: una orden perfectamente reconocida hace algo
distinto, en silencio. Cuatro de los seis fallos de `apágate` son esto.

Auditando el registro entero:

- **82** frases disparadoras llevan tilde.
- **24 de ellas no tienen gemela sin tilde** → hoy son inalcanzables si el
  transcriptor se come el acento (`'detén el piloto'`, `'qué tengo pendiente'`,
  `'búscame'`, `'nueva pestaña'`, `'añade al inventario'`, `'quién soy'`…).
- Y hay **58 frases duplicadas a mano** con y sin tilde, que existen solo para
  esquivar este problema. Es una solución manual, incompleta y que hay que
  recordar aplicar en cada intención nueva.

El kill switch no está en el registro, así que ni siquiera tiene esa
duplicación: `apagate` y `desconectate` no disparan nada.

---

## Alternativas a Whisper

| Motor | Puntos fuertes | Por qué sí / por qué no |
|---|---|---|
| **NVIDIA Parakeet v3** (`parakeet.cpp`) | 25 idiomas europeos, español entre ellos; ONNX INT8 (~650 MB); 5-10× más rápido que Whisper en CPU; entrenado con 670.000 h multilingües | **El mejor candidato a sustituto general.** Whisper `small` se entrenó sobre todo con inglés y su español flojea con acentos no neutros. Cambio grande: dependencia nueva y hay que medirlo. |
| **Moonshine v2** | **No rellena a 30 s**: procesa exactamente el audio que le das. 5-15× más rápido en clips cortos. Soporta español. Diseñado explícitamente para *voice commands* | **El que mejor encaja con este problema concreto.** Whisper paga el coste de 30 s para una palabra de 0,8 s, y esa arquitectura es justo la causa de H3. |
| **Vosk** (Kaldi) | `SetGrammar(["cancelar","apágate",...,"[unk]"])` **restringe el reconocimiento a una lista cerrada**. Modelos pequeños, streaming, muy rápido | Peor precisión general que Whisper, pero eso da igual para un conjunto cerrado: con gramática restringida el acierto en órdenes es casi total. **Ideal como canal de órdenes** junto a Whisper para el dictado libre. |
| **sherpa-onnx (KWS)** | Detección de palabras clave en CPU, muy ligera | Los modelos publicados son chino/inglés. **No hay modelo de español**; habría que entrenarlo. Descartado por ahora. |
| **openWakeWord** (ya en el proyecto) | Ya está integrado para la palabra de activación | Se podría entrenar un modelo por orden crítica, pero es un Colab por palabra. Desproporcionado. |
| **Whisper `medium`** | Mismo código, un solo ajuste | Ayudará, pero es notablemente más lento en CPU y eso se nota al hablar. Es el plan B barato, no la solución. |

**Lectura de fondo:** Whisper es autorregresivo con prior de lenguaje — por
eso *inventa* («gracias» donde dijiste «cállate»). Los modelos CTC (Vosk,
Parakeet) no tienen ese prior y fallan de forma más honesta. Para un conjunto
cerrado de órdenes, la gramática restringida gana a cualquier afinado.

---

## Plan de ejecución

Ordenado por relación beneficio/riesgo. Los pasos 1-3 no añaden ninguna
dependencia.

> **Estado: pasos 1, 2, 3 y 5 hechos. El paso 4 se descarta con datos.**
>
> | | órdenes cortas que disparan lo correcto |
> |---|---|
> | Al empezar | 20/36 |
> | Tras tildes + quitar el prompt (pasos 1 y 2) | 28/36 |
> | **Con la segunda pasada (paso 3)** | **33/36** |
>
> Frases largas: 5/12 en los tres estados — ninguna mejora se paga con
> dictado libre. 421 tests en verde, golden sin un solo cambio de destino.
>
> **Medición real con tu voz** (`--ordenes`, 3 vueltas): 20/24 = 83%, y los
> 4 fallos concentrados **todos en la vuelta 2** (vueltas 1 y 3: 8/8). Eso
> apunta a una condición transitoria, no al decodificador. Ver la nota del
> umbral al final.

### Paso 1 — Emparejado insensible a tildes  ·  ✅ HECHO

Normalizar tildes a los dos lados de la comparación (texto oído y frase
disparadora) en `Intencion.casa()` y en el kill switch.

- Recupera las **24 frases hoy inalcanzables**.
- Convierte `apagate` → apagado real, en vez del `iot_dispositivo` silencioso.
- Permite **borrar las 58 duplicaciones manuales**, y que las intenciones
  nuevas dejen de tener que acordarse.
- Se hace en un sitio, con tests: el golden dirá si algo cambia de destino.

Hecho además: el kill switch ya no casa por **subcadena suelta**. Era
`"apágate" in texto_lower`, así que preguntarle *«¿cómo se dice apágate en
inglés?»* mataba el proceso. Ahora tiene que ser la frase entera o su
principio. Al aflojar el emparejado con las tildes, dejar la subcadena
habría multiplicado ese riesgo.

**Sigue pendiente de tu decisión:** `apágate` mata el proceso **sin pedir
confirmación**. No lo he cambiado porque no me lo dijiste. Si quieres que
la pida, es un cambio de dos líneas.

### Paso 2 — Quitar mi `initial_prompt`  ·  ✅ HECHO

Revertido el `VOCABULARIO_KALIX` que añadí, y la temperatura fijada a 0
(determinista: si una orden falla, falla siempre igual y se puede depurar).
Ambos con el motivo y los números medidos anotados en el código.

### Paso 3 — Segunda pasada con `hotwords`  ·  ✅ HECHO

Cuando la primera lectura devuelve algo **corto** (≤4 palabras) que KALIX
**no entiende**, se relee el mismo audio sesgando hacia el vocabulario de
órdenes. Tres reglas que lo hacen seguro:

- Solo entra si la alternativa era mandarlo al chat con la IA. Es decir,
  cuesta menos que lo que costaba antes fallar.
- La segunda lectura solo puede **ascender** algo que no se entendía a una
  orden. Nunca cambia algo que ya funcionaba, así que el dictado libre no
  corre ningún riesgo (medido: 5/12 antes y después).
- El motor de voz no sabe qué órdenes existen. `NeuralThread` le presta un
  resolutor y un vocabulario sacados de las mismas listas que usa el
  despachador, así que no pueden desincronizarse.

Rescató en el banco:

```
'Apárate'      -> 'apagate'
'Confirmad'    -> 'confirmar'
'Acelante'     -> 'adelante'   (x2)
'Gracias a ti' -> 'cállate'    <- este lo daba yo por perdido
```

### Paso 4 — Resolutor difuso  ·  ❌ DESCARTADO con datos

Medí el parecido de cada fallo contra la orden esperada antes de escribir
una línea. El resultado tumba la idea por dos motivos independientes:

**1. No sirve para tus fallos.** Los reales son errores de *segmentación*
(el modelo parte la palabra en otras), no erratas de una letra:

| tu fallo | parecido |
|---|---|
| `Ganza la` → `cancelar` | 0.50 |
| `Con fin, hermano` → `confirmar` | 0.64 |
| `Calla a ti` → `cállate` | 0.71 |
| `a ver el Spotify` → `abre spotify` | 0.71 |

**2. El umbral que haría falta es peligroso.** Para atrapar esos habría que
bajar a 0.71 o menos, y ahí abajo está esto:

```
'estado del sistema'  se parece 0.74 a  'cierra el sistema'   → apagaría el PC
'modo silencio'       se parece 0.76 a  'silencio'
'confirmar envío'     se parece 0.75 a  'confirmar'
```

**3. Y además es redundante.** Los fallos que un umbral *seguro* (≥0.85) sí
atraparía —`Apárate`, `Confirmad`, `Acelante`— **ya los arregla el paso 3**,
y mejor: releyendo el audio en vez de adivinar a partir de una errata.

Un mecanismo que no arregla los fallos reales, que necesita un umbral
peligroso para intentarlo, y cuyos casos buenos ya están cubiertos, no
merece existir. Si aun así lo quieres, dilo: son unas 30 líneas.

### Paso 5 — Arreglar la herramienta de medida  ·  ✅ HECHO

`herramientas/comparar_stt.py` ya no tiene su propia copia de los ajustes:
**llama al mismo método que usa KALIX al escucharte**
(`VoiceEngine._transcribir_con_whisper`). Por construcción no puede volver
a quedarse atrás, que es lo que había pasado — seguía midiendo con
`beam_size=1` cuando KALIX ya usaba 5.

Modo nuevo de órdenes cortas, que es el que te toca ejecutar:

```bash
venv\Scripts\python.exe herramientas/comparar_stt.py --ordenes
```

Te pide las 8 órdenes críticas, 3 veces cada una, y saca una tabla de
acierto por orden con lo que oyó cuando falló. Las tildes **no** cuentan
como fallo, porque KALIX ya empareja sin ellas: lo que salga ahí son fallos
de verdad.

Con `--repeticiones 5` para una muestra mayor, y `--modelo medium` para
comparar modelos sin tocar tu configuración.

### Paso 6 — Evaluar cambio de motor  ·  solo si hace falta

Con la herramienta del paso 5, medir Parakeet v3 y Moonshine v2 contra
Whisper `small` con tu voz. Si los pasos 1-4 dejan el problema resuelto, esto
se queda como mejora de latencia, no de precisión.

---

## Lo siguiente

Ejecuta la medición con tu voz:

```bash
venv\Scripts\python.exe herramientas/comparar_stt.py --ordenes
```

Con esa tabla decidimos el paso 3 y el 4 sobre datos tuyos, no sobre TTS.
Lo que espero ver, si el banco sintético es representativo: `cancelar`,
`para`, `abre spotify` y `qué hora es` cerca del 100%; `cállate` como la
peor con diferencia.


---

## Nota: tu umbral de micrófono está bajo

La medición con tu voz imprimió `umbral: 168`. El propio código marca
`UMBRAL_SOSPECHOSO = 300`, con este comentario:

> *Medido con voz real en este equipo: la calibración automática del
> arranque dio 219 y la mitad de los turnos entraban solos.*

Por debajo de ese valor la grabación se dispara con el ruido de la
habitación, así que puede empezar a grabar **antes** de que hables y
capturar la palabra a medias. Encaja con que tus 4 fallos salieran todos en
la misma vuelta mientras las otras dos fueron 8/8.

Antes de tocar nada más del decodificador, prueba esto:

1. Panel de Control → Voz → **Medir ruido ambiente** (mide con la
   habitación como está de verdad, no como estaba al arrancar).
2. Si da menos de 300, pon el umbral a mano entre 400 y 800.
3. Repite `--ordenes`.

Puede ser la palanca más grande que queda, y no cuesta nada probarla.
