"""Compañía de escritorio de Kalix, dibujada en Qt y sin recursos externos.

Es una ventana sin propietario: ocultar o minimizar la ventana principal no
oculta la mascota. El controlador de la aplicación decide su ciclo de vida.
"""
import math
import time

from PyQt6.QtCore import Qt, QTimer, QPoint, QPointF, QRectF, pyqtSignal
from PyQt6.QtGui import QColor, QCursor, QPainter, QPainterPath, QPen, QLinearGradient, QRadialGradient
from PyQt6.QtWidgets import QApplication, QMenu, QWidget, QFrame, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton

import kalix_paletas
from kalix_estilo import controles_materia


class BarraMascota(QFrame):
    """Acciones de proximidad: aparece sin tomar el foco del trabajo."""
    def __init__(self, mascota):
        super().__init__(mascota, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.mascota = mascota
        self.en_isla = False
        self.setObjectName("BarraMascota")
        self.setWindowTitle("Mimo · Opciones")
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(292)
        caja = QVBoxLayout(self)
        caja.setContentsMargins(14, 12, 14, 12)
        caja.setSpacing(9)
        cabecera = QHBoxLayout()
        self.cabecera = cabecera
        self.estado = QLabel("MIMO / CONTIGO")
        self.estado.setProperty("papel", "ceja")
        self.saludo = QPushButton("Salúdame")
        self.saludo.clicked.connect(mascota.saludar)
        cabecera.addWidget(self.estado, 1)
        cabecera.addWidget(self.saludo)
        caja.addLayout(cabecera)
        rejilla = QGridLayout()
        rejilla.setSpacing(6)
        self.abrir = self._boton("Abrir Kalix", mascota.abrir_solicitado.emit)
        self.contexto = self._boton("Aquí mismo", mascota.contexto_solicitado.emit)
        self.microfono = self._boton("Silenciar", mascota.microfono_solicitado.emit)
        self.ocultar = self._boton("Ocultar a Mimo", mascota.ocultar_solicitado.emit)
        for i, b in enumerate((self.abrir, self.contexto, self.microfono, self.ocultar)):
            rejilla.addWidget(b, i // 2, i % 2)
        caja.addLayout(rejilla)
        self.aplicar_paleta(mascota.paleta)

    def integrar_en_isla(self):
        from PyQt6.QtCore import QSize
        from disenos.isla.tema import PulsoEstado, TarjetaLuz, icono_vector

        self.en_isla = True
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        self.setMinimumWidth(0)
        self.setMaximumWidth(16777215)
        caja = self.layout()
        caja.setContentsMargins(4, 2, 4, 4)
        caja.setSpacing(10)
        # La barra ya pertenece a la isla. El personaje vive en un escenario
        # TwoCode con luz reactiva y controles bento a la derecha.
        self.mascota.setParent(self, Qt.WindowType.Widget)
        self.mascota.setCursor(Qt.CursorShape.PointingHandCursor)
        cabecera = self.cabecera
        cabecera.removeWidget(self.estado)
        cabecera.removeWidget(self.saludo)
        cabecera.setSpacing(8)
        ico_mimo = QLabel()
        ico_mimo.setPixmap(icono_vector("mimo", "#5eb6ff", tam=17).pixmap(QSize(17, 17)))
        cabecera.addWidget(ico_mimo)
        titulo = QLabel("Mimo")
        titulo.setObjectName("NombreMimo")
        cabecera.addWidget(titulo)
        self.pulso_mimo = PulsoEstado("EN VIVO", "#5eb6ff")
        cabecera.addWidget(self.pulso_mimo)
        cabecera.addStretch(1)
        cabecera.addWidget(self.ocultar)
        self.ocultar.setText("Ocultar")
        self.abrir.setText("Volver al espacio")
        self.contexto.setText("Traer texto copiado")
        self.saludo.setIcon(icono_vector("brillo", "#09090b", tam=15))
        self.saludo.setIconSize(QSize(15, 15))
        self.microfono.setIcon(icono_vector("microfono", "#5eb6ff", tam=15))
        self.microfono.setIconSize(QSize(15, 15))
        self.abrir.setIcon(icono_vector("espacio", "#a896ff", tam=15))
        self.abrir.setIconSize(QSize(15, 15))
        self.contexto.setIcon(icono_vector("portapapeles", "#5ec4a8", tam=15))
        self.contexto.setIconSize(QSize(15, 15))

        rejilla = caja.takeAt(1).layout()
        self.acciones = QWidget()
        self.acciones.setObjectName("AccionesMimo")
        col_der = QVBoxLayout(self.acciones)
        col_der.setContentsMargins(0, 0, 0, 0)
        col_der.setSpacing(8)
        self.estado.setWordWrap(True)
        col_der.addWidget(self.estado)
        col_der.addWidget(self.saludo)
        grid_acc = QGridLayout()
        grid_acc.setContentsMargins(0, 0, 0, 0)
        grid_acc.setSpacing(7)
        grid_acc.addWidget(self.microfono, 0, 0, 1, 2)
        grid_acc.addWidget(self.abrir, 1, 0)
        grid_acc.addWidget(self.contexto, 1, 1)
        col_der.addLayout(grid_acc)
        col_der.addStretch(1)
        # Retiramos la rejilla anterior vacía
        del rejilla

        self.escenario = TarjetaLuz("#5eb6ff", intensidad=0.82, radio=18, interactiva=True)
        self.escenario.setObjectName("EscenarioMimo")
        self.escenario.setFixedWidth(max(146, self.mascota.width() + 34))
        esc_l = QVBoxLayout(self.escenario)
        esc_l.setContentsMargins(10, 10, 10, 10)
        esc_l.setSpacing(4)
        esc_l.addWidget(self.mascota, 1, Qt.AlignmentFlag.AlignCenter)
        pista = QLabel("Clic para saludar")
        pista.setObjectName("PistaMimo")
        pista.setAlignment(Qt.AlignmentFlag.AlignCenter)
        esc_l.addWidget(pista)

        cuerpo = QHBoxLayout()
        cuerpo.setSpacing(12)
        cuerpo.addWidget(self.escenario)
        cuerpo.addWidget(self.acciones, 1)
        caja.addLayout(cuerpo, 1)
        self.mostrar = QPushButton("Mostrar a Mimo")
        self.mostrar.setObjectName("SaludoMimo")
        self.mostrar.clicked.connect(self.mascota.mostrar_solicitado.emit)
        caja.addWidget(self.mostrar)
        for boton in (self.saludo, self.microfono, self.abrir, self.contexto, self.ocultar, self.mostrar):
            boton.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.mascota.reflejar_microfono(self.mascota.micro_silenciado)
        self.mascota._actualizar_ayuda()
        self.aplicar_paleta(self.mascota.paleta)

    def reflejar_visible(self, visible):
        self.acciones.setVisible(visible)
        if hasattr(self, "escenario"):
            self.escenario.setVisible(visible)
        if hasattr(self, "pulso_mimo"):
            self.pulso_mimo.setVisible(visible)
        self.ocultar.setVisible(visible)
        self.mostrar.setVisible(not visible)

    def _boton(self, nombre, accion):
        b = QPushButton(nombre)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(lambda: self._accion(accion))
        return b

    def _accion(self, accion):
        self.mascota.ocultar_opciones()
        accion()

    def aplicar_paleta(self, p):
        estilo = controles_materia(p) + f"""
            QFrame#BarraMascota {{ background: {p['lienzo']}; border: 1px solid {p.get('borde', p['superficie'])}; border-radius: 13px; }}
            QPushButton {{ padding: 5px 8px; font-size: 11px; min-height: 17px; }}
            QLabel[papel='ceja'] {{ font-size: 9px; letter-spacing: 1px; }}
        """
        if self.en_isla:
            estilo = """
                QFrame#BarraMascota, QWidget#AccionesMimo, QFrame#EscenarioMimo {
                    background: transparent;
                    border: none;
                }
                QLabel { background: transparent; color: #f5f5f7; }
                QLabel#NombreMimo { font-size: 16px; font-weight: 600; color: #f5f5f7; }
                QLabel#PistaMimo { color: rgba(255, 255, 255, 0.55); font-size: 10px; }
                QLabel[papel='ceja'] {
                    color: #9ed2ff;
                    font-size: 13px;
                    letter-spacing: 0;
                    font-weight: 600;
                    padding: 2px 0 4px 0;
                }
                QPushButton {
                    background: #14141b;
                    color: #ececf2;
                    border: 1px solid rgba(255, 255, 255, 0.09);
                    border-radius: 11px;
                    padding: 8px 11px;
                    font-size: 12px;
                    font-weight: 500;
                }
                QPushButton:hover {
                    background: #20202b;
                    border-color: rgba(255, 255, 255, 0.22);
                }
                QPushButton#SaludoMimo {
                    background: #f5f5f7;
                    color: #09090b;
                    border-color: #f5f5f7;
                    border-radius: 11px;
                    padding: 9px 14px;
                    font-weight: 600;
                }
                QPushButton#SaludoMimo:hover { background: #ffffff; }
            """
            self.saludo.setObjectName("SaludoMimo")
        self.setStyleSheet(estilo)

    def enterEvent(self, event):
        self.mascota._sobre_barra = True
        self.mascota.reloj_cerrar_opciones.stop()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.mascota._sobre_barra = False
        if not self.en_isla:
            self.mascota.reloj_cerrar_opciones.start()
        super().leaveEvent(event)

    def paintEvent(self, event):
        if self.en_isla:
            super().paintEvent(event)
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        paleta = self.mascota.paleta
        p.setBrush(QColor(paleta["lienzo"]))
        p.setPen(QPen(QColor(paleta.get("borde", paleta["superficie"])), 1))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 13, 13)
        p.end()


class MascotaEscritorio(QWidget):
    abrir_solicitado = pyqtSignal()
    ocultar_solicitado = pyqtSignal()
    mostrar_solicitado = pyqtSignal()
    microfono_solicitado = pyqtSignal()
    contexto_solicitado = pyqtSignal()
    posicion_cambiada = pyqtSignal(int, int)

    def __init__(self, config):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setWindowTitle("Mimo · Kalix")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.config = config
        self.paleta = kalix_paletas.obtener(config.get("GUI", "paleta"))
        self.estado = "reposo"
        self.ocupada = False
        self.movimiento = True
        self._inicio = time.monotonic()
        self._arrastre = None
        self._movida = False
        self._sobre = False
        self._sobre_barra = False
        self._inclinacion_arrastre = 0.0
        self._aterrizaje = -100.0
        self._gesto = "atento"
        self._gesto_inicio = self._inicio
        self._gesto_fin = self._inicio + 1.2
        self._proximo_gesto = self._inicio + 5
        self._turno_gesto = 0
        self._mirada_x = self._mirada_y = 0.0
        self._nivel = self._nivel_actual = 0.0
        self._nivel_ts = 0.0
        self.micro_silenciado = False
        self.barra = BarraMascota(self)
        self.reloj_abrir_opciones = QTimer(self)
        self.reloj_abrir_opciones.setSingleShot(True)
        self.reloj_abrir_opciones.setInterval(180)
        self.reloj_abrir_opciones.timeout.connect(self.mostrar_opciones)
        self.reloj_cerrar_opciones = QTimer(self)
        self.reloj_cerrar_opciones.setSingleShot(True)
        self.reloj_cerrar_opciones.setInterval(280)
        self.reloj_cerrar_opciones.timeout.connect(self._comprobar_salida)
        self.reloj_mensaje = QTimer(self)
        self.reloj_mensaje.setSingleShot(True)
        self.reloj_mensaje.setInterval(2200)
        self.reloj_mensaje.timeout.connect(self._actualizar_ayuda)
        self.reloj = QTimer(self)
        self.reloj.setInterval(17)
        self.reloj.setTimerType(Qt.TimerType.PreciseTimer)
        self._ultimo_latido = self._inicio
        self.reloj.timeout.connect(self._latir)
        self.aplicar_config()
        posicion = config.get("Mascota", "posicion")
        if isinstance(posicion, list) and len(posicion) == 2 and all(
                isinstance(n, int) and not isinstance(n, bool) for n in posicion):
            self.move(self.limitar_posicion(QPoint(*posicion)))
        else:
            self.colocar_en_esquina()
        app = QApplication.instance()
        app.screenRemoved.connect(self._pantallas_cambiadas)
        app.screenAdded.connect(self._pantallas_cambiadas)
        for pantalla in app.screens():
            pantalla.availableGeometryChanged.connect(self._pantallas_cambiadas)
        self._actualizar_ayuda()

    def aplicar_config(self):
        self.paleta = kalix_paletas.obtener(self.config.get("GUI", "paleta"))
        tam = self.config.get("Mascota", "tamano")
        try:
            tam = max(72, min(180, int(tam)))
        except (ValueError, TypeError):
            tam = 112
        self.setFixedSize(tam, round(tam * 1.2))
        self.movimiento = bool(self.config.get("Mascota", "animada"))
        self.barra.aplicar_paleta(self.paleta)
        self._sincronizar_reloj()
        self.update()

    def _pantallas_cambiadas(self, *_):
        if self.isWindow():
            self.move(self.limitar_posicion(self.pos()))

    def limitar_posicion(self, punto):
        pantallas = QApplication.screens()
        if not pantallas:
            return punto
        centro = punto + QPoint(self.width() // 2, self.height() // 2)
        pantalla = QApplication.screenAt(centro)
        if pantalla is None:
            pantalla = min(pantallas, key=lambda p: (
                p.availableGeometry().center() - centro).manhattanLength())
        zona = pantalla.availableGeometry()
        return QPoint(max(zona.left(), min(punto.x(), zona.right() - self.width() + 1)),
                      max(zona.top(), min(punto.y(), zona.bottom() - self.height() + 1)))

    def colocar_en_esquina(self):
        pantalla = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        if pantalla:
            zona = pantalla.availableGeometry()
            self.move(self.limitar_posicion(QPoint(zona.right() - self.width() - 20,
                                                  zona.bottom() - self.height() - 8)))

    def set_estado(self, estado):
        if estado in ("reposo", "escuchando", "hablando", "pensando", "trabajando"):
            anterior = self.estado
            cambio = estado != anterior
            self.estado = estado
            if cambio:
                if estado == "pensando":
                    self._iniciar_gesto("curioso", 1.6)
                elif estado == "trabajando":
                    self._iniciar_gesto("pasito", 1.8)
                elif anterior == "trabajando":
                    self._iniciar_gesto("asentir", 1.4)
                else:
                    self._iniciar_gesto("atento" if estado == "escuchando" else "asentir", 1.3)
            self._actualizar_ayuda()
            self.update()

    def set_detalle_ia(self, detalle):
        """Muestra en la barra de Mimo el paso real del agente/IA."""
        self._detalle_ia = (detalle or "").strip()
        self._actualizar_ayuda()
        self.update()

    def set_ocupada(self, ocupada):
        self.ocupada = bool(ocupada)
        self._actualizar_ayuda()
        self.update()

    def set_nivel(self, nivel):
        try:
            self._nivel = max(0.0, min(1.0, float(nivel)))
            self._nivel_ts = time.monotonic()
        except (ValueError, TypeError):
            pass

    def reflejar_microfono(self, silenciado):
        self.micro_silenciado = bool(silenciado)
        self.barra.microfono.setText("Activar micrófono" if silenciado else
                                     ("Silenciar micrófono" if self.barra.en_isla else "Silenciar"))
        if self.barra.en_isla:
            from PyQt6.QtCore import QSize
            from disenos.isla.tema import icono_vector
            ico = "silencio" if silenciado else "microfono"
            col = "#e06c75" if silenciado else "#5eb6ff"
            self.barra.microfono.setIcon(icono_vector(ico, col, tam=15))
            self.barra.microfono.setIconSize(QSize(15, 15))

    def _actualizar_ayuda(self):
        detalle = getattr(self, "_detalle_ia", "")
        if self.estado == "trabajando":
            texto = detalle or "Trabajando en tu tarea"
        elif self.estado == "pensando":
            texto = detalle or "Pensando respuesta"
        elif self.ocupada:
            texto = detalle or "Preparando tu resultado"
        else:
            texto = {
                "reposo": "Micrófono en pausa",
                "escuchando": "Escuchando",
                "hablando": "Hablando",
            }.get(self.estado, "Contigo")
        self.setAccessibleName(f"Mascota de Kalix. {texto}")
        if self.barra.en_isla:
            self.setToolTip("Clic para saludar · Doble clic para volver al espacio")
            if not self.reloj_mensaje.isActive():
                self.barra.estado.setText(texto)
            if self.estado == "trabajando" or self.ocupada:
                acento = "#e69f45"
            elif self.estado == "pensando":
                acento = "#5ec4a8"
            else:
                acento = {
                    "reposo": "#7ecbff", "escuchando": "#5eb6ff", "hablando": "#a896ff"
                }.get(self.estado, "#7ecbff")
            if hasattr(self.barra, "escenario"):
                self.barra.escenario.set_acento(acento)
            if hasattr(self.barra, "pulso_mimo"):
                if self.estado == "trabajando":
                    etiqueta = "TRABAJANDO"
                elif self.estado == "pensando":
                    etiqueta = "PENSANDO"
                elif self.ocupada:
                    etiqueta = "OCUPADO"
                else:
                    etiqueta = {
                        "reposo": "EN PAUSA", "escuchando": "ESCUCHANDO", "hablando": "HABLANDO"
                    }.get(self.estado, "EN VIVO")
                self.barra.pulso_mimo.configurar(etiqueta, acento, vivo=self.estado != "reposo" or self.ocupada)
            return
        self.setToolTip(f"Mimo · {texto}\nArrastra para mover · Doble clic para abrir Kalix\n"
                        "Pasa el ratón para ver opciones · Clic para saludar")
        etiqueta_barra = {
            "reposo": "A TU RITMO",
            "escuchando": "TE ESCUCHO",
            "hablando": "CONTIGO",
            "pensando": "PENSANDO",
            "trabajando": (detalle.upper()[:24] if detalle else "TRABAJANDO"),
        }.get(self.estado, "CONTIGO")
        self.barra.estado.setText(f"MIMO / {etiqueta_barra}")

    def _iniciar_gesto(self, nombre, duracion=2.2):
        ahora = time.monotonic()
        self._gesto = nombre
        self._gesto_inicio = ahora
        self._gesto_fin = ahora + duracion
        self._proximo_gesto = max(self._proximo_gesto, ahora + duracion + 4)
        self.update()

    def saludar(self):
        self._iniciar_gesto("saludo", 2.3)
        self.barra.estado.setText("¡Hola! Aquí estoy" if self.barra.en_isla else "¡HOLA! AQUÍ ESTOY")
        self.reloj_mensaje.start()
        self._sincronizar_reloj()

    def _latir(self):
        ahora = time.monotonic()
        pasos = min(0.060, ahora - self._ultimo_latido) / 0.033
        self._ultimo_latido = ahora
        mirada = 1 - 0.83 ** pasos
        nivel = 1 - 0.70 ** pasos
        if ahora >= self._proximo_gesto and self._arrastre is None and not self.ocupada and self.estado != "hablando":
            gestos = ("mirar", "estirar", "pasito", "saludo")
            self._iniciar_gesto(gestos[self._turno_gesto % len(gestos)], 2.6)
            self._turno_gesto += 1
            self._proximo_gesto = ahora + 7 + (self._turno_gesto % 3) * 2
        cursor = self.mapFromGlobal(QCursor.pos())
        x = max(-4, min(4, (cursor.x() - self.width() / 2) / 40))
        y = max(-2.5, min(2.5, (cursor.y() - self.height() / 2) / 60))
        self._mirada_x += (x - self._mirada_x) * mirada
        self._mirada_y += (y - self._mirada_y) * mirada
        objetivo = self._nivel if ahora - self._nivel_ts < 0.45 else 0.25
        self._nivel_actual += (objetivo - self._nivel_actual) * nivel
        self.update()

    def enterEvent(self, event):
        self._sobre = True
        self.reloj_cerrar_opciones.stop()
        if self._arrastre is None:
            self._iniciar_gesto("curioso", 1.5)
            if self.isWindow():
                self.reloj_abrir_opciones.start()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._sobre = False
        self.reloj_abrir_opciones.stop()
        if self.isWindow():
            self.reloj_cerrar_opciones.start()
        super().leaveEvent(event)

    def mostrar_opciones(self):
        if not self.isWindow():
            return
        if self.isVisible() and self._arrastre is None:
            self.barra.adjustSize()
            self._colocar_opciones()
            self.barra.show()
            self.barra.raise_()

    def ocultar_opciones(self):
        if self.barra.isWindow():
            self.barra.hide()
        self.reloj_abrir_opciones.stop()
        self.reloj_cerrar_opciones.stop()
        self._sobre_barra = False

    def _comprobar_salida(self):
        cursor = QCursor.pos()
        if (not self.geometry().contains(cursor) and not self.barra.geometry().contains(cursor)
                and not self._sobre_barra):
            self.ocultar_opciones()

    def _colocar_opciones(self):
        pantalla = QApplication.screenAt(self.geometry().center()) or QApplication.primaryScreen()
        if not pantalla:
            return
        zona = pantalla.availableGeometry()
        x = self.x() + (self.width() - self.barra.width()) // 2
        y = self.y() - self.barra.height() - 7
        if y < zona.top():
            y = self.y() + self.height() + 7
        self.barra.move(max(zona.left(), min(x, zona.right() - self.barra.width() + 1)),
                        max(zona.top(), min(y, zona.bottom() - self.barra.height() + 1)))

    def _sincronizar_reloj(self):
        if self.isVisible() and self.movimiento:
            if not self.reloj.isActive():
                self._ultimo_latido = time.monotonic()
                self.reloj.start()
        else:
            self.reloj.stop()

    def showEvent(self, event):
        if self.isWindow():
            self.move(self.limitar_posicion(self.pos()))
        else:
            self._actualizar_ayuda()
        self._sincronizar_reloj()
        super().showEvent(event)

    def hideEvent(self, event):
        self.reloj.stop()
        self.reloj_mensaje.stop()
        self.ocultar_opciones()
        super().hideEvent(event)

    def closeEvent(self, event):
        self.reloj.stop()
        self.reloj_mensaje.stop()
        self.ocultar_opciones()
        super().closeEvent(event)

    def mousePressEvent(self, event):
        if not self.isWindow():
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self._arrastre = event.globalPosition().toPoint() - self.pos()
            self._movida = False
            self.ocultar_opciones()
            self._sincronizar_reloj()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()

    def mouseMoveEvent(self, event):
        if self._arrastre is not None and event.buttons() & Qt.MouseButton.LeftButton:
            punto = event.globalPosition().toPoint() - self._arrastre
            self._inclinacion_arrastre = max(-14, min(14, (punto.x() - self.x()) * 0.6))
            if (punto - self.pos()).manhattanLength() >= 3:
                self._movida = True
            self.move(self.limitar_posicion(punto))
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self._movida:
                self.posicion_cambiada.emit(self.x(), self.y())
                self._aterrizaje = time.monotonic()
                self._iniciar_gesto("asentir", 1.1)
            else:
                self.saludar()
            self._arrastre = None
            self.setCursor(Qt.CursorShape.OpenHandCursor if self.isWindow() else Qt.CursorShape.PointingHandCursor)
            self._sincronizar_reloj()
            self.update()
            event.accept()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._arrastre = None
            self.abrir_solicitado.emit()
            event.accept()

    def contextMenuEvent(self, event):
        if self.barra.en_isla:
            self.barra.saludo.setFocus()
            event.accept()
            return
        menu = QMenu(self)
        self.ocultar_opciones()
        menu.addAction("Saludar a Mimo", self.saludar)
        menu.addAction("Abrir Kalix", self.abrir_solicitado.emit)
        menu.addAction("Aquí mismo · usar texto copiado", self.contexto_solicitado.emit)
        menu.addAction("Silenciar / activar micrófono", self.microfono_solicitado.emit)
        menu.addSeparator()
        if self.isWindow():
            menu.addAction("Volver a la esquina", self._volver_a_esquina)
        menu.addAction("Ocultar mascota", self.ocultar_solicitado.emit)
        menu.exec(event.globalPos())

    def _volver_a_esquina(self):
        self.colocar_en_esquina()
        self.posicion_cambiada.emit(self.x(), self.y())

    def _pose(self, ahora=None):
        ahora = time.monotonic() if ahora is None else ahora
        t = ahora - self._inicio if self.movimiento else 0.5
        gesto = self._gesto if self.movimiento and ahora < self._gesto_fin else ""
        progreso = max(0, min(1, (ahora - self._gesto_inicio) / max(0.1, self._gesto_fin - self._gesto_inicio)))
        envolvente = math.sin(progreso * math.pi) if gesto else 0
        pose = {"t": t, "y": math.sin(t * 2.5) * 1.8, "giro": self._mirada_x * 0.5,
                "escala": 1.0, "paso": 0.0, "brazo": 0.0, "ojos": "normales",
                "parpadeo": (t % 4.8) > 4.64, "mirada_x": self._mirada_x, "mirada_y": self._mirada_y}
        if self.estado == "escuchando":
            pose["giro"] += math.sin(t * 1.4) * 2.3
            pose["brazo"] = -8
        elif self.estado == "hablando":
            pose["y"] += math.sin(t * 7.4) * 1.6
            pose["giro"] += math.sin(t * 3.1) * 3.0
            pose["brazo"] = -18 - abs(math.sin(t * 3.5)) * 20
            pose["ojos"] = "contentos"
        elif self.estado == "pensando":
            pose["mirada_y"] = -2.6 + math.sin(t * 1.8) * 0.8
            pose["giro"] += math.sin(t * 1.9) * 5.0
            pose["brazo"] = -22 + math.sin(t * 2.3) * 6
        elif self.estado == "trabajando":
            pose["y"] += math.sin(t * 5.2) * 1.4
            pose["mirada_y"] = -1.8 + math.sin(t * 3.0) * 0.9
            pose["giro"] += math.sin(t * 2.6) * 4.5
            pose["paso"] = math.sin(t * 6.5) * 2.6
            pose["brazo"] = -34 + math.sin(t * 9.0) * 14
        if self.ocupada and self.estado not in ("pensando", "trabajando"):
            pose["mirada_y"] = -2 + math.sin(t * 2.2)
            pose["giro"] = math.sin(t * 1.3) * 4
            pose["paso"] = math.sin(t * 5) * 2
        if gesto == "saludo":
            pose["brazo"] = (-143 + math.sin(t * 9) * 23) * envolvente
            pose["giro"] += -7 * envolvente
            pose["ojos"] = "contentos"
            pose["y"] -= abs(math.sin(progreso * math.pi * 2)) * 4
        elif gesto == "estirar":
            pose["escala"] += envolvente * 0.08
            pose["brazo"] = -140 * envolvente
            pose["parpadeo"] = True
        elif gesto == "pasito":
            pose["paso"] = math.sin(progreso * math.pi * 6) * 5 * envolvente
            pose["y"] -= abs(math.sin(progreso * math.pi * 6)) * 3 * envolvente
            pose["giro"] += math.sin(progreso * math.pi * 6) * 3
        elif gesto == "curioso":
            pose["giro"] += 9 * envolvente
            pose["mirada_y"] -= 2
        elif gesto == "mirar":
            pose["mirada_x"] = math.sin(progreso * math.pi * 3) * 4
            pose["giro"] += pose["mirada_x"]
        elif gesto in ("atento", "asentir"):
            pose["y"] -= math.sin(progreso * math.pi * 3) * 2 * envolvente
        if self._arrastre is not None:
            pose.update(y=-7, giro=self._inclinacion_arrastre, escala=1.04,
                        paso=math.sin(t * 12) * 4, brazo=-65, ojos="sorpresa", parpadeo=False)
        elif self.movimiento and 0 <= ahora - self._aterrizaje < 0.9:
            u = ahora - self._aterrizaje
            muelle = math.sin(u * 21) * math.exp(-u * 5)
            pose["y"] -= abs(muelle) * 6
            pose["giro"] += self._inclinacion_arrastre * math.cos(u * 18) * math.exp(-u * 5)
            pose["escala"] += muelle * 0.06
        return pose

    def paintEvent(self, event):
        pose = self._pose()
        t = pose["t"]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(self.width() / 112, self.height() / 134)

        # Color de luz semántica del compañero (mantiene esencia Kalix)
        if self.estado == "trabajando" or self.ocupada:
            luz = QColor("#e69f45")
        elif self.estado == "pensando":
            luz = QColor("#5ec4a8")
        elif self.estado == "hablando":
            luz = QColor("#a896ff")
        elif self.estado == "escuchando":
            luz = QColor("#5eb6ff")
        elif self.micro_silenciado:
            luz = QColor("#98a6c4")
        else:
            luz = QColor("#7ecbff")

        # Sombra suave flotante en el suelo (respira con el movimiento vertical)
        sombra_escala = max(0.75, 1.0 - max(0.0, -pose["y"]) * 0.03)
        sombra_w = 52 * sombra_escala
        sombra_grad = QRadialGradient(QPointF(56, 126), sombra_w * 0.65)
        sombra_grad.setColorAt(0.0, QColor(0, 0, 0, 75))
        sombra_grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(sombra_grad)
        p.drawEllipse(QRectF(56 - sombra_w / 2, 122, sombra_w, 8))

        p.translate(56, 102 + pose["y"])
        p.rotate(pose["giro"])
        p.scale(2 - pose["escala"], pose["escala"])
        p.translate(-56, -102)

        # Halo ambiental muy suave detrás de Mimo
        halo_fondo = QRadialGradient(QPointF(56, 66), 50)
        halo_fondo.setColorAt(0.0, QColor(luz.red(), luz.green(), luz.blue(), 34))
        halo_fondo.setColorAt(1.0, QColor(luz.red(), luz.green(), luz.blue(), 0))
        p.setBrush(halo_fondo)
        p.drawEllipse(QPointF(56, 66), 50, 50)

        # Patitas redondeadas compactas (grafito suave con brillo)
        for x, paso in ((37, pose["paso"]), (60, -pose["paso"])):
            pie_grad = QLinearGradient(x, 104, x + 15, 118)
            pie_grad.setColorAt(0.0, QColor("#363a49"))
            pie_grad.setColorAt(1.0, QColor("#1c1f29"))
            p.setBrush(pie_grad)
            p.setPen(QPen(QColor(255, 255, 255, 28), 0.9))
            p.drawRoundedRect(QRectF(x + paso * 0.25, 106 - abs(paso) * 0.7, 15, 12), 6, 6)

        # Cuerpo inferior perla (pequeño torso cápsula redondeado)
        torso_grad = QLinearGradient(36, 84, 76, 112)
        torso_grad.setColorAt(0.0, QColor("#eef1f8"))
        torso_grad.setColorAt(0.65, QColor("#d5dbe8"))
        torso_grad.setColorAt(1.0, QColor("#b3bccf"))
        p.setBrush(torso_grad)
        p.setPen(QPen(QColor(255, 255, 255, 120), 1.0))
        p.drawRoundedRect(QRectF(34, 83, 44, 28), 14, 14)

        # Bracitos flotantes orgánicos perla (saludan y gesticulan)
        for x, angulo in ((24, 14 - pose["brazo"] * 0.35), (88, pose["brazo"])):
            p.save()
            p.translate(x, 86)
            p.rotate(angulo)
            brazo_grad = QLinearGradient(-6, 0, 6, 20)
            brazo_grad.setColorAt(0.0, QColor("#f7f9fd"))
            brazo_grad.setColorAt(1.0, QColor("#c6cedf"))
            p.setBrush(brazo_grad)
            p.setPen(QPen(QColor(255, 255, 255, 110), 0.9))
            p.drawRoundedRect(QRectF(-5.5, -2, 11, 21), 5.5, 5.5)
            p.restore()

        # Orejitas cápsula laterales (grafito con arito luminoso)
        for ox in (16.5, 86.5):
            p.setBrush(QColor("#232632"))
            p.setPen(QPen(QColor(luz.red(), luz.green(), luz.blue(), 120), 1.1))
            p.drawRoundedRect(QRectF(ox, 49, 9, 24), 4.5, 4.5)

        # Antena elegante con bolita luminosa
        antena_x = 56 + math.sin(t * 2.0) * 3.5 + pose["mirada_x"] * 0.8
        p.setPen(QPen(QColor("#bcc4d6"), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(56, 30), QPointF(antena_x, 16))
        p.setPen(Qt.PenStyle.NoPen)
        ant_glow = QRadialGradient(QPointF(antena_x, 14), 10)
        ant_glow.setColorAt(0.0, QColor(luz.red(), luz.green(), luz.blue(), 170))
        ant_glow.setColorAt(1.0, QColor(luz.red(), luz.green(), luz.blue(), 0))
        p.setBrush(ant_glow)
        p.drawEllipse(QPointF(antena_x, 14), 10, 10)
        p.setBrush(luz.lighter(125))
        p.drawEllipse(QPointF(antena_x, 14), 4.2, 4.2)
        p.setBrush(QColor(255, 255, 255, 210))
        p.drawEllipse(QPointF(antena_x - 1.2, 12.8), 1.4, 1.4)

        # Cabeza perla redondeada con volumen 3D suave
        cabeza_rect = QRectF(21, 28, 70, 62)
        cabeza_grad = QRadialGradient(QPointF(44, 38), 58)
        cabeza_grad.setColorAt(0.0, QColor("#ffffff"))
        cabeza_grad.setColorAt(0.58, QColor("#eaeef7"))
        cabeza_grad.setColorAt(1.0, QColor("#c5cede"))
        p.setBrush(cabeza_grad)
        p.setPen(QPen(QColor(255, 255, 255, 165), 1.2))
        p.drawRoundedRect(cabeza_rect, 25, 25)

        # Visor negro brillante profundo
        visor = QRectF(28, 37, 56, 44)
        visor_grad = QLinearGradient(28, 37, 28, 81)
        visor_grad.setColorAt(0.0, QColor("#121520"))
        visor_grad.setColorAt(0.45, QColor("#08090e"))
        visor_grad.setColorAt(1.0, QColor("#050609"))
        p.setBrush(visor_grad)
        p.setPen(QPen(QColor("#2c3244"), 1.2))
        p.drawRoundedRect(visor, 17, 17)

        # Reflejo sutil de cristal en la esquina superior del visor
        reflejo_ruta = QPainterPath()
        reflejo_ruta.addRoundedRect(QRectF(32, 40, 26, 8), 4, 4)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 22))
        p.drawPath(reflejo_ruta)

        # Ojos expresivos luminosos dentro del visor
        dx, dy = pose["mirada_x"] * 1.15, pose["mirada_y"] * 1.15
        p.save()
        clip_visor = QPainterPath()
        clip_visor.addRoundedRect(visor.adjusted(2, 2, -2, -2), 15, 15)
        p.setClipPath(clip_visor)

        ojo_color = QColor("#ffffff")
        if pose["ojos"] == "contentos":
            # Mejillas rosadas tiernas al saludar o hablar
            for mx in (35, 77):
                mej = QRadialGradient(QPointF(mx + dx * 0.6, 67 + dy * 0.6), 7)
                mej.setColorAt(0.0, QColor(255, 130, 175, 110))
                mej.setColorAt(1.0, QColor(255, 130, 175, 0))
                p.setBrush(mej)
                p.drawEllipse(QPointF(mx + dx * 0.6, 67 + dy * 0.6), 7, 5)

        for cx in (44.0, 68.0):
            ex, ey = cx + dx, 57.0 + dy
            halo_ojo = QRadialGradient(QPointF(ex, ey), 12)
            halo_ojo.setColorAt(0.0, QColor(luz.red(), luz.green(), luz.blue(), 115))
            halo_ojo.setColorAt(1.0, QColor(luz.red(), luz.green(), luz.blue(), 0))
            p.setBrush(halo_ojo)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPointF(ex, ey), 12, 12)

            if pose["parpadeo"]:
                p.setPen(QPen(ojo_color, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawArc(QRectF(ex - 5, ey - 1, 10, 5), 190 * 16, 160 * 16)
                p.setPen(Qt.PenStyle.NoPen)
            elif pose["ojos"] == "contentos":
                p.setPen(QPen(ojo_color, 2.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawArc(QRectF(ex - 5.5, ey - 4.5, 11, 10), 15 * 16, 150 * 16)
                p.setPen(Qt.PenStyle.NoPen)
            elif pose["ojos"] == "sorpresa":
                p.setBrush(ojo_color)
                p.drawEllipse(QPointF(ex, ey), 4.6, 6.2)
            else:
                alto = 7.5 if self.ocupada else (12.5 if self.estado == "escuchando" else 11.0)
                p.setBrush(ojo_color)
                p.drawRoundedRect(QRectF(ex - 4.2, ey - alto / 2, 8.4, alto), 4.2, 4.2)
                # Chispita de brillo en el ojo para darle vida
                p.setBrush(QColor(luz.red(), luz.green(), luz.blue(), 95))
                p.drawEllipse(QPointF(ex - 1.5, ey - alto * 0.22), 1.4, 1.4)

        # Boquita amigable / reactiva a la voz
        bx, by = 56.0 + dx * 0.7, 68.5 + dy * 0.6
        if self._arrastre is not None:
            p.setPen(QPen(ojo_color, 1.8))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(bx, by + 1), 3.0, 3.6)
        elif self.estado == "hablando":
            alto_b = 3.0 + abs(math.sin(t * 9)) * (2.5 + self._nivel_actual * 6.5)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(luz.lighter(135))
            p.drawRoundedRect(QRectF(bx - 5.0, by - alto_b / 2 + 1, 10.0, alto_b), 3.5, 3.5)
        elif self.ocupada:
            p.setPen(QPen(luz.lighter(130), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(bx - 3.5, by + 1), QPointF(bx + 3.5, by + 0.5))
        else:
            p.setPen(QPen(QColor(255, 255, 255, 215), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawArc(QRectF(bx - 5.5, by - 4.0, 11.0, 8.5), 210 * 16, 120 * 16)
        p.restore()

        # Insignia luminosa minimalista en el pecho (3 puntos de actividad)
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(3):
            c_led = QColor(luz)
            c_led.setAlphaF(0.32 + 0.68 * abs(math.sin(t * 3.4 - i * 0.85)) if self.ocupada else 0.72)
            p.setBrush(c_led)
            p.drawEllipse(QPointF(49 + i * 7, 98), 1.8, 1.8)
        p.end()
