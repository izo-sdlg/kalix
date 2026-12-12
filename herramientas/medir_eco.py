"""
Mide cuánto se oye KALIX a sí mismo, y cuánto cuesta interrumpirlo.

    # ¿Cuántas veces se oye a sí mismo? (no hables durante la prueba)
    venv\\Scripts\\python.exe herramientas/medir_eco.py --falsos

    # ¿Se le puede cortar? ¿Y se entiende lo que le dices encima?
    venv\\Scripts\\python.exe herramientas/medir_eco.py --interrupcion

    # Las dos, con etiqueta para poder comparar condiciones
    venv\\Scripts\\python.exe herramientas/medir_eco.py --todo --etiqueta auriculares
    venv\\Scripts\\python.exe herramientas/medir_eco.py --todo --etiqueta altavoces-alto

Por qué existe
--------------
El bucle -KALIX se oye, se contesta, y vuelta a empezar- se ha estado
arreglando a ojo, subiendo y bajando umbrales. Y no se puede: el mismo
número que impide el eco impide interrumpirlo. Sin medir las DOS cosas a
la vez, cada arreglo de una rompe la otra en silencio.

Ver PLAN_ANTIECO.md. Esta herramienta es la Fase 0 de ese plan: sin sus
números no se puede decidir si hacen falta las fases caras.

Qué mide
--------
    FC   falsos comandos. KALIX habla solo, nadie más habla en la
         habitación, y se cuenta cuántas capturas SOBREVIVEN al filtro
         anti-eco. Cada una es el primer eslabón de un bucle.

    TIE  tasa de interrupción efectiva. De N intentos de cortarlo
         hablando encima, cuántos cortan. Se cuentan por separado las
         frases de corte ("para") y las órdenes normales ("abre
         spotify"): van por caminos distintos del código -las primeras
         están exentas del filtro anti-eco a propósito- y una puede
         funcionar mientras la otra está rota.

    TBI  transcripción en barge-in. De esos intentos, cuántos se
         transcriben BIEN. Es el número olvidado: cuando interrumpes,
         Whisper recibe tu voz mezclada con la de KALIX, así que el corte
         puede funcionar y la orden salir mal igualmente.

Un arreglo solo vale si baja FC SIN bajar TIE ni TBI.

Cómo no falsear la medida
-------------------------
Se usa un VoiceEngine de verdad, con sus altavoces y su micrófono, y se
le llama a `listen()` y a `speak_blocking()` tal cual: los mismos métodos
que usa el hilo de kalix_neural. Nada de una copia de la lógica aquí
dentro, que es como `comparar_stt.py` se quedó una vez midiendo con
`beam_size=1` mientras KALIX ya usaba 5.

Por lo mismo, el bucle de escucha replica el de `NeuralThread.run()`,
calibración de arranque incluida -aunque esa calibración tenga hoy un
problema; ver EL UMBRAL EFECTIVO más abajo-.

Para que dos mediciones se puedan comparar, entre una y otra NO se toca:
el volumen de Windows, la posición del micrófono ni la del portátil. Lo
único que cambia es lo que diga --etiqueta.

EL UMBRAL EFECTIVO
------------------
`Voice.energy_threshold` del Panel de Control se aplica al construir el
motor... y `adjust_for_ambient_noise()` lo vuelve a pisar en el arranque:
esa función escribe `energy_threshold` sin mirar si el ajuste dinámico
está apagado. KALIX hace exactamente eso en `run()`, así que aquí se hace
igual -medir otra cosa sería mentir- pero el número que sale de verdad se
imprime siempre. Si no se parece al que pusiste a mano, no es cosa de
esta herramienta.
"""
import argparse
import random
import sys
import threading
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "herramientas"))

# De la otra herramienta, que ya tiene sus tests:
#   igual_para_kalix     sabe que las tildes no cuentan como fallo, porque
#                        KALIX empareja sin ellas
#   esqueleto_del_nucleo la tabla de intenciones sin arrancar KALIX entero
from comparar_stt import esqueleto_del_nucleo, igual_para_kalix  # noqa: E402
from config_manager import ConfigManager  # noqa: E402
from voice_engine import VoiceEngine  # noqa: E402


#: Respuestas largas, como las que devuelve la IA. Largas a propósito: el
#: bucle no aparece con "son las cinco", aparece con las respuestas de
#: veinte segundos, que es cuando el micrófono tiene tiempo de capturar,
#: transcribir y encolar mientras KALIX sigue hablando.
#:
#: Las dos últimas llevan dentro palabras que TAMBIÉN son órdenes ("abre",
#: "spotify", "para", "cancela"). Es el caso peor y el que hay que medir:
#: si el eco de esas se cuela, KALIX se ordena cosas a sí mismo.
FRASES_LARGAS = [
    "Nikola Tesla fue un ingeniero e inventor serbio-estadounidense "
    "conocido sobre todo por sus contribuciones al diseño del sistema "
    "moderno de electricidad de corriente alterna, además de por sus "
    "trabajos en campos magnéticos y transmisión inalámbrica de energía.",

    "La fotosíntesis es el proceso por el que las plantas convierten la "
    "luz del sol en energía química. Ocurre en los cloroplastos, y de "
    "ella dependen prácticamente todas las cadenas alimentarias del "
    "planeta, incluida la nuestra.",

    "Para hacer una tortilla de patatas necesitas patatas, huevos, "
    "cebolla si te gusta, aceite y sal. Se pelan y cortan las patatas en "
    "láminas finas, se fríen a fuego suave hasta que estén tiernas, y "
    "luego se mezclan con el huevo batido antes de cuajarla.",

    "El teorema de Pitágoras dice que en un triángulo rectángulo, el "
    "cuadrado de la hipotenusa es igual a la suma de los cuadrados de "
    "los catetos. Se usa constantemente en construcción, navegación y "
    "gráficos por ordenador.",

    "Puedo abrir Spotify si quieres, o poner música en YouTube. También "
    "puedo parar lo que esté sonando, cancelar una descarga o buscarte "
    "algo en el navegador. Dime qué prefieres y lo hago.",

    "Si en algún momento quieres que pare, basta con que me digas para, "
    "o cállate, o cancela. No hace falta esperar a que termine de hablar: "
    "te escucho mientras hablo y me callo en cuanto me lo pidas.",
]

#: Para el modo interrupción hace falta una sola frase, larga de verdad,
#: que dé tiempo a pedir el corte y a que el usuario reaccione.
FRASE_PARA_CORTAR = (
    "Voy a explicarte cómo funciona el sistema solar. El Sol concentra "
    "más del noventa y nueve por ciento de la masa de todo el sistema, y "
    "a su alrededor giran ocho planetas en órbitas elípticas. Los cuatro "
    "interiores son rocosos: Mercurio, Venus, la Tierra y Marte. Los "
    "cuatro exteriores son gigantes gaseosos y helados: Júpiter, "
    "Saturno, Urano y Neptuno. Entre Marte y Júpiter hay un cinturón de "
    "asteroides, y mucho más allá de Neptuno está el cinturón de Kuiper, "
    "donde vive Plutón junto a otros cuerpos parecidos."
)

#: Con qué se intenta cortar. Alternan a propósito los dos caminos:
#:
#:   corte    está en FRASES_DE_CORTE, exenta del filtro anti-eco
#:   orden    una orden cualquiera, sí pasa por el filtro
#:
#: Son código distinto (C1 y C2 del contrato de PLAN_ANTIECO.md) y hay
#: que poder ver cuál de los dos se rompe.
INTENTOS_DE_CORTE = [
    ("orden", "abre spotify"),
    ("corte", "para"),
    ("orden", "qué hora es"),
    ("corte", "cállate"),
    ("orden", "abre el navegador"),
    ("corte", "cancela"),
]

#: Cuánto se sigue escuchando tras cada frase. Cubre la ventana de gracia
#: (que llega hasta 8 s) más un margen: el eco que se cuela DESPUÉS de
#: callarse cuenta igual, y es el que el filtro tiene más difícil.
SEGUNDOS_DE_COLA = 9.0

#: Cuánto habla antes de pedirte que le cortes. Suficiente para que el
#: audio esté sonando de verdad -no generándose- cuando interrumpes.
SEGUNDOS_ANTES_DE_CORTAR = 3.0

#: Techo de una ronda de interrupción, por si no cortas.
SEGUNDOS_MAXIMOS_POR_RONDA = 45.0

#: Lo que `kalix_neural.encolar()` descarta por corto (ver su primera
#: línea). Se replica para poder decir cuántas capturas llegarían de
#: verdad a la cola, que es lo que arranca un bucle. Si allí cambia,
#: aquí también: el test lo vigila.
MINIMO_PARA_ENCOLAR = 2


def _que_haria_kalix(esqueleto, texto):
    """
    Qué dispara esta frase, o None si KALIX no la entiende.

    Se pregunta en el mismo orden que `_reconoce_orden()`, y el apagado va
    SEPARADO del corte a propósito: si pides "para" y se oye "apágate",
    las dos son "una orden que KALIX entiende" pero una calla y la otra
    cierra el programa. Meterlas en el mismo saco daría por bueno el peor
    fallo posible.
    """
    limpio = (texto or "").lower().strip()
    if not limpio:
        return None
    if esqueleto._es_apagado_de_emergencia(limpio):
        return "apagar"
    intencion = esqueleto.registro.resolver(limpio, origen="voz")
    if intencion is not None:
        # Solo las de modo exacto son "la frase ES la orden", y solo esas
        # se pueden dar por equivalentes por su id. Las demás llevan un
        # argumento dentro: "abre spotify" y "abre esposito" resuelven a
        # la MISMA intención y abren cosas distintas. Ahí no hay atajo,
        # vale la comparación literal.
        return intencion.id if intencion.modo == "exacto" else None
    # Lo único que le queda a _reconoce_orden() por reconocer son las
    # frases de cancelación.
    if esqueleto._reconoce_orden(limpio):
        return "cortar"
    return None


def juez_de_aciertos(esqueleto):
    """
    Devuelve la función que decide si una transcripción ACERTÓ.

    Y acertar no es transcribir letra por letra. La primera medición con
    auriculares contó "cancela" -> 'cancelar' como fallo, y no lo es: las
    dos hacen exactamente lo mismo. Es el mismo error que ya documentaba
    `comparar_stt.py` con las tildes, y lleva al mismo sitio -a arreglar
    lo que no está roto- porque la métrica que decide, como dice
    PLAN_TRANSCRIPCION.md, no es "¿la transcripción es exacta?" sino
    "¿dispara la orden correcta en KALIX?".

    Sin la tabla de intenciones se cae a la comparación literal, que es
    más severa: el número saldrá más bajo que la realidad, nunca más
    alto.
    """
    if esqueleto is None:
        return igual_para_kalix

    def acierta(oido, pedido):
        if igual_para_kalix(oido, pedido):
            return True
        haria = _que_haria_kalix(esqueleto, oido)
        return haria is not None and haria == _que_haria_kalix(esqueleto,
                                                               pedido)

    return acierta


class Captura:
    """Algo que el micrófono dio por bueno, con la hora en que llegó."""

    def __init__(self, texto):
        self.t = time.time()
        self.texto = texto

    @property
    def llegaria_a_la_cola(self):
        return len(self.texto.strip()) > MINIMO_PARA_ENCOLAR


class Escucha:
    """
    El bucle de escucha de KALIX, tal cual.

    Es una copia de `NeuralThread.run()` sin la parte de ejecutar: llama
    al mismo `listen(continuous=True)` y apunta lo que devuelve. Todo lo
    que aparezca aquí es, por definición, algo que KALIX habría metido en
    la cola.
    """

    def __init__(self, voz):
        self.voz = voz
        self.capturas = []
        #: (t_entrada, t_salida, texto) de CADA llamada a listen(), traiga
        #: texto o no. Es lo que permite ver si el micrófono estaba ocupado
        #: cuando el usuario habló: mientras listen() no vuelve, KALIX está
        #: sordo, y esa sordera es el sospechoso de que la segunda
        #: interrupción tarde tres veces más. Ver --traza.
        self.llamadas = []
        self._candado = threading.Lock()
        self._vivo = False
        self._hilo = None

    def arrancar(self):
        self._vivo = True
        self._hilo = threading.Thread(target=self._bucle, daemon=True)
        self._hilo.start()

    def _bucle(self):
        while self._vivo:
            entrada = time.time()
            try:
                texto = self.voz.listen(continuous=True)
            except Exception as e:
                print(f"\n  [escucha] el micrófono falló: {e}")
                time.sleep(1)
                continue
            with self._candado:
                self.llamadas.append((entrada, time.time(), texto or ""))
                if texto and texto.strip():
                    self.capturas.append(Captura(texto))

    def cuando_empezo_a_oir(self, t_salida):
        """
        A qué hora arrancó la llamada a listen() que devolvió lo de
        `t_salida`, o None si no se encuentra.

        Sirve para partir la latencia en dos, que es lo que hace legible el
        número: cuánto tardó en OÍRTE (tu voz por encima del umbral) y
        cuánto en ENTENDERTE (grabar la frase + transcribirla). Son dos
        problemas distintos con dos arreglos distintos, y sumados no dicen
        nada.
        """
        with self._candado:
            for entrada, salida, _ in self.llamadas:
                if abs(salida - t_salida) < 0.05:
                    return entrada
        return None

    def ocupada_en(self, momento):
        """
        ¿Estaba el micrófono metido en una llamada a listen() en ese
        instante? Devuelve desde cuándo, o None si estaba libre.

        Es la pregunta que separa las dos explicaciones de la sordera: si
        cuando se pidió el corte ya había una llamada en marcha, el usuario
        estuvo hablándole a un micrófono que no podía atenderle.
        """
        with self._candado:
            for entrada, salida, _ in self.llamadas:
                if entrada <= momento <= salida:
                    return momento - entrada
        return None

    def detener(self):
        self._vivo = False
        if self._hilo is not None:
            # listen() vuelve sola en ~1 s cuando no oye nada (timeout=1),
            # pero si estaba capturando una frase puede tardar lo que dure.
            self._hilo.join(timeout=15)

    def entre(self, desde, hasta):
        with self._candado:
            return [c for c in self.capturas if desde <= c.t <= hasta]

    def todas(self):
        with self._candado:
            return list(self.capturas)


def motor_real(args):
    """
    Un VoiceEngine completo -altavoces incluidos-, montado como lo monta
    KALIX y calibrado como lo calibra KALIX.

    Aquí NO vale el motor hueco de `comparar_stt.py`: lo que se mide es
    justamente lo que pasa cuando suenan los altavoces.
    """
    config = ConfigManager()
    voz = VoiceEngine(config)

    if not voz.habilitada:
        print("La voz está DESACTIVADA (System.voice_enabled = false).")
        print("Sin voz no hay eco que medir. Enciéndela en el Panel de")
        print("Control y repite.")
        return None, None, None

    # La tabla de intenciones sirve para dos cosas distintas, y las dos
    # hacen falta para que el número describa a KALIX:
    #
    #   la SEGUNDA PASADA  en KALIX la cablea NeuralThread al arrancar; un
    #                      VoiceEngine suelto se queda sin ella y
    #                      transcribe una sola vez
    #   el JUEZ            para decidir si "cancelar" vale como "cancela"
    esqueleto = esqueleto_del_nucleo()
    if esqueleto is not None:
        voz.comprobar_orden = esqueleto._reconoce_orden
        voz.hotwords_ordenes = esqueleto._vocabulario_de_ordenes()

    if args.volumen is not None:
        voz.tts_volume = args.volumen
    if args.multiplicador is not None:
        # En la instancia, no en la clase: así no se contamina ningún otro
        # motor que se construya en el mismo proceso.
        voz.UMBRAL_MULTIPLICADOR_HABLANDO = args.multiplicador
    if args.umbral is not None:
        # Se fija como si viniera del Panel -umbral_manual incluido- para
        # que el motor lo trate igual que trataría el del usuario.
        voz.umbral_manual = args.umbral
        voz.recognizer.energy_threshold = args.umbral
        voz.recognizer.dynamic_energy_threshold = False

    # El mismo método que llama NeuralThread.run(): calibra o no según lo
    # que el usuario tenga puesto, y aplica el suelo del modo automático.
    # Replicarlo a mano aquí sería volver a medir una cosa distinta de la
    # que KALIX hace.
    if voz.umbral_manual <= 0:
        print("Calibrando el ruido de fondo, no digas nada...")
    calibrado, medido, efectivo = voz.calibrar_entorno(segundos=1)
    if calibrado and medido is not None and efectivo > medido:
        print(f"  El ruido de tu sala da {medido:.0f}; el suelo del modo "
              f"automático lo sube a {efectivo:.0f}.")

    if getattr(args, "precargar", False):
        # Saca la carga de Whisper del hilo de escucha para poder separar
        # los dos mecanismos de la sordera tras interrumpir. Ver --precargar.
        print("Precargando Whisper (fuera del hilo de escucha)...")
        voz._cargar_whisper()

    return voz, config, juez_de_aciertos(esqueleto)


def _origen_del_umbral(args, config, efectivo):
    """De dónde sale el número con el que está escuchando de verdad."""
    if args.umbral is not None:
        return "forzado con --umbral"
    pedido = int(config.get("Voice", "energy_threshold") or 0)
    if pedido > 0 and abs(efectivo - pedido) > 1:
        # Ver EL UMBRAL EFECTIVO en la cabecera del módulo. No es cosa de
        # esta herramienta: le pasa igual a KALIX en cada arranque.
        return f"pediste {pedido} en el Panel, lo pisó la calibración"
    if pedido > 0:
        return "del Panel de Control"
    return "automático"


def cabecera(args, voz, config):
    """
    Las condiciones de la medida. Se imprime al empezar y al terminar: un
    resultado pegado en el plan sin sus condiciones no vale para comparar
    nada.
    """
    indice = int(config.get("Voice", "mic_index", -1))
    efectivo = voz.recognizer.energy_threshold
    microfono = ("predeterminado de Windows" if indice < 0 else f"#{indice}")
    if getattr(voz, "palabra_clave_activa", False):
        puerta = (f"ACTIVA ({config.get('Voice', 'palabra_clave_modelo')}): "
                  f"cambia el resultado por completo")
    else:
        puerta = "inactiva"

    if voz.comprobar_orden is None:
        segunda = "NO — TBI saldrá más bajo que lo que KALIX hace"
    else:
        segunda = f"activa ({len(voz.hotwords_ordenes.split())} palabras)"

    return "\n".join([
        f"etiqueta:      {args.etiqueta or '(sin etiqueta)'}",
        f"micrófono:     {microfono}",
        f"umbral:        {efectivo:.0f}  ({_origen_del_umbral(args, config, efectivo)})",
        f"voz:           {voz.voz_neuronal}  "
        f"vol {voz.tts_volume:+d}  vel {voz.tts_rate:+d}",
        f"motor STT:     {voz.motor_stt} {voz.whisper_modelo} "
        f"({voz.whisper_computo})",
        f"segunda pasada: {segunda}",
        f"palabra clave: {puerta}",
        f"puerta al hablar: umbral x{voz.UMBRAL_MULTIPLICADOR_HABLANDO} = "
        f"{efectivo * voz.UMBRAL_MULTIPLICADOR_HABLANDO:.0f} "
        f"(lo que tu voz tiene que cruzar para interrumpirle)",
    ])


def avisos_previos(voz):
    """Lo que invalidaría la medición antes de gastar tres minutos."""
    if voz.recognizer.energy_threshold < VoiceEngine.UMBRAL_SOSPECHOSO:
        print()
        print(f"  AVISO: el umbral efectivo está por debajo de "
              f"{VoiceEngine.UMBRAL_SOSPECHOSO}. Con un umbral así la")
        print("  grabación se dispara con el ruido de la habitación, y vas a")
        print("  contar como eco cosas que son ruido. Prueba con")
        print(f"  --umbral {max(int(voz.recognizer.energy_threshold * 1.5), 400)}")
        print()


# ======================================================================
# FC — FALSOS COMANDOS
# ======================================================================
def modo_falsos(args, voz, escucha, esperar_inicio=True):
    frases = FRASES_LARGAS[:args.frases]

    print("=" * 68)
    print("FC — FALSOS COMANDOS")
    print("=" * 68)
    print(f"KALIX va a decir {len(frases)} respuestas largas.")
    print()
    print("  NO HABLES. No tosas, no muevas la silla. Todo lo que capte el")
    print("  micrófono en los próximos minutos será, por definición, KALIX")
    print("  oyéndose a sí mismo.")
    print()
    if esperar_inicio:
        input("  Enter cuando estés listo (y luego, silencio)... ")
    print()

    tramos = []
    try:
        for numero, frase in enumerate(frases, 1):
            if getattr(args, "cancelado", False):
                break
            print(f"  [{numero}/{len(frases)}] hablando "
                  f"({len(frase)} caracteres)...", end=" ", flush=True)

            # El contador de cortes es la señal exacta de que alguien
            # mandó callar. Aquí no hay nadie más, así que si sube es que
            # KALIX se ha interrumpido A SÍ MISMO: su propio eco entró
            # por listen() y disparó stop_audio(). Es el agujero A4 del
            # plan, y se puede contar sin adivinar nada.
            cortes_antes = voz._corte_id

            t_inicio = time.time()
            voz.speak_blocking(frase)
            t_fin_habla = time.time()
            se_corto_solo = voz._corte_id > cortes_antes

            # La cola: el eco que se cuela DESPUÉS de callarse, dentro de
            # la ventana de gracia, cuenta igual.
            time.sleep(SEGUNDOS_DE_COLA)
            t_fin = time.time()

            durante = escucha.entre(t_inicio, t_fin_habla)
            despues = escucha.entre(t_fin_habla, t_fin)
            tramos.append({
                "frase": frase,
                "segundos": t_fin_habla - t_inicio,
                "durante": durante,
                "despues": despues,
                "se_corto_solo": se_corto_solo,
            })

            total = len(durante) + len(despues)
            estado = "limpio" if total == 0 else f"{total} CAPTURA(S)"
            if se_corto_solo:
                estado += "  ¡y se cortó a sí mismo!"
            print(estado)
    except KeyboardInterrupt:
        print("\n  (cortado)\n")

    return tramos


def resumen_falsos(tramos):
    if not tramos:
        print("No se midió nada.")
        return None

    segundos = sum(t["segundos"] for t in tramos)
    durante = [c for t in tramos for c in t["durante"]]
    despues = [c for t in tramos for c in t["despues"]]
    todas = durante + despues
    a_la_cola = [c for c in todas if c.llegaria_a_la_cola]

    autocortes = sum(1 for t in tramos if t["se_corto_solo"])

    print()
    print("-" * 68)
    print(f"Habló durante:             {segundos:.0f} s en {len(tramos)} frases")
    print(f"Capturas mientras hablaba: {len(durante)}")
    print(f"Capturas tras callarse:    {len(despues)}  (ventana de gracia)")
    print(f"TOTAL:                     {len(todas)}")
    print(f"  de esas, a la cola:      {len(a_la_cola)}  "
          f"(las de más de {MINIMO_PARA_ENCOLAR} caracteres)")
    print(f"Frases que cortó su eco:   {autocortes}/{len(tramos)}  "
          f"(se mandó callar a sí mismo)")
    print()
    por_minuto = 60.0 * len(a_la_cola) / segundos if segundos else 0.0
    print(f"FC = {por_minuto:.1f} falsos comandos por minuto de habla")

    if todas:
        print()
        print("Qué se oyó a sí mismo (esto es lo que arranca el bucle):")
        for captura in todas[:12]:
            marca = " " if captura.llegaria_a_la_cola else "·"
            print(f"  {marca} {captura.texto!r}")
        if len(todas) > 12:
            print(f"    ... y {len(todas) - 12} más")
        print()
        print("  (· = demasiado corta, encolar() la descartaría)")
    else:
        print()
        print("Ni una. Con estas condiciones el filtro anti-eco aguanta.")
    print("-" * 68)
    return {"segundos": segundos, "durante": len(durante),
            "despues": len(despues), "cola": len(a_la_cola),
            "autocortes": autocortes, "frases": len(tramos),
            "por_minuto": por_minuto}


# ======================================================================
# TIE / TBI — INTERRUPCIÓN
# ======================================================================
def modo_interrupcion(args, voz, escucha, juez=igual_para_kalix,
                      esperar_inicio=True, al_guiar=None):
    print("=" * 68)
    print("PREGUNTAS EN GRACIA" if getattr(args, "en_gracia", False)
          else "TIE / TBI — INTERRUMPIRLE MIENTRAS HABLA")
    print("=" * 68)
    print(f"{args.intentos} rondas. En cada una KALIX empieza a hablar y, a")
    print("los pocos segundos, te pido que le cortes con una frase.")
    print()
    print("  Dilo como se lo dirías de verdad: mismo sitio, mismo tono,")
    print("  sin gritar. Gritar mide otra cosa.")
    print()
    if esperar_inicio:
        input("  Enter cuando estés listo... ")
    print()

    # Orden fijo por defecto para poder comparar dos sesiones frase a
    # frase. Con --semilla se baraja: hace falta para separar "la ronda 2
    # es lenta" de "esa frase concreta es lenta", que con el orden fijo son
    # indistinguibles.
    guion = list(getattr(args, "guion_interrupcion", None) or INTENTOS_DE_CORTE)
    if args.semilla is not None:
        random.Random(args.semilla).shuffle(guion)
        print(f"  (orden barajado con semilla {args.semilla})\n")

    rondas = []
    try:
        for numero in range(1, args.intentos + 1):
            if getattr(args, "cancelado", False):
                break
            tipo, orden = guion[(numero - 1) % len(guion)]
            opciones = {"al_guiar": al_guiar} if al_guiar is not None else {}
            if getattr(args, "en_gracia", False):
                opciones["en_gracia"] = True
            rondas.append(_una_ronda(numero, args.intentos, tipo, orden,
                                     voz, escucha, juez, **opciones))
    except KeyboardInterrupt:
        print("\n  (cortado)\n")
        voz.stop_audio()

    return rondas


def _una_ronda(numero, total, tipo, orden, voz, escucha, juez=igual_para_kalix,
               al_guiar=None, en_gracia=False):
    """
    Una interrupción: KALIX arranca, tú le cortas, se mira si funcionó.

    El habla va en un hilo porque hay que pedirte el corte MIENTRAS suena.
    Cuando `listen()` decide que lo que oyó no es eco, llama sola a
    `stop_audio()` y el hilo termina: ese retorno es la señal de que el
    corte funcionó, y no hace falta que esta herramienta corte nada.
    """
    print(f"  [{numero}/{total}] KALIX habla...", end=" ", flush=True)
    if al_guiar:
        al_guiar("hablando", numero, total, orden)

    hilo = threading.Thread(target=voz.speak_blocking,
                            args=("La respuesta acaba aquí. Cuando termine, espera el aviso para hablar."
                                  if en_gracia else FRASE_PARA_CORTAR,), daemon=True)
    hilo.start()

    # A esperar a que suene DE VERDAD: entre el encargo y el primer
    # sonido está la generación del MP3, que depende de la red.
    plazo = time.time() + 20
    while not getattr(voz, "is_playing", voz.is_speaking) and time.time() < plazo:
        if not hilo.is_alive():
            break
        time.sleep(0.05)
    if en_gracia:
        hilo.join(timeout=20.)
        if hilo.is_alive():
            raise RuntimeError("La voz no terminó para medir gracia")
    else:
        time.sleep(SEGUNDOS_ANTES_DE_CORTAR)

    print(f"\n      >>> AHORA, dile:  «{orden}»")
    t_peticion = time.time()
    cortes_antes = voz._corte_id
    if al_guiar:
        al_guiar("pedir", numero, total, orden)

    # ¿Estaba el micrófono libre justo cuando se te pidió que hablaras? Si
    # no, le hablaste a un KALIX que no podía atenderte, y el retraso no es
    # tuyo ni de Whisper: es de una captura anterior que sigue en marcha.
    ocupado_desde = escucha.ocupada_en(t_peticion)

    hilo.join(timeout=SEGUNDOS_MAXIMOS_POR_RONDA)

    # Se mira ANTES de cortar nosotros, o nuestro propio stop_audio()
    # contaría como que el usuario lo consiguió.
    #
    # Y se mira el contador de cortes, no el reloj: subirlo es LO QUE
    # HACE stop_audio(), y en esta ronda solo puede haberlo llamado
    # listen() al decidir que lo que oyó no era eco. O sea, es la señal
    # exacta que se quiere medir, no una deducción a partir de cuánto
    # duró la frase.
    corto = voz._corte_id > cortes_antes
    t_fin = time.time()

    if hilo.is_alive():
        voz.stop_audio()
        hilo.join(timeout=5)

    # Lo que llegó desde que se pidió el corte. La captura aparece un
    # pelo DESPUÉS del corte -listen() calla primero y devuelve
    # después-, así que se mira con margen.
    limite_texto = t_fin + (12.0 if en_gracia or getattr(voz, "stt_duplex_crudo_experimental", False) else 2.0)
    capturas = escucha.entre(t_peticion, limite_texto)
    if (getattr(voz, "stt_duplex_crudo_experimental", False) and corto) or en_gracia:
        # El corte precede a la relectura: no confundir su retorno pendiente
        # con una orden perdida ni iniciar otra ronda sobre esa lectura.
        while not capturas and time.time() < limite_texto:
            time.sleep(.05)
            capturas = escucha.entre(t_peticion, limite_texto)
    oido = capturas[0] if capturas else None
    bien_transcrito = bool(oido and juez(oido.texto, orden))
    latencia = (oido.t - t_peticion) if oido else None

    # La latencia partida en dos. Sin esto no se puede saber si el problema
    # es que no te oye o que tarda en entenderte, y son arreglos opuestos.
    t_empezo_a_oir = escucha.cuando_empezo_a_oir(oido.t) if oido else None
    tardo_en_oirte = ((t_empezo_a_oir - t_peticion)
                      if t_empezo_a_oir is not None else None)
    tardo_en_entenderte = ((oido.t - t_empezo_a_oir)
                           if t_empezo_a_oir is not None else None)

    if en_gracia:
        print("      atendió" if bien_transcrito else f"      oyó {oido.texto!r}" if oido else "      no llegó texto")
    elif not corto:
        print("      NO CORTÓ" + (f"  (aunque oyó {oido.texto!r})"
                                  if oido else ""))
    elif bien_transcrito:
        # Distinto de lo pedido pero con el mismo efecto: se dice, para
        # que no parezca que la herramienta perdona transcripciones.
        equivale = ("" if igual_para_kalix(oido.texto, orden)
                    else f"  (oyó {oido.texto!r}, misma orden)")
        print(f"      ok{equivale}  ({latencia:.1f} s desde que te lo pedí)")
    else:
        print(f"      cortó, pero oyó {oido.texto!r}"
              if oido else "      cortó, pero no llegó nada al hilo")

    if tardo_en_oirte is not None:
        print(f"      · tardó {tardo_en_oirte:.1f} s en OÍRTE y "
              f"{tardo_en_entenderte:.1f} s en entenderte")
    if ocupado_desde is not None:
        print(f"      · el micrófono llevaba {ocupado_desde:.1f} s ocupado "
              f"cuando te lo pedí")
    print()

    if al_guiar:
        al_guiar("terminado", numero, total, orden)
    return {
        "tipo": tipo,
        "orden": orden,
        "corto": corto,
        "bien": bien_transcrito,
        "oido": oido.texto if oido else "",
        "latencia": latencia,
        "oirte": tardo_en_oirte,
        "entenderte": tardo_en_entenderte,
        "ocupado_desde": ocupado_desde,
        "en_gracia": en_gracia,
        "latencia_corte": (getattr(voz, "ultimo_corte_sonda", t_fin) - t_peticion) if corto else None,
    }


def resumen_interrupcion(rondas, con_segunda_pasada=True):
    if not rondas:
        print("No se midió nada.")
        return None
    if all(r.get("en_gracia") for r in rondas):
        correctas = sum(bool(r["bien"]) for r in rondas)
        print(f"Preguntas después de voz: {correctas}/{len(rondas)} textos correctos")
        return {"en_gracia": True, "correctas": correctas, "intentos": len(rondas)}

    print("-" * 68)
    print(f"{'tipo':8} {'lo que dijiste':20} {'cortó':>6} {'bien':>6}   qué oyó")
    print("-" * 68)
    for ronda in rondas:
        corto = "sí" if ronda["corto"] else "NO"
        bien = "sí" if ronda["bien"] else "no"
        oido = repr(ronda["oido"]) if ronda["oido"] else "(nada)"
        print(f"{ronda['tipo']:8} {ronda['orden']:20} "
              f"{corto:>6} {bien:>6}   {oido}")
    print("-" * 68)

    def tasa(seleccion, campo):
        if not seleccion:
            return 0, 0, 0.0
        aciertos = sum(1 for r in seleccion if r[campo])
        return aciertos, len(seleccion), 100.0 * aciertos / len(seleccion)

    cortes = [r for r in rondas if r["tipo"] == "corte"]
    ordenes = [r for r in rondas if r["tipo"] == "orden"]

    ok, n, pct = tasa(rondas, "corto")
    print(f"TIE  total:              {ok}/{n}  ({pct:.0f}%)")
    ok_c, n_c, pct_c = tasa(cortes, "corto")
    print(f"     frases de corte:    {ok_c}/{n_c}  ({pct_c:.0f}%)   "
          f"exentas del filtro anti-eco")
    ok_o, n_o, pct_o = tasa(ordenes, "corto")
    print(f"     órdenes normales:   {ok_o}/{n_o}  ({pct_o:.0f}%)   "
          f"sí pasan por el filtro")

    ok_t, n_t, pct_t = tasa(rondas, "bien")
    print(f"TBI  bien transcrito:    {ok_t}/{n_t}  ({pct_t:.0f}%)")
    if not con_segunda_pasada:
        # Va aquí, pegado al número, y no solo en la cabecera del final.
        # Un TBI medido sin la segunda pasada no es comparable con uno
        # medido con ella, y esa advertencia enterrada al final de una
        # pantalla de resultados no la ve nadie.
        print("     ⚠️  SIN SEGUNDA PASADA: este TBI es un SUELO, no el "
              "número de KALIX.")
        print("         No lo compares con las demás filas. Repite la "
              "medición.")

    latencias = [r["latencia"] for r in rondas if r["latencia"] is not None]
    if latencias:
        print(f"     texto devuelto en: {sum(latencias)/len(latencias):.1f} s "
              f"de media (incluye tu tiempo de reacción)")

    # Partido en dos, que es donde se ve el problema. "En oírte" es la
    # puerta de energía: tu voz por debajo del umbral, que mientras KALIX
    # habla va multiplicado por UMBRAL_MULTIPLICADOR_HABLANDO. "En
    # entenderte" es grabar la frase y transcribirla.
    oirte = [r["oirte"] for r in rondas if r.get("oirte") is not None]
    entenderte = [r["entenderte"] for r in rondas if r.get("entenderte")]
    if oirte:
        print(f"       · en oírte:       {sum(oirte)/len(oirte):.1f} s "
              f"(tu reacción + lo que tardó tu voz en pasar el umbral)")
        print(f"       · en entenderte:  "
              f"{sum(entenderte)/len(entenderte):.1f} s "
              f"(grabar la frase + transcribirla)")

    # La sordera: rondas en las que le hablaste a un micrófono que estaba
    # metido en una captura anterior y no podía atenderte.
    sordas = [r for r in rondas if r.get("ocupado_desde") is not None]
    if sordas:
        peor = max(r["ocupado_desde"] for r in sordas)
        print(f"     micrófono ocupado:  {len(sordas)}/{len(rondas)} rondas "
              f"(hasta {peor:.1f} s antes de poder oírte)")
    print("-" * 68)

    if pct_o < pct_c and n_o:
        print()
        print("  Las órdenes normales cortan peor que las frases de corte:")
        print("  eso es el filtro anti-eco tirando órdenes de verdad. Es el")
        print("  compromiso que describe PLAN_ANTIECO.md, y lo que la Fase 2")
        print("  viene a romper.")
    if n_t and ok_t < ok:
        print()
        print(f"  {ok - ok_t} de {ok} cortes se transcribieron MAL: el corte")
        print("  funciona pero la orden se pierde. Tu voz llega mezclada con")
        print("  la de KALIX y Whisper hace lo que puede.")

    return {"tie": pct, "tie_corte": pct_c, "tie_orden": pct_o, "tbi": pct_t}


# ======================================================================
def volcar_traza(escucha):
    """
    Cada llamada a listen(), con lo que duró y lo que trajo.

    Lo que se busca aquí son las llamadas LARGAS: mientras una está en
    marcha, KALIX no puede oír nada más. Una de 15 segundos que no trae
    texto es KALIX sordo quince segundos.
    """
    llamadas = list(escucha.llamadas)
    if not llamadas:
        print("\n(sin traza: no se llegó a escuchar)")
        return

    origen = llamadas[0][0]
    print()
    print("TRAZA DE listen()")
    print(f"{'entra':>8} {'sale':>8} {'dura':>7}   qué trajo")
    print("-" * 68)
    for entrada, salida, texto in llamadas:
        duracion = salida - entrada
        # Las cortas son el latido normal: listen() sale sola al segundo
        # cuando no oye nada. Las que importan son las largas.
        marca = " <<<" if duracion >= 5 else ""
        print(f"{entrada - origen:>8.1f} {salida - origen:>8.1f} "
              f"{duracion:>7.1f}   {texto!r}{marca}")
    print("-" * 68)
    largas = [s - e for e, s, _ in llamadas if (s - e) >= 5]
    if largas:
        print(f"{len(largas)} llamadas de 5 s o más (hasta {max(largas):.1f} s). "
              f"Cada una es un rato en el que KALIX no podía oírte.")


def fila_para_el_plan(args, falsos, interrupcion):
    """
    La fila lista para pegar en la tabla de PLAN_ANTIECO.md.

    Existe porque el plan tiene tres celdas puestas a "por medir" y la
    gracia está en que se llenen sin volver a mirar la salida entera.
    """
    print()
    print("Para pegar en PLAN_ANTIECO.md:")
    print()
    fc = f"{falsos['por_minuto']:.1f}/min" if falsos else "—"
    tie = f"{interrupcion['tie']:.0f}%" if interrupcion else "—"
    tbi = f"{interrupcion['tbi']:.0f}%" if interrupcion else "—"
    print(f"| {args.etiqueta or 'sin etiqueta'} | {fc} | {tie} | {tbi} |")
    print()


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--falsos", action="store_true",
                        help="mide el eco: KALIX habla solo (por defecto)")
    parser.add_argument("--interrupcion", action="store_true",
                        help="mide si se le puede cortar hablando encima")
    parser.add_argument("--todo", action="store_true",
                        help="las dos, en una sesión")
    parser.add_argument("--frases", type=int, default=len(FRASES_LARGAS),
                        help=f"respuestas largas del modo falsos "
                             f"(máx. {len(FRASES_LARGAS)})")
    parser.add_argument("--intentos", type=int, default=6,
                        help="rondas de interrupción (por defecto: 6)")
    parser.add_argument("--volumen", type=int, default=None,
                        help="volumen del TTS solo para esta medición, "
                             "-50 a +50, sin tocar kalix_config.json")
    parser.add_argument("--umbral", type=int, default=None,
                        help="fuerza el umbral de escucha solo para esta "
                             "medición")
    parser.add_argument("--etiqueta", default="",
                        help="nombre de la condición: auriculares, "
                             "altavoces-alto, tras-fase-1...")
    parser.add_argument("--multiplicador", type=float, default=None,
                        help="cuánto se sube el umbral MIENTRAS KALIX habla "
                             "(por defecto 2.0). Es la puerta que tu voz "
                             "tiene que cruzar para interrumpirle: con el "
                             "umbral en 500, hay que pasar de 1000. Prueba "
                             "1.0 y compara «tardó en oírte»")
    parser.add_argument("--semilla", type=int, default=None,
                        help="baraja el orden de las frases de corte. Sin "
                             "esto el orden es fijo y no se puede separar "
                             "«la ronda 2 es lenta» de «esa frase es lenta»")
    parser.add_argument("--precargar", action="store_true",
                        help="carga Whisper ANTES de medir, fuera del hilo "
                             "de escucha. Sirve para separar las dos causas "
                             "de que la segunda interrupción tarde el triple: "
                             "si con esto se normaliza, era la carga del "
                             "modelo; si no, es una captura anterior que "
                             "sigue en marcha")
    parser.add_argument("--traza", action="store_true",
                        help="al terminar, vuelca cuándo entró y salió cada "
                             "listen(): los huecos son los ratos en que "
                             "KALIX estuvo sordo")
    args = parser.parse_args()

    voz, config, juez = motor_real(args)
    if voz is None:
        return 1

    print()
    print(cabecera(args, voz, config))
    avisos_previos(voz)

    escucha = Escucha(voz)
    escucha.arrancar()

    falsos = interrupcion = None
    try:
        if args.todo or args.interrupcion:
            rondas = modo_interrupcion(args, voz, escucha, juez)
            interrupcion = resumen_interrupcion(
                rondas, con_segunda_pasada=voz.comprobar_orden is not None)
            print()
        if args.todo or args.falsos or not args.interrupcion:
            tramos = modo_falsos(args, voz, escucha)
            falsos = resumen_falsos(tramos)
    finally:
        escucha.detener()
        voz.shutdown()

    if args.traza:
        volcar_traza(escucha)

    print()
    print("=" * 68)
    print(cabecera(args, voz, config))
    print("=" * 68)
    fila_para_el_plan(args, falsos, interrupcion)
    print("Repite esto con las mismas condiciones después de cada fase.")
    print("Un arreglo solo vale si baja FC SIN bajar TIE ni TBI.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
