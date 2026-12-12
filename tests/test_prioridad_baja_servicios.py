"""Regresiones P3: agenda semanal y resúmenes de Calendar/Gmail.

Solo se utilizan bases temporales y clientes de Google simulados.
"""
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import kalix_database  # noqa: E402
from google_agent import GoogleAgent  # noqa: E402
from kalix_database import KalixDatabase  # noqa: E402
from kalix_scheduler import KalixScheduler  # noqa: E402


CREACION = datetime(2026, 10, 1, 8, 30)  # jueves


@pytest.fixture
def agenda(tmp_path, monkeypatch):
    class RelojFijo(datetime):
        @classmethod
        def now(cls, tz=None):
            return CREACION

    monkeypatch.setattr(kalix_database, "datetime", RelojFijo)
    return KalixDatabase(str(tmp_path / "agenda.db"))


def dias_de_ejecucion(tarea):
    lunes = datetime(2026, 10, 5, 8, 30)
    return [
        dia for dia in range(7)
        if KalixScheduler._toca_hoy(tarea, lunes + timedelta(days=dia))
    ]


@pytest.mark.parametrize("opciones", [{}, {"dia_semana": -1}, {"dia_semana": None}])
def test_semanal_sin_dia_guarda_el_dia_de_creacion(agenda, opciones):
    agenda.agregar_tarea("Rutina semanal", "macro:rutina", "08:30",
                         repeticion="semanal", **opciones)

    tarea = agenda.obtener_tareas_programadas()[0]

    assert tarea["dia_semana"] == 3
    assert dias_de_ejecucion(tarea) == [3]
    assert agenda.obtener_tareas_pendientes()[0][1:] == (
        "macro:rutina", "Rutina semanal", "08:30")


def test_semanal_con_dia_explicito_lo_conserva(agenda):
    agenda.agregar_tarea("Rutina del lunes", "macro:rutina", "08:30",
                         repeticion="semanal", dia_semana=0)

    assert dias_de_ejecucion(agenda.obtener_tareas_programadas()[0]) == [0]


@pytest.mark.parametrize("dia_guardado", [-1, None])
def test_semanal_antigua_resuelve_el_dia_desde_su_fecha(agenda, dia_guardado):
    tarea_id = agenda.agregar_tarea("Rutina antigua", "macro:rutina", "08:30",
                                   repeticion="semanal")
    conexion = sqlite3.connect(agenda.db_path)
    try:
        conexion.execute("UPDATE tareas SET dia_semana = ? WHERE id = ?",
                         (dia_guardado, tarea_id))
        conexion.commit()
    finally:
        conexion.close()

    tarea = agenda.obtener_tareas_programadas()[0]

    assert tarea["fecha_creacion"] == "2026-10-01 08:30:00"
    assert dias_de_ejecucion(tarea) == [3]


@pytest.mark.parametrize("fecha", ["", "fecha ilegible"])
def test_semanal_sin_dia_ni_fecha_no_se_convierte_en_diaria(fecha):
    tarea = {"repeticion": "semanal", "dia_semana": -1,
             "fecha_creacion": fecha}

    assert dias_de_ejecucion(tarea) == []


def calendario_simulado(eventos):
    agente = object.__new__(GoogleAgent)
    cliente = Mock()
    cliente.events.return_value.list.return_value.execute.return_value = {
        "items": eventos}
    agente.calendar_service = cliente
    return agente


def test_evento_de_dia_completo_no_inventa_una_hora():
    agente = calendario_simulado([
        {"summary": "Cumpleaños", "start": {"date": "2026-10-01"}},
    ])

    resultado = agente.get_upcoming_events()

    assert "Cumpleaños" in resultado
    assert "todo el día" in resultado
    assert "a las" not in resultado


def test_evento_con_hora_conserva_su_presentacion():
    agente = calendario_simulado([
        {"summary": "Reunión", "start": {
            "dateTime": "2026-10-01T15:00:00Z"}},
    ])

    resultado = agente.get_upcoming_events()

    assert "Reunión" in resultado
    local = datetime.fromisoformat("2026-10-01T15:00:00+00:00").astimezone()
    assert local.strftime("a las %I:%M %p") in resultado
    assert "todo el día" not in resultado


def gmail_simulado(resultado):
    agente = object.__new__(GoogleAgent)
    mensajes = Mock()
    mensajes.list.return_value.execute.return_value = resultado
    mensajes.get.return_value.execute.return_value = {
        "payload": {"headers": [
            {"name": "From", "value": "Ana <ana@example.invalid>"},
            {"name": "Subject", "value": "Asunto de prueba"},
        ]}}
    agente.gmail_service = SimpleNamespace(users=lambda: SimpleNamespace(
        messages=lambda: mensajes))
    return agente, mensajes


def test_gmail_muestra_limitada_no_se_anuncia_como_total_y_filtra_inbox():
    agente, mensajes = gmail_simulado({
        "messages": [{"id": "uno"}, {"id": "dos"}],
        "resultSizeEstimate": 50,
    })

    resultado = agente.leer_correos_no_leidos(max_results=2)

    mensajes.list.assert_called_once_with(
        userId="me", q="in:inbox is:unread category:primary", maxResults=2)
    assert resultado.startswith("Te muestro 2 correos sin leer")
    assert "Tienes 2 correos" not in resultado
    assert "50 correos" not in resultado
    assert mensajes.get.call_count == 2


def test_gmail_avisa_si_quedan_paginas_sin_recorrerlas():
    agente, mensajes = gmail_simulado({
        "messages": [{"id": "uno"}], "nextPageToken": "pagina-siguiente",
    })

    resultado = agente.leer_correos_no_leidos(max_results=1)

    assert resultado.startswith("Te muestro 1 correo sin leer")
    assert "Hay más correos sin leer" in resultado
    assert mensajes.list.call_count == 1


def test_gmail_bandeja_principal_vacia_conserva_el_aviso():
    agente, mensajes = gmail_simulado({"messages": []})

    assert agente.leer_correos_no_leidos() == (
        "No tienes correos sin leer en tu bandeja principal.")
    mensajes.get.assert_not_called()


def test_gmail_recientes_lee_solo_cabeceras_con_cliente_independiente(monkeypatch):
    from contextlib import nullcontext
    agente, _ = gmail_simulado({})
    agente.creds = object()
    agente.requiere_autorizacion = False
    aislado, mensajes = gmail_simulado({"messages": [{"id": "a"}, {"id": "b"}]})
    mensajes.get.return_value.execute.side_effect = [
        {"payload": {"headers": [{"name": "from", "value": "Ana <ana@example.invalid>"},
                                 {"name": "subject", "value": "Revisión"}]}}, {},
    ]
    construir = Mock(return_value=nullcontext(aislado.gmail_service))
    monkeypatch.setattr("google_agent.build", construir)
    assert agente.correos_recientes() == [("Ana", "Revisión"), ("Remitente desconocido", "(sin asunto)")]
    mensajes.list.assert_called_once_with(userId="me", labelIds=["INBOX"], maxResults=5)
    for identificador, llamada in zip(("a", "b"), mensajes.get.call_args_list, strict=True):
        assert llamada.kwargs == dict(userId="me", id=identificador, format="metadata",
                                      metadataHeaders=["From", "Subject"])
    agente.requiere_autorizacion = True
    assert agente.correos_recientes() is None
    construir.assert_called_once_with("gmail", "v1", credentials=agente.creds)


def test_gmail_recientes_distingue_token_revocado_y_fallo_temporal(monkeypatch):
    from google.auth.exceptions import RefreshError
    agente, _ = gmail_simulado({})
    agente.requiere_autorizacion = False
    agente.creds = object()
    construir = Mock(side_effect=[RefreshError("revocado"), RefreshError("temporal", retryable=True)])
    monkeypatch.setattr("google_agent.build", construir)
    assert agente.correos_recientes() is None
    with pytest.raises(RefreshError, match="temporal"):
        agente.correos_recientes()


def test_scheduler_acepta_horas_24h_sin_cero_inicial():
    reloj = SimpleNamespace(
        _pendientes={}, _reintentos={}, _toca_hoy=KalixScheduler._toca_hoy,
    )
    ahora = datetime(2026, 10, 1, 8, 5)
    horas = KalixScheduler._horas_validas(ahora)
    assert "08:05" in horas
    assert "8:05" in horas
    assert "8:05 AM" in horas
    tarea = {
        "id": 99, "hora": "8:05", "repeticion": "diaria",
        "dia_semana": 3, "ultima_ejecucion": "",
    }
    assert KalixScheduler._debe_dispararse(reloj, tarea, ahora, horas) is True

    medianoche = datetime(2026, 10, 1, 0, 5)
    horas_00 = KalixScheduler._horas_validas(medianoche)
    assert "00:05" in horas_00 and "0:05" in horas_00 and ":05" not in horas_00
