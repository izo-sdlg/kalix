from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QVBoxLayout, QLabel, QProgressBar,
    QGraphicsOpacityEffect
)
from PyQt6.QtCore import Qt, QTimer, QPropertyAnimation, QEasingCurve

import kalix_console  # noqa: F401  (blinda los print() con emoji en consolas cp1252)
import kalix_paletas


class DynamicWidget(QFrame):
    """
    Aviso emergente de KALIX: lo que aparece al abrir Spotify, al terminar
    una descarga o al arrancar el sistema.

    Va vestido con la misma paleta que el resto de la interfaz y entra igual
    que las tarjetas de conversación (crece desde abajo y se funde), para que
    no parezca de otra aplicación. El filo de color a la izquierda es lo
    único que lo distingue: es lo que dice "esto acaba de pasar".
    """

    def __init__(self, title, description, icon="⚡", duration_ms=5000,
                 paleta=None, parent=None):
        super().__init__(parent)
        self.setObjectName("DynamicWidget")
        self.paleta = paleta or kalix_paletas.obtener(None)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(13, 10, 14, 11)
        layout.setSpacing(12)

        # --- icono dentro de su disco ---
        self.marco_icono = QFrame()
        self.marco_icono.setObjectName("DiscoIcono")
        self.marco_icono.setFixedSize(34, 34)
        icono_caja = QHBoxLayout(self.marco_icono)
        icono_caja.setContentsMargins(0, 0, 0, 0)
        self.lbl_icon = QLabel(icon)
        self.lbl_icon.setObjectName("IconoAviso")
        self.lbl_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icono_caja.addWidget(self.lbl_icon)
        layout.addWidget(self.marco_icono, 0, Qt.AlignmentFlag.AlignTop)

        # --- textos ---
        texto = QVBoxLayout()
        texto.setSpacing(2)

        self.lbl_title = QLabel(title)
        self.lbl_title.setObjectName("TituloAviso")

        self.lbl_desc = QLabel(description)
        self.lbl_desc.setObjectName("DescAviso")
        self.lbl_desc.setWordWrap(True)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(5)
        self.progress_bar.hide()

        texto.addWidget(self.lbl_title)
        texto.addWidget(self.lbl_desc)
        texto.addWidget(self.progress_bar)
        layout.addLayout(texto, 1)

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
        self.anim.finished.connect(self._al_terminar_animacion)

        self._crecer = QPropertyAnimation(self, b"maximumHeight", self)
        self._crecer.setDuration(205)
        self._crecer.setStartValue(0)
        self._crecer.setEndValue(max(self.sizeHint().height(), 56))
        self._crecer.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._crecer.finished.connect(lambda: self.setMaximumHeight(16777215))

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

    # ==========================================================
    # 🎨 PALETA
    # ==========================================================
    def aplicar_paleta(self, paleta):
        """
        Viste el aviso con la paleta activa. Los selectores llevan nombre
        propio porque en Qt QLabel hereda de QFrame: una regla suelta para
        QFrame le pinta un borde a cada etiqueta de dentro.
        """
        self.paleta = paleta or self.paleta
        p = self.paleta
        r, g, b = p["vidrio"]
        ui = "'Segoe UI Variable Text', 'Segoe UI', sans-serif"

        self.setStyleSheet(f"""
            QFrame#DynamicWidget {{
                background: rgba({r}, {g}, {b}, 0.88);
                border: 1px solid rgba(255,255,255,0.10);
                border-left: 3px solid {p['senal']};
                border-radius: 12px;
            }}
            QFrame#DiscoIcono {{
                background: {kalix_paletas.rgba(p['senal'], 0.13)};
                border: 1px solid {kalix_paletas.rgba(p['senal'], 0.32)};
                border-radius: 17px;
            }}
            QLabel#IconoAviso {{
                font-size: 16px;
                background: transparent;
                border: none;
            }}
            QLabel#TituloAviso {{
                color: {p['senal']};
                font-family: {ui};
                font-size: 13px;
                font-weight: 600;
                background: transparent;
                border: none;
            }}
            QLabel#DescAviso {{
                color: {p['texto']};
                font-family: {ui};
                font-size: 12px;
                background: transparent;
                border: none;
            }}
            QProgressBar {{
                background: rgba(255,255,255,0.13);
                border: none;
                border-radius: 3px;
            }}
            QProgressBar::chunk {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                            stop:0 {p['senal']}, stop:1 {p['segundo']});
                border-radius: 3px;
            }}
        """)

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
        self.lbl_desc.setText(description)
        if icon:
            self.lbl_icon.setText(icon)
        self.progress_bar.hide()

        self._auto_close_timer.stop()
        if self._cerrando:
            self.anim.stop()
            self._cerrando = False
            self._fundir_hasta(1.0, 160)
            self.show()
        if duration_ms > 0:
            self._auto_close_timer.start(duration_ms)

    def actualizar_progreso(self, porcentaje):
        """Muestra/actualiza la barrita de progreso (0-100), ej. para descargas."""
        if self.progress_bar.isHidden():
            self.progress_bar.show()
        self.progress_bar.setValue(max(0, min(100, porcentaje)))

    def fade_out_and_close(self):
        """Difumina el widget y lo elimina de la memoria RAM."""
        if self._cerrando:
            return
        self._auto_close_timer.stop()
        self._cerrando = True
        self._fundir_hasta(0.0, 175)

    def _fundir_hasta(self, opacidad, duracion):
        actual = self.opacity_effect.opacity()
        self.anim.stop()
        self.anim.setDuration(duracion)
        self.anim.setStartValue(actual)
        self.anim.setEndValue(opacidad)
        self.anim.start()

    def _al_terminar_animacion(self):
        if self._cerrando:
            self.deleteLater()
