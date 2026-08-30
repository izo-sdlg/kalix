import sys
import time

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLabel, QInputDialog,
    QApplication, QGraphicsDropShadowEffect
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor

import kalix_console  # noqa: F401
import kalix_paletas
from kalix_espectro import EspectroWidget
from kalix_iconos import BotonIcono
from config_manager import ConfigManager
from macro_engine import MacroEngine


class FilaAccion(QFrame):
    """
    Una acción del HUD: icono dibujado, nombre y su atajo.

    La fila entera es el botón (no solo el icono): es más fácil de acertar
    con el ratón y deja sitio para leer qué hace cada cosa, que era el
    problema de la barra de emojis anterior.
    """

    pulsada = pyqtSignal()

    def __init__(self, icono, nombre, atajo="", parent=None):
        super().__init__(parent)
        self.setObjectName("FilaHud")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.activa = False

        caja = QHBoxLayout(self)
        caja.setContentsMargins(9, 6, 9, 6)
        caja.setSpacing(9)

        self.icono = BotonIcono(icono, "", "#ffffff", 18)
        self.icono.setObjectName("IconoFila")
        self.icono.setEnabled(False)  # decorativo: el clic lo recoge la fila
        self.icono.setStyleSheet("QPushButton#IconoFila { background: transparent; border: none; }")

        self.lbl_nombre = QLabel(nombre)
        self.lbl_nombre.setObjectName("NombreFila")
        self.lbl_atajo = QLabel(atajo)
        self.lbl_atajo.setObjectName("AtajoFila")
        # Sin atajo no hay chip: si no, quedaba un recuadro vacío colgando.
        self.lbl_atajo.setVisible(bool(atajo))

        caja.addWidget(self.icono)
        caja.addWidget(self.lbl_nombre, 1)
        caja.addWidget(self.lbl_atajo)

    def mouseReleaseEvent(self, evento):
        if evento.button() == Qt.MouseButton.LeftButton and self.rect().contains(evento.pos()):
            self.pulsada.emit()
        super().mouseReleaseEvent(evento)

    def set_texto(self, nombre):
        self.lbl_nombre.setText(nombre)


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

    ANCHO = 296
    ALTO = 340

    def __init__(self, config=None):
        super().__init__()
        self.old_pos = None
        self.config = config or ConfigManager()
        self.motor_macros = MacroEngine()
        self.micro_silenciado = False
        self.paleta = kalix_paletas.obtener(self.config.get("GUI", "paleta"))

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
        encima = bool(encima)
        if encima == bool(self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint):
            return
        visible = self.isVisible()
        self.setWindowFlags(self._banderas(encima))
        if visible:
            self.show()

    def _setup_window(self):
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
            y = max(pantalla.top(), min(int(y), pantalla.bottom() - self.ALTO))
            return x, y
        except Exception:
            return 100, 100

    # ==========================================================
    # 🎨 INTERFAZ
    # ==========================================================
    def _build_ui(self):
        fuera = QVBoxLayout(self)
        # Margen para que quepa la sombra: sin él, Qt la recorta.
        fuera.setContentsMargins(12, 10, 12, 14)

        self.panel = QFrame()
        self.panel.setObjectName("HudPanel")
        sombra = QGraphicsDropShadowEffect(self)
        sombra.setBlurRadius(34)
        sombra.setOffset(0, 10)
        sombra.setColor(QColor(0, 0, 0, 190))
        self.panel.setGraphicsEffect(sombra)
        fuera.addWidget(self.panel)

        dentro = QVBoxLayout(self.panel)
        dentro.setContentsMargins(0, 0, 0, 11)
        dentro.setSpacing(0)

        # ---------- zona de agarre ----------
        self.agarre = QFrame()
        self.agarre.setObjectName("HudAgarre")
        self.agarre.setFixedHeight(30)
        agarre_h = QHBoxLayout(self.agarre)
        agarre_h.setContentsMargins(11, 0, 8, 0)
        agarre_h.setSpacing(9)

        self.rayas = QFrame()
        self.rayas.setObjectName("Rayas")
        self.rayas.setFixedSize(20, 3)
        self.lbl_title = QLabel("KALIX HUD")
        self.lbl_title.setObjectName("TituloHud")
        self.btn_close = BotonIcono("cerrar", "Ocultar esta barra", "#ffffff", 18)
        self.btn_close.setObjectName("CerrarHud")
        self.btn_close.clicked.connect(self.cerrar_overlay)

        agarre_h.addWidget(self.rayas)
        agarre_h.addWidget(self.lbl_title)
        agarre_h.addStretch()
        agarre_h.addWidget(self.btn_close)
        dentro.addWidget(self.agarre)

        # ---------- estado + espectro ----------
        cuerpo = QVBoxLayout()
        cuerpo.setContentsMargins(11, 10, 11, 0)
        cuerpo.setSpacing(9)

        fila_estado = QHBoxLayout()
        fila_estado.setSpacing(10)
        self.orbe = EspectroWidget(paleta=self.paleta, forma="aro", tam=42)
        fila_estado.addWidget(self.orbe)

        textos = QVBoxLayout()
        textos.setSpacing(1)
        self.lbl_estado = QLabel("ESCUCHANDO")
        self.lbl_estado.setObjectName("EstadoHud")
        self.lbl_detalle = QLabel("di «kalix» para despertarme")
        self.lbl_detalle.setObjectName("DetalleHud")
        textos.addWidget(self.lbl_estado)
        textos.addWidget(self.lbl_detalle)
        fila_estado.addLayout(textos, 1)
        cuerpo.addLayout(fila_estado)

        self.tira = EspectroWidget(paleta=self.paleta, forma="lineal")
        self.tira.setMinimumHeight(30)
        self.tira.setMaximumHeight(30)
        cuerpo.addWidget(self.tira)

        # ---------- acciones ----------
        self.filas = []
        self.fila_rec = self._crear_fila("rec", "Grabar macro", "", self.toggle_rec)
        self.fila_mic = self._crear_fila("microfono", "Silenciar micrófono", "F3", self.toggle_microfono)
        self.fila_captura = self._crear_fila(
            "captura", "Captura de pantalla", "F2", lambda: self.accion_signal.emit("captura"))
        self.fila_leer = self._crear_fila(
            "leer", "Leer la pantalla", "", lambda: self.accion_signal.emit("leer_pantalla"))
        self.fila_estudiante = self._crear_fila(
            "estudio", "Modo estudiante", "F1", lambda: self.accion_signal.emit("modo_estudiante"))
        self.fila_trabajo = self._crear_fila(
            "trabajo", "Modo trabajo", "", lambda: self.accion_signal.emit("modo_trabajo"))
        self.fila_consola = self._crear_fila(
            "consola", "Mostrar la consola", "", lambda: self.accion_signal.emit("toggle_consola"))

        for fila in self.filas:
            cuerpo.addWidget(fila)

        dentro.addLayout(cuerpo)
        self.adjustSize()

    def _crear_fila(self, icono, nombre, atajo, accion):
        fila = FilaAccion(icono, nombre, atajo)
        fila.pulsada.connect(accion)
        self.filas.append(fila)
        return fila

    def _aplicar_paleta(self):
        """Todo el HUD sale de la misma paleta que la ventana principal."""
        p = self.paleta
        senal = p["senal"]
        texto = p["texto"]
        tenue = p["texto_tenue_solido"]
        vidrio = kalix_paletas.rgba(p["lienzo"], 0.96)
        ui = "'Segoe UI Variable Text', 'Segoe UI', sans-serif"
        mono = "Consolas, 'Cascadia Mono', monospace"

        self.panel.setStyleSheet(f"""
            QFrame#HudPanel {{
                background: {vidrio};
                border: 1px solid rgba(255,255,255,0.12);
                border-radius: 16px;
            }}
            QFrame#HudAgarre {{
                background: transparent;
                border: none;
                border-bottom: 1px solid rgba(255,255,255,0.07);
            }}
            QFrame#Rayas {{
                background: rgba(255,255,255,0.20);
                border: none;
                border-radius: 2px;
            }}
            QLabel#TituloHud {{
                color: {tenue};
                font-family: {mono};
                font-size: 9px;
                letter-spacing: 3px;
                background: transparent;
            }}
            QLabel#EstadoHud {{
                color: {senal};
                font-family: {mono};
                font-size: 9px;
                letter-spacing: 3px;
                background: transparent;
            }}
            QLabel#DetalleHud {{
                color: {tenue};
                font-family: {ui};
                font-size: 11px;
                background: transparent;
            }}
            QFrame#FilaHud {{
                background: rgba(255,255,255,0.045);
                border: 1px solid transparent;
                border-radius: 9px;
            }}
            QFrame#FilaHud:hover {{
                background: rgba(255,255,255,0.10);
            }}
            QLabel#NombreFila {{
                color: {texto};
                font-family: {ui};
                font-size: 12px;
                background: transparent;
            }}
            QLabel#AtajoFila {{
                color: {tenue};
                font-family: {mono};
                font-size: 9px;
                border: 1px solid rgba(255,255,255,0.14);
                border-radius: 4px;
                padding: 1px 5px;
                background: transparent;
            }}
            QPushButton#CerrarHud {{ background: transparent; border: none; }}
        """)

        self.btn_close.set_color(tenue)
        for fila in self.filas:
            fila.icono.set_color(senal if fila.activa else tenue)
        self.orbe.set_paleta(p)
        self.tira.set_paleta(p)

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
                QLabel#NombreFila {{ color: {tono}; font-family: 'Segoe UI'; font-size: 12px; background: transparent; }}
                QLabel#AtajoFila {{ color: {tono}; font-family: Consolas; font-size: 9px;
                                    border: 1px solid {kalix_paletas.rgba(tono, 0.42)};
                                    border-radius: 4px; padding: 1px 5px; background: transparent; }}
            """)
            fila.icono.set_color(tono)
        else:
            fila.setStyleSheet("")
            fila.icono.set_color(p["texto_tenue_solido"])

    # ==========================================================
    # 🔦 ESTADO (lo empuja kalix_window)
    # ==========================================================
    def set_estado(self, estado):
        """reposo | escuchando | hablando — mismo lenguaje que la ventana."""
        self.orbe.set_estado(estado)
        self.tira.set_estado(estado)
        self.lbl_estado.setText(estado.upper())
        self.lbl_detalle.setText({
            "reposo": "micrófono en pausa",
            "escuchando": "di «kalix» para despertarme",
            "hablando": "KALIX está respondiendo",
        }.get(estado, ""))

        p = self.paleta
        color = {"reposo": p["texto_tenue_solido"],
                 "escuchando": p["senal"],
                 "hablando": p["segundo"]}.get(estado, p["senal"])
        self.lbl_estado.setStyleSheet(
            f"color: {color}; font-family: Consolas; font-size: 9px;"
            f" letter-spacing: 3px; background: transparent;"
        )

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
            self.motor_macros.iniciar_grabacion(self)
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
        if silenciado:
            self.fila_mic.set_texto("Micrófono silenciado")
            self.fila_mic.icono.nombre = "silencio"
            self._marcar_fila(self.fila_mic, True, "#ff5c7a")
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
        if event.button() == Qt.MouseButton.LeftButton:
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
