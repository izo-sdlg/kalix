"""Animaciones de pantalla completa (franja central) al abrir o cerrar Kalix por aplausos."""
import math

from PyQt6.QtCore import QPointF, QRect, QRectF, QSettings, Qt, QTimer, QVariantAnimation, pyqtSignal
from PyQt6.QtGui import (
    QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient,
)
from PyQt6.QtWidgets import QApplication, QWidget

if __package__:
    from .tema import OBSIDIANA
else:
    from tema import OBSIDIANA


def _clamp(val, minimo, maximo):
    return max(minimo, min(maximo, val))


def _lerp(a, b, t):
    return a + (b - a) * t


def _inv_lerp(a, b, val):
    if b <= a:
        return 0.0
    return _clamp((val - a) / (b - a), 0.0, 1.0)


def _smoothstep(t):
    t = _clamp(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _ease_out_cubic(t):
    t = _clamp(t, 0.0, 1.0)
    return 1.0 - (1.0 - t) ** 3


def _ease_in_cubic(t):
    t = _clamp(t, 0.0, 1.0)
    return t ** 3


def _ease_out_back(t):
    t = _clamp(t, 0.0, 1.0)
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)


def mostrar_entrada_independiente(pid):
    """Muestra la entrada mientras el proceso principal prepara la isla."""
    import kalix_aplausos
    from kalix_paths import data_path

    app = QApplication(["KALIX"])
    app.setQuitOnLastWindowClosed(False)
    ajustes = QSettings(data_path(".kalix-preview/preferencias-isla.ini"), QSettings.Format.IniFormat)
    if not ajustes.value("aspecto/animar", True, type=bool):
        return 0

    lista = f"entrada-lista-{pid}"
    with kalix_aplausos.recibir(f"entrada-entregada-{pid}") as entregada:
        escena = EscenaAplausos()
        escena.iniciar("entrada", sonido=True, conservar_final=True,
                       al_terminar=lambda: kalix_aplausos._comunicar(lista, enviar=True))
        reloj = QTimer(app)
        reloj.timeout.connect(lambda: app.quit() if entregada.esperar() else None)
        reloj.start(30)
        QTimer.singleShot(30_000, app.quit)
        return app.exec()


class EscenaAplausos(QWidget):
    """Superficie transparente centrada en la pantalla para animar la entrada (2 aplausos)
    y la salida con cara incómoda de «! !» (3 aplausos) en estética Obsidiana Kalix."""

    terminada = pyqtSignal(str)

    DURACION_ENTRADA = 3350
    DURACION_SALIDA = 3250
    ANCHO_FRANJA = 340

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)

        self.modo = "entrada"
        self.progreso = 0.0
        self.muesca_ancho = 102.0
        self.muesca_alto = 29.0
        self._callback = None
        self._finalizada = False
        self._conservar_final = False

        self.animacion = QVariantAnimation(self)
        self.animacion.setStartValue(0.0)
        self.animacion.setEndValue(1.0)
        self.animacion.valueChanged.connect(self._al_avanzar)
        self.animacion.finished.connect(self._al_terminar)

        self._respaldo = QTimer(self)
        self._respaldo.setSingleShot(True)
        self._respaldo.timeout.connect(self._al_terminar)
        self._despedida = QTimer(self)
        self._despedida.setSingleShot(True)
        self._despedida.timeout.connect(self.reproducir_despedida)

    def configurar_pantalla(self, pantalla, *, ancho_muesca=102.0, alto_muesca=29.0):
        pantalla = pantalla or QApplication.primaryScreen()
        if pantalla is None:
            self.setGeometry(QRect(0, 0, self.ANCHO_FRANJA, 720))
            return
        geo = pantalla.geometry()
        disponible = pantalla.availableGeometry()
        ancho = max(self.ANCHO_FRANJA, int(ancho_muesca) + 80)
        centro_x = disponible.x() + disponible.width() // 2
        tope_y = disponible.top()
        alto = max(240, (geo.y() + geo.height()) - tope_y)
        self.muesca_ancho = float(ancho_muesca)
        self.muesca_alto = float(alto_muesca)
        self.setGeometry(QRect(centro_x - ancho // 2, tope_y, ancho, alto))

    def iniciar(self, modo, *, pantalla=None, ancho_muesca=102.0, alto_muesca=29.0,
                duracion=None, al_terminar=None, sonido=False, conservar_final=False,
                despedir=False):
        self.cancelar()
        self.modo = "salida" if modo == "salida" else "entrada"
        self._callback = al_terminar
        self._finalizada = False
        self._conservar_final = conservar_final
        self.progreso = 0.0
        self.configurar_pantalla(pantalla, ancho_muesca=ancho_muesca, alto_muesca=alto_muesca)

        ms = int(duracion) if duracion is not None else (
            self.DURACION_SALIDA if self.modo == "salida" else self.DURACION_ENTRADA
        )
        ms = max(60, ms)
        self.animacion.setDuration(ms)
        self.show()
        self.raise_()
        self.update()
        self.animacion.start()
        self._respaldo.start(ms + 500)
        if sonido:
            from kalix_sonidos_aplausos import reproducir_clip
            reproducir_clip(self.modo)
        if despedir:
            self._despedida.start(round(ms * .52))

    @staticmethod
    def reproducir_despedida():
        from kalix_sonidos_aplausos import reproducir_clip
        return reproducir_clip("despedida")

    def cancelar(self):
        self._respaldo.stop()
        self._despedida.stop()
        if self.animacion.state() == QVariantAnimation.State.Running:
            self.animacion.stop()
        self._callback = None
        self._finalizada = True
        if self.isVisible():
            self.hide()

    def _al_avanzar(self, valor):
        self.progreso = float(valor)
        self.update()

    def _al_terminar(self):
        if self._finalizada:
            return
        self._finalizada = True
        self._respaldo.stop()
        if self.animacion.state() == QVariantAnimation.State.Running:
            self.animacion.stop()
        self.progreso = 1.0
        callback = self._callback
        self._callback = None
        if self._conservar_final:
            self.update()
        else:
            self.hide()
        self.terminada.emit(self.modo)
        if callback is not None:
            callback()

    # --- Primitivas visuales Obsidiana Kalix ---

    @staticmethod
    def _contorno_muesca(cx, w, h):
        x0 = cx - w / 2.0
        izq = x0 + 6.0
        der = x0 + w - 6.0
        rad = min(13.0, h * 0.45, max(2.0, (der - izq) * 0.35))
        bajada = min(7.0, h * 0.25)
        shape = QPainterPath(QPointF(x0, 0.0))
        shape.lineTo(x0 + w, 0.0)
        shape.quadTo(der, 1.0, der, bajada)
        shape.lineTo(der, h - rad)
        shape.quadTo(der, h, der - rad, h)
        shape.lineTo(izq + rad, h)
        shape.quadTo(izq, h, izq, h - rad)
        shape.lineTo(izq, bajada)
        shape.quadTo(izq, 1.0, x0, 0.0)
        shape.closeSubpath()
        return shape

    def _dibujar_muesca(self, p, cx, w, h, *, glow_rgb=(94, 182, 255),
                        glow_alpha=72, borde=None, offset_x=0.0, offset_y=0.0):
        p.save()
        p.translate(offset_x, offset_y)
        r_glow = max(44.0, w * 0.62)
        g = QRadialGradient(QPointF(cx, h * 0.65), r_glow)
        g.setColorAt(0.0, QColor(*glow_rgb, int(_clamp(glow_alpha, 0, 255))))
        g.setColorAt(1.0, QColor(*glow_rgb, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawEllipse(QPointF(cx, h * 0.65), r_glow, min(42.0, r_glow * 0.55))

        shape = self._contorno_muesca(cx, w, h)
        p.fillPath(shape, QColor(OBSIDIANA["carcasa"]))
        p.setPen(QPen(borde or QColor(255, 255, 255, 26), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(shape)
        p.restore()

    @staticmethod
    def _dibujar_ondas_aplauso(p, cx, cy, t, cantidad, rgb):
        for i in range(cantidad):
            inicio = i * (0.52 / max(1, cantidad))
            local = _inv_lerp(inicio, inicio + 0.55, t)
            if local <= 0.0 or local >= 1.0:
                continue
            radio = 14.0 + _ease_out_cubic(local) * 86.0
            alpha = int((1.0 - local) * 145)
            p.save()
            p.setPen(QPen(QColor(*rgb, alpha), max(1.0, 2.4 * (1.0 - local * 0.55))))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(cx, cy), radio, radio)
            p.restore()

    @staticmethod
    def _dibujar_cuello_liquido(p, cx, borde_y, destino_y, ancho_cuello, ancho_base, desde_abajo):
        direccion = -1.0 if desde_abajo else 1.0
        dist = abs(destino_y - borde_y)
        if dist < 1.0 or ancho_cuello <= 0.6:
            return
        mid_y = borde_y + direccion * dist * 0.48
        path = QPainterPath(QPointF(cx - ancho_base, borde_y))
        path.cubicTo(
            QPointF(cx - ancho_base * 0.55, borde_y + direccion * dist * 0.20),
            QPointF(cx - ancho_cuello, mid_y),
            QPointF(cx - ancho_cuello * 0.90, destino_y),
        )
        path.lineTo(QPointF(cx + ancho_cuello * 0.90, destino_y))
        path.cubicTo(
            QPointF(cx + ancho_cuello, mid_y),
            QPointF(cx + ancho_base * 0.55, borde_y + direccion * dist * 0.20),
            QPointF(cx + ancho_base, borde_y),
        )
        path.closeSubpath()
        p.save()
        p.setBrush(QColor(OBSIDIANA["carcasa"]))
        p.setPen(QPen(QColor(94, 182, 255, 48), 1.0))
        p.drawPath(path)
        p.restore()

    @staticmethod
    def _dibujar_gota_obsidiana(p, cx, cy, rx, ry, *, wobble=0.0, fase=0.0,
                                punta_arriba=0.0, punta_abajo=0.0,
                                glow_rgb=(94, 182, 255), glow_alpha=78):
        p.save()
        max_r = max(rx, ry, 1.0)
        aura = QRadialGradient(QPointF(cx, cy), max_r * 2.05)
        aura.setColorAt(0.0, QColor(*glow_rgb, int(_clamp(glow_alpha, 0, 255))))
        aura.setColorAt(1.0, QColor(*glow_rgb, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(aura)
        p.drawEllipse(QPointF(cx, cy), max_r * 2.05, max_r * 2.05)

        pasos = 64
        path = QPainterPath()
        for i in range(pasos + 1):
            ang = (i / pasos) * math.tau
            ca = math.cos(ang)
            sa = math.sin(ang)
            onda = 1.0 + wobble * (
                0.11 * math.sin(5.0 * ang + fase)
                + 0.07 * math.cos(7.0 * ang - fase * 1.3)
                + 0.04 * math.sin(3.0 * ang + fase * 0.7)
            )
            x = ca * rx * onda
            y = sa * ry * onda
            if punta_arriba > 0.0 and sa < 0.0:
                arriba = (-sa) ** 1.5
                x *= _lerp(1.0, 0.22, punta_arriba * arriba)
                y -= punta_arriba * arriba * ry * 0.78
            if punta_abajo > 0.0 and sa > 0.0:
                abajo = sa ** 1.5
                x *= _lerp(1.0, 0.24, punta_abajo * abajo)
                y += punta_abajo * abajo * ry * 0.72
            pt = QPointF(cx + x, cy + y)
            if i == 0:
                path.moveTo(pt)
            else:
                path.lineTo(pt)
        path.closeSubpath()

        relleno = QRadialGradient(QPointF(cx - rx * 0.22, cy - ry * 0.26), max_r * 1.25)
        relleno.setColorAt(0.0, QColor("#181922"))
        relleno.setColorAt(0.55, QColor("#0b0b0f"))
        relleno.setColorAt(1.0, QColor("#070709"))
        p.setBrush(relleno)
        p.setPen(QPen(QColor(*glow_rgb, int(_clamp(58 + glow_alpha * 0.6, 0, 210))), 1.15))
        p.drawPath(path)

        # Reflejo especular sutil arriba a la izquierda
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 18))
        p.save()
        p.translate(cx - rx * 0.26, cy - ry * 0.24)
        p.rotate(-26.0)
        p.drawEllipse(QPointF(0.0, 0.0), rx * 0.22, ry * 0.13)
        p.restore()
        p.restore()

    @staticmethod
    def _dibujar_ojos(p, cx, cy, *, escala=1.0, apertura=1.0,
                      mirada_x=0.0, mirada_y=0.0, opacidad=1.0,
                      halo_rgb=(126, 190, 255), mueca_incomoda=False):
        if opacidad <= 0.01:
            return
        p.save()
        p.setOpacity(_clamp(opacidad, 0.0, 1.0))
        p.translate(cx + mirada_x, cy + mirada_y)
        p.scale(escala, escala)

        for idx, ox in enumerate((-7.0, 7.0)):
            persp = 1.0 + ((-mirada_x if idx == 0 else mirada_x) * 0.014)
            w = 5.4 * persp
            h = _lerp(2.0, 8.4, _clamp(apertura, 0.0, 1.0))

            glow = QRadialGradient(QPointF(ox, 0.0), 11.5)
            glow.setColorAt(0.0, QColor(*halo_rgb, 96))
            glow.setColorAt(0.48, QColor(*halo_rgb, 48))
            glow.setColorAt(1.0, QColor(*halo_rgb, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(glow)
            p.drawEllipse(QPointF(ox, 0.0), 11.5, 11.5)

            if mueca_incomoda:
                p.setPen(QPen(QColor("#f6f8ff"), 1.9, Qt.PenStyle.SolidLine,
                              Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                p.setBrush(Qt.BrushStyle.NoBrush)
                signo = QPainterPath()
                if idx == 0:
                    signo.moveTo(ox - 3.2, -2.8)
                    signo.lineTo(ox + 2.2, 0.0)
                    signo.lineTo(ox - 3.2, 2.8)
                else:
                    signo.moveTo(ox + 3.2, -2.8)
                    signo.lineTo(ox - 2.2, 0.0)
                    signo.lineTo(ox + 3.2, 2.8)
                p.drawPath(signo)
            elif apertura <= 0.12:
                p.setPen(QPen(QColor("#eef4ff"), 1.75, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawArc(QRectF(ox - 3.6, -2.1, 7.2, 4.2), 195 * 16, 150 * 16)
            else:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#f6f8ff"))
                rad = min(w, h) / 2.0
                p.drawRoundedRect(QRectF(ox - w / 2.0, -h / 2.0, w, h), rad, rad)
        p.restore()

    @staticmethod
    def _dibujar_exclamaciones_incomodas(p, cx, cy, caida_t, impacto_t):
        """Dos signos de exclamación «! !» que caen sobre los ojos y se inclinan en cara incómoda."""
        y_off = _lerp(-34.0, 0.0, _ease_out_cubic(caida_t))
        inclinacion = _lerp(0.0, 17.0, _ease_out_back(_clamp(impacto_t * 1.45, 0.0, 1.0))) if impacto_t > 0.0 else 0.0
        rebote_y = math.sin(impacto_t * math.pi * 3.0) * (1.0 - impacto_t) * 2.8 if impacto_t > 0.0 else 0.0
        aplaste_y = 1.0 - math.sin(min(1.0, impacto_t * 2.2) * math.pi) * 0.22 if impacto_t > 0.0 else 1.0
        aplaste_x = 1.0 + (1.0 - aplaste_y) * 0.55
        temblor_x = (
            math.sin(impacto_t * 44.0) * (1.0 - impacto_t / 0.72) * 2.2
            if 0.0 < impacto_t < 0.72 else 0.0
        )

        p.save()
        p.translate(cx + temblor_x, cy + y_off + rebote_y)

        # Rayitas laterales de incomodidad/encogimiento
        if impacto_t > 0.10:
            alpha_lineas = int(math.sin(_clamp((impacto_t - 0.10) / 0.90, 0.0, 1.0) * math.pi) * 215)
            p.setPen(QPen(QColor(255, 208, 143, alpha_lineas), 1.5,
                          Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(-24.0, -4.5), QPointF(-18.5, -2.2))
            p.drawLine(QPointF(-24.0, 2.0), QPointF(-18.5, 1.4))
            p.drawLine(QPointF(24.0, -4.5), QPointF(18.5, -2.2))
            p.drawLine(QPointF(24.0, 2.0), QPointF(18.5, 1.4))

        for idx, ox in enumerate((-7.5, 7.5)):
            p.save()
            p.translate(ox, 0.0)
            p.rotate(-inclinacion if idx == 0 else inclinacion)
            p.scale(aplaste_x, aplaste_y)

            glow = QRadialGradient(QPointF(0.0, 0.0), 12.0)
            glow.setColorAt(0.0, QColor(255, 198, 110, 132))
            glow.setColorAt(1.0, QColor(255, 198, 110, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(glow)
            p.drawEllipse(QPointF(0.0, 0.0), 12.0, 12.0)

            # Cuerpo en gota invertida del signo '!'
            tallo = QPainterPath(QPointF(-2.2, -5.4))
            tallo.quadTo(QPointF(0.0, -6.5), QPointF(2.2, -5.4))
            tallo.lineTo(QPointF(1.3, 1.0))
            tallo.quadTo(QPointF(0.0, 1.9), QPointF(-1.3, 1.0))
            tallo.closeSubpath()
            p.setBrush(QColor("#fff3d6"))
            p.drawPath(tallo)

            # Punto inferior del signo '!'
            p.drawEllipse(QPointF(0.0, 4.7), 1.65, 1.65)
            p.restore()

        p.restore()

    # --- Pintado de secuencias ---

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.modo == "salida":
            self._pintar_salida(p)
        else:
            self._pintar_entrada(p)

    def _pintar_entrada(self, p):
        w_total = float(self.width())
        h_total = float(self.height())
        cx = w_total / 2.0
        cy = h_total * 0.48
        r_esfera = _clamp(h_total * 0.042, 34.0, 52.0)
        escala_ojos_centro = r_esfera / 29.0
        prog = self.progreso

        # 1) 0.00 - 0.14: 2 aplausos + sale desde abajo en forma de gota
        if prog < 0.14:
            t = _inv_lerp(0.00, 0.14, prog)
            self._dibujar_ondas_aplauso(p, cx, h_total - 12.0, _inv_lerp(0.0, 0.13, prog), 2, (94, 182, 255))
            emerge = _ease_out_cubic(_inv_lerp(0.16, 1.0, t))
            if emerge > 0.01:
                y = _lerp(h_total + r_esfera * 0.4, h_total - r_esfera * 1.1, emerge)
                rx = _lerp(r_esfera * 0.48, r_esfera * 0.78, emerge)
                ry = _lerp(r_esfera * 0.42, r_esfera * 0.90, emerge)
                self._dibujar_cuello_liquido(p, cx, h_total, y + ry * 0.40, rx * 0.72, rx * 1.55, True)
                self._dibujar_gota_obsidiana(p, cx, y, rx, ry, wobble=0.42, fase=prog * 26.0, punta_arriba=0.25)
            return

        # 2) 0.14 - 0.30: Sigue subiendo hasta llegar al centro de la pantalla
        if prog < 0.30:
            t = _inv_lerp(0.14, 0.30, prog)
            subida = _smoothstep(t)
            y = _lerp(h_total - r_esfera * 1.1, cy, subida)
            estira = math.sin(t * math.pi)
            rx = _lerp(r_esfera * 0.78, r_esfera * 0.90, subida) * (1.0 - estira * 0.22)
            ry = _lerp(r_esfera * 0.90, r_esfera * 0.96, subida) * (1.0 + estira * 0.36)

            if t < 0.50:
                cuello = 1.0 - _smoothstep(_inv_lerp(0.0, 0.50, t))
                self._dibujar_cuello_liquido(p, cx, h_total, y + ry * 0.55, rx * 0.55 * cuello, 42.0 * cuello, True)
            elif t < 0.70:
                dt = _inv_lerp(0.50, 0.70, t)
                dy = _lerp(h_total - r_esfera * 1.0, h_total + 8.0, _ease_in_cubic(dt))
                self._dibujar_gota_obsidiana(p, cx, dy, 6.0 * (1.0 - dt * 0.5), 8.0 * (1.0 - dt * 0.5), glow_alpha=36)

            self._dibujar_gota_obsidiana(
                p, cx, y, rx, ry,
                wobble=_lerp(0.55, 0.85, t), fase=prog * 30.0, punta_abajo=(1.0 - t) * 0.38,
            )
            return

        # 3) 0.30 - 0.46: Se materializa en el centro con los ojos cerrados
        if prog < 0.46:
            t = _inv_lerp(0.30, 0.46, prog)
            asienta = _ease_out_back(_clamp(t * 1.25, 0.0, 1.0))
            r_act = _lerp(r_esfera * 0.88, r_esfera, asienta)
            wobble = _lerp(0.95, 0.06, _smoothstep(t))
            self._dibujar_gota_obsidiana(
                p, cx, cy, r_act, r_act, wobble=wobble, fase=prog * 26.0, glow_alpha=_lerp(64, 96, t),
            )
            opacidad_ojos = _smoothstep(_inv_lerp(0.18, 0.75, t))
            self._dibujar_ojos(p, cx, cy, escala=escala_ojos_centro, apertura=0.02, opacidad=opacidad_ojos)
            return

        # 4) 0.46 - 0.74: Ya materializado — abre ojos, mira izquierda/derecha y parpadea
        if prog < 0.74:
            t = _inv_lerp(0.46, 0.74, prog)
            respiro = math.sin(t * math.tau) * 1.1
            self._dibujar_gota_obsidiana(p, cx, cy + respiro * 0.5, r_esfera, r_esfera, wobble=0.015, glow_alpha=98)

            apertura = 1.0
            mirada_x = 0.0
            mirada_y = 0.0
            despl = r_esfera * 0.24
            if t < 0.18:
                apertura = _smoothstep(_inv_lerp(0.0, 0.18, t))
            elif t < 0.44:
                lt = _inv_lerp(0.18, 0.44, t)
                curva = math.sin(_clamp(lt * 1.35, 0.0, 1.0) * math.pi * 0.5)
                mirada_x = -despl * curva
                mirada_y = -1.0 * curva
            elif t < 0.72:
                rt = _inv_lerp(0.44, 0.72, t)
                mirada_x = _lerp(-despl, despl, _smoothstep(_clamp(rt * 1.35, 0.0, 1.0)))
                mirada_y = -0.7
            elif t < 0.84:
                ct = _inv_lerp(0.72, 0.84, t)
                mirada_x = _lerp(despl, 0.0, _smoothstep(ct))
                mirada_y = _lerp(-0.7, 0.0, _smoothstep(ct))
            else:
                bt = _inv_lerp(0.84, 1.0, t)
                apertura = 1.0 - (math.sin(bt * math.pi) ** 2) * 0.95

            self._dibujar_ojos(
                p, cx, cy + respiro * 0.5,
                escala=escala_ojos_centro, apertura=apertura, mirada_x=mirada_x, mirada_y=mirada_y,
            )
            return

        # 5) 0.74 - 0.89: Sube a su posición arriba en forma de gotita
        if prog < 0.89:
            t = _inv_lerp(0.74, 0.89, prog)
            if t < 0.24:
                sq = math.sin(_inv_lerp(0.0, 0.24, t) * math.pi)
                rx = r_esfera * (1.0 + sq * 0.16)
                ry = r_esfera * (1.0 - sq * 0.18)
                y = cy + sq * 6.0
                self._dibujar_gota_obsidiana(p, cx, y, rx, ry, glow_alpha=92)
                self._dibujar_ojos(p, cx, y + 1.0, escala=escala_ojos_centro * 0.96, apertura=1.0 - sq * 0.35)
            else:
                lt = _inv_lerp(0.24, 1.0, t)
                y = _lerp(cy, self.muesca_alto * 0.65, _ease_in_cubic(lt))
                rx = _lerp(r_esfera * 0.85, 17.0, lt)
                ry = _lerp(r_esfera, 23.0, lt)
                punta = math.sin(min(1.0, lt * 1.15) * math.pi * 0.75)

                estela = QLinearGradient(QPointF(cx, y), QPointF(cx, y + 66.0))
                estela.setColorAt(0.0, QColor(94, 182, 255, 58))
                estela.setColorAt(1.0, QColor(94, 182, 255, 0))
                p.save()
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(estela)
                p.drawEllipse(QPointF(cx, y + 32.0), rx * 0.46, 34.0)
                p.restore()

                self._dibujar_gota_obsidiana(p, cx, y, rx, ry, punta_arriba=0.95 * punta, glow_alpha=102)
                opacidad_ojos = 1.0 - _smoothstep(_inv_lerp(0.15, 0.75, lt))
                self._dibujar_ojos(
                    p, cx, y + 4.0,
                    escala=_lerp(escala_ojos_centro * 0.9, 0.85, lt), apertura=0.85, opacidad=opacidad_ojos,
                )
            return

        # 6) 0.89 - 1.00: Se funde en la muesca real en posición normal
        t = _inv_lerp(0.89, 1.00, prog)
        acople = _ease_out_back(_clamp(t * 1.35, 0.0, 1.0))
        w = _lerp(48.0, self.muesca_ancho, _clamp(acople, 0.0, 1.06))
        h = _lerp(36.0, self.muesca_alto, _ease_out_cubic(_clamp(t * 1.5, 0.0, 1.0)))
        self._dibujar_muesca(p, cx, w, h, glow_alpha=_lerp(110, 56, t))

        opacidad_ojos = _smoothstep(_inv_lerp(0.10, 0.55, t))
        escala_ojos = _lerp(0.78, 1.0, _ease_out_back(_clamp(_inv_lerp(0.10, 0.78, t), 0.0, 1.0)))
        self._dibujar_ojos(p, cx, min(18.0, h / 2.0), escala=escala_ojos, apertura=1.0, opacidad=opacidad_ojos)

    def _pintar_salida(self, p):
        w_total = float(self.width())
        h_total = float(self.height())
        cx = w_total / 2.0
        cy = h_total * 0.48
        r_esfera = _clamp(h_total * 0.042, 34.0, 52.0)
        escala_ojos_centro = r_esfera / 29.0
        prog = self.progreso
        w_base = self.muesca_ancho
        h_base = self.muesca_alto

        # 1) 0.00 - 0.12: 3 aplausos detectados sobre la muesca
        if prog < 0.12:
            t = _inv_lerp(0.00, 0.12, prog)
            self._dibujar_ondas_aplauso(p, cx, h_base * 0.55, t, 3, (230, 159, 69))
            pulso = max(0.0, math.sin(t * math.pi * 3.0))
            alerta = t > 0.45
            self._dibujar_muesca(
                p, cx, w_base, h_base,
                glow_rgb=(230, 159, 69) if alerta else (94, 182, 255),
                glow_alpha=64 + pulso * 44,
                borde=QColor(230, 159, 69, int(50 + pulso * 95)) if alerta else QColor(255, 255, 255, 30),
            )
            escala_alerta = _lerp(1.0, 1.12, _inv_lerp(0.62, 1.0, t)) if t > 0.62 else 1.0
            self._dibujar_ojos(
                p, cx, min(18.0, h_base / 2.0),
                escala=escala_alerta, apertura=1.0,
                halo_rgb=(255, 200, 120) if t > 0.62 else (126, 190, 255),
            )
            return

        # 2) 0.12 - 0.40: Caen dos «! !» en los ojos y pone cara incómoda
        if prog < 0.40:
            t = _inv_lerp(0.12, 0.40, prog)
            caida_t = _inv_lerp(0.00, 0.22, t)
            impacto_t = _inv_lerp(0.20, 1.00, t)

            encoge = (
                math.sin(min(1.0, impacto_t * 2.4) * math.pi) * (1.0 - impacto_t * 0.58)
                if impacto_t > 0.0 else 0.0
            )
            w = w_base + encoge * 8.0
            h = h_base - encoge * 3.5
            temblor_x = (
                math.sin(impacto_t * 46.0) * (1.0 - impacto_t / 0.56) * 2.5
                if 0.0 < impacto_t < 0.56 else 0.0
            )
            self._dibujar_muesca(
                p, cx, w, h,
                glow_rgb=(230, 159, 69),
                glow_alpha=90 + encoge * 36,
                borde=QColor(230, 159, 69, 118),
                offset_x=temblor_x,
            )
            if caida_t < 0.95:
                self._dibujar_ojos(
                    p, cx, min(18.0, h / 2.0),
                    escala=1.10, apertura=1.0,
                    opacidad=1.0 - _smoothstep(_inv_lerp(0.62, 0.95, caida_t)),
                    halo_rgb=(255, 200, 120),
                )
            self._dibujar_exclamaciones_incomodas(p, cx, min(18.0, h / 2.0), caida_t, impacto_t)
            return

        # 3) 0.40 - 0.56: Se recoge de la muesca y cae en forma de gotita
        if prog < 0.56:
            t = _inv_lerp(0.40, 0.56, prog)
            if t < 0.44:
                ct = _smoothstep(_inv_lerp(0.0, 0.44, t))
                w = _lerp(w_base, 52.0, ct)
                h = _lerp(h_base, 44.0, ct)
                self._dibujar_muesca(p, cx, w, h, glow_rgb=(142, 124, 230), glow_alpha=78)
                self._dibujar_ojos(
                    p, cx, h * 0.56, escala=_lerp(1.0, 0.90, ct),
                    mueca_incomoda=True, opacidad=1.0 - ct * 0.40, halo_rgb=(255, 200, 120),
                )
            else:
                dt = _inv_lerp(0.44, 1.0, t)
                y = _lerp(32.0, cy, _ease_in_cubic(dt))
                rx = _lerp(22.0, r_esfera * 0.92, dt)
                ry = _lerp(28.0, r_esfera, dt)
                if dt < 0.42:
                    cuello = 1.0 - _smoothstep(_inv_lerp(0.0, 0.42, dt))
                    self._dibujar_cuello_liquido(p, cx, 0.0, y - ry * 0.50, 15.0 * cuello, 36.0 * cuello, False)
                self._dibujar_gota_obsidiana(
                    p, cx, y, rx, ry,
                    punta_arriba=(1.0 - dt * 0.5) * 0.85, wobble=0.24 * dt, fase=prog * 28.0,
                    glow_rgb=(142, 124, 230), glow_alpha=88,
                )
                self._dibujar_ojos(
                    p, cx, y + 3.0, escala=_lerp(0.95, escala_ojos_centro * 0.95, dt),
                    mueca_incomoda=True, opacidad=0.65 + dt * 0.35, halo_rgb=(185, 175, 255),
                )
            return

        # 4) 0.56 - 0.71: Pasa por el centro, cierra los ojos y se licúa
        if prog < 0.71:
            t = _inv_lerp(0.56, 0.71, prog)
            rebote = math.sin(_clamp(t * 2.2, 0.0, 1.0) * math.pi) * 0.12 * (1.0 - t)
            rx = r_esfera * (1.0 + rebote)
            ry = r_esfera * (1.0 - rebote)
            wobble = _lerp(0.06, 0.85, _smoothstep(_inv_lerp(0.35, 1.0, t)))
            self._dibujar_gota_obsidiana(
                p, cx, cy, rx, ry, wobble=wobble, fase=prog * 28.0,
                glow_rgb=(126, 155, 240), glow_alpha=_lerp(92, 56, t),
            )
            opacidad = 1.0 - _smoothstep(_inv_lerp(0.70, 1.0, t))
            self._dibujar_ojos(
                p, cx, cy, escala=escala_ojos_centro,
                mueca_incomoda=(t < 0.32), apertura=0.02, opacidad=opacidad,
            )
            return

        # 5) 0.71 - 0.87: Baja estirándose en forma de gota hacia abajo
        if prog < 0.87:
            t = _inv_lerp(0.71, 0.87, prog)
            y = _lerp(cy, h_total - r_esfera * 0.95, _ease_in_cubic(t))
            estira = math.sin(t * math.pi)
            rx = _lerp(r_esfera * 0.90, r_esfera * 0.72, t) * (1.0 - estira * 0.22)
            ry = _lerp(r_esfera * 0.95, r_esfera * 0.88, t) * (1.0 + estira * 0.38)
            if t > 0.62:
                enlace = _smoothstep(_inv_lerp(0.62, 1.0, t))
                self._dibujar_cuello_liquido(p, cx, h_total, y + ry * 0.40, rx * 0.72 * enlace, rx * 1.55 * enlace, True)
            self._dibujar_gota_obsidiana(
                p, cx, y, rx, ry,
                wobble=_lerp(0.75, 0.35, t), fase=prog * 32.0,
                punta_arriba=0.45 * estira, glow_alpha=_lerp(62, 40, t),
            )
            return

        # 6) 0.87 - 1.00: Se absorbe por el borde inferior y desaparece
        t = _inv_lerp(0.87, 1.00, prog)
        hunde = _smoothstep(_inv_lerp(0.0, 0.82, t))
        if hunde < 0.99:
            y = _lerp(h_total - r_esfera * 0.95, h_total + r_esfera * 0.55, hunde)
            rx = _lerp(r_esfera * 0.72, r_esfera * 0.42, hunde)
            ry = _lerp(r_esfera * 0.84, r_esfera * 0.36, hunde)
            self._dibujar_cuello_liquido(
                p, cx, h_total, y + ry * 0.30, rx * (1.0 - hunde * 0.6), rx * 1.65 * (1.0 - hunde * 0.5), True,
            )
            self._dibujar_gota_obsidiana(
                p, cx, y, rx, ry, wobble=0.25, fase=prog * 24.0, glow_alpha=40 * (1.0 - hunde),
            )
        if t > 0.55:
            rt = _inv_lerp(0.55, 1.0, t)
            p.save()
            p.setPen(QPen(QColor(94, 182, 255, int((1.0 - rt) * 76)), 1.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawArc(QRectF(cx - (14.0 + rt * 48.0), h_total - (4.0 + rt * 6.0),
                             (14.0 + rt * 48.0) * 2.0, (4.0 + rt * 6.0) * 2.0), 0, 180 * 16)
            p.restore()
