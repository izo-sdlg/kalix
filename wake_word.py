"""
Palabra de activación local (FASE 8.5).

Hey Kalix usa la transcripción local de la misma captura de comandos.
VoiceEngine filtra el eco antes de abrir el permiso y de cancelar un turno.
No es un modelo acústico entrenado: consume Whisper y su latencia depende
del cierre de frase y de la transcripción. La llamada puede ir sola o con
una orden; no se pierde la orden esperando una segunda captura.

Se conservan los detectores openWakeWord para modelos acústicos explícitos
o rutas .onnx. Jarvis queda como modelo de laboratorio, no como nombre de
KALIX. Renombrar su archivo no cambia la frase aprendida por ese modelo.

Ni el VAD ni la palabra sustituyen al anti-eco: la voz sintetizada también
es voz y puede pronunciar el nombre al explicar su uso.
"""
import re
import numpy as np

import kalix_console  # noqa: F401


#: Fotograma que espera openWakeWord: 1280 muestras a 16 kHz = 80 ms.
MUESTRAS_POR_FOTOGRAMA = 1280
FRECUENCIA_MUESTREO = 16000

#: Modelos que trae el paquete. Ninguno dice "Kalix"; ver el módulo.
MODELOS_INCLUIDOS = ("alexa", "hey_mycroft", "hey_jarvis", "hey_rhasspy")

# Es reconocimiento de frase mediante Whisper, no un ONNX renombrado.
MODELO_KALIX = "hey_kalix"
_LLAMADA_KALIX = re.compile(
    r"^\s*[¿¡\"'«]*\s*(?:hey|ey)\s*[,;:]?\s+(?:kalix|c[aá]l[iy]x)"
    r"(?=$|[\s.,;:!?…»\"'])", re.IGNORECASE)


def separar_llamada_kalix(texto):
    """Reconoce solo la llamada al comienzo; conserva literalmente la orden.

    Calix/Cálix/Calyx son grafías observadas de la misma pronunciación.
    No se usan similitud
    difusa ni coincidencias dentro del dictado (p. ej. «escribe Hey Kalix»).
    """
    coincidencia = _LLAMADA_KALIX.match(texto or "")
    if coincidencia is None:
        return False, texto
    return True, texto[coincidencia.end():].lstrip(" \t\r\n.,;:!?…»\"'")


def normalizar_nombre_para_eco(texto):
    """Equipara grafías del nombre solo para contrastar una llamada con TTS."""
    return re.sub(r"\b(?:kalix|c[aá]l[iy]x)\b", "kalix", texto, flags=re.IGNORECASE)


class DetectorPalabraClavePareado:
    """Candidato de laboratorio: dos contextos independientes, mismo PCM horario.

    No altera preferencias ni mezcla muestras de crudo y residual dentro
    del contexto temporal de un modelo. Solo lo activa la sonda explícita.
    """
    def __init__(self, modelo="hey_jarvis", umbral=0.5, umbral_vad=0.5):
        self.modelo, self.umbral, self.umbral_vad = modelo, umbral, umbral_vad
        self.crudo = DetectorPalabraClave(modelo, umbral, umbral_vad)
        self.residual = DetectorPalabraClave(modelo, umbral, umbral_vad)
        self.ultima_puntuacion = 0.

    @property
    def disponible(self):
        return self.crudo.disponible and self.residual.disponible

    def cargar(self):
        crudo = self.crudo.cargar()
        residual = self.residual.cargar()
        return self if crudo is not None and residual is not None else None

    def escuchar_pareado(self, crudo, residual):
        if len(crudo) != len(residual):
            raise ValueError("Palabra: canales no alineados")
        reconocido_crudo = self.crudo.escuchar(crudo)
        reconocido_residual = self.residual.escuchar(residual)
        self.ultima_puntuacion = max(self.crudo.ultima_puntuacion,
                                    self.residual.ultima_puntuacion)
        return reconocido_crudo or reconocido_residual

    def reiniciar(self):
        self.crudo.reiniciar()
        self.residual.reiniciar()
        self.ultima_puntuacion = 0.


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
