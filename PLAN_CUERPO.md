# KALIX necesita un cuerpo — ruta de construcción

Hoy KALIX solo existe mientras una ventana de PyQt6 está abierta en un PC
encendido. Oye por el micrófono del portátil, habla por sus altavoces y se
apaga con él. Este documento traza cómo sale de ahí.

La regla que manda en todas las fases:

> **Si el cuerpo está apagado, KALIX tiene que funcionar exactamente igual
> que hoy.** El cuerpo suma; nunca se convierte en un punto de fallo nuevo.

Esa regla no es prudencia decorativa. Un satélite que se cuelga y deja a
KALIX sordo es peor que no tener satélite, porque el fallo es intermitente y
no se diagnostica.

## Estado

| | |
|---|---|
| Fase 0 · medir antes de comprar | ⬜ pendiente |
| Fase 1 · el nodo mudo (solo oídos) | ⬜ pendiente |
| Fase 2 · la boca | ⬜ pendiente |
| Fase 3 · la palabra propia | ⬜ pendiente |
| Fase 4 · expresión | ⬜ pendiente |
| Médula (Pi siempre encendida) | 🗄️ condicionada a la Fase 3 |
| Servos, cámara, movilidad | 🗄️ archivadas |

## La arquitectura, en una frase

Tres capas: **Cerebro** (tu PC, fuerza bruta y todo lo que *es* el PC),
**Médula** (un nodo de ~4 W siempre encendido, todavía no existe) y
**Nervios** (microcontroladores que son sentidos y músculos).

El Nodo Cabeza es el primer nervio. La médula llega después.

### La decisión que protege el futuro

**La dirección del cerebro es un ajuste, no una constante.** El nodo habla
con "KALIX" en una IP que viene de la configuración. Hoy esa IP es la del
PC; el día que exista la médula, se cambia el número y el firmware no se
toca.

Si esto se hace mal ahora —la IP del PC quemada en el firmware, el protocolo
atado a que Windows esté despierto— la médula obliga a reescribir el nodo
entero. Es la única decisión de la Fase 1 que no se puede corregir barato
después.

## El contrato: lo que no se rompe

Esto funciona hoy. Cualquier fase que lo degrade se revierte, por bien que
salgan los demás números.

| # | Capacidad | Dónde vive |
|---|---|---|
| B1 | Con el nodo desenchufado, el micrófono del PC sigue siendo la entrada | `listen()`, [voice_engine.py:1278](voice_engine.py#L1278) |
| B2 | El fusible anti-eco sigue armado y sigue avisando | `_fusible_deja_pasar()`, [voice_engine.py:732](voice_engine.py#L732) |
| B3 | Las frases de corte siguen cortando, vengan de donde vengan | `FRASES_DE_CORTE`, [voice_engine.py:73](voice_engine.py#L73) |
| B4 | Interrumpirle hablando encima sigue funcionando | [kalix_neural.py:2702](kalix_neural.py#L2702) |
| B5 | El umbral calibrado «Contra mi voz» sigue mandando | `_aplicar_suelo_de_umbral()`, [voice_engine.py:384](voice_engine.py#L384) |
| B6 | El karaoke palabra a palabra sigue al ritmo real del audio | `posicion_ms()`, [kalix_window.py:1591](kalix_window.py#L1591) |
| B7 | Las diez capacidades de [PLAN_ANTIECO.md](PLAN_ANTIECO.md) siguen vigentes | su propio contrato |

B7 no es un atajo: el trabajo anti-eco costó demasiado como para que un
altavoz nuevo lo tire por la ventana sin que nadie se entere.

---

## Fase 0 · Medir antes de comprar

Cuesta cero y decide si el resto tiene sentido.

**Qué se mide:**

1. **Latencia y jitter de tu WiFi** entre el PC y un dispositivo cualquiera
   en la misma banda de 2,4 GHz (el ESP32 no habla 5 GHz). Cien pings.
   Interesa la mediana, pero sobre todo el percentil 95: el audio a trozos
   sufre por el jitter, no por la media.
2. **La línea base actual**, con las herramientas que ya existen:
   `herramientas/medir_eco.py` da FC (falsos comandos por minuto), TIE (tasa
   de interrupción efectiva) y el tiempo en oírte. Sin este número guardado,
   la Fase 1 no se puede juzgar.

**Criterio de parada:** si el percentil 95 del ping supera los ~150 ms o hay
pérdida de paquetes apreciable, el problema es la red y no se arregla
comprando un ESP32. Se resuelve eso primero.

## Fase 1 · El nodo mudo

El nodo solo escucha. Captura audio y lo manda al PC; el PC hace todo lo
demás y responde por sus propios altavoces, como hoy.

Parece poca cosa y es la fase importante: valida el transporte, la latencia
real y la calidad del micrófono **sin** meter todavía un altavoz al lado del
micro, que es lo que trae el eco de vuelta.

**Qué se mide:** FC y TIE desde el nodo, contra la línea base de la Fase 0.

**Criterio de parada:** si FC es peor que con el micrófono del PC, se para y
se arregla antes de seguir. Añadir la boca encima de un oído malo solo
esconde el problema.

## Fase 2 · La boca

La voz de KALIX sale por el altavoz del nodo. Aquí el bucle se cierra dentro
de una misma caja, con micro y altavoz a centímetros: es el momento de
riesgo del proyecto entero.

Lo que lo hace sobrevivible es que el ReSpeaker Lite lleva un **XMOS XU316**,
que hace cancelación acústica de eco por hardware, con señal de referencia
del altavoz — justo lo que tu heurística de software nunca pudo tener.

**Qué se mide:** FC otra vez, y con el sintetizador a volumen máximo, igual
que en [PLAN_ANTIECO.md](PLAN_ANTIECO.md).

**Criterio de parada:** si FC sube por encima de 0, el fusible avisa (B2) y
la fase se revierte a medio dúplex —micro mudo mientras habla— antes de
seguir adelante.

## Fase 3 · La palabra propia

microWakeWord con **"Kalix"** corriendo en el propio chip. El micro no manda
nada al PC hasta oírla.

Esto cierra el hueco que [wake_word.py](wake_word.py) dejó documentado: hoy
la palabra de activación es `hey_jarvis` porque ninguno de los seis modelos
de openWakeWord dice Kalix, y entrenar uno era "cosa de un rato largo". En
ESP32-S3 el entrenador web devuelve el `.tflite` en minutos.

**Qué se mide:** falsos positivos por hora (con la casa hablando de lo suyo)
y falsos negativos sobre 50 intentos a distancia normal.

Superada esta fase, la médula deja de ser hipotética: un nodo que solo manda
audio cuando oye su nombre es un nodo que una Raspberry Pi puede atender sin
despeinarse.

## Fase 4 · Expresión

Un anillo de 12 LED WS2812 como estado: escuchando, pensando, hablando,
error. Barato, sin riesgo y reutiliza [kalix_paletas.py](kalix_paletas.py) —
la misma paleta que pinta la interfaz pinta el cuerpo.

---

## La compra

| Pieza | USD |
|---|---|
| Seeed XIAO ESP32-S3 (sin Sense) | 7,50 |
| ReSpeaker Lite — variante **I2S** (XMOS XU316) | ~20 |
| Altavoz 3 W 4 Ω | 3 |
| Anillo WS2812 de 12 LED | 5 |
| Fuente USB-C 5 V 2 A | 8 |
| Cables, protoboard, tornillería | 10 |
| **Total** | **~54** |

Verifica el precio del ReSpeaker Lite antes de comprar, y **asegúrate de
coger la variante I2S y no la USB**: la USB va directa al PC y no se acopla
al XIAO. Seeed diseñó la I2S para ir con esta placa exacta, lo que ahorra el
rompecabezas de pines.

Sobra presupuesto dentro de la franja. Dos usos sensatos del margen:

- **Un segundo XIAO ESP32-S3 (7,50).** Un nodo que no arranca a las once de
  la noche, sin placa de repuesto, es un fin de semana perdido.
- **La placa Sense (6,50)**, que añade la cámara OV2640. No se usa en
  ninguna fase de este plan; solo evita un segundo envío si más adelante
  quieres ojos.

Lo que **no** se compra todavía: servos, cámara, panel solar, Raspberry Pi.
Cada uno entra cuando su fase lo pida.

### Lo que ya tienes, y para qué

| Pieza | Rol |
|---|---|
| ESP-WROOM-32 | Reservado para el **Nodo Cuarto**: sensores, relés, IR. No sirve para este nodo — sin PSRAM ni instrucciones vectoriales, microWakeWord no corre |
| Raspberry Pi Pico | El **cerebelo**, cuando lleguen los servos. Su PIO genera PWM sin el jitter que el stack de WiFi del ESP32 mete inevitablemente |
| Arduino Uno / Nano | I/O analógica lenta si hiciera falta. **No comprar más** |

---

## Qué hay que escribir

- **`kalix_cuerpo.py`** — servidor WebSocket, registro de nodos y el
  protocolo. Nuevo, aislado, sin dependencias de Qt.
- **[voice_engine.py](voice_engine.py)** — `listen()` está casado con
  `sr.Microphone`. Necesita una abstracción de fuente para que el audio
  pueda llegar por socket. Es el cambio de fondo de la Fase 1.
- **`speak_blocking()`** — hoy reproduce con pygame en local. Necesita una
  ruta de salida hacia el nodo, sin perder `posicion_ms()` (contrato B6).
- **[config_manager.py](config_manager.py) + [kalix_settings.py](kalix_settings.py)**
  — sección «Cuerpo»: IP, puerto, estado del nodo, y el interruptor que
  devuelve la entrada al micrófono del PC (contrato B1).

Lo que **no** hay que escribir todavía: nada de servos, nada de intenciones
de movimiento, nada de MQTT. El registro de [kalix_intenciones.py](kalix_intenciones.py)
es donde entrarán, y entrarán como filas de datos, pero no antes de que haya
algo que mover.

## Riesgos, dichos en voz alta

- **El refactor GUI/núcleo es el proyecto real.** [kalix_neural.py](kalix_neural.py)
  son 154 KB entrelazados con señales de Qt. El ESP32 es un fin de semana;
  desacoplar el núcleo, no. Este plan lo evita mientras puede — por eso el
  PC sigue siendo el cerebro hasta la médula.
- **Los servos y los micrófonos se odian.** Cuando lleguen: mover solo
  mientras habla o después, nunca mientras escucha.
- **El WiFi del ESP32 interrumpe cuando quiere.** Se ve como temblor en los
  servos y se oye como chasquidos en el audio. De ahí la regla: el que lleva
  radio no genera PWM crítico.
- **Nada de 220 V improvisado.** Cuando toque domótica: módulos
  certificados tipo Shelly, o un electricista.

## Lo que se archiva, y por qué no se borra

**Médula (Raspberry Pi 5).** Es lo único que cumple el requisito de apagar
el PC, así que no es opcional a largo plazo — está condicionada, no
descartada. Entra cuando la Fase 3 demuestre que el nodo solo habla al oír
su nombre.

**Servos, cámara, movilidad, solar.** Todo el catálogo explorado sigue en
pie: mmWave LD2410, térmica MLX90640, ojos en pantallas redondas GC9A01,
IR blaster, Zigbee2MQTT, base con LiDAR, brazo SO-101. Ninguno entra hasta
que el nodo oiga y hable bien, porque un cuerpo que se mueve y no entiende
es un juguete.

Sobre el solar, la regla corta que salió de la aritmética: **gana en los
nodos que duermen y pierde en los que escuchan.** Un sensor en deep sleep
vive de una 18650 y un panel de 1 W indefinidamente. Un nodo que escucha
siempre necesita 6–10 W de panel al aire libre, y la médula ~55 W y 400 Wh
de batería — eso ya es una instalación, no un accesorio.
