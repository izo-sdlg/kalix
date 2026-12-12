"""Pruebas del control local de Kalix por eventos nativos y atajo Ctrl+Shift+Alt+K."""
import sys
from unittest.mock import Mock

import pytest

import kalix_aplausos as control


def test_detector_de_aplausos_eliminado():
    for nombre in (
        "DetectorAplausos",
        "RastroSalida",
        "AccionesAplausos",
        "escuchar_aplausos",
        "configurar_detector",
        "detector_activo",
        "microfono_activo",
    ):
        assert not hasattr(control, nombre)


@pytest.mark.skipif(sys.platform != "win32", reason="Los eventos nativos son de Windows")
def test_evento_local_auto_reinicio_y_aislamiento_entre_perfiles(monkeypatch, tmp_path):
    perfil = tmp_path / "portatil"
    monkeypatch.setattr(control, "data_root", lambda: perfil)
    with control.recibir("apagar") as apagar:
        assert apagar.nuevo
        assert not apagar.esperar()
        with control.recibir("apagar") as compartido:
            assert not compartido.nuevo
            assert control._comunicar("apagar", enviar=True)
            assert apagar.esperar()
            assert not compartido.esperar()
        perfil = tmp_path / "desarrollo"
        assert not control._comunicar("apagar", enviar=True)
        assert not apagar.esperar()


def test_alternar_kalix_abre_con_animacion_si_cerrado_y_apaga_si_abierto(monkeypatch):
    estado = {"abierto": False}
    lanzar = Mock()

    def fake_comunicar(canal, *, enviar=False):
        if canal == "apagar" and enviar and estado["abierto"]:
            estado["abierto"] = False
            return True
        return False

    monkeypatch.setattr(control, "_comunicar", fake_comunicar)
    monkeypatch.setattr(control, "lanzar", lanzar)

    # Cerrado -> lanza --mostrar (anima entrada y revive Kalix)
    assert control.alternar_kalix() == "abrir"
    lanzar.assert_called_once_with("--mostrar")

    # Abierto -> envía apagar (anima cierre y mata Kalix por completo)
    estado["abierto"] = True
    assert control.alternar_kalix() == "apagar"
    assert lanzar.call_count == 1


def test_acciones_atajo_respeta_cooldown_y_evita_doble_lanzamiento(monkeypatch):
    ahora = [10.0]
    estado = {"abierto": False}
    proceso = Mock()
    proceso.poll.return_value = None
    lanzar = Mock(return_value=proceso)

    def fake_comunicar(canal, *, enviar=False):
        return bool(canal == "apagar" and enviar and estado["abierto"])

    monkeypatch.setattr(control, "_comunicar", fake_comunicar)
    monkeypatch.setattr(control, "lanzar", lanzar)

    acciones = control.AccionesAtajo(reloj=lambda: ahora[0])

    assert acciones.alternar() == "abrir"
    lanzar.assert_called_once_with("--mostrar")

    ahora[0] += 0.3
    assert acciones.alternar() == "ignorado"
    assert lanzar.call_count == 1

    ahora[0] += 2.0
    assert acciones.alternar() == "iniciando"
    assert lanzar.call_count == 1

    estado["abierto"] = True
    ahora[0] += 2.0
    assert acciones.alternar() == "apagar"

    estado["abierto"] = False
    proceso.poll.return_value = 0
    ahora[0] += 2.0
    assert acciones.alternar() == "abrir"
    assert lanzar.call_count == 2


def test_comando_sin_consola_prefiere_pythonw(monkeypatch, tmp_path):
    py = tmp_path / "python.exe"
    pyw = tmp_path / "pythonw.exe"
    py.write_bytes(b"")
    pyw.write_bytes(b"")
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    monkeypatch.setattr(sys, "executable", str(py))
    monkeypatch.setattr(sys, "platform", "win32")

    cmd = control.comando("--atajo", sin_consola=True)
    assert cmd[0].endswith("pythonw.exe")
    assert cmd[1].endswith("kalix_arranque.py")
    assert cmd[2:] == ["--atajo"]


def test_escuchar_atajo_sale_en_register_fallido_y_wait_failed(monkeypatch):
    import ctypes
    from contextlib import contextmanager

    class FakeUser32:
        def __init__(self, ok_reg=True, wait_ret=0xFFFFFFFF):
            self.ok_reg = ok_reg
            self.wait_ret = wait_ret
            self.unregistered = 0
            self.RegisterHotKey = Mock(side_effect=lambda *a: 1 if self.ok_reg else 0)
            self.UnregisterHotKey = Mock(side_effect=lambda *a: self._unreg())
            self.PeekMessageW = Mock(return_value=0)
            self.MsgWaitForMultipleObjects = Mock(return_value=self.wait_ret)

        def _unreg(self):
            self.unregistered += 1
            return 1

    @contextmanager
    def recibir_falso(canal):
        yield control.EventoAplausos(123, True)

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(control, "atajo_activo", lambda: False)
    monkeypatch.setattr(control, "recibir", recibir_falso)

    u_fallo = FakeUser32(ok_reg=False)
    monkeypatch.setattr(ctypes, "WinDLL", lambda *a, **k: u_fallo)
    assert control.escuchar_atajo() == 2
    assert u_fallo.unregistered == 0

    u_wait = FakeUser32(ok_reg=True, wait_ret=0xFFFFFFFF)
    monkeypatch.setattr(ctypes, "WinDLL", lambda *a, **k: u_wait)
    assert control.escuchar_atajo() == 3
    assert u_wait.unregistered == 1


def test_alternar_kalix_espera_inicio_del_proceso_bajo_candado(monkeypatch):
    import subprocess

    class FakePopen(subprocess.Popen):
        def __init__(self):
            self._polls = 0
        def poll(self):
            self._polls += 1
            return None

    estado = {"polls_apagar": 0}

    def fake_comunicar(canal, *, enviar=False):
        if canal == "apagar" and not enviar:
            estado["polls_apagar"] += 1
            return estado["polls_apagar"] >= 2
        return False

    monkeypatch.setattr(control, "_comunicar", fake_comunicar)
    monkeypatch.setattr(control, "lanzar", Mock(return_value=FakePopen()))
    monkeypatch.setattr(control, "sleep", lambda _: None)

    assert control.alternar_kalix() == "abrir"
    assert estado["polls_apagar"] >= 2


def test_toggle_autostart_apunta_a_kalix_arranque_con_pythonw(monkeypatch, tmp_path):
    import kalix_window

    escritos = []
    borrados = []

    class FakeWinreg:
        HKEY_CURRENT_USER = 1
        KEY_ALL_ACCESS = 2
        REG_SZ = 1
        def OpenKey(self, *a): return "handle"
        def SetValueEx(self, handle, nombre, res, tipo, valor):
            escritos.append((nombre, valor))
        def DeleteValue(self, handle, nombre):
            borrados.append(nombre)
            raise FileNotFoundError("no existe")
        def CloseKey(self, handle): pass

    py = tmp_path / "python.exe"
    pyw = tmp_path / "pythonw.exe"
    py.write_bytes(b"")
    pyw.write_bytes(b"")
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    monkeypatch.setattr(sys, "executable", str(py))
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(kalix_window, "winreg", FakeWinreg())

    kalix_window.KalixWindow.toggle_autostart(object(), True)
    assert len(escritos) == 1
    assert escritos[0][0] == "KALIX_Core"
    assert "pythonw.exe" in escritos[0][1]
    assert "kalix_arranque.py" in escritos[0][1]
    assert "kalix_window.py" not in escritos[0][1]

    # Desactivar cuando la clave ya no existe no lanza error ni falla.
    kalix_window.KalixWindow.toggle_autostart(object(), False)
    assert borrados == ["KALIX_Core"]
