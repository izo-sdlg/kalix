"""
Convierte manos en intenciones (PLAN_GESTOS.md, Fase 2).

Qué hace y qué NO hace
----------------------
Este módulo recibe manos ya detectadas y devuelve **nombres de intención**.
No abre la cámara, no llama a MediaPipe, no pulsa teclas y no sabe qué hace
`gesto_clic` cuando llega al despachador.

Eso es a propósito, y es la decisión de la fase que no se puede corregir
barato después: un gesto reconocido produce el nombre de una intención y
entra por la misma tabla que la voz y el texto
([kalix_intenciones.py](kalix_intenciones.py)). Si el detector llamara a
`pyautogui` directamente quedaría un segundo sistema de control paralelo al
que ya existe -dos sitios donde cambiar qué hace cada cosa, dos sitios donde
poner las confirmaciones- y ninguna forma de que una orden hablada y un
gesto compartan camino.

De paso, que no dependa de MediaPipe es lo que permite probarlo entero sin
una webcam: los tests fabrican manos y comprueban qué sale.

De dónde salen los números
--------------------------
Ninguna constante de aquí está puesta a ojo. Todas vienen de la Fase 0 y de
la ronda de dos manos, medidas con `herramientas/probar_gestos.py` sobre
esta cámara y esta luz:

    umbral de cierre 0,48 / apertura 0,83
        El pellizco cerrado llegó hasta 0,13 y el abierto bajó hasta 1,20.
        Los dos umbrales caen en el tercio central de ese hueco.

    confianza mínima 0,60
        Los seis gestos fiables puntuaron entre 0,65 y 0,95. `Thumb_Up` fue
        el más flojo con 0,65, así que el corte va justo debajo.

    confirmación de 3 fotogramas
        A 15 fps son 200 ms. Suficiente para que un gesto de paso no
        dispare, poco para que se note al hacerlo a propósito.

    tolerancia de 3 fotogramas sin mano
        La primera medida del deslizamiento en vivo registró 12 parpadeos
        del seguimiento en 251 fotogramas. Diez duraban 3 fotogramas o
        menos; los otros dos, 9 y 17, eran la mano saliéndose del encuadre
        de verdad. El corte cae en el hueco que separa las dos cosas.

Sobre la histéresis del pellizco
--------------------------------
Se cierra por debajo de 0,48 y no se vuelve a abrir hasta pasar de 0,83. Un
umbral único haría parpadear el clic cuando la mano se quedara justo encima:
diez clics donde había uno.
"""
from collections import deque

import kalix_console  # noqa: F401

#: Índices de los 21 puntos de MediaPipe que se usan aquí.
MUNECA, BASE_INDICE, PULGAR, INDICE = 0, 5, 4, 8

#: Pose de fábrica -> intención que emite. Solo poses que la medición dio
#: como fiables; `Thumb_Up`/`Thumb_Down` se dejan fuera de momento por no
#: tener acción natural, no por fallar.
POSES = {
    "Closed_Fist": "gesto_parar",
    "Victory": "gesto_colocar_ventana",
}

#: La llave del candado (Fase 3). No aparece en POSES a propósito: una
#: llave que además hace cosas no es una llave.
LLAVE = "Open_Palm"

#: Lo que puede salir de aquí. Sirve para que quien registre las
#: intenciones pueda comprobar que no se le olvida ninguna.
INTENCIONES = (
    "gesto_clic",
    "gesto_parar",
    "gesto_colocar_ventana",
    "gesto_pestana_siguiente",
    "gesto_pestana_anterior",
)


def pellizco(puntos):
    """
    Distancia pulgar-índice dividida por el ancho de la palma.

    Normalizada a propósito: en píxeles crudos, acercar la mano a la cámara
    agranda la separación y el umbral del clic deja de valer. Dividido por
    la palma, el número significa lo mismo a 30 cm que a un metro.

    Es la MISMA función que usa la sonda de medida, importada de aquí y no
    copiada. Una herramienta de medida desincronizada del código que mide
    es peor que no tener ninguna: daría números con aspecto de verdad.
    """
    if not puntos or len(puntos) <= INDICE:
        return None
    (px, py), (ix, iy) = puntos[PULGAR], puntos[INDICE]
    (mx, my), (bx, by) = puntos[MUNECA], puntos[BASE_INDICE]
    separacion = ((px - ix) ** 2 + (py - iy) ** 2) ** 0.5
    palma = ((mx - bx) ** 2 + (my - by) ** 2) ** 0.5
    if palma <= 0:
        return None
    return separacion / palma


class Mano:
    """
    Una mano vista en un fotograma, sin nada de MediaPipe dentro.

    `puntos` son 21 pares (x, y) normalizados a 0..1, con el eje X ya en
    espejo -mover la mano a la derecha aumenta la x-, que es como los
    entrega la captura.
    """

    __slots__ = ("puntos", "gesto", "confianza", "lado")

    def __init__(self, puntos, gesto="None", confianza=0.0, lado=None):
        self.puntos = puntos
        self.gesto = gesto or "None"
        self.confianza = confianza
        self.lado = lado

    @property
    def pellizco(self):
        return pellizco(self.puntos)

    @property
    def muneca(self):
        return self.puntos[MUNECA] if self.puntos else None

    def __repr__(self):
        return f"Mano({self.gesto} {self.confianza:.2f})"


class InterpreteDeGestos:
    """
    Estado de los gestos entre fotogramas.

    Tiene estado porque casi todo lo que importa aquí es una transición y
    no una foto: el clic ocurre cuando el pellizco SE CIERRA, no mientras
    está cerrado; una pose dispara una vez y no sesenta veces por segundo
    mientras se sostiene; y un deslizamiento no existe en un fotograma.
    """

    def __init__(self,
                 umbral_cierre=0.48,
                 umbral_apertura=0.83,
                 confianza_minima=0.60,
                 confirmacion=3,
                 exigir_candado=False,
                 tolerancia_candado=5,
                 tolerancia_mano=3,
                 desplazamiento_minimo=0.25,
                 ventana_deslizamiento=0.6,
                 reposo_deslizamiento=0.8):
        self.umbral_cierre = umbral_cierre
        self.umbral_apertura = umbral_apertura
        self.confianza_minima = confianza_minima
        self.confirmacion = confirmacion
        # En la Fase 2 el candado viene apagado: se arma a mano y el
        # interruptor de hombre muerto llega en la Fase 3. La lógica está
        # aquí desde el principio para que activarlo no obligue a reescribir
        # ningún gesto ya hecho.
        self.exigir_candado = exigir_candado
        self.tolerancia_candado = tolerancia_candado
        self.tolerancia_mano = tolerancia_mano
        self.desplazamiento_minimo = desplazamiento_minimo
        self.ventana_deslizamiento = ventana_deslizamiento
        self.reposo_deslizamiento = reposo_deslizamiento

        self._armado = not exigir_candado
        self._sin_llave = 0
        self._sin_actor = 0
        # Arranca "sin pareja vista" a proposito, y no en cero: si empezara a
        # cero, la primera mano suelta ya contaria como si hubiera tenido
        # compania.
        self._sin_pareja = tolerancia_candado
        self._cerrado = False
        self._pose = None
        self._pose_veces = 0
        self._pose_emitida = False
        self._traza = deque()
        self._desliz_hasta = 0.0

    # -- lo que ve quien lo usa ------------------------------------

    @property
    def armado(self):
        """¿Obedecería un gesto ahora mismo?"""
        return self._armado

    def observar(self, manos, ahora):
        """
        Un fotograma. Devuelve la lista de intenciones que dispara.

        Lista y no una sola porque nada impide que un mismo fotograma
        cierre un pellizco y complete un deslizamiento. Quien lo consuma
        decide qué hacer con eso; aquí no se inventa una prioridad que
        nadie ha medido.
        """
        manos = list(manos or [])
        # La llave solo existe si el candado está exigido. Buscarla siempre
        # tenía una consecuencia que no se ve leyendo el código: al deslizar,
        # la mano va ABIERTA y el clasificador la da como Open_Palm, así que
        # se marcaba como llave, no quedaba mano actora y la traza del
        # movimiento se borraba en cada fotograma. Con el candado apagado el
        # deslizamiento no podía dispararse jamás -y los otros gestos sí,
        # porque puño, victoria y pellizco no son Open_Palm-.
        llave = self._buscar_llave(manos) if self.exigir_candado else None
        self._actualizar_candado(llave is not None)

        actor = next((m for m in manos if m is not llave), None)
        if self.exigir_candado:
            actor = self._actor_con_pareja(llave, actor)
        if not self._armado:
            # Desarmar no admite tolerancia: el estado se tira entero.
            self._olvidar_actor()
            return []
        if actor is None:
            # Un parpadeo del seguimiento NO borra lo que se estaba haciendo.
            #
            # Antes sí, y se llevaba por delante el deslizamiento entero: la
            # medida en vivo grabó un golpe de 0,74 a 0,26 -de manual- que no
            # disparó nada porque en mitad del recorrido faltó UN fotograma,
            # se limpiaba la traza y no quedaba desplazamiento que acumular.
            # Con la mano moviéndose deprisa el detector la pierde a menudo:
            # 12 parpadeos en 251 fotogramas.
            #
            # La traza está acotada por tiempo, así que lo viejo caduca solo;
            # aguantar 200 ms sin mano no arrastra nada rancio. Protege igual
            # al pellizco, que al reiniciarse en un parpadeo volvía a dar por
            # nuevo un cierre que ya había hecho clic.
            self._sin_actor += 1
            if self._sin_actor >= self.tolerancia_mano:
                self._olvidar_actor()
            return []
        self._sin_actor = 0

        return (self._mirar_pellizco(actor)
                + self._mirar_pose(actor)
                + self._mirar_deslizamiento(actor, ahora))

    def reiniciar(self):
        """Olvida el estado. Se llama al desarmar, para no arrastrar nada."""
        self._sin_llave = 0
        self._sin_actor = 0
        self._sin_pareja = self.tolerancia_candado
        self._armado = not self.exigir_candado
        self._olvidar_actor()

    # -- las tripas ------------------------------------------------

    def _buscar_llave(self, manos):
        return next((m for m in manos
                     if m.gesto == LLAVE and m.confianza >= self.confianza_minima),
                    None)

    def _actualizar_candado(self, hay_llave):
        """
        El candado no se abre en cuanto desaparece la palma.

        El seguimiento pierde una mano de vez en cuando -la ronda de dos
        manos midió hasta un 40% de fotogramas con una sola mano teniendo
        las dos arriba-. Sin tolerancia, el candado se abriría a mitad de
        una orden por un parpadeo del detector.
        """
        if not self.exigir_candado:
            self._armado = True
            return
        if hay_llave:
            self._sin_llave = 0
            self._armado = True
            return
        self._sin_llave += 1
        if self._sin_llave >= self.tolerancia_candado:
            if self._armado:
                self._olvidar_actor()
            self._armado = False

    def _actor_con_pareja(self, llave, actor):
        """
        Con el candado exigido hacen falta DOS manos, no una que no sea llave.

        El candado dice "cualquier mano en palma abierta ARMA; cualquier OTRA
        mano que haga un gesto es la que ACTÚA". Las dos manos son
        constitutivas, pero mirar solo si esta mano no es la llave abre un
        agujero que la medida del silencio encontro y que no se ve leyendo el
        codigo: una sola mano en palma abierta cuya confianza baila alrededor
        del corte de 0,60 es la llave en un fotograma -y arma- y deja de serlo
        en el siguiente, con lo que pasa a ser su propia mano actora mientras
        el candado sigue armado. Se grabo con `Open_Palm 0,53` haciendo clic.

        La tolerancia sigue existiendo para lo que se creo -que el seguimiento
        pierda la llave a mitad de una orden no cancele la orden-, pero solo
        se aplica si la pareja llego a verse: con una sola mano en cuadro no
        hay nada que tolerar, porque nunca hubo dos.
        """
        if llave is not None and actor is not None:
            self._sin_pareja = 0
            return actor
        self._sin_pareja += 1
        if llave is None and self._sin_pareja >= self.tolerancia_candado:
            return None
        return actor

    def _olvidar_actor(self):
        self._cerrado = False
        self._pose = None
        self._pose_veces = 0
        self._pose_emitida = False
        self._traza.clear()

    def _mirar_pellizco(self, actor):
        valor = actor.pellizco
        if valor is None:
            return []
        if self._cerrado:
            # Solo se considera abierto de nuevo pasando el umbral ALTO.
            if valor >= self.umbral_apertura:
                self._cerrado = False
            return []
        if valor <= self.umbral_cierre:
            self._cerrado = True
            return ["gesto_clic"]
        return []

    def _mirar_pose(self, actor):
        nombre = actor.gesto if actor.confianza >= self.confianza_minima else "None"
        intencion = POSES.get(nombre)
        if intencion is None:
            self._pose = None
            self._pose_veces = 0
            self._pose_emitida = False
            return []

        if nombre == self._pose:
            self._pose_veces += 1
        else:
            self._pose = nombre
            self._pose_veces = 1
            self._pose_emitida = False

        if self._pose_veces >= self.confirmacion and not self._pose_emitida:
            # Una vez por pose sostenida. Para repetirla hay que soltarla:
            # si no, sostener el puño medio segundo mandaría parar diez
            # veces seguidas.
            self._pose_emitida = True
            return [intencion]
        return []

    def _mirar_deslizamiento(self, actor, ahora):
        muneca = actor.muneca
        if muneca is None:
            return []

        # Durante el reposo NO se anota nada, y no basta con no disparar.
        # Limpiar la traza solo al disparar dejaba que se rellenara con la
        # cola del mismo movimiento mientras duraba el bloqueo; al expirar,
        # esa cola volvía a superar el umbral y la pestaña saltaba dos
        # veces con un solo gesto. Lo encontró
        # test_el_reposo_impide_el_rebote.
        if ahora < self._desliz_hasta:
            self._traza.clear()
            return []

        self._traza.append((ahora, muneca[0]))
        borde = ahora - self.ventana_deslizamiento
        while self._traza and self._traza[0][0] < borde:
            self._traza.popleft()

        if len(self._traza) < 3:
            return []

        avance = muneca[0] - self._traza[0][1]
        if abs(avance) < self.desplazamiento_minimo:
            return []

        # Reposo tras disparar: un brazo no se detiene en seco, y sin esto
        # el final del propio movimiento dispararía un segundo deslizamiento.
        self._desliz_hasta = ahora + self.reposo_deslizamiento
        self._traza.clear()
        return ["gesto_pestana_siguiente" if avance > 0 else "gesto_pestana_anterior"]
