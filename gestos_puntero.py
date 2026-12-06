"""Seguimiento relativo del índice, independiente de cámara y escritorio."""
import math


class PunteroRelativo:
    """El cursor acompaña el desplazamiento del dedo y se detiene con él.

    Filtra temblores pequeños sin exigir una excursión desde un centro fijo.
    La ganancia sigue el ajuste del usuario; no depende de los fps.
    """

    def __init__(self, sensibilidad=.30):
        self.sensibilidad = sensibilidad
        self.reiniciar()

    def reiniciar(self):
        self.centro = self.filtrado = self.emitido = self.crudo = self.t = None

    def observar(self, punto, ahora):
        if (punto is None or not math.isfinite(ahora)
                or not all(math.isfinite(v) and 0 <= v <= 1 for v in punto)):
            self.reiniciar()
            return None
        if (self.t is None or not 0 < ahora - self.t <= .25
                or math.dist(punto, self.crudo) > .35):
            self.centro = self.filtrado = self.emitido = self.crudo = tuple(punto)
            self.t = ahora
            return None
        dt = ahora - self.t
        self.t = ahora
        filtrado, emitido, salida = [], [], []
        for anterior, objetivo, crudo, ultimo in zip(self.filtrado, punto, self.crudo, self.emitido):
            rapidez = abs(objetivo - crudo) / dt
            # La mano quieta recibe más filtrado; al moverla se reduce la
            # constante a 12 ms para que el cursor no persiga una cola lenta.
            tau = .012 if rapidez > .12 else .045
            alfa = 1 - math.exp(-dt / tau)
            valor = anterior + alfa * (objetivo - anterior)
            diferencia = valor - ultimo
            # Histéresis respecto de lo ya enviado, no respecto de la posición
            # inicial: un desplazamiento lento se acumula y acaba transmitido.
            avance = math.copysign(max(0., abs(diferencia) - .0015), diferencia)
            filtrado.append(valor)
            emitido.append(ultimo + avance)
            salida.append(avance * 2 * self.sensibilidad)
        self.crudo = tuple(punto)
        self.filtrado, self.emitido = tuple(filtrado), tuple(emitido)
        return tuple(salida)


def destino_en_pantallas(posicion, desplazamiento, pantallas):
    """Proyecta el movimiento sobre pantallas reales, incluidas las de X negativa."""
    izquierda = min(r[0] for r in pantallas)
    arriba = min(r[1] for r in pantallas)
    derecha = max(x + w - 1 for x, y, w, h in pantallas)
    abajo = max(y + h - 1 for x, y, w, h in pantallas)
    x = posicion[0] + desplazamiento[0] * (derecha - izquierda + 1)
    y = posicion[1] + desplazamiento[1] * (abajo - arriba + 1)
    candidatos = [(min(px + w - 1, max(px, x)), min(py + h - 1, max(py, y)))
                  for px, py, w, h in pantallas]
    return min(candidatos, key=lambda p: (p[0] - x) ** 2 + (p[1] - y) ** 2)
