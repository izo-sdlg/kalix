"""
El espectro circular de KALIX.

Un solo widget con cuatro formas. Todas comparten el mismo motor: una lista
de 64 bandas que suben rápido y bajan despacio (como un VU real) y tres
estados con carácter propio:

    reposo      -> una línea viva, latido lento
    escuchando  -> nervioso, reacciona al micrófono
    hablando    -> pleno y redondo, sigue la cadencia de la voz

De dónde salen los números:

    set_nivel(v)    volumen real 0..1. Mientras llegue fresco, manda él y el
                    dibujo solo aporta la textura (la forma de la onda).
    set_bandas([..])  reparto por frecuencia, para cuando haya FFT. Si llega,
                    manda sobre todo lo demás.

Si no llega ninguno de los dos, el widget se anima solo: KALIX nunca se ve
congelado aunque el audio no esté disponible.
"""

import math
import random
import time

from PyQt6.QtCore import Qt, QTimer, QPointF, QRectF
from PyQt6.QtGui import QPainter, QPainterPath, QPen, QColor, QLinearGradient, QRadialGradient, QImage
from PyQt6.QtWidgets import QWidget

import kalix_paletas


class EspectroWidget(QWidget):
    """Orbe de audio. Ver el módulo para el detalle de cada forma."""

    BANDAS = 64
    FPS = 30
    FRESCURA = 0.45  # segundos que se considera "reciente" un nivel real

    def __init__(self, paleta=None, forma="aro", tam=150, parent=None, escala=1.0):
        super().__init__(parent)
        self.escala = escala

        self.paleta = paleta or kalix_paletas.obtener(kalix_paletas.POR_DEFECTO)
        self.forma = forma or "aro"
        self.estado = "reposo"

        self._valores = [0.0] * self.BANDAS
        self._picos = [0.0] * self.BANDAS
        self._semilla = random.random() * 100.0
        self._ultimo_latido = time.monotonic()
        self._fase_visual = 0.

        self._nivel = 0.0
        self._nivel_ts = 0.0
        self._bandas = None
        self._bandas_ts = 0.0

        self._vitales = {"cpu": 0.0, "ram": 0.0, "disco": 0.0}
        self._ondas = []      # anillos expansivos del movimiento "pulso"
        self._estela = None   # buffer del vectorscopio
        self.movimiento = True
        # Distribución de Fibonacci estable: no hay puntos aleatorios nuevos
        # en cada fotograma ni recursos de GPU ocultos.
        self._particulas = []
        for i in range(420):
            y = 1 - (i + 0.5) / 210
            r = math.sqrt(max(0, 1 - y * y))
            a = i * math.pi * (3 - math.sqrt(5))
            self._particulas.append((r * math.cos(a), y, r * math.sin(a)))

        # Sin esto el tema oscuro le pinta un fondo opaco y tapa el cristal.
        self.setStyleSheet("background: transparent;")
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.set_tamano(tam)

        self._reloj = QTimer(self)
        self._reloj.timeout.connect(self._latir)
        self._reloj.setTimerType(Qt.TimerType.PreciseTimer)

    # ==========================================================
    # API
    # ==========================================================
    def set_paleta(self, paleta):
        self.paleta = paleta or self.paleta
        self._estela = None  # el vectorscopio guarda el color de fondo horneado
        self.update()

    def set_forma(self, forma):
        if forma and forma != self.forma:
            self.forma = forma
            self._estela = None
            self.update()

    def set_tamano(self, px):
        """El lado del orbe, en píxeles. El deslizador del Panel manda aquí."""
        if self.forma == "lineal":
            return  # la tira del HUD la dimensiona su contenedor
        try:
            px = int(px)
        except (TypeError, ValueError):
            px = 150
        px = round(max(80, min(320, px)) * self.escala)
        if px != self.width():
            self._estela = None
        self.setFixedSize(px, px)

    def set_estado(self, estado):
        if estado in ("reposo", "escuchando", "hablando", "pensando", "trabajando") and estado != self.estado:
            self.estado = estado
            if estado == "trabajando" and self.movimiento:
                self._ondas.append({"r": max(12.0, self.width() * 0.16), "a": 0.45})
                self._ultima_onda_trabajo = time.monotonic()
            self.update()

    def set_nivel(self, nivel):
        """Volumen real 0..1 (RMS del micrófono o envolvente del TTS)."""
        try:
            self._nivel = max(0.0, min(1.0, float(nivel)))
        except (TypeError, ValueError):
            return
        self._nivel_ts = time.monotonic()

    def set_bandas(self, bandas):
        """
        Reparto por frecuencia ya normalizado 0..1 (la FFT del micrófono).

        Pasar None (o una lista vacía) corta el suministro en el acto. Hace
        falta al dejar de escuchar: si no, el reparto del micrófono seguiría
        mandando sobre el dibujo durante lo que queda de FRESCURA y se comería
        el primer cuarto de segundo de la voz de KALIX.
        """
        if not bandas:
            self._bandas = None
            return
        self._bandas = list(bandas)
        self._bandas_ts = time.monotonic()

    def set_vitales(self, cpu=None, ram=None, disco=None):
        """Los arcos exteriores de la forma 'dial'. Valores en 0..100."""
        for clave, valor in (("cpu", cpu), ("ram", ram), ("disco", disco)):
            if valor is not None:
                try:
                    self._vitales[clave] = max(0.0, min(1.0, float(valor) / 100.0))
                except (TypeError, ValueError):
                    pass

    def lanzar_onda(self):
        """Anillo que sale del orbe. Lo usa el movimiento 'pulso'."""
        if self.isVisible() and self.movimiento and len(self._ondas) < 6:
            self._ondas.append({"r": self.width() * 0.18, "a": 0.55})

    def detener(self):
        """Para el repintado (al cerrar la ventana)."""
        self._reloj.stop()

    def set_movimiento(self, activo):
        self.movimiento = bool(activo)
        if self.isVisible() and self.movimiento:
            self._ultimo_latido = time.monotonic()
            self._reloj.start(int(1000 / self.FPS))
        else:
            self._reloj.stop()
        self.update()

    def showEvent(self, event):
        if self.movimiento:
            self._ultimo_latido = time.monotonic()
            self._reloj.start(int(1000 / self.FPS))
        super().showEvent(event)

    def hideEvent(self, event):
        self._reloj.stop()
        self._ondas.clear()
        super().hideEvent(event)

    # ==========================================================
    # MOTOR
    # ==========================================================
    def _campo(self, i, t):
        """Amplitud objetivo 0..1 de la banda i. Periódica en el ángulo."""
        ang = (i / self.BANDAS) * math.tau
        s = self._semilla

        # 1) Si hay FFT reciente, manda el reparto real.
        if self._bandas and (time.monotonic() - self._bandas_ts) < self.FRESCURA:
            idx = int(i * len(self._bandas) / self.BANDAS)
            return max(0.04, min(1.0, self._bandas[idx]))

        # 2) Si hay volumen real reciente, él pone la altura y el dibujo la textura.
        nivel = None
        if (time.monotonic() - self._nivel_ts) < self.FRESCURA:
            nivel = self._nivel

        if self.estado == "reposo":
            base = 0.10 + 0.06 * (math.sin(ang * 3 + t * 0.9 + s) * 0.5 + 0.5)
            return base if nivel is None else max(base, nivel * 0.35)

        if self.estado == "escuchando":
            r = math.sin(ang * 7 + t * 6.5 + s) * math.sin(ang * 3 - t * 2.7 + s * 0.4)
            if nivel is None:
                golpe = max(0.0, math.sin(t * 2.2 + s)) ** 5
                return max(0.08, min(1.0, 0.14 + 0.62 * r * r + golpe * 0.34))
            textura = 0.55 + 0.45 * r * r
            return max(0.06, min(1.0, nivel * 1.15 * textura))

        if self.estado == "pensando":
            # Onda orbital concentrada y rítmica mientras espera respuesta rápida.
            orbita = 0.5 + 0.5 * math.sin(ang * 2 - t * 4.2 + s)
            pulso = 0.65 + 0.35 * math.sin(t * 2.4 + s * 0.5)
            return max(0.14, min(0.85, 0.18 + 0.44 * (orbita ** 2) * pulso))

        if self.estado == "trabajando":
            # Dos frentes de onda en rotación contrapuesta indicando tarea agéntica viva.
            frente_a = 0.5 + 0.5 * math.sin(ang * 4 + t * 5.8 + s)
            frente_b = 0.5 + 0.5 * math.sin(ang * 3 - t * 3.7 + s * 0.6)
            energia = 0.55 * frente_a + 0.45 * frente_b
            return max(0.20, min(1.0, 0.22 + 0.62 * (energia ** 1.4)))

        # hablando
        textura = 0.72 + 0.28 * math.sin(ang * 5 + t * 9)
        if nivel is None:
            silaba = max(0.0, math.sin(t * 4.4 + s)) ** 0.7
            frase = 0.6 + 0.4 * math.sin(t * 0.75 + s * 0.3)
            return max(0.16, min(1.0, silaba * frase * textura * 1.25))
        return max(0.12, min(1.0, nivel * 1.3 * textura))

    def _latir(self):
        ahora = time.monotonic()
        transcurrido = min(0.1, ahora - self._ultimo_latido)
        self._fase_visual += transcurrido
        pasos = transcurrido * self.FPS
        self._ultimo_latido = ahora
        subida, bajada = 1 - 0.58 ** pasos, 1 - 0.89 ** pasos
        for i in range(self.BANDAS):
            objetivo = self._campo(i, self._fase_visual)
            actual = self._valores[i]
            # Sube rápido, baja despacio: así se lee el golpe de voz.
            paso = subida if objetivo > actual else bajada
            self._valores[i] = actual + (objetivo - actual) * paso
            self._picos[i] = max(self._valores[i], self._picos[i] - 0.006 * pasos)

        for onda in list(self._ondas):
            onda["r"] += self.width() * 0.012 * pasos
            onda["a"] -= 0.011 * pasos
            if onda["a"] <= 0:
                self._ondas.remove(onda)

        # Pulso expansivo periódico suave mientras el agente trabaja en segundo plano.
        if self.estado == "trabajando" and self.movimiento and len(self._ondas) < 2:
            ultimo = getattr(self, "_ultima_onda_trabajo", 0.0)
            if ahora - ultimo >= 1.65:
                self._ultima_onda_trabajo = ahora
                self._ondas.append({"r": self.width() * 0.16, "a": 0.42})

        self.update()

    # ==========================================================
    # COLOR
    # ==========================================================
    def _colores(self):
        """(alto, medio) según el estado. El gris del reposo es a propósito."""
        if self.estado == "reposo":
            return QColor("#9a9ab4"), QColor("#6a6a88")
        if self.estado == "escuchando":
            return QColor(self.paleta["senal"]), QColor(self.paleta["senal"]).darker(160)
        if self.estado == "pensando":
            return QColor("#5ec4a8"), QColor(self.paleta["senal"])
        if self.estado == "trabajando":
            return QColor("#e69f45"), QColor("#f5c77e")
        return QColor(self.paleta["segundo"]), QColor(self.paleta["senal"])

    @staticmethod
    def _con_alfa(color, alfa):
        c = QColor(color)
        c.setAlphaF(max(0.0, min(1.0, alfa)))
        return c

    # ==========================================================
    # PINTADO
    # ==========================================================
    def paintEvent(self, event):
        ancho, alto = self.width(), self.height()
        if ancho < 8 or alto < 8:
            return

        pintor = QPainter(self)
        pintor.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        cx, cy = ancho / 2.0, alto / 2.0
        radio = min(ancho, alto) / 2.0 - 2.0
        alto_col, medio_col = self._colores()

        if self.forma == "enjambre":
            self._pintar_enjambre(pintor, cx, cy, radio)
        elif self.forma == "lineal":
            self._pintar_lineal(pintor, alto_col, medio_col)
        elif self.forma == "vector":
            self._pintar_vector(pintor, cx, cy, radio, alto_col)
        elif self.forma == "nucleo":
            self._pintar_nucleo(pintor, cx, cy, radio, alto_col, medio_col)
        elif self.forma == "dial":
            self._pintar_dial(pintor, cx, cy, radio, alto_col)
        else:
            self._pintar_aro(pintor, cx, cy, radio, alto_col, medio_col)

        self._pintar_ondas(pintor, cx, cy)
        pintor.end()

    def _pintar_enjambre(self, pintor, cx, cy, radio):
        t = self._fase_visual if self.movimiento else 0.5
        giro = t * 0.17
        cg, sg = math.cos(giro), math.sin(giro)
        nivel = sum(self._valores) / self.BANDAS
        puntos = []
        for i, (x, y, z) in enumerate(self._particulas):
            a = 1 + 0.13 * math.sin(y * 5 + t * 0.8) + nivel * 0.19
            xx, zz = x * cg + z * sg, z * cg - x * sg
            yy = y * math.cos(0.38) - zz * math.sin(0.38)
            zz = y * math.sin(0.38) + zz * math.cos(0.38)
            profundidad = 2.8 / (3.5 - zz * 0.5)
            puntos.append((zz, cx + xx * radio * 0.83 * a * profundidad,
                           cy + yy * radio * 0.8 * a * profundidad, i))
        pintor.setPen(Qt.PenStyle.NoPen)
        for z, x, y, i in sorted(puntos):
            color = QColor(self.paleta["segundo"] if i % 5 == 0 else self.paleta["senal"])
            color.setAlphaF(max(0.18, min(0.94, 0.55 + z * 0.35)))
            pintor.setBrush(color)
            tam = max(0.7, (1.2 + z * 0.5) * radio / 110)
            pintor.drawEllipse(QPointF(x, y), tam, tam)

    def _pintar_ondas(self, pintor, cx, cy):
        if not self._ondas:
            return
        color = QColor(self.paleta["segundo"])
        for onda in self._ondas:
            pintor.setPen(QPen(self._con_alfa(color, onda["a"]), 1.2))
            pintor.setBrush(Qt.BrushStyle.NoBrush)
            pintor.drawEllipse(QPointF(cx, cy), onda["r"], onda["r"])

    # ---------- lineal (la tira del HUD) ----------
    def _pintar_lineal(self, pintor, alto_col, medio_col):
        """
        Barras espejadas sobre una línea central. No es circular a propósito:
        en la píldora del HUD, ancha y baja, un aro no se leería.
        """
        ancho, alto = self.width(), self.height()
        medio = alto / 2.0
        n = max(12, min(self.BANDAS, int(ancho / 7)))
        paso = ancho / n
        grosor = max(2.0, paso * 0.5)
        # En una tira baja (la del HUD) el recorrido útil es mínimo: sin esta
        # ganancia las barras se quedan en puntos sueltos.
        ganancia = 1.5 if alto < 44 else 1.0

        pintor.setPen(Qt.PenStyle.NoPen)
        for i in range(n):
            indice = int(i * self.BANDAS / n)
            valor = self._valores[indice]
            mitad = max(1.5, min(alto / 2.0 - 1.5, valor * ganancia * (alto / 2.0 - 2)))
            x = i * paso + (paso - grosor) / 2.0
            degradado = QLinearGradient(0, medio - mitad, 0, medio + mitad)
            degradado.setColorAt(0.0, alto_col)
            degradado.setColorAt(0.5, medio_col)
            degradado.setColorAt(1.0, alto_col)
            pintor.setBrush(degradado)
            pintor.drawRoundedRect(
                QRectF(x, medio - mitad, grosor, mitad * 2), grosor / 2, grosor / 2
            )

        pintor.setBrush(Qt.BrushStyle.NoBrush)
        pintor.setPen(QPen(QColor(255, 255, 255, 26), 1.0))
        pintor.drawLine(QPointF(0, medio), QPointF(ancho, medio))

    # ---------- aro ----------
    def _camino_aro(self, cx, cy, radio, t, desfase, escala):
        base = radio * 0.54
        amplitud = radio * 0.26
        camino = QPainterPath()
        for i in range(self.BANDAS + 1):
            idx = i % self.BANDAS
            ang = (i / self.BANDAS) * math.tau - math.pi / 2
            # Armónicos enteros del ángulo: deforma de verdad y el aro cierra sin costura.
            relieve = (math.sin(ang * 3 + t * 1.5 + desfase) * 0.55
                       + math.sin(ang * 5 - t * 2.3 + desfase) * 0.30
                       + math.sin(ang * 8 + t * 3.1) * 0.15)
            r = base + self._valores[idx] * amplitud * escala * (1 + relieve * 0.85)
            punto = QPointF(cx + math.cos(ang) * r, cy + math.sin(ang) * r)
            if i == 0:
                camino.moveTo(punto)
            else:
                camino.lineTo(punto)
        camino.closeSubpath()
        return camino

    def _pintar_aro(self, pintor, cx, cy, radio, alto_col, medio_col):
        t = self._fase_visual

        # Velo oscuro detrás: el aro tiene que leerse igual sobre un fondo claro.
        velo = QRadialGradient(cx, cy, radio)
        velo.setColorAt(0.0, QColor(6, 6, 14, 108))
        velo.setColorAt(1.0, QColor(6, 6, 14, 0))
        pintor.setPen(Qt.PenStyle.NoPen)
        pintor.setBrush(velo)
        pintor.drawEllipse(QPointF(cx, cy), radio, radio)
        pintor.setBrush(Qt.BrushStyle.NoBrush)

        # Halo, eco interior y trazo principal (el halo hace de resplandor).
        pintor.setPen(QPen(self._con_alfa(alto_col, 0.16), 7.0, Qt.PenStyle.SolidLine,
                           Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        pintor.drawPath(self._camino_aro(cx, cy, radio, t, 0, 1.0))

        pintor.setPen(QPen(self._con_alfa(medio_col, 0.35), 1.0))
        pintor.drawPath(self._camino_aro(cx, cy, radio, t, 1.7, 0.62))

        pintor.setPen(QPen(alto_col, 1.8, Qt.PenStyle.SolidLine,
                           Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        pintor.drawPath(self._camino_aro(cx, cy, radio, t, 0, 1.0))

    # ---------- núcleo ----------
    def _pintar_nucleo(self, pintor, cx, cy, radio, alto_col, medio_col):
        r0 = radio * 0.44
        largo_max = radio * 0.46

        resplandor = QRadialGradient(cx, cy, r0 * 1.35)
        resplandor.setColorAt(0.0, self._con_alfa(alto_col, 0.28))
        resplandor.setColorAt(1.0, self._con_alfa(alto_col, 0.0))
        pintor.setPen(Qt.PenStyle.NoPen)
        pintor.setBrush(resplandor)
        pintor.drawEllipse(QPointF(cx, cy), r0 * 1.35, r0 * 1.35)
        pintor.setBrush(Qt.BrushStyle.NoBrush)

        pintor.setPen(QPen(self._con_alfa(alto_col, 0.30), 1.0))
        pintor.drawEllipse(QPointF(cx, cy), r0, r0)

        grosor = max(1.5, (math.tau * r0) / self.BANDAS * 0.5)
        for i in range(self.BANDAS):
            ang = (i / self.BANDAS) * math.tau - math.pi / 2
            largo = max(1.5, self._valores[i] * largo_max)
            desde = QPointF(cx + math.cos(ang) * r0, cy + math.sin(ang) * r0)
            hasta = QPointF(cx + math.cos(ang) * (r0 + largo), cy + math.sin(ang) * (r0 + largo))
            degradado = QLinearGradient(desde, hasta)
            degradado.setColorAt(0.0, medio_col)
            degradado.setColorAt(1.0, alto_col)
            pintor.setPen(QPen(degradado, grosor, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            pintor.drawLine(desde, hasta)

        pintor.setPen(Qt.PenStyle.NoPen)
        pintor.setBrush(self._con_alfa(alto_col, 0.18 + 0.2 * self._valores[0]))
        pintor.drawEllipse(QPointF(cx, cy), radio * 0.10, radio * 0.10)
        pintor.setBrush(Qt.BrushStyle.NoBrush)

    # ---------- dial ----------
    def _pintar_dial(self, pintor, cx, cy, radio, alto_col):
        arcos = [
            (radio * 0.94, self._vitales["cpu"], QColor(self.paleta["senal"])),
            (radio * 0.86, self._vitales["ram"], QColor(self.paleta["segundo"])),
            (radio * 0.78, self._vitales["disco"], QColor("#8e8ea8")),
        ]
        # Qt mide los ángulos en 1/16 de grado y al revés que el reloj.
        inicio = int(-135 * 16)
        recorrido = 270 * 16
        for r, valor, color in arcos:
            caja = QRectF(cx - r, cy - r, r * 2, r * 2)
            pintor.setPen(QPen(QColor(255, 255, 255, 20), 3.0))
            pintor.drawArc(caja, inicio, -recorrido)
            pintor.setPen(QPen(color, 3.0))
            pintor.drawArc(caja, inicio, int(-recorrido * valor))

        r0 = radio * 0.24
        largo = radio * 0.38
        grosor = max(1.5, (math.tau * r0) / self.BANDAS * 0.62)
        pico_col = QColor(self.paleta["segundo"])
        for i in range(self.BANDAS):
            ang = (i / self.BANDAS) * math.tau - math.pi / 2
            valor = max(1.0, self._valores[i] * largo)
            pintor.setPen(QPen(alto_col, grosor, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            pintor.drawLine(
                QPointF(cx + math.cos(ang) * r0, cy + math.sin(ang) * r0),
                QPointF(cx + math.cos(ang) * (r0 + valor), cy + math.sin(ang) * (r0 + valor)),
            )
            rp = r0 + self._picos[i] * largo + 2
            pintor.setPen(Qt.PenStyle.NoPen)
            pintor.setBrush(pico_col)
            pintor.drawRect(QRectF(cx + math.cos(ang) * rp - 1, cy + math.sin(ang) * rp - 1, 2, 2))
            pintor.setBrush(Qt.BrushStyle.NoBrush)

        pintor.setPen(QPen(self._con_alfa(alto_col, 0.35), 1.0))
        pintor.drawLine(QPointF(cx - 4, cy), QPointF(cx + 4, cy))
        pintor.drawLine(QPointF(cx, cy - 4), QPointF(cx, cy + 4))

    # ---------- vectorscopio ----------
    def _pintar_vector(self, pintor, cx, cy, radio, alto_col):
        """
        El único que guarda memoria: en vez de borrar, oscurece lo anterior.
        Eso deja la estela de fósforo. El buffer se recrea si cambia el tamaño.
        """
        ancho, alto = self.width(), self.height()
        if self._estela is None or self._estela.size() != self.size():
            self._estela = QImage(ancho, alto, QImage.Format.Format_ARGB32_Premultiplied)
            self._estela.fill(QColor(self.paleta["lienzo"]))

        fondo = QColor(self.paleta["lienzo"])
        fondo.setAlphaF(0.22)

        buffer = QPainter(self._estela)
        buffer.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        buffer.fillRect(0, 0, ancho, alto, fondo)

        nivel = sum(self._valores) / len(self._valores)
        amplitud = radio * (0.28 + 0.52 * nivel)
        t = self._fase_visual

        camino = QPainterPath()
        pasos = 180
        for i in range(pasos + 1):
            u = (i / pasos) * math.tau
            x = cx + math.sin(u * 3 + t * 1.4) * amplitud
            y = cy + math.sin(u * 2 + t * 0.9 + self._semilla) * amplitud
            if i == 0:
                camino.moveTo(QPointF(x, y))
            else:
                camino.lineTo(QPointF(x, y))

        buffer.setPen(QPen(self._con_alfa(alto_col, 0.28), 3.2))
        buffer.drawPath(camino)
        buffer.setPen(QPen(alto_col, 1.3))
        buffer.drawPath(camino)
        buffer.end()

        # La pantalla del tubo es redonda: recortamos antes de volcar la estela.
        recorte = QPainterPath()
        recorte.addEllipse(QPointF(cx, cy), radio * 0.97, radio * 0.97)
        pintor.save()
        pintor.setClipPath(recorte)
        pintor.drawImage(0, 0, self._estela)
        pintor.setPen(QPen(self._con_alfa(alto_col, 0.12), 1.0))
        pintor.drawLine(QPointF(cx - radio * 0.94, cy), QPointF(cx + radio * 0.94, cy))
        pintor.drawLine(QPointF(cx, cy - radio * 0.94), QPointF(cx, cy + radio * 0.94))
        pintor.restore()

        pintor.setPen(QPen(self._con_alfa(alto_col, 0.22), 1.0))
        pintor.drawEllipse(QPointF(cx, cy), radio * 0.96, radio * 0.96)


class AnilloMini(QWidget):
    """
    Micro-anillo del riel de iconos: un porcentaje que se lee de reojo.
    Se usa para CPU y RAM, con el número dentro.
    """

    def __init__(self, etiqueta="", tono="senal", paleta=None, parent=None):
        super().__init__(parent)
        self.paleta = paleta or kalix_paletas.obtener(kalix_paletas.POR_DEFECTO)
        self.tono = tono
        self.etiqueta = etiqueta
        self.valor = 0.0
        self.setFixedSize(32, 32)
        self.setStyleSheet("background: transparent;")
        self.setToolTip(etiqueta)

    def set_paleta(self, paleta):
        self.paleta = paleta or self.paleta
        self.update()

    def set_valor(self, porcentaje):
        try:
            self.valor = max(0.0, min(1.0, float(porcentaje) / 100.0))
        except (TypeError, ValueError):
            return
        self.setToolTip(f"{self.etiqueta} {round(porcentaje)}%")
        self.update()

    def paintEvent(self, event):
        pintor = QPainter(self)
        pintor.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = min(self.width(), self.height()) / 2.0 - 3.0
        cx, cy = self.width() / 2.0, self.height() / 2.0
        caja = QRectF(cx - r, cy - r, r * 2, r * 2)

        pintor.setPen(QPen(QColor(255, 255, 255, 30), 2.5))
        pintor.drawEllipse(caja)

        color = QColor(self.paleta["senal"] if self.tono == "senal" else self.paleta["segundo"])
        lapiz = QPen(color, 2.5)
        lapiz.setCapStyle(Qt.PenCapStyle.RoundCap)
        pintor.setPen(lapiz)
        pintor.drawArc(caja, 90 * 16, int(-360 * 16 * self.valor))

        fuente = pintor.font()
        fuente.setPointSizeF(6.5)
        pintor.setFont(fuente)
        pintor.setPen(QColor(self.paleta["texto"]))
        pintor.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, str(round(self.valor * 100)))
        pintor.end()
