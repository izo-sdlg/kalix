import os
import asyncio
import edge_tts
import pygame
import speech_recognition as sr
import time
import re
import uuid  # <--- NUEVO: Para generar nombres de archivo únicos
import threading # NUEVO: Para evitar colisiones de voz
import glob      # NUEVO: Para encontrar archivos basura

import wake_word  # FASE 8.5: palabra de activación en local
import kalix_console  # noqa: F401  (blinda los print() con emoji en consolas cp1252)


# =====================================================================
# 🔇 LO QUE NO SE DICE EN VOZ ALTA
# =====================================================================
#: Emojis y pictogramas. Edge TTS no los ignora: los LEE, y una respuesta
#: que termina en "🎵" se escucha como "nota musical". Se quitan del
#: dictado, nunca de lo que se escribe en pantalla.
#:
#: Los rangos van uno a uno en vez de un bloque enorme a propósito: un
#: rango del tipo 24C2-1F251 se lleva por delante el CJK, la puntuación
#: general y los signos matemáticos, que sí tienen sentido leer. Y se
#: dejan fuera los símbolos por debajo de U+2000 (°, ±, ¿, ¡, acentos),
#: que el motor sí pronuncia bien y significan algo: "22°C" se dice
#: "veintidós grados", pero "22C" se dice "veintidós ce".
_EMOJIS = re.compile(
    "["
    "\U00002190-\U000021FF"   # flechas
    "\U00002300-\U000023FF"   # técnicos: ⌛ ⏰ ⏸ ⏹
    "\U00002460-\U000024FF"   # alfanuméricos encerrados
    "\U000025A0-\U000027BF"   # geométricos, misceláneos y dingbats: ▶ ★ ☀ ✅ ❌
    "\U00002900-\U0000297F"   # flechas suplementarias
    "\U00002B00-\U00002BFF"   # símbolos y flechas varios
    "\U0001F000-\U0001FAFF"   # emoticonos, pictogramas, banderas, símbolos
    "\U0000FE00-\U0000FE0F"   # selectores de variación (el ️ invisible de ⚠️)
    "\U0000200D"              # unión de emojis (👨‍👩‍👦)
    "\U000020E3"              # teclas (1️⃣)
    "\U00003030\U0000303D\U00003297\U00003299"
    "]+"
)

#: Símbolos de formato que se leen fatal en voz alta (markdown y viñetas).
_RUIDO_DE_FORMATO = re.compile(r'[*#_`•▸]')


def limpiar_para_voz(texto):
    """
    Deja el texto listo para dictarlo.

    Quita el markdown que el LLM mete por costumbre y los emojis, que
    Edge TTS pronuncia con todas sus letras. Existe aquí y no en quien
    llama porque es la última puerta antes del audio: así protege también
    a los sitios que hablan sin pasar por _responder() -el aviso de una
    macro agendada, la prueba de voz del Panel de Control-.

    Devuelve texto plano con los espacios ya colapsados: al borrar un
    emoji del medio de una frase quedan dos espacios seguidos, y eso el
    motor lo convierte en una pausa que no estaba escrita.
    """
    if not texto:
        return ""
    limpio = _EMOJIS.sub(" ", str(texto))
    limpio = _RUIDO_DE_FORMATO.sub("", limpio)
    return " ".join(limpio.split())


#: Frases que siempre significan "calla", pase lo que pase. Nunca se
#: descartan como eco aunque KALIX esté diciendo esas mismas palabras:
#: son la única forma garantizada de callarlo.
FRASES_DE_CORTE = frozenset({
    "cancelar", "cancela", "olvídalo", "olvidalo", "déjalo", "dejalo",
    "para", "calla", "cállate", "callate", "silencio", "basta",
})


class VoiceEngine:
    # Filtro anti-eco: mientras KALIX habla, el micrófono capta el audio de
    # sus propios parlantes. Estas constantes controlan qué tan agresivo es
    # el filtro para no confundir ese eco con un comando nuevo, sin dejar de
    # poder interrumpirlo hablando de verdad (más cerca/fuerte que el eco).
    #
    # 2.0 y no 3.5: con 3.5 el usuario tenía que gritar para colarse por
    # encima del eco, y en la práctica interrumpir a KALIX era imposible.
    # Quien separa el eco del usuario ya no es el volumen sino _es_eco(),
    # que compara lo oído contra el guion que se está diciendo.
    UMBRAL_MULTIPLICADOR_HABLANDO = 2.0

    # Cuánto tiene que parecerse lo oído al guion para darlo por eco.
    # Es CONTENCIÓN, no similitud: la fracción de las palabras oídas que
    # aparecen en lo que KALIX está diciendo.
    #
    # Antes esto era 0.2 y ese número, con órdenes cortas, hacía imposible
    # interrumpir: "abre spotify" son dos palabras, así que bastaba con que
    # UNA de ellas apareciera en la respuesta larga (0.5 >= 0.2) para tirar
    # la orden entera. Con 0.75 hacen falta las dos, y "abre spotify" solo
    # se descarta si KALIX estaba diciendo literalmente eso.
    CONTENCION_ECO_HABLANDO = 0.75
    #: En la ventana de gracia ya no suena nada: solo puede quedar
    #: reverberación de las últimas palabras, así que se exige más para
    #: descartar.
    CONTENCION_ECO_GRACIA = 0.9

    # Segunda pasada para órdenes cortas. Los rellena quien tenga la tabla
    # de intenciones (NeuralThread); mientras estén vacíos no hay segunda
    # pasada y todo funciona como antes. El motor de voz no sabe -ni debe
    # saber- qué órdenes existen.
    #
    # Van como atributos de CLASE y no solo de instancia a propósito. Al
    # ponerlos únicamente en __init__, cualquier VoiceEngine construido con
    # __new__ -la herramienta de medida hace justo eso, para no abrir
    # altavoces- se quedaba sin ellos, y la transcripción reventaba con un
    # AttributeError que el except de más abajo convertía en un "(falló)"
    # silencioso en cada turno. Aquí existen siempre, se construya como se
    # construya el objeto.
    comprobar_orden = None    # callable(texto) -> ¿KALIX lo entiende?
    hotwords_ordenes = ""     # vocabulario con el que releer

    #: Tope de captura de una frase. Corto mientras KALIX habla: su voz no
    #: deja silencios, así que sin tope la grabación llegaría al máximo
    #: SIEMPRE y ese es el rato exacto que KALIX pasa sordo. Largo el
    #: resto del tiempo, para no partir por la mitad una orden extensa.
    SEGUNDOS_DE_FRASE_HABLANDO = 4
    SEGUNDOS_DE_FRASE_NORMAL = 12

    # Catálogo de voces neuronales en español (Microsoft Edge TTS).
    # Se usa como respaldo offline del listado en vivo de listar_voces().
    VOCES_ES = [
        "es-MX-DaliaNeural",     # México, femenina (por defecto)
        "es-MX-JorgeNeural",     # México, masculina
        "es-ES-ElviraNeural",    # España, femenina
        "es-ES-AlvaroNeural",    # España, masculina
        "es-AR-ElenaNeural",     # Argentina, femenina
        "es-AR-TomasNeural",     # Argentina, masculina
        "es-CO-SalomeNeural",    # Colombia, femenina
        "es-CO-GonzaloNeural",   # Colombia, masculina
        "es-CL-CatalinaNeural",  # Chile, femenina
        "es-CL-LorenzoNeural",   # Chile, masculina
        "es-PE-CamilaNeural",    # Perú, femenina
        "es-PE-AlexNeural",      # Perú, masculina
        "es-VE-PaolaNeural",     # Venezuela, femenina
        "es-US-PalomaNeural",    # EE.UU., femenina
        "es-US-AlonsoNeural",    # EE.UU., masculina
    ]

    def __init__(self, config=None):
        """
        Inicializa el motor de audio neuronal y limpia archivos basura previos.

        config: ConfigManager opcional. Si se pasa, la voz, la velocidad, el
        micrófono y el umbral de escucha salen del Panel de Control en vez de
        estar quemados en el código.
        """
        # 🧹 BARRIDO DE INICIO: Borra cualquier archivo MP3 huérfano de sesiones anteriores
        for archivo in glob.glob("kalix_temp_*.mp3"):
            try: os.remove(archivo)
            except OSError: pass

        pygame.mixer.init()

        self.config = config
        self.voz_neuronal = "es-MX-DaliaNeural"
        self.tts_rate = 0     # -50..+50 (% sobre la velocidad natural)
        self.tts_volume = 0   # -50..+50
        self.habilitada = True  # respeta System.voice_enabled del Panel de Control
        self.mic_index = None
        self.current_audio_file = ""

        self.recognizer = sr.Recognizer()
        self.microphone = sr.Microphone()

        # FASE 8.4: reconocimiento en local. El modelo se carga la primera
        # vez que se usa, no aquí: tarda segundos y ocupa memoria.
        self.motor_stt = "whisper"
        self.whisper_modelo = "small"
        self.whisper_computo = "int8"
        self._whisper = None
        self._whisper_lock = threading.Lock()
        self._whisper_roto = False  # si falla una vez, no se reintenta en bucle

        # FASE 8.5: puerta de la palabra de activación. Apagada por defecto:
        # encenderla cambia cómo se le habla a KALIX y eso lo decide el
        # usuario, no una actualización.
        self.palabra_clave_activa = False
        self._detector_palabra = None

        # Aplicamos las preferencias del usuario (si las hay)
        if config is not None:
            self.aplicar_config(config)

        self.is_speaking = False
        self.last_speech_text = ""
        self.speech_start_time = 0
        self.speech_end_time = 0

        # Contador de cortes. Sube cada vez que alguien manda callar a
        # KALIX. speak_blocking() se queda con su valor ANTES de generar el
        # audio y lo vuelve a mirar antes de reproducirlo: si cambió por el
        # camino, ya no hay nada que decir.
        #
        # Sin esto había una carrera real: generar el MP3 tarda lo que tarde
        # la red, y is_speaking ya vale True durante ese rato. Un stop_audio()
        # caído justo ahí ponía is_speaking a False... y acto seguido el
        # play() arrancaba igualmente. Interrumpir a KALIX en el momento malo
        # lo hacía empezar a hablar.
        self._corte_id = 0

        # Karaoke: tiempos de cada palabra de la frase que se está diciendo.
        # speech_id cambia con cada frase nueva; la interfaz lo vigila para
        # saber cuándo empezar a encender palabras.
        self.palabras = []
        self.speech_id = 0
        self._ventana_gracia = 4.0  # se recalcula tras cada speak_blocking() según su duración
        
        # 🔒 EL CANDADO: Evita que dos voces se superpongan
        self._audio_lock = threading.Lock()

        # FIX #14: antes, cada speak_blocking() llamaba asyncio.run(...), que crea
        # Y DESTRUYE un event loop nuevo en cada frase. Es costoso y puede chocar con
        # el loop de eventos de PyQt6. Ahora mantenemos UN solo loop vivo, corriendo
        # para siempre en su propio hilo daemon, y le mandamos las corutinas con
        # run_coroutine_threadsafe() -- se reutiliza en cada llamada.
        self._tts_loop = asyncio.new_event_loop()
        self._tts_loop_thread = threading.Thread(target=self._tts_loop.run_forever, daemon=True)
        self._tts_loop_thread.start()

    # ==========================================================
    # ⚙️ CONFIGURACIÓN EN CALIENTE (FASE 3)
    # ==========================================================
    def aplicar_config(self, config):
        """
        Relee las preferencias de voz del Panel de Control.
        Se puede llamar en cualquier momento (al guardar los ajustes) sin
        reiniciar KALIX: la voz nueva se usa en la siguiente frase.
        """
        self.config = config
        try:
            self.voz_neuronal = config.get("Voice", "tts_voice") or "es-MX-DaliaNeural"
            self.tts_rate = int(config.get("Voice", "tts_rate") or 0)
            self.tts_volume = int(config.get("Voice", "tts_volume") or 0)
            self.habilitada = bool(config.get("System", "voice_enabled"))

            umbral = int(config.get("Voice", "energy_threshold") or 0)
            if umbral > 0:
                # Umbral manual: desactivamos el ajuste dinámico para que no lo pise.
                self.recognizer.energy_threshold = umbral
                self.recognizer.dynamic_energy_threshold = False
            else:
                # Volver a "Automático" tiene que deshacer lo anterior. Sin este
                # else, quien pusiera un umbral a mano y luego se arrepintiera se
                # quedaba con el ajuste dinámico apagado hasta reiniciar KALIX:
                # el número volvía a 0 en el archivo, pero el reconocedor seguía
                # clavado en el último valor manual.
                self.recognizer.dynamic_energy_threshold = True

            indice = int(config.get("Voice", "mic_index", -1))
            self.seleccionar_microfono(indice)

            # FASE 8.4: si cambia el modelo, se suelta el cargado para que la
            # próxima orden use el nuevo. No se carga aquí: eso congelaría el
            # Panel de Control varios segundos al pulsar Guardar.
            motor = (config.get("Voice", "motor_stt") or "whisper").lower()
            modelo = config.get("Voice", "whisper_modelo") or "small"
            computo = config.get("Voice", "whisper_computo") or "int8"

            if (modelo, computo) != (self.whisper_modelo, self.whisper_computo):
                self._whisper = None
                self._whisper_roto = False
            self.motor_stt = motor
            self.whisper_modelo = modelo
            self.whisper_computo = computo

            self._aplicar_palabra_clave(config)
        except Exception as e:
            print(f"[VOICE ENGINE] ⚠️ No pude aplicar la configuración de voz: {e}")

    def seleccionar_microfono(self, indice):
        """
        Cambia el micrófono de entrada. indice=-1 usa el predeterminado de Windows.
        Si el índice ya no existe (desconectaste el micro), se vuelve al default
        en vez de dejar a KALIX sordo.
        """
        try:
            if indice is None or indice < 0:
                self.microphone = sr.Microphone()
                self.mic_index = None
                return True

            disponibles = sr.Microphone.list_microphone_names()
            if indice >= len(disponibles):
                print(f"[VOICE ENGINE] ⚠️ El micrófono #{indice} ya no existe. Uso el predeterminado.")
                self.microphone = sr.Microphone()
                self.mic_index = None
                return False

            self.microphone = sr.Microphone(device_index=indice)
            self.mic_index = indice
            return True
        except Exception as e:
            print(f"[VOICE ENGINE] ⚠️ Error al seleccionar micrófono: {e}")
            self.microphone = sr.Microphone()
            self.mic_index = None
            return False

    @staticmethod
    def _reparar_mojibake(nombre):
        """
        PyAudio entrega los nombres de dispositivo en bytes UTF-8 pero los
        decodifica como latin-1, así que "Micrófono" llega como "MicrÃ³fono".
        Deshacemos ese doble paso; si el nombre ya era correcto, se deja igual.
        """
        try:
            return nombre.encode("latin-1").decode("utf-8")
        except (UnicodeDecodeError, UnicodeEncodeError):
            return nombre

    @classmethod
    def listar_microfonos(cls):
        """Devuelve [(indice, nombre), ...] de los micrófonos detectados."""
        try:
            nombres = sr.Microphone.list_microphone_names()
            return [(i, cls._reparar_mojibake(n)) for i, n in enumerate(nombres)]
        except Exception as e:
            print(f"[VOICE ENGINE] ⚠️ No pude listar micrófonos: {e}")
            return []

    #: Por debajo de esto, el micrófono se dispara con el ruido de la
    #: habitación. Medido con voz real en este equipo: la calibración
    #: automática del arranque dio 219 y la mitad de los turnos entraban
    #: solos. No se sube el valor de fábrica a ciegas —depende del cuarto y
    #: del micrófono— pero sí se avisa cuando la medida cae aquí abajo.
    UMBRAL_SOSPECHOSO = 300

    @staticmethod
    def medir_ruido_ambiente(indice_microfono=-1, segundos=2.0):
        """
        Escucha el silencio de la habitación y devuelve el umbral que le toca.

        Existe porque el valor de fábrica (0 = automático) se calibra UNA vez,
        durante un segundo, en el instante del arranque: si justo entonces la
        habitación estaba callada, el umbral queda tan bajo que después cualquier
        ruido cuenta como voz. Aquí el usuario elige el momento —y ve el número
        antes de aceptarlo, en vez de descubrirlo por el comportamiento.

        Se abre un micrófono propio y no el de la escucha en curso: tocar el
        reconocedor vivo cambiaría el umbral de KALIX a media medición.

        Devuelve el umbral medido (float). Las excepciones se propagan: quien
        llama tiene que poder decir POR QUÉ no se pudo medir.
        """
        reconocedor = sr.Recognizer()
        microfono = (sr.Microphone() if indice_microfono is None or indice_microfono < 0
                     else sr.Microphone(device_index=indice_microfono))
        with microfono as fuente:
            reconocedor.adjust_for_ambient_noise(fuente, duration=segundos)
        return float(reconocedor.energy_threshold)

    @classmethod
    def listar_voces(cls, solo_espanol=True):
        """
        Consulta el catálogo en vivo de voces de Edge TTS.
        Si no hay internet, devuelve la lista curada VOCES_ES para que el
        Panel de Control nunca aparezca vacío.
        """
        try:
            voces = asyncio.run(edge_tts.list_voices())
            nombres = [
                v["ShortName"] for v in voces
                if not solo_espanol or v.get("Locale", "").startswith("es-")
            ]
            return sorted(nombres) if nombres else list(cls.VOCES_ES)
        except Exception:
            return list(cls.VOCES_ES)

    def _formato_porcentaje(self, valor):
        """edge-tts espera los ajustes como '+10%' / '-20%', con signo explícito."""
        entero = int(valor)
        return f"+{entero}%" if entero >= 0 else f"{entero}%"

    def _nuevo_communicate(self, text, por_palabra=True):
        """
        Crea el generador de voz. `boundary="WordBoundary"` es lo que hace que
        el servicio nos mande un evento por CADA PALABRA en vez de uno por
        frase (que es el valor por defecto). Sin eso no hay karaoke posible.
        """
        opciones = dict(
            rate=self._formato_porcentaje(self.tts_rate),
            volume=self._formato_porcentaje(self.tts_volume),
        )
        if por_palabra:
            opciones["boundary"] = "WordBoundary"
        return edge_tts.Communicate(text, self.voz_neuronal, **opciones)

    async def _generate_audio(self, text, filepath):
        """
        Genera el MP3 y, de paso, se queda con el momento exacto en que suena
        cada palabra. Devuelve [{texto, inicio_ms, duracion_ms}, ...].

        Se usa stream() en vez de save() porque save() tira los metadatos:
        escribe solo el audio. Aquí escribimos nosotros los trozos de audio y
        vamos apuntando los WordBoundary que llegan intercalados.

        Si algo falla en el camino, se cae a la generación de siempre: KALIX
        habla igual, solo se queda sin karaoke.
        """
        palabras = []
        try:
            communicate = self._nuevo_communicate(text, por_palabra=True)
            with open(filepath, "wb") as salida:
                async for trozo in communicate.stream():
                    tipo = trozo.get("type")
                    if tipo == "audio" and trozo.get("data"):
                        salida.write(trozo["data"])
                    elif tipo == "WordBoundary":
                        # El servicio cuenta en unidades de 100 ns.
                        palabras.append({
                            "texto": trozo.get("text", ""),
                            "inicio_ms": float(trozo.get("offset", 0)) / 10000.0,
                            "duracion_ms": float(trozo.get("duration", 0)) / 10000.0,
                        })
            if os.path.getsize(filepath) > 0:
                return palabras
            raise ValueError("el servicio no devolvió audio")
        except Exception as e:
            print(f"[VOZ] ⚠️ Sin tiempos por palabra ({e}); genero el audio a la antigua.")

        communicate = self._nuevo_communicate(text, por_palabra=False)
        await communicate.save(filepath)
        return []

    def _limpiar_texto(self, texto):
        texto = texto.lower()
        for a, b in (("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u")):
            texto = texto.replace(a, b)
        texto = re.sub(r'[^\w\s]', '', texto)
        return texto

    def _es_eco(self, escuchado, guion, contencion_minima):
        """
        ¿Lo que se oyó es la propia voz de KALIX volviendo por el micrófono?

        Se decide con dos reglas, en este orden:

        1. Si la frase oída aparece TAL CUAL dentro del guion, es eco. Es
           la señal más fiable que hay: el reconocedor no reproduce el
           orden exacto de las palabras por casualidad.
        2. Si no, se mira qué fracción de las palabras oídas están en el
           guion. Por encima del mínimo, eco.

        La regla 2 sola era el filtro anterior, con un mínimo de 0.2, y por
        eso no se podía interrumpir a KALIX: en una orden de dos o tres
        palabras basta que una sea "el", "la" o "de" para pasar de 0.2, y
        cualquier respuesta larga las contiene todas.

        Las frases de corte nunca son eco: KALIX puede estar diciendo la
        palabra "para" en mitad de una explicación, pero si el usuario la
        dice, quiere que se calle.
        """
        if not escuchado or not guion:
            return False

        if escuchado.lower().strip(" .,;:¿?¡!") in FRASES_DE_CORTE:
            return False

        oidas = self._limpiar_texto(escuchado).split()
        dichas = self._limpiar_texto(guion).split()
        if not oidas or not dichas:
            return False

        if len(oidas) >= 2 and " ".join(oidas) in " ".join(dichas):
            return True

        vocabulario = set(dichas)
        comunes = sum(1 for palabra in oidas if palabra in vocabulario)
        return (comunes / len(oidas)) >= contencion_minima

    def speak_blocking(self, text):
        """Convierte texto a voz bloqueando el hilo con archivos únicos y seguros."""
        if not text: return

        # FASE 3: respeta el interruptor "Habilitar respuesta por voz" del Panel
        # de Control. Antes esta preferencia se guardaba pero no la leía nadie,
        # así que KALIX seguía hablando aunque la desactivaras.
        if not self.habilitada:
            return


        # El markdown y los emojis se quitan AQUÍ, en la última puerta antes
        # del audio, para que también estén cubiertos los sitios que hablan
        # sin pasar por _responder().
        text = limpiar_para_voz(text)
        if not text:
            return

        # La foto del contador se toma AQUÍ, antes de ponerse en la fila del
        # candado, y no después de entrar en ella.
        #
        # La diferencia es todo el arreglo de la interrupción. El candado
        # hace cola: mientras KALIX dice una respuesta larga, la siguiente ya
        # puede estar generada y esperando turno. Tomando la foto dentro del
        # candado, esa segunda respuesta leía el contador DESPUÉS del corte,
        # se daba por vigente, y en cuanto la interrumpida soltaba el candado
        # arrancaba ella. El usuario cortaba a KALIX y KALIX seguía hablando.
        #
        # Con la foto al entrar, todo lo que se encargó antes de la
        # interrupción queda invalidado: el corte vacía la fila entera. Lo
        # que se pida DESPUÉS de cortar toma una foto nueva y se dice
        # normalmente.
        corte_al_encargar = self._corte_id

        # Al usar el candado, si otro hilo intenta hacer hablar a KALIX,
        # tendrá que esperar en fila a que termine el actual.
        with self._audio_lock:
            if self._corte_id != corte_al_encargar:
                return  # nos cortaron mientras esperábamos turno

            self.is_speaking = True
            self.speech_start_time = time.time()
            self.last_speech_text = text
            self.current_audio_file = f"kalix_temp_{uuid.uuid4().hex}.mp3"
            sono_desde = None  # se rellena cuando el audio arranca de verdad

            try:
                future = asyncio.run_coroutine_threadsafe(
                    self._generate_audio(text, self.current_audio_file), self._tts_loop
                )
                palabras = future.result()  # bloquea este hilo hasta que el audio esté generado

                if self._corte_id != corte_al_encargar:
                    # Nos mandaron callar mientras se generaba el audio.
                    # Reproducirlo ahora sería empezar a hablar DESPUÉS de
                    # que el usuario ya nos interrumpiera.
                    return

                # La interfaz lee esto para encender el texto al ritmo de la voz.
                # El id se incrementa AL FINAL, y hace de bandera: cuando cambia,
                # el resto de los datos ya está completo.
                self.palabras = palabras or []
                self.speech_id += 1

                pygame.mixer.music.load(self.current_audio_file)
                pygame.mixer.music.play()
                sono_desde = time.time()

                while pygame.mixer.music.get_busy() and self.is_speaking:
                    pygame.time.Clock().tick(10)

            except Exception as e:
                print(f"[ERROR DE AUDIO]: {e}")

            finally:
                self.is_speaking = False
                self.speech_end_time = time.time()
                # Ventana de gracia proporcional a lo que SONÓ: una respuesta
                # larga deja más reverberación en el ambiente que una frase
                # corta, y merece más margen después.
                #
                # Se mide desde que arrancó el audio y no desde que entró la
                # frase: entre ambas cosas está la generación del MP3, que
                # depende de la red. Con el cálculo anterior, una respuesta
                # de dos segundos generada en cuatro dejaba a KALIX filtrando
                # como eco todo lo que oyera durante los siguientes tres y
                # medio. Si nunca llegó a sonar, no hay eco que filtrar.
                if sono_desde is None:
                    self._ventana_gracia = 0.0
                else:
                    duracion_habla = self.speech_end_time - sono_desde
                    self._ventana_gracia = min(max(duracion_habla * 0.6, 2.5), 8.0)

                try: pygame.mixer.music.unload()
                except (AttributeError, pygame.error): pass

                # Le damos a Windows 0.1s para soltar el archivo completamente
                time.sleep(0.1)
                if os.path.exists(self.current_audio_file):
                    try: os.remove(self.current_audio_file)
                    except OSError: pass

    def posicion_ms(self):
        """
        Milisegundos ya reproducidos de la frase actual, o -1 si no hay ninguna.

        Es lo que se compara contra los tiempos de cada palabra para encender
        el texto justo cuando suena.
        """
        if not self.is_speaking:
            return -1
        try:
            posicion = pygame.mixer.music.get_pos()
        except Exception:
            return -1
        return posicion if posicion >= 0 else -1

    def shutdown(self):
        """Detiene el event loop persistente de TTS de forma limpia (llamar al apagar KALIX)."""
        if self._tts_loop.is_running():
            self._tts_loop.call_soon_threadsafe(self._tts_loop.stop)
        self._tts_loop_thread.join(timeout=2)

        # Soltar el dispositivo de salida. Sin esto, un reinicio de KALIX
        # (que no es un proceso nuevo) se encuentra el mixer ya tomado.
        try:
            pygame.mixer.quit()
        except Exception:
            pass

        # Los MP3 que quedaran a medio camino. El barrido del arranque los
        # cazaría igual, pero solo si el próximo KALIX arranca desde esta
        # misma carpeta, y eso no está garantizado.
        for archivo in glob.glob("kalix_temp_*.mp3"):
            try:
                os.remove(archivo)
            except OSError:
                pass

    def stop_audio(self):
        """
        Corta la voz de KALIX al instante.

        Se puede llamar desde cualquier hilo y en cualquier momento: si el
        audio todavía se está generando (aún no suena nada), el contador de
        cortes hace que esa frase ya no llegue a reproducirse.
        """
        # Lo primero, y pase lo que pase con el mixer: es la señal que mira
        # speak_blocking() para no reproducir una frase ya cortada.
        self._corte_id += 1
        self.is_speaking = False
        self.speech_end_time = time.time()

        try:
            if pygame.mixer.music.get_busy():
                pygame.mixer.music.stop()
        except pygame.error:
            # El mixer puede no estar inicializado (o ya cerrado, durante el
            # apagado). No es motivo para dejar a KALIX sin poder callarse.
            return

        # Soltamos el archivo si se interrumpe
        try:
            pygame.mixer.music.unload()
        except AttributeError:
            pass

    # ==========================================================
    # 🎧 RECONOCIMIENTO DE VOZ (FASE 8.4)
    # ==========================================================
    #: Anchura de la búsqueda de Whisper. Es el ajuste que más cambia la
    #: calidad de la transcripción por lo poco que cuesta en una frase corta.
    WHISPER_BEAM = 5

    # Aquí había un `initial_prompt` con un ejemplo de órdenes ("abre
    # Spotify, busca en YouTube, pon Chrome...") para empujar al modelo
    # hacia los nombres propios que salen a diario. Se quitó porque
    # empeoraba justo lo que venía a arreglar.
    #
    # Medido sobre 36 órdenes cortas en dos voces y tres niveles de ruido:
    #
    #     con el prompt      20/36 disparan la orden correcta
    #     sin el prompt      26/36
    #
    # Un 30% de mejora relativa por quitarlo, y sin coste en las frases
    # largas (5/12 en ambos casos). El motivo es que con un audio de un
    # segundo la evidencia acústica es escasa y el prior manda: el prompt
    # sesgaba hacia un vocabulario que no contenía "apágate" ni "cancelar",
    # que son precisamente las que fallaban.
    #
    # Sesgar hacia las órdenes SÍ funciona, pero con `hotwords` y solo en
    # una segunda pasada: aplicado a todo, hunde el dictado libre (0/12).

    def _cargar_whisper(self):
        """
        Carga el modelo la primera vez que hace falta, no al arrancar.

        Tarda unos segundos y ocupa memoria; si el usuario tiene puesto
        Google no hay por qué pagar ese precio. Devuelve None si no se
        puede, y quien llame se apaña con el motor de respaldo.
        """
        if self._whisper is not None:
            return self._whisper

        with self._whisper_lock:
            if self._whisper is not None:  # otro hilo llegó primero
                return self._whisper
            try:
                from faster_whisper import WhisperModel
                print(f"[VOZ] 🧠 Cargando Whisper '{self.whisper_modelo}' "
                      f"({self.whisper_computo})...")
                self._whisper = WhisperModel(
                    self.whisper_modelo,
                    device="cpu",
                    compute_type=self.whisper_computo,
                )
                print("[VOZ] ✅ Whisper listo. El audio ya no sale de este equipo.")
            except Exception as e:
                print(f"[VOZ] ⚠️ No pude cargar Whisper ({e}). "
                      f"Sigo con el motor de Google.")
                self._whisper_roto = True
        return self._whisper

    #: Whisper puntúa y escribe con mayúsculas: devuelve "¿Qué hora es?"
    #: donde Google devolvía "qué hora es". Para las intenciones de tipo
    #: "contiene" da igual, pero las de modo exacto comparan la frase
    #: entera y "cancela." con punto no casa con "cancela". El "¿" inicial
    #: rompe además las que miran el principio. Se recortan los bordes.
    PUNTUACION_DE_BORDE = " \t\n¿¡?!.,;:…\"'«»"

    @classmethod
    def normalizar_transcripcion(cls, texto):
        """Deja el texto como lo entregaba el motor anterior."""
        if not texto:
            return ""
        return " ".join(texto.split()).strip(cls.PUNTUACION_DE_BORDE)

    #: Hasta cuántas palabras cuenta como "orden corta" para reintentar con
    #: el vocabulario. Por encima de esto es dictado libre, y ahí sesgar
    #: hacia las órdenes destroza la transcripción (medido: 0 de 12).
    MAX_PALABRAS_SEGUNDA_PASADA = 4

    def _merece_segunda_pasada(self, texto):
        """
        ¿Vale la pena releer este audio sesgando hacia las órdenes?

        Solo si se cumplen las tres cosas: que haya texto, que sea corto, y
        que KALIX NO haya entendido nada con él. Es decir, solo en el caso
        en el que la alternativa era mandarlo al chat con la IA — que cuesta
        segundos y una llamada de red, bastante más que una relectura.

        Si no hay quien compruebe (nadie configuró el resolutor), no hay
        segunda pasada: sin saber si la primera acertó, releer sería tirar
        una moneda.
        """
        if not texto or not texto.strip():
            return False
        if self.comprobar_orden is None or not self.hotwords_ordenes:
            return False
        if len(texto.split()) > self.MAX_PALABRAS_SEGUNDA_PASADA:
            return False
        try:
            return not self.comprobar_orden(texto)
        except Exception:
            return False

    def _pasada_whisper(self, modelo, muestras, hotwords=None):
        """Una lectura del audio. `hotwords` sesga hacia esas palabras."""
        segmentos, _ = modelo.transcribe(
            muestras,
            language="es",
            task="transcribe",
            # beam_size=1 (búsqueda voraz) era lo que destrozaba las frases
            # largas: "cómo está el clima en Osaka, Japón" salía como "cómo
            # está el jabón". Sin búsqueda, el modelo se queda con la primera
            # palabra que le encaja y arrastra el error al resto de la frase.
            # Con 5 hay marcha atrás, y en una orden de tres segundos el
            # coste no se nota.
            beam_size=self.WHISPER_BEAM,
            # Temperatura fija a 0: decodificación determinista.
            #
            # Antes había una lista de reintentos [0, 0.2, 0.4, 0.6] con la
            # idea de reintentar cuando la confianza fuera baja. Se midió y
            # NO se dispara nunca con estas órdenes: los resultados con y sin
            # ella son idénticos, fallo por fallo, y ocho pasadas del mismo
            # audio dan siempre lo mismo.
            #
            # Se deja en 0 explícito porque el determinismo importa: si una
            # orden falla, falla siempre igual y se puede medir y arreglar.
            # Con muestreo aleatorio el mismo audio daría respuestas
            # distintas y no habría nada que depurar.
            temperature=0.0,
            condition_on_previous_text=False,  # si no, se inventa continuaciones
            vad_filter=True,        # descarta los silencios del principio
            # El VAD por defecto exige 2 segundos de silencio para cerrar un
            # tramo y no deja margen a los lados: con eso, una sílaba floja
            # al principio o al final del comando ("...en Osaka") se descarta
            # como si fuera ruido. Estos valores cortan lo que sobra sin
            # comerse los bordes de la voz. (Quitar el VAD del todo se probó
            # y sale peor: 25/36 contra 26/36.)
            vad_parameters=dict(min_silence_duration_ms=300,
                                speech_pad_ms=250),
            no_speech_threshold=0.6,
            # Solo en la segunda pasada. Aplicado siempre hunde el dictado
            # libre: 0 de 12 frases largas correctas.
            **({"hotwords": hotwords} if hotwords else {}),
        )
        return self.normalizar_transcripcion(
            " ".join(s.text for s in segmentos))

    def _transcribir_con_whisper(self, audio):
        """
        Transcribe en local. Devuelve None si no se pudo (para que quien
        llame decida si recurre a Google).

        Puede leer el audio DOS veces. La segunda, sesgando hacia el
        vocabulario de órdenes, y solo cuando la primera devolvió algo
        corto que KALIX no entendió. Ver _merece_segunda_pasada().
        """
        modelo = self._cargar_whisper()
        if modelo is None:
            return None

        try:
            import numpy as np

            # SpeechRecognition entrega PCM; Whisper quiere float32 a 16 kHz.
            # Se convierte aquí en vez de pasar por un WAV en disco: son unas
            # décimas de segundo en cada orden y se notan al hablar.
            crudo = audio.get_raw_data(convert_rate=16000, convert_width=2)
            muestras = np.frombuffer(crudo, dtype=np.int16).astype(np.float32) / 32768.0

            texto = self._pasada_whisper(modelo, muestras)

            if self._merece_segunda_pasada(texto):
                # El mismo audio, releído con el vocabulario delante.
                segundo = self._pasada_whisper(
                    modelo, muestras, hotwords=self.hotwords_ordenes)
                # Solo se acepta si AHORA sí se entiende. La segunda lectura
                # puede ascender algo que no se entendía a una orden, nunca
                # cambiar algo que ya funcionaba: así el dictado libre no
                # corre ningún riesgo.
                if segundo and self.comprobar_orden(segundo):
                    print(f"[VOZ] 🔁 '{texto}' no se entendía; "
                          f"releído con el vocabulario: '{segundo}'")
                    return segundo

            return texto
        except Exception as e:
            print(f"[VOZ] ⚠️ Whisper falló al transcribir ({e}).")
            return None

    def _transcribir(self, audio):
        """
        Convierte audio en texto con el motor configurado.

        Whisper es el predeterminado, pero nunca deja a KALIX mudo: si el
        modelo no carga o la transcripción falla, se recurre a Google.
        Google, en cambio, no tiene respaldo: si no hay internet no hay
        nada que hacer, y es justamente lo que Whisper viene a arreglar.
        """
        if self.motor_stt == "whisper" and not self._whisper_roto:
            texto = self._transcribir_con_whisper(audio)
            if texto is not None:
                return texto

        return self.recognizer.recognize_google(audio, language="es-ES")

    # ==========================================================
    # 👂 PALABRA DE ACTIVACIÓN (FASE 8.5)
    # ==========================================================
    def _aplicar_palabra_clave(self, config):
        """
        Monta o desmonta la puerta según el Panel de Control.

        El detector se crea aquí pero su modelo se carga en la primera
        escucha, igual que Whisper: pulsar Guardar no debe congelar la
        ventana de ajustes mientras se descarga un modelo.
        """
        activa = bool(config.get("Voice", "palabra_clave_activa"))
        modelo = config.get("Voice", "palabra_clave_modelo") or "hey_jarvis"
        umbral = float(config.get("Voice", "palabra_clave_umbral") or 0.5)
        umbral_vad = float(config.get("Voice", "palabra_clave_vad") or 0.5)

        self.palabra_clave_activa = activa
        if not activa:
            self._detector_palabra = None
            return

        actual = self._detector_palabra
        if (actual is None or actual.modelo != modelo
                or actual.umbral != umbral or actual.umbral_vad != umbral_vad):
            self._detector_palabra = wake_word.DetectorPalabraClave(
                modelo=modelo, umbral=umbral, umbral_vad=umbral_vad)


    def _esperar_palabra_clave(self, source, limite_segundos=1.0):
        """
        Retiene el micrófono hasta oír la palabra, o hasta agotar el plazo.

        El plazo es corto a propósito: quien llama está en un bucle que
        vigila si KALIX sigue vivo, y con una espera larga tardaría todo
        eso en enterarse de que hay que apagarse.

        Devuelve True si se puede pasar al reconocimiento.
        """
        if not self.palabra_clave_activa:
            return True

        detector = self._detector_palabra
        if detector is None or not detector.disponible:
            return True  # sin detector no hay puerta; mejor eso que sordo

        fin = time.time() + limite_segundos
        while time.time() < fin:
            try:
                fotograma = source.stream.read(wake_word.MUESTRAS_POR_FOTOGRAMA)
            except Exception:
                return True  # si no se puede leer, no se bloquea la escucha

            if detector.escuchar(fotograma):
                detector.reiniciar()
                # Si estaba hablando, decir la palabra es pedirle que calle.
                if self.is_speaking:
                    self.stop_audio()
                print("[PALABRA CLAVE] 🟢 Despierto.")
                return True

        return False

    def listen(self, continuous=False):
        """
        Escucha una frase y la devuelve transcrita, o "" si no hubo nada.

        Mientras KALIX habla el micrófono sigue abierto (full-duplex): eso
        es lo que permite interrumpirlo. Lo que se oye entonces se contrasta
        contra el guion que está diciendo, y si no es su propio eco, se le
        manda callar en el acto y la orden sale hacia la cola.
        """
        with self.microphone as source:
            # La puerta va antes de todo: si no ha sonado la palabra, no se
            # graba ni se transcribe nada.
            if not self._esperar_palabra_clave(source):
                return ""
            if not continuous:
                self.recognizer.adjust_for_ambient_noise(source, duration=0.5)

            # Foto del estado ANTES de grabar: es el que decide cómo hay que
            # escuchar. Mirarlo otra vez después de transcribir daría una
            # respuesta distinta -para entonces KALIX ya pudo terminar- y
            # las dos mitades de la decisión dejarían de encajar.
            hablando = self.is_speaking
            umbral_normal = self.recognizer.energy_threshold
            if hablando:
                self.recognizer.energy_threshold = (
                    umbral_normal * self.UMBRAL_MULTIPLICADOR_HABLANDO)

            try:
                audio = self.recognizer.listen(
                    source, timeout=1,
                    phrase_time_limit=(self.SEGUNDOS_DE_FRASE_HABLANDO if hablando
                                       else self.SEGUNDOS_DE_FRASE_NORMAL))
            except sr.WaitTimeoutError:
                return ""
            except Exception:
                return ""
            finally:
                # Solo se restaura si lo tocamos nosotros. Restaurarlo
                # siempre tiraba a la basura, en cada vuelta del bucle, la
                # calibración que el propio reconocedor va aprendiendo del
                # ruido de la habitación cuando el umbral está en automático.
                if hablando:
                    self.recognizer.energy_threshold = umbral_normal

            try:
                texto = self._transcribir(audio)
            except sr.UnknownValueError:
                return ""
            except Exception:
                return ""

        if not texto or not texto.strip():
            return ""

        # ==========================================
        # FILTRO ANTI-ECO
        # ==========================================
        # La ventana de gracia cubre el rato posterior a la frase: los
        # parlantes dejan de sonar antes de que la habitación se calle.
        en_gracia = (time.time() - self.speech_end_time) < self._ventana_gracia

        if hablando or self.is_speaking or en_gracia:
            contencion = (self.CONTENCION_ECO_HABLANDO
                          if (hablando or self.is_speaking)
                          else self.CONTENCION_ECO_GRACIA)
            if self._es_eco(texto, self.last_speech_text, contencion):
                return ""

            # No es eco: el usuario está hablando encima. Callar es lo
            # primero, antes incluso de devolver la orden, para que el
            # corte se note ya y no cuando el comando termine de ejecutarse.
            if self.is_speaking:
                self.stop_audio()

        return texto.lower()