"""Pruebas de la barra híbrida de progreso (Inicio A -> Compacta B <-> Hover A -> Listo)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QEvent, QPointF
from PyQt6.QtGui import QEnterEvent
from PyQt6.QtWidgets import QApplication

from disenos.isla.isla import Island, _colores_trabajo
from test_isla_preview import island  # noqa: F401


def test_flujo_hibrido_inicio_compacta_hover_y_listo(island):
    app = QApplication.instance()
    island.motion = False

    # 1) Al iniciar trabajo, se despliega en Forma A (236x38)
    island.set_trabajo_progreso(14, "Iniciando agente…", "agente")
    app.processEvents()
    assert island._modo_muesca() == "trabajando"
    assert island.target().width() == 236
    assert island.target().height() == 38
    assert island.cards["Actividad"].progress_active is True
    assert island.cards["Actividad"].progress_color == "#e69f45"

    # 2) Al concluir el vistazo inicial, pasa a Forma B compacta (128x38)
    island._finalizar_asomo_trabajo()
    app.processEvents()
    assert island._modo_muesca() == "trabajando"
    assert island.target().width() == 128
    assert island.target().height() == 38

    # 3) Al pasar el mouse encima, vuelve a Forma A (236x38)
    ev_in = QEnterEvent(QPointF(20, 15), QPointF(20, 15), QPointF(20, 15))
    island.enterEvent(ev_in)
    app.processEvents()
    assert island._hover_muesca is True
    assert island.target().width() == 236

    # 4) Al salir el mouse y cumplirse el retardo, vuelve a Forma B compacta (128x38)
    island.leaveEvent(QEvent(QEvent.Type.Leave))
    island._finalizar_hover_muesca()
    app.processEvents()
    assert island._hover_muesca is False
    assert island.target().width() == 128

    # 5) Al pasar a Listo, entra en modo trabajo_listo (240x38, verde esmeralda 100%)
    island.set_trabajo_progreso(100, "Tarea completada", "listo")
    app.processEvents()
    assert island._modo_muesca() == "trabajo_listo"
    assert island.target().width() == 240
    assert island.cards["Actividad"].progress_value == 100
    assert island.cards["Actividad"].progress_color == "#4fd18b"
    assert island._color_borde_muesca("trabajo_listo").name() == "#4fd18b"

    # 6) Tras el destello de Listo, vuelve a reposo (102x29) y oculta la barra
    island._finalizar_trabajo_listo()
    app.processEvents()
    assert island._modo_muesca() == "reposo"
    assert island.target().width() == 102
    assert island.cards["Actividad"].progress_active is False


def test_en_cola_usa_color_moradito_y_respeta_modo_juego(island):
    app = QApplication.instance()
    island.motion = False

    island.receive_activity("reposo", [], ["Abrir carpeta", "Resumir PDF"], None)
    app.processEvents()
    assert island._trabajo_categoria == "cola"
    assert _colores_trabajo("cola")[0] == "#9e8cff"
    assert island._color_borde_muesca("trabajando").name() == "#9e8cff"
    assert island.cards["Actividad"].progress_color == "#9e8cff"
    assert island.cards["Actividad"].color == "#9e8cff"

    # En Modo Juego (quiet=True), la muesca no se expande
    island.quiet = True
    assert island._modo_muesca() == "reposo"
    assert island.target().width() == 102


def test_estimar_progreso_agente_es_monotonico():
    from kalix_neural import NeuralThread

    pasos = ["user_input", "list_dir", "view_file", "replace_file_content", "run_command", "agent_response", "finish"]
    actual = 10
    valores = []
    for paso in pasos:
        actual = NeuralThread._estimar_progreso_agente(paso, actual)
        valores.append(actual)
    assert valores == sorted(valores)
    assert valores[0] >= 10
    assert valores[-1] >= 95
