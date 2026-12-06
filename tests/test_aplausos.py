import math
import sys
from unittest.mock import Mock, call

import pytest

import kalix_aplausos as aplausos


SILENCIO = [0] * 320
IMPULSO = [12000, -10000, 8500, -9000] + [0] * 316


def acciones_en(impulsos, pulso=IMPULSO):
    detector = aplausos.DetectorAplausos()
    return [(bloque, accion) for bloque in range(150)
            if (accion := detector.avanzar(
                pulso if bloque in impulsos else SILENCIO, bloque * .02))]


@pytest.mark.parametrize("impulsos, esperada", [
    ({10}, []),
    ({10, 21}, ["abrir"]),
    ({10, 21, 40}, ["apagar"]),
    ({10, 21, 34, 45}, []),
    ({10, 11, 12, 22}, ["abrir"]),
    ({10, 50}, []),
    ({10, 41}, ["abrir"]),
    ({10, 41, 74}, ["apagar"]),
    ({10, 21, 70, 80}, ["abrir", "abrir"]),
])
def test_solo_secuencias_exactas_separadas_por_silencio(impulsos, esperada):
    resultados = acciones_en(impulsos)
    assert [accion for _, accion in resultados] == esperada
    if resultados:
        if esperada[0] == "apagar":
            assert resultados[0][0] * .02 == pytest.approx(
                sorted(impulsos)[2] * .02 + aplausos.DetectorAplausos.PAUSA_APAGADO, abs=.03)
        else:
            assert resultados[0][0] * .02 >= sorted(impulsos)[1] * .02 + aplausos.DetectorAplausos.PAUSA_SECUENCIA


@pytest.mark.parametrize("pulso", [
    [1800, -1200] + SILENCIO[2:],
    [32767, -32768] * 30 + SILENCIO[60:],
])
def test_detecta_golpes_suaves_y_saturados(pulso):
    assert [accion for _, accion in acciones_en({10, 35}, pulso)] == ["abrir"]
    assert [accion for _, accion in acciones_en({10, 35, 63}, pulso)] == ["apagar"]


def test_un_sonido_sostenido_no_se_cuenta_como_aplausos():
    detector = aplausos.DetectorAplausos()
    tono = [int(12_000 * math.sin(i * .11)) for i in range(320)]
    for bloque in range(100):
        assert detector.avanzar(tono, bloque * .02) is None
    assert detector.cantidad == 0


@pytest.mark.parametrize("cantidad, esperada", [(2, "abrir"), (3, "apagar")])
def test_distingue_aplausos_del_eco_sin_pausar_la_reproduccion(cantidad, esperada):
    detector = aplausos.DetectorAplausos()
    fondo = [2500, -2500] * 160
    golpe_musical = [22000, -21000] + fondo[2:]
    aplausos_reales = set((139, 162, 182)[:cantidad])
    resultados = []
    for bloque in range(232):
        pista = golpe_musical if bloque in {91, 105, 119, 139, 162, 182} else fondo
        microfono = [round(m * .23) for m in pista]
        if bloque in aplausos_reales:
            microfono[0] += 17_000
            microfono[1] -= 17_000
        accion = detector.avanzar(microfono, bloque * .02, salida=aplausos.niveles(pista))
        if accion:
            resultados.append(accion)
    assert resultados == [esperada]


def test_rastro_no_usa_salida_pasada_ni_posterior_al_bloque():
    rastro = aplausos.RastroSalida()
    rastro.registrar(IMPULSO, 1.)
    rastro.registrar(SILENCIO, 1.10)
    rastro.registrar([m * 2 for m in IMPULSO], 1.30)
    assert rastro.recien_reproducido(1.05) == aplausos.niveles(IMPULSO)
    assert rastro.recien_reproducido(1.23) == (0, 0.)
    assert rastro.recien_reproducido(1.45) == aplausos.niveles([m * 2 for m in IMPULSO])


def test_musica_con_picos_de_microfono_amplificados_requiere_un_golpe_claro():
    detector = aplausos.DetectorAplausos()
    fondo = [320, -320] * 160
    acentos = {29: 2600, 50: 3300, 102: 1800, 125: 12000}
    resultados = []
    for bloque in range(176):
        pico = acentos.get(bloque, 0)
        muestras = [pico, -pico] + fondo[2:] if pico else fondo
        accion = detector.avanzar(muestras, bloque * .02, salida=(330, 180.))
        if accion:
            resultados.append(accion)
    assert resultados == ["abrir"]


def test_cierre_con_un_aplauso_suave_entre_dos_fuertes_con_musica():
    detector = aplausos.DetectorAplausos()
    fondo = [165, -165] * 160
    picos = {50: 12000, 67: 1280, 84: 16000}
    resultados = []
    for bloque in range(125):
        pico = picos.get(bloque, 0)
        muestras = [pico, -pico] + fondo[2:] if pico else fondo
        accion = detector.avanzar(muestras, bloque * .02, salida=(300, 150.))
        if accion:
            resultados.append((bloque, accion))
    assert len(resultados) == 1
    bloque, accion = resultados[0]
    assert accion == "apagar"
    assert (bloque - 84) * .02 == pytest.approx(.28, abs=.03)


def test_acciones_evitan_un_segundo_lanzamiento_y_apagan_por_el_canal(monkeypatch):
    comunicar = Mock(return_value=False)
    proceso = Mock()
    proceso.poll.side_effect = [None, 0]
    lanzar = Mock(return_value=proceso)
    monkeypatch.setattr(aplausos, "_comunicar", comunicar)
    monkeypatch.setattr(aplausos, "lanzar", lanzar)
    acciones = aplausos.AccionesAplausos()

    acciones.aplicar("apagar")
    comunicar.assert_called_once_with("apagar", enviar=True)
    lanzar.assert_not_called()

    acciones.aplicar("abrir")
    acciones.aplicar("abrir")
    lanzar.assert_called_once_with("--mostrar")
    acciones.aplicar("abrir")
    assert lanzar.call_args_list == [call("--mostrar"), call("--mostrar")]

    comunicar.return_value = True
    acciones.aplicar("abrir")
    comunicar.assert_called_with("mostrar", enviar=True)
    assert lanzar.call_count == 2


@pytest.mark.skipif(sys.platform != "win32", reason="Los eventos nativos son de Windows")
def test_evento_local_auto_reinicio_y_aislamiento_entre_perfiles(monkeypatch, tmp_path):
    perfil = tmp_path / "portatil"
    monkeypatch.setattr(aplausos, "data_root", lambda: perfil)
    with aplausos.recibir("apagar") as apagar:
        assert apagar.nuevo
        assert not apagar.esperar()
        with aplausos.recibir("apagar") as compartido:
            assert not compartido.nuevo
            assert aplausos._comunicar("apagar", enviar=True)
            assert apagar.esperar()
            assert not compartido.esperar()
        perfil = tmp_path / "desarrollo"
        assert not aplausos._comunicar("apagar", enviar=True)
        assert not apagar.esperar()
