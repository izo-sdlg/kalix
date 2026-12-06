import os
import asyncio
import collections
import edge_tts
import pygame
import speech_recognition as sr
import time
import re
import uuid  # <--- NUEVO: Para generar nombres de archivo únicos
import threading # NUEVO: Para evitar colisiones de voz
import glob      # NUEVO: Para encontrar archivos basura
from concurrent.futures import CancelledError

import wake_word  # FASE 8.5: palabra de activación en local
import kalix_console  # noqa: F401  (blinda los print() con emoji en consolas cp1252)
from kalix_paths import data_path
from voz_local import DANIELA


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


def es_frase_de_corte(texto):
    """¿Esto significa «calla», sin más?"""
    return (texto or "").lower().strip(" .,;:¿?¡!") in FRASES_DE_CORTE


def _duracion_de(audio):
    """
    Segundos de audio que trae una captura de speech_recognition.

    Hace falta para saber CUÁNDO se grabó, no solo cuándo terminó de
    transcribirse. Si el objeto no trae los datos esperados se devuelve 0:
    quien llama se queda con una captura de duración cero, que es lo más
    conservador -se trata como si hubiera ocurrido toda al final-.
    """
    try:
        muestras = len(audio.frame_data) / float(audio.sample_width)
        return muestras / float(audio.sample_rate)
    except Exception:
        return 0.0


class TextoEscuchado(str):
    """Texto compatible con str que conserva si la captura interrumpió voz.

    listen calla antes de devolver. Sin esta evidencia, el despachador ve
    is_speaking=False y puede olvidar invalidar la respuesta anterior.
    """
    def __new__(cls, texto, interrumpio=False):
        instancia = super().__new__(cls, texto)
        instancia.interrumpio = bool(interrumpio)
        return instancia


class TranscripcionWhisper(str):
    def __new__(cls, texto, confianza=None):
        instancia = super().__new__(cls, texto)
        instancia.confianza = confianza
        return instancia


class VoiceEngine:
    # El producto conserva pygame. Las sondas pueden inyectar una salida
    # duplex que comparte reloj y referencia con el micrófono.
    salida_audio = None
    al_interrumpir_palabra = None
    aviso_de_voz = None
    voz_respaldo_activa = False

    def _salida_de_audio(self):
        return self.salida_audio if self.salida_audio is not None else pygame.mixer.music

    TIMEOUT_RECONOCIMIENTO = 10.0
    TTS_ESPERA_INICIAL = 1.25
    TTS_ESPERA_ENTRE_BLOQUES = 2.0
    TTS_PAUSA_TRAS_FALLO = 120.0
    _tts_reintentar_desde = 0.0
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

    #: El umbral que el usuario fijó a mano en el Panel, o 0 si lo dejó en
    #: "Automático". Va a nivel de CLASE por el mismo motivo que los dos de
    #: arriba, y aquí importa más: lo consulta listen(), que es el camino
    #: por el que pasa absolutamente todo lo que KALIX oye.
    umbral_manual = 0

    #: Estado del fusible anti-bucle. También a nivel de clase: listen() lo
    #: consulta en cada vuelta y un motor construido con __new__ -la
    #: herramienta de medida hace eso- se quedaría sin él.
    fusible_saltado = False

    #: A dónde se avisa cuando salta. Lo rellena quien tenga una consola
    #: donde escribir (NeuralThread); si nadie lo hace, se imprime.
    aviso_de_bucle = None

    #: Tope de captura de una frase. Corto mientras KALIX habla: su voz no
    #: deja silencios, así que sin tope la grabación llegaría al máximo
    #: SIEMPRE y ese es el rato exacto que KALIX pasa sordo. Largo el
    #: resto del tiempo, para no partir por la mitad una orden extensa.
    SEGUNDOS_DE_FRASE_HABLANDO = 4
    SEGUNDOS_DE_FRASE_NORMAL = 12

    # Catálogo de voces neuronales en español (Microsoft Edge TTS).
    # Se usa como respaldo offline del listado en vivo de listar_voces().
    VOCES_ES = [
        DANIELA,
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
        for archivo in glob.glob(data_path("kalix_temp_*.mp3")):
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
        self.recognizer.operation_timeout = self.TIMEOUT_RECONOCIMIENTO
        self._escucha_cancelada = threading.Event()
        self.microphone = sr.Microphone()

        # FASE 8.4: reconocimiento en local. El modelo se carga la primera
        # vez que se usa, no aquí: tarda segundos y ocupa memoria.
        self.motor_stt = "whisper"
        self.whisper_modelo = "small"
        self.whisper_computo = "int8"
        self.whisper_hilos = 0  # 0 = valor por defecto de faster-whisper (4)
        self._whisper = None
        self._whisper_lock = threading.Lock()
        self._whisper_config_lock = threading.Lock()
        self._whisper_generacion = 0
        self._whisper_roto = False  # si falla una vez, no se reintenta en bucle

        # FASE 8.5: puerta de la palabra de activación. Apagada por defecto:
        # encenderla cambia cómo se le habla a KALIX y eso lo decide el
        # usuario, no una actualización.
        self.palabra_clave_activa = False
        self._detector_palabra = None
        self._palabra_por_texto = False
        self._palabra_hasta = 0.0

        # Aplicamos las preferencias del usuario (si las hay)
        if config is not None:
            self.aplicar_config(config)

        self.is_speaking = False
        self.is_playing = False  # solo True entre play() y el fin de reproducción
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

        # Lo dicho recientemente: (t_inicio, t_fin, texto, gracia). Es
        # contra esto -y no contra la última frase suelta- contra lo que se
        # contrasta cada captura. Ver _lo_que_sonaba().
        self._dicho = collections.deque(maxlen=self.FRASES_RECORDADAS)

        # Cuenta del fusible: capturas seguidas nacidas dentro de la propia
        # voz. Una sola captura nacida en silencio la pone a cero.
        self._sospechas = 0
        self._ultima_sospecha = 0.0
        
        # 🔒 EL CANDADO: Evita que dos voces se superpongan
        self._audio_lock = threading.Lock()
        self._tts_state_lock = threading.Lock()
        self._tts_future = None
        self._cerrado = False

        from audio_duplex_config import opciones_para_producto
        opciones_duplex = opciones_para_producto(config)
        if opciones_duplex:
            self.activar_duplex_experimental(**opciones_duplex)

        # FIX #14: antes, cada speak_blocking() llamaba asyncio.run(...), que crea
        # Y DESTRUYE un event loop nuevo en cada frase. Es costoso y puede chocar con
        # el loop de eventos de PyQt6. Ahora mantenemos UN solo loop vivo, corriendo
        # para siempre en su propio hilo daemon, y le mandamos las corutinas con
        # run_coroutine_threadsafe() -- se reutiliza en cada llamada.
        self._tts_loop = asyncio.new_event_loop()
        self._tts_loop_thread = threading.Thread(target=self._ejecutar_loop_tts, daemon=True)
        self._tts_loop_thread.start()
        if self.habilitada and self.voz_neuronal == DANIELA:
            threading.Thread(target=self._preparar_daniela, daemon=True).start()

    @staticmethod
    def _preparar_daniela():
        from voz_local import preparar_daniela

        try:
            preparar_daniela()
        except Exception as error:
            print(f"[VOZ] No pude preparar Daniela ({type(error).__name__}).")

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
            self.umbral_manual = umbral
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
            try:
                hilos = max(0, int(config.get("Voice", "whisper_hilos") or 0))
            except (TypeError, ValueError):
                hilos = 0

            # Este lock solo protege preferencias/publicación, nunca la
            # descarga: guardar ajustes no espera a que termine la carga.
            with self._whisper_config_lock:
                actual_hilos = int(getattr(self, "whisper_hilos", 0) or 0)
                if (modelo, computo, hilos) != (self.whisper_modelo, self.whisper_computo, actual_hilos):
                    self._whisper_generacion += 1
                    self._whisper = None
                    self._whisper_roto = False
                self.motor_stt = motor
                self.whisper_modelo = modelo
                self.whisper_computo = computo
                self.whisper_hilos = hilos

            self._aplicar_palabra_clave(config)
        except Exception as e:
            print(f"[VOICE ENGINE] ⚠️ No pude aplicar la configuración de voz: {e}")

    def activar_duplex_experimental(self, biblioteca, stt_pareado=True, directorio_registro=None):
        """Activación antes de escuchar; un dueño para salida, STT y orbe."""
        import sys
        from pathlib import Path
        if self.salida_audio is not None:
            raise RuntimeError("Ya hay un dueño duplex de audio")
        sys.path.insert(0, str(Path(biblioteca).resolve()))
        from audio_duplex_aislado import AudioDuplexAislado
        from audio_duplex_experimental import FuenteDuplex
        opciones = {"indice_microfono": self.mic_index}
        if directorio_registro is not None:
            if Path(directorio_registro).exists():
                raise ValueError("La carpeta de audio ya existe")
            opciones["directorio_registro"] = directorio_registro
        motor = AudioDuplexAislado(**opciones)
        self.salida_audio = motor
        self.microphone = FuenteDuplex(motor)
        self.stt_duplex_crudo_experimental = bool(stt_pareado)
        self.UMBRAL_MULTIPLICADOR_HABLANDO = 1.
        self.SEGUNDOS_DE_FRASE_HABLANDO = self.SEGUNDOS_DE_FRASE_NORMAL
        pygame.mixer.quit()
        print("[VOZ] Anti-eco continuo: audio aislado, entrada residual y STT pareado.")

    def seleccionar_microfono(self, indice):
        """
        Cambia el micrófono de entrada. indice=-1 usa el predeterminado de Windows.
        Si el índice ya no existe (desconectaste el micro), se vuelve al default
        en vez de dejar a KALIX sordo.
        """
        if self.salida_audio is not None:
            solicitado = None if indice is None or indice < 0 else indice
            if solicitado != self.mic_index:
                print("[VOZ] Con AEC experimental, el nuevo micrófono se aplicará al reiniciar.")
                return False
            return True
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

    def _aplicar_suelo_de_umbral(self):
        """
        Impide que el modo automático baje del mínimo. Devuelve el umbral
        que queda en vigor.

        Por qué hace falta un suelo
        ---------------------------
        Con el umbral en "Automático", quien decide el número no es la
        calibración del arranque: es `adjust_for_ambient_noise()` PRIMERO y
        luego el ajuste dinámico de speech_recognition, que en cada escucha
        arrastra el umbral hacia `ruido_de_la_sala * 1.5`
        (`speech_recognition/__init__.py:505`). Converge en un segundo, así
        que un valor puesto solo al arrancar se borra enseguida: por eso hay
        que aplicarlo en CADA escucha y no una vez.

        Y el número al que converge en una habitación callada es demasiado
        bajo. Medido en este equipo, tres sesiones: 187, 169 y 179. Con ese
        umbral el eco de los propios altavoces dispara la grabación, y de
        ahí sale el bucle -KALIX se oye, se transcribe mal a sí mismo, y se
        contesta-. Con el umbral respetado a 500 desapareció entero:
        2,9 falsos comandos por minuto pasaron a 0, y las 3 de 6 frases que
        se cortaban solas pasaron a 0 de 6. Está en PLAN_ANTIECO.md.

        Por qué solo en automático
        --------------------------
        Un número puesto a mano es una decisión del usuario y se respeta,
        aunque sea bajo. Además ahí el ajuste dinámico está apagado, así
        que no se mueve solo y no hay nada de lo que protegerlo.
        """
        if self.umbral_manual > 0:
            return self.recognizer.energy_threshold
        if self.recognizer.energy_threshold < self.UMBRAL_SOSPECHOSO:
            self.recognizer.energy_threshold = self.UMBRAL_SOSPECHOSO
        return self.recognizer.energy_threshold

    def calibrar_entorno(self, segundos=1.0):
        """
        Prepara el umbral de escucha para la sesión.

        Se llama una vez al arrancar. Devuelve (calibrado, medido, efectivo)
        para que quien llame pueda DECIRLO: un umbral que cambia a espaldas
        del usuario es justo lo que causó el problema que esto arregla.

        Antes, el arranque calibraba SIEMPRE. Y `adjust_for_ambient_noise()`
        escribe `energy_threshold` sin mirar si el ajuste dinámico está
        apagado, así que se llevaba por delante el número que el usuario
        había puesto en el Panel de Control: con 500 puesto, KALIX escuchaba
        con 187. El Panel prometía un ajuste que no se aplicaba, y encima el
        aviso de "umbral bajo" callaba precisamente en ese caso, porque daba
        por hecho que un valor manual se respetaba.
        """
        if self.umbral_manual > 0:
            return False, None, float(self.recognizer.energy_threshold)

        with self.microphone as fuente:
            self.recognizer.adjust_for_ambient_noise(fuente, duration=segundos)
        medido = float(self.recognizer.energy_threshold)
        return True, medido, float(self._aplicar_suelo_de_umbral())

    #: Lo que dice al calibrarse contra sí mismo. Tiene que durar lo
    #: suficiente para que el eco se estabilice -unos segundos- y sonar
    #: como una respuesta normal: si dijera una sola palabra se mediría el
    #: eco de un pico, no el de una frase.
    FRASE_DE_CALIBRACION = (
        "Voy a hablar unos segundos para medir cuánto me oigo a mí mismo "
        "por tu micrófono. No hace falta que digas nada: quédate en "
        "silencio hasta que termine y te digo el número que sale."
    )

    #: Cuánto se recorta el eco medido para proponer el umbral.
    #:
    #: No es un margen de seguridad al uso, es una división: la puerta que
    #: el sonido tiene que cruzar MIENTRAS KALIX habla no es el umbral,
    #: es umbral * UMBRAL_MULTIPLICADOR_HABLANDO. Con 0.75, esa puerta
    #: queda en eco * 1.5, o sea un 50% por encima del eco medido, y el
    #: umbral en reposo se queda por debajo del eco -que da igual, porque
    #: en reposo no hay eco-.
    #:
    #: Poner aquí el eco entero saldría caro por el otro lado: subiría el
    #: umbral en reposo hasta el nivel de los altavoces y habría que
    #: hablarle fuerte incluso con KALIX callado.
    MARGEN_SOBRE_EL_ECO = 0.75

    #: Percentil del eco que se toma como "su nivel". No el máximo: un
    #: chasquido o una sílaba fuerte lo dispararían y el umbral saldría
    #: alto de más para siempre.
    PERCENTIL_DEL_ECO = 90

    #: Cuánto se espera a que el MP3 esté generado y empiece a sonar.
    #: Generoso a propósito: depende de la red, y quedarse corto haría
    #: creer que no hay altavoces cuando lo que hay es una conexión lenta.
    SEGUNDOS_ESPERANDO_A_SONAR = 20.0

    def calibrar_contra_mi_voz(self, frase=None, segundos_de_ruido=1.0,
                               espera_maxima=None):
        """
        Mide cuánto se oye KALIX a sí mismo y propone el umbral que le toca.

        Por qué existe
        --------------
        Todo lo demás calibra contra el SILENCIO de la habitación, y el
        silencio no es lo que hay que superar: lo que hay que superar es el
        eco de los propios altavoces. Medir una cosa para protegerse de la
        otra obliga a adivinar la distancia entre las dos, y esa distancia
        es el suelo de 300 que hay hoy — un número inventado que funciona
        en esta sala y nadie sabe si funciona en la siguiente.

        Aquí no se adivina nada: KALIX habla, se escucha, y el número sale
        de lo que de verdad le vuelve por el micrófono. Y se readapta si
        cambias de altavoces, de sala o de volumen, que es justo lo que la
        defensa de nivel no sabe hacer sola (ver PLAN_ANTIECO.md).

        Devuelve {"ruido", "eco", "propuesto"}. Las excepciones se
        propagan: quien llama tiene que poder decir POR QUÉ no se pudo.
        """
        import audioop

        if not self.habilitada:
            raise RuntimeError(
                "la voz está desactivada, así que no hay eco que medir")

        frase = frase or self.FRASE_DE_CALIBRACION
        niveles = []

        with self.microphone as fuente:
            ancho = fuente.SAMPLE_WIDTH
            ruido = self._medir_nivel(fuente, ancho, segundos=segundos_de_ruido)

            hilo = threading.Thread(target=self.speak_blocking, args=(frase,),
                                    daemon=True)
            hilo.start()

            # A que empiece a sonar de verdad: entre el encargo y el primer
            # sonido está la generación del MP3, que depende de la red.
            plazo = time.time() + (espera_maxima
                                   if espera_maxima is not None
                                   else self.SEGUNDOS_ESPERANDO_A_SONAR)
            while not self.is_playing and hilo.is_alive() and time.time() < plazo:
                time.sleep(0.05)

            while self.is_playing:
                try:
                    trozo = fuente.stream.read(fuente.CHUNK)
                except Exception:
                    break
                if not self.is_playing:
                    break  # el último read pudo cruzar el fin de la frase
                niveles.append(audioop.rms(trozo, ancho))

            if not niveles and hilo.is_alive():
                self.stop_audio()

            hilo.join(timeout=5)

        if not niveles:
            raise RuntimeError(
                "no llegué a sonar, así que no pude medir mi propio eco")

        niveles.sort()
        posicion = int(len(niveles) * self.PERCENTIL_DEL_ECO / 100)
        eco = float(niveles[min(posicion, len(niveles) - 1)])

        propuesto = max(eco * self.MARGEN_SOBRE_EL_ECO,
                        ruido * 1.5,
                        float(self.UMBRAL_SOSPECHOSO))
        return {"ruido": ruido, "eco": eco, "propuesto": int(propuesto)}

    @staticmethod
    def _medir_nivel(fuente, ancho, segundos=1.0):
        """El nivel medio de lo que entra ahora mismo, en la escala del umbral."""
        import audioop

        lecturas = []
        fin = time.time() + segundos
        while time.time() < fin:
            try:
                lecturas.append(audioop.rms(fuente.stream.read(fuente.CHUNK),
                                            ancho))
            except Exception:
                break
        return (sum(lecturas) / len(lecturas)) if lecturas else 0.0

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

    def _nuevo_communicate(self, text, opciones_voz=None):
        """
        Crea el generador de voz. `boundary="WordBoundary"` es lo que hace que
        el servicio nos mande un evento por CADA PALABRA en vez de uno por
        frase (que es el valor por defecto). Sin eso no hay karaoke posible.
        """
        voz, rate, volume = opciones_voz or (
            self.voz_neuronal, self.tts_rate, self.tts_volume)
        return edge_tts.Communicate(
            text, voz, rate=self._formato_porcentaje(rate),
            volume=self._formato_porcentaje(volume), boundary="WordBoundary")

    async def _generate_audio(self, text, filepath, opciones_voz=None):
        """Genera el audio y sus marcas de palabra, con respaldo local rápido."""
        from voz_local import generar_audio_local, generar_daniela

        voz, rate, volume = opciones_voz or (self.voz_neuronal, self.tts_rate, self.tts_volume)
        if voz == DANIELA:
            try:
                await self._generar_archivo_local(generar_daniela, text, filepath, rate, volume)
            except Exception as error:
                print(f"[VOZ] Daniela no está disponible ({type(error).__name__}).")
            else:
                self.voz_respaldo_activa = False
                return []
        elif time.monotonic() >= self._tts_reintentar_desde:
            try:
                palabras = await self._generar_voz_neuronal(text, filepath, opciones_voz)
            except Exception:
                self._tts_reintentar_desde = time.monotonic() + self.TTS_PAUSA_TRAS_FALLO
            else:
                self.voz_respaldo_activa = False
                return palabras

        nombre = await self._generar_archivo_local(generar_audio_local, text, filepath, rate, volume)
        if not self.voz_respaldo_activa:
            self._avisar_voz(f"[VOZ] Usando voz de respaldo: {nombre} (voz local de Windows).")
        self.voz_respaldo_activa = True
        return []

    @staticmethod
    async def _generar_archivo_local(generar, text, filepath, rate, volume):
        tarea = asyncio.create_task(asyncio.to_thread(
            generar, text, filepath, rate, volume))
        try:
            return await asyncio.shield(tarea)
        except asyncio.CancelledError:
            # El hilo COM debe cerrar el archivo antes de retirarlo.
            try:
                await tarea
            finally:
                try:
                    os.remove(filepath)
                except OSError:
                    pass
            raise
    async def _generar_voz_neuronal(self, text, filepath, opciones_voz):
        palabras = []
        reloj = asyncio.get_running_loop()
        communicate = self._nuevo_communicate(text, opciones_voz=opciones_voz)
        with open(filepath, "wb") as salida:
            async with asyncio.timeout(self.TTS_ESPERA_INICIAL) as plazo:
                async for trozo in communicate.stream():
                    tipo = trozo.get("type")
                    if tipo == "audio" and trozo.get("data"):
                        salida.write(trozo["data"])
                        plazo.reschedule(reloj.time() + self.TTS_ESPERA_ENTRE_BLOQUES)
                    elif tipo == "WordBoundary":
                        palabras.append({
                            "texto": trozo.get("text", ""),
                            "inicio_ms": float(trozo.get("offset", 0)) / 10000.0,
                            "duracion_ms": float(trozo.get("duration", 0)) / 10000.0,
                        })
            if not salida.tell():
                raise ValueError("el servicio no devolvió audio")
        return palabras

    def _avisar_voz(self, mensaje):
        print(mensaje)
        if self.aviso_de_voz is not None:
            self.aviso_de_voz(mensaje)

    def _limpiar_texto(self, texto):
        texto = texto.lower()
        for a, b in (("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u")):
            texto = texto.replace(a, b)
        texto = re.sub(r'[^\w\s]', '', texto)
        return texto

    # ==========================================================
    # 📼 LO QUE SONÓ, Y CUÁNDO (PLAN_ANTIECO, Fase 1.2)
    # ==========================================================
    #: Cuántas frases dichas se recuerdan. Con capturas de 12 s como
    #: máximo, cuatro sobran para cubrir cualquier solapamiento.
    FRASES_RECORDADAS = 6

    def _apuntar_lo_dicho(self, texto, sono_desde, sono_hasta, gracia):
        """Guarda una frase ya sonada, con sus horas y su gracia."""
        self._dicho.append((sono_desde, sono_hasta, texto, gracia))

    def _lo_que_sonaba(self, inicio, fin):
        """
        Qué decía KALIX mientras se grababa esto.

        Devuelve (sonando, en_gracia): dos listas de guiones. La primera
        son las frases que SONABAN durante la captura; la segunda, las que
        habían terminado hace poco y todavía pueden estar reverberando.

        Se mira el solapamiento real de dos intervalos en vez de una
        bandera booleana leída en un instante, que es lo que fallaba: la
        bandera se miraba antes de grabar (y KALIX podía empezar después) o
        después de transcribir (y para entonces podía haber terminado).
        """
        sonando, en_gracia = [], []
        vivo = self.is_speaking

        for t_ini, t_fin, texto, gracia in list(self._dicho):
            if inicio <= t_fin and fin >= t_ini:
                sonando.append(texto)
            elif inicio <= (t_fin + gracia) and fin >= t_fin:
                en_gracia.append(texto)

        # La frase que suena AHORA todavía no está en el registro: se
        # apunta al terminar. Si el micrófono estaba grabando mientras
        # empezaba, cuenta igual.
        if vivo and self.last_speech_text not in sonando:
            if fin >= self.speech_start_time:
                sonando.append(self.last_speech_text)

        return sonando, en_gracia

    # ==========================================================
    # 🔌 EL FUSIBLE (PLAN_ANTIECO, Fase 1.2)
    # ==========================================================
    #: Capturas seguidas nacidas dentro de la voz de KALIX que hacen
    #: saltar el fusible. Cinco y no dos: interrumpir varias veces
    #: seguidas es normal en una conversación; lo que no es normal es que
    #: NUNCA haya una captura nacida en silencio, y eso es justo lo que
    #: pasa en un bucle -no hay nadie hablando, solo KALIX y su eco-.
    CAPTURAS_PARA_EL_FUSIBLE = 5

    #: Sin sospechas durante este rato, la cuenta se olvida. Un bucle es
    #: continuo; cinco interrupciones repartidas en media hora no lo son.
    SEGUNDOS_QUE_OLVIDAN_LA_SOSPECHA = 120

    def _olvidar_sospechas(self):
        """
        Rompe la cadena.

        Lo llama `listen()` cuando una captura nace en SILENCIO, que es lo
        que un bucle no puede producir: si no hay nadie hablando, todo lo
        que se oye nace dentro de la voz de KALIX. Una sola captura limpia
        basta para volver a empezar de cero.
        """
        self._sospechas = 0

    def _fusible_deja_pasar(self, texto, sonando):
        """
        ¿Se deja pasar esta captura, habiendo sonado voz propia?

        El fusible no arregla el eco: garantiza que un bucle no pueda
        desbocarse. Las mediciones de PLAN_ANTIECO.md dejaron el bucle en
        cero, pero esa defensa es de nivel -depende de que el eco llegue
        por debajo del umbral- y nada en el código se entera si un día
        cambias de sala, de micrófono o subes el volumen de Windows. Esto
        es lo que se entera.

        Cuando salta, KALIX NO se queda sordo: mientras habla, solo
        atiende las frases de corte. Es la propiedad que no se puede
        perder -poder mandarle callar- y a la vez corta el bucle de raíz,
        porque su eco casi nunca se transcribe como "cállate".
        """
        # Las frases de corte pasan siempre, con fusible o sin él. Es la
        # única forma garantizada de callarlo.
        if es_frase_de_corte(texto):
            return True

        if self.fusible_saltado and sonando:
            return False

        if not sonando:
            return True

        ahora = time.time()
        if (ahora - self._ultima_sospecha) > self.SEGUNDOS_QUE_OLVIDAN_LA_SOSPECHA:
            self._sospechas = 0
        self._ultima_sospecha = ahora
        self._sospechas += 1

        if self._sospechas < self.CAPTURAS_PARA_EL_FUSIBLE:
            return True

        self.fusible_saltado = True
        self._avisar_del_fusible()
        return False

    def _avisar_del_fusible(self):
        """
        Lo dice por donde el usuario esté mirando.

        Callar esto sería repetir el error que hizo falta medir para
        encontrar: un cambio de comportamiento que no se atribuye a su
        causa. Quien avisa es NeuralThread, que tiene la consola; si nadie
        se ha suscrito, al menos queda en el log.
        """
        mensaje = (
            ">>> [MICRÓFONO] 🔁 Me estoy oyendo a mí mismo: cinco órdenes "
            "seguidas han salido de mi propia voz.\n"
            "    A partir de ahora, MIENTRAS HABLO solo atenderé «para», "
            "«cállate» o «cancela».\n"
            "    Cuando esté callado te escucho igual que siempre. Si esto "
            "te sorprende, sube el «Umbral de escucha» en el Panel de "
            "Control o baja el volumen de los altavoces.")
        try:
            if self.aviso_de_bucle is not None:
                self.aviso_de_bucle(mensaje)
                return
        except Exception:
            pass
        print(mensaje)

    def rearmar_fusible(self):
        """Vuelve a confiar en el filtro. Lo usa quien haya arreglado la causa."""
        self.fusible_saltado = False
        self._sospechas = 0
        self._ultima_sospecha = 0.0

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

        llamada, _ = wake_word.separar_llamada_kalix(escuchado)
        if llamada:
            escuchado = wake_word.normalizar_nombre_para_eco(escuchado)
            guion = wake_word.normalizar_nombre_para_eco(guion)

        oidas = self._limpiar_texto(escuchado).split()
        dichas = self._limpiar_texto(guion).split()
        if not oidas or not dichas:
            return False

        if len(oidas) >= 2 and " ".join(oidas) in " ".join(dichas):
            return True

        vocabulario = set(dichas)
        comunes = sum(1 for palabra in oidas if palabra in vocabulario)
        return (comunes / len(oidas)) >= contencion_minima

    def probar_voz(self, texto, voz, rate, volume):
        """Reproduce una muestra con opciones locales, sin cambiar preferencias."""
        self.speak_blocking(texto, opciones_voz=(voz, rate, volume), prueba=True)

    def speak_blocking(self, text, *, opciones_voz=None, prueba=False):
        """Convierte texto a voz bloqueando el hilo con archivos únicos y seguros."""
        if not text: return

        # FASE 3: respeta el interruptor "Habilitar respuesta por voz" del Panel
        # de Control. Antes esta preferencia se guardaba pero no la leía nadie,
        # así que KALIX seguía hablando aunque la desactivaras.
        if not prueba and not self.habilitada:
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
            if self._cerrado or self._corte_id != corte_al_encargar:
                return  # nos cortaron mientras esperábamos turno

            self.is_speaking = True
            self.speech_start_time = time.time()
            self.last_speech_text = text
            self.current_audio_file = data_path(f"kalix_temp_{uuid.uuid4().hex}.mp3")
            sono_desde = None  # se rellena cuando el audio arranca de verdad
            future = None
            opciones_voz = opciones_voz or (
                self.voz_neuronal, self.tts_rate, self.tts_volume)

            try:
                # Registrar el Future es atómico frente a callar/apagar.
                # Un corte anterior al registro tampoco deja un encargo vivo.
                with self._tts_state_lock:
                    if self._cerrado or self._corte_id != corte_al_encargar:
                        return
                    future = asyncio.run_coroutine_threadsafe(
                        self._generate_audio(text, self.current_audio_file,
                                             opciones_voz=opciones_voz), self._tts_loop)
                    self._tts_future = future
                palabras = future.result()  # bloquea este hilo hasta que el audio esté generado

                if self._corte_id != corte_al_encargar:
                    # Nos mandaron callar mientras se generaba el audio.
                    # Reproducirlo ahora sería empezar a hablar DESPUÉS de
                    # que el usuario ya nos interrumpiera.
                    return

                with self._tts_state_lock:
                    if self._cerrado or self._corte_id != corte_al_encargar:
                        return
                    # El corte y el comienzo de reproducción no se cruzan.
                    salida = self._salida_de_audio()
                    if self.salida_audio is None and (opciones_voz[0] == DANIELA or self.voz_respaldo_activa):
                        salida.load(self.current_audio_file, "wav")
                    else:
                        salida.load(self.current_audio_file)
                    salida.play()
                    sono_desde = time.time()
                    self.palabras = palabras or []
                    self.speech_id += 1
                    self.is_playing = True

                while self._salida_de_audio().get_busy() and self.is_speaking:
                    pygame.time.Clock().tick(10)

            except CancelledError:
                pass  # una interrupción o apagado es un resultado esperado
            except Exception as e:
                self._avisar_voz(f"[ERROR DE AUDIO]: {type(e).__name__}: {e}")

            finally:
                with self._tts_state_lock:
                    if self._tts_future is future:
                        self._tts_future = None
                self.is_speaking = False
                self.is_playing = False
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
                    # Al registro, con sus horas: una captura que solape
                    # con este tramo se contrastará contra ESTE guion,
                    # aunque para entonces ya se esté diciendo otro.
                    self._apuntar_lo_dicho(text, sono_desde,
                                           self.speech_end_time,
                                           self._ventana_gracia)

                try: self._salida_de_audio().unload()
                except (AttributeError, pygame.error): pass
                except Exception as error:
                    # El apagado puede cerrar el dueño IPC antes de que
                    # este hilo termine. Aun así debe borrar el MP3 temporal.
                    if not self._cerrado:
                        print(f"[VOZ] Error al liberar audio: {error}")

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
            posicion = self._salida_de_audio().get_pos()
        except Exception:
            return -1
        return posicion if posicion >= 0 else -1

    def _ejecutar_loop_tts(self):
        """El dueño del loop cancela y recoge tareas antes de cerrarlo."""
        asyncio.set_event_loop(self._tts_loop)
        try:
            self._tts_loop.run_forever()
        finally:
            pendientes = asyncio.all_tasks(self._tts_loop)
            for tarea in pendientes:
                tarea.cancel()
            if pendientes:
                self._tts_loop.run_until_complete(
                    asyncio.gather(*pendientes, return_exceptions=True))
            self._tts_loop.close()

    def shutdown(self):
        """Detiene el event loop persistente de TTS de forma limpia (llamar al apagar KALIX)."""
        with self._tts_state_lock:
            self._cerrado = True
        self.cancelar_escucha()
        self.stop_audio()
        if not self._tts_loop.is_closed():
            # También funciona si el hilo todavía no entró en run_forever().
            try:
                self._tts_loop.call_soon_threadsafe(self._tts_loop.stop)
            except RuntimeError:
                pass  # el dueño pudo terminar y cerrar el loop entretanto
        self._tts_loop_thread.join(timeout=2)
        if self.salida_audio is not None:
            try:
                self.salida_audio.close()
            except Exception as error:
                print(f"[VOZ] Error al cerrar salida de audio: {error}")

        # Soltar el dispositivo de salida. Sin esto, un reinicio de KALIX
        # (que no es un proceso nuevo) se encuentra el mixer ya tomado.
        try:
            pygame.mixer.quit()
        except Exception:
            pass

        # Los MP3 que quedaran a medio camino. El barrido del arranque los
        # cazaría igual, pero solo si el próximo KALIX arranca desde esta
        # misma carpeta, y eso no está garantizado.
        for archivo in glob.glob(data_path("kalix_temp_*.mp3")):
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
        with self._tts_state_lock:
            self._corte_id += 1
            self.is_speaking = False
            self.is_playing = False
            self.speech_end_time = time.time()
            if self._tts_future is not None:
                self._tts_future.cancel()

        try:
            self._salida_de_audio().stop()
        except Exception:
            # El mixer puede no estar inicializado (o ya cerrado, durante el
            # apagado). No es motivo para dejar a KALIX sin poder callarse.
            pass

        # Soltamos el archivo si se interrumpe
        try:
            self._salida_de_audio().unload()
        except Exception:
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
        with self._whisper_lock:
            while True:
                with self._whisper_config_lock:
                    if self._whisper is not None:
                        return self._whisper
                    modelo, computo = self.whisper_modelo, self.whisper_computo
                    hilos = int(getattr(self, "whisper_hilos", 0) or 0)
                    generacion = self._whisper_generacion
                try:
                    from faster_whisper import WhisperModel
                    etiqueta_hilos = f", {hilos} hilos" if hilos > 0 else ""
                    print(f"[VOZ] 🧠 Cargando Whisper '{modelo}' ({computo}{etiqueta_hilos})...")
                    kwargs = {"device": "cpu", "compute_type": computo}
                    if hilos > 0:
                        kwargs["cpu_threads"] = hilos
                    cargado = WhisperModel(modelo, **kwargs)
                except Exception as e:
                    with self._whisper_config_lock:
                        if generacion != self._whisper_generacion:
                            continue  # tampoco publicar el fallo de ajustes viejos
                        self._whisper_roto = True
                    respaldo = ("La puerta Hey Kalix necesita Whisper local; revisa los ajustes."
                                if getattr(self, "_palabra_por_texto", False)
                                else "Sigo con el motor de Google.")
                    print(f"[VOZ] ⚠️ No pude cargar Whisper ({e}). {respaldo}")
                    return None
                with self._whisper_config_lock:
                    if generacion != self._whisper_generacion:
                        cargado = None  # libera el modelo obsoleto antes de cargar otro
                        continue  # se guardaron otros ajustes durante la carga
                    self._whisper = cargado
                print("[VOZ] ✅ Whisper listo. El audio ya no sale de este equipo.")
                return cargado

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
        segmentos = list(segmentos)
        pesos = [max(1, len(getattr(s, "tokens", []))) for s in segmentos]
        probabilidades = [getattr(s, "avg_logprob", None) for s in segmentos]
        confianza = (sum(p*v for p,v in zip(pesos, probabilidades))/sum(pesos)
                     if pesos and all(v is not None for v in probabilidades) else None)
        return TranscripcionWhisper(self.normalizar_transcripcion(
            " ".join(s.text for s in segmentos)), confianza)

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
            audio._kalix_texto_primario = texto
            # Comparar los audios con la lectura sin sesgo: las hotwords
            # pueden subir la probabilidad de una orden por su prior.
            audio._kalix_confianza = getattr(texto, "confianza", None)

            # La lectura sin sesgo conserva la evidencia de eco. No convertir
            # un fragmento del guion en «para/cancela» por las hotwords antes
            # de que listen pueda filtrarlo. El contexto viaja con ESTA
            # captura, nunca en una variable compartida entre escuchas.
            sonando, en_gracia = getattr(audio, "_kalix_contexto_eco", ([], []))
            guion = " ".join(sonando or en_gracia)
            minimo = (self.CONTENCION_ECO_HABLANDO if sonando
                      else self.CONTENCION_ECO_GRACIA)
            eco_primario = bool(guion and self._es_eco(texto, guion, minimo))
            if not eco_primario and self._merece_segunda_pasada(texto):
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
        Convierte audio en texto con el motor configurado y respaldo cruzado.

        - Con `whisper`: transcribe en local y cae a Google si Whisper falla.
        - Con `google`: transcribe rápido por red (~0,6 s) y cae a Whisper
          local ante errores de conexión/servicio (`RequestError`, timeout),
          nunca ante silencio (`UnknownValueError`).
        """
        if self.motor_stt == "whisper" and not self._whisper_roto:
            texto = self._transcribir_con_whisper(audio)
            if texto is not None:
                return texto
            return self.recognizer.recognize_google(audio, language="es-ES")

        try:
            return self.recognizer.recognize_google(audio, language="es-ES")
        except sr.UnknownValueError:
            raise
        except Exception as e:
            if not getattr(self, "_whisper_roto", False):
                print(f"[VOZ] ⚠️ Google STT falló ({e}); usando respaldo Whisper local.")
                texto = self._transcribir_con_whisper(audio)
                if texto is not None:
                    return texto
            raise

    # ==========================================================
    # 👂 PALABRA DE ACTIVACIÓN (FASE 8.5)
    # ==========================================================
    def _aplicar_palabra_clave(self, config):
        """Conversación abierta por decisión del usuario del 11/10/2026.

        Una configuración antigua con palabra activa no debe reinstalarla.
        Los detectores acústicos quedan solo para sondas explícitas.
        """
        self.palabra_clave_activa = False
        self._detector_palabra = None
        self._palabra_por_texto = False
        self._palabra_hasta = 0.0


    def _esperar_palabra_clave(self, source, limite_segundos=1.0):
        """
        Retiene el micrófono hasta oír la palabra, o hasta agotar el plazo.

        El plazo es corto a propósito: quien llama está en un bucle que
        vigila si KALIX sigue vivo, y con una espera larga tardaría todo
        eso en enterarse de que hay que apagarse.

        Devuelve True si se puede pasar al reconocimiento.
        """
        if (not self.palabra_clave_activa
                or getattr(self, "_palabra_por_texto", False)):
            return True

        detector = self._detector_palabra
        if detector is None or not detector.disponible:
            return True  # sin detector no hay puerta; mejor eso que sordo

        fin = time.time() + limite_segundos
        import audioop
        tasa = source.SAMPLE_RATE
        ancho = source.SAMPLE_WIDTH
        nativas = max(1, round(wake_word.MUESTRAS_POR_FOTOGRAMA
                              * tasa / wake_word.FRECUENCIA_MUESTREO))
        estado_conversion = None
        pendiente = bytearray()
        pendiente_residual = bytearray()
        leer_pareado = getattr(source.stream, "read_pareado_para_palabra", None)
        detectar_pareado = getattr(detector, "escuchar_pareado", None)
        pareado = callable(leer_pareado) and callable(detectar_pareado)
        if callable(detectar_pareado) and (not pareado or tasa != 16000 or ancho != 2):
            raise ValueError("Detector pareado requiere dueño duplex mono int16 a 16000 Hz")
        bytes_fotograma = wake_word.MUESTRAS_POR_FOTOGRAMA * 2
        while time.time() < fin and not self._escucha_cancelada.is_set():
            try:
                leer_palabra = getattr(source.stream, "read_para_palabra_clave", source.stream.read)
                if pareado:
                    crudo, residual = leer_pareado(nativas)
                else:
                    crudo = leer_palabra(nativas)
                if ancho != 2:
                    crudo = audioop.lin2lin(crudo, ancho, 2)
                if tasa != wake_word.FRECUENCIA_MUESTREO:
                    crudo, estado_conversion = audioop.ratecv(
                        crudo, 2, 1, tasa, wake_word.FRECUENCIA_MUESTREO,
                        estado_conversion)
                pendiente.extend(crudo)
            except Exception:
                return True  # si no se puede leer, no se bloquea la escucha

            if pareado:
                if len(crudo) != len(residual):
                    raise ValueError("Palabra: canales no alineados")
                pendiente_residual.extend(residual)

            while len(pendiente) >= bytes_fotograma:
                fotograma = bytes(pendiente[:bytes_fotograma])
                del pendiente[:bytes_fotograma]
                if pareado:
                    residual = bytes(pendiente_residual[:bytes_fotograma])
                    del pendiente_residual[:bytes_fotograma]
                    reconocido = detectar_pareado(fotograma, residual)
                else:
                    reconocido = detector.escuchar(fotograma)
                if reconocido:
                    detector.reiniciar()
                    # Si estaba hablando, decir la palabra es pedirle que calle.
                    if self.is_speaking:
                        source._kalix_desperto_interrumpiendo = True
                        callback = self.al_interrumpir_palabra
                        if callable(callback):
                            try:
                                callback()
                            except Exception:
                                pass
                        if self.is_speaking:
                            self.stop_audio()
                    print("[PALABRA CLAVE] 🟢 Despierto.")
                    return True

        return False

    def cancelar_escucha(self):
        """Impide nuevas capturas y descarta la operación que esté terminando."""
        self._escucha_cancelada.set()
        self._palabra_hasta = 0.0

    def listen(self, continuous=False):
        """
        Escucha una frase y la devuelve transcrita, o "" si no hubo nada.

        Mientras KALIX habla el micrófono sigue abierto (full-duplex): eso
        es lo que permite interrumpirlo. Lo que se oye entonces se contrasta
        contra el guion que está diciendo, y si no es su propio eco, se le
        manda callar en el acto y la orden sale hacia la cola.
        """
        if self._escucha_cancelada.is_set():
            return ""
        with self.microphone as source:
            source._kalix_desperto_interrumpiendo = False
            # Los modelos acústicos vigilan antes de STT. Hey Kalix se
            # comprueba después de transcribir esta misma captura en local.
            if not self._esperar_palabra_clave(source):
                return ""
            desperto_interrumpiendo = source._kalix_desperto_interrumpiendo
            # Recalibrar aquí solo tiene sentido en modo suelto, y solo si
            # el usuario no fijó su propio número: adjust_for_ambient_noise()
            # escribe el umbral sin mirar si el ajuste dinámico está apagado,
            # así que sin esta guarda se lleva por delante lo del Panel.
            if not continuous and not self.umbral_manual:
                self.recognizer.adjust_for_ambient_noise(source, duration=0.5)

            # El suelo, en cada vuelta y no solo al arrancar: en modo
            # automático el ajuste dinámico rebaja el umbral hacia el ruido
            # de la sala continuamente, y en una habitación callada eso lo
            # deja tan bajo que el eco de los altavoces dispara la
            # grabación. Ver _aplicar_suelo_de_umbral().
            self._aplicar_suelo_de_umbral()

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
                # El sello se toma AQUÍ, no después de transcribir.
                #
                # Es el arreglo del agujero A1: la ventana de gracia se
                # comparaba contra time.time() DESPUÉS de Whisper, que en
                # este equipo tarda entre 1 y 4 segundos. Un audio grabado
                # en pleno eco llegaba al filtro con la gracia ya caducada
                # y no se comprobaba nada.
                fin_captura = time.time()
                inicio_captura = fin_captura - _duracion_de(audio)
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
                if self._escucha_cancelada.is_set():
                    return ""
                audio._kalix_contexto_eco = self._lo_que_sonaba(
                    inicio_captura, fin_captura)
                if getattr(self, "stt_duplex_crudo_experimental", False):
                    obtener_crudo = getattr(source.stream, "crudo_de_captura", None)
                    crudo = obtener_crudo(audio.frame_data) if obtener_crudo else None
                    if crudo is not None:
                        audio._kalix_crudo_duplex = sr.AudioData(
                            crudo, audio.sample_rate, audio.sample_width)
                texto = self._transcribir(audio)
            except sr.UnknownValueError:
                return ""
            except Exception:
                return ""

        if self._escucha_cancelada.is_set() or not texto or not texto.strip():
            return ""

        # ==========================================
        # FILTRO ANTI-ECO
        # ==========================================
        # Contra QUÉ se compara: todo lo que sonó mientras se grababa, no
        # la última frase dicha.
        #
        # Es el arreglo del agujero A2. `last_speech_text` se sobrescribe
        # en cada speak_blocking(), así que una captura que abarcaba dos
        # frases seguidas se comparaba solo contra la segunda y la
        # contención se hundía. Y de paso arregla A3: si KALIX empezó a
        # hablar A MITAD de la captura, la foto de antes de grabar decía
        # que no, pero el solapamiento real dice que sí.
        sonando, en_gracia = self._lo_que_sonaba(inicio_captura, fin_captura)

        if sonando or en_gracia:
            guion = " ".join(sonando or en_gracia)
            contencion = (self.CONTENCION_ECO_HABLANDO if sonando
                          else self.CONTENCION_ECO_GRACIA)
            if self._es_eco(texto, guion, contencion):
                self._olvidar_sospechas()   # el filtro hizo su trabajo
                return ""

            # Pasó el filtro habiendo sonado voz propia. Puede ser el
            # usuario interrumpiendo -lo normal- o eco que el filtro no
            # supo reconocer, que es como empieza un bucle. El fusible
            # cuenta y decide.
            if not self._fusible_deja_pasar(texto, bool(sonando)):
                return ""

            # No es eco: el usuario está hablando encima. Callar es lo
            # primero, antes incluso de devolver la orden, para que el
            # corte se note ya y no cuando el comando termine de ejecutarse.
            if self.is_speaking:
                self.stop_audio()
        else:
            # Una captura nacida en silencio rompe la cadena: si hubiera
            # un bucle, no habría silencios.
            self._olvidar_sospechas()

        # Variante de laboratorio: la puerta y la primera lectura siguen
        # siendo residuales. Solo tras superar eco/fusible y cortar la voz
        # se releen las mismas muestras crudas, sin mezclar otra captura.
        crudo_duplex = getattr(audio, "_kalix_crudo_duplex", None)
        if crudo_duplex is not None:
            crudo_duplex._kalix_contexto_eco = (sonando, en_gracia)
            try:
                texto_crudo = self._transcribir(crudo_duplex)
            except Exception:
                return ""
            if self._escucha_cancelada.is_set():
                return ""
            guion = " ".join(sonando or en_gracia)
            minimo = self.CONTENCION_ECO_HABLANDO if sonando else self.CONTENCION_ECO_GRACIA
            descartado = not texto_crudo or bool(guion and self._es_eco(texto_crudo, guion, minimo))
            confianza_residual = getattr(audio, "_kalix_confianza", None)
            confianza_crudo = getattr(crudo_duplex, "_kalix_confianza", None)
            elegir_crudo = (confianza_residual is not None and confianza_crudo is not None
                            and confianza_crudo > confianza_residual)
            registrar = getattr(self, "registrar_stt_duplex", None)
            if registrar is not None:
                registrar({"residual": texto, "crudo": texto_crudo,
                           "descartado": bool(descartado), "interrumpio": bool(sonando),
                           "confianza_residual": confianza_residual,
                           "confianza_crudo": confianza_crudo,
                           "elegido": "crudo" if elegir_crudo else "residual",
                           "en_gracia": bool(en_gracia),
                           "t": time.time()})
            if descartado:
                return ""
            if elegir_crudo:
                texto = texto_crudo
        return TextoEscuchado(texto.lower(), interrumpio=bool(sonando) or desperto_interrumpiendo)
