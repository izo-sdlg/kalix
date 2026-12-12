"""Regresiones P2 aisladas: sin .env, credenciales, red ni memoria productiva."""
import ast
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import math
import os
from pathlib import Path
import re
import sys
import threading
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import requests

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import config_manager  # noqa: E402
import google_agent  # noqa: E402
import kalix_database  # noqa: E402
import kalix_paths  # noqa: E402
import verify_env  # noqa: E402
from comms_manager import CommsManager  # noqa: E402
from config_manager import ConfigManager  # noqa: E402
from google_agent import GoogleAgent  # noqa: E402
from kalix_database import KalixDatabase  # noqa: E402


def clases_aisladas(nombre, **dependencias):
    """Ejecuta las clases reales sin imports/inicializaciones de su módulo."""
    fuente = RAIZ / (nombre + ".py")
    arbol = ast.parse(fuente.read_text(encoding="utf-8-sig"))
    arbol.body = [nodo for nodo in arbol.body if isinstance(nodo, ast.ClassDef)]
    espacio = {"__name__": "regresion_" + nombre, **dependencias}
    exec(compile(arbol, str(fuente), "exec"), espacio)
    return SimpleNamespace(**espacio)


@pytest.fixture
def llm(monkeypatch):
    # No importa llm_router: su load_dotenv() podría abrir el archivo real.
    modulo = clases_aisladas("llm_router", os=os, re=re, time=time,
                             requests=requests, json=json)
    monkeypatch.setattr(time, "sleep", lambda segundos: None)
    return modulo


def router_simulado(llm, disponibles=("agy_cli", "ollama")):
    router = object.__new__(llm.LLMRouter)
    router.default_provider = "agy_cli"
    router.ultimo_proveedor = None
    router.ultimo_error_respaldo = ""
    router._limitados_hasta = {}
    router.ollama_url = "http://localhost.invalid:11434"
    router.ollama_model = "modelo-local"
    router.personalidad = "Texto de sistema de prueba"
    router._enriquecer_con_memoria = lambda texto: texto
    router.proveedor_disponible = lambda proveedor: proveedor in disponibles
    return router


def test_config_instancias_no_revierten_preferencias(tmp_path):
    ruta = tmp_path / "preferencias.json"
    neural = ConfigManager(ruta)
    ventana = ConfigManager(ruta)

    neural.set("Paths", "download_folder", "C:/nueva-carpeta")
    ventana.set_many({"GUI": {"window_width": 1111}})

    resultado = ConfigManager(ruta)
    assert resultado.get("Paths", "download_folder") == "C:/nueva-carpeta"
    assert resultado.get("GUI", "window_width") == 1111


def test_config_escrituras_concurrentes_fusionan_parches(tmp_path):
    ruta = tmp_path / "preferencias.json"
    instancias = [ConfigManager(ruta) for _ in range(8)]
    comienzo = threading.Barrier(len(instancias))

    def guardar(par):
        indice, config = par
        comienzo.wait(timeout=5)
        config.set("Prueba", f"clave_{indice}", indice)

    with ThreadPoolExecutor(max_workers=len(instancias)) as pool:
        list(pool.map(guardar, enumerate(instancias)))

    datos = json.loads(ruta.read_text(encoding="utf-8"))
    assert datos["Prueba"] == {f"clave_{i}": i for i in range(8)}
    assert list(tmp_path.glob("*.tmp")) == []


def test_config_set_intencional_restaura_incluso_valor_de_snapshot(tmp_path):
    ruta = tmp_path / "preferencias.json"
    primera, segunda = ConfigManager(ruta), ConfigManager(ruta)
    valor_original = segunda.get("GUI", "window_width")
    primera.set("GUI", "window_width", 1900)

    segunda.set("GUI", "window_width", valor_original)

    assert ConfigManager(ruta).get("GUI", "window_width") == valor_original


def test_config_reset_reemplaza_categoria_sin_revertir_otras(tmp_path):
    ruta = tmp_path / "preferencias.json"
    primera, segunda = ConfigManager(ruta), ConfigManager(ruta)
    primera.set_many({"GUI": {"window_width": 1900, "personalizada": True},
                      "Voice": {"tts_rate": 25}})

    assert segunda.reset_category("GUI") is True

    resultado = ConfigManager(ruta)
    assert resultado.config_data["GUI"] == resultado.defaults("GUI")
    assert resultado.get("Voice", "tts_rate") == 25


def test_config_save_directo_persiste_solo_cambios_locales(tmp_path):
    ruta = tmp_path / "preferencias.json"
    primera, segunda = ConfigManager(ruta), ConfigManager(ruta)
    primera.set("Paths", "download_folder", "nueva")
    segunda.config_data["GUI"]["opacity"] = 0.8

    segunda.save_config()

    datos = ConfigManager(ruta)
    assert datos.get("Paths", "download_folder") == "nueva"
    assert datos.get("GUI", "opacity") == 0.8


def test_ollama_json_ilegible_activa_respaldo(llm, monkeypatch):
    router = router_simulado(llm, disponibles=("ollama", "agy_cli"))
    respuesta = Mock(status_code=200)
    respuesta.json.side_effect = ValueError("JSON inválido simulado")
    monkeypatch.setattr(requests, "post", Mock(return_value=respuesta))
    router.query_agy_chat = Mock(return_value="respuesta de respaldo")

    assert router.generate("consulta", provider="ollama") == "respuesta de respaldo"
    assert router.ultimo_proveedor == "agy_cli"


def test_reintento_alternativo_no_usa_modelo_del_principal(llm):
    router = router_simulado(llm, disponibles=("ollama", "agy_cli"))
    llamadas = []

    def despachar(proveedor, consulta, modelo):
        llamadas.append((proveedor, modelo))
        if proveedor == "ollama":
            raise llm.ErrorProveedor("caído", proveedor)
        if proveedor == "agy_cli" and llamadas.count((proveedor, None)) == 1:
            raise llm.LimiteExcedido("espera", proveedor)
        return "rescatado"

    router._despachar = despachar

    assert router.generate("consulta", provider="ollama", model="modelo-ollama") == "rescatado"
    assert llamadas == [("ollama", "modelo-ollama"), ("agy_cli", None), ("agy_cli", None)]
    assert router._limitados_hasta == {}


def test_reintento_principal_preserva_modelo_explicitado(llm):
    router = router_simulado(llm, disponibles=("agy_cli",))
    modelos = []

    def despachar(proveedor, consulta, modelo):
        modelos.append(modelo)
        if len(modelos) == 1:
            raise llm.LimiteExcedido("espera", proveedor)
        return "rescatado"

    router._despachar = despachar
    assert router.generate("consulta", model="modelo-elegido") == "rescatado"
    assert modelos == ["modelo-elegido", "modelo-elegido"]


def test_agy_caido_conserva_respaldo_local_ollama(llm):
    router = router_simulado(llm, disponibles=("agy_cli", "ollama"))
    llamados = []

    def despachar(proveedor, consulta, modelo):
        llamados.append(proveedor)
        if proveedor != "ollama":
            raise llm.SinConexion("timeout simulado", proveedor)
        return "local"

    router._despachar = despachar
    assert router.generate("consulta", provider="agy_cli") == "local"
    assert llamados == ["agy_cli", "ollama"]


@pytest.fixture
def memoria():
    modulo = clases_aisladas("kalix_memory", os=os, math=math, datetime=datetime,
                             data_path=kalix_paths.data_path,
                             chromadb=SimpleNamespace(PersistentClient=Mock()))
    banco = object.__new__(modulo.MemoryBank)
    banco.collection = Mock()
    banco.collection.count.return_value = 1
    return banco


@pytest.mark.parametrize("distancia", [0.8, 0.251, None, float("nan"), float("inf"), -1])
def test_olvidar_no_borra_vecino_no_relacionado_o_sin_distancia(memoria, distancia):
    memoria.collection.query.return_value = {
        "ids": [["direccion"]], "documents": [["Mi dirección es Calle A"]],
        "distances": [[distancia]],
    }

    exito, mensaje = memoria.olvidar("mi gato se llama Tomás")

    assert exito is False
    assert "No encontré" in mensaje
    memoria.collection.delete.assert_not_called()


def test_olvidar_borra_solo_coincidencias_suficientes(memoria):
    memoria.collection.count.return_value = 2
    memoria.collection.query.return_value = {
        "ids": [["gato", "direccion"]],
        "documents": [["Mi gato se llama Tomás", "Mi dirección es Calle A"]],
        "distances": [[0.25, 0.8]],
    }

    exito, mensaje = memoria.olvidar("nombre de mi gato", top_k=2)

    assert exito is True
    assert "Mi gato se llama Tomás" in mensaje
    assert "Calle A" not in mensaje
    memoria.collection.delete.assert_called_once_with(ids=["gato"])
    assert "distances" in memoria.collection.query.call_args.kwargs["include"]


@pytest.mark.parametrize("consulta", [None, "", "  "])
def test_olvidar_consulta_vacia_no_busca_ni_borra(memoria, consulta):
    assert memoria.olvidar(consulta)[0] is False
    memoria.collection.query.assert_not_called()
    memoria.collection.delete.assert_not_called()


@pytest.mark.parametrize("nuevo", [
    ("telegram", "b@example.invalid", "mensaje"),
    ("correo", "desconocido", "mensaje"),
    ("correo", "b@example.invalid", "  "),
    ("correo", "+51999999999", "mensaje"),
    ("whatsapp", "b@example.invalid", "mensaje"),
])
def test_preparacion_invalida_invalida_borrador_anterior(nuevo):
    google = Mock()
    gestor = CommsManager(google_agent=google)
    assert gestor.preparar_envio("correo", "a@example.invalid", "anterior")[0] is True

    assert gestor.preparar_envio(*nuevo)[0] is False

    assert gestor.hay_borrador_pendiente() is False
    assert "No hay ningún mensaje pendiente" in gestor.confirmar_envio()
    google.enviar_correo.assert_not_called()


def test_preparacion_valida_reemplaza_el_borrador_anterior():
    google = Mock()
    gestor = CommsManager(google_agent=google)
    gestor.preparar_envio("correo", "a@example.invalid", "anterior")
    assert gestor.preparar_envio("correo", "b@example.invalid", "nuevo")[0] is True
    gestor.confirmar_envio()
    google.enviar_correo.assert_called_once_with(
        destinatario="b@example.invalid", asunto="Mensaje de KALIX", cuerpo="nuevo")


@pytest.mark.parametrize("inicio,hora_local", [
    ("2026-10-01T15:00:00Z", "10:00 AM"),
    ("2026-10-01T08:00:00+02:00", "01:00 AM"),
    ("2026-10-01T02:00:00Z", "09:00 PM"),
])
def test_calendar_convierte_hora_y_fecha_a_zona_local(monkeypatch, inicio, hora_local):
    class FechaLocal(datetime):
        def astimezone(self, tz=None):
            return super().astimezone(tz or timezone(timedelta(hours=-5)))

    monkeypatch.setattr(google_agent, "datetime", SimpleNamespace(datetime=FechaLocal))
    agente = object.__new__(GoogleAgent)
    agente.calendar_service = Mock()
    agente.calendar_service.events.return_value.list.return_value.execute.return_value = {
        "items": [{"summary": "Reunión", "start": {"dateTime": inicio}}]}

    resultado = agente.get_upcoming_events()

    assert "a las " + hora_local in resultado
    if inicio == "2026-10-01T02:00:00Z":
        assert "30 a las" in resultado


@pytest.mark.parametrize("nombre,escapado", [
    ("O'Brien", "O\\'Brien"),
    ("carpeta\\archivo", "carpeta\\\\archivo"),
    ("O'\\Brien", "O\\'\\\\Brien"),
    ("normal", "normal"),
])
def test_drive_escapa_valor_sin_alterar_filtro(nombre, escapado):
    agente = object.__new__(GoogleAgent)
    agente.drive_service = Mock()
    archivos = agente.drive_service.files.return_value
    archivos.list.return_value.execute.return_value = {"files": []}

    agente.search_drive_files(nombre)

    assert archivos.list.call_args.kwargs["q"] == (
        f"name contains '{escapado}' and trashed = false")


def diagnostico_simulado(monkeypatch, *, activos=(), modelos=(), env=None, error=None):
    monkeypatch.setattr(verify_env, "_preparar_consola", lambda: None)
    monkeypatch.setattr(verify_env, "DEPENDENCIAS", {})
    monkeypatch.setattr(verify_env, "revisar_ffmpeg", lambda: (True, "simulado"))
    entorno = env or {}
    monkeypatch.setattr(verify_env, "os", SimpleNamespace(
        getenv=lambda clave, default="": entorno.get(clave, default),
        getcwd=lambda: "directorio simulado", path=SimpleNamespace(exists=lambda _: False)))
    router = SimpleNamespace(proveedores_activos=lambda: list(activos),
                             listar_modelos_ollama=lambda: list(modelos))
    constructor = Mock(return_value=router, side_effect=error)
    monkeypatch.setitem(sys.modules, "llm_router", SimpleNamespace(LLMRouter=constructor))
    monkeypatch.setitem(sys.modules, "dotenv", SimpleNamespace(load_dotenv=lambda *args: None))


def test_verify_env_no_declara_funcional_solo_por_env(monkeypatch, capsys):
    diagnostico_simulado(monkeypatch, env={"OLLAMA_URL": "http://simulado.invalid"})
    assert verify_env.main() == 1
    salida = capsys.readouterr().out
    assert "Ningún proveedor de IA disponible" in salida
    assert "ENTORNO COMPLETO Y FUNCIONAL" not in salida


def test_verify_env_ollama_default_funciona_sin_variable_env(monkeypatch, capsys):
    diagnostico_simulado(monkeypatch, activos=("ollama",), modelos=("modelo-local",))
    assert verify_env.main() == 0
    salida = capsys.readouterr().out
    assert "ENTORNO COMPLETO Y FUNCIONAL" in salida
    assert "no tiene ningún cerebro" not in salida


def test_verify_env_sin_modelos_locales_no_declara_funcional(monkeypatch, capsys):
    diagnostico_simulado(monkeypatch, activos=("ollama",))
    assert verify_env.main() == 1
    assert "ENTORNO COMPLETO Y FUNCIONAL" not in capsys.readouterr().out


def test_verify_env_error_router_es_salida_fallida(monkeypatch, capsys):
    diagnostico_simulado(monkeypatch, env={"GEMINI_API_KEY": "simulada"},
                         error=RuntimeError("fallo simulado"))
    assert verify_env.main() == 1
    salida = capsys.readouterr().out
    assert "entorno no está verificado" in salida
    assert "ENTORNO COMPLETO Y FUNCIONAL" not in salida


def test_verify_env_respaldo_cloud_permite_arrancar_sin_ollama(monkeypatch, capsys):
    diagnostico_simulado(monkeypatch, activos=("agy_cli", "ollama"))
    assert verify_env.main() == 0
    assert "ENTORNO COMPLETO Y FUNCIONAL" in capsys.readouterr().out


def test_rutas_default_conservan_datos_al_cambiar_cwd(tmp_path, monkeypatch):
    datos = tmp_path / "datos"
    datos.mkdir()
    primera, segunda = tmp_path / "uno", tmp_path / "dos"
    primera.mkdir()
    segunda.mkdir()
    monkeypatch.setattr(kalix_paths, "data_root", lambda: datos)
    monkeypatch.chdir(primera)
    config = ConfigManager()
    config.set("Voice", "tts_rate", 20)
    base = KalixDatabase()
    base.guardar_macro("prueba", [{"tecla": "a"}])

    monkeypatch.chdir(segunda)

    assert ConfigManager().get("Voice", "tts_rate") == 20
    assert json.loads(KalixDatabase().cargar_macro("prueba")[0]) == [{"tecla": "a"}]
    assert (datos / "kalix_config.json").exists()
    assert (datos / "kalix_logic.db").exists()
    assert list(primera.iterdir()) == list(segunda.iterdir()) == []


def test_memoria_y_google_default_usan_ruta_estable_sin_abrir_datos(tmp_path, monkeypatch):
    monkeypatch.setattr(kalix_paths, "data_root", lambda: tmp_path)
    cliente = Mock()
    modulo = clases_aisladas("kalix_memory", os=os, math=math,
                             data_path=kalix_paths.data_path,
                             chromadb=SimpleNamespace(PersistentClient=cliente))
    modulo.MemoryBank()
    cliente.assert_called_once_with(path=str(tmp_path / "kalix_brain"))
    monkeypatch.setattr(GoogleAgent, "authenticate", lambda _: None)
    agente = GoogleAgent()
    assert agente.creds_file == str(tmp_path / "credentials.json")
    assert agente.token_file == str(tmp_path / "token.json")


def test_rutas_explicitas_de_los_callers_se_conservan(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(GoogleAgent, "authenticate", lambda _: None)
    assert ConfigManager("elegida.json").config_file == "elegida.json"
    assert KalixDatabase("elegida.db").db_path == "elegida.db"
    agente = GoogleAgent("creds-elegidas.json", "token-elegido.json")
    assert agente.creds_file == "creds-elegidas.json"
    assert agente.token_file == "token-elegido.json"


def test_olvidar_tolera_negativo_infimo_de_coma_flotante(memoria):
    memoria.collection.query.return_value = {
        "ids": [["exacto"]],
        "documents": [["Mi clave es azul"]],
        "distances": [[-1e-5]],
    }
    exito, mensaje = memoria.olvidar("mi clave es azul")
    assert exito is True
    assert "Mi clave es azul" in mensaje
    memoria.collection.delete.assert_called_once_with(ids=["exacto"])


def test_recall_sin_conversaciones_filtra_por_hecho_en_chroma(memoria):
    memoria.collection.count.return_value = 4
    memoria.collection.query.return_value = {
        "documents": [["Vivo en Lima"]],
        "metadatas": [[{"tipo": "hecho", "fecha": "2026-10-01 10:00:00"}]],
        "distances": [[0.1]],
    }

    texto = memoria.recall("dónde vivo", top_k=2, incluir_conversaciones=False)
    assert "Vivo en Lima" in texto
    assert memoria.collection.query.call_args.kwargs.get("where") == {"tipo": "hecho"}

    memoria.collection.query.reset_mock()
    memoria.recall("dónde vivo", top_k=2, incluir_conversaciones=True)
    assert "where" not in memoria.collection.query.call_args.kwargs


@pytest.mark.parametrize("top_k", [0, -1, -5, "invalido"])
def test_memoria_top_k_no_positivo_no_consulta_chroma(memoria, top_k):
    assert memoria.recall("algo", top_k=top_k) == ""
    exito, _ = memoria.olvidar("algo", top_k=top_k)
    assert exito is False
    memoria.collection.query.assert_not_called()
    memoria.collection.delete.assert_not_called()


def test_database_cierra_conexion_incluso_si_falla_consulta_y_usa_timeout(tmp_path, monkeypatch):
    ruta = tmp_path / "prueba_db.db"
    db = KalixDatabase(ruta)
    cerradas = []
    timeouts = []
    conectar_real = kalix_database.sqlite3.connect

    class ConexionRastreada:
        def __init__(self, real, fallar=False):
            self._real = real
            self._fallar = fallar

        def __enter__(self):
            self._real.__enter__()
            return self

        def __exit__(self, *args):
            return self._real.__exit__(*args)

        def cursor(self):
            if self._fallar:
                raise kalix_database.sqlite3.OperationalError("fallo simulado")
            return self._real.cursor()

        def close(self):
            cerradas.append(True)
            self._real.close()

    def conectar_ok(path, **kwargs):
        timeouts.append(kwargs.get("timeout"))
        return ConexionRastreada(conectar_real(path, **kwargs), fallar=False)

    monkeypatch.setattr(kalix_database.sqlite3, "connect", conectar_ok)
    db.guardar_macro("m1", [{"tecla": "a"}])
    assert db.cargar_macro("m1") is not None
    assert timeouts == [10, 10]
    assert len(cerradas) == 2

    def conectar_falla(path, **kwargs):
        return ConexionRastreada(conectar_real(path, **kwargs), fallar=True)

    monkeypatch.setattr(kalix_database.sqlite3, "connect", conectar_falla)
    with pytest.raises(kalix_database.sqlite3.OperationalError):
        db.guardar_macro("m2", [{"tecla": "b"}])
    assert len(cerradas) == 3


def test_consola_preserva_modo_existente_al_activar_vt(monkeypatch):
    import ctypes
    import kalix_console

    modos_aplicados = []

    class FakeKernel32:
        def __init__(self, handle=42, ok_get=1, modo_actual=0x0003):
            self._handle = handle
            self._ok_get = ok_get
            self._modo_actual = modo_actual

        def GetStdHandle(self, _n):
            return self._handle

        def GetConsoleMode(self, handle, modo_ptr):
            assert handle == self._handle
            if not self._ok_get:
                return 0
            modo_ptr._obj.value = self._modo_actual
            return 1

        def SetConsoleMode(self, handle, nuevo_modo):
            modos_aplicados.append((handle, nuevo_modo))
            return 1

    monkeypatch.setattr(kalix_console.os, "name", "nt")
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(kernel32=FakeKernel32(42, 1, 0x0003)), raising=False)
    kalix_console.configurar_consola()
    assert modos_aplicados == [(42, 0x0007)]

    # Si GetConsoleMode falla o el handle es inválido (-1), no sobrescribe modo.
    modos_aplicados.clear()
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(kernel32=FakeKernel32(42, 0, 0x0003)), raising=False)
    kalix_console.configurar_consola()
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(kernel32=FakeKernel32(-1, 1, 0x0003)), raising=False)
    kalix_console.configurar_consola()
    assert modos_aplicados == []


def test_comms_whatsapp_offline_y_parentesis_en_numero(monkeypatch):
    gestor = CommsManager()
    assert gestor.preparar_envio("whatsapp", "+52 (55) 1234-5678", "hola")[0] is True

    # Sin internet al importar pywhatkit -> no crashea
    import builtins
    import_real = builtins.__import__

    def importar_offline(name, *args, **kwargs):
        if name == "pywhatkit":
            raise RuntimeError("Sin internet (InternetException simulada)")
        return import_real(name, *args, **kwargs)

    monkeypatch.delitem(sys.modules, "pywhatkit", raising=False)
    monkeypatch.setattr(builtins, "__import__", importar_offline)
    resp = gestor.confirmar_envio()
    assert "conexión" in resp.lower() or "inicializar" in resp.lower()

    # Con pywhatkit disponible, limpia paréntesis y guiones
    enviados = []
    evento = threading.Event()

    def send_fake(**kwargs):
        enviados.append(kwargs)
        evento.set()

    monkeypatch.setattr(builtins, "__import__", import_real)
    monkeypatch.setitem(sys.modules, "pywhatkit", SimpleNamespace(sendwhatmsg_instantly=send_fake))
    assert gestor.preparar_envio("whatsapp", "+52 (55) 1234-5678", "hola")[0] is True
    resp_ok = gestor.confirmar_envio()
    assert "+525512345678" in resp_ok
    assert evento.wait(timeout=2)
    assert enviados[0]["phone_no"] == "+525512345678"


def test_inventory_validaciones_like_escape_y_cierre_sqlite(tmp_path):
    from inventory_manager import InventoryManager
    inv = InventoryManager(str(tmp_path / "inv.db"))
    with pytest.raises(ValueError):
        inv.agregar_item("", 1)
    with pytest.raises(ValueError):
        inv.agregar_item("cables", 0)
    with pytest.raises(ValueError):
        inv.quitar_item("cables", -2)

    assert inv.agregar_item("batería 100%", 2) == 2
    assert inv.agregar_item("cable usb", 3) == 3
    assert len(inv.buscar_item("%")) == 1
    assert inv.buscar_item("%")[0][0] == "batería 100%"
    assert inv.buscar_item("") == []


def test_iot_recarga_clave_y_media_downloader_resiste_respuestas_vacias(tmp_path, monkeypatch):
    import iot_controller
    import media_downloader
    monkeypatch.setattr(iot_controller, "data_path", lambda n: str(tmp_path / n))
    iot = iot_controller.IoTController()
    assert "falta configurar" in iot.control_device("luces", "on")
    (tmp_path / "iot_secrets.json").write_text(json.dumps({"ifttt_key": "k{1}/2"}), encoding="utf-8")
    iot.reload_devices()
    assert iot.webhook_key == "k{1}/2"
    urls = []
    monkeypatch.setattr(iot_controller.requests, "get", lambda url, timeout=5: (urls.append(url) or SimpleNamespace(status_code=200)))
    iot._send_trigger("evento {x}")
    assert urls and "%7B1%7D" in urls[0] and "%7Bx%7D" in urls[0]

    dl = media_downloader.MediaDownloader(str(tmp_path / "dl"))

    class FakeYDL:
        def __init__(self, opts): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def extract_info(self, target, download=False): return None

    monkeypatch.setattr(media_downloader.yt_dlp, "YoutubeDL", FakeYDL)
    ok, msg = dl.descargar_audio("tema inexistente")
    assert ok is False and "No encontré" in msg
