"""
Tests del intérprete de gestos (PLAN_GESTOS, Fase 2).

Por qué estos y no otros
------------------------
Casi todo lo que importa en este módulo es una TRANSICIÓN, no una foto:

  - el clic ocurre cuando el pellizco se cierra, no mientras está cerrado;
  - una pose dispara una vez, no quince veces por segundo mientras se
    sostiene;
  - un deslizamiento no existe dentro de un solo fotograma.

Un test que mire un fotograma suelto no vería ninguna de esas tres cosas, y
los tres fallos que esconden son de los que se notan usándolo: diez clics
donde había uno, "para" repetido en bucle, la pestaña saltando dos veces.

Lo segundo que se vigila es que **el silencio sea silencio**: una mano
quieta, una pose desconocida o una confianza baja no pueden emitir nada. El
riesgo que hunde este proyecto no es que un gesto no se reconozca, sino que
se reconozca uno que no se hizo.

Sin cámara ni MediaPipe: se fabrican manos con `mano()` y se le dan al
intérprete. Esa es la razón de que el módulo no importe MediaPipe.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gestos_engine import (  # noqa: E402
    INTENCIONES, LLAVE, POSES, InterpreteDeGestos, Mano, pellizco,
)


def puntos(separacion=1.0, x_muneca=0.5):
    """
    21 puntos con un pellizco a medida.

    La palma se fija a 0,10 de ancho y el pulgar se separa del índice lo
    que haga falta para que `separacion` sea el valor normalizado que se
    pide, que es justo lo que leen los umbrales.
    """
    palma = 0.10
    pts = [(x_muneca, 0.50)] * 21
    pts[0] = (x_muneca, 0.50)              # muñeca
    pts[5] = (x_muneca + palma, 0.50)      # base del índice
    pts[8] = (x_muneca, 0.30)              # punta del índice
    pts[4] = (x_muneca + separacion * palma, 0.30)  # punta del pulgar
    for base, articulacion, punta, dx in ((9, 10, 12, .02), (13, 14, 16, -.02),
                                        (17, 18, 20, -.05)):
        pts[base] = (x_muneca + dx, .40)
        pts[articulacion] = (x_muneca + dx, .32)
        pts[punta] = (x_muneca + dx, .22)
    return pts


def mano(gesto="None", confianza=0.9, separacion=1.0, x=0.5):
    return Mano(puntos(separacion, x), gesto, confianza)


def alimentar(interprete, manos_por_fotograma, t0=0.0, paso=1 / 15):
    """Pasa varios fotogramas y devuelve todo lo emitido, en orden."""
    salida = []
    for i, manos in enumerate(manos_por_fotograma):
        salida += interprete.observar(manos, t0 + i * paso)
    return salida


class TestPellizco:
    def test_normaliza_por_el_ancho_de_la_palma(self):
        """
        El mismo gesto a distinta distancia de la cámara tiene que dar el
        mismo número. Si no, el umbral del clic solo valdría a la distancia
        a la que se midió.
        """
        cerca = [(x * 2, y * 2) for x, y in puntos(separacion=0.3)]
        lejos = puntos(separacion=0.3)
        assert pellizco(cerca) == pytest.approx(pellizco(lejos), abs=1e-9)

    def test_una_mano_incompleta_no_revienta(self):
        assert pellizco([]) is None
        assert pellizco([(0.5, 0.5)] * 3) is None

    def test_palma_de_ancho_cero_no_divide_entre_cero(self):
        pts = [(0.5, 0.5)] * 21
        assert pellizco(pts) is None


class TestClic:
    def test_se_emite_al_cerrar_y_solo_una_vez(self):
        i = InterpreteDeGestos()
        salida = alimentar(i, [
            [mano(separacion=1.0)],   # abierto
            [mano(separacion=0.2)],   # cierra -> clic
            [mano(separacion=0.2)],   # sigue cerrado, callado
            [mano(separacion=0.1)],   # más cerrado todavía, callado
        ])
        assert salida == ["gesto_clic"]

    def test_la_histeresis_evita_el_parpadeo(self):
        """
        Con un umbral único, una mano parada justo en el borde daría un
        clic por fotograma. Aquí, para volver a hacer clic hay que abrir de
        verdad, cruzando el umbral alto.
        """
        i = InterpreteDeGestos()
        salida = alimentar(i, [
            [mano(separacion=1.0)],
            [mano(separacion=0.40)],  # clic
            [mano(separacion=0.55)],  # suelta un poco: NO reabre (0.55 < 0.83)
            [mano(separacion=0.40)],  # vuelve a bajar: no hay segundo clic
            [mano(separacion=0.50)],
        ])
        assert salida == ["gesto_clic"]

    def test_dos_clics_de_verdad_se_emiten_los_dos(self):
        i = InterpreteDeGestos()
        salida = alimentar(i, [
            [mano(separacion=1.0)],
            [mano(separacion=0.2)],   # clic
            [mano(separacion=1.0)],   # abre del todo
            [mano(separacion=1.0)],
            [mano(separacion=1.0)],   # apertura confirmada
            [mano(separacion=0.2)],   # clic
        ])
        assert salida == ["gesto_clic", "gesto_clic"]

    def test_un_parpadeo_no_repite_el_clic(self):
        """
        El seguimiento pierde la mano de vez en cuando. Si un fotograma sin
        mano reiniciara la histéresis, al volver la MISMA mano todavía
        cerrada se daría por nuevo un cierre que ya hizo clic: dos clics
        donde el usuario hizo uno, y un clic de más es de los que duelen.
        """
        i = InterpreteDeGestos()
        salida = alimentar(i, [
            [mano(separacion=1.0)],
            [mano(separacion=0.2)],   # clic
            [],                       # parpadeo del seguimiento
            [mano(separacion=0.2)],   # la misma mano, sigue cerrada
        ])
        assert salida == ["gesto_clic"]


class TestPoses:
    def test_hay_que_sostenerla_para_que_dispare(self):
        """Un gesto de paso no puede disparar: por eso la confirmación."""
        i = InterpreteDeGestos(confirmacion=3)
        assert alimentar(i, [[mano("Closed_Fist")]]) == []
        assert alimentar(i, [[mano("Closed_Fist")]] * 2) == ["gesto_parar"]

    def test_sostenerla_mas_no_la_repite(self):
        i = InterpreteDeGestos(confirmacion=3)
        salida = alimentar(i, [[mano("Closed_Fist")]] * 30)
        assert salida == ["gesto_parar"]

    def test_soltarla_y_repetirla_si_dispara_dos_veces(self):
        i = InterpreteDeGestos(confirmacion=3)
        secuencia = ([[mano("Closed_Fist")]] * 3
                     + [[mano("None", confianza=0.0)]] * 2
                     + [[mano("Closed_Fist")]] * 3)
        assert alimentar(i, secuencia) == ["gesto_parar", "gesto_parar"]

    def test_una_pose_desconocida_no_emite_nada(self):
        i = InterpreteDeGestos()
        assert alimentar(i, [[mano("ILoveYou")]] * 20) == []

    def test_la_confianza_baja_no_cuenta(self):
        """
        Los seis gestos fiables puntuaron de 0,65 a 0,95. Por debajo de
        0,60 el clasificador está dudando, y dudar no es una orden.
        """
        i = InterpreteDeGestos(confianza_minima=0.60)
        assert alimentar(i, [[mano("Closed_Fist", confianza=0.4)]] * 20) == []

    def test_cambiar_de_pose_reinicia_la_cuenta(self):
        i = InterpreteDeGestos(confirmacion=3)
        secuencia = [[mano("Closed_Fist")], [mano("Victory")],
                     [mano("Closed_Fist")], [mano("Victory")]]
        assert alimentar(i, secuencia) == []

    def test_todas_las_poses_de_la_tabla_llegan_a_emitir(self):
        for pose, esperada in POSES.items():
            i = InterpreteDeGestos(confirmacion=2)
            assert alimentar(i, [[mano(pose)]] * 2) == [esperada]


class TestDeslizamiento:
    def test_a_la_derecha_pide_la_pestana_siguiente(self):
        i = InterpreteDeGestos(desplazamiento_minimo=0.25)
        recorrido = [[mano(x=0.20 + 0.10 * n)] for n in range(5)]
        assert alimentar(i, recorrido) == ["gesto_pestana_siguiente"]

    def test_a_la_izquierda_pide_la_anterior(self):
        i = InterpreteDeGestos(desplazamiento_minimo=0.25)
        recorrido = [[mano(x=0.80 - 0.10 * n)] for n in range(5)]
        assert alimentar(i, recorrido) == ["gesto_pestana_anterior"]

    def test_un_temblor_no_es_un_deslizamiento(self):
        i = InterpreteDeGestos(desplazamiento_minimo=0.25)
        tembleque = [[mano(x=0.50 + (0.01 if n % 2 else -0.01))] for n in range(30)]
        assert alimentar(i, tembleque) == []

    def test_moverse_despacio_fuera_de_la_ventana_no_cuenta(self):
        """
        Recorrer la pantalla entera en diez segundos es reposicionar el
        brazo, no deslizar. La ventana temporal es lo que los separa.
        """
        i = InterpreteDeGestos(desplazamiento_minimo=0.25, ventana_deslizamiento=0.6)
        lento = [[mano(x=0.10 + 0.02 * n)] for n in range(40)]
        assert alimentar(i, lento, paso=0.5) == []

    def test_se_desliza_con_la_mano_ABIERTA(self):
        """
        Como se hace de verdad. Los demás tests de esta clase deslizan con
        gesto "None" y por eso no vieron el fallo: al deslizar la mano va
        abierta, el clasificador la da como Open_Palm, y buscar la llave
        del candado incluso con el candado apagado la sacaba de ser la mano
        actora. La traza se borraba en cada fotograma y el deslizamiento no
        se disparaba nunca. Los otros tres gestos no lo sufrían porque
        ninguno es Open_Palm.
        """
        i = InterpreteDeGestos(exigir_candado=False, desplazamiento_minimo=0.25)
        abierta = [[mano(LLAVE, x=0.20 + 0.10 * n)] for n in range(5)]
        assert alimentar(i, abierta) == ["gesto_pestana_siguiente"]

    def test_con_candado_la_mano_de_la_llave_no_desliza(self):
        """
        Y el reverso: con el candado exigido, la mano que sostiene la palma
        es la llave y no puede además dar órdenes moviéndose.
        """
        i = InterpreteDeGestos(exigir_candado=True, desplazamiento_minimo=0.25)
        sola = [[mano(LLAVE, x=0.20 + 0.10 * n)] for n in range(5)]
        assert alimentar(i, sola) == []

    def test_con_candado_desliza_la_otra_mano(self):
        i = InterpreteDeGestos(exigir_candado=True, desplazamiento_minimo=0.25)
        pareja = [[mano(LLAVE, x=0.10), mano("None", x=0.20 + 0.10 * n)]
                  for n in range(5)]
        assert alimentar(i, pareja) == ["gesto_pestana_siguiente"]

    def test_el_reposo_impide_el_rebote(self):
        """
        Un brazo no se para en seco: sin reposo, la cola del propio
        movimiento dispararía un segundo deslizamiento.
        """
        i = InterpreteDeGestos(desplazamiento_minimo=0.25, reposo_deslizamiento=0.8)
        recorrido = [[mano(x=min(0.20 + 0.06 * n, 0.95))] for n in range(20)]
        assert alimentar(i, recorrido) == ["gesto_pestana_siguiente"]

    def test_un_parpadeo_no_borra_el_deslizamiento(self):
        """
        El caso exacto que grabó la primera medida en vivo, con sus números:
        la mano cruza de 0,74 a 0,26 -un deslizamiento de manual- y no
        disparaba nada porque a mitad del recorrido faltó UN fotograma y la
        traza se limpiaba entera.

        Es hermano del fallo anterior de esta clase. Aquel se escapó porque
        los tests deslizaban con gesto "None"; este, porque deslizaban con
        la mano visible en todos los fotogramas, que tampoco es como pasa
        de verdad: durante un golpe rápido el detector la pierde a menudo.
        """
        i = InterpreteDeGestos(desplazamiento_minimo=0.25, tolerancia_mano=3)
        golpe = [[mano(x=0.74)], [mano(x=0.70)], [mano(x=0.59)],
                 [],                                   # el parpadeo
                 [mano(x=0.29)], [mano(x=0.26)]]
        assert alimentar(i, golpe) == ["gesto_pestana_anterior"]

    def test_perder_la_mano_de_verdad_si_borra_la_traza(self):
        """
        La tolerancia son 200 ms, no una amnistía. Los parpadeos medidos
        duraban 3 fotogramas o menos; los de 9 y 17 eran la mano fuera del
        encuadre, y lo que hiciera antes de irse ya no es el mismo gesto.
        """
        i = InterpreteDeGestos(desplazamiento_minimo=0.25, tolerancia_mano=3)
        golpe = [[mano(x=0.74)], [mano(x=0.70)], [mano(x=0.59)],
                 [], [], [], [],                       # se fue de verdad
                 [mano(x=0.29)], [mano(x=0.27)], [mano(x=0.26)]]
        assert alimentar(i, golpe) == []


class TestCandado:
    def test_en_la_fase_2_viene_apagado_y_todo_obedece(self):
        i = InterpreteDeGestos(exigir_candado=False)
        assert i.armado
        assert alimentar(i, [[mano("Closed_Fist")]] * 3) == ["gesto_parar"]

    def test_con_candado_exigido_una_sola_mano_no_hace_nada(self):
        """La prueba que midió 0% de armado falso, ahora en la lógica."""
        i = InterpreteDeGestos(exigir_candado=True, confirmacion=2)
        assert alimentar(i, [[mano("Closed_Fist")]] * 20) == []
        assert not i.armado

    def test_la_palma_de_una_mano_habilita_el_gesto_de_la_otra(self):
        i = InterpreteDeGestos(exigir_candado=True, confirmacion=2)
        pareja = [[mano(LLAVE, x=0.2), mano("Closed_Fist")]] * 3
        assert alimentar(i, pareja) == ["gesto_parar"]

    def test_da_igual_el_orden_de_las_manos(self):
        """
        La lateralidad medida daba saltos y hasta 0,55 de confianza. La
        regla no distingue izquierda de derecha justo para no heredarlo.
        """
        i = InterpreteDeGestos(exigir_candado=True, confirmacion=2)
        alreves = [[mano("Closed_Fist"), mano(LLAVE, x=0.2)]] * 3
        assert alimentar(i, alreves) == ["gesto_parar"]

    def test_la_llave_no_es_ademas_un_gesto(self):
        """Una llave que también hace cosas no es una llave."""
        assert LLAVE not in POSES
        i = InterpreteDeGestos(exigir_candado=True, confirmacion=2)
        assert alimentar(i, [[mano(LLAVE, x=0.2), mano(LLAVE, x=0.2)]] * 5) == []

    def test_un_parpadeo_del_seguimiento_no_abre_el_candado(self):
        """
        Se midió hasta un 40% de fotogramas con una sola mano teniendo las
        dos arriba. Sin tolerancia, el candado se abriría a mitad de orden.
        """
        i = InterpreteDeGestos(exigir_candado=True, tolerancia_candado=5)
        alimentar(i, [[mano(LLAVE, x=0.2), mano("None", confianza=0.0)]])
        assert i.armado
        alimentar(i, [[mano("None", confianza=0.0)]] * 3)  # se pierde la llave
        assert i.armado, "tres fotogramas de parpadeo no deberian desarmar"

    def test_soltar_la_llave_de_verdad_desarma(self):
        i = InterpreteDeGestos(exigir_candado=True, tolerancia_candado=5)
        alimentar(i, [[mano(LLAVE, x=0.2), mano("None", confianza=0.0)]])
        alimentar(i, [[mano("None", confianza=0.0)]] * 6)
        assert not i.armado

    def test_al_desarmar_se_olvida_lo_que_habia_a_medias(self):
        """
        Sin esto, un puño empezado antes de soltar la llave se completaría
        al volver a armar, disparando algo que el usuario ya había
        abandonado.
        """
        i = InterpreteDeGestos(exigir_candado=True, confirmacion=3,
                               tolerancia_candado=2)
        alimentar(i, [[mano(LLAVE, x=0.2), mano("Closed_Fist")]] * 2)   # 2 de 3
        alimentar(i, [[mano("None", confianza=0.0)]] * 3)        # desarma
        salida = alimentar(i, [[mano(LLAVE, x=0.2), mano("Closed_Fist")]] * 2)
        assert salida == [], "la cuenta de la pose tenia que haberse reiniciado"

    def test_una_sola_mano_no_se_arma_a_si_misma(self):
        """
        El agujero que encontro la medida del silencio, con sus numeros.

        Una palma abierta cuya confianza baila alrededor del corte de 0,60 es
        la llave en un fotograma -y arma- y deja de serlo en el siguiente, con
        lo que pasaba a ser su propia mano actora con el candado ya armado. Se
        grabo con `Open_Palm 0,53` haciendo clic.

        El candado exige DOS manos por definicion; comprobar solo que esta no
        es la llave no es lo mismo.
        """
        i = InterpreteDeGestos(exigir_candado=True)
        sola = [
            [mano(LLAVE, confianza=0.72, separacion=1.20)],   # llave: arma
            [mano(LLAVE, confianza=0.53, separacion=0.30)],   # cae del corte
            [mano(LLAVE, confianza=0.72, separacion=1.20)],
            [mano("None", confianza=0.80, separacion=0.30)],
        ]
        assert alimentar(i, sola) == []

    def test_la_actora_sobrevive_a_un_parpadeo_de_la_llave(self):
        """
        Y el reverso, que es para lo que existe la tolerancia: con la pareja
        ya vista, perder la llave un fotograma no cancela la orden a medias.
        """
        i = InterpreteDeGestos(exigir_candado=True, confirmacion=3,
                               tolerancia_candado=5)
        pareja = [[mano(LLAVE, x=0.2), mano("Closed_Fist")]] * 2
        solo_actora = [[mano("Closed_Fist")]]      # la llave parpadea
        assert alimentar(i, pareja + solo_actora) == []
        assert i.armado  # conserva estado, pero no autoriza con una mano
        assert not i.diagnostico["habilitado"]
        assert alimentar(i, pareja[:1]) == ["gesto_parar"]

    def test_pasada_la_tolerancia_la_actora_sola_deja_de_mandar(self):
        i = InterpreteDeGestos(exigir_candado=True, confirmacion=3,
                               tolerancia_candado=3)
        alimentar(i, [[mano(LLAVE, x=0.2), mano("None", confianza=0.0)]])
        sola = [[mano("Closed_Fist")]] * 10
        assert alimentar(i, sola) == []


class TestSilencio:
    def test_sin_manos_no_pasa_nada(self):
        i = InterpreteDeGestos()
        assert alimentar(i, [[], [], []]) == []

    def test_una_mano_quieta_y_abierta_no_emite_nada(self):
        i = InterpreteDeGestos()
        assert alimentar(i, [[mano(separacion=1.0)]] * 60) == []

    def test_todo_lo_que_emite_esta_declarado(self):
        """
        INTENCIONES es el contrato con quien registre las intenciones: si
        aquí sale un nombre que no está en la lista, alguien va a recibir
        una intención que no tiene handler.
        """
        i = InterpreteDeGestos(confirmacion=1)
        emitido = set()
        for pose in POSES:
            emitido.update(alimentar(InterpreteDeGestos(confirmacion=1),
                                     [[mano(pose)]]))
        emitido.update(alimentar(InterpreteDeGestos(),
                                 [[mano(separacion=1.0)], [mano(separacion=0.1)]]))
        emitido.update(alimentar(InterpreteDeGestos(),
                                 [[mano(x=0.2 + 0.1 * n)] for n in range(5)]))
        emitido.update(alimentar(InterpreteDeGestos(),
                                 [[mano(x=0.9 - 0.1 * n)] for n in range(5)]))
        assert emitido <= set(INTENCIONES)
        assert emitido == set(INTENCIONES), "algo declarado no se llega a emitir nunca"
        del i
