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

class VoiceEngine:
    # Filtro anti-eco: mientras KALIX habla, el micrófono capta el audio de
    # sus propios parlantes. Estas constantes controlan qué tan agresivo es
    # el filtro para no confundir ese eco con un comando nuevo, sin dejar de
    # poder interrumpirlo hablando de verdad (más cerca/fuerte que el eco).
    UMBRAL_MULTIPLICADOR_HABLANDO = 3.5  # antes 1.5: el eco de los parlantes rara vez cruza este umbral
    SIMILITUD_ECO_HABLANDO = 0.2         # mientras habla activamente, cualquier solapamiento moderado se descarta
    SIMILITUD_ECO_GRACIA = 0.3           # ventana de gracia posterior: un poco más permisivo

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
            except: pass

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

    def speak_blocking(self, text):
        """Convierte texto a voz bloqueando el hilo con archivos únicos y seguros."""
        if not text: return

        # FASE 3: respeta el interruptor "Habilitar respuesta por voz" del Panel
        # de Control. Antes esta preferencia se guardaba pero no la leía nadie,
        # así que KALIX seguía hablando aunque la desactivaras.
        if not self.habilitada:
            return


        # Al usar el candado, si otro hilo intenta hacer hablar a KALIX, 
        # tendrá que esperar en fila a que termine el actual.
        with self._audio_lock:
            self.is_speaking = True
            self.speech_start_time = time.time()
            self.last_speech_text = text
            self.current_audio_file = f"kalix_temp_{uuid.uuid4().hex}.mp3"
            
            try:
                future = asyncio.run_coroutine_threadsafe(
                    self._generate_audio(text, self.current_audio_file), self._tts_loop
                )
                palabras = future.result()  # bloquea este hilo hasta que el audio esté generado

                # La interfaz lee esto para encender el texto al ritmo de la voz.
                # El id se incrementa AL FINAL, y hace de bandera: cuando cambia,
                # el resto de los datos ya está completo.
                self.palabras = palabras or []
                self.speech_id += 1

                pygame.mixer.music.load(self.current_audio_file)
                pygame.mixer.music.play()

                while pygame.mixer.music.get_busy() and self.is_speaking:
                    pygame.time.Clock().tick(10)

            except Exception as e:
                print(f"[ERROR DE AUDIO]: {e}")
                
            finally:
                self.is_speaking = False
                self.speech_end_time = time.time()
                # Ventana de gracia proporcional a lo que duró la respuesta:
                # una respuesta larga deja más reverberación/eco en el ambiente
                # que una frase corta, así que le damos más margen después.
                duracion_habla = self.speech_end_time - self.speech_start_time
                self._ventana_gracia = min(max(duracion_habla * 0.6, 2.5), 8.0)

                try: pygame.mixer.music.unload()
                except AttributeError: pass 
                    
                # Le damos a Windows 0.1s para soltar el archivo completamente
                time.sleep(0.1) 
                if os.path.exists(self.current_audio_file):
                    try: os.remove(self.current_audio_file)
                    except Exception: pass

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

    def stop_audio(self):
        """Corta la voz de KALIX al instante."""
        if pygame.mixer.music.get_busy():
            pygame.mixer.music.stop()
        self.is_speaking = False
        self.speech_end_time = time.time()
        
        # Soltamos el archivo si se interrumpe
        try:
            pygame.mixer.music.unload()
        except AttributeError:
            pass

    # ==========================================================
    # 🎧 RECONOCIMIENTO DE VOZ (FASE 8.4)
    # ==========================================================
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

    def _transcribir_con_whisper(self, audio):
        """
        Transcribe en local. Devuelve None si no se pudo (para que quien
        llame decida si recurre a Google).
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

            segmentos, _ = modelo.transcribe(
                muestras,
                language="es",
                beam_size=1,            # una orden corta no necesita búsqueda
                vad_filter=True,        # descarta los silencios del principio
                condition_on_previous_text=False,  # si no, se inventa continuaciones
            )
            return self.normalizar_transcripcion(
                " ".join(s.text for s in segmentos))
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
        """Escucha con Full-Duplex y Filtro Acústico V4 (anti-eco reforzado)."""
        with self.microphone as source:
            # La puerta va antes de todo: si no ha sonado la palabra, no se
            # graba ni se transcribe nada.
            if not self._esperar_palabra_clave(source):
                return ""
            if not continuous:
                self.recognizer.adjust_for_ambient_noise(source, duration=0.5)
            
            umbral_normal = self.recognizer.energy_threshold

            if self.is_speaking:
                self.recognizer.energy_threshold = umbral_normal * self.UMBRAL_MULTIPLICADOR_HABLANDO

            try:
                limite_tiempo = 3 if self.is_speaking else 10
                audio = self.recognizer.listen(source, timeout=1, phrase_time_limit=limite_tiempo)

                text = self._transcribir(audio)

                # ==========================================
                # FILTRO V4 (Ventana de Gracia dinámica)
                # ==========================================
                is_recently_speaking = self.is_speaking or (time.time() - self.speech_end_time < self._ventana_gracia)

                if is_recently_speaking and text:
                    texto_limpio = self._limpiar_texto(text)
                    guion_limpio = self._limpiar_texto(self.last_speech_text)

                    palabras_escuchadas = set(texto_limpio.split())
                    palabras_dichas = set(guion_limpio.split())

                    if len(palabras_escuchadas) > 0:
                        comunes = palabras_escuchadas.intersection(palabras_dichas)
                        similitud = len(comunes) / len(palabras_escuchadas)
                        umbral_similitud = self.SIMILITUD_ECO_HABLANDO if self.is_speaking else self.SIMILITUD_ECO_GRACIA

                        if similitud >= umbral_similitud:
                            return ""
                            
                    if len(text.strip()) < 4:
                        return ""

                    self.stop_audio()
                    return text.lower() 

                return text.lower()
                
            except sr.WaitTimeoutError:
                return "" 
            except sr.UnknownValueError:
                return "" 
            except Exception:
                return ""
            finally:
                self.recognizer.energy_threshold = umbral_normal