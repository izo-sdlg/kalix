"""
Tests de la normalización de lo que transcribe Whisper (Paso 6).

Whisper no devuelve lo mismo que el motor anterior. Google entregaba
"cancela"; Whisper entrega "Cancela." con mayúscula y punto, y las
preguntas con sus signos: "¿Qué hora es?".

El corpus del Paso 1 no podía detectar esto, porque alimenta al
despachador con texto ya limpio. Es un problema del borde entre el
micrófono y el router, y por eso se prueba aquí: transcripción real ->
intención que dispara.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests import arnes  # noqa: E402
from voice_engine import VoiceEngine  # noqa: E402

normalizar = VoiceEngine.normalizar_transcripcion


@pytest.fixture(scope="module")
def inventario():
    # Los rangos guardados quedan obsoletos al mover el núcleo. Calcular
    # desde la fuente actual evita atribuir una caída al chat a «apágate».
    from tests.inventario import construir
    return construir()


class TestNormalizar:
    @pytest.mark.parametrize("crudo,esperado", [
        ("¿Qué hora es?", "Qué hora es"),
        ("Sube el volumen.", "Sube el volumen"),
        ("Cancela.", "Cancela"),
        ("¡Apágate!", "Apágate"),
        ("«Confirmo»", "Confirmo"),
        ("  Abre chrome  ", "Abre chrome"),
    ])
    def test_recorta_la_puntuacion_de_los_bordes(self, crudo, esperado):
        assert normalizar(crudo) == esperado

    def test_respeta_la_puntuacion_de_dentro(self):
        """Solo estorba en los extremos; dentro puede ser parte del dato."""
        assert normalizar("Recuerda que mi correo es a.b@c.com.") == \
            "Recuerda que mi correo es a.b@c.com"

    def test_junta_los_espacios_sobrantes(self):
        assert normalizar("  sube   el    volumen ") == "sube el volumen"

    def test_texto_vacio_no_revienta(self):
        assert normalizar("") == ""
        assert normalizar(None) == ""


class TestLlegaALaIntencionCorrecta:
    """
    La prueba que importa: que una transcripción tal cual la escupe
    Whisper acabe en la misma intención que la frase limpia.
    """

    @pytest.mark.parametrize("como_lo_dice_whisper,intencion", [
        ("¿Qué hora es?", "que_hora_es"),
        ("Sube el volumen.", "sube_el_volumen"),
        ("Desactiva el wifi.", "desactiva_el_wifi"),
        ("Abre la carpeta de descargas.", "abre_la_carpeta_de_descargas"),
        ("Cierra la ventana del navegador.", "control_de_ventana"),
        ("Recuerda que mi cumpleaños es en marzo.", "recuerda_que"),
        ("Traduce hola al inglés.", "traduce"),
    ])
    def test_una_frase_puntuada_cae_donde_debe(self, como_lo_dice_whisper,
                                               intencion, inventario):
        obtenida, _ = arnes.clasificar(normalizar(como_lo_dice_whisper), inventario)
        assert obtenida == intencion

    @pytest.mark.parametrize("crudo,intencion", [
        ("Cancela.", "cancelar"),
        ("Confirmo.", "confirmar"),
        ("¡Adelante!", "confirmar"),
    ])
    def test_las_de_modo_exacto_son_las_que_se_rompian(self, crudo, intencion,
                                                       inventario):
        """
        Sin normalizar, "Cancela." no casa con la lista exacta y se va al
        chat con la IA: confirmar y cancelar dejarían de funcionar por voz,
        que son justo las que protegen las acciones irreversibles.
        """
        assert arnes.clasificar(crudo.lower(), inventario)[0] == arnes.CHAT_IA
        assert arnes.clasificar(normalizar(crudo).lower(), inventario)[0] == intencion
