"""Seguridad P1 de terminal: clasificador real por AST, ejecutor siempre simulado."""
import ast
import os
from pathlib import Path
import re
import subprocess
import threading
import time
from unittest.mock import Mock

import pytest

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture
def terminal():
    fuente = RAIZ / "terminal_agent.py"
    arbol = ast.parse(fuente.read_text(encoding="utf-8-sig"))
    arbol.body = [n for n in arbol.body if isinstance(n, ast.ClassDef)]
    from kalix_confirmaciones import RevisionOrden
    espacio = dict(os=os, re=re, subprocess=subprocess, time=time, threading=threading, RevisionOrden=RevisionOrden)
    exec(compile(arbol, str(fuente), "exec"), espacio)
    agente = espacio["TerminalAgent"](nivel_seguridad="estricto")
    agente._ejecutar_real = Mock(return_value="Salida simulada")
    return agente


ENCADENADOS = [
    "dir & copy a.txt b.txt", "DIR&copy a.txt b.txt", "dir && copy a.txt b.txt",
    "dir || copy a.txt b.txt", "dir | more", "dir; copy a.txt b.txt",
    "dir\ncopy a.txt b.txt", "dir\r\ncopy a.txt b.txt",
    'echo "texto & copy a.txt b.txt"', "echo texto ^& copy a.txt b.txt",
    "dir > salida.txt", "dir >> salida.txt", "dir 2> salida.txt", "dir < entrada.txt",
    "echo %ACCION%", "echo !ACCION!", "dir (copy a.txt b.txt)",
]


@pytest.mark.parametrize("comando", ENCADENADOS)
def test_sintaxis_shell_no_pasa_consulta_estricta(terminal, comando):
    assert terminal.clasificar(comando)[0] == "PELIGROSO"
    estado, mensaje = terminal.ejecutar(comando)
    assert estado == "bloqueado"
    assert "estricto" in mensaje
    terminal._ejecutar_real.assert_not_called()
    assert not terminal.hay_pendiente()


@pytest.mark.parametrize("forzar", [False, True])
def test_forzar_no_permite_ampersand_en_estricto(terminal, forzar):
    assert terminal.ejecutar("dir & copy a.txt b.txt", forzar=forzar)[0] == "bloqueado"
    terminal._ejecutar_real.assert_not_called()


def test_encadenamiento_normal_requiere_confirmacion_y_conserva_literal(terminal):
    terminal.actualizar_nivel_seguridad("normal")
    comando = "dir & copy Origen.txt DESTINO.txt"
    estado, mensaje = terminal.ejecutar(comando, timeout=7)
    assert estado == "confirmar"
    assert comando in mensaje
    terminal._ejecutar_real.assert_not_called()
    assert terminal.confirmar() == "Salida simulada"
    terminal._ejecutar_real.assert_called_once_with(comando, 7)
    terminal.confirmar()
    terminal._ejecutar_real.assert_called_once()


MUTADORES = [
    "date 01-01-2026", "DATE 1/1/2026", "date 01.01.2026", '"date" 01-01-2026',
    "date", "date /t 01-01-2026", "time 00:00", "TIME 5:30 pm", "time",
    "time.exe 17:30:00", "time /t 00:00", "route delete 0.0.0.0", "route ADD 10.0.0.0 MASK 255.0.0.0 10.0.0.1",
    "route CHANGE 0.0.0.0 10.0.0.1", "route /f print", "route -F print",
    "ROUTE.EXE /F", "route -p add 10.0.0.0 10.0.0.1", '"route.exe" delete 0.0.0.0',
    "route print -f", "route /fprint", "arp -d *", "ARP -D 10.0.0.1",
    "arp /d *", "arp -d*", "arp -s 10.0.0.1 00-AA-00-4F-2A-9C",
    "arp.exe /s 10.0.0.1 00-AA-00-4F-2A-9C", "arp -a -d *",
    "chcp 65001", "CHCP 850", '"chcp" 437', "chcp.exe 1252",
    "ipconfig /release", "IPCONFIG /renew", "ipconfig /release6", "ipconfig /renew6",
    "ipconfig /flushdns", "ipconfig /registerdns", "ipconfig /setclassid * NUEVA",
    "ipconfig /setclassid6 * NUEVA", "ipconfig /all /release",
]


@pytest.mark.parametrize("comando", MUTADORES)
def test_comando_con_parametros_mutadores_bloqueado_en_estricto(terminal, comando):
    nivel, motivo = terminal.clasificar(comando)
    assert nivel == "PELIGROSO", (comando, nivel, motivo)
    assert terminal.ejecutar(comando)[0] == "bloqueado"
    terminal._ejecutar_real.assert_not_called()


@pytest.mark.parametrize("comando", ["date 01-01-2026", "time 00:00", "route /f print",
                                    "arp -d *", "chcp 65001", "ipconfig /release"])
def test_mutacion_normal_requiere_confirmacion_explicita(terminal, comando):
    terminal.actualizar_nivel_seguridad("normal")
    estado, mensaje = terminal.ejecutar(comando)
    assert estado == "confirmar"
    assert "confirmar comando" in mensaje
    assert comando in mensaje
    terminal._ejecutar_real.assert_not_called()


CONSULTAS = [
    "dir", "dir /b", "whoami", "ping localhost", "date /t", "DATE/T", "date /?",
    '"date" /T', "time /t", "time/?", "route", "route /?", "route print",
    "ROUTE.EXE PRINT", "route -4 print", "route print -6", "route /p print",
    "route -p PRINT 10.*", "route print 2001:db8::*", "arp", "arp /?", "arp -a",
    "ARP.EXE -g", "arp -a -v", "arp -a 10.0.0.1 -N 10.0.0.2",
    "chcp", "CHCP /?", "ipconfig", "ipconfig /all", "ipconfig /displaydns",
    "ipconfig /allcompartments /all", "ipconfig /showclassid *",
    'ipconfig /showclassid "Conexión de área local"',
]


@pytest.mark.parametrize("comando", CONSULTAS)
def test_formas_de_consulta_explicitas_siguen_permitidas(terminal, comando):
    assert terminal.clasificar(comando)[0] == "SEGURO", comando
    assert terminal.ejecutar(comando) == ("ok", "Salida simulada")
    terminal._ejecutar_real.assert_called_once_with(comando, None)


@pytest.mark.parametrize("comando", ["date /desconocido", "time /t /desconocido", "route desconocido",
                                    "route print /desconocido", "arp -desconocido", "arp -a -sufijo",
                                    "chcp /desconocido", "ipconfig /desconocido"])
def test_parametros_no_verificados_no_se_prometen_consulta(terminal, comando):
    assert terminal.clasificar(comando)[0] == "PELIGROSO"
    assert terminal.ejecutar(comando)[0] == "bloqueado"
    terminal._ejecutar_real.assert_not_called()


def test_prohibicion_gana_incluso_en_encadenados_y_bajo(terminal):
    terminal.actualizar_nivel_seguridad("bajo")
    comando = "dir & format C:"
    assert terminal.clasificar(comando)[0] == "PROHIBIDO"
    assert terminal.ejecutar(comando, forzar=True)[0] == "bloqueado"
    terminal._ejecutar_real.assert_not_called()


def test_bajo_conserva_ejecucion_sin_confirmacion(terminal):
    terminal.actualizar_nivel_seguridad("bajo")
    assert terminal.ejecutar("chcp 65001")[0] == "ok"
    terminal._ejecutar_real.assert_called_once_with("chcp 65001", None)


def test_confirmar_mutacion_tras_cambio_a_estricto_no_elude_k03(terminal):
    terminal.actualizar_nivel_seguridad("normal")
    assert terminal.ejecutar("route /f print")[0] == "confirmar"
    terminal.actualizar_nivel_seguridad("estricto")
    assert "estricto" in terminal.confirmar()
    terminal._ejecutar_real.assert_not_called()
    assert not terminal.hay_pendiente()


def test_interprete_no_catalogado_conserva_politica_actual(terminal):
    assert terminal.clasificar("python -V")[0] == "NORMAL"
    assert terminal.ejecutar("python -V")[0] == "bloqueado"
    terminal.actualizar_nivel_seguridad("normal")
    assert terminal.ejecutar("python -V")[0] == "ok"


@pytest.mark.parametrize("comando", [
    "format.com C:",
    "format.exe /q D:",
    "for^mat C:",
    'f"or"mat C:',
    r"rmdir /q /s C:\\",
    r"rd /q /s C:\\",
    r"rmdir C:\ /s /q",
    "shutdown /t 0 /f",
    "shutdown -s -t 0 -f",
    "shutdown.exe /s /t:0 /f",
    "sh^utdown /t 0 /f",
    r"del /f /s /q C:\*",
])
def test_bypasses_de_comandos_prohibidos_son_bloqueados(terminal, comando):
    terminal.actualizar_nivel_seguridad("bajo")
    assert terminal.clasificar(comando)[0] == "PROHIBIDO", comando
    assert terminal.ejecutar(comando, forzar=True)[0] == "bloqueado"
    terminal._ejecutar_real.assert_not_called()


def test_variantes_no_prohibidas_siguen_siendo_peligrosas_y_consola_usa_oem(monkeypatch):
    from terminal_agent import TerminalAgent
    agente = TerminalAgent(nivel_seguridad="normal")
    assert agente.clasificar("shutdown /s /f /t 30")[0] == "PELIGROSO"
    assert agente.clasificar(r"rmdir /s /q C:\temp")[0] == "PELIGROSO"

    capturado = {}

    def fake_run(cmd, **kwargs):
        capturado.update(kwargs)
        return type("R", (), {"returncode": 0, "stdout": "canción", "stderr": ""})()

    monkeypatch.setattr("terminal_agent.subprocess.run", fake_run)
    salida = agente._ejecutar_real("dir")
    assert salida == "canción"
    assert capturado["encoding"] == ("oem" if os.name == "nt" else "utf-8")
