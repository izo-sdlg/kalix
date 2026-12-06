"""Safe audit evidence: executes existing class/function AST with mock hardware."""
import ast
import asyncio
import collections
import glob
import os
from pathlib import Path
import re
import struct
import sys
import threading
import time
import types
import uuid

import numpy as np

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent


def definitions(file, names, env):
    tree = ast.parse((ROOT / file).read_text(encoding="utf-8-sig"))
    body = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.name in names]
    exec(compile(ast.Module(body=body, type_ignores=[]), str(ROOT / file), "exec"), env)


env = dict(asyncio=asyncio, collections=collections, glob=glob, os=os, re=re,
           threading=threading, time=time, types=types, uuid=uuid, np=np)
env["FRASES_DE_CORTE"] = frozenset({"cancela", "cancelar", "para"})
env["limpiar_para_voz"] = str
env["wake_word"] = types.SimpleNamespace(MUESTRAS_POR_FOTOGRAMA=1280)
music = types.SimpleNamespace(unload=lambda: None, get_busy=lambda: False,
                            stop=lambda: None, load=lambda f: None, play=lambda: None)
env["pygame"] = types.SimpleNamespace(mixer=types.SimpleNamespace(music=music, quit=lambda: None), error=RuntimeError)
definitions("voice_engine.py", ["VoiceEngine"], env)
VoiceEngine = env["VoiceEngine"]


def voice():
    v = VoiceEngine.__new__(VoiceEngine)
    v.habilitada = True
    v.is_speaking = False
    v._audio_lock = threading.Lock()
    v._corte_id = 0
    v._dicho = collections.deque(maxlen=6)
    v.speech_id = 0
    v._tts_loop = asyncio.new_event_loop()
    v._tts_loop_thread = threading.Thread(target=v._tts_loop.run_forever, daemon=True)
    v._tts_loop_thread.start()
    return v


# Wake word passes the same 48 kHz data straight to a 16 kHz detector.
v = VoiceEngine.__new__(VoiceEngine)
v.palabra_clave_activa = True
v.is_speaking = False
signal = (np.sin(2 * np.pi * 1500 * np.arange(1280) / 48000) * 16000).astype(np.int16)
received = []
detector = types.SimpleNamespace(disponible=True, reiniciar=lambda: None,
    escuchar=lambda data: received.append(data) or True)
v._detector_palabra = detector
source = types.SimpleNamespace(SAMPLE_RATE=48000,
    stream=types.SimpleNamespace(read=lambda n: signal.tobytes()))
v._esperar_palabra_clave(source)
peak = np.argmax(np.abs(np.fft.rfft(np.frombuffer(received[0], dtype=np.int16))))
print("WAKE_RATE", {"source_hz": 48000, "detector_hz": 16000,
    "unchanged_pcm": received[0] == signal.tobytes(), "source_tone_hz": 1500,
    "detector_interprets_tone_hz": peak * 16000 / 1280})


# Stop loop while the normal voice worker is waiting for network synthesis.
v = voice()
entered = threading.Event()
async def pending(text, file):
    entered.set()
    await asyncio.sleep(3600)
v._generate_audio = pending
speaker = threading.Thread(target=v.speak_blocking, args=("audit mock",), daemon=True)
speaker.start()
assert entered.wait(2)
v.shutdown()
print("TTS_SHUTDOWN", {"tts_running": v._tts_loop.is_running(),
    "speaker_blocked": speaker.is_alive(), "audio_lock_held": v._audio_lock.locked()})
# Clean up mock task without modifying code or touching audio devices.
for task in asyncio.all_tasks(v._tts_loop):
    task.cancel()
v._tts_loop_thread = threading.Thread(target=v._tts_loop.run_forever, daemon=True)
v._tts_loop_thread.start()
speaker.join(2)
v._tts_loop.call_soon_threadsafe(v._tts_loop.stop)
v._tts_loop_thread.join(2)
v._tts_loop.close()


# A synthesis error still produces "eco" measured from silence.
v = voice()
async def failed(text, file):
    await asyncio.sleep(0.15)
    raise RuntimeError("mock synthesis unavailable: no playback")
v._generate_audio = failed
class SilentMic:
    CHUNK = 1024
    SAMPLE_WIDTH = 2
    def __init__(self): self.stream = self
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self, n):
        time.sleep(0.01)
        return struct.pack("<h", 40) * n
v.microphone = SilentMic()
result = v.calibrar_contra_mi_voz("audit mock", segundos_de_ruido=0.02, espera_maxima=0.2)
print("FALSE_ECHO_CALIBRATION", result)
v.shutdown()
v._tts_loop.close()


# Load camera bus without cv2/easyocr imports, then fake all frames.
env["_avisar"] = lambda text: None
definitions("vision_engine.py", ["CamaraCompartida"], env)
CamaraCompartida = env["CamaraCompartida"]
read_started = threading.Event()
read_release = threading.Event()
class BlockingCapture:
    def isOpened(self): return True
    def read(self):
        read_started.set()
        read_release.wait(2)
        return True, np.ones((1, 1, 3))
    def release(self): pass
bus = CamaraCompartida(calentamiento=0, abrir=BlockingCapture)
bus.suscribir("old")
assert read_started.wait(2)
closer = threading.Thread(target=bus.cancelar, args=("old",))
closer.start()
assert bus._parar.wait(2)
bus.suscribir("new")
read_release.set()
closer.join(2)
print("CAMERA_RESUBSCRIBE", {"subscribers": bus.suscriptores,
    "camera_active": bus.activa, "frame": bus.ultimo_fotograma(espera=0)})
bus.cancelar("new")


env["deque"] = collections.deque
env["MUNECA"], env["BASE_INDICE"], env["PULGAR"], env["INDICE"] = 0, 5, 4, 8
env["POSES"] = {"Closed_Fist": "gesto_parar", "Victory": "gesto_colocar_ventana"}
env["LLAVE"] = "Open_Palm"
definitions("gestos_engine.py", ["Mano", "InterpreteDeGestos", "pellizco"], env)
env["CONSUMIDOR"] = "gestos"
env["RUTA_MODELO"] = "unused"
env["_avisar_consola"] = lambda msg: None
definitions("gestos_camara.py", ["BucleDeGestos", "manos_desde_resultado"], env)


# Failing camera gives success from arrancar and permanent idle loop.
class ClosedCapture:
    def isOpened(self): return False
    def release(self): pass
class Detector:
    def recognize_for_video(self, image, ts): return types.SimpleNamespace()
    def close(self): pass
bus = CamaraCompartida(calentamiento=0, abrir=ClosedCapture)
b = env["BucleDeGestos"](bus, lambda i: None, crear_detector=Detector)
b.arrancar()
time.sleep(0.05)
print("GESTURE_CAMERA_FAILURE", {"arrancar_returned": True, "gesture_active": b.activo,
    "gesture_error": b.error, "camera_error": bus.error, "camera_active": bus.activa})
b.parar()


# The GUI measurement uses pixel geometry, runtime uses anisotropic normalized geometry.
points = [(0.5, 0.5)] * 21
points[0] = (0.5, 0.5)
points[5] = (0.5, 0.7)
points[4] = (0.5, 0.5)
points[8] = (0.59, 0.5)
pixels = [(x * 640, y * 480) for x, y in points]
runtime_ratio = env["pellizco"](points)
measured_ratio = env["pellizco"](pixels)
intentions = env["InterpreteDeGestos"]().observar([env["Mano"](points)], 0)
print("GESTURE_RATIO", {"runtime_ratio": round(runtime_ratio, 4),
    "measurement_ratio": round(measured_ratio, 4), "close_threshold": 0.48,
    "runtime_intentions": intentions})


# Changing the configured model while an earlier load is in flight keeps the old model.
env["sr"] = types.SimpleNamespace(Microphone=lambda **kw: object())
entered = threading.Event()
release_model = threading.Event()
class FakeWhisper:
    def __init__(self, model, **kwargs):
        self.model = model
        entered.set()
        release_model.wait(2)
sys.modules["faster_whisper"] = types.SimpleNamespace(WhisperModel=FakeWhisper)
v = VoiceEngine.__new__(VoiceEngine)
v._whisper = None
v._whisper_lock = threading.Lock()
v._whisper_roto = False
v.whisper_modelo = "small"
v.whisper_computo = "int8"
v._detector_palabra = None
v.recognizer = types.SimpleNamespace(energy_threshold=300, dynamic_energy_threshold=True)
loader = threading.Thread(target=v._cargar_whisper)
loader.start()
assert entered.wait(2)
class NewConfig:
    def get(self, section, key, default=None):
        return {("Voice", "whisper_modelo"): "medium"}.get((section, key), default)
v.aplicar_config(NewConfig())
release_model.set()
loader.join(2)
print("WHISPER_CONFIG_RACE", {"configured": v.whisper_modelo, "actually_loaded": v._whisper.model})


# Screen OCR tasks share a single temporary file even for different monitors.
definitions("vision_engine.py", ["VisionEngine"], env)
V = env["VisionEngine"]
v = V.__new__(V)
v.temp_image_path = str(ROOT / ".audit_tmp" / "fake_vision_temp.png")
a_captured = threading.Event()
b_captured = threading.Event()
a_finished = threading.Event()
results = {}
def capture(index):
    if index == 1:
        Path(v.temp_image_path).write_text("SCREEN_A")
        a_captured.set()
        b_captured.wait(2)
    else:
        a_captured.wait(2)
        Path(v.temp_image_path).write_text("SCREEN_B")
        b_captured.set()
    return v.temp_image_path
class FakeReader:
    def readtext(self, file, **kwargs):
        if threading.current_thread().name == "ocr_b":
            a_finished.wait(2)
        return [Path(file).read_text()]
v.capture_screen = capture
v._get_reader = FakeReader
def read(index):
    try:
        results[index] = v.read_screen(index)
    except Exception as error:
        results[index] = type(error).__name__
    finally:
        if index == 1: a_finished.set()
a = threading.Thread(target=read, args=(1,), name="ocr_a")
b = threading.Thread(target=read, args=(2,), name="ocr_b")
a.start()
b.start()
a.join(2)
b.join(2)
print("OCR_TEMP_RACE", results)
