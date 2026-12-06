"""Medición de picos por aplicación de salida. Los objetos COM viven en un solo hilo."""
import math
import threading
import time

from PyQt6.QtCore import QThread, pyqtSignal

try:
    import comtypes
    import psutil
    from pycaw.pycaw import (
        AudioUtilities, DEVICE_STATE, EDataFlow, IAudioMeterInformation,
        IAudioSessionControl2, IAudioSessionManager2, ISimpleAudioVolume,
    )
except (ImportError, OSError):
    comtypes = None


def output_sessions(selected):
    """Enumera salidas activas y conserva medidores solo del ejecutable elegido."""
    devices = AudioUtilities.GetDeviceEnumerator().EnumAudioEndpoints(
        EDataFlow.eRender.value, DEVICE_STATE.ACTIVE.value)
    names, meters = set(), []
    readable = False
    for i in range(devices.GetCount()):
        try:
            device = devices.Item(i)
            manager = device.Activate(IAudioSessionManager2._iid_, comtypes.CLSCTX_ALL, None)
            sessions = manager.QueryInterface(IAudioSessionManager2).GetSessionEnumerator()
            count = sessions.GetCount()
            readable = True
        except (OSError, comtypes.COMError):
            continue
        for j in range(count):
            try:
                session = sessions.GetSession(j).QueryInterface(IAudioSessionControl2)
                pid = session.GetProcessId()
                if not pid or session.GetState() == 2:
                    continue
                name = psutil.Process(pid).name().casefold()
                names.add(name)
                if name == selected:
                    meters.append((session.QueryInterface(IAudioMeterInformation),
                                   session.QueryInterface(ISimpleAudioVolume)))
            except (OSError, comtypes.COMError, psutil.Error):
                continue
    if not readable:
        raise OSError("Sin acceso a salidas de audio")
    return sorted(names), meters


def peak_level(meters):
    values = []
    for meter, volume in meters:
        try:
            values.append(0.0 if volume.GetMute() else meter.GetPeakValue())
        except (OSError, comtypes.COMError):
            continue
    return max(values, default=0.0)


class AudioMonitor(QThread):
    catalog = pyqtSignal(object, str)
    sample = pyqtSignal(str, float, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.condition = threading.Condition()
        self.request = ("", False)
        self.stopping = False

    def observe(self, source, discover=False):
        with self.condition:
            self.request = (source, discover)
            self.condition.notify()
        if (source or discover) and not self.isRunning() and not self.stopping:
            self.start()

    def shutdown(self):
        with self.condition:
            self.stopping = True
            self.condition.notify()
        self.wait()

    def run(self):
        if comtypes is None:
            self.catalog.emit([], "El medidor de Windows no está disponible.")
            return
        try:
            comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        except (OSError, comtypes.COMError):
            self.catalog.emit([], "No se pudo iniciar el medidor de Windows.")
            return
        try:
            self._monitor()
        finally:
            comtypes.CoUninitialize()

    def _monitor(self):
        previous = None
        meters = []
        next_scan = last_emit = 0.
        last_catalog = last_sample = None
        while True:
            with self.condition:
                if self.request == ("", False):
                    meters.clear()
                    previous = last_catalog = last_sample = None
                self.condition.wait_for(lambda: self.stopping or self.request != ("", False))
                if self.stopping:
                    return
                request = self.request
            source, discover = request
            now = time.monotonic()
            if previous != request or now >= next_scan:
                if previous != request:
                    last_sample = None
                try:
                    names, meters = output_sessions(source)
                    error = ""
                except (OSError, comtypes.COMError):
                    names, meters, error = [], [], "No se pudo leer el mezclador de Windows."
                catalog = (names, error)
                if discover and (catalog != last_catalog or previous != request):
                    self.catalog.emit(*catalog)
                last_catalog = catalog
                next_scan = now + 2.0
                previous = request
            if source:
                level = peak_level(meters)
                status = error or ("En silencio" if meters else "Esperando a la aplicación")
                if source in names and not meters:
                    status = "Medidor no disponible"
                if level > .003:
                    status = "Sonando"
                sample = (source, round(level, 4), status)
                if sample != last_sample or (level > .003 and now - last_emit >= .1):
                    self.sample.emit(*sample)
                    last_sample = sample
                    last_emit = now
            else:
                last_sample = None
            with self.condition:
                delay = .04 if meters else max(.04, next_scan - time.monotonic())
                self.condition.wait_for(lambda: self.stopping or self.request != request, delay)


def dance_strength(peak):
    """Escala perceptual con puerta de silencio para evitar temblor entre temas."""
    return min(1.0, math.sqrt(max(0.0, peak - .003)) * 1.7)
