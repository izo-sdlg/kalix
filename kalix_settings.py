import json
import os
import shutil
import threading

from dotenv import set_key, find_dotenv, load_dotenv
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QSlider, QComboBox, QPushButton, QMessageBox, QFileDialog, QColorDialog,
    QWidget, QLineEdit, QCheckBox, QSpinBox, QTextEdit,
    QScrollArea, QStackedWidget, QFrame,
)
from PyQt6.QtCore import Qt, pyqtSignal, QRectF, QPointF
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap

import kalix_console  # noqa: F401
import kalix_paletas
import kalix_personalidades
import wake_word  # FASE 8.5: el catálogo de modelos de palabra clave
from kalix_iconos import BotonIcono
from config_manager import ConfigManager
from voice_engine import VoiceEngine

# Aseguramos que las variables de entorno actuales estén en memoria
load_dotenv()


class VistaPrevia(QWidget):
    """
    Miniatura viva de la ventana de KALIX dentro de los ajustes.

    Pinta el papel tapiz real con dos paneles de cristal encima, usando la
    paleta y la opacidad que están seleccionadas EN ESE MOMENTO. Así se ve
    cómo va a quedar antes de guardar, sin tener que cerrar el panel.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.paleta = kalix_paletas.obtener(None)
        self.alfa = 0.62
        self.ruta_fondo = ""
        self._pixmap = QPixmap()
        self._escalado = QPixmap()
        self.setMinimumHeight(132)
        self.setStyleSheet("background: transparent;")

    def set_datos(self, paleta=None, alfa=None, ruta_fondo=None):
        if paleta is not None:
            self.paleta = paleta
        if alfa is not None:
            self.alfa = max(0.0, min(1.0, float(alfa)))
        if ruta_fondo is not None and ruta_fondo != self.ruta_fondo:
            self.ruta_fondo = ruta_fondo
            self._pixmap = QPixmap(ruta_fondo) if ruta_fondo and os.path.exists(ruta_fondo) else QPixmap()
            self._escalado = QPixmap()
        self.update()

    def paintEvent(self, evento):
        pintor = QPainter(self)
        pintor.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p = self.paleta
        caja = QRectF(0, 0, self.width(), self.height())

        # --- lienzo y papel tapiz, recortados con las esquinas redondeadas ---
        recorte = QPainterPath()
        recorte.addRoundedRect(caja, 10, 10)
        pintor.setClipPath(recorte)

        pintor.fillRect(caja, QColor(p["lienzo"]))
        if not self._pixmap.isNull():
            if self._escalado.size() != self.size():
                self._escalado = self._pixmap.scaled(
                    self.size(),
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation,
                )
            # A plena luz: la miniatura existe para ver el fondo. Lo que se
            # compara aquí es cuánto lo tapan los paneles, no lo atenuado que
            # está el papel tapiz.
            pintor.setOpacity(0.92)
            pintor.drawPixmap(
                int((self.width() - self._escalado.width()) / 2),
                int((self.height() - self._escalado.height()) / 2),
                self._escalado,
            )
            pintor.setOpacity(1.0)

        # --- los dos paneles de cristal ---
        r, g, b = p["vidrio"]
        cristal = QColor(r, g, b, int(self.alfa * 255))
        borde = QPen(QColor(255, 255, 255, 30), 1)
        # Márgenes generosos a propósito: si los paneles llegan al borde, la
        # miniatura no enseña el fondo y no sirve de nada.
        margen = 16
        ancho_izq = self.width() * 0.26

        izquierda = QRectF(margen, margen, ancho_izq, self.height() - margen * 2)
        derecha = QRectF(margen * 2 + ancho_izq, margen,
                         self.width() - ancho_izq - margen * 3, self.height() - margen * 2)
        for zona in (izquierda, derecha):
            pintor.setBrush(cristal)
            pintor.setPen(borde)
            pintor.drawRoundedRect(zona, 9, 9)

        # --- contenido de mentira, para que se lea como la ventana real ---
        fuente = pintor.font()
        fuente.setFamily("Consolas")
        fuente.setPointSizeF(6.5)
        pintor.setFont(fuente)

        pintor.setPen(QColor(p["texto_tenue_solido"]))
        pintor.drawText(QRectF(izquierda.left() + 10, izquierda.top() + 10, 120, 14),
                        Qt.AlignmentFlag.AlignLeft, "VITALES")

        pintor.setPen(Qt.PenStyle.NoPen)
        base_y = izquierda.top() + 32
        for indice, (ancho, color) in enumerate((
            (0.55, QColor(p["senal"])),
            (0.80, QColor(255, 255, 255, 40)),
            (0.35, QColor(255, 255, 255, 40)),
        )):
            pintor.setBrush(color)
            pintor.drawRoundedRect(
                QRectF(izquierda.left() + 10, base_y + indice * 13,
                       (izquierda.width() - 20) * ancho, 3), 2, 2)

        pintor.setPen(QColor(p["senal"]))
        pintor.drawText(QRectF(derecha.left() + 12, derecha.top() + 12, 240, 14),
                        Qt.AlignmentFlag.AlignLeft, "VISTA PREVIA EN VIVO")

        fuente.setFamily("Segoe UI")
        fuente.setPointSizeF(7.5)
        pintor.setFont(fuente)
        pintor.setPen(QColor(p["texto"]))
        pintor.drawText(
            QRectF(derecha.left() + 12, derecha.top() + 30, derecha.width() - 24, 34),
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop) | int(Qt.TextFlag.TextWordWrap),
            "Así queda el panel sobre tu fondo, con la opacidad de arriba.",
        )

        # el orbe, en pequeño
        pintor.setBrush(Qt.BrushStyle.NoBrush)
        pintor.setPen(QPen(QColor(p["segundo"]), 1.6))
        radio = min(30.0, derecha.height() * 0.24)
        pintor.drawEllipse(QPointF(derecha.right() - radio - 18, derecha.center().y() + 6),
                           radio, radio)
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

        self.caja = QVBoxLayout(self)
        self.caja.setContentsMargins(0, 0, 0, 0)
        self.caja.setSpacing(0)

        self.lbl_titulo = QLabel(titulo.upper())
        self.lbl_titulo.setObjectName("TituloTarjeta")
        self.caja.addWidget(self.lbl_titulo)

    def agregar_fila(self, etiqueta, ayuda, control, ancho_control=224):
        """Una fila: a la izquierda el nombre y su ayuda, a la derecha el control."""
        fila = QFrame()
        fila.setObjectName("FilaAjuste")
        caja = QHBoxLayout(fila)
        caja.setContentsMargins(16, 11, 16, 11)
        caja.setSpacing(16)

        textos = QVBoxLayout()
        textos.setSpacing(1)
        lbl = QLabel(etiqueta)
        lbl.setObjectName("EtiquetaAjuste")
        textos.addWidget(lbl)
        if ayuda:
            lbl_ayuda = QLabel(ayuda)
            lbl_ayuda.setObjectName("AyudaAjuste")
            lbl_ayuda.setWordWrap(True)
            textos.addWidget(lbl_ayuda)
        contenedor_texto = QWidget()
        contenedor_texto.setStyleSheet("background: transparent;")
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
            envoltorio.setStyleSheet("background: transparent;")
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
    """
    FASE 3.1 - Panel de Configuración del Sistema.

    Centro de control único de KALIX. Todo lo que el usuario puede ajustar
    vive aquí, repartido en pestañas:

        🎨 Apariencia  - colores, opacidad, fondo, overlay
        🧠 IA y APIs   - proveedor, modelos, claves
        🎙️ Voz         - voz TTS, micrófono, reconocimiento y palabra clave
        ⚙️ Sistema     - seguridad, automatización, atajos
        📁 Rutas       - carpetas de descargas, capturas y scripts
        ☁️ Servicios   - Google Cloud e IoT

    Las preferencias lógicas van al JSON (kalix_config.json) y las claves
    secretas al .env, que nunca se muestra completo en pantalla.
    """

    #: (umbral medido, mensaje de error). Medir el ruido bloquea dos segundos,
    #: así que corre en un hilo — y los widgets de Qt solo se tocan desde el
    #: hilo de la interfaz, de ahí la señal en vez de un setText directo.
    ruido_medido = pyqtSignal(float, str)

    #: (eco medido, umbral propuesto, mensaje de error). Igual que la de
    #: arriba, pero esta bloquea lo que dure la frase de calibración.
    eco_medido = pyqtSignal(float, float, str)

    PROVEEDORES = [
        ("gemini", "Gemini (Google, nube)"),
        ("openrouter", "OpenRouter (Claude, GPT, Llama...)"),
        ("ollama", "Ollama (local, sin internet)"),
    ]

    MODELOS_GEMINI = [
        "gemini-2.5-flash",
        "gemini-2.5-pro",
        "gemini-2.0-flash",
    ]

    MODELOS_OPENROUTER = [
        "anthropic/claude-3.5-sonnet",
        "anthropic/claude-3.5-haiku",
        "openai/gpt-4o",
        "openai/gpt-4o-mini",
        "meta-llama/llama-3.3-70b-instruct",
        "google/gemini-2.0-flash-001",
        "mistralai/mistral-large",
    ]

    def __init__(self, main_window):
        super().__init__()
        self.main_window = main_window
        self.config = ConfigManager()

        self.setWindowTitle("KALIX - Panel de Control Central")
        self.setMinimumSize(860, 660)
        self.resize(900, 700)

        # --- Estado visual que se edita con diálogos, no con campos ---
        self.current_bg_path = self.config.get("GUI", "bg_image") or ""
        self.current_panel_rgb = self.config.get("GUI", "panel_rgb") or "30, 30, 46"
        self.current_text_color = self.config.get("GUI", "text_color") or "#cba6f7"
        self.current_accent_color = self.config.get("GUI", "accent_color") or "#00ffcc"

        # --- Rutas ---
        home = os.path.expanduser("~")
        self._default_download_folder = os.path.join(home, "Downloads", "KALIX")
        self.current_download_folder = self.config.get("Paths", "download_folder") or self._default_download_folder
        self.current_screenshot_folder = self.config.get("Paths", "screenshot_folder") or os.path.join(home, "Pictures", "KALIX")
        self.current_scripts_folder = self.config.get("Paths", "scripts_folder") or "kalix_scripts"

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
            "provider": self.config.get("IA", "provider") or "gemini",
            "gemini_key": os.getenv("GEMINI_API_KEY", ""),
            "openrouter_key": os.getenv("OPENROUTER_API_KEY", ""),
            "openrouter_model": os.getenv("OPENROUTER_MODEL", ""),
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
        ("tema",       "Apariencia",  "Colores, espectro y fondo. Se aplican al instante."),
        ("hud",        "IA y claves", "Qué cerebro piensa y con qué credenciales."),
        ("microfono",  "Voz",         "Cómo suena, por dónde te escucha y cómo te entiende."),
        ("consola",    "Sistema",     "Seguridad, automatización y atajos."),
        ("descargas",  "Rutas y servicios", "Carpetas, Google, IoT y el resto de conexiones."),
    ]

    def _build_ui(self):
        """
        Riel de secciones a la izquierda y una página por sección a la derecha.

        Antes eran cinco pestañas apretadas arriba; con el riel cada sección
        tiene sitio para su nombre y una línea que explica qué hay dentro.
        """
        self.paleta = kalix_paletas.obtener(self.config.get("GUI", "paleta"))

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)

        cuerpo = QHBoxLayout()
        cuerpo.setContentsMargins(0, 0, 0, 0)
        cuerpo.setSpacing(0)

        # ---------- riel ----------
        self.riel = QFrame()
        self.riel.setObjectName("RielAjustes")
        self.riel.setFixedWidth(196)
        riel_v = QVBoxLayout(self.riel)
        riel_v.setContentsMargins(11, 16, 11, 16)
        riel_v.setSpacing(3)

        self.lbl_secciones = QLabel("SECCIONES")
        self.lbl_secciones.setObjectName("TituloRiel")
        riel_v.addWidget(self.lbl_secciones)
        riel_v.addSpacing(6)

        self.botones_seccion = []
        for indice, (icono, nombre, _) in enumerate(self.SECCIONES):
            boton = FilaSeccion(icono, nombre)
            boton.pulsada.connect(lambda i=indice: self._ir_a_seccion(i))
            riel_v.addWidget(boton)
            self.botones_seccion.append(boton)
        riel_v.addStretch()
        cuerpo.addWidget(self.riel)

        # ---------- páginas ----------
        derecha = QVBoxLayout()
        derecha.setContentsMargins(0, 0, 0, 0)
        derecha.setSpacing(0)

        self.cabecera = QFrame()
        self.cabecera.setObjectName("CabeceraAjustes")
        cab_v = QVBoxLayout(self.cabecera)
        cab_v.setContentsMargins(24, 18, 24, 14)
        cab_v.setSpacing(2)
        self.lbl_titulo_seccion = QLabel("Apariencia")
        self.lbl_titulo_seccion.setObjectName("TituloSeccion")
        self.lbl_sub_seccion = QLabel(self.SECCIONES[0][2])
        self.lbl_sub_seccion.setObjectName("SubSeccion")
        self.lbl_sub_seccion.setWordWrap(True)
        cab_v.addWidget(self.lbl_titulo_seccion)
        cab_v.addWidget(self.lbl_sub_seccion)
        derecha.addWidget(self.cabecera)

        self.paginas = QStackedWidget()
        for pagina in (self._build_visual_tab(), self._build_ia_tab(), self._build_voz_tab(),
                       self._build_sistema_tab(), self._build_servicios_tab()):
            self.paginas.addWidget(self._envolver_scroll(pagina))
        derecha.addWidget(self.paginas, 1)

        cuerpo.addLayout(derecha, 1)
        raiz.addLayout(cuerpo, 1)

        # ---------- pie ----------
        self.pie = QFrame()
        self.pie.setObjectName("PieAjustes")
        pie_h = QHBoxLayout(self.pie)
        pie_h.setContentsMargins(20, 12, 20, 12)
        pie_h.setSpacing(9)

        self.btn_reset = QPushButton("↺  Restablecer")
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
        pie_h.addStretch()
        pie_h.addWidget(self.btn_cancel)
        pie_h.addWidget(self.btn_save)
        raiz.addWidget(self.pie)

        self._aplicar_estilo_panel()
        self._ir_a_seccion(0)

    def _ir_a_seccion(self, indice):
        """Cambia de página y actualiza el riel y la cabecera."""
        self.paginas.setCurrentIndex(indice)
        icono, nombre, subtitulo = self.SECCIONES[indice]
        self.lbl_titulo_seccion.setText(nombre)
        self.lbl_sub_seccion.setText(subtitulo)
        for numero, boton in enumerate(self.botones_seccion):
            boton.marcar(numero == indice, self.paleta)

    def _aplicar_estilo_panel(self):
        """Viste el Panel de Control con la misma paleta que la ventana."""
        p = self.paleta
        senal = p["senal"]
        texto = p["texto"]
        tenue = p["texto_tenue_solido"]
        # Superficies mate con el tinte de la paleta. El lienzo casi negro se
        # queda para la ventana principal (donde va el papel tapiz detrás);
        # aquí, sin foto que lo justifique, se leía como un agujero.
        mate = p["mate"]
        superficie = p["superficie"]
        riel_fondo = p["riel_fondo"]
        lienzo = mate
        ui = "'Segoe UI Variable Text', 'Segoe UI', sans-serif"
        mono = "Consolas, 'Cascadia Mono', monospace"

        self.setStyleSheet(f"""
            QDialog {{ background: {mate}; }}
            QWidget {{ color: {texto}; }}
            QFrame#RielAjustes {{
                background: {riel_fondo};
                border: none;
                border-right: 1px solid rgba(255,255,255,0.07);
            }}
            QLabel#TituloRiel {{
                color: {tenue};
                font-family: {mono};
                font-size: 8px;
                letter-spacing: 3px;
                padding-left: 9px;
            }}
            QFrame#CabeceraAjustes {{
                background: transparent;
                border: none;
                border-bottom: 1px solid rgba(255,255,255,0.07);
            }}
            QLabel#TituloSeccion {{
                color: {texto};
                font-family: {ui};
                font-size: 19px;
                font-weight: 600;
            }}
            QLabel#SubSeccion {{
                color: {tenue};
                font-family: {ui};
                font-size: 12px;
            }}
            QFrame#PieAjustes {{
                background: {riel_fondo};
                border: none;
                border-top: 1px solid rgba(255,255,255,0.07);
            }}
            QFrame#FilaSeccion {{
                background: transparent;
                border: 1px solid transparent;
                border-radius: 8px;
            }}
            QFrame#FilaSeccion:hover {{ background: rgba(255,255,255,0.06); }}
            QLabel#NombreSeccion {{
                color: {tenue};
                font-family: {ui};
                font-size: 13px;
                background: transparent;
            }}

            QFrame#TarjetaAjustes {{
                background: {superficie};
                border: 1px solid rgba(255,255,255,0.06);
                border-radius: 11px;
            }}
            QLabel#TituloTarjeta {{
                color: {tenue};
                font-family: {mono};
                font-size: 8px;
                letter-spacing: 3px;
                padding: 11px 16px 10px 16px;
                border-bottom: 1px solid rgba(255,255,255,0.07);
                background: transparent;
            }}
            QFrame#FilaAjuste {{
                background: transparent;
                border: none;
                border-bottom: 1px solid rgba(255,255,255,0.05);
            }}
            QLabel#EtiquetaAjuste {{
                color: {texto};
                font-family: {ui};
                font-size: 13px;
                background: transparent;
            }}
            QLabel#AyudaAjuste {{
                color: {tenue};
                font-family: {ui};
                font-size: 11.5px;
                background: transparent;
            }}
            QLabel#ValorAjuste {{
                color: {tenue};
                font-family: {mono};
                font-size: 11.5px;
                background: transparent;
                min-width: 42px;
            }}

            QLabel {{ color: {texto}; font-family: {ui}; font-size: 12.5px; }}
            QCheckBox {{ color: {texto}; font-family: {ui}; font-size: 12.5px; spacing: 8px; }}
            QComboBox, QLineEdit, QSpinBox, QTextEdit {{
                background: {kalix_paletas.rgba(p['lienzo'], 0.55)};
                color: {texto};
                border: 1px solid rgba(255,255,255,0.12);
                border-radius: 7px;
                padding: 6px 10px;
                font-family: {ui};
                font-size: 12.5px;
                min-height: 20px;
            }}
            QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QTextEdit:focus {{
                border-color: {kalix_paletas.rgba(senal, 0.55)};
            }}
            QComboBox QAbstractItemView {{
                background: {lienzo};
                color: {texto};
                border: 1px solid rgba(255,255,255,0.12);
                selection-background-color: {kalix_paletas.rgba(senal, 0.25)};
            }}
            QSlider::groove:horizontal {{
                height: 4px;
                background: rgba(255,255,255,0.13);
                border-radius: 2px;
            }}
            QSlider::sub-page:horizontal {{
                background: {senal};
                border-radius: 2px;
            }}
            QSlider::handle:horizontal {{
                background: {texto};
                width: 13px;
                height: 13px;
                margin: -5px 0;
                border-radius: 6px;
            }}
            QScrollArea {{ background: transparent; border: none; }}
            QScrollBar:vertical {{
                background: transparent; width: 9px; margin: 0;
            }}
            QScrollBar::handle:vertical {{
                background: rgba(255,255,255,0.16);
                border-radius: 4px; min-height: 30px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}

            QPushButton {{
                background: rgba(255,255,255,0.06);
                color: {texto};
                border: 1px solid rgba(255,255,255,0.12);
                border-radius: 8px;
                padding: 6px 14px;
                font-family: {ui};
                font-size: 12.5px;
            }}
            QPushButton:hover {{ background: rgba(255,255,255,0.12); }}
            QPushButton#BotonReset {{
                color: #ffb454;
                border-color: rgba(255,180,84,0.30);
                background: transparent;
            }}
            QPushButton#BotonGuardar {{
                background: {senal};
                color: {lienzo};
                border: none;
                font-weight: 600;
                padding: 6px 18px;
            }}
            QPushButton#BotonGuardar:hover {{ background: {p['segundo']}; }}
            QPushButton#BotonAcento {{
                background: {kalix_paletas.rgba(senal, 0.16)};
                color: {senal};
                border: 1px solid {kalix_paletas.rgba(senal, 0.38)};
            }}
            QPushButton#BotonAcento:hover {{ background: {kalix_paletas.rgba(senal, 0.28)}; }}
        """)

        for indice, boton in enumerate(self.botones_seccion):
            boton.marcar(indice == self.paginas.currentIndex() if hasattr(self, "paginas") else indice == 0,
                         self.paleta)

    def _envolver_scroll(self, widget):
        """
        Cada pestaña va dentro de un área con scroll: así el panel sigue
        siendo usable en pantallas pequeñas o con escalado de Windows al 150%,
        en vez de cortar los controles de abajo.
        """
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        # Nunca hacia los lados: si algo no cabe a lo ancho, se comprime.
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(widget)
        return scroll

    # =======================================================
    # 🎨 PESTAÑA 1: APARIENCIA
    # =======================================================
    def _pagina(self):
        """Lienzo común de una sección: fondo transparente y aire alrededor."""
        tab = QWidget()
        tab.setStyleSheet("background: transparent;")
        caja = QVBoxLayout(tab)
        caja.setContentsMargins(24, 18, 24, 20)
        caja.setSpacing(16)
        return tab, caja

    def _poner_ruta(self, campo, ruta):
        """
        Muestra la parte útil de una ruta larga y deja la completa en el aviso.
        Un campo estrecho recortaba por el principio y se leía "ARio\Downloads",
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
        envoltorio.setStyleSheet("background: transparent;")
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
        tab.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(24, 18, 24, 20)
        layout.setSpacing(16)

        # ---------- vista previa ----------
        self.previa = VistaPrevia()
        layout.addWidget(self.previa)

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
            "El pulso es lo que hace contar la cifra y soltar anillos al orbe. Quieto lo apaga todo.",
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
        alfa_actual = int((self.config.get("GUI", "panel_alpha") or 0.62) * 100)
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

        fondo_widget = QWidget()
        fondo_widget.setStyleSheet("background: transparent;")
        fondo_layout = QHBoxLayout(fondo_widget)
        fondo_layout.setContentsMargins(0, 0, 0, 0)
        fondo_layout.setSpacing(7)
        self.btn_bg = QPushButton(
            f"🖼️ {os.path.basename(self.current_bg_path)}" if self.current_bg_path
            else "🖼️ Buscar imagen..."
        )
        self.btn_bg.setToolTip(self.current_bg_path or "Ninguna imagen de fondo seleccionada")
        self.btn_bg.clicked.connect(self._choose_bg_image)
        self.btn_bg_clear = QPushButton("Quitar")
        self.btn_bg_clear.setFixedWidth(66)
        self.btn_bg_clear.clicked.connect(self._clear_bg_image)
        fondo_layout.addWidget(self.btn_bg, 1)
        fondo_layout.addWidget(self.btn_bg_clear)
        tarjeta_ventana.agregar_fila(
            "Imagen de fondo",
            self._descripcion_fondo(),
            fondo_widget,
        )

        # Cuánta luz se le deja a esa imagen. Lo leía _apply_custom_styles()
        # desde el principio; el control faltaba.
        self.combo_fondo_modo = QComboBox()
        for clave, etiqueta in [
            ("foto", "Foto — a plena luz"),
            ("tenue", "Tenue — atenuada al 55 %"),
            ("solido", "Sólido — sin foto, solo el color de la paleta"),
        ]:
            self.combo_fondo_modo.addItem(etiqueta, clave)
        indice = self.combo_fondo_modo.findData(self.config.get("GUI", "fondo_modo") or "tenue")
        if indice >= 0:
            self.combo_fondo_modo.setCurrentIndex(indice)
        tarjeta_ventana.agregar_fila(
            "Intensidad del fondo",
            "Con Sólido la imagen deja de pintarse, pero se conserva por si la quieres de vuelta.",
            self.combo_fondo_modo,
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
            "Afecta a los diálogos del sistema, no a la ventana principal.",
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

        # ---------- tarjeta: HUD ----------
        tarjeta_hud = TarjetaAjustes("HUD flotante")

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
            "Opacidad del HUD",
            "Se previsualiza al instante sobre el propio HUD.",
            hud_layout,
        )

        self.check_hud_inicio = QCheckBox("Mostrar el HUD flotante al arrancar KALIX")
        self.check_hud_inicio.setChecked(bool(self.config.get("Overlay", "show_on_startup")))
        tarjeta_hud.agregar_bloque(self.check_hud_inicio)

        # La clave estaba en los valores de fábrica desde el principio y no
        # la leía nadie: el HUD montaba WindowStaysOnTopHint sin preguntar.
        self.check_hud_encima = QCheckBox("Mantener el HUD por encima de las demás ventanas")
        self.check_hud_encima.setChecked(bool(self.config.get("Overlay", "always_on_top")))
        self.check_hud_encima.setToolTip(
            "Apagado, el HUD se comporta como una ventana normal y se puede tapar.\n"
            "Cambiarlo obliga a rehacer la ventana del HUD, así que parpadea una vez."
        )
        tarjeta_hud.agregar_bloque(self.check_hud_encima)
        layout.addWidget(tarjeta_hud)

        # ---------- tarjeta: colores heredados ----------
        tarjeta_legado = TarjetaAjustes("Colores sueltos (heredados)")
        colores_widget = QWidget()
        colores_widget.setStyleSheet("background: transparent;")
        color_layout = QHBoxLayout(colores_widget)
        color_layout.setContentsMargins(0, 0, 0, 0)
        color_layout.setSpacing(7)
        self.btn_color_panel = QPushButton("Paneles")
        self.btn_color_panel.clicked.connect(self._choose_panel_color)
        self.btn_color_texto = QPushButton("Texto")
        self.btn_color_texto.clicked.connect(self._choose_text_color)
        self.btn_color_acento = QPushButton("Acento")
        self.btn_color_acento.clicked.connect(self._choose_accent_color)
        for boton in (self.btn_color_panel, self.btn_color_texto, self.btn_color_acento):
            boton.setToolTip("Ya no afecta a la ventana: desde que hay paletas, manda la Paleta.")
            color_layout.addWidget(boton)
        tarjeta_legado.agregar_fila(
            "Colores a mano",
            "De antes de las paletas. Se conservan por si vuelves a un KALIX anterior.",
            colores_widget,
            ancho_control=250,
        )
        layout.addWidget(tarjeta_legado)

        layout.addStretch()
        self._refrescar_swatches_color()
        self._refrescar_previa()   # la miniatura arranca ya con lo que hay guardado
        return tab

    def _descripcion_fondo(self):
        """Nombre y tamaño real de la imagen, como en la maqueta."""
        if not self.current_bg_path or not os.path.exists(self.current_bg_path):
            return "Sin imagen: se usa el color de la paleta."
        try:
            imagen = QPixmap(self.current_bg_path)
            if not imagen.isNull():
                return f"{os.path.basename(self.current_bg_path)} · {imagen.width()} × {imagen.height()}"
        except Exception:
            pass
        return os.path.basename(self.current_bg_path)

    def _on_alpha_changed(self, valor):
        self.alpha_value_label.setText(f"{valor}%")
        self._refrescar_previa()

    def _refrescar_previa(self, *_):
        """Repinta la miniatura con lo que hay seleccionado ahora mismo."""
        previa = getattr(self, "previa", None)
        if previa is None:
            return
        previa.set_datos(
            paleta=kalix_paletas.obtener(self.combo_paleta.currentData()),
            alfa=self.alpha_slider.value() / 100.0,
            ruta_fondo=self.current_bg_path,
        )

    # =======================================================
    # 🧠 PESTAÑA 2: IA Y APIS
    # =======================================================
    def _build_ia_tab(self):
        tab, layout = self._pagina()

        # ---------- cerebro principal ----------
        tarjeta = TarjetaAjustes("Cerebro")
        self.combo_proveedor = QComboBox()
        for valor, etiqueta in self.PROVEEDORES:
            self.combo_proveedor.addItem(etiqueta, valor)
        indice = self.combo_proveedor.findData(self.config.get("IA", "provider") or "gemini")
        if indice >= 0:
            self.combo_proveedor.setCurrentIndex(indice)
        tarjeta.agregar_fila(
            "Proveedor principal",
            "Quién piensa por defecto. Cambiarlo necesita reiniciar KALIX.",
            self.combo_proveedor,
        )

        self.check_fallback = QCheckBox("Si el principal falla, probar los otros")
        self.check_fallback.setChecked(bool(self.config.get("IA", "auto_fallback")))
        tarjeta.agregar_bloque(self.check_fallback)
        layout.addWidget(tarjeta)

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

        # ---------- gemini ----------
        tarjeta_gemini = TarjetaAjustes("Gemini (Google)")
        self.input_gemini = QLineEdit()
        self.input_gemini.setText(os.getenv("GEMINI_API_KEY", ""))
        self.input_gemini.setEchoMode(QLineEdit.EchoMode.PasswordEchoOnEdit)
        self.input_gemini.setPlaceholderText("AIza...")
        tarjeta_gemini.agregar_fila("Clave de API", "Se guarda en el .env, nunca en el JSON.", self.input_gemini)

        self.combo_modelo_gemini = QComboBox()
        self.combo_modelo_gemini.setEditable(True)
        self.combo_modelo_gemini.addItems(self.MODELOS_GEMINI)
        modelo_actual = os.getenv("DEFAULT_MODEL", "gemini-2.5-flash")
        self.combo_modelo_gemini.setCurrentText(
            modelo_actual if modelo_actual.startswith("gemini") else "gemini-2.5-flash"
        )
        tarjeta_gemini.agregar_fila("Modelo", "Flash es más rápido; Pro razona mejor.", self.combo_modelo_gemini)
        layout.addWidget(tarjeta_gemini)

        # ---------- openrouter ----------
        tarjeta_or = TarjetaAjustes("OpenRouter (catálogo multi-modelo)")
        self.input_openrouter = QLineEdit()
        self.input_openrouter.setText(os.getenv("OPENROUTER_API_KEY", ""))
        self.input_openrouter.setEchoMode(QLineEdit.EchoMode.PasswordEchoOnEdit)
        self.input_openrouter.setPlaceholderText("sk-or-v1-...")
        tarjeta_or.agregar_fila("Clave de API", "Da acceso a Claude, GPT y Llama con una sola clave.", self.input_openrouter)

        modelo_or = QWidget()
        modelo_or.setStyleSheet("background: transparent;")
        caja_or = QHBoxLayout(modelo_or)
        caja_or.setContentsMargins(0, 0, 0, 0)
        caja_or.setSpacing(7)
        self.combo_modelo_openrouter = QComboBox()
        self.combo_modelo_openrouter.setEditable(True)
        self.combo_modelo_openrouter.addItems(self.MODELOS_OPENROUTER)
        self.combo_modelo_openrouter.setCurrentText(
            os.getenv("OPENROUTER_MODEL", "anthropic/claude-3.5-sonnet")
        )
        self.btn_gratuitos_openrouter = QPushButton("Gratuitos")
        self.btn_gratuitos_openrouter.setFixedWidth(74)
        self.btn_gratuitos_openrouter.setToolTip(
            "Consultar el catálogo y quedarse solo con los que cuestan cero")
        self.btn_gratuitos_openrouter.clicked.connect(self._detectar_modelos_gratuitos)
        caja_or.addWidget(self.combo_modelo_openrouter, 1)
        caja_or.addWidget(self.btn_gratuitos_openrouter)
        tarjeta_or.agregar_fila(
            "Modelo",
            "Pulsa Gratuitos para ver los que no cobran. La lista se lee en vivo.",
            modelo_or,
        )
        layout.addWidget(tarjeta_or)

        # ---------- ollama ----------
        tarjeta_ollama = TarjetaAjustes("Ollama (local, sin internet)")
        self.input_ollama = QLineEdit()
        self.input_ollama.setText(os.getenv("OLLAMA_URL", "http://localhost:11434"))
        tarjeta_ollama.agregar_fila("Servidor", "Donde corre el demonio de Ollama.", self.input_ollama)

        modelo_ollama = QWidget()
        modelo_ollama.setStyleSheet("background: transparent;")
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
        self.spin_memoria.setValue(int(self.config.get("IA", "memory_top_k") or 2))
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

    def _detectar_modelos_gratuitos(self):
        """
        Llena el desplegable con los modelos de OpenRouter que cuestan cero.

        La lista se pide en vivo al catálogo en vez de traerla escrita en
        el código: los identificadores cambian, y una lista fija envejece
        hasta ofrecer modelos que ya no existen — que es peor que no
        ofrecer ninguno, porque el fallo aparece al preguntar, no al
        elegir.

        No hace falta clave para MIRAR el catálogo, solo para usarlo. Es a
        propósito: así se puede ver qué hay gratis antes de decidir si
        merece la pena darse de alta.
        """
        try:
            from llm_router import LLMRouter
            router = LLMRouter.__new__(LLMRouter)  # sin ChromaDB ni SDK: solo se consulta
            router.openrouter_key = self.input_openrouter.text().strip()
            modelos = router.listar_modelos_openrouter(solo_gratuitos=True)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No pude consultar a OpenRouter:\n{e}")
            return

        if not modelos:
            QMessageBox.warning(
                self, "OpenRouter",
                "No pude leer el catálogo. Comprueba que hay conexión a internet."
            )
            return

        actual = self.combo_modelo_openrouter.currentText()
        self.combo_modelo_openrouter.clear()
        self.combo_modelo_openrouter.addItems(modelos)
        # La selección se conserva SIEMPRE, aunque el modelo que hubiera
        # sea de pago. Antes, si no estaba en la lista, se quedaba el
        # primero por orden alfabético: eso dejó a KALIX configurado con
        # un modelo especializado en código sin que nadie lo eligiera, y
        # el fallo no se ve al guardar sino al preguntar. El botón enseña
        # opciones; elegir sigue siendo del Arquitecto.
        self.combo_modelo_openrouter.setCurrentText(actual)

        aviso = "" if self.input_openrouter.text().strip() else (
            "\n\nTodavía te falta la clave de API: sin ella se pueden mirar, "
            "pero no usar."
        )
        QMessageBox.information(
            self, "OpenRouter",
            f"{len(modelos)} modelos gratuitos ahora mismo. Elige uno en la lista:\n\n• "
            + "\n• ".join(modelos[:15])
            + ("\n• ..." if len(modelos) > 15 else "")
            + aviso
        )

    def _detectar_modelos_ollama(self):
        """Consulta al servidor de Ollama qué modelos hay descargados."""
        try:
            from llm_router import LLMRouter
            router = LLMRouter()
            router.ollama_url = self.input_ollama.text().strip() or router.ollama_url
            modelos = router.listar_modelos_ollama()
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
        voz_widget.setStyleSheet("background: transparent;")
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
        tarjeta.agregar_fila("Voz", "Las de es-MX y es-ES suenan más naturales en español.", voz_widget)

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
        umbral_widget.setStyleSheet("background: transparent;")
        umbral_caja = QHBoxLayout(umbral_widget)
        umbral_caja.setContentsMargins(0, 0, 0, 0)
        umbral_caja.setSpacing(7)
        self.spin_umbral = QSpinBox()
        self.spin_umbral.setRange(0, 4000)
        self.spin_umbral.setSingleStep(50)
        self.spin_umbral.setValue(int(self.config.get("Voice", "energy_threshold") or 0))
        self.spin_umbral.setSpecialValueText("Automático")
        self.btn_medir_ruido = QPushButton("Medir")
        self.btn_medir_ruido.setFixedWidth(66)
        self.btn_medir_ruido.setToolTip(
            "Escucha dos segundos tu habitación en silencio y propone el umbral"
        )
        self.btn_medir_ruido.clicked.connect(self._medir_ruido)

        # El hermano del anterior, y el que de verdad acierta: mide el eco
        # de los altavoces en vez del silencio de la sala. El silencio no
        # es lo que hay que superar; el eco sí.
        self.btn_medir_eco = QPushButton("Contra mi voz")
        self.btn_medir_eco.setFixedWidth(110)
        self.btn_medir_eco.setToolTip(
            "KALIX habla unos segundos, se escucha por tu micrófono y calcula\n"
            "el umbral a partir de su propio eco. Es el que evita que se oiga\n"
            "a sí mismo. Necesita los altavoces encendidos."
        )
        self.btn_medir_eco.clicked.connect(self._medir_eco)

        umbral_caja.addWidget(self.spin_umbral, 1)
        umbral_caja.addWidget(self.btn_medir_ruido)
        umbral_caja.addWidget(self.btn_medir_eco)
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
            "Palabra clave",
            "Su propio nombre: lo ignora al principio de una frase.",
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
        self.combo_motor_stt.addItem("Google (por internet)", "google")
        motor_actual = (self.config.get("Voice", "motor_stt") or "whisper").lower()
        posicion = self.combo_motor_stt.findData(motor_actual)
        self.combo_motor_stt.setCurrentIndex(posicion if posicion >= 0 else 0)
        tarjeta_stt.agregar_fila(
            "Motor",
            "Whisper funciona sin conexión y tu audio no sale de aquí. Google necesita internet y manda cada frase a un tercero.",
            self.combo_motor_stt,
        )

        self.combo_whisper_modelo = QComboBox()
        self.combo_whisper_modelo.addItems(["tiny", "base", "small", "medium", "large-v3"])
        self.combo_whisper_modelo.setCurrentText(
            self.config.get("Voice", "whisper_modelo") or "small")
        self.fila_whisper_modelo = tarjeta_stt.agregar_fila(
            "Modelo",
            "Cuanto más grande, mejor entiende y más tarda. small es el equilibrio en CPU (~500 MB); large-v3 pasa de 3 GB. Se descarga solo la primera vez que se usa, no al guardar.",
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

        self.combo_motor_stt.currentIndexChanged.connect(self._refrescar_filas_stt)
        layout.addWidget(tarjeta_stt)

        # ---------- palabra de activación (FASE 8.5) ----------
        tarjeta_palabra = TarjetaAjustes("Palabra de activación")
        self.check_palabra_clave = QCheckBox("No escuchar nada hasta oír la palabra")
        self.check_palabra_clave.setChecked(
            bool(self.config.get("Voice", "palabra_clave_activa")))
        self.check_palabra_clave.setToolTip(
            "Con esto encendido KALIX deja de responder si no le hablas primero por\n"
            "su nombre. Es también lo que evita que se conteste a sí mismo: KALIX\n"
            "nunca dice su propia palabra de activación, así que su eco no abre la\n"
            "puerta. Si el detector falla, la puerta se queda ABIERTA: preferimos\n"
            "que escuche de más a que se quede sordo sin explicar por qué."
        )
        tarjeta_palabra.agregar_bloque(self.check_palabra_clave)

        self.combo_palabra_modelo = QComboBox()
        self.combo_palabra_modelo.setEditable(True)  # para apuntar a un .onnx propio
        self.combo_palabra_modelo.addItems(list(wake_word.MODELOS_INCLUIDOS))
        self.combo_palabra_modelo.setCurrentText(
            self.config.get("Voice", "palabra_clave_modelo") or "hey_jarvis")
        self.fila_palabra_modelo = tarjeta_palabra.agregar_fila(
            "Modelo",
            "Ninguno de los incluidos dice «Kalix»: para eso hay que entrenar uno con el Colab de openWakeWord y escribir aquí la ruta a su .onnx.",
            self.combo_palabra_modelo,
        )

        caja_sensibilidad, self.slider_palabra_umbral = self._control_decimal(
            self.config.get("Voice", "palabra_clave_umbral") or 0.5)
        self.fila_palabra_umbral = tarjeta_palabra.agregar_fila(
            "Sensibilidad",
            "Cuánto tiene que parecerse lo que oye. Súbelo si se despierta sola, bájalo si te ignora.",
            caja_sensibilidad,
        )

        caja_vad, self.slider_palabra_vad = self._control_decimal(
            self.config.get("Voice", "palabra_clave_vad") or 0.5)
        self.fila_palabra_vad = tarjeta_palabra.agregar_fila(
            "Filtro de voz humana",
            "Descarta lo que no sea una voz antes de puntuar, para que un portazo o la música no abran la puerta.",
            caja_vad,
        )

        self.check_palabra_clave.toggled.connect(self._refrescar_filas_palabra)
        layout.addWidget(tarjeta_palabra)

        self._refrescar_filas_stt()
        self._refrescar_filas_palabra()

        layout.addStretch()
        return tab

    def _control_decimal(self, valor):
        """
        Deslizador para un ajuste que va de 0,00 a 1,00.

        Los dos umbrales de la palabra clave son fracciones y QSpinBox solo
        maneja enteros, así que por dentro se mueve en centésimas y se muestra
        con coma. Devuelve (layout, deslizador): el segundo hace falta para
        leer el valor al guardar y al restablecer.
        """
        caja = QHBoxLayout()
        caja.setContentsMargins(0, 0, 0, 0)
        caja.setSpacing(10)

        deslizador = QSlider(Qt.Orientation.Horizontal)
        deslizador.setRange(0, 100)
        deslizador.setValue(int(round(float(valor) * 100)))

        etiqueta = QLabel(f"{deslizador.value() / 100:.2f}")
        etiqueta.setObjectName("ValorAjuste")
        deslizador.valueChanged.connect(lambda v: etiqueta.setText(f"{v / 100:.2f}"))

        caja.addWidget(deslizador)
        caja.addWidget(etiqueta)
        return caja, deslizador

    def _refrescar_filas_stt(self):
        """Los ajustes de Whisper no pintan nada si el motor elegido es Google."""
        es_whisper = self.combo_motor_stt.currentData() == "whisper"
        self.fila_whisper_modelo.setEnabled(es_whisper)
        self.fila_whisper_computo.setEnabled(es_whisper)

    def _refrescar_filas_palabra(self):
        """Igual con la palabra clave: sin puerta, sus tres ajustes sobran."""
        activa = self.check_palabra_clave.isChecked()
        for fila in (self.fila_palabra_modelo, self.fila_palabra_umbral,
                     self.fila_palabra_vad):
            fila.setEnabled(activa)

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
                self.ruido_medido.emit(
                    VoiceEngine.medir_ruido_ambiente(indice), "")
            except Exception as e:
                self.ruido_medido.emit(-1.0, str(e))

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
                self.eco_medido.emit(resultado["eco"],
                                     float(resultado["propuesto"]), "")
            except Exception as e:
                self.eco_medido.emit(-1.0, -1.0, str(e))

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
        try:
            voces = VoiceEngine.listar_voces()
            actual = self.combo_voz.currentText()
            self.combo_voz.clear()
            self.combo_voz.addItems(voces)
            if actual in voces:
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

            # Guardamos los valores actuales para restaurarlos tras la prueba
            previos = (motor.voz_neuronal, motor.tts_rate, motor.tts_volume, motor.habilitada)
            motor.voz_neuronal = self.combo_voz.currentText()
            motor.tts_rate = self.rate_slider.value()
            motor.tts_volume = self.vol_slider.value()
            motor.habilitada = True

            def reproducir():
                try:
                    motor.speak_blocking("Hola Arquitecto. Así es como sueno con estos ajustes.")
                finally:
                    motor.voz_neuronal, motor.tts_rate, motor.tts_volume, motor.habilitada = previos

            threading.Thread(target=reproducir, daemon=True).start()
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
        secrets_path = os.path.join(os.getcwd(), "iot_secrets.json")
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
        botones_iot.setStyleSheet("background: transparent;")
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

    def _separador(self, titulo):
        etiqueta = QLabel(titulo)
        # El color sale de la paleta activa: antes estaba el cian quemado en
        # el código y chocaba con cualquier paleta que no fuera la de KALIX.
        senal = getattr(self, "paleta", kalix_paletas.obtener(None))["senal"]
        etiqueta.setStyleSheet(
            f"font-weight: 600; color: {senal}; margin-top: 12px;"
            f" border-top: 1px solid rgba(255,255,255,0.10); padding-top: 10px;"
        )
        return etiqueta

    # =======================================================
    # PREVISUALIZACIÓN EN VIVO Y SU VUELTA ATRÁS
    # =======================================================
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
        self.main_window.setWindowOpacity(value / 100.0)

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

    def _choose_bg_image(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Seleccionar Fondo", "", "Imágenes (*.png *.jpg *.jpeg *.bmp *.webp)"
        )
        if path:
            self.current_bg_path = path
            self.btn_bg.setText(f"🖼️ {os.path.basename(path)}")
            self.btn_bg.setToolTip(path)
            self._refrescar_previa()

    def _clear_bg_image(self):
        self.current_bg_path = ""
        self.btn_bg.setText("🖼️ Buscar imagen...")
        self.btn_bg.setToolTip("Ninguna imagen de fondo seleccionada")
        self._refrescar_previa()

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

    def _parse_rgb_string(self, rgb_str):
        """Convierte 'R, G, B' (formato guardado en config) a QColor."""
        try:
            r, g, b = [int(x.strip()) for x in rgb_str.split(",")]
            return QColor(r, g, b)
        except Exception:
            return QColor(30, 30, 46)

    def _refrescar_swatches_color(self):
        """Pinta cada botón con el color que representa, para dar feedback visual."""
        self.btn_color_panel.setStyleSheet(f"background-color: rgb({self.current_panel_rgb}); color: white; padding: 6px;")
        self.btn_color_texto.setStyleSheet(f"background-color: {self.current_text_color}; color: black; padding: 6px;")
        self.btn_color_acento.setStyleSheet(f"background-color: {self.current_accent_color}; color: black; padding: 6px;")

    def _choose_panel_color(self):
        color = QColorDialog.getColor(self._parse_rgb_string(self.current_panel_rgb), self, "Color de Paneles")
        if color.isValid():
            self.current_panel_rgb = f"{color.red()}, {color.green()}, {color.blue()}"
            self._refrescar_swatches_color()

    def _choose_text_color(self):
        color = QColorDialog.getColor(QColor(self.current_text_color), self, "Color de Texto")
        if color.isValid():
            self.current_text_color = color.name()
            self._refrescar_swatches_color()

    def _choose_accent_color(self):
        color = QColorDialog.getColor(QColor(self.current_accent_color), self, "Color de Acento")
        if color.isValid():
            self.current_accent_color = color.name()
            self._refrescar_swatches_color()

    # =======================================================
    # ↺ RESTABLECER VALORES DE FÁBRICA
    # =======================================================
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
        indice = self.combo_fondo_modo.findData(gui["fondo_modo"])
        if indice >= 0:
            self.combo_fondo_modo.setCurrentIndex(indice)
        self.tam_slider.setValue(int(gui["espectro_tam"]))

        self.current_panel_rgb = gui["panel_rgb"]
        self.current_text_color = gui["text_color"]
        self.current_accent_color = gui["accent_color"]
        self._refrescar_swatches_color()
        self._clear_bg_image()

    def _restablecer_ia(self):
        ia = self.config.defaults("IA")

        posicion = self.combo_proveedor.findData(ia["provider"])
        if posicion >= 0:
            self.combo_proveedor.setCurrentIndex(posicion)

        self.check_fallback.setChecked(ia["auto_fallback"])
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
        self.combo_modelo_gemini.setCurrentText(self.MODELOS_GEMINI[0])
        self.combo_modelo_openrouter.setCurrentText(self.MODELOS_OPENROUTER[0])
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

        self.check_palabra_clave.setChecked(voz["palabra_clave_activa"])
        self.combo_palabra_modelo.setCurrentText(voz["palabra_clave_modelo"])
        self.slider_palabra_umbral.setValue(int(round(voz["palabra_clave_umbral"] * 100)))
        self.slider_palabra_vad.setValue(int(round(voz["palabra_clave_vad"] * 100)))

        self._refrescar_filas_stt()
        self._refrescar_filas_palabra()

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

        self.config.set_many({
            "GUI": {
                "theme": self.combo_tema.currentText(),
                "opacity": self.op_slider.value() / 100.0,
                "panel_alpha": self.alpha_slider.value() / 100.0,
                "bg_image": self.current_bg_path,
                "panel_rgb": self.current_panel_rgb,
                "text_color": self.current_text_color,
                "accent_color": self.current_accent_color,
                "paleta": self.combo_paleta.currentData(),
                "espectro_forma": self.combo_espectro.currentData(),
                "espectro_tam": self.tam_slider.value(),
                "texto_anim": self.combo_texto.currentData(),
                "movimiento": self.combo_movimiento.currentData(),
                "densidad": self.combo_densidad.currentData(),
                "tinte_estado": self.check_tinte.isChecked(),
                "fondo_modo": self.combo_fondo_modo.currentData(),
            },
            "Overlay": {
                "opacity": self.overlay_slider.value() / 100.0,
                "show_on_startup": self.check_hud_inicio.isChecked(),
                "always_on_top": self.check_hud_encima.isChecked(),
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
                # FASE 8.4 y 8.5. Ninguno entra en _snapshot_reinicio() porque
                # aplicar_config() los aplica en caliente: suelta el modelo de
                # Whisper si cambió y rehace el detector de palabra clave.
                "motor_stt": self.combo_motor_stt.currentData(),
                "whisper_modelo": self.combo_whisper_modelo.currentText(),
                "whisper_computo": self.combo_whisper_computo.currentData(),
                "palabra_clave_activa": self.check_palabra_clave.isChecked(),
                "palabra_clave_modelo": self.combo_palabra_modelo.currentText().strip() or "hey_jarvis",
                "palabra_clave_umbral": self.slider_palabra_umbral.value() / 100.0,
                "palabra_clave_vad": self.slider_palabra_vad.value() / 100.0,
            },
            "IA": {
                "provider": self.combo_proveedor.currentData(),
                "auto_fallback": self.check_fallback.isChecked(),
                "save_history": self.check_historial.isChecked(),
                "memory_top_k": self.spin_memoria.value(),
                # FASE 8.6. No entra en _snapshot_reinicio(): el router
                # la aplica en caliente desde _aplicar_en_caliente().
                # El texto se guarda aunque esté seleccionada otra
                # personalidad, para no perderlo al ir y volver.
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
            },
        })

        # --- 2. Claves secretas al .env ---
        env_path = find_dotenv()
        if not env_path:
            env_path = os.path.join(os.getcwd(), ".env")
            open(env_path, "a").close()

        proveedor = self.combo_proveedor.currentData()
        modelo_principal = {
            "gemini": self.combo_modelo_gemini.currentText(),
            "openrouter": self.combo_modelo_openrouter.currentText(),
            "ollama": self.combo_modelo_ollama.currentText(),
        }.get(proveedor, self.combo_modelo_gemini.currentText())

        for clave, valor in [
            ("GEMINI_API_KEY", self.input_gemini.text().strip()),
            ("OPENROUTER_API_KEY", self.input_openrouter.text().strip()),
            ("OPENROUTER_MODEL", self.combo_modelo_openrouter.currentText().strip()),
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
                print(f"[SETTINGS] ⚠️ No pude guardar {clave}: {e}")

        # --- 3. Aplicar en caliente lo que no necesita reinicio ---
        aplicados = self._aplicar_en_caliente()

        # --- 4. ¿Queda algo que solo entra en vigor al arrancar? ---
        estado_nuevo = self._snapshot_reinicio()
        estado_nuevo["provider"] = proveedor
        pendientes = [
            clave for clave, valor in estado_nuevo.items()
            if self._estado_inicial_reinicio.get(clave) != valor
        ]

        if not pendientes:
            QMessageBox.information(
                self, "KALIX - Configuración",
                f"Preferencias guardadas.\n\n{aplicados}\n\nNo hace falta reiniciar."
            )
            self.accept()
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

        self.accept()  # cerramos el panel antes de bajar el telón
        reiniciar = getattr(self.main_window, "reiniciar_kalix", None)
        if reiniciar is None:
            QMessageBox.warning(
                self, "KALIX", "Esta versión de la ventana principal no sabe reiniciarse sola."
            )
            return

        if reiniciar() is False:
            QMessageBox.critical(
                self, "KALIX - Reinicio fallido",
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

        # Apariencia: colores, transparencia y papel tapiz, sin reiniciar
        aplicar_visual = getattr(self.main_window, "aplicar_config_visual", None)
        if aplicar_visual is not None:
            try:
                aplicar_visual()
                aplicados.append("colores y fondo")
            except Exception as e:
                print(f"[SETTINGS] ⚠️ Apariencia no aplicada en caliente: {e}")

        # Voz (voz, velocidad, volumen, micrófono, on/off)
        if neural is not None and hasattr(neural, "voice"):
            try:
                neural.voice.aplicar_config(self.config)
                aplicados.append("voz")
            except Exception as e:
                print(f"[SETTINGS] ⚠️ Voz no aplicada en caliente: {e}")

        # Personalidad (FASE 8.6). El router relee la configuración y, si
        # hace falta, rehace la sesión de Gemini. Solo se anuncia si cambió
        # de verdad: decir "aplicado: personalidad" cada vez que se guarda
        # cualquier cosa acaba significando nada.
        if neural is not None and hasattr(neural, "brain"):
            try:
                if neural.brain.aplicar_personalidad(self.config):
                    aplicados.append("personalidad")
            except Exception as e:
                print(f"[SETTINGS] ⚠️ Personalidad no aplicada en caliente: {e}")

        # Carpeta de descargas
        if neural is not None and hasattr(neural, "media_downloader"):
            try:
                neural.media_downloader.set_carpeta_descargas(self.current_download_folder)
                aplicados.append("carpeta de descargas")
            except Exception as e:
                print(f"[SETTINGS] ⚠️ Carpeta de descargas no aplicada: {e}")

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

        # Freno de emergencia. Se remonta aquí y no en el reinicio porque el
        # atajo se monta una sola vez al arrancar la ventana: sin esto, la
        # combinación nueva se guardaba y no la vigilaba nadie, mientras el
        # panel anunciaba que no hacía falta reiniciar.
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
            destino = os.path.join(os.getcwd(), "credentials.json")
            shutil.copy(path, destino)

            token_path = os.path.join(os.getcwd(), "token.json")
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
        if os.path.exists(os.path.join(os.getcwd(), "token.json")):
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
        self.btn_conectar_google.setText("Esperando autorización en el navegador...")

        exito, mensaje = google.reautorizar()

        self.btn_conectar_google.setEnabled(True)
        self.btn_conectar_google.setText("🔐 Conectar / reautorizar cuenta de Google")
        self.lbl_estado_google.setText(self._texto_estado_google())

        if exito:
            QMessageBox.information(self, "Google", mensaje)
        else:
            QMessageBox.warning(self, "Google", mensaje)

    def _open_iot_config(self):
        """Abre iot_devices.json en el editor del sistema para que el usuario lo edite."""
        config_path = os.path.join(os.getcwd(), "iot_devices.json")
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

        secrets_path = os.path.join(os.getcwd(), "iot_secrets.json")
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
