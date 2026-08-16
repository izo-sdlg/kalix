# Cómo probar KALIX, paso a paso

Todos los comandos se ejecutan desde `C:\Users\USUARio\Documents\kalix` con
la terminal donde ya tienes el `(venv)` delante.

## ⚠️ Antes de nada: cierra KALIX

**Las pruebas con la herramienta (A, B y C) se hacen con KALIX CERRADO.**

No es por el micrófono: es porque KALIX **también te está escuchando**. Si lo
dejas abierto y la herramienta te pide que digas «apágate», KALIX lo oye y
**se apaga de verdad** en mitad de la medición. Con «cancelar», «para» o
«abre spotify» pasa lo mismo: los ejecuta.

Cerrar la ventana **no basta**: KALIX pasa a Modo Fantasma y sigue
escuchando. Para cerrarlo del todo, cualquiera de estas dos:

- **Ctrl + Shift + Q dos veces seguidas** (menos de 2 segundos entre ellas).
- En la **bandeja de Windows** (abajo a la derecha, quizá escondido tras la
  flecha `^`), **clic derecho** en el icono de KALIX → **«Apagar KALIX»**.

Para comprobar que no queda ninguno vivo, en la misma terminal:

```bash
tasklist | findstr /i python
```

Las pruebas del bloque **D** son al revés: esas sí necesitan KALIX abierto,
porque se trata de hablarle.

---

## Prueba A — El umbral del micrófono

**Qué se investiga.** Tu última medición imprimió `Umbral: 168`. El código
marca 300 como mínimo sano: por debajo, la grabación se dispara con el ruido
de la habitación y puede empezar **antes** de que hables, cortando el
principio de la palabra. Tus 4 fallos salieron todos en la vuelta 2 mientras
las vueltas 1 y 3 fueron 8/8, y eso encaja con un problema de captura, no de
decodificador.

### A1 · Medir sin cambiar nada (2 minutos)

```bash
venv\Scripts\python.exe herramientas/comparar_stt.py --ordenes --umbral 500
```

`--umbral 500` fuerza ese valor **solo para esta medición**: no escribe nada
en tu `kalix_config.json`, así que si no mejora no has cambiado nada.

Con KALIX cerrado (ver el aviso de arriba). Apunta el total y compáralo con
tu 20/24 anterior.

### A2 · Si mejora, dejarlo puesto

Dos formas. **La de la interfaz:**

1. Abre KALIX.
2. En la ventana principal, columna de **iconos de la izquierda**. Son
   cuatro. El **tercero** es el del Panel de Control — pasa el ratón por
   encima y el globo dice *«Apariencia y Panel de Control»*. Haz clic.
3. Se abre una ventana con una lista **SECCIONES** a la izquierda:
   Apariencia · IA y claves · **Voz** · Sistema · Rutas y servicios.
   Pincha en **Voz**.
4. Baja hasta la tarjeta **«Por dónde te escucha»**. Tiene tres filas:
   *Micrófono*, **«Umbral de escucha»** y *Palabra clave*.
5. En la fila **«Umbral de escucha»** hay una casilla numérica (ahora pone
   **«Automático»**, que es el 0) y a su derecha un botón **«Medir»**.
6. Pulsa **«Medir»**, quédate callado dos segundos. KALIX mide tu habitación,
   te escribe debajo lo que midió y **rellena solo la casilla** con el valor
   que propone (lo medido × 1,2, con un mínimo de 300).
7. Pulsa **«Guardar y aplicar»**, abajo del todo.

> **Importante:** el botón «Medir» solo *propone* el número en la casilla. Si
> cierras con «Cancelar» no se guarda nada. Y no hace falta reiniciar KALIX:
> «Guardar y aplicar» lo aplica en caliente.

**La del archivo,** si prefieres:

Con KALIX **cerrado** (si está abierto, al guardar el panel te lo pisa),
edita `kalix_config.json` y cambia:

```json
"Voice": {
    "energy_threshold": 0,      ←  pon aquí el número, p.ej. 500
```

### A3 · Confirmar que quedó puesto

```bash
venv\Scripts\python.exe herramientas/comparar_stt.py --ordenes
```

Sin `--umbral`. En la cabecera tiene que decir:

```
Umbral:    500  (de tu kalix_config.json)
```

Si dice *«automático»*, no se guardó: repite el A2.

### Cómo saber si acertaste

| Síntoma | Qué significa | Qué hacer |
|---|---|---|
| KALIX responde solo, sin que hables | umbral **bajo** | súbelo 200 |
| Tienes que gritar, o te ignora | umbral **alto** | bájalo 200 |
| La herramienta dice «(no oí nada, salto)» a menudo | umbral **alto** | bájalo 200 |
| Fallos agrupados en una vuelta y no repartidos | captura, no decodificador | sigue subiendo |

---

## Prueba B — La segunda pasada del reconocedor

**Qué se investiga.** Si la relectura con vocabulario rescata tus fallos
(`Ganza la` → `cancelar`, `Con fin, hermano` → `confirmar`, `Calla a ti` →
`cállate`).

### B1 · Verla actuar

```bash
venv\Scripts\python.exe herramientas/comparar_stt.py --ordenes --repeticiones 5
```

Cinco vueltas en vez de tres: con 8 fallos de 24 la muestra era corta para
distinguir señal de casualidad.

**Lo que tienes que buscar en pantalla.** Cuando la segunda pasada entre,
verás una línea así justo antes del resultado:

```
[VOZ] 🔁 'Ganza la' no se entendía; releído con el vocabulario: 'cancelar'
```

Esa línea es la prueba de que funcionó. Si el turno acaba en `ok` **sin** esa
línea, es que la primera lectura ya acertó.

### B2 · Qué esperar

- El total debería subir respecto a tu 20/24.
- Los turnos rescatados tardan ~el doble (dos lecturas, ~1,9 s en vez de
  ~0,9 s). Eso es normal y solo pasa cuando la primera falló.
- Si ves la línea `🔁` y aun así marca `NO`, apúntamelo: significa que ni
  con el vocabulario delante lo saca, y eso ya es cambiar de motor.

---

## Prueba C — Whisper `medium`, si A y B no bastan

```bash
venv\Scripts\python.exe herramientas/comparar_stt.py --ordenes --modelo medium
```

La primera vez **descarga el modelo** (~1,5 GB) y tarda. No toca tu
configuración: `--modelo` es solo para esa medición.

Mira las dos cosas: el total **y la latencia media**. `small` te da ~950 ms;
si `medium` se va a 2.500 ms, el acierto extra puede no compensar en un
asistente por voz.

Para dejarlo puesto: Panel de Control → **Voz** → tarjeta **«Cómo convierte
tu voz en texto»** → desplegable de la fila **«Modelo»** → elige `medium` →
**«Guardar y aplicar»**.

(En esa misma tarjeta, la fila **«Precisión»** debe seguir en **int8 (CPU)**:
float16 solo tiene sentido con tarjeta gráfica.)

---

## Prueba D — Las cosas que solo se pueden probar hablándole

Estas no tienen herramienta: hay que abrir KALIX y usarlo.

### D1 · Interrupción (ya la diste por buena, repítela tras estos cambios)

1. Abre KALIX y espera a que la consola diga *Escucha Full-Duplex ACTIVADA*.
2. Dile: **«explícame la Revolución Francesa»**.
3. Cuando lleve unos segundos hablando, dile: **«abre Spotify»**.

Correcto: se calla **en el acto** y abre Spotify. En la consola no debe
quedar nada suyo sonando después.

### D2 · La puerta del «pensando»

1. Dile: **«dime quién fue Nikola Tesla»**.
2. Mientras la consola dice *Procesando con IA*, di cualquier cosa:
   **«hola»**.

Correcto: en la consola aparece

```
>>> [PENSANDO] 🔇 Ignoré «hola»: estoy esperando a la IA.
```

y KALIX **no** contesta a «hola» después.

3. Repite el punto 1 y esta vez di **«cancelar»** mientras piensa. Debe salir
   *«Descarté lo que la IA estaba preparando»* y no decir nada de Tesla.

### D3 · Freno de emergencia

Al arrancar, la consola te dice si el atajo se montó:

```
> 🛑 Freno de emergencia en ctrl+shift+q. Púlsalo dos veces seguidas para apagar KALIX.
```

Si en su lugar ves *«No pude activar el freno»*, dímelo con el motivo que
aparece entre paréntesis.

Para probarlo **con seguridad**, sin una macro que te robe el ratón:

1. Dile **«explícame la Revolución Francesa»** (respuesta larga).
2. Mientras habla, pulsa **ctrl + shift + q** una vez.

Correcto: se calla y aparece el widget *«Freno de emergencia»*. KALIX **sigue
vivo**: vuelve a hablarle y responde.

3. Pulsa **ctrl + shift + q dos veces seguidas** (menos de 2 segundos). Ahora
   sí se cierra del todo.

### D4 · Lo que arreglé y no has probado

| Dilo | Antes hacía | Debe hacer |
|---|---|---|
| «abre la calculadora» | *no encontré «calcudora»* | abrirla |
| «cierra el excel» | buscaba «exc» | cerrarlo |
| «apagate» (sin tilde) | intentaba apagar un aparato IoT | apagarse |
| «¿cómo se dice apágate en inglés?» | **se apagaba** | contestarte |
| «detén el piloto» | no la reconocía | detener el piloto |
| «qué tengo pendiente» | no la reconocía | leer tu agenda |

---

## Qué apuntar para pasármelo

De las pruebas A, B y C basta con **pegar la tabla final** que imprime la
herramienta (la que empieza en `====` y trae `orden / acierto / qué oyó`),
con la cabecera del micrófono y el umbral incluida.

De la prueba D, dime cuál falló y qué salió en la consola en su lugar.
