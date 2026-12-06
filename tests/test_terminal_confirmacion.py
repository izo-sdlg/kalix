"""Confirmar nunca elude la política vigente ni repite una ejecución.

El ejecutor de comandos se sustituye siempre; no se utiliza la consola real.
"""
import sys
import time
from pathlib import Path
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from terminal_agent import TerminalAgent


@pytest.fixture
def terminal():
    agente = TerminalAgent(nivel_seguridad="normal")
    agente._ejecutar_real = Mock(return_value="Salida simulada")
    assert agente.ejecutar("del temporal.txt", timeout=7)[0] == "confirmar"
    return agente


def test_cambiar_a_estricto_bloquea_la_confirmacion_anterior(terminal):
    terminal.actualizar_nivel_seguridad("estricto")

    assert "estricto" in terminal.confirmar()
    terminal._ejecutar_real.assert_not_called()
    assert not terminal.hay_pendiente()
    assert "No hay ningún comando pendiente" in terminal.confirmar()


@pytest.mark.parametrize("nivel", ["normal", "bajo"])
def test_confirmar_autorizado_ejecuta_solo_una_vez(terminal, nivel):
    terminal.actualizar_nivel_seguridad(nivel)

    assert terminal.confirmar() == "Salida simulada"
    terminal._ejecutar_real.assert_called_once_with("del temporal.txt", 7)
    assert not terminal.hay_pendiente()
    terminal.confirmar()
    terminal._ejecutar_real.assert_called_once()


def test_confirmar_reclasifica_y_respeta_prohibiciones_nuevas(terminal, monkeypatch):
    monkeypatch.setattr(terminal, "clasificar", lambda comando: (
        "PROHIBIDO", "una prohibición nueva"))

    assert "No voy a ejecutar eso" in terminal.confirmar()
    terminal._ejecutar_real.assert_not_called()
    assert not terminal.hay_pendiente()


def test_confirmacion_caducada_no_ejecuta(terminal):
    terminal._pendiente["creado"] = time.time() - terminal.VALIDEZ_CONFIRMACION - 1

    assert "Pasó demasiado tiempo" in terminal.confirmar()
    terminal._ejecutar_real.assert_not_called()
    assert not terminal.hay_pendiente()
