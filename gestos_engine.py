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

    reposo de deslizamiento 1,5 segundos
        Las vueltas guiadas del 04/10/2026 emitían otra intención con el
        reposo anterior de 0,8 s: el regreso cruzó el umbral a 1,23–1,50 s
        del golpe. En reproducción, 1,5 s elimina ambos regresos sin perder
        los golpes pedidos; limita la cadencia de deslizamientos sucesivos.

Sobre la histéresis del pellizco
--------------------------------
Se cierra por debajo de 0,48 y no se vuelve a abrir hasta pasar de 0,83. Un
umbral único haría parpadear el clic cuando la mano se quedara justo encima:
diez clics donde había uno.

La toma del 03/10/2026 mostró que esa distancia también cae al usar un
ratón físico. El clic exige además medio, anular y meñique extendidos:
ángulo base-articulación-punta de al menos 150 grados y punta más alejada
de la muñeca que la articulación. Perder esa postura exige abrir de nuevo.
Los dos cierres sostenidos válidos dieron 162–180 grados; el umbral sigue
pendiente de ampliar con luz, distancia y orientación distintas.

La prueba de silencio alternado detectó otra apertura espuria de un solo
fotograma. Preparar o reabrir el clic exige ahora tres fotogramas seguidos
por encima de 0,83, con postura válida y permiso. A unos 10,6 fps implica
unos 0,19–0,28 segundos hasta confirmar la apertura; una ausencia corta el
conteo parcial sin borrar un cierre ya confirmado durante la tolerancia.
"""
from collections import deque
import math
from gestos_puntero import PunteroRelativo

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


def pellizco(puntos, tamano=None):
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
    # Los landmarks normalizados tienen distinta escala en cada eje si la
    # imagen es rectangular. Medimos en la geometría de píxeles de la sonda.
    ancho, alto = tamano if tamano is not None else (1, 1)
    if ancho <= 0 or alto <= 0:
        return None
    (px, py), (ix, iy) = puntos[PULGAR], puntos[INDICE]
    (mx, my), (bx, by) = puntos[MUNECA], puntos[BASE_INDICE]
    separacion = (((px - ix) * ancho) ** 2 + ((py - iy) * alto) ** 2) ** 0.5
    palma = (((mx - bx) * ancho) ** 2 + ((my - by) * alto) ** 2) ** 0.5
    if palma <= 0:
        return None
    return separacion / palma


def dedos_extendidos(puntos, tamano=None, angulo_minimo=150.):
    """Medio, anular y meñique rectos y con puntas alejadas de la muñeca.

    La distancia pulgar/índice también baja al sujetar un ratón. La postura
    explícita del pellizco exige los otros tres dedos extendidos. La toma
    del 03/10 mostró 162–180 grados en los cierres sostenidos; el ángulo
    y la distancia a la muñeca se comprueban en la geometría de píxeles.
    """
    if not puntos or len(puntos) < 21:
        return False
    ancho, alto = tamano if tamano is not None else (1, 1)
    if not all(math.isfinite(v) and v > 0 for v in (ancho, alto)):
        return False
    ps = [(x * ancho, y * alto) for x, y in puntos]
    if not all(math.isfinite(v) for p in ps for v in p):
        return False
    limite = math.cos(math.radians(angulo_minimo))
    for base, articulacion, punta in ((9, 10, 12), (13, 14, 16), (17, 18, 20)):
        u = tuple(a - b for a, b in zip(ps[base], ps[articulacion]))
        v = tuple(a - b for a, b in zip(ps[punta], ps[articulacion]))
        norma = math.hypot(*u) * math.hypot(*v)
        if (norma == 0 or sum(a * b for a, b in zip(u, v)) / norma > limite
                or math.dist(ps[punta], ps[0]) <= math.dist(ps[articulacion], ps[0])):
            return False
    return True


def indice_apuntando(puntos, tamano=None):
    """Índice recto y los otros tres dedos recogidos, como apoyo al clasificador."""
    if not puntos or len(puntos) < 21:
        return False
    ancho, alto = tamano or (1, 1)
    if not all(math.isfinite(v) and v > 0 for v in (ancho, alto)):
        return False
    ps = [(x * ancho, y * alto) for x, y in puntos]
    if not all(math.isfinite(v) for p in ps for v in p):
        return False

    def extendido(base, articulacion, punta):
        u = tuple(a - b for a, b in zip(ps[base], ps[articulacion]))
        v = tuple(a - b for a, b in zip(ps[punta], ps[articulacion]))
        norma = math.hypot(*u) * math.hypot(*v)
        return (norma > 0 and sum(a * b for a, b in zip(u, v)) / norma <= math.cos(math.radians(150))
                and math.dist(ps[punta], ps[0]) > math.dist(ps[articulacion], ps[0]))

    return (extendido(5, 6, 8)
            and not any(extendido(*dedo) for dedo in ((9, 10, 12), (13, 14, 16), (17, 18, 20))))


class Mano:
    """
    Una mano vista en un fotograma, sin nada de MediaPipe dentro.

    `puntos` son 21 pares (x, y) normalizados a 0..1, con el eje X ya en
    espejo -mover la mano a la derecha aumenta la x-, que es como los
    entrega la captura.
    """

    __slots__ = ("puntos", "gesto", "confianza", "lado", "tamano")

    def __init__(self, puntos, gesto="None", confianza=0.0, lado=None, tamano=None):
        self.puntos = puntos
        self.gesto = gesto or "None"
        self.confianza = confianza
        self.lado = lado
        self.tamano = tamano

    @property
    def pellizco(self):
        return pellizco(self.puntos, self.tamano)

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
                 reposo_deslizamiento=1.5,
                 exigir_pose_pellizco=True,
                 angulo_dedos_minimo=150.,
                 confirmacion_apertura=3,
                 identidad_pareja_estricta=True,
                 desplazamiento_indice_minimo=0.20,
                 tolerancia_indice=0.6,
                 puntero_continuo=False,
                 sensibilidad_puntero=.30):
        if (not isinstance(sensibilidad_puntero, (int, float))
                or isinstance(sensibilidad_puntero, bool)
                or not math.isfinite(sensibilidad_puntero)
                or not .1 <= sensibilidad_puntero <= 1.):
            raise ValueError("La sensibilidad debe estar entre 0,1 y 1.")
        self.sensibilidad_puntero = sensibilidad_puntero
        self.puntero_continuo = bool(puntero_continuo)
        self._puntero = PunteroRelativo(sensibilidad_puntero)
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
        self.exigir_pose_pellizco = exigir_pose_pellizco
        self.angulo_dedos_minimo = angulo_dedos_minimo
        self.confirmacion_apertura = confirmacion_apertura
        self.identidad_pareja_estricta = identidad_pareja_estricta
        self.desplazamiento_indice_minimo = desplazamiento_indice_minimo
        self.tolerancia_indice = tolerancia_indice
        if (not isinstance(tolerancia_indice, (int, float)) or isinstance(tolerancia_indice, bool)
                or not math.isfinite(tolerancia_indice) or not 0 <= tolerancia_indice <= 1):
            raise ValueError("La tolerancia del índice debe estar entre 0 y 1 segundo.")
        if desplazamiento_indice_minimo is not None and (
                not isinstance(desplazamiento_indice_minimo, (int, float))
                or isinstance(desplazamiento_indice_minimo, bool)
                or not math.isfinite(desplazamiento_indice_minimo)
                or not 0 < desplazamiento_indice_minimo <= 1):
            raise ValueError("El desplazamiento con índice debe estar entre 0 y 1, o ser None.")
        if not 0 < angulo_dedos_minimo < 180:
            raise ValueError("El ángulo mínimo de dedos debe estar entre 0 y 180.")
        if (not isinstance(confirmacion_apertura, int) or isinstance(confirmacion_apertura, bool)
                or confirmacion_apertura < 1):
            raise ValueError("La confirmación de apertura debe ser un entero positivo.")

        self._armado = not exigir_candado
        self._sin_llave = 0
        self._sin_actor = 0
        # Arranca "sin pareja vista" a proposito, y no en cero: si empezara a
        # cero, la primera mano suelta ya contaria como si hubiera tenido
        # compania.
        self._sin_pareja = tolerancia_candado
        self._cerrado = False
        self._pellizco_preparado = not exigir_candado
        self._apertura_veces = 0
        self._pose = None
        self._pose_veces = 0
        self._pose_emitida = False
        self._traza = deque()
        self._desliz_hasta = 0.0
        self._indice_veces = 0
        self._indice_hasta = 0.
        self._posiciones_pareja = None
        self._diagnostico = {}
        self._palma_veces = 0
        self._palma_y = None

    # -- lo que ve quien lo usa ------------------------------------

    @property
    def armado(self):
        """Candado retenido durante la tolerancia; no implica permiso de acción."""
        return self._armado

    @property
    def diagnostico(self):
        """Estado del último fotograma; los índices corresponden a su lista de manos."""
        return dict(self._diagnostico, pellizco_preparado=self._pellizco_preparado,
                    cerrado=self._cerrado, pose=self._pose, pose_veces=self._pose_veces,
                    sin_actor=self._sin_actor, apertura_veces=self._apertura_veces,
                    indice_veces=self._indice_veces, indice_hasta=self._indice_hasta)

    def configuracion(self):
        """Parámetros necesarios para reproducir una toma sin cámara."""
        nombres = ("umbral_cierre", "umbral_apertura", "confianza_minima",
                   "confirmacion", "exigir_candado", "tolerancia_candado",
                   "tolerancia_mano", "desplazamiento_minimo",
                   "ventana_deslizamiento", "reposo_deslizamiento",
                   "exigir_pose_pellizco", "angulo_dedos_minimo", "confirmacion_apertura",
                   "identidad_pareja_estricta", "desplazamiento_indice_minimo", "tolerancia_indice",
                   "puntero_continuo", "sensibilidad_puntero")
        return {n: getattr(self, n) for n in nombres}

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
        llave, actor = self._seleccionar_pareja(manos) if self.exigir_candado else (
            None, manos[0] if manos else None)
        self._actualizar_candado(llave is not None)
        if self.exigir_candado:
            actor = self._actor_con_pareja(llave, actor)
        habilitado = self._armado and actor is not None and (
            not self.exigir_candado or llave is not None)
        if not habilitado:
            self._puntero.reiniciar()
            self._palma_veces = 0
            self._palma_y = None
            if self.puntero_continuo:
                self._traza.clear()
            self._indice_veces = 0
            self._indice_hasta = 0.
        self._diagnostico = {
            "armado": self._armado,
            "habilitado": habilitado,
            "llave": next((n for n, m in enumerate(manos) if m is llave), None),
            "actor": next((n for n, m in enumerate(manos) if m is actor), None),
            "sin_llave": self._sin_llave,
            "sin_pareja": self._sin_pareja,
            "pellizco_preparado": self._pellizco_preparado,
            "estado": "armado" if habilitado else "esperando_llave",
            "pose_pellizco_valida": False,
            "t": ahora,
            "actor_x": actor.muneca[0] if actor is not None and actor.muneca else None,
            "actor_gesto": actor.gesto if actor is not None else None,
            "actor_confianza": actor.confianza if actor is not None else 0.,
            "posiciones_pareja": self._posiciones_pareja,
            "deslizamiento_estado": "sin_permiso",
            "deslizamiento_avance": None,
            "deslizamiento_muestras": 0,
            "deslizamiento_umbral": self.desplazamiento_minimo,
            "deslizamiento_reposo": max(0., self._desliz_hasta - ahora),
            "puntero": None,
            "puntero_continuo": self.puntero_continuo,
            "control": "pausa",
        }
        if not self._armado:
            # Desarmar no admite tolerancia: el estado se tira entero.
            self._olvidar_actor()
            # La confianza de la pose no es identidad. Si las dos manos
            # siguen visibles, conservar sus papeles evita que una actora
            # abierta se vuelva llave tras cinco lecturas débiles de la
            # llave real (toma 04/10/2026, paso 7). Esto no conserva permiso
            # ni trazas; la pareja deberá volver a validar la llave original.
            if not self.identidad_pareja_estricta or len(manos) != 2:
                self._posiciones_pareja = None
            return []
        if self.exigir_candado and not habilitado:
            self._apertura_veces = 0
            # La tolerancia conserva identidad e histéresis, nunca autoriza
            # órdenes con una sola mano. La traza conserva el inicio durante
            # un parpadeo: solo se consulta al volver a validar los papeles
            # de ambas manos. Borrarla aquí perdía un golpe real de 0,48
            # por un solo fotograma sin actora (toma 03/10/2026). Si falta
            # la llave, sí se corta el movimiento: al retirar permiso no
            # se arrastra una orden anterior hasta el siguiente armado.
            if llave is None:
                self._traza.clear()
            self._sin_actor += 1
            if self._sin_actor >= self.tolerancia_mano:
                self._olvidar_actor()
            return []
        if actor is None:
            self._apertura_veces = 0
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

        salida = self._mirar_pellizco(actor) + self._mirar_pose(actor)
        if self.puntero_continuo:
            # Todas las acciones están disponibles. La postura decide el
            # significado del movimiento, sin elegir modos en la interfaz.
            apuntando = (actor.gesto == "Pointing_Up"
                         and actor.confianza >= self.confianza_minima)
            if actor.gesto in ("Pointing_Up", "None") and not apuntando:
                apuntando = indice_apuntando(actor.puntos, actor.tamano)
            valor = actor.pellizco
            abierta = (actor.gesto == "Open_Palm" and actor.confianza >= self.confianza_minima
                       and valor is not None and valor >= self.umbral_apertura)
            if apuntando and valor is not None and valor > self.umbral_cierre:
                self._traza.clear()
                self._palma_veces = 0
                self._palma_y = None
                self._diagnostico["puntero"] = self._puntero.observar(actor.puntos[INDICE], ahora)
                self._diagnostico["puntero_centro"] = self._puntero.centro
                self._diagnostico["control"] = "puntero"
                self._diagnostico["deslizamiento_estado"] = "indice_puntero"
            else:
                self._puntero.reiniciar()
                if abierta and actor.muneca is not None:
                    if self._palma_y is None:
                        self._palma_y = actor.muneca[1]
                    self._palma_veces += 1
                    self._diagnostico["control"] = "pestanas"
                    if abs(actor.muneca[1] - self._palma_y) > .12:
                        self._traza.clear()
                        self._palma_veces = 0
                        self._palma_y = None
                        self._diagnostico["deslizamiento_estado"] = "movimiento_vertical"
                    else:
                        deslizamiento = self._mirar_deslizamiento(actor, ahora)
                        if deslizamiento:
                            # Evita que el cierre al terminar un deslizamiento
                            # se convierta además en un clic en la nueva pestaña.
                            self._pellizco_preparado = False
                            self._apertura_veces = 0
                        salida += deslizamiento
                else:
                    self._traza.clear()
                    self._palma_veces = 0
                    self._palma_y = None
                    self._diagnostico["control"] = "clic" if self._cerrado else "postura"
            return salida
        return salida + self._mirar_deslizamiento(actor, ahora)

    def cambiar_modo_puntero(self, activo):
        """Se aplica entre fotogramas; exige preparar otra vez el pellizco."""
        self.puntero_continuo = bool(activo)
        self._olvidar_actor()
        self._pellizco_preparado = False
        self._diagnostico = {}

    def reiniciar(self):
        """Olvida el estado. Se llama al desarmar, para no arrastrar nada."""
        self._sin_llave = 0
        self._sin_actor = 0
        self._sin_pareja = self.tolerancia_candado
        self._armado = not self.exigir_candado
        self._posiciones_pareja = None
        self._diagnostico = {}
        self._desliz_hasta = 0.0
        self._olvidar_actor()

    # -- las tripas ------------------------------------------------

    def _buscar_llave(self, manos):
        return next((m for m in manos
                     if m.gesto == LLAVE and m.confianza >= self.confianza_minima),
                    None)

    def _seleccionar_pareja(self, manos):
        """Mantiene los papeles por posición, nunca por Left/Right u orden.

        Si ambas palmas aparecen sin una pareja previa, no se elige una al
        azar. Una vez elegidos los papeles, dos palmas pueden deslizar sin
        intercambiarlos. Un cruce ambiguo suspende las acciones.
        """
        if len(manos) != 2:
            # Una llave visible conserva el candado, pero no puede actuar.
            llave = self._buscar_llave(manos)
            if llave is not None and self._posiciones_pareja is not None:
                posicion_llave, posicion_actor = self._posiciones_pareja
                if llave.muneca is None:
                    return None, None
                a_llave = sum((x - y) ** 2 for x, y in zip(llave.muneca, posicion_llave))
                a_actor = sum((x - y) ** 2 for x, y in zip(llave.muneca, posicion_actor))
                if a_llave >= a_actor:
                    return None, None
            return llave, None
        if (any(m.muneca is None for m in manos)
                or manos[0].muneca == manos[1].muneca):
            return None, None
        if self._posiciones_pareja is not None:
            anterior_llave, anterior_actor = self._posiciones_pareja
            if all(m.muneca is not None for m in manos):
                def distancia(a, b):
                    return sum((x - y) ** 2 for x, y in zip(a, b))
                directo = (distancia(anterior_llave, manos[0].muneca)
                           + distancia(anterior_actor, manos[1].muneca))
                inverso = (distancia(anterior_llave, manos[1].muneca)
                           + distancia(anterior_actor, manos[0].muneca))
                if abs(directo - inverso) > 1e-12:
                    llave, actor = manos if directo < inverso else reversed(manos)
                    if self.identidad_pareja_estricta:
                        self._posiciones_pareja = (llave.muneca, actor.muneca)
                    if llave.gesto == LLAVE and llave.confianza >= self.confianza_minima:
                        self._posiciones_pareja = (llave.muneca, actor.muneca)
                        return llave, actor
                    # No se permite que la antigua actora se vuelva llave
                    # durante el parpadeo de la llave original.
                    return None, None
                return None, None
        llaves = [m for m in manos
                  if m.gesto == LLAVE and m.confianza >= self.confianza_minima]
        if len(llaves) != 1:
            return None, None
        llave = llaves[0]
        actor = next(m for m in manos if m is not llave)
        if self.identidad_pareja_estricta and actor.gesto == LLAVE:
            # Dos palmas sin papeles previos son ambiguas aunque una tenga
            # confianza baja. Se necesita presentar la actora semiabierta.
            return None, None
        if llave.muneca is not None and actor.muneca is not None:
            self._posiciones_pareja = (llave.muneca, actor.muneca)
        return llave, actor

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
        """La pareja debe verse ahora; la tolerancia solo conserva el estado."""
        if llave is not None and actor is not None:
            self._sin_pareja = 0
            return actor
        self._sin_pareja += 1
        return None

    def _olvidar_actor(self):
        self._puntero.reiniciar()
        self._palma_veces = 0
        self._palma_y = None
        self._indice_veces = 0
        self._indice_hasta = 0.
        self._cerrado = False
        self._pellizco_preparado = not self.exigir_candado
        self._apertura_veces = 0
        self._pose = None
        self._pose_veces = 0
        self._pose_emitida = False
        self._traza.clear()

    def _mirar_pellizco(self, actor):
        postura = dedos_extendidos(actor.puntos, actor.tamano, self.angulo_dedos_minimo)
        self._diagnostico["pose_pellizco_valida"] = postura
        if self.exigir_pose_pellizco and not postura:
            # Una mano doblada sobre ratón/teclado no prepara ni cierra un clic.
            # Recuperar la postura con las puntas ya juntas tampoco dispara:
            # primero hay que ver apertura válida. Evita repetirse si se pierde
            # brevemente la postura mientras el pellizco sigue cerrado.
            self._pellizco_preparado = False
            self._cerrado = False
            self._apertura_veces = 0
            return []
        valor = actor.pellizco
        if valor is None:
            self._apertura_veces = 0
            return []
        self._apertura_veces = self._apertura_veces + 1 if valor >= self.umbral_apertura else 0
        if not self._pellizco_preparado:
            # Armar con la mano ya cerrada no es una transición de clic.
            # Primero hay que ver la apertura de esa misma mano.
            if self._apertura_veces >= self.confirmacion_apertura:
                self._pellizco_preparado = True
            return []
        if self._cerrado:
            # Solo se considera abierto de nuevo pasando el umbral ALTO.
            if self._apertura_veces >= self.confirmacion_apertura:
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
        # La toma 68 midió un golpe Pointing_Up de 0,223: con 0,25 se
        # perdía. Bajar todos los gestos a 0,20 añadía retornos y movimiento
        # durante pellizcos en las tomas 11/12. Solo una pose deliberada y
        # confirmada habilita el recorrido corto; los demás conservan 0,25.
        self._indice_veces = self._indice_veces + 1 if (
            actor.gesto == "Pointing_Up" and actor.confianza >= self.confianza_minima) else 0
        if self._indice_veces >= self.confirmacion:
            self._indice_hasta = ahora + self.tolerancia_indice
        if actor.gesto not in ("Pointing_Up", "Open_Palm", "None") or self._cerrado:
            self._indice_hasta = 0.
        minimo = self.desplazamiento_minimo
        if (self.desplazamiento_indice_minimo is not None and not self._cerrado
                and (self._indice_veces >= self.confirmacion or ahora < self._indice_hasta)):
            minimo = min(minimo, self.desplazamiento_indice_minimo)
        self._diagnostico["deslizamiento_umbral"] = minimo
        muneca = actor.muneca
        if muneca is None:
            self._diagnostico["deslizamiento_estado"] = "sin_muneca"
            return []

        # Durante el reposo NO se anota nada, y no basta con no disparar.
        # Limpiar la traza solo al disparar dejaba que se rellenara con la
        # cola del mismo movimiento mientras duraba el bloqueo; al expirar,
        # esa cola volvía a superar el umbral y la pestaña saltaba dos
        # veces con un solo gesto. Lo encontró
        # test_el_reposo_impide_el_rebote.
        if ahora < self._desliz_hasta:
            self._traza.clear()
            self._diagnostico["deslizamiento_estado"] = "reposo"
            return []

        self._traza.append((ahora, muneca[0]))
        borde = ahora - self.ventana_deslizamiento
        while self._traza and self._traza[0][0] < borde:
            self._traza.popleft()

        avance = muneca[0] - self._traza[0][1]
        self._diagnostico.update(deslizamiento_avance=avance,
                                 deslizamiento_muestras=len(self._traza))
        if len(self._traza) < 3 or (self.puntero_continuo and self._palma_veces < self.confirmacion):
            self._diagnostico["deslizamiento_estado"] = "faltan_muestras"
            return []

        if abs(avance) < minimo:
            self._diagnostico["deslizamiento_estado"] = "recorrido_insuficiente"
            return []

        # Reposo tras disparar: un brazo no se detiene en seco, y sin esto
        # el final del propio movimiento dispararía un segundo deslizamiento.
        self._desliz_hasta = ahora + self.reposo_deslizamiento
        self._traza.clear()
        self._diagnostico["deslizamiento_estado"] = "emitido"
        return ["gesto_pestana_siguiente" if avance > 0 else "gesto_pestana_anterior"]
