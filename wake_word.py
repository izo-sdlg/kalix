"""
Palabra de activación local (FASE 8.5).

Hasta ahora KALIX no tenía palabra de activación de verdad. El ajuste
`wake_word: "kalix"` existía, pero lo que hacía el código era transcribir
TODO lo que oía y luego quitarle el prefijo con replace("kalix ", ""). El
micrófono estaba abierto de forma permanente y cada frase de la casa
acababa pasando por el reconocedor.

Aquí la puerta se cierra de verdad: un modelo diminuto vigila el audio en
local y solo cuando oye la palabra se despierta el reconocimiento. Cuesta
menos de 2 ms por fotograma de 80 ms — alrededor del 2% de un núcleo.

Sobre el nombre
---------------
openWakeWord trae seis modelos preentrenados y ninguno dice "Kalix":

    alexa, hey_mycroft, hey_jarvis, hey_rhasspy, timer, weather

Entrenar uno propio se hace con su cuaderno de Colab, que genera miles de
muestras sintéticas de la palabra y entrena sobre ellas. Es cosa de un
rato largo, no de una línea de código, así que de momento se usa uno de
los suyos y se deja preparado el hueco para el propio: basta apuntar
`palabra_clave_modelo` a un archivo .onnx.

hey_jarvis es el que viene por defecto porque es el que menos desentona
en un asistente de escritorio inspirado precisamente en ese.

Sobre el VAD
------------
El plan original decía "sustituir el anti-eco por VAD". Al implementarlo
se ve que no puede ser: el VAD contesta "¿esto es voz humana?", y la voz
de KALIX también lo es, así que no distingue su propio eco del usuario.

Lo que sí resuelve el eco es esta puerta: KALIX no dice su propia palabra
de activación, así que su voz ya no la abre. El VAD se usa para lo que
sirve de verdad — descartar activaciones falsas por ruido que no es voz.
"""
import numpy as np

import kalix_console  # noqa: F401


#: Fotograma que espera openWakeWord: 1280 muestras a 16 kHz = 80 ms.
MUESTRAS_POR_FOTOGRAMA = 1280

#: Modelos que trae el paquete. Ninguno dice "Kalix"; ver el módulo.
MODELOS_INCLUIDOS = ("alexa", "hey_mycroft", "hey_jarvis", "hey_rhasspy")


class DetectorPalabraClave:
    """
    Vigila el audio y avisa cuando suena la palabra de activación.

    Se le van dando fotogramas de 80 ms y responde si en ese momento ha
    reconocido la palabra. No guarda audio ni lo manda a ninguna parte.
    """

    def __init__(self, modelo="hey_jarvis", umbral=0.5, umbral_vad=0.5):
        self.modelo = modelo
        self.umbral = umbral
        self.umbral_vad = umbral_vad
        self._detector = None
        self._roto = False
        self.ultima_puntuacion = 0.0

    @property
    def disponible(self):
        return not self._roto

    def cargar(self):
        """
        Carga el modelo la primera vez. Devuelve None si no se puede, y
        quien llame decide si sigue sin puerta o se rinde.
        """
        if self._detector is not None or self._roto:
            return self._detector

        try:
            from openwakeword.model import Model
            from openwakeword.utils import download_models

            # Los modelos incluidos se bajan solos la primera vez; uno
            # propio es una ruta y ya está en el disco.
            if self.modelo in MODELOS_INCLUIDOS:
                download_models(model_names=[self.modelo])

            self._detector = Model(
                wakeword_models=[self.modelo],
                inference_framework="onnx",  # tflite no está en Windows
                # Descarta lo que no sea voz humana antes de puntuar: evita
                # que un portazo o la música abran la puerta.
                vad_threshold=self.umbral_vad,
            )
            print(f"[PALABRA CLAVE] 👂 Escuchando '{self.modelo}'. "
                  f"El micrófono ya no transcribe nada hasta oírla.")
        except Exception as e:
            print(f"[PALABRA CLAVE] ⚠️ No pude cargar el detector ({e}). "
                  f"KALIX seguirá escuchando sin puerta.")
            self._roto = True

        return self._detector

    def escuchar(self, fotograma):
        """
        ¿Suena la palabra en este fotograma?

        fotograma: bytes de PCM 16 bits a 16 kHz, o un array de numpy.
        """
        detector = self.cargar()
        if detector is None:
            return False

        if isinstance(fotograma, (bytes, bytearray)):
            fotograma = np.frombuffer(fotograma, dtype=np.int16)

        try:
            puntuaciones = detector.predict(fotograma)
        except Exception as e:
            print(f"[PALABRA CLAVE] ⚠️ Fallo al analizar ({e}). Abro la puerta.")
            self._roto = True
            return False

        self.ultima_puntuacion = max(puntuaciones.values(), default=0.0)
        return self.ultima_puntuacion >= self.umbral

    def reiniciar(self):
        """
        Olvida lo oído hasta ahora.

        Hace falta tras despertar: el modelo mantiene un búfer de contexto
        y sin limpiarlo la misma palabra volvería a dispararlo en los
        fotogramas siguientes.
        """
        if self._detector is not None:
            try:
                self._detector.reset()
            except Exception:
                pass
        self.ultima_puntuacion = 0.0
