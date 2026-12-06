"""Enrutamiento y respaldo de OpenAI, sin claves reales ni llamadas de red."""
import ast
import base64
import io
import json
from pathlib import Path
import re
import sys
import threading
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture
def llm():
    source = Path(__file__).resolve().parents[1] / "llm_router.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    tree.body = [n for n in tree.body if isinstance(n, ast.ClassDef)]
    scope = dict(re=re, requests=requests, json=json, time=time, base64=base64, io=io)
    exec(compile(tree, str(source), "exec"), scope)
    return SimpleNamespace(**scope)


@pytest.fixture
def router(llm):
    r = object.__new__(llm.LLMRouter)
    r.settings = {"gemini_simple": True, "save_history": True}
    r.config = SimpleNamespace(get=lambda cat, key, default=None: r.settings.get(key, default))
    r.openai_key, r.openai_model = "clave-falsa", "gpt-6-luna"
    r.default_provider = "openai"
    r._historial_openai = []
    r._openai_lock = threading.RLock()
    r.personalidad = "KALIX"
    r._enriquecer_con_memoria = lambda p: p
    r._limitados_hasta = {}
    r.proveedor_disponible = lambda p: p in r.CADENA_RESPALDO
    r.query_gemini = Mock(return_value="Gemini")
    r.query_ollama = Mock(return_value="Local")
    return r


def respuesta(text="OpenAI"):
    return Mock(status_code=200, json=lambda: {"output": [
        {"type": "reasoning"}, {"type": "message", "content": [
            {"type": "output_text", "text": text}]}]})


def test_openai_no_requiere_contabilidad_local(router, monkeypatch):
    post = Mock(return_value=respuesta())
    monkeypatch.setattr(requests, "post", post)
    assert router.generate("Explica cómo funciona un motor") == "OpenAI"
    payload = post.call_args.kwargs["json"]
    assert payload["model"] == "gpt-6-luna"
    assert payload["max_output_tokens"] == 2048
    assert payload["instructions"] == "KALIX"
    assert payload["store"] is False
    assert "tools" not in payload
    assert router._historial_openai[-1]["content"] == "OpenAI"


@pytest.mark.parametrize("tarea", ["simple", "traduccion", "reescritura", "formato", "resumen_breve"])
def test_tareas_sencillas_no_llaman_openai(router, monkeypatch, tarea):
    post = Mock()
    monkeypatch.setattr(requests, "post", post)
    assert router.generate("Texto breve para transformar", tarea=tarea) == "Gemini"
    post.assert_not_called()


@pytest.mark.parametrize("prompt,tarea", [("Hola", None), ("Resuelve la ecuación diferencial", None)])
def test_una_pregunta_corta_no_es_siempre_sencilla(router, monkeypatch, prompt, tarea):
    post = Mock(return_value=respuesta())
    monkeypatch.setattr(requests, "post", post)
    expected = "Gemini" if prompt == "Hola" else "OpenAI"
    assert router.generate(prompt, tarea=tarea) == expected
    assert post.call_count == (0 if expected == "Gemini" else 1)


def test_material_extenso_conserva_principal(router, monkeypatch):
    post = Mock(return_value=respuesta())
    monkeypatch.setattr(requests, "post", post)
    assert router.generate("a"*6001, tarea="traduccion") == "OpenAI"
    post.assert_called_once()


def test_tarea_sencilla_no_escala_a_openai_si_falla_gemini(router, llm, monkeypatch):
    router.query_gemini.side_effect = llm.SinConexion("caído", "gemini")
    post = Mock()
    monkeypatch.setattr(requests, "post", post)
    assert router.generate("hola") == "Local"
    post.assert_not_called()


@pytest.mark.parametrize("code", ["insufficient_quota", "credit_balance_exhausted",
    "organization_spend_limit_exceeded", "project_spend_limit_exceeded"])
@pytest.mark.parametrize("fallback", [True, False])
def test_limite_externo_desvia_a_gemini_sin_reintentar(router, monkeypatch, code, fallback):
    post = Mock(return_value=Mock(status_code=429, json=lambda: {"error": {"code": code}}))
    monkeypatch.setattr(requests, "post", post)
    assert router.generate("Planifica mi proyecto", con_respaldo=fallback) == "Gemini"
    assert post.call_count == 1
    assert router.generate("Ahora analiza el proyecto") == "Gemini"
    assert post.call_count == 1
    assert router.motivo_enrutamiento == "cuota de OpenAI"


def test_recuperacion_tras_cuarentena_vuelve_a_openai(router, monkeypatch):
    router._openai_cuota_hasta = 1
    monkeypatch.setattr(time, "monotonic", lambda: 2)
    post = Mock(return_value=respuesta())
    monkeypatch.setattr(requests, "post", post)
    assert router.generate("Analiza mis opciones") == "OpenAI"


def test_limite_externo_y_gemini_caido_conservan_ollama(router, llm, monkeypatch):
    post = Mock(return_value=Mock(status_code=429,
        json=lambda: {"error": {"code": "project_spend_limit_exceeded"}}))
    monkeypatch.setattr(requests, "post", post)
    router.query_gemini.side_effect = llm.SinCredenciales("sin clave", "gemini")
    assert router.generate("Ayúdame a programar") == "Local"
    assert post.call_count == 1


def test_timeout_no_reintenta_llamada_de_pago(router, monkeypatch):
    post = Mock(side_effect=requests.exceptions.Timeout())
    monkeypatch.setattr(requests, "post", post)
    assert router.generate("Explica la fotosíntesis") == "Gemini"
    assert post.call_count == 1


def test_vision_comparte_el_respaldo_por_limite_externo(router, monkeypatch, tmp_path):
    from PIL import Image
    path = tmp_path / "pantalla.png"
    Image.new("RGB", (1500, 1100), "white").save(path)
    post = Mock(return_value=respuesta())
    monkeypatch.setattr(requests, "post", post)
    assert router.query_vision("Analiza esta pantalla", str(path)) == "OpenAI"
    part = post.call_args.kwargs["json"]["input"][-1]["content"][1]
    assert part["type"] == "input_image"
    router._openai_cuota_hasta = time.monotonic()+100
    router._query_vision_gemini = Mock(return_value="Visión Gemini")
    post.reset_mock()
    assert router.query_vision("Analiza otra pantalla", str(path)) == "Visión Gemini"
    post.assert_not_called()


@pytest.mark.parametrize("metodo,args,tarea", [
    ("traducir", {"texto": "Buenos días"}, "traduccion"),
    ("parafrasear", {"texto": "Un texto breve"}, "reescritura"),
    ("generar_cita", {"datos": "Autor, título, 2020"}, "formato"),
    ("resumir", {"texto": "Un texto breve", "longitud": "breve"}, "resumen_breve"),
    ("explicar", {"tema": "Electromagnetismo"}, None),
    ("resolver_paso_a_paso", {"problema": "x²=4"}, None),
    ("analizar_estructura", {"texto": "Tesis y argumentos"}, None),
])
def test_modo_estudiante_identifica_el_tipo_de_tarea(router, monkeypatch, metodo, args, tarea):
    from student_mode import StudentMode
    post = Mock(return_value=respuesta())
    monkeypatch.setattr(requests, "post", post)
    estudiante = StudentMode(router)
    result = getattr(estudiante, metodo)(**args)
    assert result == ("Gemini" if tarea is not None else "OpenAI")
