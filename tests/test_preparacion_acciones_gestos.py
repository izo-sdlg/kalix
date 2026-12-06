from herramientas.probar_acciones_gestos import PreparacionDeAccion, recoger_aprobadas


def estado(t, **cambios):
    return dict(t=t, habilitado=True, deslizamiento_reposo=0., actor_x=.35,
                actor_gesto="Pointing_Up", actor_confianza=.9,
                pellizco_preparado=True, cerrado=False, pose_pellizco_valida=True,
                **cambios)


def test_preparacion_no_arranca_con_dos_palmas_o_actor_en_final():
    p = PreparacionDeAccion("gesto_pestana_siguiente", estabilidad=.2)
    for t in (0., .1, .2, .3):
        d = estado(t)
        d["actor_gesto"] = "Open_Palm"
        assert not p.actualizar(d)
    for t in (.4, .5, .6, .7):
        d = estado(t)
        d["actor_x"] = .75
        assert not p.actualizar(d)
    assert not p.actualizar(estado(.8))
    assert not p.actualizar(estado(.9))
    assert p.actualizar(estado(1.1))


def test_preparacion_solo_cuenta_fotogramas_nuevos_y_reinicia_sin_permiso():
    p = PreparacionDeAccion("gesto_pestana_siguiente", estabilidad=.2)
    assert not p.actualizar(estado(0.))
    for _ in range(20):
        assert not p.actualizar(estado(0.))
    d = estado(.1)
    d["habilitado"] = False
    assert not p.actualizar(d)
    assert not p.actualizar(estado(.2))
    assert not p.actualizar(estado(.3))
    assert p.actualizar(estado(.5))


def test_hueco_o_reposo_no_sirven_para_preparar():
    p = PreparacionDeAccion("gesto_pestana_siguiente", estabilidad=.2)
    assert not p.actualizar(estado(0.))
    assert not p.actualizar(estado(3.))
    d = estado(3.1)
    d["deslizamiento_reposo"] = .1
    assert not p.actualizar(d)
    assert not p.actualizar(estado(3.2))
    assert not p.actualizar(estado(3.3))
    assert p.actualizar(estado(3.5))


def test_preparar_clic_exige_apertura_valida_sin_cierre():
    p = PreparacionDeAccion("gesto_clic", estabilidad=.2)
    for t, atributo in ((0., "cerrado"), (.1, "pellizco_preparado"), (.2, "pose_pellizco_valida")):
        d = estado(t)
        d[atributo] = atributo == "cerrado"
        assert not p.actualizar(d)
    assert not p.actualizar(estado(.3))
    assert not p.actualizar(estado(.4))
    assert p.actualizar(estado(.6))


def test_preparar_izquierda_exige_inicio_a_la_derecha():
    p = PreparacionDeAccion("gesto_pestana_anterior", estabilidad=.2)
    assert not p.actualizar(estado(0.))
    for t in (.1, .2):
        d = estado(t)
        d["actor_x"] = .75
        assert not p.actualizar(d)
    d = estado(.4)
    d["actor_x"] = .75
    assert p.actualizar(d)


def test_primera_direccion_libre_prepara_desde_el_centro():
    p = PreparacionDeAccion("gesto_pestana_siguiente", estabilidad=.2, ambos_lados=True)
    assert not p.actualizar(estado(0.))
    for t in (.1, .2):
        d = estado(t)
        d["actor_x"] = .5
        assert not p.actualizar(d)
    d = estado(.4)
    d["actor_x"] = .5
    assert p.actualizar(d)


def test_victoria_se_prepara_con_indice_arriba_sin_ancla_horizontal():
    p = PreparacionDeAccion("gesto_colocar_ventana", estabilidad=.2)
    for t in (.1, .2):
        d = estado(t)
        d["actor_x"] = .9
        assert not p.actualizar(d)
    d = estado(.4)
    d["actor_x"] = .9
    assert p.actualizar(d)


def test_continuar_solo_conserva_efectos_observados():
    prueba = {"evento": "efecto_real", "id": "gesto_pestana_anterior", "correcto": True}
    informe = {"salida_real": True, "ventana_destino": "fixture propia",
               "resultados": {"gesto_pestana_anterior": True, "gesto_clic": True},
               "eventos": [prueba]}
    aprobadas, evidencias = recoger_aprobadas(informe)
    assert aprobadas == {"gesto_pestana_anterior": True}
    assert evidencias == [prueba]
    informe["eventos"] = []
    informe["evidencias_previas"] = evidencias
    assert recoger_aprobadas(informe) == (aprobadas, evidencias)


def test_clic_no_avanza_hasta_colocar_puntero_en_boton():
    p = PreparacionDeAccion("gesto_clic", estabilidad=.2)
    for t in (0., .1, .2, .3):
        assert not p.actualizar(estado(t), puntero_en_boton=False)
    assert not p.actualizar(estado(.4), puntero_en_boton=True)
    assert not p.actualizar(estado(.5), puntero_en_boton=True)
    assert p.actualizar(estado(.7), puntero_en_boton=True)
