"""El reporte por voz debe medir CPU aunque sea la primera consulta del hilo."""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import kalix_heart


def test_primer_reporte_usa_un_intervalo_valido(monkeypatch):
    def cpu_percent(interval=None):
        # La lectura sin intervalo no tiene una muestra previa en este hilo.
        return 80.0 if interval is not None and interval > 0 else 0.0

    monkeypatch.setattr(kalix_heart.psutil, "cpu_percent", cpu_percent)
    monkeypatch.setattr(kalix_heart.psutil, "virtual_memory", lambda: SimpleNamespace(
        percent=50, used=4 * 1024 ** 3, total=8 * 1024 ** 3))
    monkeypatch.setattr(kalix_heart.SystemMonitor, "_metricas_lentas", lambda self: {
        "disco": 30, "disco_libre_gb": 100, "uptime": "1h 0m",
        "temperatura": None, "bateria": None, "top_procesos": [],
    })

    reporte = kalix_heart.SystemMonitor.reporte_completo()

    assert "CPU al 80%" in reporte
    assert "RAM al 50% (4.0 de 8.0 GB)" in reporte
