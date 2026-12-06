"""
Tests de la detección de permisos de Google.

El agente tiene desde hace versiones una comprobación cuyo propósito
declarado es avisar cuando el token guardado se ha quedado corto de
permisos —al añadir Gmail en la Fase 3.4, por ejemplo—, para volver a
pedir consentimiento en vez de dejar que reviente después con un 403
confuso en mitad de una consulta.

No funcionaba. `Credentials.from_authorized_user_file(ruta, scopes)` no
compara la lista que se le pasa contra el archivo: SOBRESCRIBE
`creds.scopes` con ella. Al llamarla con SCOPES, `has_scopes(SCOPES)`
comparaba la lista consigo misma y devolvía siempre True.

Estos tests no tocan la red ni el token real: fabrican un token de
mentira en un directorio temporal.
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

pytest.importorskip("google.oauth2.credentials",
                    reason="Hace falta google-auth")

from google_agent import GoogleAgent, SCOPES  # noqa: E402

#: Los dos permisos que KALIX pedía ANTES de la Fase 3.4.
PERMISOS_VIEJOS = [
    "https://www.googleapis.com/auth/calendar",
    "https://www.googleapis.com/auth/drive.readonly",
]


def escribir_token(carpeta, permisos):
    """Un token.json con la forma que espera la librería, sin valores reales."""
    ruta = carpeta / "token.json"
    ruta.write_text(json.dumps({
        "token": "de-mentira",
        "refresh_token": "de-mentira",
        "token_uri": "https://oauth2.googleapis.com/token",
        "client_id": "de-mentira.apps.googleusercontent.com",
        "client_secret": "de-mentira",
        "scopes": permisos,
        "expiry": "2020-01-01T00:00:00Z",
    }), encoding="utf-8")
    return ruta


@pytest.fixture
def agente_sin_arrancar(monkeypatch):
    """
    Un GoogleAgent sin pasar por __init__.

    Construirlo de verdad llama a authenticate(), que intentaría renovar
    el token contra los servidores de Google. Aquí solo interesa la
    lógica de permisos.
    """
    monkeypatch.setattr(GoogleAgent, "__init__", lambda self: None)
    return GoogleAgent()


class TestDeteccionDePermisos:
    def test_un_token_corto_de_permisos_pide_reautorizar(self, tmp_path, agente_sin_arrancar):
        """El caso real: un token de antes de que KALIX pidiera Gmail."""
        agente_sin_arrancar.token_file = str(escribir_token(tmp_path, PERMISOS_VIEJOS))
        agente_sin_arrancar.creds = agente_sin_arrancar._leer_token()
        assert agente_sin_arrancar._necesita_reautorizar() is True

    def test_un_token_completo_no_pide_nada(self, tmp_path, agente_sin_arrancar):
        agente_sin_arrancar.token_file = str(escribir_token(tmp_path, list(SCOPES)))
        agente_sin_arrancar.creds = agente_sin_arrancar._leer_token()
        assert agente_sin_arrancar._necesita_reautorizar() is False

    def test_sin_token_pide_reautorizar(self, agente_sin_arrancar):
        agente_sin_arrancar.creds = None
        assert agente_sin_arrancar._necesita_reautorizar() is True

    def test_leer_el_token_conserva_sus_permisos_reales(self, tmp_path, agente_sin_arrancar):
        """
        La raíz del fallo, aislada: si al leer se le pasan los permisos que
        KALIX pide hoy, el objeto se queda con ESOS y no con los del
        archivo, y cualquier comprobación posterior es circular.
        """
        agente_sin_arrancar.token_file = str(escribir_token(tmp_path, PERMISOS_VIEJOS))
        creds = agente_sin_arrancar._leer_token()
        assert set(creds.scopes) == set(PERMISOS_VIEJOS)
        assert len(creds.scopes) < len(SCOPES)
