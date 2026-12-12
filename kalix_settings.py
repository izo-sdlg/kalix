import json
import os
import shutil
import threading

from dotenv import set_key, load_dotenv
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QSlider, QComboBox, QPushButton, QMessageBox, QFileDialog,
    QWidget, QLineEdit, QCheckBox, QSpinBox, QTextEdit,
    QScrollArea, QFrame,
)
from PyQt6.QtCore import Qt, pyqtSignal, QRectF, QPointF
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen
from disenos.isla.transiciones import PilaAnimada

import kalix_console  # noqa: F401
import kalix_paletas
import kalix_personalidades
from kalix_iconos import BotonIcono
from config_manager import ConfigManager
from voice_engine import VoiceEngine
from voz_local import DANIELA
from kalix_paths import data_path
from kalix_estilo import controles_materia, fondo_transparente

# Aseguramos que las variables de entorno actuales estén en memoria
load_dotenv(data_path(".env"))


class VistaPrevia(QWidget):
    """Miniatura de la isla de KALIX dentro de Preferencias."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.paleta = kalix_paletas.obtener(None)
        self.alfa = 0.62
        self.setMinimumHeight(66)
        fondo_transparente(self)

    def set_datos(self, paleta=None, alfa=None):
        if paleta is not None:
            self.paleta = paleta
        if alfa is not None:
            self.alfa = max(0.0, min(1.0, float(alfa)))
        self.update()

    def paintEvent(self, evento):
        from disenos.isla.tema import pintar_tarjeta_luz

        pintor = QPainter(self)
        pintor.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        caja = QRectF(0, 0, self.width(), self.height())
        pintor.fillRect(caja, QColor("#08080a"))
        forma_ext = QPainterPath()
        forma_ext.addRoundedRect(caja.adjusted(1, 1, -1, -1), 13, 13)
        pintor.setClipPath(forma_ext)
        pintar_tarjeta_luz(pintor, forma_ext, caja, "#5eb6ff", intensidad=0.72)
        pintor.setClipping(False)
        pintor.setPen(QPen(QColor(255, 255, 255, 28), 1.0))
        pintor.setBrush(Qt.BrushStyle.NoBrush)
        pintor.drawPath(forma_ext)
        pintor.scale(self.width() / 144, self.height() / 72)
        pintor.setPen(Qt.PenStyle.NoPen)
        pintor.setBrush(QColor("#050507"))
        pintor.drawRoundedRect(QRectF(42, 6, 60, 16), 8, 8)
        for x in (65, 76):
            halo = QColor("#5eb6ff")
            halo.setAlpha(95)
            pintor.setBrush(halo)
            pintor.drawEllipse(QPointF(x + 1.5, 14), 4.2, 4.2)
            pintor.setBrush(QColor("#ffffff"))
            pintor.drawRoundedRect(QRectF(x, 11.2, 3.0, 5.6), 1.5, 1.5)
        pintor.setBrush(QColor(255, 255, 255, 16))
        pintor.setPen(QPen(QColor(255, 255, 255, 24), 0.7))
        pintor.drawRoundedRect(QRectF(12, 30, 56, 30), 7, 7)
        pintor.drawRoundedRect(QRectF(76, 30, 56, 30), 7, 7)
        pintor.setPen(QColor("#f5f5f7"))
        fuente = pintor.font()
        fuente.setPixelSize(9)
        fuente.setBold(True)
        pintor.setFont(fuente)
        pintor.drawText(QRectF(18, 34, 46, 14), Qt.AlignmentFlag.AlignVCenter, "Kalix")
        pintor.setPen(QColor("#a8d8ff"))
        fuente.setBold(False)
        fuente.setPixelSize(7)
        pintor.setFont(fuente)
        pintor.drawText(QRectF(18, 46, 46, 12), Qt.AlignmentFlag.AlignVCenter, "Obsidiana")
        pintor.drawText(QRectF(82, 46, 46, 12), Qt.AlignmentFlag.AlignVCenter, "En vivo")
        pintor.end()


class TarjetaAjustes(QFrame):
    """
    Grupo de ajustes con título y filas.

    Cada fila lleva su nombre y, debajo, una línea que explica para qué sirve.
    Es la diferencia entre un formulario y algo que se puede entender sin
    tener que preguntar.
    """

    def __init__(self, titulo, parent=None):
        super().__init__(parent)
        self.setObjectName("TarjetaAjustes")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        self.caja = QVBoxLayout(self)
        self.caja.setContentsMargins(0, 0, 0, 0)
        self.caja.setSpacing(0)

        self.lbl_titulo = QLabel(titulo.upper())
        self.lbl_titulo.setObjectName("TituloTarjeta")
        self.caja.addWidget(self.lbl_titulo)

    def agregar_fila(self, etiqueta, ayuda, control, ancho_control=286):
        """Una fila: a la izquierda el nombre y su ayuda, a la derecha el control."""
        fila = QFrame()
        fila.setObjectName("FilaAjuste")
        caja = QHBoxLayout(fila)
        caja.setContentsMargins(20, 17, 20, 17)
        caja.setSpacing(28)

        textos = QVBoxLayout()
        textos.setSpacing(1)
        lbl = QLabel(etiqueta)
        lbl.setObjectName("EtiquetaAjuste")
        lbl.setWordWrap(True)
        textos.addWidget(lbl)
        if ayuda:
            lbl_ayuda = QLabel(ayuda)
            lbl_ayuda.setObjectName("AyudaAjuste")
            lbl_ayuda.setWordWrap(True)
            textos.addWidget(lbl_ayuda)
        contenedor_texto = QWidget()
        fondo_transparente(contenedor_texto)
        contenedor_texto.setLayout(textos)
        contenedor_texto.setMinimumWidth(200)
        caja.addWidget(contenedor_texto, 1)

        if isinstance(control, QWidget):
            # Ancho fijo: un desplegable con un texto largo dentro reclama
            # media fila y deja la explicación partida palabra por palabra.
            control.setFixedWidth(ancho_control)
            caja.addWidget(control)
        else:  # un layout (deslizador + su número)
            envoltorio = QWidget()
            fondo_transparente(envoltorio)
            envoltorio.setFixedWidth(ancho_control)
            envoltorio.setLayout(control)
            caja.addWidget(envoltorio)

        self.caja.addWidget(fila)
        return fila

    def agregar_bloque(self, widget):
        """Mete un widget a lo ancho de la tarjeta (para cosas que no son fila)."""
        contenedor = QFrame()
        contenedor.setObjectName("FilaAjuste")
        caja = QHBoxLayout(contenedor)
        caja.setContentsMargins(16, 11, 16, 11)
        caja.addWidget(widget)
        self.caja.addWidget(contenedor)
        return contenedor


class FilaSeccion(QFrame):
    """Entrada del riel lateral: icono dibujado + nombre, toda ella pulsable."""

    pulsada = pyqtSignal()

    def __init__(self, icono, nombre, parent=None):
        super().__init__(parent)
        self.setObjectName("FilaSeccion")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(nombre)

        caja = QHBoxLayout(self)
        caja.setContentsMargins(9, 7, 9, 7)
        caja.setSpacing(10)

        self.icono = BotonIcono(icono, "", "#ffffff", 18)
        self.icono.setEnabled(False)
        self.icono.setStyleSheet("background: transparent; border: none;")
        self.lbl = QLabel(nombre)
        self.lbl.setObjectName("NombreSeccion")

        caja.addWidget(self.icono)
        caja.addWidget(self.lbl, 1)

    def mouseReleaseEvent(self, evento):
        if evento.button() == Qt.MouseButton.LeftButton:
            self.pulsada.emit()
        super().mouseReleaseEvent(evento)

    def keyPressEvent(self, evento):
        if evento.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.pulsada.emit()
            evento.accept()
        else:
            super().keyPressEvent(evento)

    def marcar(self, activa, paleta):
        senal = paleta["senal"]
        if activa:
            self.setStyleSheet(f"""
                QFrame#FilaSeccion {{
                    background: {kalix_paletas.rgba(senal, 0.13)};
                    border: 1px solid {kalix_paletas.rgba(senal, 0.32)};
                    border-radius: 8px;
                }}
                QLabel#NombreSeccion {{ color: {senal}; background: transparent;
                                        font-family: 'Segoe UI'; font-size: 13px; }}
            """)
            self.icono.set_color(senal)
        else:
            self.setStyleSheet("")
            self.icono.set_color(paleta["texto_tenue_solido"])


class SettingsWindow(QDialog):
    """Panel de configuración de KALIX: preferencias lógicas en JSON y secretos en .env."""

    #: (umbral medido, mensaje de error). Medir el ruido bloquea dos segundos,
    #: así que corre en un hilo — y los widgets de Qt solo se tocan desde el
    #: hilo de la interfaz, de ahí la señal en vez de un setText directo.
    ruido_medido = pyqtSignal(float, str)

    #: (eco medido, umbral propuesto, mensaje de error). Igual que la de
    #: arriba, pero esta bloquea lo que dure la frase de calibración.
    eco_medido = pyqtSignal(float, float, str)
    operacion_finalizada = pyqtSignal(object, object, object)

    PROVEEDORES = [
        ("agy_cli", "Antigravity CLI (Chat rápido + Agente)"),
        ("ollama", "Ollama (local, sin internet)"),
    ]

    ESFUERZOS_AGY = [
        ("low", "Bajo (más rápido)"),
        ("medium", "Medio (equilibrado)"),
        ("high", "Alto (tareas complejas)"),
    ]

    def __init__(self, main_window):
        super().__init__()
        self.main_window = main_window
        self.en_isla = True
        self.config = ConfigManager()
        self.operacion_finalizada.connect(self._finalizar_operacion)
        self._panel_cerrado = False
        self.finished.connect(self._cerrar_consultas)

        self.setWindowTitle("Kalix · Preferencias")
        self.setObjectName("PreferenciasMateria")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setMinimumSize(650, 355)
        self.resize(804, 576)

        # --- Rutas ---
        home = os.path.expanduser("~")
        self._default_download_folder = os.path.join(home, "Downloads", "KALIX")
        self.current_download_folder = self.config.get("Paths", "download_folder") or self._default_download_folder
        self.current_screenshot_folder = self.config.get("Paths", "screenshot_folder") or os.path.join(home, "Pictures", "KALIX")
        self.current_scripts_folder = self.config.get("Paths", "scripts_folder") or data_path("kalix_scripts")

        # Foto del "antes" de todo lo que el cerebro de KALIX solo lee al
        # arrancar (claves de API, proveedor, modelos). Al guardar se compara
        # contra el "después" para saber si de verdad hace falta reiniciar.
        self._estado_inicial_reinicio = self._snapshot_reinicio()

        # Foto de lo que se previsualiza en vivo, para poder deshacerlo si el
        # usuario cierra con «Cancelar». Se toma ANTES de construir la
        # interfaz: los deslizadores disparan su señal al recibir su valor
        # inicial y ya empezarían a pintar sobre la ventana.
        self._previa_inicial = self._previa_en_vivo()

        self._build_ui()
        self.ruido_medido.connect(self._mostrar_ruido)
        self.eco_medido.connect(self._mostrar_eco)

    def _snapshot_reinicio(self):
        """Valores que el núcleo solo relee al arrancar (LLMRouter lee el .env en su __init__)."""
        return {
            "provider": self.config.get("IA", "provider") or "agy_cli",
            "agy_fast_model": self.config.get("IA", "agy_fast_model") or "gemini-4-hydrogen-low",
            "agy_model": self.config.get("IA", "agy_model") or "",
            "agy_effort": self.config.get("IA", "agy_effort") or "medium",
            "agent_workspace": self.config.get("Paths", "agent_workspace") or "",
            "ollama_url": os.getenv("OLLAMA_URL", ""),
            "ollama_model": os.getenv("OLLAMA_MODEL", ""),
            "default_model": os.getenv("DEFAULT_MODEL", ""),
            "city": os.getenv("DEFAULT_CITY", ""),
        }

    # =======================================================
    # ESTRUCTURA GENERAL
    # =======================================================
    # Secciones del riel lateral: (icono dibujado, título, subtítulo)
    SECCIONES = [
        ("tema",       "Apariencia",  "Paleta, presencia y compañía. Previsualiza y guarda tu elección."),
        ("hud",        "IA y claves", "Qué cerebro piensa y con qué credenciales."),
        ("microfono",  "Voz",         "Cómo suena, por dónde te escucha y cómo te entiende."),
        ("consola",    "Sistema",     "Seguridad, automatización y atajos."),
        ("descargas",  "Rutas y servicios", "Carpetas, Google, IoT y el resto de conexiones."),
    ]

    def _build_ui(self):
        """Construye la barra/riel de secciones y sus páginas de configuración."""
        self.paleta = kalix_paletas.obtener(self.config.get("GUI", "paleta"))

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)

        self.cabecera = QFrame()
        self.cabecera.setObjectName("CabeceraAjustes")
        cabecera_h = QHBoxLayout(self.cabecera)
        cabecera_h.setContentsMargins(12, 8, 10, 8)
        cabecera_h.setSpacing(24)
        cab_v = QVBoxLayout()
        cab_v.setSpacing(2)
        self.lbl_titulo_seccion = QLabel(self.SECCIONES[0][1])
        self.lbl_titulo_seccion.setObjectName("TituloSeccion")
        cab_v.addWidget(self.lbl_titulo_seccion)
        self.lbl_sub_seccion = QLabel(self.SECCIONES[0][2])
        self.lbl_sub_seccion.setObjectName("SubSeccion")
        self.lbl_sub_seccion.setWordWrap(True)
        cab_v.addWidget(self.lbl_sub_seccion)
        cabecera_h.addLayout(cab_v, 1)

        medio = QHBoxLayout()
        medio.setContentsMargins(6, 4, 6, 0)
        medio.setSpacing(4)
        raiz.addLayout(medio, 1)
        columna = QVBoxLayout()
        columna.setSpacing(0)
        columna.addWidget(self.cabecera)

        # ---------- riel ----------
        self.riel = QFrame()
        self.riel.setObjectName("RielAjustes")
        self.riel.setFixedWidth(174)
        riel_v = QVBoxLayout(self.riel)
        riel_v.setContentsMargins(8, 10, 8, 8)
        riel_v.setSpacing(4)
        rotulo = QLabel("Preferencias")
        rotulo.setObjectName("TituloRiel")
        riel_v.addWidget(rotulo)

        self.botones_seccion = []
        for indice, (icono, nombre, _) in enumerate(self.SECCIONES):
            boton = FilaSeccion(icono, nombre)
            boton.setFixedHeight(36)
            boton.layout().setContentsMargins(7, 2, 5, 2)
            boton.pulsada.connect(lambda i=indice: self._ir_a_seccion(i))
            riel_v.addWidget(boton, 0)
            self.botones_seccion.append(boton)
        riel_v.addStretch()
        medio.addWidget(self.riel)
        medio.addLayout(columna, 1)

        self.paginas = PilaAnimada()
        for pagina in (self._build_visual_tab(), self._build_ia_tab(), self._build_voz_tab(),
                       self._build_sistema_tab(), self._build_servicios_tab()):
            self.paginas.addWidget(self._envolver_scroll(pagina))
        columna.addWidget(self.paginas, 1)
        riel_v.addWidget(self.previa, alignment=Qt.AlignmentFlag.AlignHCenter)

        # ---------- pie ----------
        self.pie = QFrame()
        self.pie.setObjectName("PieAjustes")
        pie_h = QHBoxLayout(self.pie)
        pie_h.setContentsMargins(12, 7, 12, 7)
        pie_h.setSpacing(9)

        self.btn_reset = QPushButton("Restablecer…")
        self.btn_reset.setObjectName("BotonReset")
        self.btn_reset.setToolTip("Devolver los ajustes a sus valores de fábrica")
        self.btn_reset.clicked.connect(self._preguntar_restablecer)

        self.btn_cancel = QPushButton("Cancelar")
        self.btn_cancel.setObjectName("BotonCancelar")
        self.btn_cancel.clicked.connect(self.reject)

        self.btn_save = QPushButton("Guardar y aplicar")
        self.btn_save.setObjectName("BotonGuardar")
        self.btn_save.clicked.connect(self._save_settings)

        for boton in (self.btn_reset, self.btn_cancel, self.btn_save):
            boton.setCursor(Qt.CursorShape.PointingHandCursor)
            boton.setMinimumHeight(34)

        pie_h.addWidget(self.btn_reset)
        self.lbl_guardado = QLabel("Guarda para conservar tus cambios.")
        self.lbl_guardado.setProperty("papel", "ayuda")
        pie_h.addWidget(self.lbl_guardado)
        pie_h.addStretch()
        pie_h.addWidget(self.btn_cancel)
        pie_h.addWidget(self.btn_save)
        raiz.addWidget(self.pie)

        self._aplicar_estilo_panel()
        self._ir_a_seccion(0)

    def _paleta_riel(self):
        return {
            "senal": "#f5f5f7",
            "segundo": "#5eb6ff",
            "lienzo": "#0a0a0d",
            "mate": "#141419",
            "superficie": "#1f1f28",
            "texto": "#f5f5f7",
            "texto_tenue_solido": "#9494a1",
            "borde": "rgba(255, 255, 255, 0.14)",
        }

    def _ir_a_seccion(self, indice):
        """Cambia de página y actualiza el riel y la cabecera."""
        self.paginas.setCurrentIndex(indice)
        _, nombre, subtitulo = self.SECCIONES[indice]
        self.lbl_titulo_seccion.setText(nombre)
        self.lbl_sub_seccion.setText(subtitulo)
        self.previa.setVisible(indice == 0)
        pal_riel = self._paleta_riel()
        for numero, boton in enumerate(self.botones_seccion):
            boton.marcar(numero == indice, pal_riel)

    def _aplicar_estilo_panel(self):
        """Preferencias de la isla con estética Obsidiana Kalix."""
        p = self.paleta
        self.setStyleSheet(controles_materia(p) + """
            QDialog#PreferenciasMateria, QFrame#PieAjustes {
                background: #08080a;
                color: #f5f5f7;
            }
            QFrame#CabeceraAjustes { background: transparent; border: none; }
            QFrame#PieAjustes { border: none; border-top: 1px solid rgba(255, 255, 255, 0.07); }
            QFrame#RielAjustes {
                background: transparent;
                border: none;
                border-right: 1px solid rgba(255, 255, 255, 0.07);
                border-radius: 0px;
            }
            QFrame#FilaSeccion { border: 1px solid transparent; border-radius: 9px; }
            QFrame#FilaSeccion:hover, QFrame#FilaSeccion:focus { background: #1f1f28; }
            QLabel#NombreSeccion { color: #9494a1; font-size: 12px; }
            QFrame#TarjetaAjustes {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #14141c, stop:0.75 #111118, stop:1 #161822);
                border: 1px solid rgba(255, 255, 255, 0.09);
                border-radius: 15px;
            }
            QFrame#FilaAjuste { background: transparent; border: none; border-bottom: 1px solid rgba(255, 255, 255, 0.06); }
            QLabel#TituloSeccion { font-family: 'Segoe UI'; font-size: 21px; font-weight: 700; color: #ffffff; }
            QLabel#SubSeccion, QLabel#AyudaAjuste, QLabel[papel='ayuda'] { color: #9a9aa8; font-size: 11px; }
            QLabel#SubSeccion { font-size: 12px; }
            QLabel#TituloRiel { font-size: 14px; font-weight: 700; color: #ffffff; padding: 4px 8px 8px; }
            QLabel#TituloTarjeta {
                color: #5eb6ff;
                font: 600 10px 'Consolas', monospace;
                padding: 11px 16px;
                letter-spacing: 1.5px;
                border-bottom: 1px solid rgba(255, 255, 255, 0.07);
            }
            QLabel#EtiquetaAjuste { color: #f5f5f7; font-size: 13px; font-weight: 600; }
            QLabel#ValorAjuste {
                color: #ffffff;
                font: 700 11px 'Consolas', monospace;
                background: rgba(255, 255, 255, 0.07);
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-radius: 8px;
                padding: 1px 8px;
                max-height: 22px;
                min-width: 42px;
            }
            QLineEdit, QPlainTextEdit, QComboBox, QSpinBox {
                background: #181820;
                color: #f5f5f7;
                border: 1px solid rgba(255, 255, 255, 0.10);
                border-radius: 9px;
                padding: 6px 10px;
            }
            QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus {
                border-color: rgba(255, 255, 255, 0.30);
            }
            QComboBox QAbstractItemView {
                background: #16161d;
                color: #f5f5f7;
                border: 1px solid rgba(255, 255, 255, 0.12);
                selection-background-color: #262632;
            }
            QPushButton {
                background: #1b1b23;
                color: #ececf2;
                border: 1px solid rgba(255, 255, 255, 0.10);
                border-radius: 10px;
                padding: 6px 12px;
            }
            QPushButton:hover { background: #252530; border-color: rgba(255, 255, 255, 0.22); }
            QPushButton#BotonReset {
                background: transparent;
                color: #9a9aa7;
                border: 1px solid rgba(255, 255, 255, 0.08);
            }
            QPushButton#BotonReset:hover { color: #f5f5f7; background: rgba(255, 255, 255, 0.05); }
            QPushButton#BotonGuardar {
                background: #f5f5f7;
                color: #09090b;
                border: 1px solid #f5f5f7;
                font-weight: 600;
            }
            QPushButton#BotonGuardar:hover { background: #ffffff; }
            QPushButton#BotonAcento {
                background: #23232e;
                color: #f5f5f7;
                border: 1px solid rgba(255, 255, 255, 0.16);
                font-weight: 600;
            }
            QSlider::groove:horizontal { height: 6px; border-radius: 3px; background: #26262f; }
            QSlider::sub-page:horizontal { height: 6px; border-radius: 3px; background: #f5f5f7; }
            QSlider::handle:horizontal { width: 14px; height: 14px; margin: -4px 0; border-radius: 7px; background: #ffffff; }
            QScrollBar:vertical { background: transparent; width: 6px; }
            QScrollBar::handle:vertical { background: rgba(255, 255, 255, 0.16); border-radius: 3px; min-height: 24px; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
        """)
        pal_riel = self._paleta_riel()
        for indice, boton in enumerate(self.botones_seccion):
            boton.marcar(indice == self.paginas.currentIndex(), pal_riel)

    def _envolver_scroll(self, widget):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        widget.layout().setContentsMargins(9, 4, 9, 8)
        widget.layout().setSpacing(10)
        for fila in widget.findChildren(QFrame, "FilaAjuste"):
            caja = fila.layout()
            caja.setContentsMargins(12, 8, 12, 8)
            caja.setSpacing(12)
            if caja.count() == 2:
                caja.itemAt(0).widget().setMinimumWidth(130)
                control = caja.itemAt(1).widget()
                control.setFixedWidth(min(224, control.maximumWidth()))
        for combo in widget.findChildren(QComboBox):
            if not combo.toolTip():
                combo.setToolTip(combo.currentText())
                combo.currentTextChanged.connect(combo.setToolTip)
        scroll.setWidget(widget)
        return scroll

    # =======================================================
    # 🎨 PESTAÑA 1: APARIENCIA
    # =======================================================
    def _pagina(self):
        """Lienzo común de una sección: fondo transparente y aire alrededor."""
        tab = QWidget()
        fondo_transparente(tab)
        caja = QVBoxLayout(tab)
        caja.setContentsMargins(24, 18, 24, 20)
        caja.setSpacing(16)
        return tab, caja

    def _poner_ruta(self, campo, ruta):
        """
        Muestra la parte útil de una ruta larga y deja la completa en el aviso.
        Un campo estrecho recortaba por el principio y se leía "ARio\\Downloads",
        que no dice nada.
        """
        ruta = ruta or ""
        partes = [p for p in ruta.replace("/", "\\").split("\\") if p]
        corta = "…\\" + "\\".join(partes[-2:]) if len(partes) > 2 else ruta
        campo.setText(corta)
        campo.setToolTip(ruta)
        campo.setCursorPosition(0)

    def _campo_con_boton(self, campo, texto_boton, accion):
        """Un campo de texto con su botón pegado a la derecha."""
        envoltorio = QWidget()
        fondo_transparente(envoltorio)
        caja = QHBoxLayout(envoltorio)
        caja.setContentsMargins(0, 0, 0, 0)
        caja.setSpacing(7)
        boton = QPushButton(texto_boton)
        boton.setFixedWidth(66)
        boton.clicked.connect(accion)
        caja.addWidget(campo, 1)
        caja.addWidget(boton)
        return envoltorio

    def _build_visual_tab(self):
        """
        Apariencia, en tarjetas: arriba la vista previa en vivo y debajo los
        ajustes agrupados, cada uno con su explicación. Todos los controles
        conservan el nombre de siempre para no romper el guardado.
        """
        tab = QWidget()
        fondo_transparente(tab)
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(24, 18, 24, 20)
        layout.setSpacing(16)

        # ---------- vista previa ----------
        self.previa = VistaPrevia()
        self.previa.setFixedSize(132, 66)

        # ---------- tarjeta: KALIX ----------
        tarjeta_kalix = TarjetaAjustes("Identidad")

        self.combo_paleta = QComboBox()
        for clave, etiqueta in kalix_paletas.listar():
            self.combo_paleta.addItem(etiqueta, clave)
        indice = self.combo_paleta.findData(self.config.get("GUI", "paleta") or "nebula")
        if indice >= 0:
            self.combo_paleta.setCurrentIndex(indice)
        self.combo_paleta.currentIndexChanged.connect(self._refrescar_previa)
        tarjeta_kalix.agregar_fila(
            "Paleta",
            "El color de señal se reserva para lo que está vivo: escuchando, hablando, ejecutando.",
            self.combo_paleta,
        )

        self.combo_espectro = QComboBox()
        for clave, etiqueta in kalix_paletas.FORMAS_ESPECTRO:
            self.combo_espectro.addItem(etiqueta, clave)
        indice = self.combo_espectro.findData(self.config.get("GUI", "espectro_forma") or "aro")
        if indice >= 0:
            self.combo_espectro.setCurrentIndex(indice)
        tarjeta_kalix.agregar_fila(
            "Forma del espectro",
            "Cómo se dibuja el orbe cuando KALIX escucha o habla.",
            self.combo_espectro,
        )

        tam_layout = QHBoxLayout()
        tam_layout.setContentsMargins(0, 0, 0, 0)
        tam_layout.setSpacing(10)
        self.tam_slider = QSlider(Qt.Orientation.Horizontal)
        self.tam_slider.setRange(90, 260)
        tam_actual = int(self.config.get("GUI", "espectro_tam") or 150)
        self.tam_slider.setValue(tam_actual)
        self.tam_value_label = QLabel(f"{tam_actual} px")
        self.tam_value_label.setObjectName("ValorAjuste")
        self.tam_slider.valueChanged.connect(self._on_tam_espectro_changed)
        tam_layout.addWidget(self.tam_slider)
        tam_layout.addWidget(self.tam_value_label)
        tarjeta_kalix.agregar_fila(
            "Tamaño del espectro",
            "Se previsualiza en la ventana mientras lo arrastras.",
            tam_layout,
        )

        self.combo_texto = QComboBox()
        for clave, etiqueta in [
            ("cinta", "Cinta — se enciende con la voz"),
            ("maquina", "Máquina — letra por letra"),
            ("ola", "Ola — las palabras van apareciendo"),
            ("directa", "Directa — sin animación"),
        ]:
            self.combo_texto.addItem(etiqueta, clave)
        indice = self.combo_texto.findData(self.config.get("GUI", "texto_anim") or "cinta")
        if indice >= 0:
            self.combo_texto.setCurrentIndex(indice)
        tarjeta_kalix.agregar_fila(
            "Texto de las respuestas",
            "Cinta usa los tiempos reales de la voz: cada palabra se enciende cuando suena.",
            self.combo_texto,
        )

        # Existía en el JSON y lo usaba _animar_entrada(), pero no había
        # forma de tocarlo sin editar el archivo a mano.
        self.combo_movimiento = QComboBox()
        for clave, etiqueta in [
            ("entrada_pulso", "Entrada y pulso — llega y late"),
            ("entrada", "Entrada — solo llega desde abajo"),
            ("pulso", "Pulso — solo late al responder"),
            ("quieto", "Quieto — sin movimiento"),
        ]:
            self.combo_movimiento.addItem(etiqueta, clave)
        indice = self.combo_movimiento.findData(self.config.get("GUI", "movimiento") or "entrada_pulso")
        if indice >= 0:
            self.combo_movimiento.setCurrentIndex(indice)
        tarjeta_kalix.agregar_fila(
            "Movimiento de las tarjetas",
            "El pulso anima la cifra y los anillos del orbe. Quieto muestra los datos sin animarlos.",
            self.combo_movimiento,
        )
        layout.addWidget(tarjeta_kalix)

        # ---------- tarjeta: VENTANA ----------
        tarjeta_ventana = TarjetaAjustes("Ventana")

        alpha_layout = QHBoxLayout()
        alpha_layout.setContentsMargins(0, 0, 0, 0)
        alpha_layout.setSpacing(10)
        self.alpha_slider = QSlider(Qt.Orientation.Horizontal)
        self.alpha_slider.setRange(0, 100)
        alfa_configurado = self.config.get("GUI", "panel_alpha")
        alfa_actual = int((0.62 if alfa_configurado is None else alfa_configurado) * 100)
        self.alpha_slider.setValue(alfa_actual)
        self.alpha_value_label = QLabel(f"{alfa_actual}%")
        self.alpha_value_label.setObjectName("ValorAjuste")
        self.alpha_slider.valueChanged.connect(self._on_alpha_changed)
        alpha_layout.addWidget(self.alpha_slider)
        alpha_layout.addWidget(self.alpha_value_label)
        tarjeta_ventana.agregar_fila(
            "Opacidad de paneles",
            "Bájala para que se vea más el fondo: son los paneles los que lo tapan.",
            alpha_layout,
        )

        op_layout = QHBoxLayout()
        op_layout.setContentsMargins(0, 0, 0, 0)
        op_layout.setSpacing(10)
        self.op_slider = QSlider(Qt.Orientation.Horizontal)
        self.op_slider.setRange(20, 100)
        op_actual = int((self.config.get("GUI", "opacity") or 0.95) * 100)
        self.op_slider.setValue(op_actual)
        self.op_value_label = QLabel(f"{op_actual}%")
        self.op_value_label.setObjectName("ValorAjuste")
        self.op_slider.valueChanged.connect(self._on_opacity_changed)
        op_layout.addWidget(self.op_slider)
        op_layout.addWidget(self.op_value_label)
        tarjeta_ventana.agregar_fila(
            "Opacidad de la ventana",
            "Qué tan translúcido es KALIX sobre el escritorio.",
            op_layout,
        )

        self.combo_densidad = QComboBox()
        for clave, etiqueta in [
            ("compacta", "Compacta — cabe más en pantalla"),
            ("comoda", "Cómoda — más aire entre paneles"),
        ]:
            self.combo_densidad.addItem(etiqueta, clave)
        indice = self.combo_densidad.findData(self.config.get("GUI", "densidad") or "compacta")
        if indice >= 0:
            self.combo_densidad.setCurrentIndex(indice)
        tarjeta_ventana.agregar_fila(
            "Densidad",
            "Cambia los márgenes y el tamaño del texto de toda la ventana.",
            self.combo_densidad,
        )

        self.combo_tema = QComboBox()
        self.combo_tema.addItems(["dark", "light", "auto"])
        self.combo_tema.setCurrentText(self.config.get("GUI", "theme") or "dark")
        tarjeta_ventana.agregar_fila(
            "Tema base",
            "Nácar y Glaciar ajustan los diálogos a su luminosidad. En las paletas heredadas puedes elegirlo.",
            self.combo_tema,
        )

        self.check_tinte = QCheckBox("Teñir el fondo según el estado (escuchando / hablando)")
        self.check_tinte.setChecked(bool(self.config.get("GUI", "tinte_estado")))
        self.check_tinte.setToolTip(
            "Un velo suave del color de señal mientras te escucha, y del color de\n"
            "la voz mientras habla. Apágalo si prefieres el fondo siempre igual."
        )
        tarjeta_ventana.agregar_bloque(self.check_tinte)
        layout.addWidget(tarjeta_ventana)

        # ---------- tarjeta: Voz y gestos ----------
        tarjeta_hud = TarjetaAjustes("Voz y gestos")

        hud_layout = QHBoxLayout()
        hud_layout.setContentsMargins(0, 0, 0, 0)
        hud_layout.setSpacing(10)
        self.overlay_slider = QSlider(Qt.Orientation.Horizontal)
        self.overlay_slider.setRange(20, 100)
        overlay_actual = int((self.config.get("Overlay", "opacity") or 0.95) * 100)
        self.overlay_slider.setValue(overlay_actual)
        self.overlay_value_label = QLabel(f"{overlay_actual}%")
        self.overlay_value_label.setObjectName("ValorAjuste")
        self.overlay_slider.valueChanged.connect(self._on_overlay_opacity_changed)
        hud_layout.addWidget(self.overlay_slider)
        hud_layout.addWidget(self.overlay_value_label)
        tarjeta_hud.agregar_fila(
            "Intensidad del fondo",
            "Cambia el fondo de Voz y gestos sin atenuar los controles.",
            hud_layout,
        )

        self.check_hud_inicio = QCheckBox("Mostrar la isla plegada también al iniciar en la bandeja")
        self.check_hud_inicio.setChecked(bool(self.config.get("Overlay", "show_on_startup")))
        tarjeta_hud.agregar_bloque(self.check_hud_inicio)

        self.check_hud_encima = QCheckBox("Mantener la isla sobre las demás ventanas")
        self.check_hud_encima.setChecked(bool(self.config.get("Overlay", "always_on_top")))
        self.check_hud_encima.setToolTip("Se aplica a la isla completa.")
        tarjeta_hud.agregar_bloque(self.check_hud_encima)
        layout.addWidget(tarjeta_hud)

        tarjeta_mascota = TarjetaAjustes("Mimo · Compañía en la isla")
        self.check_mascota = QCheckBox("Mostrar a Mimo dentro de la isla")
        self.check_mascota.setChecked(bool(self.config.get("Mascota", "visible")))
        tarjeta_mascota.agregar_bloque(self.check_mascota)
        self.check_mascota_animada = QCheckBox("Animar la mascota")
        self.check_mascota_animada.setChecked(bool(self.config.get("Mascota", "animada")))
        tarjeta_mascota.agregar_bloque(self.check_mascota_animada)
        self.spin_mascota = QSpinBox()
        self.spin_mascota.setRange(72, 180)
        self.spin_mascota.setSuffix(" px")
        self.spin_mascota.setValue(int(self.config.get("Mascota", "tamano") or 112))
        tarjeta_mascota.agregar_fila("Tamaño", "Tamaño de Mimo en su panel.", self.spin_mascota)
        layout.addWidget(tarjeta_mascota)

        layout.addStretch()
        self._refrescar_previa()   # la miniatura arranca ya con lo que hay guardado
        return tab

    def _on_alpha_changed(self, valor):
        self.alpha_value_label.setText(f"{valor}%")
        self._refrescar_previa()

    def _refrescar_previa(self, *_):
        """Repinta la miniatura con lo que hay seleccionado ahora mismo."""
        paleta = kalix_paletas.obtener(self.combo_paleta.currentData())
        tema = getattr(self, "combo_tema", None)
        if tema is not None:
            tema.setEnabled("clara" not in paleta)
            if "clara" in paleta:
                tema.setCurrentText("light" if paleta["clara"] else "dark")
        previa = getattr(self, "previa", None)
        if previa is None:
            return
        previa.set_datos(
            paleta=kalix_paletas.obtener(self.combo_paleta.currentData()),
            alfa=self.alpha_slider.value() / 100.0,
        )

    # =======================================================
    # 🧠 PESTAÑA 2: IA Y APIS
    # =======================================================
    def _build_ia_tab(self):
        tab, layout = self._pagina()

        # ---------- cerebro principal ----------
        tarjeta = TarjetaAjustes("Cerebro de IA")
        self.combo_proveedor = QComboBox()
        for valor, etiqueta in self.PROVEEDORES:
            self.combo_proveedor.addItem(etiqueta, valor)
        indice = self.combo_proveedor.findData(self.config.get("IA", "provider") or "agy_cli")
        self.combo_proveedor.setCurrentIndex(indice if indice >= 0 else 0)
        tarjeta.agregar_fila(
            "Cerebro principal",
            "Antigravity en doble velocidad (chat rápido + agente) u Ollama local sin internet.",
            self.combo_proveedor,
        )
        self.check_respaldo = QCheckBox("Usar el otro cerebro como respaldo automático si el principal falla")
        self.check_respaldo.setChecked(bool(self.config.get("IA", "auto_fallback", False)))
        tarjeta.agregar_bloque(self.check_respaldo)
        layout.addWidget(tarjeta)

        # ---------- Doble velocidad de Antigravity ----------
        tarjeta_cli = TarjetaAjustes("Antigravity CLI (Doble velocidad)")
        self.input_agy_fast_model = QLineEdit()
        self.input_agy_fast_model.setText(
            self.config.get("IA", "agy_fast_model") or "gemini-4-hydrogen-low"
        )
        self.input_agy_fast_model.setPlaceholderText("gemini-4-hydrogen-low")
        tarjeta_cli.agregar_fila(
            "Modelo rápido (chat)",
            "Usado en preguntas y conversación (modo plan, esfuerzo bajo, sin editar archivos).",
            self.input_agy_fast_model,
        )

        self.combo_effort_agy = QComboBox()
        for valor, etiqueta in self.ESFUERZOS_AGY:
            self.combo_effort_agy.addItem(etiqueta, valor)
        idx_eff = self.combo_effort_agy.findData(self.config.get("IA", "agy_effort") or "medium")
        if idx_eff >= 0:
            self.combo_effort_agy.setCurrentIndex(idx_eff)
        tarjeta_cli.agregar_fila(
            "Esfuerzo en tareas de agente",
            "Nivel de razonamiento cuando KALIX programa o crea documentos.",
            self.combo_effort_agy,
        )

        self.input_agy_model = QLineEdit()
        self.input_agy_model.setText(self.config.get("IA", "agy_model") or "")
        self.input_agy_model.setPlaceholderText("Automático (potente, recomendado)")
        tarjeta_cli.agregar_fila(
            "Modelo de agente (tareas)",
            "Déjalo vacío para usar el modelo predeterminado de Antigravity.",
            self.input_agy_model,
        )

        self.input_workspace_agente = QLineEdit()
        self.input_workspace_agente.setText(self.config.get("Paths", "agent_workspace") or "")
        self.input_workspace_agente.setPlaceholderText("kalix_workspace (aislado por defecto)")
        tarjeta_cli.agregar_fila(
            "Carpeta del agente",
            "Dónde trabaja Antigravity cuando no le pides el Escritorio.",
            self.input_workspace_agente,
        )

        self.btn_verificar_clis = QPushButton("Verificar Antigravity CLI")
        self.btn_verificar_clis.clicked.connect(self._verificar_clis_locales)
        tarjeta_cli.agregar_bloque(self.btn_verificar_clis)
        layout.addWidget(tarjeta_cli)

        # ---------- personalidad ----------
        # Va aquí arriba, antes de las claves: es lo que se cambia a
        # menudo. Las claves se ponen una vez y no se vuelven a mirar.
        tarjeta_pers = TarjetaAjustes("Personalidad")
        self.combo_personalidad = QComboBox()
        for personalidad in kalix_personalidades.listar():
            self.combo_personalidad.addItem(personalidad.nombre, personalidad.id)
        posicion = self.combo_personalidad.findData(
            self.config.get("IA", "personalidad") or kalix_personalidades.ID_PREDETERMINADA)
        if posicion >= 0:
            self.combo_personalidad.setCurrentIndex(posicion)
        tarjeta_pers.agregar_fila(
            "Cómo suena",
            "Cambia el tono, no lo que sabe hacer. Se aplica al instante.",
            self.combo_personalidad,
        )

        self.lbl_personalidad = QLabel()
        self.lbl_personalidad.setObjectName("AyudaAjuste")
        self.lbl_personalidad.setWordWrap(True)
        tarjeta_pers.agregar_bloque(self.lbl_personalidad)

        self.texto_personalidad = QTextEdit()
        self.texto_personalidad.setPlainText(self.config.get("IA", "personalidad_texto") or "")
        self.texto_personalidad.setPlaceholderText(
            "Describe cómo quieres que hable. Por ejemplo: hablas como un\n"
            "controlador aéreo, frases cortas y cerradas, confirmas cada\n"
            "orden antes de ejecutarla."
        )
        self.texto_personalidad.setFixedHeight(104)
        self.contenedor_personalidad = tarjeta_pers.agregar_bloque(self.texto_personalidad)

        # Acompaña siempre a la ranura personalizada, no es un aviso que se
        # cierre: es la respuesta a "¿por qué mi personalidad no usa emojis
        # si se lo he pedido?", y esa pregunta llega tarde, cuando el texto
        # ya está escrito.
        aviso = QLabel(
            "Escribas lo que escribas, KALIX seguirá sin emojis, sin markdown y "
            "sin presentarse: lo que dice se lee en voz alta y esas reglas no se "
            "pueden desactivar."
        )
        aviso.setObjectName("AyudaAjuste")
        aviso.setWordWrap(True)
        self.aviso_personalidad = tarjeta_pers.agregar_bloque(aviso)

        self.combo_personalidad.currentIndexChanged.connect(self._refrescar_personalidad)
        self._refrescar_personalidad()
        layout.addWidget(tarjeta_pers)

        # ---------- ollama ----------
        tarjeta_ollama = TarjetaAjustes("Ollama (local, sin internet)")
        self.input_ollama = QLineEdit()
        self.input_ollama.setText(os.getenv("OLLAMA_URL", "http://localhost:11434"))
        tarjeta_ollama.agregar_fila("Servidor", "Donde corre el demonio de Ollama.", self.input_ollama)

        modelo_ollama = QWidget()
        fondo_transparente(modelo_ollama)
        caja_ollama = QHBoxLayout(modelo_ollama)
        caja_ollama.setContentsMargins(0, 0, 0, 0)
        caja_ollama.setSpacing(7)
        self.combo_modelo_ollama = QComboBox()
        self.combo_modelo_ollama.setEditable(True)
        self.combo_modelo_ollama.setCurrentText(os.getenv("OLLAMA_MODEL", "phi3:latest"))
        self.btn_detectar_ollama = QPushButton("Detectar")
        self.btn_detectar_ollama.setFixedWidth(74)
        self.btn_detectar_ollama.setToolTip("Buscar los modelos que ya tienes descargados")
        self.btn_detectar_ollama.clicked.connect(self._detectar_modelos_ollama)
        caja_ollama.addWidget(self.combo_modelo_ollama, 1)
        caja_ollama.addWidget(self.btn_detectar_ollama)
        tarjeta_ollama.agregar_fila("Modelo", "Pulsa Detectar para leerlos del servidor.", modelo_ollama)
        layout.addWidget(tarjeta_ollama)

        # ---------- memoria ----------
        tarjeta_mem = TarjetaAjustes("Memoria a largo plazo")
        self.check_historial = QCheckBox("Guardar las conversaciones en la memoria vectorial")
        self.check_historial.setChecked(bool(self.config.get("IA", "save_history")))
        tarjeta_mem.agregar_bloque(self.check_historial)

        self.spin_memoria = QSpinBox()
        self.spin_memoria.setRange(0, 10)
        valor_mem = self.config.get("IA", "memory_top_k")
        self.spin_memoria.setValue(2 if valor_mem is None else int(valor_mem))
        tarjeta_mem.agregar_fila(
            "Recuerdos por consulta",
            "Cuántos fragmentos del pasado se le inyectan a la IA en cada pregunta.",
            self.spin_memoria,
        )
        layout.addWidget(tarjeta_mem)

        layout.addStretch()
        return tab

    def _refrescar_personalidad(self, *_):
        """
        Pone al día la línea de debajo del desplegable y enseña o esconde
        la caja de texto.

        La caja solo tiene sentido con "Personalizada" seleccionada. Si se
        quedara siempre visible, un texto viejo ahí dentro parecería estar
        en vigor cuando en realidad no se está usando.
        """
        personalidad = kalix_personalidades.obtener(self.combo_personalidad.currentData())
        self.lbl_personalidad.setText(personalidad.resumen)

        es_personalizada = personalidad.id == kalix_personalidades.ID_PERSONALIZADA
        self.contenedor_personalidad.setVisible(es_personalizada)
        self.aviso_personalidad.setVisible(es_personalizada)

    def _en_segundo_plano(self, funcion, al_terminar):
        """El trabajador consulta; la señal devuelve todos los cambios a Qt."""
        def ejecutar():
            try:
                resultado, error = funcion(), None
            except Exception as exc:
                resultado, error = None, str(exc)
            try:
                self.operacion_finalizada.emit(al_terminar, resultado, error)
            except RuntimeError:
                pass  # El diálogo fue destruido durante la consulta.
        hilo = threading.Thread(target=ejecutar, daemon=True)
        hilo.start()
        return hilo

    def _finalizar_operacion(self, al_terminar, resultado, error):
        if not getattr(self, "_panel_cerrado", False):
            al_terminar(resultado, error)

    def _cerrar_consultas(self, resultado):
        self._panel_cerrado = True

    def _verificar_clis_locales(self):
        """Comprueba en segundo plano si gemini y agy están disponibles."""
        def consultar():
            from cli_brain import verificar_disponibilidad
            return verificar_disponibilidad()
        return self._en_segundo_plano(consultar, self._mostrar_estado_clis)

    def _mostrar_estado_clis(self, estado, error):
        if error:
            QMessageBox.critical(self, "CLIs de IA", f"No pude comprobar los CLIs:\n{error}")
            return
        a = estado.get("agy_cli", {})
        msg = (
            f"Antigravity CLI (agy): {'Disponible' if a.get('disponible') else 'No encontrado'}\n"
            f"  {a.get('ruta') or 'No detectado en el PATH'}\n\n"
            f"Modo chat rápido: {self.input_agy_fast_model.text().strip() or 'gemini-4-hydrogen-low'} (plan / low)\n"
            f"Modo agente: {self.input_agy_model.text().strip() or 'Automático'} (auto / {self.combo_effort_agy.currentData() or 'medium'})"
        )
        QMessageBox.information(self, "Estado de Antigravity CLI", msg)

    def _detectar_modelos_ollama(self):
        """Consulta al servidor de Ollama qué modelos hay descargados."""
        url = self.input_ollama.text().strip() or os.getenv("OLLAMA_URL", "http://localhost:11434")
        def consultar():
            from llm_router import LLMRouter
            router = LLMRouter.__new__(LLMRouter)
            router.ollama_url = url
            return router.listar_modelos_ollama()
        return self._en_segundo_plano(consultar, self._mostrar_modelos_ollama)

    def _mostrar_modelos_ollama(self, modelos, error):
        if error:
            QMessageBox.critical(self, "Error", f"No pude consultar a Ollama:\n{error}")
            return
        try:
            if not modelos:
                QMessageBox.warning(
                    self, "Ollama",
                    "No detecté modelos. Verifica que Ollama esté corriendo:\n\n    ollama serve"
                )
                return
            actual = self.combo_modelo_ollama.currentText()
            self.combo_modelo_ollama.clear()
            self.combo_modelo_ollama.addItems(modelos)
            if actual in modelos:
                self.combo_modelo_ollama.setCurrentText(actual)
            QMessageBox.information(self, "Ollama", f"Modelos detectados:\n\n• " + "\n• ".join(modelos))
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No pude consultar a Ollama:\n{e}")

    # =======================================================
    # 🎙️ PESTAÑA 3: VOZ
    # =======================================================
    def _build_voz_tab(self):
        tab, layout = self._pagina()

        # ---------- salida ----------
        tarjeta = TarjetaAjustes("Cómo suena KALIX")
        self.check_voz = QCheckBox("Responder también en voz alta")
        self.check_voz.setChecked(bool(self.config.get("System", "voice_enabled")))
        tarjeta.agregar_bloque(self.check_voz)

        voz_widget = QWidget()
        fondo_transparente(voz_widget)
        voz_caja = QHBoxLayout(voz_widget)
        voz_caja.setContentsMargins(0, 0, 0, 0)
        voz_caja.setSpacing(7)
        self.combo_voz = QComboBox()
        self.combo_voz.addItems(VoiceEngine.VOCES_ES)
        voz_actual = self.config.get("Voice", "tts_voice") or "es-MX-DaliaNeural"
        if self.combo_voz.findText(voz_actual) < 0:
            self.combo_voz.addItem(voz_actual)
        self.combo_voz.setCurrentText(voz_actual)
        self.btn_cargar_voces = QPushButton("Buscar")
        self.btn_cargar_voces.setFixedWidth(66)
        self.btn_cargar_voces.setToolTip("Traer el catálogo completo de voces de Microsoft")
        self.btn_cargar_voces.clicked.connect(self._cargar_voces_en_vivo)
        voz_caja.addWidget(self.combo_voz, 1)
        voz_caja.addWidget(self.btn_cargar_voces)
        tarjeta.agregar_fila("Voz", "Daniela funciona sin conexión.", voz_widget)

        rate_layout = QHBoxLayout()
        rate_layout.setContentsMargins(0, 0, 0, 0)
        rate_layout.setSpacing(10)
        self.rate_slider = QSlider(Qt.Orientation.Horizontal)
        self.rate_slider.setRange(-50, 50)
        rate_actual = int(self.config.get("Voice", "tts_rate") or 0)
        self.rate_slider.setValue(rate_actual)
        self.rate_label = QLabel(f"{rate_actual:+d}%")
        self.rate_label.setObjectName("ValorAjuste")
        self.rate_slider.valueChanged.connect(lambda v: self.rate_label.setText(f"{v:+d}%"))
        rate_layout.addWidget(self.rate_slider)
        rate_layout.addWidget(self.rate_label)
        tarjeta.agregar_fila("Velocidad", "Sobre la velocidad natural de la voz.", rate_layout)

        vol_layout = QHBoxLayout()
        vol_layout.setContentsMargins(0, 0, 0, 0)
        vol_layout.setSpacing(10)
        self.vol_slider = QSlider(Qt.Orientation.Horizontal)
        self.vol_slider.setRange(-50, 50)
        vol_actual = int(self.config.get("Voice", "tts_volume") or 0)
        self.vol_slider.setValue(vol_actual)
        self.vol_label = QLabel(f"{vol_actual:+d}%")
        self.vol_label.setObjectName("ValorAjuste")
        self.vol_slider.valueChanged.connect(lambda v: self.vol_label.setText(f"{v:+d}%"))
        vol_layout.addWidget(self.vol_slider)
        vol_layout.addWidget(self.vol_label)
        tarjeta.agregar_fila("Volumen", "Del habla, no del sistema.", vol_layout)

        self.btn_probar_voz = QPushButton("▶  Probar esta voz")
        self.btn_probar_voz.clicked.connect(self._probar_voz)
        tarjeta.agregar_bloque(self.btn_probar_voz)
        layout.addWidget(tarjeta)

        # ---------- entrada ----------
        tarjeta_mic = TarjetaAjustes("Por dónde te escucha")
        self.combo_microfono = QComboBox()
        self.combo_microfono.addItem("Predeterminado de Windows", -1)
        for indice, nombre in VoiceEngine.listar_microfonos():
            self.combo_microfono.addItem(f"[{indice}] {nombre}", indice)
        mic_actual = int(self.config.get("Voice", "mic_index", -1))
        posicion = self.combo_microfono.findData(mic_actual)
        if posicion >= 0:
            self.combo_microfono.setCurrentIndex(posicion)
        tarjeta_mic.agregar_fila("Micrófono", "Cambiarlo se aplica al instante, sin reiniciar.", self.combo_microfono)

        # Este número se puede escribir a mano, pero acertar a ojo no se puede:
        # depende del cuarto y del micrófono. El botón lo mide y lo propone.
        umbral_widget = QWidget()
        fondo_transparente(umbral_widget)
        umbral_caja = QVBoxLayout(umbral_widget)
        umbral_caja.setContentsMargins(0, 0, 0, 0)
        umbral_caja.setSpacing(6)
        self.spin_umbral = QSpinBox()
        self.spin_umbral.setRange(0, 4000)
        self.spin_umbral.setSingleStep(50)
        self.spin_umbral.setValue(int(self.config.get("Voice", "energy_threshold") or 0))
        self.spin_umbral.setSpecialValueText("Automático")
        self.btn_medir_ruido = QPushButton("Medir")
        self.btn_medir_ruido.setToolTip(
            "Escucha dos segundos tu habitación en silencio y propone el umbral"
        )
        self.btn_medir_ruido.clicked.connect(self._medir_ruido)

        # El hermano del anterior, y el que de verdad acierta: mide el eco
        # de los altavoces en vez del silencio de la sala. El silencio no
        # es lo que hay que superar; el eco sí.
        self.btn_medir_eco = QPushButton("Contra mi voz")
        self.btn_medir_eco.setToolTip(
            "KALIX habla unos segundos, se escucha por tu micrófono y calcula\n"
            "el umbral a partir de su propio eco. Es el que evita que se oiga\n"
            "a sí mismo. Necesita los altavoces encendidos."
        )
        self.btn_medir_eco.clicked.connect(self._medir_eco)

        umbral_botones = QHBoxLayout()
        umbral_botones.setContentsMargins(0, 0, 0, 0)
        umbral_botones.setSpacing(6)
        umbral_botones.addWidget(self.btn_medir_ruido, 1)
        umbral_botones.addWidget(self.btn_medir_eco, 2)
        umbral_caja.addWidget(self.spin_umbral)
        umbral_caja.addLayout(umbral_botones)
        tarjeta_mic.agregar_fila(
            "Umbral de escucha",
            "Qué tan fuerte tiene que ser un sonido para contar como voz. Súbelo si KALIX reacciona al ruido de fondo.",
            umbral_widget,
        )

        self.lbl_ruido = QLabel("")
        self.lbl_ruido.setObjectName("AyudaAjuste")
        self.lbl_ruido.setWordWrap(True)
        self.lbl_ruido.setVisible(False)  # solo aparece cuando hay algo que decir
        tarjeta_mic.agregar_bloque(self.lbl_ruido)

        self.input_wake_word = QLineEdit()
        self.input_wake_word.setText(self.config.get("Voice", "wake_word") or "kalix")
        tarjeta_mic.agregar_fila(
            "Nombre opcional",
            "Se recorta si lo dices al principio de una orden; no hace falta para interrumpir.",
            self.input_wake_word,
        )

        self.check_mic_reactivo = QCheckBox("Mover el orbe con el volumen real del micrófono")
        self.check_mic_reactivo.setChecked(bool(self.config.get("Voice", "mic_reactivo")))
        self.check_mic_reactivo.setToolTip(
            "Abre una segunda escucha del micrófono, solo para dibujar. Si tu placa de\n"
            "sonido no deja abrirlo dos veces, apágalo: el orbe vuelve a su animación\n"
            "de siempre. Los comandos de voz no dependen de esto."
        )
        tarjeta_mic.agregar_bloque(self.check_mic_reactivo)
        layout.addWidget(tarjeta_mic)

        # ---------- reconocimiento (FASE 8.4) ----------
        tarjeta_stt = TarjetaAjustes("Cómo convierte tu voz en texto")
        self.combo_motor_stt = QComboBox()
        self.combo_motor_stt.addItem("Whisper (en este equipo)", "whisper")
        self.combo_motor_stt.addItem("Google (rápido + respaldo Whisper)", "google")
        motor_actual = (self.config.get("Voice", "motor_stt") or "whisper").lower()
        posicion = self.combo_motor_stt.findData(motor_actual)
        self.combo_motor_stt.setCurrentIndex(posicion if posicion >= 0 else 0)
        tarjeta_stt.agregar_fila(
            "Motor",
            "Whisper funciona 100% en tu equipo. Google es mucho más rápido (~0,6 s) y cae automáticamente a Whisper local si no hay internet.",
            self.combo_motor_stt,
        )

        self.combo_whisper_modelo = QComboBox()
        self.combo_whisper_modelo.addItems([
            "tiny", "base", "small", "medium", "large-v3-turbo", "large-v3",
        ])
        self.combo_whisper_modelo.setCurrentText(
            self.config.get("Voice", "whisper_modelo") or "small")
        self.fila_whisper_modelo = tarjeta_stt.agregar_fila(
            "Modelo",
            "Cuanto más grande, mejor entiende y más tarda. small es el equilibrio ligero (~500 MB); large-v3-turbo (~1,6 GB) da casi la precisión de large-v3 con mucha menor latencia. Se descarga solo la primera vez que se usa, no al guardar.",
            self.combo_whisper_modelo,
        )

        self.combo_whisper_computo = QComboBox()
        self.combo_whisper_computo.addItem("int8 (CPU)", "int8")
        self.combo_whisper_computo.addItem("float16 (GPU)", "float16")
        computo_actual = self.config.get("Voice", "whisper_computo") or "int8"
        posicion = self.combo_whisper_computo.findData(computo_actual)
        self.combo_whisper_computo.setCurrentIndex(posicion if posicion >= 0 else 0)
        self.fila_whisper_computo = tarjeta_stt.agregar_fila(
            "Precisión",
            "int8 es lo que corresponde sin tarjeta gráfica. float16 solo tiene sentido con GPU.",
            self.combo_whisper_computo,
        )
        layout.addWidget(tarjeta_stt)

        # ---------- conversación abierta ----------
        tarjeta_conversacion = TarjetaAjustes("Interrumpir a KALIX")
        ayuda_conversacion = QLabel(
            "Mientras KALIX habla, haz una pregunta o dale una orden con voz normal. "
            "Cancelará lo anterior y atenderá tu nueva petición. No necesitas decir su nombre. "
            "Para detenerlo sin pedir otra cosa, di «para».")
        ayuda_conversacion.setWordWrap(True)
        tarjeta_conversacion.agregar_bloque(ayuda_conversacion)
        layout.addWidget(tarjeta_conversacion)

        layout.addStretch()
        return tab

    def _medir_ruido(self):
        """
        Mide el ruido de fondo sin congelar el panel.

        La medición bloquea los dos segundos que dura, así que va en un hilo;
        el resultado vuelve por una señal porque los widgets de Qt solo se
        tocan desde el hilo de la interfaz.
        """
        self.btn_medir_ruido.setEnabled(False)
        self.lbl_ruido.setVisible(True)
        self.lbl_ruido.setText("Escuchando la habitación… quédate en silencio dos segundos.")

        indice = self.combo_microfono.currentData()

        def medir():
            try:
                nivel, error = VoiceEngine.medir_ruido_ambiente(indice), ""
            except Exception as e:
                nivel, error = -1.0, str(e)
            if getattr(self, "_panel_cerrado", False):
                return
            try:
                self.ruido_medido.emit(nivel, error)
            except RuntimeError:
                pass

        threading.Thread(target=medir, daemon=True).start()

    def _medir_eco(self):
        """
        Calibra contra el eco de los propios altavoces.

        Es la medición que de verdad decide si KALIX se va a oír a sí
        mismo: el silencio de la sala no es lo que hay que superar, lo es
        su propia voz volviendo por el micrófono.

        Se usa el motor de voz VIVO -no uno nuevo- porque hace falta que
        hable de verdad, con la voz, la velocidad y el volumen que tiene
        configurados ahora mismo. Un motor recién hecho hablaría con otros
        ajustes y mediría otro eco.
        """
        motor = self._motor_de_voz_vivo()
        if motor is None:
            self.lbl_ruido.setVisible(True)
            self.lbl_ruido.setText(
                "Para esto necesito el motor de voz en marcha. Abre el Panel "
                "de Control con KALIX ya arrancado y vuelve a intentarlo.")
            return

        self.btn_medir_eco.setEnabled(False)
        self.btn_medir_ruido.setEnabled(False)
        self.lbl_ruido.setVisible(True)
        self.lbl_ruido.setText(
            "Voy a hablar unos segundos y a escucharme. Sube los altavoces "
            "a como los tengas siempre y quédate en silencio…")

        def medir():
            try:
                resultado = motor.calibrar_contra_mi_voz()
                eco, propuesto, error = resultado["eco"], float(resultado["propuesto"]), ""
            except Exception as e:
                eco, propuesto, error = -1.0, -1.0, str(e)
            if getattr(self, "_panel_cerrado", False):
                return
            try:
                self.eco_medido.emit(eco, propuesto, error)
            except RuntimeError:
                pass

        threading.Thread(target=medir, daemon=True).start()

    def _motor_de_voz_vivo(self):
        """
        El VoiceEngine que KALIX está usando, si esta ventana lo alcanza.

        Mismo camino que usa la prueba de voz de más abajo: el motor vive
        en el hilo neural, colgado de la ventana principal.
        """
        neural = getattr(getattr(self, "main_window", None), "neural", None)
        return getattr(neural, "voice", None) if neural is not None else None

    def _mostrar_eco(self, eco, propuesto, error):
        """El resultado de la calibración contra su propia voz."""
        if getattr(self, "_panel_cerrado", False):
            return
        self.btn_medir_eco.setEnabled(True)
        self.btn_medir_ruido.setEnabled(True)

        if error:
            self.lbl_ruido.setText(
                f"No pude medirme: {error}\n"
                f"Comprueba que los altavoces están encendidos y que la "
                f"respuesta por voz está activada.")
            return

        self.spin_umbral.setValue(int(propuesto))
        puerta = int(propuesto * VoiceEngine.UMBRAL_MULTIPLICADOR_HABLANDO)
        self.lbl_ruido.setText(
            f"Mi eco por tu micrófono mide {int(eco)}. Te dejo puesto "
            f"{int(propuesto)}: mientras hablo, un sonido tiene que pasar de "
            f"{puerta} para que le haga caso, así que mi propia voz se queda "
            f"fuera y la tuya no.\n"
            f"Si cambias de altavoces, de sitio o de volumen, vuelve a "
            f"pulsarlo.")

    def _mostrar_ruido(self, medido, error):
        """Vuelca la medición en el panel, ya de vuelta en el hilo de la GUI."""
        if getattr(self, "_panel_cerrado", False):
            return
        self.btn_medir_ruido.setEnabled(True)

        if error:
            self.lbl_ruido.setText(
                f"No pude medir: {error}\n"
                f"Comprueba que el micrófono elegido arriba sigue conectado."
            )
            return

        # Lo medido es el nivel del ruido, es decir, justo el punto en el que
        # empieza a dispararse. Se deja un margen por encima para que haga
        # falta una voz y no un ventilador.
        sugerido = max(int(medido * 1.2), VoiceEngine.UMBRAL_SOSPECHOSO)
        self.spin_umbral.setValue(sugerido)

        if medido < VoiceEngine.UMBRAL_SOSPECHOSO:
            self.lbl_ruido.setText(
                f"Tu habitación mide {int(medido)}, que es bajo: con ese número KALIX "
                f"se dispara con el ruido de fondo. Te dejo puesto {sugerido}. "
                f"Si aun así se activa sola, súbelo; si te ignora, bájalo."
            )
        else:
            self.lbl_ruido.setText(
                f"Tu habitación mide {int(medido)}. Te dejo puesto {sugerido}, un poco "
                f"por encima para que haga falta una voz. Ojo: ahora es un valor fijo, "
                f"así que si cambias de cuarto o de micrófono, vuelve a medir."
            )

    def _cargar_voces_en_vivo(self):
        """Reemplaza el catálogo de voces por el listado real de Microsoft."""
        self.btn_cargar_voces.setEnabled(False)
        return self._en_segundo_plano(VoiceEngine.listar_voces, self._mostrar_voces)

    def _mostrar_voces(self, voces, error):
        self.btn_cargar_voces.setEnabled(True)
        if error:
            QMessageBox.warning(self, "Voces", f"No pude consultar el catálogo en línea:\n{error}")
            return
        try:
            actual = self.combo_voz.currentText()
            self.combo_voz.clear()
            self.combo_voz.addItems(list(dict.fromkeys([DANIELA, *voces])))
            if self.combo_voz.findText(actual) >= 0:
                self.combo_voz.setCurrentText(actual)
            QMessageBox.information(self, "Voces", f"Encontré {len(voces)} voces en español.")
        except Exception as e:
            QMessageBox.warning(self, "Voces", f"No pude consultar el catálogo en línea:\n{e}")

    def _probar_voz(self):
        """
        Reproduce una frase con los ajustes SIN guardar todavía, para que el
        usuario escuche antes de decidir. Se hace en un hilo aparte porque
        speak_blocking() bloquea hasta que termina el audio.
        """
        try:
            motor = getattr(getattr(self.main_window, "neural", None), "voice", None)
            if motor is None:
                QMessageBox.information(self, "Voz", "El motor de voz todavía no está listo.")
                return

            voz, rate, volume = self.combo_voz.currentText(), self.rate_slider.value(), self.vol_slider.value()
            self._en_segundo_plano(
                lambda: motor.probar_voz("Hola Arquitecto. Así es como sueno con estos ajustes.", voz, rate, volume),
                lambda resultado, error: QMessageBox.warning(self, "Voz", f"No pude reproducir la prueba:\n{error}") if error else None)
        except Exception as e:
            QMessageBox.warning(self, "Voz", f"No pude reproducir la prueba:\n{e}")

    # =======================================================
    # ⚙️ PESTAÑA 4: SISTEMA
    # =======================================================
    def _build_sistema_tab(self):
        tab, layout = self._pagina()

        tarjeta = TarjetaAjustes("Seguridad")
        self.combo_seguridad = QComboBox()
        self.combo_seguridad.addItems(["bajo", "normal", "estricto"])
        self.combo_seguridad.setCurrentText(self.config.get("System", "security_level") or "normal")
        tarjeta.agregar_fila(
            "Nivel de seguridad",
            "bajo: casi todo sin preguntar · normal: confirma lo destructivo · estricto: además bloquea terminal y auto-edición.",
            self.combo_seguridad,
        )

        self.check_confirmar = QCheckBox("Confirmar antes de apagar, borrar o ejecutar comandos peligrosos")
        self.check_confirmar.setChecked(bool(self.config.get("Automation", "confirm_destructive")))
        tarjeta.agregar_bloque(self.check_confirmar)

        self.spin_confirm_timeout = QSpinBox()
        self.spin_confirm_timeout.setRange(10, 300)
        self.spin_confirm_timeout.setSuffix(" s")
        self.spin_confirm_timeout.setValue(int(self.config.get("Automation", "confirm_timeout") or 60))
        tarjeta.agregar_fila(
            "Validez de una confirmación",
            "Pasado ese tiempo, la acción pendiente se descarta sola.",
            self.spin_confirm_timeout,
        )
        layout.addWidget(tarjeta)

        tarjeta_auto = TarjetaAjustes("Topes de automatización")
        self.spin_autopilot = QSpinBox()
        self.spin_autopilot.setRange(1, 10000)
        self.spin_autopilot.setValue(int(self.config.get("Automation", "autopilot_max_loops") or 100))
        tarjeta_auto.agregar_fila(
            "Ciclos del piloto automático",
            "Tope de repeticiones cuando no le das un número.",
            self.spin_autopilot,
        )

        self.spin_script_timeout = QSpinBox()
        self.spin_script_timeout.setRange(5, 300)
        self.spin_script_timeout.setSuffix(" s")
        self.spin_script_timeout.setValue(int(self.config.get("Automation", "script_timeout") or 15))
        tarjeta_auto.agregar_fila(
            "Tiempo máximo de un script",
            "Lo que puede correr un script generado por la IA antes de que KALIX lo mate.",
            self.spin_script_timeout,
        )
        layout.addWidget(tarjeta_auto)

        tarjeta_arranque = TarjetaAjustes("Arranque y atajos")
        self.input_kill = QLineEdit()
        self.input_kill.setText(self.config.get("Hotkeys", "kill_switch") or "ctrl+shift+q")
        tarjeta_arranque.agregar_fila(
            "Interruptor de emergencia",
            "Combinación que corta a KALIX en seco desde cualquier parte.",
            self.input_kill,
        )

        self.check_minimizado = QCheckBox("Arrancar minimizado en la bandeja del sistema")
        self.check_minimizado.setChecked(bool(self.config.get("System", "start_minimized")))
        tarjeta_arranque.agregar_bloque(self.check_minimizado)
        layout.addWidget(tarjeta_arranque)

        layout.addStretch()
        return tab

    def _build_servicios_tab(self):
        tab, layout = self._pagina()

        # ---------- carpetas ----------
        tarjeta_rutas = TarjetaAjustes("Carpetas")
        self.input_carpeta_descargas = QLineEdit()
        self.input_carpeta_descargas.setReadOnly(True)
        self._poner_ruta(self.input_carpeta_descargas, self.current_download_folder)
        tarjeta_rutas.agregar_fila(
            "Descargas",
            "Donde aterriza lo que KALIX baja por ti.",
            self._campo_con_boton(self.input_carpeta_descargas, "Elegir", self._choose_download_folder),
        )

        self.input_carpeta_capturas = QLineEdit()
        self.input_carpeta_capturas.setReadOnly(True)
        self._poner_ruta(self.input_carpeta_capturas, self.current_screenshot_folder)
        tarjeta_rutas.agregar_fila(
            "Capturas",
            "Donde guarda las capturas de pantalla.",
            self._campo_con_boton(self.input_carpeta_capturas, "Elegir", self._choose_screenshot_folder),
        )

        # La lee el DevAgent al construirse, pero no se podía cambiar: era
        # el reverso del fallo que ya se arregló una vez (se podía elegir y
        # no la leía nadie). Ahora las dos mitades existen.
        self.input_carpeta_scripts = QLineEdit()
        self.input_carpeta_scripts.setReadOnly(True)
        self._poner_ruta(self.input_carpeta_scripts, self.current_scripts_folder)
        tarjeta_rutas.agregar_fila(
            "Scripts",
            "Donde KALIX escribe y ejecuta el código que genera. Se aplica al reiniciar.",
            self._campo_con_boton(self.input_carpeta_scripts, "Elegir", self._choose_scripts_folder),
        )

        self.input_ciudad = QLineEdit()
        self.input_ciudad.setText(os.getenv("DEFAULT_CITY", ""))
        self.input_ciudad.setPlaceholderText("Vacío = detectar por IP")
        tarjeta_rutas.agregar_fila("Ciudad del clima", "Para cuando le preguntas por el tiempo.", self.input_ciudad)
        layout.addWidget(tarjeta_rutas)

        # ---------- google ----------
        tarjeta_google = TarjetaAjustes("Ecosistema Google")
        self.btn_creds = QPushButton("Importar credentials.json")
        self.btn_creds.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_creds.clicked.connect(self._import_google_credentials)
        tarjeta_google.agregar_fila(
            "Credenciales",
            "El archivo que descargas de Google Cloud Console.",
            self.btn_creds,
        )

        self.btn_conectar_google = QPushButton("Conectar cuenta")
        self.btn_conectar_google.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_conectar_google.clicked.connect(self._conectar_google)
        tarjeta_google.agregar_fila(
            "Cuenta",
            "Abre el navegador para autorizar (o reautorizar) el acceso.",
            self.btn_conectar_google,
        )

        self.lbl_estado_google = QLabel(self._texto_estado_google())
        self.lbl_estado_google.setObjectName("AyudaAjuste")
        self.lbl_estado_google.setWordWrap(True)
        tarjeta_google.agregar_bloque(self.lbl_estado_google)
        layout.addWidget(tarjeta_google)

        # ---------- iot ----------
        tarjeta_iot = TarjetaAjustes("Casa inteligente (IoT)")
        self.ifttt_input = QLineEdit()
        self.ifttt_input.setPlaceholderText("Clave de Webhook de IFTTT")
        self.ifttt_input.setEchoMode(QLineEdit.EchoMode.PasswordEchoOnEdit)
        secrets_path = data_path("iot_secrets.json")
        if os.path.exists(secrets_path):
            try:
                with open(secrets_path, "r", encoding="utf-8") as f:
                    self.ifttt_input.setText(json.load(f).get("ifttt_key", ""))
            except Exception:
                pass
        tarjeta_iot.agregar_fila(
            "Clave de IFTTT",
            "Con ella KALIX dispara los webhooks de tus dispositivos.",
            self.ifttt_input,
        )

        botones_iot = QWidget()
        fondo_transparente(botones_iot)
        caja_iot = QHBoxLayout(botones_iot)
        caja_iot.setContentsMargins(0, 0, 0, 0)
        caja_iot.setSpacing(7)
        self.btn_save_ifttt = QPushButton("Guardar clave")
        self.btn_save_ifttt.setObjectName("BotonAcento")
        self.btn_save_ifttt.clicked.connect(self._save_ifttt_key)
        self.btn_add_device = QPushButton("Dispositivos")
        self.btn_add_device.clicked.connect(self._open_iot_config)
        caja_iot.addWidget(self.btn_save_ifttt)
        caja_iot.addWidget(self.btn_add_device)
        tarjeta_iot.agregar_bloque(botones_iot)
        layout.addWidget(tarjeta_iot)

        layout.addStretch()
        return tab

    # Previsualización en vivo y vuelta atrás
    def _previa_en_vivo(self):
        """
        Los tres ajustes que se ven mientras se arrastran.

        Tienen que previsualizarse -si no, elegir la opacidad a ciegas no
        tiene sentido-, pero eso significa que tocan la ventana ANTES de
        guardar. Sin esta foto, «Cancelar» dejaba la ventana con los valores
        que se estaban probando: el botón decía una cosa y hacía otra.
        """
        return {
            "opacidad_ventana": float(self.config.get("GUI", "opacity") or 0.95),
            "tam_espectro": int(self.config.get("GUI", "espectro_tam") or 150),
            "opacidad_hud": float(self.config.get("Overlay", "opacity") or 0.95),
        }

    def _restaurar_previa_en_vivo(self):
        """Devuelve la ventana y el HUD a lo que había antes de abrir el panel."""
        antes = getattr(self, "_previa_inicial", None)
        if not antes:
            return

        try:
            self.main_window.setWindowOpacity(antes["opacidad_ventana"])
        except Exception:
            pass

        isla = getattr(self.main_window, "isla", None)
        if isla is not None:
            try:
                if hasattr(isla, "actualizar_opacidad"):
                    isla.actualizar_opacidad()
                else:
                    isla.setWindowOpacity(antes["opacidad_ventana"])
            except Exception:
                pass

        espectro = getattr(self.main_window, "espectro", None)
        if espectro is not None:
            try:
                espectro.set_tamano(antes["tam_espectro"])
            except Exception:
                pass

        overlay = getattr(self.main_window, "overlay", None)
        if overlay is not None:
            try:
                overlay.setWindowOpacity(antes["opacidad_hud"])
            except Exception:
                pass

    def reject(self):
        """«Cancelar» deshace también lo que se estaba previsualizando."""
        self._restaurar_previa_en_vivo()
        super().reject()

    def _on_opacity_changed(self, value):
        self.op_value_label.setText(f"{value}%")
        opacidad = value / 100.0
        self.main_window.setWindowOpacity(opacidad)
        isla = getattr(self.main_window, "isla", None)
        if isla is not None:
            try:
                if hasattr(isla, "actualizar_opacidad"):
                    isla.actualizar_opacidad()
                else:
                    isla.setWindowOpacity(opacidad)
            except Exception:
                pass

    def _on_tam_espectro_changed(self, value):
        """Previsualiza el tamaño del orbe en la ventana principal, en vivo."""
        self.tam_value_label.setText(f"{value} px")
        espectro = getattr(self.main_window, "espectro", None)
        if espectro is not None:
            try:
                espectro.set_tamano(value)
            except Exception:
                pass

    def _on_overlay_opacity_changed(self, value):
        """Previsualiza el cambio directamente sobre el HUD, si está en pantalla."""
        self.overlay_value_label.setText(f"{value}%")
        overlay = getattr(self.main_window, "overlay", None)
        if overlay is not None:
            overlay.setWindowOpacity(value / 100.0)

    def _choose_download_folder(self):
        carpeta = QFileDialog.getExistingDirectory(self, "Elegir Carpeta de Descargas", self.current_download_folder)
        if carpeta:
            self.current_download_folder = carpeta
            self._poner_ruta(self.input_carpeta_descargas, carpeta)

    def _choose_screenshot_folder(self):
        carpeta = QFileDialog.getExistingDirectory(self, "Elegir Carpeta de Capturas", self.current_screenshot_folder)
        if carpeta:
            self.current_screenshot_folder = carpeta
            self._poner_ruta(self.input_carpeta_capturas, carpeta)

    def _choose_scripts_folder(self):
        carpeta = QFileDialog.getExistingDirectory(self, "Elegir Carpeta de Scripts", self.current_scripts_folder)
        if carpeta:
            self.current_scripts_folder = carpeta
            self._poner_ruta(self.input_carpeta_scripts, carpeta)

    # Restablecer valores de fábrica
    def _preguntar_restablecer(self):
        """
        Ofrece restablecer solo la pestaña actual o el panel entero.

        Los cambios se vuelcan sobre los CONTROLES, no sobre el archivo:
        el usuario ve cómo quedaría y confirma con "Guardar y Aplicar" o se
        arrepiente con "Cancelar". Restablecer nunca escribe nada por sí solo.
        """
        nombre_pestana = self.SECCIONES[self.paginas.currentIndex()][1]

        dialogo = QMessageBox(self)
        dialogo.setWindowTitle("Restablecer valores")
        dialogo.setIcon(QMessageBox.Icon.Question)
        dialogo.setText("¿Qué quieres devolver a los valores de fábrica?")
        dialogo.setInformativeText(
            f"Puedes restablecer solo «{nombre_pestana}» o todas las pestañas.\n\n"
            "Tus claves de API, credenciales de Google y la clave de IFTTT "
            "NO se tocan: esas hay que volver a pedirlas y no quiero que las "
            "pierdas por un clic.\n\n"
            "Nada se guarda hasta que pulses «Guardar y Aplicar»."
        )

        btn_pestana = dialogo.addButton(f"Solo {nombre_pestana}", QMessageBox.ButtonRole.AcceptRole)
        btn_todo = dialogo.addButton("Todas las pestañas", QMessageBox.ButtonRole.DestructiveRole)
        dialogo.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
        dialogo.setDefaultButton(btn_pestana)
        dialogo.exec()

        pulsado = dialogo.clickedButton()
        if pulsado is btn_pestana:
            self._restablecer_pestana(self.paginas.currentIndex())
            self._avisar_restablecido(f"«{nombre_pestana}» restablecida")
        elif pulsado is btn_todo:
            for indice in range(self.paginas.count()):
                self._restablecer_pestana(indice)
            self._avisar_restablecido("Todos los ajustes restablecidos")

    def _avisar_restablecido(self, mensaje):
        QMessageBox.information(
            self, "Restablecer valores",
            f"{mensaje}.\n\nRevisa cómo queda y pulsa «Guardar y Aplicar» para confirmarlo, "
            "o «Cancelar» para dejar todo como estaba."
        )

    def _restablecer_pestana(self, indice):
        """Vuelca los valores de fábrica sobre los controles de una pestaña."""
        acciones = {
            0: self._restablecer_apariencia,
            1: self._restablecer_ia,
            2: self._restablecer_voz,
            3: self._restablecer_sistema,
            4: self._restablecer_rutas,
        }
        accion = acciones.get(indice)
        if accion:
            accion()

    def _restablecer_apariencia(self):
        gui = self.config.defaults("GUI")
        overlay = self.config.defaults("Overlay")
        mascota = self.config.defaults("Mascota")
        self.check_mascota.setChecked(mascota["visible"])
        self.check_mascota_animada.setChecked(mascota["animada"])
        self.spin_mascota.setValue(mascota["tamano"])

        self.combo_tema.setCurrentText(gui["theme"])
        self.op_slider.setValue(int(gui["opacity"] * 100))
        self.alpha_slider.setValue(int(gui["panel_alpha"] * 100))
        self.overlay_slider.setValue(int(overlay["opacity"] * 100))
        self.check_hud_inicio.setChecked(overlay["show_on_startup"])
        self.check_hud_encima.setChecked(overlay["always_on_top"])
        self.check_tinte.setChecked(gui["tinte_estado"])

        indice = self.combo_paleta.findData(gui["paleta"])
        if indice >= 0:
            self.combo_paleta.setCurrentIndex(indice)
        indice = self.combo_espectro.findData(gui["espectro_forma"])
        if indice >= 0:
            self.combo_espectro.setCurrentIndex(indice)
        indice = self.combo_texto.findData(gui["texto_anim"])
        if indice >= 0:
            self.combo_texto.setCurrentIndex(indice)
        indice = self.combo_movimiento.findData(gui["movimiento"])
        if indice >= 0:
            self.combo_movimiento.setCurrentIndex(indice)
        indice = self.combo_densidad.findData(gui["densidad"])
        if indice >= 0:
            self.combo_densidad.setCurrentIndex(indice)
        self.tam_slider.setValue(int(gui["espectro_tam"]))
        self._refrescar_previa()

    def _restablecer_ia(self):
        ia = self.config.defaults("IA")

        posicion = self.combo_proveedor.findData(ia["provider"])
        if posicion >= 0:
            self.combo_proveedor.setCurrentIndex(posicion)

        self.check_historial.setChecked(ia["save_history"])
        self.spin_memoria.setValue(ia["memory_top_k"])

        posicion = self.combo_personalidad.findData(ia["personalidad"])
        if posicion >= 0:
            self.combo_personalidad.setCurrentIndex(posicion)
        # El texto personalizado NO se borra, por la misma razón que no
        # se borran las claves de API: restablecer el tono es un clic,
        # y volver a escribir el prompt que costó una tarde no lo es.
        self._refrescar_personalidad()

        # Los modelos vuelven al recomendado; las CLAVES se conservan a
        # propósito (recuperarlas implica entrar a cada portal y regenerarlas).
        self.input_agy_fast_model.setText(ia.get("agy_fast_model") or "gemini-4-hydrogen-low")
        self.input_agy_model.setText(ia.get("agy_model") or "")
        idx_eff = self.combo_effort_agy.findData(ia.get("agy_effort") or "medium")
        if idx_eff >= 0:
            self.combo_effort_agy.setCurrentIndex(idx_eff)
        self.input_workspace_agente.setText(self.config.defaults("Paths").get("agent_workspace") or "")
        if hasattr(self, "check_respaldo"):
            self.check_respaldo.setChecked(bool(ia.get("auto_fallback", False)))

        self.combo_modelo_ollama.setCurrentText("phi3:latest")
        self.input_ollama.setText("http://localhost:11434")

    def _restablecer_voz(self):
        voz = self.config.defaults("Voice")

        self.check_voz.setChecked(self.config.defaults("System", "voice_enabled"))
        if self.combo_voz.findText(voz["tts_voice"]) < 0:
            self.combo_voz.addItem(voz["tts_voice"])
        self.combo_voz.setCurrentText(voz["tts_voice"])
        self.rate_slider.setValue(voz["tts_rate"])
        self.vol_slider.setValue(voz["tts_volume"])
        self.spin_umbral.setValue(voz["energy_threshold"])
        self.input_wake_word.setText(voz["wake_word"])
        self.check_mic_reactivo.setChecked(voz["mic_reactivo"])

        posicion = self.combo_microfono.findData(voz["mic_index"])
        if posicion >= 0:
            self.combo_microfono.setCurrentIndex(posicion)

        # La medida anterior deja de valer en cuanto se restablece el umbral.
        self.lbl_ruido.setVisible(False)

        posicion = self.combo_motor_stt.findData(voz["motor_stt"])
        if posicion >= 0:
            self.combo_motor_stt.setCurrentIndex(posicion)
        self.combo_whisper_modelo.setCurrentText(voz["whisper_modelo"])
        posicion = self.combo_whisper_computo.findData(voz["whisper_computo"])
        if posicion >= 0:
            self.combo_whisper_computo.setCurrentIndex(posicion)

    def _restablecer_sistema(self):
        sistema = self.config.defaults("System")
        automatizacion = self.config.defaults("Automation")

        self.combo_seguridad.setCurrentText(sistema["security_level"])
        self.check_minimizado.setChecked(sistema["start_minimized"])
        self.check_confirmar.setChecked(automatizacion["confirm_destructive"])
        self.spin_confirm_timeout.setValue(automatizacion["confirm_timeout"])
        self.spin_autopilot.setValue(automatizacion["autopilot_max_loops"])
        self.spin_script_timeout.setValue(automatizacion["script_timeout"])
        self.input_kill.setText(self.config.defaults("Hotkeys", "kill_switch"))

    def _restablecer_rutas(self):
        rutas = self.config.defaults("Paths")

        self.current_download_folder = self._default_download_folder
        self._poner_ruta(self.input_carpeta_descargas, self._default_download_folder)

        self.current_screenshot_folder = rutas["screenshot_folder"]
        self._poner_ruta(self.input_carpeta_capturas, rutas["screenshot_folder"])

        self.current_scripts_folder = rutas["scripts_folder"]
        self._poner_ruta(self.input_carpeta_scripts, rutas["scripts_folder"])

        self.input_ciudad.clear()
        # La clave de IFTTT y las credenciales de Google se dejan intactas.

    # =======================================================
    # 💾 GUARDADO
    # =======================================================
    def _save_settings(self):
        # --- 1. Preferencias lógicas (JSON) en UNA sola escritura ---
        carpeta_descargas = (
            "" if self.current_download_folder == self._default_download_folder
            else self.current_download_folder
        )

        guardado = self.config.set_many({
            "GUI": {
                "theme": self.combo_tema.currentText(),
                "opacity": self.op_slider.value() / 100.0,
                "panel_alpha": self.alpha_slider.value() / 100.0,
                "paleta": self.combo_paleta.currentData(),
                "espectro_forma": self.combo_espectro.currentData(),
                "espectro_tam": self.tam_slider.value(),
                "texto_anim": self.combo_texto.currentData(),
                "movimiento": self.combo_movimiento.currentData(),
                "densidad": self.combo_densidad.currentData(),
                "tinte_estado": self.check_tinte.isChecked(),
            },
            "Overlay": {
                "opacity": self.overlay_slider.value() / 100.0,
                "show_on_startup": self.check_hud_inicio.isChecked(),
                "always_on_top": self.check_hud_encima.isChecked(),
            },
            "Mascota": {
                "visible": self.check_mascota.isChecked(),
                "animada": self.check_mascota_animada.isChecked(),
                "tamano": self.spin_mascota.value(),
            },
            "System": {
                "voice_enabled": self.check_voz.isChecked(),
                "security_level": self.combo_seguridad.currentText(),
                "start_minimized": self.check_minimizado.isChecked(),
            },
            "Voice": {
                "tts_voice": self.combo_voz.currentText(),
                "tts_rate": self.rate_slider.value(),
                "tts_volume": self.vol_slider.value(),
                "mic_index": self.combo_microfono.currentData(),
                "energy_threshold": self.spin_umbral.value(),
                "wake_word": self.input_wake_word.text().strip() or "kalix",
                "mic_reactivo": self.check_mic_reactivo.isChecked(),
                # Reconocimiento en caliente en conversación abierta.
                "motor_stt": self.combo_motor_stt.currentData(),
                "whisper_modelo": self.combo_whisper_modelo.currentText(),
                "whisper_computo": self.combo_whisper_computo.currentData(),
            },
            "IA": {
                "provider": self.combo_proveedor.currentData() or "agy_cli",
                "agy_fast_model": (
                    self.input_agy_fast_model.text().strip() or "gemini-4-hydrogen-low"
                    if hasattr(self, "input_agy_fast_model")
                    else self.config.get("IA", "agy_fast_model") or "gemini-4-hydrogen-low"
                ),
                "agy_effort": (self.combo_effort_agy.currentData()
                               if hasattr(self, "combo_effort_agy") else self.config.get("IA", "agy_effort") or "medium"),
                "agy_model": (self.input_agy_model.text().strip()
                              if hasattr(self, "input_agy_model") else self.config.get("IA", "agy_model") or ""),
                "auto_fallback": (self.check_respaldo.isChecked()
                                  if hasattr(self, "check_respaldo") else bool(self.config.get("IA", "auto_fallback", False))),
                "save_history": self.check_historial.isChecked(),
                "memory_top_k": self.spin_memoria.value(),
                # Se aplica en caliente desde _aplicar_en_caliente(); el texto se conserva
                # aunque se elija otra personalidad para no perderlo.
                "personalidad": self.combo_personalidad.currentData(),
                "personalidad_texto": self.texto_personalidad.toPlainText().strip(),
            },
            "Automation": {
                "confirm_destructive": self.check_confirmar.isChecked(),
                "confirm_timeout": self.spin_confirm_timeout.value(),
                "autopilot_max_loops": self.spin_autopilot.value(),
                "script_timeout": self.spin_script_timeout.value(),
            },
            "Hotkeys": {
                "kill_switch": self.input_kill.text().strip(),
            },
            "Paths": {
                "download_folder": carpeta_descargas,
                "screenshot_folder": self.current_screenshot_folder,
                "scripts_folder": self.current_scripts_folder,
                "agent_workspace": (self.input_workspace_agente.text().strip()
                                    if hasattr(self, "input_workspace_agente")
                                    else self.config.get("Paths", "agent_workspace") or ""),
            },
        })
        if guardado is False:
            QMessageBox.warning(
                self, "Preferencias no guardadas",
                "No pude guardar los cambios en el archivo de configuración. "
                "La configuración activa conserva los ajustes anteriores. "
                "Intenta guardarlos nuevamente.")
            return

        # --- 2. Aplicar los ajustes persistidos antes de guardar las claves ---
        # Un fallo independiente del .env no debe dejar seguridad/privacidad
        # activas con los valores anteriores al JSON que acabamos de guardar.
        try:
            aplicados = self._aplicar_en_caliente()
        except RuntimeError as e:
            QMessageBox.warning(self, "Preferencias guardadas", f"{e}\nReinicia KALIX antes de continuar.")
            return

        # --- 3. Claves secretas al .env ---
        env_path = data_path(".env")
        try:
            if not os.path.exists(env_path):
                with open(env_path, "a", encoding="utf-8"):
                    pass
        except OSError as e:
            QMessageBox.warning(
                self, "Claves no guardadas",
                f"Las preferencias se guardaron. {aplicados}\n\n"
                f"No pude crear el archivo de claves: {e}\n"
                "Intenta guardarlas nuevamente.")
            return

        proveedor = self.combo_proveedor.currentData() or "agy_cli"
        modelo_agy = (
            self.input_agy_fast_model.text().strip() or "gemini-4-hydrogen-low"
            if hasattr(self, "input_agy_fast_model") else "gemini-4-hydrogen-low"
        )
        modelo_principal = (
            self.combo_modelo_ollama.currentText() if proveedor == "ollama"
            else modelo_agy
        )

        fallos_claves = []
        for clave, valor in [
            ("OLLAMA_URL", self.input_ollama.text().strip()),
            ("OLLAMA_MODEL", self.combo_modelo_ollama.currentText().strip()),
            ("DEFAULT_PROVIDER", proveedor),
            ("DEFAULT_MODEL", modelo_principal.strip()),
            ("DEFAULT_CITY", self.input_ciudad.text().strip()),
        ]:
            try:
                set_key(env_path, clave, valor)
                # También en memoria: si no, al reabrir el panel sin reiniciar
                # se seguirían mostrando las claves viejas del arranque.
                os.environ[clave] = valor
            except Exception as e:
                fallos_claves.append(clave)
                print(f"[SETTINGS] ⚠️ No pude guardar {clave}: {e}")

        if fallos_claves:
            QMessageBox.warning(
                self, "Claves no guardadas",
                f"Las preferencias se guardaron. {aplicados}\n\n"
                "No pude guardar estas claves: " + ", ".join(fallos_claves)
                + ". Intenta guardarlas nuevamente.")
            return

        # --- 4. ¿Queda algo que solo entra en vigor al arrancar? ---
        estado_nuevo = self._snapshot_reinicio()
        estado_nuevo["provider"] = proveedor
        claves_agy = {"agy_fast_model", "agy_model", "agy_effort", "agent_workspace"}
        aplicado_agy = bool(getattr(self, "_agy_aplicado_en_caliente", False))
        pendientes = [
            clave for clave, valor in estado_nuevo.items()
            if self._estado_inicial_reinicio.get(clave) != valor
            and not (aplicado_agy and clave in claves_agy)
        ]

        if not pendientes:
            self._estado_inicial_reinicio = estado_nuevo
            self.accept()
            isla = getattr(self.main_window, "isla", None)
            if isla is not None:
                isla.notify("Ajustes guardados")
            return

        self._ofrecer_reinicio(aplicados)

    def _ofrecer_reinicio(self, aplicados):
        """
        El cerebro de KALIX (LLMRouter) lee las claves y el proveedor una sola
        vez, al arrancar. Cuando eso cambia hay que relanzar el proceso, y ese
        relanzamiento lo hace KALIX solo: nada de volver a la terminal.
        """
        dialogo = QMessageBox(self)
        dialogo.setWindowTitle("KALIX - Configuración")
        dialogo.setIcon(QMessageBox.Icon.Question)
        dialogo.setText("Preferencias guardadas.")
        dialogo.setInformativeText(
            f"{aplicados}\n\n"
            "El proveedor de IA y las claves de API solo se leen al arrancar, "
            "así que hay que reiniciar el núcleo para que entren en vigor.\n\n"
            "¿Reinicio KALIX ahora?"
        )
        btn_reiniciar = dialogo.addButton("🔄 Reiniciar ahora", QMessageBox.ButtonRole.AcceptRole)
        dialogo.addButton("Más tarde", QMessageBox.ButtonRole.RejectRole)
        dialogo.setDefaultButton(btn_reiniciar)
        dialogo.exec()

        if dialogo.clickedButton() is not btn_reiniciar:
            self.accept()
            return

        padre = getattr(self, "main_window", None)
        if not isinstance(padre, QWidget):
            padre = None
        self.accept()  # cerramos el panel antes de bajar el telón
        reiniciar = getattr(self.main_window, "reiniciar_kalix", None)
        if reiniciar is None:
            QMessageBox.warning(
                padre, "KALIX", "Esta versión de la ventana principal no sabe reiniciarse sola."
            )
            return

        if reiniciar() is False:
            QMessageBox.critical(
                padre, "KALIX - Reinicio fallido",
                "No pude relanzar KALIX. Todo quedó guardado: ciérralo y ábrelo a mano "
                "para que los cambios entren en vigor."
            )

    def _aplicar_en_caliente(self):
        """
        Empuja los ajustes que sí pueden cambiar sin reiniciar: voz, carpeta
        de descargas y opacidad del HUD. Devuelve un resumen para el usuario.
        """
        aplicados = []
        neural = getattr(self.main_window, "neural", None)

        # El núcleo conserva su instancia, que comparten otros motores.
        # Recargarla publica el conjunto guardado antes de atender otra orden.
        if neural is not None and hasattr(neural, "config"):
            try:
                neural.config.load_config()
                if hasattr(neural, "terminal"):
                    neural.terminal.actualizar_nivel_seguridad(
                        neural.config.get("System", "security_level") or "normal")
                aplicados.append("seguridad, privacidad y confirmaciones")
            except Exception as e:
                raise RuntimeError(f"No pude aplicar la seguridad y privacidad guardadas: {e}") from e

        # Apariencia: colores y transparencia, sin reiniciar
        aplicar_visual = getattr(self.main_window, "aplicar_config_visual", None)
        if aplicar_visual is not None:
            try:
                aplicar_visual()
                aplicados.append("colores y apariencia")
            except Exception as e:
                print(f"[SETTINGS] ⚠️ Apariencia no aplicada en caliente: {e}")

        # Voz (voz, velocidad, volumen, micrófono, on/off)
        if neural is not None and hasattr(neural, "voice"):
            try:
                neural.voice.aplicar_config(self.config)
                aplicados.append("voz")
            except Exception as e:
                print(f"[SETTINGS] ⚠️ Voz no aplicada en caliente: {e}")

        # Personalidad y parámetros de Antigravity CLI en caliente
        self._agy_aplicado_en_caliente = False
        if neural is not None and hasattr(neural, "brain"):
            try:
                if neural.brain.aplicar_personalidad(self.config):
                    aplicados.append("personalidad")
            except Exception as e:
                print(f"[SETTINGS] ⚠️ Personalidad no aplicada en caliente: {e}")
            try:
                brain = neural.brain
                fast = self.config.get("IA", "agy_fast_model") or "gemini-4-hydrogen-low"
                modelo = self.config.get("IA", "agy_model") or ""
                esfuerzo = self.config.get("IA", "agy_effort") or "medium"
                workspace = self.config.get("Paths", "agent_workspace") or None
                cambio_agy = False
                if hasattr(brain, "agy_fast_model"):
                    if brain.agy_fast_model != fast:
                        brain.agy_fast_model = fast
                        cambio_agy = True
                if hasattr(brain, "agy_model"):
                    if brain.agy_model != modelo:
                        brain.agy_model = modelo
                        cambio_agy = True
                if hasattr(brain, "agy_effort"):
                    if brain.agy_effort != esfuerzo:
                        brain.agy_effort = esfuerzo
                        cambio_agy = True
                if getattr(brain, "default_provider", "") == "agy_cli" and hasattr(brain, "default_model"):
                    brain.default_model = fast or modelo or getattr(brain, "default_model", "")
                runner = getattr(brain, "cli_runner", None)
                if runner is not None and hasattr(runner, "_workspace_dir"):
                    if runner._workspace_dir != workspace:
                        runner._workspace_dir = workspace
                        cambio_agy = True
                if hasattr(brain, "agy_fast_model") and runner is not None:
                    self._agy_aplicado_en_caliente = True
                if cambio_agy:
                    aplicados.append("Antigravity CLI")
            except Exception as e:
                print(f"[SETTINGS] ⚠️ Antigravity CLI no aplicado en caliente: {e}")

        # Carpeta de descargas
        if neural is not None and hasattr(neural, "media_downloader"):
            try:
                neural.media_downloader.set_carpeta_descargas(self.current_download_folder)
                aplicados.append("carpeta de descargas")
            except Exception as e:
                print(f"[SETTINGS] ⚠️ Carpeta de descargas no aplicada: {e}")

        if neural is not None and hasattr(neural, "dev_agent"):
            try:
                neural.dev_agent.actualizar_config(
                    self.current_scripts_folder,
                    int(self.config.get("Automation", "script_timeout") or 15))
                aplicados.append("carpeta y límite de scripts")
            except Exception as e:
                print(f"[SETTINGS] ⚠️ Ajustes de scripts no aplicados: {e}")
        if neural is not None and hasattr(neural, "autopilot"):
            limite = int(self.config.get("Automation", "autopilot_max_loops") or 100)
            if limite > 0:
                neural.autopilot.tope_seguridad = limite
                aplicados.append("límite de piloto automático")

        # Opacidad del HUD y su bandera de "siempre encima"
        overlay = getattr(self.main_window, "overlay", None)
        if overlay is not None:
            try:
                overlay.setWindowOpacity(self.overlay_slider.value() / 100.0)
                aplicados.append("opacidad del HUD")
            except Exception:
                pass
            try:
                if hasattr(overlay, "aplicar_siempre_encima"):
                    overlay.aplicar_siempre_encima(self.check_hud_encima.isChecked())
            except Exception as e:
                print(f"[SETTINGS] ⚠️ No pude cambiar 'siempre encima' del HUD: {e}")

        # Freno de emergencia: remonta el atajo global en caliente.
        remontar = getattr(self.main_window, "remontar_atajo_de_emergencia", None)
        if remontar is not None:
            try:
                if remontar(self.input_kill.text().strip()):
                    aplicados.append("freno de emergencia")
            except Exception as e:
                print(f"[SETTINGS] ⚠️ Freno de emergencia no remontado: {e}")

        if not aplicados:
            return "Se aplicarán al reiniciar KALIX."
        return "Aplicado al instante: " + ", ".join(aplicados) + "."

    # =======================================================
    # SERVICIOS EXTERNOS
    # =======================================================
    def _import_google_credentials(self):
        """
        Copia el credentials.json elegido a la raíz de KALIX y borra el token
        anterior, para evitar que quede una sesión de otra cuenta mezclada.
        """
        path, _ = QFileDialog.getOpenFileName(self, "Seleccionar Credenciales de Google", "", "JSON Files (*.json)")
        if not path:
            return

        try:
            destino = data_path("credentials.json")
            if os.path.abspath(path) != os.path.abspath(destino):
                shutil.copy(path, destino)

            token_path = data_path("token.json")
            if os.path.exists(token_path):
                os.remove(token_path)

            QMessageBox.information(
                self, "Sincronización Exitosa",
                "Credenciales de Google importadas.\n\nReinicia KALIX para conectar tu cuenta."
            )
            self.btn_creds.setText("¡Credenciales Listas!")
            self.btn_creds.setStyleSheet("background-color: #004d33; color: #00ffcc; padding: 6px;")
        except Exception as e:
            QMessageBox.critical(self, "Error de Sistema", f"No se pudo importar el archivo:\n{str(e)}")

    def _texto_estado_google(self):
        """Estado real de la conexión con Google, leído del agente en vivo."""
        google = getattr(getattr(self.main_window, "neural", None), "google", None)
        if google is not None:
            return google.estado_conexion()
        if os.path.exists(data_path("token.json")):
            return "Hay una sesión de Google guardada."
        return "No hay ninguna cuenta de Google configurada todavía."

    def _conectar_google(self):
        """
        Lanza el consentimiento OAuth. Abre el navegador y espera, así que
        se avisa al usuario antes de bloquear la ventana.
        """
        google = getattr(getattr(self.main_window, "neural", None), "google", None)
        if google is None:
            QMessageBox.information(self, "Google", "El núcleo de KALIX todavía no está listo. Espera unos segundos.")
            return

        respuesta = QMessageBox.question(
            self, "Conectar Google",
            "Voy a abrir tu navegador para que autorices el acceso a Calendario, Drive y Gmail.\n\n"
            "¿Continuamos?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if respuesta != QMessageBox.StandardButton.Yes:
            return

        self.btn_conectar_google.setEnabled(False)
        self.btn_conectar_google.setText("Esperando autorización…")

        return self._en_segundo_plano(google.reautorizar, self._mostrar_conexion_google)

    def _mostrar_conexion_google(self, resultado, error):
        exito, mensaje = resultado if not error else (False, error)

        self.btn_conectar_google.setEnabled(True)
        self.btn_conectar_google.setText("Conectar cuenta")
        self.lbl_estado_google.setText(self._texto_estado_google())

        if exito:
            QMessageBox.information(self, "Google", mensaje)
        else:
            QMessageBox.warning(self, "Google", mensaje)

    def _open_iot_config(self):
        """Abre iot_devices.json en el editor del sistema para que el usuario lo edite."""
        config_path = data_path("iot_devices.json")
        if not os.path.exists(config_path):
            plantilla = {"luces": {"on": "luces_encender", "off": "luces_apagar"}}
            with open(config_path, "w", encoding="utf-8") as f:
                json.dump(plantilla, f, indent=4, ensure_ascii=False)
        try:
            os.startfile(config_path)
            QMessageBox.information(
                self, "Configuración IoT",
                "Se abrió el archivo de dispositivos.\n\n"
                "Añade el nombre de tu aparato y el evento de IFTTT que lo dispara.\n"
                "Guarda el archivo y reinicia KALIX."
            )
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No se pudo abrir el archivo:\n{str(e)}")

    def _save_ifttt_key(self):
        """Guarda la clave IFTTT y la aplica al controlador ya cargado."""
        key = self.ifttt_input.text().strip()
        if not key:
            QMessageBox.warning(self, "Atención", "La caja de texto está vacía. Pega tu clave IFTTT primero.")
            return

        secrets_path = data_path("iot_secrets.json")
        try:
            with open(secrets_path, "w", encoding="utf-8") as f:
                json.dump({"ifttt_key": key}, f, indent=4)

            # Aplicamos sin reiniciar: el IoTController relee su clave y dispositivos.
            neural = getattr(self.main_window, "neural", None)
            if neural is not None and hasattr(neural, "iot"):
                neural.iot.webhook_key = key
                neural.iot.base_url = "https://maker.ifttt.com/trigger/{event}/with/key/" + key
                neural.iot.reload_devices()
                mensaje = "¡Clave IFTTT guardada y aplicada al instante!"
            else:
                mensaje = "¡Clave IFTTT guardada! Se aplicará al reiniciar KALIX."

            QMessageBox.information(self, "Guardado Exitoso", mensaje)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No se pudo guardar la clave:\n{str(e)}")
