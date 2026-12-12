from PyQt6.QtCore import Qt, QTimer, QPropertyAnimation, QEasingCurve, QRectF, QSize, pyqtSignal
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QProgressBar,
    QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

import kalix_console  # noqa: F401  (blinda los print() con emoji en consolas cp1252)
import kalix_paletas


def _resolver_estilo_aviso(title, icon="", description=""):
    """Devuelve (color_hex, nombre_icono_vector) acorde a Obsidiana Kalix."""
    titulo = (title or "").lower()
    desc = (description or "").lower()
    ico = (icon or "").strip()

    # Estados terminales o críticos mandan sobre el tema de la categoría
    if ico in ("❌", "🛑") or "error:" in desc or "cancelado" in desc or "freno" in titulo:
        return "#e06c75", "silencio"
    if ico == "⚠️" or "alerta" in titulo or "seguridad" in titulo:
        return "#e69f45", "confirmaciones"
    if ico in ("✅", "✓") or "complet" in desc or "listo" in titulo:
        return "#4fd18b", "encargos"

    if "agente" in titulo or "devagent" in titulo or "piloto" in titulo or ico == "🤖":
        return "#e69f45", "brillo"
    if "descarga" in titulo:
        return "#5ec4a8", "descargas"
    if "spotify" in titulo or ico == "🎵":
        return "#4fd18b", "musica"
    if "youtube" in titulo or ico == "▶️":
        return "#e06c75", "musica"
    if "gmail" in titulo or "correo" in titulo or ico == "📧":
        return "#68a4df", "bandeja"
    if "calendar" in titulo:
        return "#5eb6ff", "reloj"
    if "drive" in titulo or "archivo" in titulo:
        return "#5ec4a8", "archivos"
    if "búsqueda" in titulo or "busqueda" in titulo:
        return "#5eb6ff", "buscar"
    if "captura" in titulo or ico == "📸":
        return "#5eb6ff", "captura"
    if "tarea" in titulo or ico == "🧩":
        return "#e69f45", "encargos"
    if any(k in titulo for k in ("hipocampo", "estudiante", "rgb")) or ico in ("🧠", "🎓", "🎨"):
        return "#8e7ce6", "espacio"
    return "#5eb6ff", "espacio"


class DynamicWidget(QFrame):
    """
    Aviso emergente de KALIX en la isla (estética Obsidiana Kalix: cristal oscuro
    #121218, luz ambiental semántica, icono vectorial, píldora de curso y cierre).
    """

    cambio_layout = pyqtSignal()

    def __init__(self, title, description, icon="⚡", duration_ms=5000,
                 paleta=None, parent=None, modo_isla=True):
        super().__init__(parent)
        self.setObjectName("DynamicWidget")
        self.paleta = paleta or kalix_paletas.obtener(None)
        self.modo_isla = True
        self._titulo_texto = title or ""
        self._icono_texto = icon or "⚡"
        self._en_curso = duration_ms == 0
        self._acento_hex, self._icono_vector = _resolver_estilo_aviso(
            self._titulo_texto, self._icono_texto, description
        )
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setAutoFillBackground(False)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 9, 10, 9)
        layout.setSpacing(10)

        # --- icono dentro de su cápsula ---
        self.marco_icono = QFrame()
        self.marco_icono.setObjectName("DiscoIcono")
        self.marco_icono.setFixedSize(30, 30)
        icono_caja = QHBoxLayout(self.marco_icono)
        icono_caja.setContentsMargins(0, 0, 0, 0)

        self.lbl_icon = QLabel(self._icono_texto, self.marco_icono)
        self.lbl_icon.setObjectName("IconoAviso")
        self.lbl_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_icon.hide()

        self._lbl_icono_vector = QLabel()
        self._lbl_icono_vector.setObjectName("IconoVectorAviso")
        self._lbl_icono_vector.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_icono_vector.setStyleSheet("background: transparent; border: none;")
        icono_caja.addWidget(self._lbl_icono_vector)

        layout.addWidget(self.marco_icono, 0, Qt.AlignmentFlag.AlignVCenter)

        texto = QVBoxLayout()
        texto.setContentsMargins(0, 0, 0, 0)
        texto.setSpacing(2)

        self.lbl_title = QLabel(self._titulo_texto)
        self.lbl_title.setObjectName("TituloAviso")
        self.lbl_title.setMinimumWidth(0)

        cabecera = QHBoxLayout()
        cabecera.setContentsMargins(0, 0, 0, 0)
        cabecera.setSpacing(7)
        cabecera.addWidget(self.lbl_title)

        self.badge_vivo = QLabel("●  EN CURSO")
        self.badge_vivo.setObjectName("BadgeCursoAviso")
        self.badge_vivo.setVisible(self._en_curso)
        cabecera.addWidget(self.badge_vivo)
        cabecera.addStretch(1)
        texto.addLayout(cabecera)

        self.lbl_desc = QLabel(description)
        self.lbl_desc.setObjectName("DescAviso")
        self.lbl_desc.setWordWrap(True)
        self.lbl_desc.setMinimumWidth(0)
        self.lbl_desc.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(4)
        self.progress_bar.hide()

        texto.addWidget(self.lbl_desc)
        texto.addWidget(self.progress_bar)
        layout.addLayout(texto, 1)

        self.btn_cerrar = QPushButton("×")
        self.btn_cerrar.setObjectName("CerrarAviso")
        self.btn_cerrar.setFixedSize(22, 22)
        self.btn_cerrar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cerrar.setToolTip("Cerrar aviso")
        self.btn_cerrar.clicked.connect(self.fade_out_and_close)
        layout.addWidget(self.btn_cerrar, 0, Qt.AlignmentFlag.AlignTop)

        self.aplicar_paleta(self.paleta)

        # --- entrada: crece y se funde, como las tarjetas de la conversación ---
        self.opacity_effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.opacity_effect)

        self.anim = QPropertyAnimation(self.opacity_effect, b"opacity", self)
        self.anim.setDuration(205)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._cerrando = False
        self._eliminando = False
        self.anim.finished.connect(self._al_terminar_animacion)

        self._crecer = QPropertyAnimation(self, b"maximumHeight", self)
        self._crecer.setDuration(205)
        self._crecer.setStartValue(0)
        self._crecer.setEndValue(max(self.sizeHint().height(), 50))
        self._crecer.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._crecer.finished.connect(self._al_terminar_crecer)

        self.anim.start()
        self._crecer.start()

        # --- auto destrucción ---
        # Timer propio (no QTimer.singleShot suelto) para poder reiniciarlo
        # cuando el widget se actualiza en lugar de crear uno nuevo apilado.
        self._auto_close_timer = QTimer(self)
        self._auto_close_timer.setSingleShot(True)
        self._auto_close_timer.timeout.connect(self.fade_out_and_close)
        if duration_ms > 0:
            self._auto_close_timer.start(duration_ms)

    def _al_terminar_crecer(self):
        if self._cerrando:
            return
        self.setMaximumHeight(16777215)
        self.updateGeometry()
        if self.parentWidget() is not None:
            self.parentWidget().updateGeometry()
        self.cambio_layout.emit()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect()).adjusted(0.6, 0.6, -0.6, -0.6)
        shape = QPainterPath()
        shape.addRoundedRect(box, 13.0, 13.0)
        p.setClipPath(shape)

        # Base Obsidiana idéntica a TarjetaLuz
        p.fillPath(shape, QColor("#121218"))

        # Resplandor ambiental semántico suave desde la izquierda y el borde inferior
        acento = QColor(self._acento_hex)
        glow_h = QLinearGradient(box.topLeft(), box.topRight())
        c0 = QColor(acento)
        c0.setAlpha(36)
        c1 = QColor(acento)
        c1.setAlpha(11)
        c2 = QColor(acento)
        c2.setAlpha(0)
        glow_h.setColorAt(0.0, c0)
        glow_h.setColorAt(0.42, c1)
        glow_h.setColorAt(1.0, c2)
        p.fillPath(shape, glow_h)

        glow_v = QLinearGradient(box.topLeft(), box.bottomLeft())
        v0 = QColor(acento)
        v0.setAlpha(0)
        v1 = QColor(acento)
        v1.setAlpha(24)
        glow_v.setColorAt(0.45, v0)
        glow_v.setColorAt(1.0, v1)
        p.fillPath(shape, glow_v)

        # Brillo superior sutil de cristal oscuro
        sheen = QLinearGradient(box.topLeft(), box.topLeft() + (box.bottomLeft() - box.topLeft()) * 0.28)
        sheen.setColorAt(0.0, QColor(255, 255, 255, 10))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillPath(shape, sheen)

        p.setClipping(False)
        p.setBrush(Qt.BrushStyle.NoBrush)
        borde = QColor(acento)
        borde.setAlpha(58)
        p.setPen(QPen(borde, 1.0))
        p.drawPath(shape)
        p.end()

    # ==========================================================
    # 🎨 PALETA
    # ==========================================================
    def aplicar_paleta(self, paleta):
        """Viste el aviso con estética Obsidiana de la isla."""
        self.paleta = paleta or self.paleta
        ui = "'Segoe UI Variable Text', 'Segoe UI', sans-serif"
        mono = "'Consolas', 'Cascadia Mono', monospace"

        acento = self._acento_hex
        acento_claro = QColor(acento).lighter(135).name()
        from disenos.isla.tema import icono_vector
        pix = icono_vector(self._icono_vector, acento_claro, tam=15, grosor=1.75).pixmap(QSize(15, 15))
        self._lbl_icono_vector.setPixmap(pix)

        self.setStyleSheet(f"""
            QFrame#DynamicWidget {{
                background: transparent;
                border: none;
            }}
            QFrame#DiscoIcono {{
                background: {kalix_paletas.rgba(acento, 0.14)};
                border: 1px solid {kalix_paletas.rgba(acento, 0.30)};
                border-radius: 9px;
            }}
            QLabel#TituloAviso {{
                color: #f5f5f7;
                font-family: {ui};
                font-size: 12px;
                font-weight: 600;
                background: transparent;
                border: none;
            }}
            QLabel#BadgeCursoAviso {{
                color: {acento_claro};
                background: {kalix_paletas.rgba(acento, 0.14)};
                border: 1px solid {kalix_paletas.rgba(acento, 0.34)};
                border-radius: 8px;
                padding: 1px 7px;
                font-family: {mono};
                font-size: 9px;
                font-weight: 700;
            }}
            QLabel#DescAviso {{
                color: #a8a8b5;
                font-family: {ui};
                font-size: 12px;
                background: transparent;
                border: none;
            }}
            QPushButton#CerrarAviso {{
                background: transparent;
                border: none;
                border-radius: 7px;
                color: #71717a;
                font-size: 15px;
                font-weight: 500;
                padding: 0 0 1px 0;
            }}
            QPushButton#CerrarAviso:hover {{
                background: rgba(255, 255, 255, 0.08);
                color: #f5f5f7;
            }}
            QProgressBar {{
                background: rgba(255, 255, 255, 0.10);
                border: none;
                border-radius: 2px;
            }}
            QProgressBar::chunk {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                            stop:0 {acento}, stop:1 {acento_claro});
                border-radius: 2px;
            }}
        """)
        self.update()

    # ==========================================================
    # 🔄 CONTENIDO
    # ==========================================================
    def actualizar(self, description, icon=None, duration_ms=5000):
        """
        Refresca el contenido de un widget que sigue en pantalla (ej. pasar de
        "Descargando..." a "Descarga completa") en vez de crear uno nuevo
        apilado encima, y reinicia (o cancela) su temporizador de cierre.
        Se asume que es un mensaje de estado final, así que oculta la barra
        de progreso (si estaba visible por una descarga en curso).
        """
        if self._eliminando:
            return False
        self.lbl_desc.setText(description)
        if icon:
            self._icono_texto = icon
            self.lbl_icon.setText(icon)
        self.progress_bar.hide()

        self._en_curso = duration_ms == 0
        self.badge_vivo.setVisible(self._en_curso)

        nuevo_acento, nuevo_icono = _resolver_estilo_aviso(
            self._titulo_texto, self._icono_texto, description
        )
        if (nuevo_acento, nuevo_icono) != (self._acento_hex, self._icono_vector):
            self._acento_hex, self._icono_vector = nuevo_acento, nuevo_icono
            self.aplicar_paleta(self.paleta)

        self._auto_close_timer.stop()
        if self._cerrando:
            self.anim.stop()
            self._crecer.stop()
            self._cerrando = False
            self.setMaximumHeight(16777215)
            self.updateGeometry()
            self._fundir_hasta(1.0, 160)
            self.show()
        if duration_ms > 0:
            self._auto_close_timer.start(duration_ms)
        self.cambio_layout.emit()
        return True

    def actualizar_progreso(self, porcentaje):
        """Muestra/actualiza la barrita de progreso (0-100), ej. para descargas."""
        estaba_oculta = self.progress_bar.isHidden()
        if estaba_oculta:
            self.progress_bar.show()
        self.progress_bar.setValue(max(0, min(100, porcentaje)))
        if estaba_oculta:
            self.cambio_layout.emit()

    def altura_estimada(self, ancho_disponible):
        """Altura necesaria para este aviso en el ancho dado (evita recortes)."""
        if self.isHidden() or self._cerrando:
            return 0
        margenes = self.layout().contentsMargins()
        extra_horiz = margenes.left() + margenes.right() + self.marco_icono.width() + self.layout().spacing()
        if self.btn_cerrar is not None:
            extra_horiz += self.btn_cerrar.width() + self.layout().spacing()
        ancho_texto = max(140, int(ancho_disponible) - extra_horiz)
        h_titulo = max(16, self.lbl_title.sizeHint().height())
        if self.badge_vivo is not None and not self.badge_vivo.isHidden():
            h_titulo = max(h_titulo, self.badge_vivo.sizeHint().height())
        h_desc = self.lbl_desc.heightForWidth(ancho_texto)
        if h_desc < 0:
            h_desc = self.lbl_desc.sizeHint().height()
        h_prog = (self.progress_bar.height() + 4) if not self.progress_bar.isHidden() else 0
        h_cuerpo = h_titulo + 2 + h_desc + h_prog
        return max(self.marco_icono.height(), h_cuerpo) + margenes.top() + margenes.bottom() + 2

    def fade_out_and_close(self):
        """Difumina el widget y lo elimina de la memoria RAM."""
        if self._cerrando:
            return
        self._auto_close_timer.stop()
        self._cerrando = True
        self._crecer.stop()
        self._crecer.setDuration(175)
        self._crecer.setStartValue(max(0, self.height()))
        self._crecer.setEndValue(0)
        self._crecer.start()
        self._fundir_hasta(0.0, 175)
        self.cambio_layout.emit()

    def _fundir_hasta(self, opacidad, duracion):
        actual = self.opacity_effect.opacity()
        self.anim.stop()
        self.anim.setDuration(duracion)
        self.anim.setStartValue(actual)
        self.anim.setEndValue(opacidad)
        self.anim.start()

    def _al_terminar_animacion(self):
        if self._cerrando and not self._eliminando:
            self._eliminando = True
            self.hide()
            self.cambio_layout.emit()
            self.deleteLater()


class _BordeDifuminado(QWidget):
    """Superposición sutil superior/inferior cuando una respuesta larga excede la pantalla."""

    def __init__(self, scroll_area):
        super().__init__(scroll_area.viewport())
        self._scroll = scroll_area
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setStyleSheet("background: transparent;")

    def paintEvent(self, event):
        bar = self._scroll.verticalScrollBar()
        maximo = bar.maximum()
        if maximo <= 0:
            return
        valor = bar.value()
        alto_borde = min(26, max(14, self.height() // 5))
        p = QPainter(self)
        p.setPen(Qt.PenStyle.NoPen)
        if valor > 0:
            g = QLinearGradient(0, 0, 0, alto_borde)
            g.setColorAt(0.0, QColor(8, 8, 10, 215))
            g.setColorAt(1.0, QColor(8, 8, 10, 0))
            p.fillRect(0, 0, self.width(), alto_borde, g)
        if valor < maximo:
            y0 = self.height() - alto_borde
            g = QLinearGradient(0, y0, 0, self.height())
            g.setColorAt(0.0, QColor(8, 8, 10, 0))
            g.setColorAt(1.0, QColor(8, 8, 10, 225))
            p.fillRect(0, y0, self.width(), alto_borde, g)
        p.end()


class AreaMensajesSinBarras(QScrollArea):
    """
    Contenedor de conversación sin barras de desplazamiento visibles.
    Para respuestas normales crece con el contenido; para respuestas muy largas
    permite desplazarse con la rueda/trackpad mostrando un difuminado sutil.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("AreaMensajes")
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setStyleSheet(
            "QScrollArea#AreaMensajes, QScrollArea#AreaMensajes > QWidget, "
            "QScrollArea#AreaMensajes > QWidget > QWidget { background: transparent; border: none; }"
        )
        self.viewport().setAutoFillBackground(False)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        self._contenedor = QWidget()
        self._contenedor.setObjectName("ContenedorMensajes")
        self._contenedor.setStyleSheet("background: transparent;")
        self._layout = QVBoxLayout(self._contenedor)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(8)
        self.setWidget(self._contenedor)

        self._difuminado = _BordeDifuminado(self)
        self.verticalScrollBar().valueChanged.connect(lambda _: self._difuminado.update())
        self.verticalScrollBar().rangeChanged.connect(lambda *_: self._difuminado.update())

    @property
    def contenido_layout(self):
        return self._layout

    def sizeHint(self):
        h = self.minimumHeight()
        if h > 0:
            return QSize(super().sizeHint().width(), h)
        return super().sizeHint()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._difuminado.setGeometry(self.viewport().rect())
        self._difuminado.raise_()

    def wheelEvent(self, event):
        bar = self.verticalScrollBar()
        if bar.maximum() <= 0:
            event.ignore()
            return
        delta = event.pixelDelta().y()
        if delta == 0:
            delta = round(event.angleDelta().y() * 0.45)
        if delta != 0:
            nuevo = max(0, min(bar.maximum(), bar.value() - delta))
            bar.setValue(nuevo)
            event.accept()
            return
        super().wheelEvent(event)
