import json
import math
import os
import shutil
import threading

from dotenv import set_key, find_dotenv, load_dotenv
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QSlider, QComboBox, QPushButton, QMessageBox, QFileDialog, QColorDialog,
    QWidget, QLineEdit, QCheckBox, QSpinBox, QTextEdit,
    QScrollArea, QFrame,
)
from PyQt6.QtCore import Qt, pyqtSignal, QRectF, QPointF
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap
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
    """
    Miniatura viva de la ventana de KALIX dentro de los ajustes.

    Pinta el papel tapiz real con dos paneles de cristal encima, usando la
    paleta y la opacidad que están seleccionadas EN ESE MOMENTO. Así se ve
    cómo va a quedar antes de guardar, sin tener que cerrar el panel.
    """

    def __init__(self, parent=None, isla=False):
        super().__init__(parent)
        self.isla = isla
        self.paleta = kalix_paletas.obtener(None)
        self.alfa = 0.62
        self.ruta_fondo = ""
        self._pixmap = QPixmap()
        self._escalado = QPixmap()
        self.setMinimumHeight(132)
        fondo_transparente(self)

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
        recorte = QPainterPath()
        recorte.addRoundedRect(caja, 12, 12)
        pintor.setClipPath(recorte)
        pintor.fillRect(caja, QColor(p["mate"]))
        if not self._pixmap.isNull():
            if self._escalado.size() != self.size():
                self._escalado = self._pixmap.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                                    Qt.TransformationMode.SmoothTransformation)
            pintor.setOpacity(0.7)
            pintor.drawPixmap(int((self.width() - self._escalado.width()) / 2),
                               int((self.height() - self._escalado.height()) / 2), self._escalado)
            pintor.setOpacity(1)
        if self.isla:
            from disenos.isla.tema import pintar_tarjeta_luz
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
            # Mini muesca Dynamic Island con ojos brillantes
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
            # Dos mini-tarjetas bento inferiores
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
            return
        pintor.scale(self.width() / 250, self.height() / 112)
        pintor.setPen(Qt.PenStyle.NoPen)
        r, g, b = p["vidrio"]
        pintor.setBrush(QColor(r, g, b, int(self.alfa * 255)))
        pintor.drawRoundedRect(QRectF(4, 4, 242, 104), 10, 10)
        pintor.setPen(QPen(QColor(p.get("borde", p["superficie"])), 1))
        pintor.drawLine(QPointF(47, 14), QPointF(47, 98))
        pintor.setPen(Qt.PenStyle.NoPen)
        for i in range(4):
            pintor.setBrush(QColor(p["senal"] if i == 0 else p["texto_tenue_solido"]))
            pintor.drawRoundedRect(QRectF(14, 25 + i * 17, 22 if i == 0 else 16, 2), 1, 1)
        fuente = pintor.font()
        fuente.setFamily("Segoe UI")
        fuente.setPixelSize(8)
        pintor.setFont(fuente)
        pintor.setPen(QColor(p["texto_tenue_solido"]))
        pintor.drawText(QRectF(62, 17, 130, 12), Qt.AlignmentFlag.AlignLeft, "KALIX / TU ESPACIO")
        fuente.setFamily("Georgia")
        fuente.setPixelSize(15)
        pintor.setFont(fuente)
        pintor.setPen(QColor(p["texto"]))
        pintor.drawText(QRectF(62, 35, 110, 22), Qt.AlignmentFlag.AlignLeft, "Tu espacio.")
        pintor.setPen(Qt.PenStyle.NoPen)
        radio = 20
        for i in range(90):
            y = 1 - (i + 0.5) / 45
            r = math.sqrt(max(0, 1 - y * y))
            a = i * math.pi * (3 - math.sqrt(5))
            color = QColor(p["segundo"] if i % 5 == 0 else p["senal"])
            color.setAlphaF(0.4 + (math.sin(a) + 1) * 0.2)
            pintor.setBrush(color)
            pintor.drawEllipse(QPointF(211 + r * math.cos(a) * radio, 60 + y * radio), 0.8, 0.8)
        pintor.setBrush(QColor(p["superficie"]))
        pintor.drawRoundedRect(QRectF(62, 82, 164, 11), 5, 5)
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
    operacion_finalizada = pyqtSignal(object, object, object)

    PROVEEDORES = [
        ("gemini_cli", "Gemini CLI + Antigravity (Google AI Pro)"),
        ("agy_cli", "Antigravity CLI (modo agente directo)"),
        ("ollama", "Ollama (local, sin internet)"),
        ("gemini", "Gemini API (clave en .env)"),
        ("openai", "OpenAI API (clave en .env, opcional)"),
    ]

    ESFUERZOS_AGY = [
        ("low", "Bajo (más rápido)"),
        ("medium", "Medio (equilibrado)"),
        ("high", "Alto (tareas complejas)"),
    ]

    MODELOS_GEMINI = [
        "gemini-2.5-flash",
        "gemini-2.5-pro",
        "gemini-2.0-flash",
    ]

    MODELOS_OPENAI = ["gpt-6-luna", "gpt-6.1-sol", "gpt-6-astra"]

    def __init__(self, main_window):
        super().__init__()
        self.main_window = main_window
        self.en_isla = getattr(main_window, "modo_isla", False) is True
        self.config = ConfigManager()
        self.operacion_finalizada.connect(self._finalizar_operacion)
        self._panel_cerrado = False
        self.finished.connect(self._cerrar_consultas)

        self.setWindowTitle("Kalix · Preferencias")
        self.setObjectName("PreferenciasMateria")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setMinimumSize(*((650, 355) if self.en_isla else (860, 640)))
        self.resize(1040, 800)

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
            "provider": self.config.get("IA", "provider") or "openai",
            "gemini_key": os.getenv("GEMINI_API_KEY", ""),
            "gemini_model": os.getenv("GEMINI_MODEL", ""),
            "openai_key": os.getenv("OPENAI_API_KEY", ""),
            "openai_model": os.getenv("OPENAI_MODEL", ""),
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
        """
        Riel de secciones a la izquierda y una página por sección a la derecha.

        Antes eran cinco pestañas apretadas arriba; con el riel cada sección
        tiene sitio para su nombre y una línea que explica qué hay dentro.
        """
        self.paleta = kalix_paletas.obtener(self.config.get("GUI", "paleta"))

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)

        # Cabecera editorial y navegación horizontal: toda la anchura queda
        # disponible para leer ajustes y comparar sus controles.
        self.cabecera = QFrame()
        self.cabecera.setObjectName("CabeceraAjustes")
        cabecera_h = QHBoxLayout(self.cabecera)
        cabecera_h.setContentsMargins(30, 24, 30, 14)
        cabecera_h.setSpacing(24)
        cab_v = QVBoxLayout()
        cab_v.setSpacing(9)
        self.lbl_secciones = QLabel("KALIX / PREFERENCIAS")
        self.lbl_secciones.setProperty("papel", "ceja")
        cab_v.addWidget(self.lbl_secciones)
        self.lbl_titulo_seccion = QLabel("A tu manera.")
        self.lbl_titulo_seccion.setObjectName("TituloSeccion")
        cab_v.addWidget(self.lbl_titulo_seccion)
        self.lbl_sub_seccion = QLabel(self.SECCIONES[0][2])
        self.lbl_sub_seccion.setObjectName("SubSeccion")
        self.lbl_sub_seccion.setWordWrap(True)
        cab_v.addWidget(self.lbl_sub_seccion)
        cabecera_h.addLayout(cab_v, 1)
        if self.en_isla:
            medio = QHBoxLayout()
            medio.setContentsMargins(6, 4, 6, 0)
            medio.setSpacing(4)
            raiz.addLayout(medio, 1)
            columna = QVBoxLayout()
            columna.setSpacing(0)
            columna.addWidget(self.cabecera)
            cabecera_h.setContentsMargins(12, 8, 10, 8)
            cab_v.setSpacing(2)
            self.lbl_secciones.hide()
        else:
            raiz.addWidget(self.cabecera)

        # ---------- riel ----------
        self.riel = QFrame()
        self.riel.setObjectName("RielAjustes")
        riel_v = QVBoxLayout(self.riel) if self.en_isla else QHBoxLayout(self.riel)
        if self.en_isla:
            self.riel.setFixedWidth(174)
            riel_v.setContentsMargins(8, 10, 8, 8)
            riel_v.setSpacing(4)
            rotulo = QLabel("Preferencias")
            rotulo.setObjectName("TituloRiel")
            riel_v.addWidget(rotulo)
        else:
            riel_v.setContentsMargins(30, 0, 30, 15)
            riel_v.setSpacing(8)

        self.botones_seccion = []
        for indice, (icono, nombre, _) in enumerate(self.SECCIONES):
            boton = FilaSeccion(icono, nombre)
            boton.setMinimumHeight(34 if self.en_isla else 40)
            if self.en_isla:
                boton.setFixedHeight(36)
                boton.layout().setContentsMargins(7, 2, 5, 2)
            boton.pulsada.connect(lambda i=indice: self._ir_a_seccion(i))
            riel_v.addWidget(boton, 0 if self.en_isla else 1)
            self.botones_seccion.append(boton)
        if self.en_isla:
            riel_v.addStretch()
            medio.addWidget(self.riel)
            medio.addLayout(columna, 1)
        else:
            raiz.addWidget(self.riel)

        self.paginas = PilaAnimada()
        for pagina in (self._build_visual_tab(), self._build_ia_tab(), self._build_voz_tab(),
                       self._build_sistema_tab(), self._build_servicios_tab()):
            self.paginas.addWidget(self._envolver_scroll(pagina))
        if self.en_isla:
            columna.addWidget(self.paginas, 1)
            riel_v.addWidget(self.previa, alignment=Qt.AlignmentFlag.AlignHCenter)
        else:
            raiz.addWidget(self.paginas, 1)
            cabecera_h.addWidget(self.previa)

        # ---------- pie ----------
        self.pie = QFrame()
        self.pie.setObjectName("PieAjustes")
        pie_h = QHBoxLayout(self.pie)
        pie_h.setContentsMargins(30, 16, 30, 18)
        if self.en_isla:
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
        if self.en_isla:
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
        return self.paleta

    def _ir_a_seccion(self, indice):
        """Cambia de página y actualiza el riel y la cabecera."""
        self.paginas.setCurrentIndex(indice)
        icono, nombre, subtitulo = self.SECCIONES[indice]
        self.lbl_titulo_seccion.setText(("A tu manera.", "Cómo piensa Kalix.", "Una voz cercana.",
                                         "Tú tienes el control.", "Todo en su lugar.")[indice])
        self.lbl_sub_seccion.setText(subtitulo)
        if self.en_isla:
            self.lbl_titulo_seccion.setText(nombre)
            self.previa.setVisible(indice == 0)
        pal_riel = self._paleta_riel()
        for numero, boton in enumerate(self.botones_seccion):
            boton.marcar(numero == indice, pal_riel)

    def _aplicar_estilo_panel(self):
        """Preferencias de Materia: papel continuo, jerarquía editorial y controles comunes."""
        p = self.paleta
        borde = p.get("borde", p["superficie"])
        self.setStyleSheet(controles_materia(p) + f"""
            QDialog#PreferenciasMateria {{ background: {p['lienzo']}; }}
            QFrame#CabeceraAjustes {{ background: transparent; border: none; }}
            QLabel#TituloSeccion {{ font-family: Georgia; font-size: 34px; font-weight: 400; }}
            QLabel#SubSeccion {{ color: {p['texto_tenue_solido']}; font-size: 12px; }}
            QFrame#RielAjustes {{ border: none; border-bottom: 1px solid {borde}; }}
            QFrame#FilaSeccion {{ border: 1px solid transparent; border-radius: 9px; }}
            QFrame#FilaSeccion:hover, QFrame#FilaSeccion:focus {{ background: {p['superficie']}; }}
            QLabel#NombreSeccion {{ color: {p['texto_tenue_solido']}; font-size: 12px; }}
            QFrame#TarjetaAjustes {{ background: {p['mate']}; border: 1px solid {borde}; border-radius: 14px; }}
            QLabel#TituloTarjeta {{ color: {p['senal']}; font-size: 10px; letter-spacing: 1.6px;
                padding: 18px 20px 14px 20px; border-bottom: 1px solid {borde}; }}
            QFrame#FilaAjuste {{ background: transparent; border: none; border-bottom: 1px solid {borde}; }}
            QLabel#EtiquetaAjuste {{ color: {p['texto']}; font-size: 13px; font-weight: 600; }}
            QLabel#AyudaAjuste {{ color: {p['texto_tenue_solido']}; font-size: 11px; }}
            QLabel#ValorAjuste {{ color: {p['senal']}; font-family: Consolas; font-size: 11px; min-width: 42px; }}
            QFrame#PieAjustes {{ background: {p['lienzo']}; border: none; border-top: 1px solid {borde}; }}
            QPushButton#BotonReset {{ background: transparent; color: {p['texto_tenue_solido']}; }}
            QPushButton#BotonGuardar {{ background: {p['senal']}; color: {p['lienzo']}; border: none; font-weight: 600; }}
            QPushButton#BotonAcento {{ background: {p['superficie']}; color: {p['senal']}; }}
        """)
        if self.en_isla:
            self.setStyleSheet(self.styleSheet() + """
                QDialog#PreferenciasMateria, QFrame#PieAjustes {
                    background: #08080a;
                    color: #f5f5f7;
                }
                QFrame#PieAjustes { border-top: 1px solid rgba(255, 255, 255, 0.07); }
                QFrame#RielAjustes {
                    background: transparent;
                    border: none;
                    border-right: 1px solid rgba(255, 255, 255, 0.07);
                    border-radius: 0px;
                }
                QFrame#TarjetaAjustes {
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                        stop:0 #14141c, stop:0.75 #111118, stop:1 #161822);
                    border: 1px solid rgba(255, 255, 255, 0.09);
                    border-radius: 15px;
                }
                QFrame#FilaAjuste { border-bottom: 1px solid rgba(255, 255, 255, 0.06); }
                QLabel#TituloSeccion { font-family: 'Segoe UI'; font-size: 21px; font-weight: 700; color: #ffffff; }
                QLabel#SubSeccion, QLabel#AyudaAjuste, QLabel[papel='ayuda'] { color: #9a9aa8; }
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
        if self.en_isla:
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
        self.previa = VistaPrevia(isla=self.en_isla)
        self.previa.setFixedSize(*((132, 66) if self.en_isla else (250, 112)))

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

        fondo_widget = QWidget()
        fondo_transparente(fondo_widget)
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

        # ---------- tarjeta: HUD ----------
        tarjeta_hud = TarjetaAjustes("Voz y gestos" if self.en_isla else "HUD flotante")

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
            "Intensidad del fondo" if self.en_isla else "Opacidad del HUD",
            "Cambia el fondo de Voz y gestos sin atenuar los controles." if self.en_isla else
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

        tarjeta_mascota = TarjetaAjustes("Mimo · Mascota de escritorio")
        self.check_mascota = QCheckBox("Mostrar la mascota en el escritorio")
        self.check_mascota.setChecked(bool(self.config.get("Mascota", "visible")))
        tarjeta_mascota.agregar_bloque(self.check_mascota)
        self.check_mascota_animada = QCheckBox("Animar la mascota")
        self.check_mascota_animada.setChecked(bool(self.config.get("Mascota", "animada")))
        tarjeta_mascota.agregar_bloque(self.check_mascota_animada)
        self.spin_mascota = QSpinBox()
        self.spin_mascota.setRange(72, 180)
        self.spin_mascota.setSuffix(" px")
        self.spin_mascota.setValue(int(self.config.get("Mascota", "tamano") or 112))
        if getattr(self.main_window, "modo_isla", False):
            self.check_hud_inicio.setText("Mostrar la isla plegada también al iniciar en la bandeja")
            self.check_hud_encima.setText("Mantener la isla sobre las demás ventanas")
            self.check_hud_encima.setToolTip("Se aplica a la isla completa.")
            self.check_mascota.setText("Mostrar a Mimo dentro de la isla")
            tarjeta_mascota.agregar_fila("Tamaño", "Tamaño de Mimo en su panel.", self.spin_mascota)
        else:
            tarjeta_mascota.agregar_fila("Tamaño", "Arrástrala para moverla. Doble clic para abrir Kalix.", self.spin_mascota)
            tarjeta_mascota.agregar_fila("En segundo plano", "Sigue visible al cerrar la ventana de Kalix. "
                                         "Al apagar Kalix también se cierra la mascota.", QLabel("Escritorio"))
        layout.addWidget(tarjeta_mascota)

        # ---------- tarjeta: colores heredados ----------
        tarjeta_legado = TarjetaAjustes("Colores sueltos (heredados)")
        colores_widget = QWidget()
        fondo_transparente(colores_widget)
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
        indice = self.combo_proveedor.findData(self.config.get("IA", "provider") or "gemini_cli")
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

        # ---------- CLIs de Google AI Pro (sin costo extra de API) ----------
        tarjeta_cli = TarjetaAjustes("CLIs de Google AI Pro (Gemini + Antigravity)")
        self.combo_effort_agy = QComboBox()
        for valor, etiqueta in self.ESFUERZOS_AGY:
            self.combo_effort_agy.addItem(etiqueta, valor)
        idx_eff = self.combo_effort_agy.findData(self.config.get("IA", "agy_effort") or "low")
        if idx_eff >= 0:
            self.combo_effort_agy.setCurrentIndex(idx_eff)
        tarjeta_cli.agregar_fila(
            "Esfuerzo de Antigravity",
            "Nivel de razonamiento cuando KALIX programa o crea documentos.",
            self.combo_effort_agy,
        )

        self.input_agy_model = QLineEdit()
        self.input_agy_model.setText(self.config.get("IA", "agy_model") or "")
        self.input_agy_model.setPlaceholderText("Automático (recomendado)")
        tarjeta_cli.agregar_fila(
            "Modelo de Antigravity",
            "Déjalo vacío para usar el modelo predeterminado de agy.",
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

        self.btn_verificar_clis = QPushButton("Verificar CLIs instalados")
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
        modelo_actual = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        self.combo_modelo_gemini.setCurrentText(
            modelo_actual if modelo_actual.startswith("gemini") else "gemini-2.5-flash"
        )
        tarjeta_gemini.agregar_fila("Modelo", "Tareas sencillas y respaldo si OpenAI falla o alcanza un límite externo.", self.combo_modelo_gemini)
        layout.addWidget(tarjeta_gemini)

        # ---------- openai ----------
        tarjeta_ai = TarjetaAjustes("OpenAI · cerebro principal")
        self.input_openai = QLineEdit(os.getenv("OPENAI_API_KEY", ""))
        self.input_openai.setEchoMode(QLineEdit.EchoMode.PasswordEchoOnEdit)
        self.input_openai.setPlaceholderText("sk-...")
        tarjeta_ai.agregar_fila("Clave de API", "Se guarda en .env. La API se factura por separado.", self.input_openai)
        self.combo_modelo_openai = QComboBox()
        self.combo_modelo_openai.addItems(self.MODELOS_OPENAI)
        self.combo_modelo_openai.setCurrentText(os.getenv("OPENAI_MODEL", "gpt-6-luna"))
        tarjeta_ai.agregar_fila("Modelo", "Luna es el modelo económico de la captura; Sol y Astra cuestan más.", self.combo_modelo_openai)
        self.check_gemini_simple = QCheckBox("Enviar saludos, textos breves y tareas sencillas identificadas a Gemini")
        self.check_gemini_simple.setChecked(bool(self.config.get("IA", "gemini_simple", True)))
        tarjeta_ai.agregar_bloque(self.check_gemini_simple)
        layout.addWidget(tarjeta_ai)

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
        g = estado.get("gemini_cli", {})
        a = estado.get("agy_cli", {})
        msg = (
            f"Gemini CLI: {'Disponible' if g.get('disponible') else 'No encontrado'}\n"
            f"  {g.get('ruta') or 'Instalar con: npm.cmd install -g @google/gemini-cli'}\n\n"
            f"Antigravity CLI (agy): {'Disponible' if a.get('disponible') else 'No encontrado'}\n"
            f"  {a.get('ruta') or 'No detectado en el PATH'}"
        )
        QMessageBox.information(self, "Estado de los CLIs de IA", msg)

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

        self.combo_motor_stt.currentIndexChanged.connect(self._refrescar_filas_stt)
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

        self._refrescar_filas_stt()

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
        # Mantener disponibles modelo y precisión también con Google, porque
        # definen el respaldo local de Whisper cuando no hay internet.
        self.fila_whisper_modelo.setEnabled(True)
        self.fila_whisper_computo.setEnabled(True)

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
        self.combo_modelo_openai.setCurrentText(self.MODELOS_OPENAI[0])
        self.check_gemini_simple.setChecked(ia["gemini_simple"])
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

        self._refrescar_filas_stt()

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
                # Reconocimiento en caliente; la palabra queda retirada.
                "motor_stt": self.combo_motor_stt.currentData(),
                "whisper_modelo": self.combo_whisper_modelo.currentText(),
                "whisper_computo": self.combo_whisper_computo.currentData(),
                "palabra_clave_activa": False,
                "palabra_clave_modelo": "",
            },
            "IA": {
                "provider": self.combo_proveedor.currentData(),
                "agy_effort": (self.combo_effort_agy.currentData()
                               if hasattr(self, "combo_effort_agy") else self.config.get("IA", "agy_effort") or "low"),
                "agy_model": (self.input_agy_model.text().strip()
                              if hasattr(self, "input_agy_model") else self.config.get("IA", "agy_model") or ""),
                "gemini_simple": self.check_gemini_simple.isChecked(),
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

        proveedor = self.combo_proveedor.currentData()
        modelo_principal = {
            "gemini": self.combo_modelo_gemini.currentText(),
            "openai": self.combo_modelo_openai.currentText(),
            "ollama": self.combo_modelo_ollama.currentText(),
        }.get(proveedor, self.combo_modelo_gemini.currentText())

        fallos_claves = []
        for clave, valor in [
            ("GEMINI_API_KEY", self.input_gemini.text().strip()),
            ("GEMINI_MODEL", self.combo_modelo_gemini.currentText().strip()),
            ("OPENAI_API_KEY", self.input_openai.text().strip()),
            ("OPENAI_MODEL", self.combo_modelo_openai.currentText().strip()),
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
        pendientes = [
            clave for clave, valor in estado_nuevo.items()
            if self._estado_inicial_reinicio.get(clave) != valor
        ]

        if not pendientes:
            self.accept()
            isla = getattr(self.main_window, "isla", None)
            if isla is not None:
                isla.notify("Ajustes guardados")
            else:
                self.main_window.statusBar().showMessage("Ajustes guardados", 3000)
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
        self.btn_conectar_google.setText("Esperando autorización en el navegador...")

        return self._en_segundo_plano(google.reautorizar, self._mostrar_conexion_google)

    def _mostrar_conexion_google(self, resultado, error):
        exito, mensaje = resultado if not error else (False, error)

        self.btn_conectar_google.setEnabled(True)
        self.btn_conectar_google.setText("🔐 Conectar / reautorizar cuenta de Google")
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
