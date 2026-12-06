"""Transiciones adversas de dos manos; no requieren cámara ni MediaPipe."""
import json
from pathlib import Path

from gestos_engine import InterpreteDeGestos, LLAVE, Mano
from gestos_registro import reproducir_toma
from tests.test_gestos import alimentar, mano


def test_la_llave_no_hereda_el_clic_tras_perder_la_actora():
    i = InterpreteDeGestos(exigir_candado=True)
    secuencia = [[mano(LLAVE, x=.2), mano(x=.7)],
                 [mano(LLAVE, confianza=.53, separacion=.2, x=.2)]]
    assert alimentar(i, secuencia) == []
    assert not i.diagnostico["habilitado"]


def test_la_llave_sola_no_completa_el_deslizamiento_de_la_actora():
    i = InterpreteDeGestos(exigir_candado=True)
    secuencia = [[mano(LLAVE, x=.2), mano(x=.7)],
                 [mano(LLAVE, x=.2), mano(x=.72)],
                 [mano(LLAVE, confianza=.53, x=.2)]]
    assert alimentar(i, secuencia) == []


def test_cambiar_orden_y_lateralidad_no_cambia_los_papeles():
    i = InterpreteDeGestos(exigir_candado=True)
    llave, actor = mano(LLAVE, x=.2), mano(x=.7)
    alimentar(i, [[llave, actor]] * 3)
    llave.lado, actor.lado = "Right", "Left"
    actor = mano(separacion=.2, x=.7)
    assert alimentar(i, [[actor, llave]]) == ["gesto_clic"]
    assert i.diagnostico["llave"] == 1
    assert i.diagnostico["actor"] == 0


def test_dos_palmas_sin_pareja_previa_no_se_asignan_al_azar():
    i = InterpreteDeGestos(exigir_candado=True)
    secuencia = [[mano(LLAVE, x=.2), mano(LLAVE, x=.6 + n * .08)] for n in range(4)]
    assert alimentar(i, secuencia) == []
    assert not i.diagnostico["habilitado"]


def test_dos_palmas_con_pareja_conservan_la_actora_al_deslizar():
    i = InterpreteDeGestos(exigir_candado=True)
    alimentar(i, [[mano(LLAVE, x=.15), mano(x=.5)]])
    secuencia = [[mano(LLAVE, x=.6 + n * .08), mano(LLAVE, x=.15)] for n in range(4)]
    assert alimentar(i, secuencia) == ["gesto_pestana_siguiente"]
    assert i.diagnostico["llave"] == 1


def test_baja_confianza_de_la_llave_no_convierte_la_actora_en_llave():
    i = InterpreteDeGestos(exigir_candado=True)
    alimentar(i, [[mano(LLAVE, x=.2), mano(x=.7)]])
    assert alimentar(i, [[mano(LLAVE, x=.7), mano(LLAVE, confianza=.53, x=.2)]]) == []
    assert not i.diagnostico["habilitado"]


def test_al_armar_con_pellizco_cerrado_hay_que_abrir_antes_del_clic():
    i = InterpreteDeGestos(exigir_candado=True)
    llave = mano(LLAVE, x=.2)
    assert alimentar(i, [[llave, mano(separacion=.2, x=.7)]] * 4) == []
    assert alimentar(i, [[llave, mano(x=.7)]] * 3 + [[llave, mano(separacion=.2, x=.7)]]) == ["gesto_clic"]


def test_un_parpadeo_no_repite_un_pellizco_ya_cerrado():
    i = InterpreteDeGestos(exigir_candado=True)
    llave = mano(LLAVE, x=.2)
    secuencia = [[llave, mano(x=.7)]] * 3 + [[llave, mano(separacion=.2, x=.7)],
                 [llave], [llave, mano(separacion=.2, x=.7)]]
    assert alimentar(i, secuencia) == ["gesto_clic"]


def test_reiniciar_no_conserva_el_reposo_de_un_deslizamiento_anterior():
    i = InterpreteDeGestos()
    secuencia = [[mano(x=.2 + n * .1)] for n in range(5)]
    assert alimentar(i, secuencia) == ["gesto_pestana_siguiente"]
    i.reiniciar()
    assert alimentar(i, secuencia) == ["gesto_pestana_siguiente"]


def test_un_cruce_ambiguo_suspende_la_accion():
    i = InterpreteDeGestos(exigir_candado=True)
    alimentar(i, [[mano(LLAVE, x=.2), mano(x=.7)]])
    assert alimentar(i, [[mano(LLAVE, x=.45), mano(separacion=.2, x=.45)]]) == []
    assert not i.diagnostico["habilitado"]


def test_dos_detecciones_en_la_misma_posicion_no_forman_una_pareja():
    i = InterpreteDeGestos(exigir_candado=True)
    assert alimentar(i, [[mano(LLAVE, x=.5), mano("Closed_Fist", x=.5)]] * 5) == []
    assert not i.diagnostico["habilitado"]


def test_pareja_validada_reanuda_golpe_tras_perder_actora_un_fotograma():
    # Recorrido de la toma real del 03/10: 0,875 -> 0,804 -> hueco -> 0,393.
    # No debe emitir en el hueco; al volver la misma pareja sí puede completar.
    i = InterpreteDeGestos(exigir_candado=True)
    llave = mano(LLAVE, x=.15)
    secuencia = [[llave, mano(x=.875)], [llave, mano(x=.872)],
                 [llave, mano(x=.804)], [llave]]
    assert alimentar(i, secuencia, paso=.1) == []
    assert not i.diagnostico["habilitado"]
    assert i.observar([llave, mano(x=.393)], .4) == ["gesto_pestana_anterior"]


def test_ausencia_prolongada_no_reanuda_un_golpe_viejo_con_candado():
    i = InterpreteDeGestos(exigir_candado=True, tolerancia_mano=3)
    llave = mano(LLAVE, x=.15)
    secuencia = [[llave, mano(x=.875)], [llave, mano(x=.804)],
                 [llave], [llave], [llave], [llave, mano(x=.393)]]
    assert alimentar(i, secuencia, paso=.1) == []


def test_perder_llave_corta_el_movimiento_aunque_la_actora_sea_palma():
    i = InterpreteDeGestos(exigir_candado=True)
    llave = mano(LLAVE, x=.15)
    secuencia = [[llave, mano(x=.85)], [llave, mano(LLAVE, x=.84)],
                 [llave, mano(LLAVE, x=.83)], [mano(LLAVE, x=.80)],
                 [llave, mano(LLAVE, x=.45)]]
    assert alimentar(i, secuencia, paso=.1) == []


def test_caida_de_confianza_de_llave_no_arrastra_movimiento_al_recuperarla():
    i = InterpreteDeGestos(exigir_candado=True)
    secuencia = [[mano(LLAVE, x=.15), mano(x=.85)],
                 [mano(LLAVE, x=.15), mano(x=.84)],
                 [mano(LLAVE, confianza=.52, x=.15), mano(x=.8)],
                 [mano(LLAVE, x=.15), mano(x=.45)]]
    assert alimentar(i, secuencia, paso=.1) == []


def test_caida_prolongada_de_confianza_no_intercambia_manos_visibles():
    i = InterpreteDeGestos(exigir_candado=True)
    alimentar(i, [[mano(LLAVE, x=.15), mano(x=.45)]])
    for n in range(8):
        assert i.observar([mano(LLAVE, confianza=.55, x=.15),
                           mano(LLAVE, x=.45 + .03*n)], .1*(n+1)) == []
        assert not i.diagnostico["habilitado"]
    assert not i.armado
    assert i.observar([mano(LLAVE, x=.15), mano(LLAVE, x=.7)], 1.) == []
    assert i.diagnostico["llave"] == 0
    assert i.diagnostico["actor"] == 1


def test_dos_palmas_sin_papeles_no_se_asignan_por_diferencia_de_confianza():
    i = InterpreteDeGestos(exigir_candado=True)
    for n in range(8):
        assert i.observar([mano(LLAVE, confianza=.55, x=.15),
                           mano(LLAVE, x=.45 + .03*n)], .1*n) == []
        assert not i.diagnostico["habilitado"]


def test_quitar_ambas_manos_permite_una_nueva_asignacion_explicita():
    i = InterpreteDeGestos(exigir_candado=True)
    alimentar(i, [[mano(LLAVE, x=.15), mano(x=.7)]] + [[]]*5)
    assert alimentar(i, [[mano(x=.15), mano(LLAVE, x=.7)]]) == []
    assert i.diagnostico["llave"] == 1
    assert i.diagnostico["actor"] == 0


def test_registro_real_no_reasigna_la_actora_despues_de_desarmar():
    toma = json.loads((Path(__file__).parent / "fixtures/identidad_llave_2026-10-04.json")
                      .read_text(encoding="utf-8"))
    # Conserva el defecto histórico para poder comparar, sin alterar la toma.
    assert reproducir_toma(toma)["configuracion"]["identidad_pareja_estricta"] is False
    assert reproducir_toma(toma)["diferencias"] == []
    claves = {}
    for estricta in (False, True):
        i = InterpreteDeGestos(**toma["configuracion"], identidad_pareja_estricta=estricta)
        xs = []
        for f in toma["fotogramas"]:
            manos = [Mano(**m) for m in f["manos"]]
            i.observar(manos, f["t"])
            n = i.diagnostico["llave"]
            if n is not None:
                xs.append(manos[n].muneca[0])
        claves[estricta] = xs
    assert max(claves[False]) > .7  # el defecto seleccionaba la mano móvil
    assert max(claves[True]) < toma["resumen"]["llave_x_max"]


def test_cerrar_llave_para_reposicionar_no_emite_y_conserva_papeles():
    i = InterpreteDeGestos(exigir_candado=True)
    i.observar([mano(LLAVE, x=.15), mano(x=.35)], 0.)
    for n, x in enumerate((.4, .5, .6, .7, .75, .75, .75, .75), 1):
        assert i.observar([mano("Closed_Fist", x=.15), mano(LLAVE, x=x)], .1*n) == []
        assert not i.diagnostico["habilitado"]
    assert not i.armado
    for t in (.9, 1., 1.1):
        assert i.observar([mano(LLAVE, x=.15), mano(LLAVE, x=.75)], t) == []
        assert i.diagnostico["llave"] == 0
        assert i.diagnostico["actor"] == 1
    assert i.observar([mano(LLAVE, x=.15), mano(LLAVE, x=.6)], 1.2) == []
    assert i.observar([mano(LLAVE, x=.15), mano(LLAVE, x=.4)], 1.3) == ["gesto_pestana_anterior"]


def test_regreso_rapido_real_no_emite_accion_opuesta():
    toma = json.loads((Path(__file__).parent / "fixtures/regreso_2026-10-04.json")
                      .read_text(encoding="utf-8"))
    original = reproducir_toma(toma)
    assert original["diferencias"] == []
    assert [e["intencion"] for e in original["eventos"]] == [
        "gesto_pestana_siguiente", "gesto_pestana_anterior"]
    sin_reposo = reproducir_toma(toma, {"reposo_deslizamiento": 0.})
    assert len(sin_reposo["eventos"]) == 4


def test_regreso_real_tardio_necesita_reposo_medido():
    toma = json.loads((Path(__file__).parent / "fixtures/regreso_tardio_2026-10-04.json")
                      .read_text(encoding="utf-8"))
    original = reproducir_toma(toma)
    assert original["diferencias"] == []
    assert len(original["eventos"]) == 4
    corregido = reproducir_toma(toma, {"reposo_deslizamiento": 1.5})
    assert [e["intencion"] for e in corregido["eventos"]] == [
        "gesto_pestana_siguiente", "gesto_pestana_anterior"]
