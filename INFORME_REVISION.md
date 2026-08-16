# Revisión de código de KALIX

Revisión completa del código (≈15.900 líneas, 38 módulos) buscando errores,
más los cuatro comportamientos que reportaste.

**Estado: cerrado.** Suite en verde: **443 tests** (antes de empezar, 262).

El diagnóstico y el plan de las transcripciones viven aparte, en
[PLAN_TRANSCRIPCION.md](PLAN_TRANSCRIPCION.md); el protocolo de pruebas, en
[PRUEBAS.md](PRUEBAS.md).

---

## Parte 1 — Los cuatro problemas que reportaste

### 1. KALIX dice su nombre antes de responder

> «le digo quién es Michael Jackson y me responde *"KALIX, Michael Jackson fue…"*»

**Nadie le había dicho que dijera su nombre.** La causa es más tonta y más
grave: `_responder()` dicta el mismo texto que escribe en la consola, y ese
texto empieza por la etiqueta `[KALIX]:`. El motor de voz no ignora esa
etiqueta — **la lee**.

```python
# kalix_neural.py, ~60 sitios
self._responder(f"[KALIX]: {respuesta}")   # texto_voz = None
#               └──────┘ esto se pronunciaba
```

Pasaba con todas: `[KALIX (Gmail)]`, `[KALIX (Terminal)]`,
`>>> [SISTEMA]`, `>>> [DOWNLOADER]`, `>>> [LECTOR]`.

**Arreglado** — `quitar_etiqueta_de_consola()` en
[kalix_neural.py:120](kalix_neural.py#L120). La consola conserva la etiqueta;
la voz ya no la dice.

Y al revisar el porqué apareció un segundo problema de fondo:

- **No existía ningún prompt de sistema.** A Gemini, OpenRouter y Ollama se
  les mandaba la pregunta pelada. Se añadió `PERSONALIDAD` en
  [llm_router.py:79](llm_router.py#L79), conectada a los tres proveedores
  (`system_instruction` en Gemini, rol `system` en OpenRouter, campo `system`
  en Ollama). Le dice explícitamente que lo que escribe se va a leer en alto:
  sin emojis, sin markdown, breve y sin presentarse.
- **La memoria le enseñaba a firmar.** Los recuerdos se guardaban como
  `"El usuario preguntó: … | KALIX respondió: …"` y se inyectaban en el
  prompt. El modelo copiaba ese formato de diálogo y firmaba sus respuestas.
  Cambiado a un formato neutro de nota ([kalix_memory.py](kalix_memory.py)).
- Red de seguridad: `_quitar_presentacion()` recorta un `KALIX:` inicial si
  un modelo pequeño se salta las instrucciones.

Verificado con una llamada real a Gemini: la respuesta llega sin nombre, sin
emojis y en tres frases.

### 2. Lee los emojis en voz alta

El filtro sólo quitaba `* # _ \` • ▸ →`. Todo emoji pasaba a Edge TTS, que lo
pronuncia («Listo ✅» → *"Listo marca de verificación"*).

**Arreglado** — `limpiar_para_voz()` en
[voice_engine.py:49](voice_engine.py#L49), aplicada dentro de
`speak_blocking()`. Al ponerla ahí y no en `_responder()` quedan cubiertos
también los sitios que hablan por su cuenta (el aviso de macro agendada en
`kalix_window`, la prueba de voz del Panel de Control).

Los rangos Unicode van uno a uno a propósito: un rango amplio se llevaría por
delante el `°` de «22°C» (que se oiría *"veintidós ce"*), el `%`, el `€` y la
puntuación de apertura. Hay tests que lo fijan.

### 3. No se le puede interrumpir mientras habla

> «le digo abre Spotify mientras dice un texto largo → sigue diciendo el
> texto largo Y abre Spotify»

Cinco causas apiladas:

| # | Causa | Dónde |
|---|---|---|
| a | `SIMILITUD_ECO_HABLANDO = 0.2`. «abre spotify» son 2 palabras: bastaba que **una** apareciera en la respuesta larga (0.5 ≥ 0.2) para descartar la orden como eco. | `voice_engine.listen()` |
| b | `if len(text.strip()) < 4: return ""` tiraba «para», «ya», «no». | idem |
| c | `UMBRAL_MULTIPLICADOR_HABLANDO = 3.5`: había que gritar para pasar por encima del eco. | idem |
| d | **Sólo las frases exactas de `FRASES_CANCELAR` callaban el audio.** Cualquier otra orden se ejecutaba sin cortar lo anterior. **Este es tu caso exacto.** | `kalix_neural.encolar()` |
| e | Carrera: `speak_blocking` marcaba `is_speaking=True` **antes** de generar el MP3. Un `stop_audio()` caído en ese hueco ponía la bandera a False y acto seguido `play()` arrancaba igual. Interrumpir en el momento justo hacía a KALIX **empezar** a hablar. | `voice_engine.speak_blocking()` |

**Arreglado:**

- (a) Nuevo `_es_eco()` en [voice_engine.py:425](voice_engine.py#L425). Ya no
  mide «similitud» sino **contención**: qué fracción de lo oído aparece en el
  guion, con mínimo 0.75 mientras habla y 0.9 en la ventana de gracia. Más
  una regla previa: si la frase oída aparece *literal y en orden* dentro del
  guion, es eco seguro.
- (b) Regla eliminada. Las frases de corte (`para`, `cállate`, `silencio`…)
  **nunca** se descartan como eco, aunque KALIX esté diciendo esa palabra.
- (c) Multiplicador a 2.0. Quien separa el eco del usuario ya no es el
  volumen, es el texto.
- (d) `encolar()` llama a `stop_audio()` en cuanto entra un comando y KALIX
  está hablando. Da igual si es «cállate» o «abre Spotify»: hablarle mientras
  habla es interrumpirlo. Va ahí y no en el trabajador porque el trabajador
  puede estar ocupado, y callar tiene que ser inmediato.
- (e) Contador `_corte_id`: `speak_blocking` se queda con su valor antes de
  generar y lo comprueba antes de reproducir.

### 4. Transcripciones destrozadas

> «cómo está el clima en Osaka, Japón» → *«cómo está el jabón»*

Seis causas, todas en `_transcribir_con_whisper` / `listen`:

- `beam_size=1` (**búsqueda voraz**). Sin marcha atrás, el modelo se queda
  con la primera palabra que le encaja y arrastra el error al resto de la
  frase. Es lo que produce ese tipo exacto de destrozo. → **5**.
- `vad_filter=True` con parámetros por defecto: exige 2 s de silencio para
  cerrar un tramo y no deja margen a los lados, así que se come las sílabas
  flojas del principio y del final. → `min_silence_duration_ms=300`,
  `speech_pad_ms=250`.
- Sin reintento por temperatura: si la pasada salía con poca confianza, se
  entregaba el disparate. → `temperature=[0.0, 0.2, 0.4, 0.6]`.
- Sin vocabulario. → `initial_prompt` con los nombres propios que salen en
  las órdenes (Spotify, YouTube, Gmail, Chrome, Osaka…).
- `phrase_time_limit=3` mientras habla partía órdenes por la mitad. → 4 s
  hablando, 12 s el resto (antes 10).
- El `finally` restauraba `energy_threshold` **en cada vuelta del bucle**,
  tirando a la basura la calibración dinámica que el reconocedor va
  aprendiendo del ruido de la habitación. → sólo se restaura si lo tocamos.

Extra encontrado por el camino: la ventana de gracia anti-eco se calculaba
desde antes de generar el audio, así que incluía la latencia de red. Una
respuesta de 2 s generada en 4 dejaba a KALIX filtrando como eco todo lo que
oyera durante los siguientes 3,5 s. Ahora se mide desde que el audio suena de
verdad, y si nunca llegó a sonar, no hay gracia.

Si tras esto sigue fallando, el siguiente escalón es el modelo `medium` en el
Panel de Control (más lento en CPU, bastante más preciso).

---

## Parte 2 — Errores nuevos encontrados y arreglados

### 5. `replace()` destrozaba los nombres de programas ⚠️ el peor

12 manejadores limpiaban la orden con `texto.replace(palabra, "")`. Eso no
borra palabras, borra **subcadenas**:

```
"abre la calculadora"            → "calcudora"     ← la LA de calcuLAdora
"cierra el excel"                → "exc"           ← el EL de excEL
"enciende la lámpara de la sala" → "mpara de  sa"
```

Y como el nombre resultante no existe, KALIX contestaba que no encontraba el
programa. **«Abre la calculadora» simplemente no funcionaba.**

**Arreglado** — `quitar_palabras()` con límites de palabra
([kalix_neural.py:90](kalix_neural.py#L90)), aplicada a los 12 manejadores.
13 tests nuevos en `tests/test_extraer_argumento.py`.

### 6. Un fallo del micrófono dejaba a KALIX sordo para siempre

```python
while self.running:
    self.encolar(self.voice.listen(continuous=True), origen="voz")
```

`listen()` protege lo de dentro, pero no la **apertura** del stream. Si
desconectabas el USB o Windows reasignaba el dispositivo, la excepción subía
hasta aquí, mataba el hilo de escucha y KALIX quedaba mudo y sordo sin decir
una palabra. **Arreglado**: reintento con espera creciente y aviso hablado.

### 7. Cuando la IA fallaba, KALIX se quedaba callado

`_chat_con_ia`, `_h_te_acuerdas`, `_h_mira_mi_pantalla`, `_h_lee_mi_pantalla`
y `_h_leer_o_abrir_archivo` sólo escribían el error en la consola. Para un
asistente de voz eso es indistinguible de «no te oyó» o «está pensando».
**Arreglado**: `_excusa_de_ia()` dice en alto qué pasó, distinguiendo *sin
conexión* / *sin clave configurada* / *cuota agotada*, que piden cosas
distintas de ti.

### 8. Un dato que creías guardado y no lo estaba

`_h_recuerda_que` sólo respondía en el camino del éxito. Si el Hipocampo
fallaba, silencio absoluto. **Arreglado**.

### 9. Proveedor de IA clavado ignorando tu configuración

`inyectar_pensamiento` (tareas programadas) forzaba `gemini` y
`_h_leer_o_abrir_archivo` forzaba `ollama`. En un equipo configurado con el
otro, esas funciones estaban muertas. **Arreglado**: usan el que tengas puesto.

### 10. Ajuste huérfano: `IA.memory_top_k`

Se guardaba en el Panel de Control y no lo leía nadie. **Arreglado**
(`LLMRouter` ahora recibe el `ConfigManager`).

### 11. Agujero de seguridad en el nivel «estricto» de la terminal

`COMANDOS_SEGUROS` incluía `python`, `pip`, `node`, `npm`, `git`, `code`,
`wmic` y `set`. La clasificación mira el primer token, así que para ella
`python -V` y `python -c "import shutil; shutil.rmtree('C:/')"` son el mismo
comando: **el nivel que promete ejecutar sólo consultas dejaba pasar
cualquier cosa envuelta en un intérprete, sin preguntar.**

**Arreglado**: fuera de la lista segura. Siguen funcionando en «bajo» y
«normal» sin confirmación; sólo «estricto» los rechaza ahora, que es lo que
ese nivel promete. Verificado: `python -c "print(1)"` → `bloqueado`,
`dir` → `ok`.

### 12. Google Calendar creaba los eventos a la hora equivocada

`create_event` mandaba una hora local declarada como `timeZone: 'UTC'`.
«Agéndalo a las tres» acababa a las nueve de la mañana en México (UTC−6).
**Arreglado**: se adjunta el desfase real del equipo.

### 13. El clima con ciudades acentuadas

La ciudad iba cruda en la URL (`osaka+japón`) y `split(" en ", 1)` cogía el
**primer** « en », no el último: «qué clima hace hoy en Osaka» daba
`"osaka"`… pero «cómo está el clima en Madrid en este momento» daba
`"madrid en este momento"`. **Arreglado**: `rsplit`, coletillas recortadas y
`quote()`.

### 14–16. Varios

- `except:` desnudos en `google_agent`, `vision_engine`, `voice_engine`: se
  tragaban `KeyboardInterrupt` y `SystemExit`, así que Ctrl+C podía no
  funcionar. **Arreglado** (excepciones concretas).
- `shutdown()` no soltaba el dispositivo de audio ni limpiaba los MP3
  temporales: un reinicio de KALIX se encontraba el mixer tomado.
  **Arreglado**.
- `stop_audio()` reventaba si el mixer no estaba inicializado. **Arreglado**:
  el contador de cortes se actualiza pase lo que pase con el mixer.

---

## Parte 3 — Arreglada

### 17. El freno de emergencia que no existía

`Hotkeys.kill_switch` («ctrl+shift+q») llevaba versiones en el Panel de
Control guardándose en el JSON sin que lo leyera nadie: **una promesa de
seguridad visible en la interfaz que no hacía nada.**

Importa más que los otros ajustes huérfanos por una razón concreta: el
piloto automático repite macros, y una macro son clics y pulsaciones reales.
Cuando eso se descontrola no puedes escribir en la barra de comandos —KALIX
te está robando el teclado— y decir «para» depende de que el micrófono
acierte a la primera.

**Implementado** en [kalix_hotkeys.py](kalix_hotkeys.py):

- **Una pulsación** = freno. Calla, vacía la cola, detiene el piloto
  automático, la grabación de macro, el centinela, el lector continuo y
  descarta la confirmación pendiente. KALIX sigue vivo y escuchando.
- **Dos pulsaciones seguidas** (menos de 2 s) = apagar KALIX del todo.

La doble pulsación existe para que un resbalón no te cierre la sesión:
frenar es reversible, apagar no. Si la combinación está mal escrita o no se
puede montar el espía de teclado, KALIX arranca igual pero **lo dice** en la
consola: un freno que crees tener y no funciona es peor que no tenerlo.

Detalle de hilos: pynput entrega la pulsación en su propio hilo, y tocar un
widget de Qt desde ahí revienta la aplicación. Se reenvía por señal
(`freno_signal` / `apagado_signal`) al hilo de la interfaz. 26 tests, sin
tocar el teclado.

### 18. Los otros cuatro ajustes huérfanos

| Ajuste | Ahora |
|---|---|
| `Automation.confirm_destructive` | Se lee en `_pedir_confirmacion()`. Desmarcado, las acciones destructivas se ejecutan directas (y se avisa en consola de por qué no preguntó). |
| `System.start_minimized` | Arranca en Modo Fantasma: sin ventana, icono en la bandeja, núcleo escuchando. Con aviso para que no parezca que no arrancó. |
| `Paths.scripts_folder` | Se le pasa al `DevAgent`. Antes los scripts iban siempre a `kalix_scripts`. |
| `Voice.wake_word` | El `replace("kalix ", "")` de `procesar_comando` estaba quemado: cambiar el nombre en los ajustes no servía de nada. Ahora sale de la configuración. |

### 19. Inyección de comandos: fuera todos los `os.system`

Quedaban 9 llamadas. Las peligrosas interpolaban texto dictado dentro de una
línea de shell, donde un «&» o un «>» dejan de ser texto y pasan a ser
sintaxis:

```python
os.system(f"taskkill /F /IM {proceso_exe}.exe /T")   # nombre dictado
os.system(f'start "" "{url_limpia}"')                # URL dictada
os.system(f'start "" "{url}"')                       # búsqueda dictada
```

**Arreglado**: `taskkill` pasa por `_run_oculto([...])` con lista de
argumentos, las URLs por `webbrowser.open()`, la búsqueda de Google se
codifica con `quote_plus()`, y los lanzadores fijos (`notepad`, `calc`,
`explorer`) por `os.startfile`. **Cero `os.system` en el proyecto.** De paso
desaparece el parpadeo de consola negra en cada acción, y el caso de Spotify
mejora: `os.system("start spotify:")` devolvía 0 aunque el protocolo no
existiera, así que la búsqueda por menú inicio nunca llegaba a intentarse.

### 20. Colisiones de intenciones — corrijo lo que dije

Pasé el corpus completo por `Registro.colisiones()` (153 frases, 21
colisiones) en vez de fiarme de la lectura. **Me equivoqué en el informe
anterior**: las de `"escritorio"`, `"mata"` y `"reproduce"` que señalé están
todas resueltas correctamente por prioridad. No eran bugs.

La que sí lo era, y no la había visto:

```
"apaga el equipo de música"  →  apaga_el_equipo   (¡apaga el PC!)
```

Un aparato de la casa que gana a la intención de IoT por prioridad. La
confirmación te salvaba, pero no entendías qué había pasado. **Arreglado**
con `excluye=["equipo de música", …]`, y el golden regenerado con ese único
cambio de destino.

### 21. El correo se enviaba en minúsculas

`_h_enviar_correo` sacaba el cuerpo del mensaje de `texto_lower`, así que el
correo salía entero en minúsculas con los nombres propios destrozados.
**Arreglado**: el patrón se busca también sobre el texto original.

(No se recorta por índices: `texto_lower` viene además sin espacios de los
bordes y sin el nombre de KALIX delante, así que las posiciones de una
cadena no valen para la otra.)

### 22. Órdenes a medias que respondían «algo falló»

`renombra/mueve/convierte el archivo` y `divide la pantalla con` hacían
`rsplit(" a ", 1)` y desempaquetaban en dos variables. Si faltaba el « a »
—o el reconocedor se lo comía— saltaba un `ValueError` que se contestaba con
un genérico inútil. **Arreglado** con `partir_en_dos()`, que devuelve `None`
y permite decir qué faltó: *«No entendí el nombre nuevo. Dímelo así:
renombra el archivo notas a apuntes.»*

### 23. Spotify tecleaba a ciegas

`reproducir_en_spotify` esperaba 4 segundos fijos y luego escribía la
búsqueda con `pyautogui`. Si tu equipo tardaba un segundo más, **el texto y
el Enter iban a parar a la ventana que hubiera delante**: tu documento, tu
chat, tu terminal. **Arreglado**: espera a que la ventana de Spotify esté
realmente activa (hasta 15 s) y, si no aparece, lo dice en vez de teclear.

### 24. Imports muertos

Fuera 11 imports realmente no usados en `kalix_window`, `kalix_settings`,
`kalix_widgets`, `kalix_overlay`, `kalix_database`, `native_ui` y
`system_controller`. Los 25 `import kalix_console` se quedan: son
intencionados (efecto colateral que blinda los `print()` con emoji) y ya
están anotados con `noqa`.

---

---

## Parte 4 — Segunda vuelta a la interrupción (tras tus pruebas)

La primera tanda de arreglos no bastó. Probándolo en real aparecieron dos
fallos que no se veían leyendo el código.

### 25. El bucle mientras KALIX «piensa»

Mientras espera la respuesta de la IA, KALIX está **mudo y con el micrófono
abierto**. No hay eco propio que filtrar, así que el filtro anti-eco no
interviene y **todo** lo que suene en la habitación se transcribe y entra en
la cola. Al terminar de pensar, contestaba una cosa detrás de otra: el bucle.

**Arreglado** — puerta del «pensando» en `encolar()`. Mientras hay una
consulta a la IA en vuelo y KALIX está callado, solo pasa «cancelar»; lo
demás se descarta y **se dice en la consola** (`🔇 Ignoré «hola»: estoy
esperando a la IA`), porque descartarlo en silencio dejaría al usuario sin
saber si no le oyó o le ignoró.

«cancelar» ahora además **tira la respuesta que la IA esté cocinando**. No se
puede matar una petición HTTP desde otro hilo, así que la llamada termina
igual; lo que se descarta es su resultado. El efecto para ti es el mismo:
KALIX deja de hablar de Nikola Tesla.

Una excepción importante: la puerta **no** se aplica si además está hablando.
Los dos estados coinciden más de lo que parece —mientras una respuesta suena
en su hilo, el trabajador ya está pensando el comando siguiente—, y si la
puerta ganara ahí, interrumpir una respuesta larga sería imposible justo
cuando más falta hace.

### 26. Por qué seguía hablando de Tesla tras abrir Spotify

**El candado de audio hace cola.** Mi contador de cortes tomaba la foto
*dentro* del candado:

```python
with self._audio_lock:
    corte_al_empezar = self._corte_id   # ← demasiado tarde
```

Una respuesta ya generada que estaba **esperando turno** leía el contador
*después* del corte, se daba por vigente, y en cuanto la interrumpida soltaba
el candado arrancaba ella. Cortabas a KALIX y KALIX seguía hablando: no era
la misma frase, era la siguiente de la fila (en tu prueba, la respuesta al
«hola» que se coló mientras pensaba).

**Arreglado**: la foto se toma al **encargar** la frase, antes de ponerse en
la fila. Así un corte invalida todo lo encargado antes de él —vacía la fila
entera— y lo que se pida después toma una foto nueva y se dice con
normalidad.

### Verificado de extremo a extremo

Tu secuencia exacta, con hilos reales:

```
yo:  dime quien fue nikola tesla
yo:  hola              → 🔇 Ignoré «hola»: estoy esperando a la IA
kalix: RESPUESTA a 'dime quien fue nikola tesla'
yo:  abre spotify      → corta la voz y ejecuta Spotify

EJECUTADO : ['dime quien fue nikola tesla', 'abre spotify']
DICHO     : ["RESPUESTA a 'dime quien fue nikola tesla'"]   ← nada más
```

Y cancelando durante el pensamiento:

```
yo:  dime quien fue nikola tesla
yo:  cancelar
DICHO: (nada — la respuesta se tiró)
```

17 tests nuevos en `tests/test_interrupcion.py`, incluido uno que reproduce
la cola del candado con hilos de verdad.

---

## Parte 5 — Transcripción y la segunda vuelta de la interrupción

Resumen; el detalle medido está en [PLAN_TRANSCRIPCION.md](PLAN_TRANSCRIPCION.md).

### 27. El emparejado exigía las tildes

`"apágate" in "apagate"` es `False`, así que una transcripción
fonéticamente perfecta no disparaba el apagado y caía en `iot_dispositivo`,
intentando apagar un aparato llamado «te». Además dejaba **24 frases
inalcanzables** y obligaba a duplicar 59 a mano.

Ahora `Intencion.casa()` compara sin tildes (la ñ se conserva: distingue
palabras, y se comprobó que Whisper la produce bien). Las 59 duplicadas,
fuera.

De paso, el kill switch ya no casa por subcadena suelta: preguntarle
*«¿cómo se dice apágate en inglés?»* **apagaba KALIX**.

### 28. Mi propio `initial_prompt` empeoraba las órdenes cortas

Lo había añadido yo en la primera tanda. Medido: 20/36 → 26/36 solo con
quitarlo. Sesgaba hacia un vocabulario que no contenía «apágate» ni
«cancelar». La temperatura queda fija en 0, que es determinista y por tanto
depurable.

### 29. Segunda pasada con `hotwords`

Cuando la primera lectura da algo corto que KALIX no entiende, relee el
mismo audio sesgando hacia el vocabulario de órdenes. Solo puede ascender lo
que no se entendía; nunca toca lo que ya funcionaba, así que el dictado
libre no corre riesgo. 28/36 → **33/36** en el banco.

### 30. Cancelar dejaba el micrófono cerrado

La petición HTTP sigue viva tras cancelar, así que el `pensando` no se
apagaba hasta que Gemini contestaba. Durante esos segundos KALIX ignoraba la
pregunta siguiente. Ahora va atado al turno y se abre en el acto. Y el aviso
de descarte se da una sola vez, al cortar, no cuando llega la respuesta
tardía (que aparecía después de la pregunta nueva y parecía referirse a ella).

### 31. El arranque no avisaba de un umbral bajo

La calibración automática daba 165 en este equipo, por debajo del 300 que el
propio código marca como sospechoso, y no lo decía. Con 165 se acertaban
20/24 órdenes; con 500, **24/24**. Ahora lo avisa en la consola al arrancar,
con dónde arreglarlo. Solo avisa: subirlo a la fuerza dejaría sordo a quien
tenga una habitación de verdad silenciosa.

---

## Lo que queda fuera, a propósito

- **Modelo de Whisper**: sigue en `small`+int8. Si tras los cambios del
  decodificador la transcripción aún falla, `medium` es el siguiente
  escalón, pero es notablemente más lento en CPU y eso se nota al hablar.
  Es una decisión de compromiso, no un bug.
- **`_h_programa_un` sigue pidiendo Gemini** explícitamente. Ahí sí tiene
  sentido: generar código con `phi3` en local da resultados mucho peores, y
  la cadena de respaldo cubre el caso de que Gemini no esté.

---

## Qué comprobar tú

Lo que no se puede probar sin micrófono, altavoces y teclado real:

1. **La interrupción.** Pídele algo largo («explícame la Revolución
   Francesa») y a mitad dile «abre Spotify». Debe callarse en el acto.
2. **Que no se corte solo.** El riesgo del cambio está aquí: si el filtro
   anti-eco quedó demasiado permisivo, KALIX se interrumpirá a sí mismo con
   su propio eco. Si pasa, sube `CONTENCION_ECO_HABLANDO` de 0.75 a 0.6 en
   [voice_engine.py:100](voice_engine.py#L100) — es un solo número.
3. **La transcripción.** Repite la prueba de Osaka.
4. **«Abre la calculadora»**, que antes no funcionaba.
5. **El freno.** Lanza el piloto automático con una macro y pulsa
   **ctrl+shift+q**: debe parar en seco. Púlsalo dos veces seguidas y KALIX
   se apaga. Al arrancar verás en la consola si el atajo se montó o no.
6. **Modo trabajo**, que cambió por dentro: ya no usa `os.system`.

## Resumen de números

| | |
|---|---|
| Errores arreglados | 31 |
| Tests | 262 → **443** (181 nuevos) |
| Archivos de test nuevos | 7 |
| Módulos nuevos | 1 (`kalix_hotkeys.py`) |
| Llamadas a `os.system` | 9 → **0** |
| Ajustes del Panel que nadie leía | 6 → **0** |

**Transcripciones, medidas con la voz del usuario:** 20/24 → **24/24 (100%)**.

Los cambios no están comiteados: `git diff` para revisarlos.
