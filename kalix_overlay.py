"""Panel de Voz y gestos integrado en la isla de KALIX."""
import time

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLabel, QInputDialog,
    QGridLayout, QPushButton,
)
from PyQt6.QtCore import Qt, QSize, pyqtSignal

from disenos.isla.tema import BarrasVivas, PulsoEstado, TarjetaLuz, icono_vector
import kalix_console  # noqa: F401
import kalix_paletas
from kalix_espectro import EspectroWidget
from kalix_iconos import BotonIcono
from config_manager import ConfigManager
from macro_engine import MacroEngine
from gestos_menu import MenuDeGestos


class FilaAccion(QFrame):
    """Una acción del panel: icono dibujado, nombre y atajo."""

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
        self.icono.setEnabled(False)
        self.icono.setStyleSheet("QPushButton#IconoFila { background: transparent; border: none; }")

        self.lbl_nombre = QLabel(nombre)
        self.lbl_nombre.setObjectName("NombreFila")
        self.lbl_nombre.setWordWrap(True)
        self.lbl_atajo = QLabel(atajo)
        self.lbl_atajo.setObjectName("AtajoFila")
        self.lbl_atajo.setVisible(bool(atajo))

        caja.addWidget(self.icono)
        caja.addWidget(self.lbl_nombre, 1)
        caja.addWidget(self.lbl_atajo)
        self.setMinimumHeight(48 if mosaico else 32)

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
    """Panel de Voz y gestos de KALIX alojado en la isla."""

    accion_signal = pyqtSignal(str)
    extension_por_cambiar = pyqtSignal()
    extension_cambiada = pyqtSignal()

    def __init__(self, config=None):
        super().__init__()
        self.en_isla = True
        self.config = config or ConfigManager()
        self.motor_macros = MacroEngine()
        self.micro_silenciado = False
        self._estado_gestos = "apagado"
        self._estado_voz = "escuchando"
        self._voz_local = False
        self._opacidad_fondo_isla = float(self.config.get("Overlay", "opacity") or 0.95)
        self._estilo_isla = ""
        self.paleta = kalix_paletas.obtener(self.config.get("GUI", "paleta"))

        self.menu_gestos = MenuDeGestos(self, config=self.config)
        self.menu_gestos.set_freno(self.config.get("Hotkeys", "kill_switch") or "ctrl+shift+q")
        self.menu_gestos.sensibilidad_cambiada.connect(
            lambda valor: self.accion_signal.emit(f"sensibilidad_gestos:{valor}"))
        self.menu_gestos.activar.connect(lambda: self.accion_signal.emit("activar_gestos"))
        self.menu_gestos.desactivar.connect(lambda: self.accion_signal.emit("desactivar_gestos"))

        self.setObjectName("BaseVozIsla")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._build_ui()
        self._aplicar_paleta()

    def aplicar_siempre_encima(self, encima):
        ventana = self.window()
        if ventana is not None and ventana is not self and hasattr(ventana, "mantener_encima"):
            ventana.mantener_encima(encima)

    def setWindowOpacity(self, value):
        alpha = max(0.0, min(1.0, float(value)))
        self._opacidad_fondo_isla = alpha
        ventana = self.window()
        if ventana is not None and ventana is not self and hasattr(ventana, "actualizar_opacidad"):
            ventana.opacidad_hud = alpha
        self._pintar_fondo_isla(alpha)
        if ventana is not None and ventana is not self and hasattr(ventana, "actualizar_opacidad"):
            ventana.actualizar_opacidad()

    def windowOpacity(self):
        return self._opacidad_fondo_isla

    def _build_ui(self):
        fuera = QVBoxLayout(self)
        fuera.setContentsMargins(0, 0, 0, 0)
        self.panel = QFrame()
        self.panel.setObjectName("HudPanel")
        fuera.addWidget(self.panel)

        dentro = QVBoxLayout(self.panel)
        dentro.setContentsMargins(4, 2, 4, 4)
        dentro.setSpacing(9)

        self.hero_hud = TarjetaLuz("#5eb6ff", intensidad=0.78, radio=18)
        self.hero_hud.setObjectName("HeroHudIsla")
        hero_h = QHBoxLayout(self.hero_hud)
        hero_h.setContentsMargins(14, 12, 14, 12)
        hero_h.setSpacing(12)

        hero_txt = QVBoxLayout()
        hero_txt.setSpacing(4)
        fila_tit = QHBoxLayout()
        fila_tit.setSpacing(8)
        self.lbl_presencia = QLabel("Te escucho.")
        self.lbl_presencia.setObjectName("PresenciaHud")
        fila_tit.addWidget(self.lbl_presencia)
        self.pulso_hud = PulsoEstado("EN VIVO", "#5eb6ff")
        fila_tit.addWidget(self.pulso_hud)
        fila_tit.addStretch(1)
        hero_txt.addLayout(fila_tit)

        self.lbl_detalle = QLabel("puedes hablar directamente")
        self.lbl_detalle.setObjectName("DetalleHud")
        self.lbl_detalle.setWordWrap(True)
        hero_txt.addWidget(self.lbl_detalle)
        hero_txt.addSpacing(2)

        self.lbl_gestos = QLabel()
        self.lbl_gestos.setWordWrap(True)
        hero_txt.addWidget(self.lbl_gestos)
        hero_h.addLayout(hero_txt, 1)

        col_der = QVBoxLayout()
        col_der.setSpacing(4)
        col_der.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.orbe = EspectroWidget(paleta=self.paleta, forma="enjambre", tam=96)
        self.orbe.setFixedSize(62, 62)
        col_der.addWidget(self.orbe, 0, Qt.AlignmentFlag.AlignCenter)
        self.barras_hud = BarrasVivas("#5eb6ff")
        col_der.addWidget(self.barras_hud, 0, Qt.AlignmentFlag.AlignCenter)
        hero_h.addLayout(col_der)
        dentro.addWidget(self.hero_hud)

        self.contenido = QWidget()
        contenido_v = QVBoxLayout(self.contenido)
        contenido_v.setContentsMargins(0, 0, 0, 0)
        contenido_v.setSpacing(8)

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
        self.btn_herramientas.setIcon(icono_vector("herramientas", "#9a9aa7", tam=13))
        self.btn_herramientas.setIconSize(QSize(13, 13))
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

        self.fila_consola = self._crear_fila("consola", "Ir a conversación  →", "",
                                             lambda: self.accion_signal.emit("toggle_consola"))
        self.fila_consola.setObjectName("AbrirKalixHud")
        contenido_v.addWidget(self.fila_consola)
        dentro.addWidget(self.contenido)

        self._herramientas_abiertas = bool(self.config.get("Overlay", "herramientas_abiertas"))
        self._reflejar_disposicion()

    def _crear_fila(self, icono, nombre, atajo, accion, mosaico=False):
        fila = FilaAccion(icono, nombre, atajo, mosaico=mosaico)
        fila.pulsada.connect(accion)
        self.filas.append(fila)
        return fila

    def _pintar_fondo_isla(self, valor):
        alpha = max(0.0, min(1.0, float(valor)))
        self._opacidad_fondo_isla = alpha
        fondo = "transparent" if alpha <= 0.01 else f"rgba(18, 18, 26, {alpha:.3f})"
        self.panel.setStyleSheet(
            self._estilo_isla
            + f"QFrame#HudPanel {{ background: {fondo}; border: none; border-radius: 14px; }}"
        )

    def _reflejar_disposicion(self):
        self.herramientas.setVisible(self._herramientas_abiertas)
        self.btn_herramientas.setText("Menos herramientas  −" if self._herramientas_abiertas else "Más herramientas  +")

    def alternar_herramientas(self):
        self.extension_por_cambiar.emit()
        self._herramientas_abiertas = not self._herramientas_abiertas
        self.config.set("Overlay", "herramientas_abiertas", self._herramientas_abiertas)
        self._reflejar_disposicion()
        self.extension_cambiada.emit()

    def _aplicar_paleta(self):
        p = self.paleta
        self.setStyleSheet("QWidget#BaseVozIsla { background: transparent; border: none; }")
        self._estilo_isla = """
            QFrame#HudPanel {
                background: transparent;
                border: none;
            }
            QFrame#HudPanel > QWidget { background: transparent; }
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
        ventana = self.window()
        opacidad = getattr(ventana, "opacidad_hud", None) if ventana is not self else None
        self._pintar_fondo_isla(opacidad if opacidad is not None else self._opacidad_fondo_isla)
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

    def _marcar_fila(self, fila, activa, color=None):
        """Enciende o apaga una fila (grabando, silenciado, modo estudiante...)."""
        fila.activa = activa
        tono = color or self.paleta["senal"]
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
            colores_isla = {
                self.fila_mic: "#5eb6ff",
                self.fila_captura: "#8e7ce6",
                self.fila_leer: "#5ec4a8",
                self.fila_gestos: "#c99672",
                self.fila_consola: "#5eb6ff",
            }
            fila.icono.set_color(colores_isla.get(fila, "#a1a1aa"))

    def set_estado_gestos(self, estado):
        """Indicador independiente de voz: apagado, esperando llave o armado."""
        textos = {"apagado": "Gestos · apagados",
                  "esperando_llave": "Gestos · esperando palma y otra mano",
                  "armado": "Gestos · armado · puño para apagar"}
        self._estado_gestos = estado if estado in textos else "apagado"
        self.menu_gestos.set_estado(self._estado_gestos)
        self.menu_gestos.set_freno(self.config.get("Hotkeys", "kill_switch") or "ctrl+shift+q")
        self.lbl_gestos.setText(textos[self._estado_gestos])
        encendidos = self._estado_gestos != "apagado"
        self.fila_gestos.set_texto("Desactivar gestos" if encendidos else "Activar gestos")
        self._marcar_fila(self.fila_gestos, encendidos)
        color = "#5ec4a8" if self._estado_gestos == "armado" else "#9e9ea9"
        self.lbl_gestos.setStyleSheet(
            f"color: {color}; font-size: 11px; background: transparent;")
        self.lbl_gestos.setToolTip(
            "Pulsa «Activar gestos» o di «activa los gestos» para encenderlos. "
            "Una palma quieta habilita a la otra mano. "
            "Cierra la llave al recolocar. Ctrl+Shift+Q detiene KALIX.")

    def set_estado(self, estado, detalle=""):
        """reposo | escuchando | hablando | pensando | trabajando."""
        self._estado_voz = estado
        self.orbe.set_estado(estado)
        self.tira.set_estado(estado)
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

        acento_isla = {
            "reposo": "#6c7a96",
            "escuchando": "#5eb6ff",
            "hablando": "#9e8cff",
            "pensando": "#5ec4a8",
            "trabajando": "#e69f45",
        }.get(estado, "#5eb6ff")
        self.hero_hud.set_acento(acento_isla, intensidad=0.50 if estado == "reposo" else 0.82)
        tag = {
            "reposo": "EN PAUSA",
            "escuchando": "EN VIVO",
            "hablando": "HABLANDO",
            "pensando": "PENSANDO",
            "trabajando": "TRABAJANDO",
        }.get(estado, "EN VIVO")
        self.pulso_hud.configurar(tag, acento_isla, vivo=estado != "reposo")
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
        self.orbe.set_nivel(nivel)
        self.tira.set_nivel(nivel)

    def set_bandas(self, bandas):
        self.orbe.set_bandas(bandas)
        self.tira.set_bandas(bandas)

    def aplicar_paleta_nueva(self, paleta):
        self.paleta = paleta
        self._aplicar_paleta()

    def toggle_rec(self):
        if not self.motor_macros.grabando:
            self.motor_macros.iniciar_grabacion(self.window())
            self.fila_rec.set_texto("Grabando... (clic para parar)")
            self._marcar_fila(self.fila_rec, True, "#ff5c7a")
            return

        eventos_capturados = self.motor_macros.detener_escucha()
        self.fila_rec.set_texto("Guardando macro...")

        nombre, ok = QInputDialog.getText(
            self, "Córtex Motor", "Asigna un nombre a esta macro (ej: abrir_correo):"
        )

        if ok and nombre.strip():
            self.motor_macros.guardar_eventos(nombre.strip(), eventos_capturados)
        else:
            self.motor_macros.guardar_eventos(f"macro_auto_{int(time.time())}", eventos_capturados)

        self.fila_rec.set_texto("Grabar macro")
        self._marcar_fila(self.fila_rec, False)

    def toggle_microfono(self):
        self.accion_signal.emit("toggle_microfono")

    def reflejar_microfono(self, silenciado):
        silenciado = bool(silenciado)
        self.micro_silenciado = silenciado
        if silenciado:
            self.fila_mic.set_texto("Micrófono silenciado")
            self.fila_mic.icono.nombre = "silencio"
            self._marcar_fila(self.fila_mic, True, "#e06c75")
        else:
            self.fila_mic.set_texto("Silenciar micrófono")
            self.fila_mic.icono.nombre = "microfono"
            self._marcar_fila(self.fila_mic, False)
        self.fila_mic.icono.update()

    def marcar_modo_estudiante(self, activo):
        self._marcar_fila(self.fila_estudiante, bool(activo))
