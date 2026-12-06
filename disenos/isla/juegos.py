"""Detección local para los avisos de la isla en Windows."""
import ctypes
import ntpath
import sys

import psutil


def _pantalla_exclusiva():
    # SHQueryUserNotificationState distingue Direct3D exclusivo (3) de
    # presentaciones y aplicaciones genéricas a pantalla completa (2 y 4).
    estado = ctypes.c_int()
    resultado = ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(estado))
    return estado.value == 3 if resultado == 0 else None


def _ejecutable_activo():
    import pywintypes
    import win32gui
    import win32process
    try:
        ventana = win32gui.GetForegroundWindow()
        if not ventana:
            return ""
        _, pid = win32process.GetWindowThreadProcessId(ventana)
    except pywintypes.error as exc:
        raise OSError("No se pudo consultar la ventana activa") from exc
    return psutil.Process(pid).exe() if pid and pid > 0 else ""


def detectar_juego(ejecutables):
    """Devuelve el motivo del silencio, cadena vacía en reposo o None sin señal."""
    if sys.platform != "win32":
        return None
    try:
        exclusivo = _pantalla_exclusiva()
    except (OSError, AttributeError):
        exclusivo = None
    if exclusivo:
        return "Direct3D en pantalla completa"
    try:
        ruta = _ejecutable_activo()
    except (ImportError, OSError, psutil.Error):
        return None
    if ntpath.basename(ruta).casefold() == "retroarch.exe":
        return "RetroArch"
    if ruta and any(ntpath.normcase(ruta) == ntpath.normcase(juego) for juego in ejecutables):
        return ntpath.basename(ruta)
    return "" if exclusivo is not None else None
