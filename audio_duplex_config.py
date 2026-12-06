"""Opciones explícitas de sonda y selección guardada del audio del producto."""
from pathlib import Path

_opciones = None


def configurar_arranque(biblioteca, stt_pareado=True, directorio_registro=None):
    global _opciones
    ruta = Path(biblioteca).resolve()
    if not (ruta / "pywebrtc_audio").is_dir():
        raise ValueError(f"No está pywebrtc_audio en {ruta}")
    _opciones = {"biblioteca": ruta, "stt_pareado": bool(stt_pareado)}
    if directorio_registro is not None:
        _opciones["directorio_registro"] = Path(directorio_registro).resolve()


def opciones_de_arranque():
    return dict(_opciones) if _opciones else None


def opciones_para_producto(config):
    """La sonda tiene prioridad; el producto conserva AEC si está seleccionado.

    No abre dispositivos ni graba audio. Un backend elegido pero ausente
    falla claramente, en lugar de volver al eco sin avisar.
    """
    explicitas = opciones_de_arranque()
    if explicitas is not None:
        return explicitas
    if config is None or config.get("Voice", "audio_backend") != "aec_continuo":
        return None
    from kalix_paths import project_root
    biblioteca = project_root() / "kalix_backups" / "aec_laboratorio" / "pywebrtc_0_2_0"
    if not (biblioteca / "pywebrtc_audio").is_dir():
        raise RuntimeError(f"Falta el backend anti-eco seleccionado: {biblioteca}")
    return {"biblioteca": biblioteca, "stt_pareado": True}
