"""
El oído del espectro: convierte el micrófono en números para el orbe.

Esto NO escucha comandos. De eso sigue encargándose voice_engine con
speech_recognition, sin enterarse de que existimos. Aquí solo abrimos un
segundo stream de entrada, en paralelo, para medir cuánto suena y en qué
frecuencias, y dárselo a EspectroWidget.set_nivel() / .set_bandas().

Por qué se puede abrir dos veces el mismo micrófono:
    en Windows los dispositivos de entrada se comparten (MME/WASAPI en modo
    compartido), así que dos streams leen la misma señal sin quitársela el
    uno al otro. Aun así, esa es una promesa del sistema, no una ley: si el
    driver la rompe, el que pierde tiene que ser el espectro, nunca la
    escucha de comandos.

De ahí la regla que manda en todo este archivo: ante cualquier problema,
callarse y rendirse. Si el stream no abre, si el dispositivo desaparece, si
PyAudio no está instalado -> disponible = False, el hilo muere solo y la
ventana ni se entera. El widget lleva su propia animación de respaldo, así
que lo peor que pasa es que el orbe vuelva a moverse "de mentira".

Los números que salen de aquí:
    nivel   0..1   volumen general, ya normalizado contra el ruido de fondo
    bandas  64 valores 0..1, reparto por frecuencia, en espejo para que el
                   aro cierre sin costura (la banda 0 y la 63 son vecinas
                   en un círculo).
"""

import math
import threading
import time

try:
    import numpy as np
    import pyaudio
    _IMPORTACION_OK = True
    _MOTIVO_IMPORTACION = ""
except Exception as _e:  # pragma: no cover - depende de la instalación
    _IMPORTACION_OK = False
    _MOTIVO_IMPORTACION = str(_e)

import kalix_console  # noqa: F401  (blinda los print() con emoji en consolas cp1252)


class LectorNivelMic:
    """
    Lee el micrófono en su propio hilo y publica (nivel, bandas).

    Uso:
        lector = LectorNivelMic(config)
        lector.arrancar()
        ...
        lectura = lector.leer()      # None si no hay dato fresco
        lector.pausar(True)          # deja de publicar (sigue drenando)
        lector.detener()
    """

    # --- captura ---
    TROZO = 1024              # muestras por lectura (~23 ms a 44.1 kHz)
    # Analizamos el doble: el trozo nuevo pegado al anterior. Con 1024 sueltos
    # cada bin de la FFT mide 43 Hz y todas las voces graves caen en el mismo;
    # con 2048 son 21 Hz y ya se distingue una voz grave de una aguda, que es
    # justo lo que hace que el orbe parezca vivo.
    VENTANA = 2048
    TASAS_RESPALDO = (44100, 48000, 16000)
    SALIDA = 64               # tantos valores como bandas dibuja el espectro

    # --- análisis ---
    BANDAS_FFT = 32           # mitad de SALIDA: la otra mitad es el espejo
    HZ_MIN = 80.0             # por debajo casi todo es zumbido de red y golpes
    HZ_MAX = 7000.0           # la voz ya no aporta nada útil más arriba
    MARGEN_DB = 9.0           # cuánto hay que superar el ruido para contar
    RANGO_DB = 32.0           # recorrido útil por encima del margen
    PISO_MIN_DB = -95.0
    PISO_MAX_DB = -25.0
    UMBRAL_MUDO = -85.0       # por debajo de esto no hay micrófono, hay ceros
    MEMORIA_RUIDO = 6.0       # segundos de historia para estimar el ruido
    SUBIDA_RUIDO_DB_S = 2.5   # lo más rápido que se le permite subir al piso

    # --- suavizado (sube rápido, baja despacio: así se lee el golpe de voz) ---
    ATAQUE = 0.55
    CAIDA = 0.20
    SUELO_VISIBLE = 0.07      # en silencio el orbe queda bajo, pero vivo

    # --- resistencia a fallos ---
    INTENTOS_APERTURA = 3     # arrancando en frío
    INTENTOS_RECUPERACION = 4 # si el micro se cae a mitad de sesión
    FRESCURA = 0.5            # segundos que una lectura se considera actual

    def __init__(self, config=None, indice_mic=None, fuente_compartida=None):
        self.config = config
        self._fuente_compartida = fuente_compartida
        self._indice_pedido = self._resolver_indice(config, indice_mic)

        self.disponible = False   # True solo mientras haya stream leyendo
        self.motivo = ""          # por qué no está disponible (para la bitácora)

        self._nivel = 0.0
        self._bandas = [0.0] * self.SALIDA
        self._sello = 0.0
        self._candado = threading.Lock()

        self._vivo = False
        self._pausado = False
        self._reabrir = threading.Event()
        self._hilo = None

        # Ruido de fondo aprendido. Este -70 dB es solo un valor de arranque:
        # en cuanto llega el primer trozo se sustituye por lo que de verdad
        # suena en la sala (ver _actualizar_ruido).
        self._piso_global = -70.0
        self._piso_bandas = None
        self._suave_nivel = 0.0
        self._suave_bandas = None
        self._bordes = None
        self._ventana = None
        self._cola = None
        self._hist_global = None
        self._hist_bandas = None
        self._hist_i = 0
        self._largo_hist = 172
        self._subida_max = 0.06
        self._tasa = 0

    # ==========================================================
    # API
    # ==========================================================
    def arrancar(self):
        """
        Lanza el hilo lector. No bloquea y no lanza excepciones nunca:
        devuelve False si ya de entrada sabemos que no hay nada que hacer.
        """
        if not _IMPORTACION_OK:
            self.motivo = f"falta una librería de audio ({_MOTIVO_IMPORTACION})"
            return False
        if self._hilo is not None and self._hilo.is_alive():
            return True

        self._vivo = True
        self._hilo = threading.Thread(target=self._bucle, name="KalixNivelMic", daemon=True)
        self._hilo.start()
        return True

    def detener(self):
        """Cierra el stream y suelta el micrófono. Se puede llamar dos veces."""
        self._vivo = False
        hilo = self._hilo
        if hilo is not None and hilo.is_alive():
            # Un poco más que una lectura completa: lo justo para que el
            # bucle salga por su propio pie en vez de dejarlo colgado.
            hilo.join(timeout=1.0)
        self._hilo = None
        self.disponible = False
        self._invalidar()

    def _invalidar(self):
        """
        Caduca el último dato ya, sin esperar a FRESCURA. Se usa al pausar y
        al detener: en los dos casos lo que hay publicado deja de ser cierto
        en ese instante, no medio segundo después.
        """
        with self._candado:
            self._sello = 0.0

    def pausar(self, pausado=True):
        """
        Deja de publicar sin soltar el micrófono.

        Se usa mientras KALIX habla o está en silencio. Seguimos drenando el
        stream (si no, el buffer se desborda) pero congelamos el ruido de
        fondo aprendido: si dejáramos que se adaptara al audio de los
        parlantes, al callarse KALIX el orbe se quedaría plano varios
        segundos hasta reajustarse.
        """
        self._pausado = bool(pausado)
        if self._pausado:
            # Quien pausa lo hace porque manda otra cosa (el karaoke de la
            # voz), así que el dato anterior estorba desde ya.
            self._invalidar()

    def set_microfono(self, indice):
        """
        Cambia de dispositivo en caliente. El bucle lo recoge en la vuelta
        siguiente: cierra el stream viejo y abre el nuevo.
        """
        nuevo = self._resolver_indice(None, indice)
        if nuevo != self._indice_pedido:
            self._indice_pedido = nuevo
            self._reabrir.set()

    def leer(self):
        """
        Devuelve (nivel, bandas) o None si no hay dato reciente.

        None es una respuesta legítima y esperada: significa "no me hagas
        caso", y el widget se queda con su animación propia.
        """
        with self._candado:
            if not self._sello or (time.monotonic() - self._sello) > self.FRESCURA:
                return None
            return self._nivel, list(self._bandas)

    # ==========================================================
    # BUCLE
    # ==========================================================
    def _bucle(self):
        """Todo el trabajo sucio, envuelto para que nada suba a la GUI."""
        if self._fuente_compartida is not None:
            self._bucle_compartido()
            return
        pa = None
        stream = None
        intentos = self.INTENTOS_APERTURA
        try:
            pa = pyaudio.PyAudio()

            while self._vivo:
                if stream is None:
                    stream = self._abrir(pa)
                    if stream is None:
                        intentos -= 1
                        if intentos <= 0:
                            self._rendirse(self.motivo or "no pude abrir el micrófono")
                            return
                        time.sleep(0.8)
                        continue
                    intentos = self.INTENTOS_RECUPERACION
                    self.disponible = True
                    self.motivo = ""

                if self._reabrir.is_set():
                    self._reabrir.clear()
                    self._cerrar(stream)
                    stream = None
                    self._olvidar_ruido()
                    continue

                try:
                    crudo = stream.read(self.TROZO, exception_on_overflow=False)
                except Exception as e:
                    # El micro se desconectó o el driver se cayó: cerramos y
                    # reintentamos, que es lo que pasa al cambiar de USB.
                    self.motivo = f"lectura interrumpida ({e})"
                    self.disponible = False
                    self._cerrar(stream)
                    stream = None
                    time.sleep(0.5)
                    continue

                self._procesar(crudo)

        except Exception as e:
            self._rendirse(f"error inesperado en el lector ({e})")
        finally:
            self._cerrar(stream)
            if pa is not None:
                try:
                    pa.terminate()
                except Exception:
                    pass
            self.disponible = False

    def _bucle_compartido(self):
        """Mide el PCM real sin abrir ni cerrar el dispositivo del motor."""
        fuente = self._fuente_compartida
        pendiente = bytearray()
        ultimo = -1
        try:
            self._tasa = fuente.tasa
            self._preparar_bandas(self._tasa)
            self.disponible = True
            while self._vivo:
                if fuente.cerrado or fuente.error:
                    self._rendirse(fuente.error or "Fuente compartida cerrada")
                    break
                secuencia, crudo = fuente.ultimo_pcm()
                if secuencia != ultimo and crudo:
                    pendiente.extend(crudo)
                    ultimo = secuencia
                    while len(pendiente) >= self.TROZO * 2:
                        bloque = bytes(pendiente[:self.TROZO * 2])
                        del pendiente[:self.TROZO * 2]
                        if not self._pausado:
                            self._procesar(bloque)
                time.sleep(.005)
        except Exception as error:
            self._rendirse(f"fuente compartida: {error}")
        finally:
            self.disponible = False
            self._invalidar()

    def _abrir(self, pa):
        """
        Abre el stream. Prueba el dispositivo pedido y, si no da, el
        predeterminado: quedarse sin espectro por haber elegido un micro que
        ya no está conectado sería tonto.
        """
        candidatos = []
        if self._indice_pedido is not None:
            candidatos.append(self._indice_pedido)
        candidatos.append(None)  # el predeterminado de Windows

        for indice in candidatos:
            try:
                if indice is None:
                    info = pa.get_default_input_device_info()
                    indice = int(info["index"])
                else:
                    info = pa.get_device_info_by_index(int(indice))
                if int(info.get("maxInputChannels", 0)) < 1:
                    continue
                tasas = (int(info.get("defaultSampleRate") or 0),) + self.TASAS_RESPALDO
            except Exception as e:
                self.motivo = f"dispositivo no disponible ({e})"
                continue

            for tasa in tasas:
                if tasa <= 0:
                    continue
                try:
                    stream = pa.open(
                        format=pyaudio.paInt16,
                        channels=1,          # mono aunque el aparato sea estéreo
                        rate=int(tasa),
                        input=True,
                        input_device_index=int(indice),
                        frames_per_buffer=self.TROZO,
                    )
                except Exception as e:
                    self.motivo = f"el micrófono #{indice} rechazó la apertura ({e})"
                    continue

                self._tasa = int(tasa)
                self._preparar_bandas(int(tasa))
                return stream

        return None

    @staticmethod
    def _cerrar(stream):
        if stream is None:
            return
        try:
            stream.stop_stream()
        except Exception:
            pass
        try:
            stream.close()
        except Exception:
            pass

    def _rendirse(self, motivo):
        """Se acabó: sin espectro real, pero KALIX sigue escuchando igual."""
        self.disponible = False
        self.motivo = motivo
        self._vivo = False

    # ==========================================================
    # ANÁLISIS
    # ==========================================================
    def _preparar_bandas(self, tasa):
        """
        Reparte BANDAS_FFT tramos en escala logarítmica entre HZ_MIN y HZ_MAX.

        Logarítmica y no lineal porque el oído funciona así: entre 100 y 200 Hz
        hay tanta información como entre 2000 y 4000. Con tramos iguales, media
        voz se aplastaría en las dos primeras barras.
        """
        techo = min(self.HZ_MAX, tasa / 2.0 - 1.0)
        pasos = np.logspace(math.log10(self.HZ_MIN), math.log10(techo), self.BANDAS_FFT + 1)
        tope = self.VENTANA // 2
        indices = np.clip(np.round(pasos * self.VENTANA / tasa).astype(int), 1, tope)
        # Ningún tramo puede quedar vacío o su media daría NaN.
        for i in range(1, len(indices)):
            if indices[i] <= indices[i - 1]:
                indices[i] = indices[i - 1] + 1
        indices = np.clip(indices, 1, tope)

        self._bordes = indices
        self._piso_bandas = np.full(self.BANDAS_FFT, -70.0, dtype=np.float32)
        self._suave_bandas = np.zeros(self.BANDAS_FFT, dtype=np.float32)
        self._ventana = np.hanning(self.VENTANA).astype(np.float32)

        # Historia reciente, para estimar el ruido de fondo por mínimos.
        self._largo_hist = max(32, int(self.MEMORIA_RUIDO * tasa / self.TROZO))
        self._subida_max = self.SUBIDA_RUIDO_DB_S * self.TROZO / float(tasa)
        self._hist_global = None
        self._hist_bandas = None
        self._hist_i = 0
        self._cola = None

    def _olvidar_ruido(self):
        """Al cambiar de micrófono el ruido aprendido ya no vale."""
        self._piso_global = -70.0
        self._cola = None
        self._hist_global = None
        self._hist_bandas = None
        self._hist_i = 0
        if self._piso_bandas is not None:
            self._piso_bandas[:] = -70.0

    def _procesar(self, crudo):
        muestras = np.frombuffer(crudo, dtype=np.int16).astype(np.float32) / 32768.0
        if muestras.size < self.TROZO:
            return
        if self._pausado:
            # Drenamos y guardamos el trozo, pero ni medimos ni tocamos el
            # ruido aprendido: al volver, la ventana de análisis está entera.
            self._cola = muestras
            return

        anterior = self._cola if self._cola is not None else muestras
        self._cola = muestras
        ventana = np.concatenate((anterior, muestras))

        # ---- volumen general ----
        # El RMS va solo sobre el trozo nuevo: lo queremos lo más al día
        # posible, aunque la FFT mire un poco hacia atrás.
        rms = float(np.sqrt(np.mean(muestras * muestras)))
        db = 20.0 * math.log10(rms + 1e-9)

        # Ningún micrófono real entrega esto: son ceros exactos, o sea que
        # Windows lo tiene silenciado o el aparato se durmió. Ni lo publicamos
        # (el orbe vuelve solo a su animación, que es la verdad: no hay dato)
        # ni lo aprendemos como ruido de fondo, porque hundiría el piso hasta
        # el fondo y al reactivar el micro todo parecería un grito.
        if db < self.UMBRAL_MUDO:
            return

        # ---- reparto por frecuencia ----
        espectro = np.abs(np.fft.rfft(ventana * self._ventana))
        crudas = np.empty(self.BANDAS_FFT, dtype=np.float32)
        for i in range(self.BANDAS_FFT):
            tramo = espectro[self._bordes[i]:self._bordes[i + 1]]
            crudas[i] = tramo.mean() if tramo.size else 0.0

        db_bandas = 20.0 * np.log10(crudas / (self.VENTANA * 0.25) + 1e-9)
        # Cada banda tiene su propio ruido de fondo (el zumbido grave no se
        # parece al siseo agudo), así que cada una se mide contra el suyo.
        # Eso hace de ecualizador automático: sin esto, los agudos de la voz
        # -mucho más flojos- no levantarían nunca del suelo.
        self._actualizar_ruido(db, db_bandas)

        # ---- a números de 0 a 1, ya con el ruido de este mismo trozo ----
        bruto = self._normalizar(db, self._piso_global)
        # Curva suave: la voz baja se ve, la alta no se satura de inmediato.
        self._suave_nivel = self._suavizar(self._suave_nivel, bruto ** 0.65)

        normal = np.clip(
            (db_bandas - self._piso_bandas - self.MARGEN_DB) / self.RANGO_DB, 0.0, 1.0
        ) ** 0.65
        subiendo = normal > self._suave_bandas
        paso = np.where(subiendo, self.ATAQUE, self.CAIDA).astype(np.float32)
        self._suave_bandas = (self._suave_bandas + (normal - self._suave_bandas) * paso).astype(np.float32)

        self._publicar()

    def _actualizar_ruido(self, db, db_bandas):
        """
        Estima el ruido de fondo como lo más flojo que se ha oído en los
        últimos MEMORIA_RUIDO segundos, y persigue esa estimación.

        El mínimo reciente es la medida clave. Una primera versión de esto
        subía el piso solo "cuando había calma", y se bloqueaba: en una sala
        con un ventilador el nivel nunca bajaba lo suficiente para que hubiera
        calma, así que el piso no subía nunca y el orbe se quedaba encendido
        del todo para siempre. El mínimo no tiene ese problema: converge desde
        arriba y desde abajo, y como el silencio entre palabras vuelve al
        ruido de sala, tampoco se come una frase larga.
        """
        if self._hist_global is None:
            # Arrancamos la historia con lo primero que oímos, no con una
            # suposición: así el piso queda fino en el primer segundo en vez
            # de tardar medio minuto en bajar desde un valor inventado.
            self._hist_global = np.full(self._largo_hist, db, dtype=np.float32)
            self._hist_bandas = np.tile(db_bandas.astype(np.float32), (self._largo_hist, 1))
            self._hist_i = 0
            self._piso_global = float(db)
            self._piso_bandas = db_bandas.astype(np.float32).copy()

        self._hist_global[self._hist_i] = db
        self._hist_bandas[self._hist_i] = db_bandas
        self._hist_i = (self._hist_i + 1) % self._largo_hist

        # Bajar es libre: oír algo más flojo de lo que creíamos nunca se come
        # una voz. Subir va con freno (SUBIDA_RUIDO_DB_S), porque ahí sí está
        # el riesgo: un sonido sostenido que dure más que la memoria acabaría
        # confundiéndose con el ruido de la sala y apagaría el orbe a media
        # frase. Con el freno, lo peor que hace es bajar un poco.
        objetivo = float(self._hist_global.min())
        paso = (objetivo - self._piso_global) * 0.15
        self._piso_global += min(paso, self._subida_max) if paso > 0 else paso
        self._piso_global = max(self.PISO_MIN_DB, min(self.PISO_MAX_DB, self._piso_global))

        pasos = (self._hist_bandas.min(axis=0) - self._piso_bandas) * 0.15
        self._piso_bandas += np.where(pasos > 0, np.minimum(pasos, self._subida_max), pasos)
        np.clip(self._piso_bandas, self.PISO_MIN_DB, self.PISO_MAX_DB, out=self._piso_bandas)

    def _normalizar(self, db, piso):
        return max(0.0, min(1.0, (db - piso - self.MARGEN_DB) / self.RANGO_DB))

    def _suavizar(self, actual, objetivo):
        paso = self.ATAQUE if objetivo > actual else self.CAIDA
        return actual + (objetivo - actual) * paso

    def _publicar(self):
        """
        Deja el resultado listo para la GUI, ya en las 64 posiciones que
        dibuja el espectro y en espejo: en un aro la primera banda y la
        última son vecinas, y sin el espejo se vería la costura.
        """
        mitad = np.maximum(self._suave_bandas, self.SUELO_VISIBLE)
        completo = np.concatenate((mitad, mitad[::-1]))
        with self._candado:
            self._nivel = float(self._suave_nivel)
            self._bandas = [float(v) for v in completo]
            self._sello = time.monotonic()

    # ==========================================================
    # AUXILIARES
    # ==========================================================
    @staticmethod
    def _resolver_indice(config, indice):
        """Voice.mic_index usa -1 para 'el predeterminado de Windows'."""
        if indice is None and config is not None:
            try:
                indice = config.get("Voice", "mic_index", -1)
            except Exception:
                indice = -1
        try:
            indice = int(indice)
        except (TypeError, ValueError):
            return None
        return None if indice < 0 else indice
