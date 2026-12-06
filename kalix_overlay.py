import sys
import time

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLabel, QInputDialog,
    QApplication, QGraphicsDropShadowEffect, QGridLayout, QPushButton
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor

import kalix_console  # noqa: F401
import kalix_paletas
from kalix_espectro import EspectroWidget
from kalix_iconos import BotonIcono
from config_manager import ConfigManager
from macro_engine import MacroEngine
from gestos_menu import MenuDeGestos
from kalix_estilo import controles_materia


class FilaAccion(QFrame):
    """
    Una acción del HUD: icono dibujado, nombre y su atajo.

    La fila entera es el botón (no solo el icono): es más fácil de acertar
    con el ratón y deja sitio para leer qué hace cada cosa, que era el
    problema de la barra de emojis anterior.
    """

    pulsada = pyqtSignal()

    def __init__(self, icono, nombre, atajo="", parent=None, mosaico=False):
        super().__init__(parent)
        self.setObjectName("FilaHud")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.activa = False
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(nombre)
        self.setProperty("mosaico", mosaico)

        caja = QHBoxLayout(self)
        caja.setContentsMargins(9, 6, 9, 6)
        caja.setSpacing(9)

        self.icono = BotonIcono(icono, "", "#ffffff", 18)
        self.icono.setObjectName("IconoFila")
        self.icono.setEnabled(False)  # decorativo: el clic lo recoge la fila
        self.icono.setStyleSheet("QPushButton#IconoFila { background: transparent; border: none; }")

        self.lbl_nombre = QLabel(nombre)
        self.lbl_nombre.setObjectName("NombreFila")
        self.lbl_nombre.setWordWrap(True)
        self.lbl_atajo = QLabel(atajo)
        self.lbl_atajo.setObjectName("AtajoFila")
        # Sin atajo no hay chip: si no, quedaba un recuadro vacío colgando.
        self.lbl_atajo.setVisible(bool(atajo))

        caja.addWidget(self.icono)
        caja.addWidget(self.lbl_nombre, 1)
        caja.addWidget(self.lbl_atajo)
        self.setMinimumHeight(62 if mosaico else 30)

    def mouseReleaseEvent(self, evento):
        if evento.button() == Qt.MouseButton.LeftButton and self.rect().contains(evento.pos()):
            self.pulsada.emit()
        super().mouseReleaseEvent(evento)

    def set_texto(self, nombre):
        self.lbl_nombre.setText(nombre)
        self.setAccessibleName(nombre)

    def keyPressEvent(self, evento):
        if evento.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.pulsada.emit()
            evento.accept()
        else:
            super().keyPressEvent(evento)


class KalixOverlay(QWidget):
    """
    HUD flotante de KALIX.

    Ventana sin bordes, siempre visible, que se comporta como una capa por
    encima del escritorio: sombra profunda, esquinas redondeadas y una zona
    de agarre clara arriba. Dentro: en qué anda KALIX (con su espectro en
    vivo) y las acciones de un clic, cada una con su nombre y su atajo.

    No habla directamente con el núcleo: emite accion_signal y deja que
    kalix_window decida qué hacer. Así el HUD sigue funcionando aunque el
    motor neural todavía no haya terminado de arrancar.
    """

    accion_signal = pyqtSignal(str)
    extension_por_cambiar = pyqtSignal()
    extension_cambiada = pyqtSignal()

    ANCHO = 376
    ALTO = 440

    def __init__(self, config=None):
        super().__init__()
        self.old_pos = None
        self.en_isla = False
        self.config = config or ConfigManager()
        self.motor_macros = MacroEngine()
        self.micro_silenciado = False
        self._estado_gestos = "apagado"
        self._estado_voz = "escuchando"
        self._voz_local = False
        self.paleta = kalix_paletas.obtener(self.config.get("GUI", "paleta"))
        self.menu_gestos = MenuDeGestos(self, config=self.config)
        self.menu_gestos.set_freno(self.config.get("Hotkeys", "kill_switch") or "ctrl+shift+q")
        self.menu_gestos.sensibilidad_cambiada.connect(
            lambda valor: self.accion_signal.emit(f"sensibilidad_gestos:{valor}"))
        self.menu_gestos.activar.connect(lambda: self.accion_signal.emit("activar_gestos"))
        self.menu_gestos.desactivar.connect(lambda: self.accion_signal.emit("desactivar_gestos"))

        self._setup_window()
        self._build_ui()
        self._aplicar_paleta()

    # ==========================================================
    # 🪟 VENTANA
    # ==========================================================
    def _banderas(self, encima):
        """
        Las banderas de la ventana del HUD.

        `always_on_top` estaba en la configuración desde el principio y no lo
        leía nadie: el HUD se montaba siempre por encima. Ahora la casilla del
        Panel de Control manda de verdad.
        """
        banderas = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if encima:
            banderas |= Qt.WindowType.WindowStaysOnTopHint
        return banderas

    def aplicar_siempre_encima(self, encima):
        """
        Cambia la bandera en caliente. Qt obliga a rehacer la ventana para
        que una bandera nueva entre en vigor, así que si estaba visible hay
        que volver a mostrarla -de ahí el parpadeo que avisa la casilla-.
        """
        if not self.isWindow():
            self.window().mantener_encima(encima)
            return
        encima = bool(encima)
        if encima == bool(self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint):
            return
        visible = self.isVisible()
        self.setWindowFlags(self._banderas(encima))
        if visible:
            self.show()

    def setWindowOpacity(self, value):
        if self.isWindow():
            super().setWindowOpacity(value)
        else:
            self.window().opacidad_hud = value
            self._pintar_fondo_isla(value)
            self.window().actualizar_opacidad()

    def _setup_window(self):
        self.setWindowTitle("Kalix · HUD")
        self.setWindowFlags(
            self._banderas(self.config.get("Overlay", "always_on_top"))
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedWidth(self.ANCHO)

        x = int(self.config.get("Overlay", "pos_x") or 100)
        y = int(self.config.get("Overlay", "pos_y") or 100)
        self.move(*self._posicion_visible(x, y))

        self.setWindowOpacity(float(self.config.get("Overlay", "opacity") or 0.95))

    def _posicion_visible(self, x, y):
        """
        Evita que el HUD quede fuera de la pantalla.
        Si se guardó una posición en un segundo monitor que ya no está
        conectado, la ventana sería invisible e imposible de recuperar.
        """
        try:
            pantalla = QApplication.primaryScreen().availableGeometry()
            for screen in QApplication.screens():
                geo = screen.availableGeometry()
                if geo.contains(int(x), int(y)):
                    pantalla = geo
                    break
            else:
                return pantalla.left() + 100, pantalla.top() + 100

            x = max(pantalla.left(), min(int(x), pantalla.right() - self.ANCHO))
            alto = self.height() if hasattr(self, "panel") else self.ALTO
            y = max(pantalla.top(), min(int(y), pantalla.bottom() - alto - 1))
            return x, y
        except Exception:
            return 100, 100

    # ==========================================================
    # 🎨 INTERFAZ
    # ==========================================================
    def _build_ui(self):
        fuera = QVBoxLayout(self)
        fuera.setContentsMargins(12, 10, 12, 14)
        self.panel = QFrame()
        self.panel.setObjectName("HudPanel")
        sombra = QGraphicsDropShadowEffect(self)
        sombra.setBlurRadius(26)
        sombra.setOffset(0, 6)
        sombra.setColor(QColor(0, 0, 0, 90))
        self.panel.setGraphicsEffect(sombra)
        fuera.addWidget(self.panel)
        dentro = QVBoxLayout(self.panel)
        dentro.setContentsMargins(16, 12, 16, 14)
        dentro.setSpacing(12)
        self.agarre = QFrame()
        self.agarre.setObjectName("HudAgarre")
        agarre_h = QHBoxLayout(self.agarre)
        agarre_h.setContentsMargins(0, 0, 0, 0)
        agarre_h.setSpacing(8)
        self.rayas = QFrame()
        self.rayas.setObjectName("Rayas")
        self.rayas.setFixedSize(14, 3)
        self.lbl_title = QLabel("KALIX / A TU LADO")
        self.lbl_title.setProperty("papel", "ceja")
        agarre_h.addWidget(self.rayas)
        agarre_h.addWidget(self.lbl_title)
        agarre_h.addStretch()
        self.btn_micro_compacto = BotonIcono("microfono", "Silenciar / activar micrófono", self.paleta["senal"], 24)
        self.btn_micro_compacto.setObjectName("MicroCompacto")
        self.btn_micro_compacto.clicked.connect(self.toggle_microfono)
        agarre_h.addWidget(self.btn_micro_compacto)
        self.btn_plegar = QPushButton("−")
        self.btn_plegar.setObjectName("PlegarHud")
        self.btn_plegar.setFixedSize(24, 24)
        self.btn_plegar.clicked.connect(self.alternar_compacto)
        agarre_h.addWidget(self.btn_plegar)
        self.btn_close = BotonIcono("cerrar", "Ocultar el HUD", self.paleta["texto_tenue_solido"], 24)
        self.btn_close.setObjectName("CerrarHud")
        self.btn_close.clicked.connect(self.cerrar_overlay)
        agarre_h.addWidget(self.btn_close)
        dentro.addWidget(self.agarre)
        resumen = QHBoxLayout()
        resumen.setSpacing(8)
        textos = QVBoxLayout()
        textos.setSpacing(5)
        self.lbl_estado = QLabel("ESCUCHANDO")
        self.lbl_estado.setObjectName("EstadoHud")
        self.lbl_presencia = QLabel("Te escucho.")
        self.lbl_presencia.setObjectName("PresenciaHud")
        self.lbl_detalle = QLabel("puedes hablar directamente")
        self.lbl_detalle.setObjectName("DetalleHud")
        self.lbl_detalle.setWordWrap(True)
        textos.addWidget(self.lbl_estado)
        textos.addWidget(self.lbl_presencia)
        textos.addWidget(self.lbl_detalle)
        resumen.addLayout(textos, 1)
        self.orbe = EspectroWidget(paleta=self.paleta, forma="enjambre", tam=96)
        resumen.addWidget(self.orbe)
        dentro.addLayout(resumen)
        self.contenido = QWidget()
        contenido_v = QVBoxLayout(self.contenido)
        contenido_v.setContentsMargins(0, 0, 0, 0)
        contenido_v.setSpacing(10)
        self.lbl_gestos = QLabel()
        self.lbl_gestos.setWordWrap(True)
        contenido_v.addWidget(self.lbl_gestos)
        self.filas = []
        self.fila_mic = self._crear_fila("microfono", "Silenciar micrófono", "F3", self.toggle_microfono, mosaico=True)
        self.fila_captura = self._crear_fila("captura", "Captura de pantalla", "F2",
                                           lambda: self.accion_signal.emit("captura"), mosaico=True)
        self.fila_leer = self._crear_fila("leer", "Leer la pantalla", "",
                                        lambda: self.accion_signal.emit("leer_pantalla"), mosaico=True)
        self.fila_gestos = self._crear_fila("hud", "Activar gestos", "",
                                          lambda: self.accion_signal.emit("toggle_gestos"), mosaico=True)
        self.acciones_rapidas = QGridLayout()
        self.acciones_rapidas.setSpacing(8)
        for i, accion in enumerate((self.fila_mic, self.fila_captura, self.fila_leer, self.fila_gestos)):
            self.acciones_rapidas.addWidget(accion, i // 2, i % 2)
        self.acciones_rapidas.setColumnStretch(0, 1)
        self.acciones_rapidas.setColumnStretch(1, 1)
        contenido_v.addLayout(self.acciones_rapidas)
        self.btn_herramientas = QPushButton("Más herramientas  +")
        self.btn_herramientas.setObjectName("MasHerramientas")
        self.btn_herramientas.clicked.connect(self.alternar_herramientas)
        contenido_v.addWidget(self.btn_herramientas)
        self.herramientas = QWidget()
        herramientas_v = QVBoxLayout(self.herramientas)
        herramientas_v.setContentsMargins(0, 0, 0, 0)
        herramientas_v.setSpacing(5)
        self.fila_rec = self._crear_fila("rec", "Grabar macro", "", self.toggle_rec)
        self.fila_guia_gestos = self._crear_fila("hud", "Comandos de manos", "", self.menu_gestos.mostrar)
        self.fila_estudiante = self._crear_fila("estudio", "Modo estudiante", "F1",
                                               lambda: self.accion_signal.emit("modo_estudiante"))
        self.fila_trabajo = self._crear_fila("trabajo", "Modo trabajo", "",
                                           lambda: self.accion_signal.emit("modo_trabajo"))
        for accion in (self.fila_rec, self.fila_guia_gestos, self.fila_estudiante, self.fila_trabajo):
            herramientas_v.addWidget(accion)
        self.tira = EspectroWidget(paleta=self.paleta, forma="lineal")
        self.tira.setFixedHeight(14)
        herramientas_v.addWidget(self.tira)
        contenido_v.addWidget(self.herramientas)
        self.fila_consola = self._crear_fila("consola", "Abrir Kalix", "",
                                            lambda: self.accion_signal.emit("toggle_consola"))
        self.fila_consola.setObjectName("AbrirKalixHud")
        contenido_v.addWidget(self.fila_consola)
        dentro.addWidget(self.contenido)
        self._compacto = bool(self.config.get("Overlay", "compacto"))
        self._herramientas_abiertas = bool(self.config.get("Overlay", "herramientas_abiertas"))
        self._reflejar_disposicion()

    def _crear_fila(self, icono, nombre, atajo, accion, mosaico=False):
        fila = FilaAccion(icono, nombre, atajo, mosaico=mosaico)
        fila.pulsada.connect(accion)
        self.filas.append(fila)
        return fila

    def integrar_en_isla(self):
        from PyQt6.QtCore import QSize
        from disenos.isla.tema import BarrasVivas, PulsoEstado, TarjetaLuz, icono_vector

        self.en_isla = True
        self.setMinimumWidth(0)
        self.setMaximumWidth(16777215)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setObjectName("BaseVozIsla")
        self.agarre.hide()
        self.panel.setGraphicsEffect(None)
        self.layout().setContentsMargins(0, 0, 0, 0)
        dentro = self.panel.layout()
        dentro.setContentsMargins(4, 2, 4, 4)
        dentro.setSpacing(9)

        # Envolvemos la presencia (orbe 3D + estado vivo) en una tarjeta TwoCode con luz reactiva
        item_resumen = dentro.takeAt(1)
        resumen_old = item_resumen.layout() if item_resumen else None
        self.hero_hud = TarjetaLuz("#5eb6ff", intensidad=0.78, radio=18)
        self.hero_hud.setObjectName("HeroHudIsla")
        hero_h = QHBoxLayout(self.hero_hud)
        hero_h.setContentsMargins(14, 12, 14, 12)
        hero_h.setSpacing(12)
        hero_txt = QVBoxLayout()
        hero_txt.setSpacing(4)
        fila_tit = QHBoxLayout()
        fila_tit.setSpacing(8)
        fila_tit.addWidget(self.lbl_presencia)
        self.pulso_hud = PulsoEstado("EN VIVO", "#5eb6ff")
        fila_tit.addWidget(self.pulso_hud)
        fila_tit.addStretch(1)
        hero_txt.addLayout(fila_tit)
        hero_txt.addWidget(self.lbl_detalle)
        hero_txt.addSpacing(2)
        hero_txt.addWidget(self.lbl_gestos)
        hero_h.addLayout(hero_txt, 1)
        col_der = QVBoxLayout()
        col_der.setSpacing(4)
        col_der.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.orbe.setFixedSize(62, 62)
        col_der.addWidget(self.orbe, 0, Qt.AlignmentFlag.AlignCenter)
        self.barras_hud = BarrasVivas("#5eb6ff")
        col_der.addWidget(self.barras_hud, 0, Qt.AlignmentFlag.AlignCenter)
        hero_h.addLayout(col_der)
        dentro.insertWidget(1, self.hero_hud)
        if resumen_old is not None:
            resumen_old.deleteLater()

        self.contenido.layout().setSpacing(8)
        self.acciones_rapidas.setSpacing(8)
        acento_filas = {
            self.fila_mic: "#5eb6ff",
            self.fila_captura: "#8e7ce6",
            self.fila_leer: "#5ec4a8",
            self.fila_gestos: "#c99672",
            self.fila_consola: "#5eb6ff",
        }
        for fila in self.filas:
            fila.setMinimumHeight(48 if fila.property("mosaico") else 32)
            col_ico = acento_filas.get(fila, "#a1a1aa")
            fila.icono.set_color(col_ico)
        self.fila_consola.set_texto("Ir a conversación  →")
        self.btn_herramientas.setIcon(icono_vector("herramientas", "#9a9aa7", tam=13))
        self.btn_herramientas.setIconSize(QSize(13, 13))
        self._compacto = False
        self._reflejar_disposicion()
        self._aplicar_paleta()

    def _pintar_fondo_isla(self, valor):
        if self.en_isla:
            self.panel.setStyleSheet(self._estilo_isla + "QFrame#HudPanel { background: transparent; border: none; }")

    def _reflejar_disposicion(self):
        self.contenido.setVisible(not self._compacto)
        self.herramientas.setVisible(self._herramientas_abiertas)
        self.btn_micro_compacto.setVisible(self._compacto)
        self.btn_plegar.setText("+" if self._compacto else "−")
        self.btn_plegar.setToolTip("Expandir HUD" if self._compacto else "Plegar HUD")
        self.btn_plegar.setAccessibleName(self.btn_plegar.toolTip())
        self.btn_herramientas.setText("Menos herramientas  −" if self._herramientas_abiertas else "Más herramientas  +")
        if self.isWindow():
            self.adjustSize()
            if self.isVisible():
                self.move(*self._posicion_visible(self.x(), self.y()))

    def alternar_compacto(self):
        self._compacto = not self._compacto
        self.config.set("Overlay", "compacto", self._compacto)
        self._reflejar_disposicion()

    def alternar_herramientas(self):
        self.extension_por_cambiar.emit()
        self._herramientas_abiertas = not self._herramientas_abiertas
        self.config.set("Overlay", "herramientas_abiertas", self._herramientas_abiertas)
        self._reflejar_disposicion()
        self.extension_cambiada.emit()

    def _aplicar_paleta(self):
        """Materia también en la presencia de escritorio; todos los fondos son explícitos."""
        p = self.paleta
        borde = p.get("borde", p["superficie"])
        self.panel.setStyleSheet(controles_materia(p) + f"""
            QFrame#HudPanel {{ background: {p['lienzo']}; border: 1px solid {borde}; border-radius: 18px; }}
            QFrame#Rayas {{ background: {borde}; border: none; border-radius: 1px; }}
            QLabel[papel='ceja'] {{ font-size: 9px; letter-spacing: 1.3px; }}
            QLabel#EstadoHud {{ color: {p['senal']}; font-size: 9px; letter-spacing: 1.5px; }}
            QLabel#PresenciaHud {{ color: {p['texto']}; font-family: Georgia; font-size: 25px; }}
            QLabel#DetalleHud {{ color: {p['texto_tenue_solido']}; font-size: 11px; }}
            QFrame#FilaHud {{ background: {p['mate']}; border: 1px solid {borde}; border-radius: 10px; }}
            QFrame#FilaHud:hover, QFrame#FilaHud:focus {{ background: {p['superficie']}; border-color: {p['senal']}; }}
            QLabel#NombreFila {{ color: {p['texto']}; font-size: 11px; }}
            QLabel#AtajoFila {{ color: {p['texto_tenue_solido']}; font-family: Consolas; font-size: 9px; }}
            QPushButton#CerrarHud, QPushButton#PlegarHud, QPushButton#MicroCompacto {{
                background: transparent; border: none; padding: 0; min-height: 0; }}
            QPushButton#MasHerramientas {{ background: transparent; border: none;
                color: {p['texto_tenue_solido']}; text-align: left; padding: 5px 0; }}
            QFrame#AbrirKalixHud {{ background: {p['superficie']}; border: none; border-radius: 9px; }}
        """)
        if self.en_isla:
            self.setStyleSheet("QWidget#BaseVozIsla { background: transparent; border: none; }")
            self._estilo_isla = """
                QFrame#HudPanel {
                    background: transparent;
                    border: none;
                }
                QFrame#HudPanel > QWidget { background: transparent; }
                QFrame#Rayas { background: rgba(255, 255, 255, 0.08); border: none; border-radius: 1px; }
                QLabel { background: transparent; color: #f5f5f7; }
                QLabel[papel='ceja'] { font-size: 9px; letter-spacing: 1.3px; color: #8e8e9b; }
                QLabel#PresenciaHud { color: #ffffff; font-family: 'Segoe UI'; font-size: 19px; font-weight: 700; }
                QLabel#DetalleHud { color: #c4c4d2; font-size: 11px; }
                QFrame#FilaHud {
                    background: #13131a;
                    border: 1px solid rgba(255, 255, 255, 0.09);
                    border-radius: 13px;
                }
                QFrame#FilaHud:hover, QFrame#FilaHud:focus {
                    background: #1d1d27;
                    border-color: rgba(255, 255, 255, 0.24);
                }
                QLabel#NombreFila { color: #f1f1f6; font-size: 12px; font-weight: 600; }
                QLabel#AtajoFila {
                    color: #b4b4c2;
                    font-family: Consolas;
                    font-size: 9px;
                    font-weight: 600;
                    max-height: 18px;
                    background: rgba(255, 255, 255, 0.07);
                    border: 1px solid rgba(255, 255, 255, 0.14);
                    border-radius: 6px;
                    padding: 1px 6px;
                }
                QPushButton#CerrarHud, QPushButton#PlegarHud, QPushButton#MicroCompacto {
                    background: transparent; border: none; padding: 0; min-height: 0;
                }
                QPushButton#MasHerramientas {
                    background: #121218;
                    border: 1px solid rgba(255, 255, 255, 0.07);
                    border-radius: 10px;
                    color: #a8a8b6;
                    text-align: left;
                    padding: 6px 11px;
                    font-size: 12px;
                }
                QPushButton#MasHerramientas:hover {
                    color: #f5f5f7;
                    background: #1b1b24;
                    border-color: rgba(255, 255, 255, 0.16);
                }
                QFrame#AbrirKalixHud {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #151824, stop:1 #14141d);
                    border: 1px solid rgba(94, 182, 255, 0.22);
                    border-radius: 13px;
                }
                QFrame#AbrirKalixHud:hover {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #1c2234, stop:1 #1c1c28);
                    border-color: rgba(94, 182, 255, 0.45);
                }
            """
            self._pintar_fondo_isla(getattr(self.window(), "opacidad_hud", None)
                                    or float(self.config.get("Overlay", "opacity") or .95))
            self.lbl_estado.hide()
        self.btn_close.set_color(p["texto_tenue_solido"])
        self.orbe.set_paleta(p)
        self.orbe.set_movimiento(self.config.get("GUI", "movimiento") != "quieto")
        self.tira.set_paleta(p)
        self.tira.set_movimiento(self.config.get("GUI", "movimiento") != "quieto")
        self.menu_gestos.set_paleta(p)
        for fila in self.filas:
            self._marcar_fila(fila, fila.activa)
        self.reflejar_microfono(self.micro_silenciado)
        self.set_estado(self._estado_voz)
        self.set_estado_gestos(self._estado_gestos)
        self.adjustSize()

    def _marcar_fila(self, fila, activa, color=None):
        """Enciende o apaga una fila (grabando, silenciado, modo estudiante...)."""
        fila.activa = activa
        p = self.paleta
        tono = color or p["senal"]
        if activa:
            fila.setStyleSheet(f"""
                QFrame#FilaHud {{
                    background: {kalix_paletas.rgba(tono, 0.16)};
                    border: 1px solid {kalix_paletas.rgba(tono, 0.42)};
                    border-radius: 9px;
                }}
                QLabel#NombreFila {{ color: {tono}; font-family: 'Segoe UI'; font-size: 11px; background: transparent; }}
                QLabel#AtajoFila {{ color: {tono}; font-family: Consolas; font-size: 9px;
                                    border: 1px solid {kalix_paletas.rgba(tono, 0.42)};
                                    border-radius: 4px; padding: 1px 5px; background: transparent; }}
            """)
            fila.icono.set_color(tono)
        else:
            fila.setStyleSheet("")
            if self.en_isla:
                colores_isla = {
                    self.fila_mic: "#5eb6ff",
                    self.fila_captura: "#8e7ce6",
                    self.fila_leer: "#5ec4a8",
                    self.fila_gestos: "#c99672",
                    self.fila_consola: "#5eb6ff",
                }
                fila.icono.set_color(colores_isla.get(fila, "#a1a1aa"))
            else:
                fila.icono.set_color(p["texto_tenue_solido"])

    # ==========================================================
    # 🔦 ESTADO (lo empuja kalix_window)
    # ==========================================================
    def set_estado_gestos(self, estado):
        """Indicador independiente de voz: apagado, esperando llave o armado."""
        textos = {"apagado": "Gestos · apagados",
                  "esperando_llave": "Gestos · esperando palma y otra mano",
                  "armado": "Gestos · armado · puño para apagar"}
        anterior = self._estado_gestos
        self._estado_gestos = estado if estado in textos else "apagado"
        self.menu_gestos.set_estado(self._estado_gestos)
        self.menu_gestos.set_freno(self.config.get("Hotkeys", "kill_switch") or "ctrl+shift+q")
        if self.menu_gestos.isWindow() and anterior == "apagado" and self._estado_gestos != "apagado":
            self.menu_gestos.mostrar()
        elif self.menu_gestos.isWindow() and self._estado_gestos == "apagado":
            self.menu_gestos.hide()
        self.lbl_gestos.setText(textos[self._estado_gestos])
        encendidos = self._estado_gestos != "apagado"
        self.fila_gestos.set_texto("Desactivar gestos" if encendidos else "Activar gestos")
        self._marcar_fila(self.fila_gestos, encendidos)
        color = (self.paleta["senal"] if self._estado_gestos == "armado"
                 else self.paleta["texto_tenue_solido"])
        self.lbl_gestos.setStyleSheet(
            f"color: {color}; font-size: 11px; background: transparent;")
        self.lbl_gestos.setToolTip(
            "Pulsa «Activar gestos» o di «activa los gestos» para encenderlos. "
            "Una palma quieta habilita a la otra mano. "
            "Cierra la llave al recolocar. Ctrl+Shift+Q detiene KALIX.")

    def set_estado(self, estado, detalle=""):
        """reposo | escuchando | hablando | pensando | trabajando — mismo lenguaje que la ventana."""
        self._estado_voz = estado
        self.orbe.set_estado(estado)
        self.tira.set_estado(estado)
        self.lbl_estado.setText(estado.upper())
        self.lbl_presencia.setText({
            "reposo": "A tu ritmo.",
            "escuchando": "Te escucho.",
            "hablando": "Estoy contigo.",
            "pensando": "Pensando...",
            "trabajando": "Trabajando en ello.",
        }.get(estado, "Aquí contigo."))
        detalle_limpio = (detalle or "").strip()
        self.lbl_detalle.setText({
            "reposo": "micrófono en pausa",
            "escuchando": "puedes hablar directamente",
            "hablando": "voz local de respaldo" if self._voz_local else "KALIX está respondiendo",
            "pensando": detalle_limpio or "consultando la IA",
            "trabajando": detalle_limpio or "ejecutando tarea en segundo plano",
        }.get(estado, detalle_limpio))

        p = self.paleta
        color = {
            "reposo": p["texto_tenue_solido"],
            "escuchando": p["senal"],
            "hablando": p["segundo"],
            "pensando": "#5ec4a8",
            "trabajando": "#e69f45",
        }.get(estado, p["senal"])
        self.lbl_estado.setStyleSheet(
            f"color: {color}; font-family: 'Segoe UI'; font-size: 9px;"
            f" letter-spacing: 1.5px; background: transparent;"
        )
        if self.en_isla:
            acento_isla = {
                "reposo": "#6c7a96",
                "escuchando": "#5eb6ff",
                "hablando": "#9e8cff",
                "pensando": "#5ec4a8",
                "trabajando": "#e69f45",
            }.get(estado, "#5eb6ff")
            if hasattr(self, "hero_hud"):
                self.hero_hud.set_acento(acento_isla, intensidad=0.50 if estado == "reposo" else 0.82)
            if hasattr(self, "pulso_hud"):
                tag = {
                    "reposo": "EN PAUSA",
                    "escuchando": "EN VIVO",
                    "hablando": "HABLANDO",
                    "pensando": "PENSANDO",
                    "trabajando": "TRABAJANDO",
                }.get(estado, "EN VIVO")
                self.pulso_hud.configurar(tag, acento_isla, vivo=estado != "reposo")
            if hasattr(self, "barras_hud"):
                nivel_barras = {
                    "hablando": 0.85,
                    "trabajando": 0.90,
                    "pensando": 0.65,
                }.get(estado, 0.55)
                self.barras_hud.configurar(acento_isla, activo=estado != "reposo", nivel=nivel_barras)

    def set_voz_local(self, local):
        local = bool(local)
        if self._voz_local != local:
            self._voz_local = local
            self.set_estado(self._estado_voz)

    def set_nivel(self, nivel):
        """Volumen real, para que el HUD respire con la voz igual que la ventana."""
        self.orbe.set_nivel(nivel)
        self.tira.set_nivel(nivel)

    def set_bandas(self, bandas):
        """Reparto por frecuencia del micrófono. None lo corta (ver EspectroWidget)."""
        self.orbe.set_bandas(bandas)
        self.tira.set_bandas(bandas)

    def aplicar_paleta_nueva(self, paleta):
        """La llama la ventana cuando el usuario cambia de paleta en los ajustes."""
        self.paleta = paleta
        self._aplicar_paleta()

    # ==========================================================
    # 🎬 ACCIONES
    # ==========================================================
    def toggle_rec(self):
        """Maneja el inicio y fin de la grabación de macros de forma segura."""
        if not self.motor_macros.grabando:
            self.motor_macros.iniciar_grabacion(self.window())
            self.fila_rec.set_texto("Grabando... (clic para parar)")
            self._marcar_fila(self.fila_rec, True, "#ff5c7a")
            return

        # 1. DETENER ESCUCHA PRIMERO (evita grabar el teclado del propio diálogo)
        eventos_capturados = self.motor_macros.detener_escucha()
        self.fila_rec.set_texto("Guardando macro...")

        # 2. Ahora sí pedimos el nombre (las teclas ya no se graban)
        nombre, ok = QInputDialog.getText(
            self, "Córtex Motor", "Asigna un nombre a esta macro (ej: abrir_correo):"
        )

        if ok and nombre.strip():
            self.motor_macros.guardar_eventos(nombre.strip(), eventos_capturados)
        else:
            self.motor_macros.guardar_eventos(f"macro_auto_{int(time.time())}", eventos_capturados)

        # 3. Reiniciar la fila
        self.fila_rec.set_texto("Grabar macro")
        self._marcar_fila(self.fila_rec, False)

    def toggle_microfono(self):
        """
        Pide el cambio; NO decide.

        Antes el HUD llevaba su propio booleano y lo invertía al pulsar. Como
        el botón de la ventana y las órdenes de voz cambian el mismo estado
        sin pasar por aquí, las dos copias se separaban: silenciabas desde la
        ventana y el HUD seguía diciendo "Silenciar micrófono", así que
        pulsarlo volvía a silenciar en vez de reactivar.

        Ahora el estado vive en un solo sitio (neural.modo_silencio) y el HUD
        solo lo refleja, por reflejar_microfono().
        """
        self.accion_signal.emit("toggle_microfono")

    def reflejar_microfono(self, silenciado):
        """Pinta la fila del micrófono según el estado REAL del núcleo."""
        silenciado = bool(silenciado)
        self.micro_silenciado = silenciado
        color_sil = "#e06c75" if self.en_isla else self.paleta["segundo"]
        color_act = "#5eb6ff" if self.en_isla else self.paleta["senal"]
        self.btn_micro_compacto.nombre = "silencio" if silenciado else "microfono"
        self.btn_micro_compacto.set_color(color_sil if silenciado else color_act)
        if silenciado:
            self.fila_mic.set_texto("Micrófono silenciado")
            self.fila_mic.icono.nombre = "silencio"
            self._marcar_fila(self.fila_mic, True, color_sil)
        else:
            self.fila_mic.set_texto("Silenciar micrófono")
            self.fila_mic.icono.nombre = "microfono"
            self._marcar_fila(self.fila_mic, False)
        self.fila_mic.icono.update()

    def marcar_modo_estudiante(self, activo):
        """kalix_window llama a esto para que la fila refleje el estado real."""
        self._marcar_fila(self.fila_estudiante, bool(activo))

    def cerrar_overlay(self):
        """Oculta el HUD sin apagar el núcleo de KALIX."""
        print("[KALIX HUD] Ocultando barra de herramientas.")
        self.hide()

    def closeEvent(self, event):
        """Previene que el evento de cierre nativo destruya el proceso."""
        event.ignore()
        self.hide()

    # ==========================================================
    # 🖱️ ARRASTRE Y PERSISTENCIA DE POSICIÓN
    # ==========================================================
    def mousePressEvent(self, event):
        if (self.isWindow() and event.button() == Qt.MouseButton.LeftButton
                and self.agarre.rect().contains(self.agarre.mapFrom(self, event.pos()))):
            self.old_pos = event.globalPosition().toPoint()

    def mouseMoveEvent(self, event):
        if self.old_pos is not None:
            delta = event.globalPosition().toPoint() - self.old_pos
            self.move(self.pos() + delta)
            self.old_pos = event.globalPosition().toPoint()

    def mouseReleaseEvent(self, event):
        """
        Al soltar, guardamos la posición. Se hace aquí y no en mouseMoveEvent
        a propósito: mover la barra dispara decenas de eventos por segundo y
        escribir el JSON en cada uno sería una tormenta de escrituras a disco.
        """
        if self.old_pos is not None:
            self.old_pos = None
            try:
                self.config.set_many({
                    "Overlay": {"pos_x": self.x(), "pos_y": self.y()}
                })
            except Exception as e:
                print(f"[KALIX HUD] ⚠️ No pude guardar la posición: {e}")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    overlay = KalixOverlay()
    overlay.accion_signal.connect(lambda a: print(f"[HUD] acción pedida: {a}"))
    overlay.show()
    sys.exit(app.exec())
