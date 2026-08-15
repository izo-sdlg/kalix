"""
Registro de intenciones de KALIX (FASE 8.0).

Sustituye la cascada de condicionales del despachador por una tabla de
datos. La diferencia de fondo no es estética: hoy una intención está
definida por *dónde* está escrita, y basta insertar una regla genérica
más arriba para que otra deje de alcanzarse — con la rama
`abre_la_carpeta_de_descargas` ya pasó. Aquí el orden es un número
explícito que se puede leer, comparar y cambiar.

Además, una intención declarada como datos (nombre, frases de disparo,
parámetros) es lo que hace falta para generar los esquemas de
herramientas del function calling de la Fase 8. Esa es la razón de que
este paso vaya antes.

Formas de coincidencia
----------------------
Las condiciones originales no eran todas iguales, así que el registro
reproduce las cuatro que existían de verdad:

    contiene   any(f in t for f in frases)      -- la mayoría
    empieza    t.startswith(tuple(frases))
    exacto     t.strip() in frases              -- "confirmar", "cancela"
    todas      todas las raíces presentes       -- ["agend", "macro"]

y dos modificadores que aparecían mezclados en las condiciones
compuestas:

    requiere   subcadenas que TAMBIÉN deben estar ("renombra ... a ...")
    excluye    subcadenas que NO deben estar ("resume" pero no "archivo")

Para lo que no encaja en ninguna forma —una expresión regular, una
consulta de estado— queda `condicion`, una función que recibe el texto y
decide. Es la puerta de escape, no el camino habitual: cuanto menos se
use, más útil es la tabla para generar esquemas después.
"""
import re
from dataclasses import dataclass, field
from typing import Callable, Optional


def coincide_por_raices(texto, raices):
    """
    Todas las raíces presentes como principio de palabra.

    Reproduce _coincide_intencion() del despachador original: "agend"
    casa con "agenda" y "agendar", pero no con una palabra que solo la
    contenga por dentro.
    """
    return all(
        re.search(r'\b' + re.escape(raiz) + r'\w*\b', texto)
        for raiz in raices
    )


@dataclass
class Intencion:
    """
    Una intención del despachador.

    prioridad: quién gana cuando varias casan. Número más bajo, antes.
    Al migrar se derivó del orden de ejecución real del despachador
    original, para que el comportamiento no cambiara al mover el código.
    """

    id: str
    prioridad: int
    handler: Callable
    frases: list = field(default_factory=list)
    modo: str = "contiene"
    requiere: list = field(default_factory=list)
    excluye: list = field(default_factory=list)
    condicion: Optional[Callable] = None
    solo_voz: bool = False
    descripcion: str = ""

    MODOS = ("contiene", "empieza", "exacto", "todas")

    def __post_init__(self):
        if self.modo not in self.MODOS:
            raise ValueError(
                f"Intención '{self.id}': modo '{self.modo}' desconocido. "
                f"Válidos: {', '.join(self.MODOS)}")
        if not self.frases and self.condicion is None:
            raise ValueError(
                f"Intención '{self.id}': sin frases y sin condición, "
                f"no puede dispararse nunca.")

    def casa(self, texto, origen="voz"):
        """¿Esta intención atiende este texto?"""
        if self.solo_voz and origen != "voz":
            return False

        if self.condicion is not None and not self.condicion(texto):
            return False

        if self.frases and not self._casan_las_frases(texto):
            return False

        if any(pieza not in texto for pieza in self.requiere):
            return False

        if any(pieza in texto for pieza in self.excluye):
            return False

        return True

    def _casan_las_frases(self, texto):
        if self.modo == "contiene":
            return any(f in texto for f in self.frases)
        if self.modo == "empieza":
            return texto.startswith(tuple(self.frases))
        if self.modo == "exacto":
            return texto.strip() in self.frases
        if self.modo == "todas":
            return coincide_por_raices(texto, self.frases)
        return False


class Registro:
    """
    La tabla de intenciones y la resolución de conflictos.

    resolver() devuelve la de mayor prioridad entre las que casan, en vez
    de la primera que se encuentre. Eso permite además preguntar qué
    OTRAS habrían casado, que es como se detectan las colisiones sin
    esperar a que un usuario se queje.
    """

    def __init__(self, intenciones=()):
        self._intenciones = []
        for intencion in intenciones:
            self.registrar(intencion)

    def registrar(self, intencion):
        repetida = next(
            (i for i in self._intenciones if i.id == intencion.id), None)
        if repetida:
            raise ValueError(f"Intención duplicada: '{intencion.id}'")
        self._intenciones.append(intencion)
        self._intenciones.sort(key=lambda i: i.prioridad)
        return intencion

    def __len__(self):
        return len(self._intenciones)

    def __iter__(self):
        return iter(self._intenciones)

    def candidatas(self, texto, origen="voz"):
        """Todas las que casan, de mayor a menor prioridad."""
        return [i for i in self._intenciones if i.casa(texto, origen)]

    def resolver(self, texto, origen="voz"):
        """La que atiende el texto, o None si ninguna."""
        candidatas = self.candidatas(texto, origen)
        return candidatas[0] if candidatas else None

    def colisiones(self, frases, origen="voz"):
        """
        Frases que casan con más de una intención.

        En el despachador original estos casos se resolvían en silencio
        por número de línea. Aquí se pueden listar.
        """
        encontradas = []
        for frase in frases:
            candidatas = self.candidatas(frase.lower().strip(), origen)
            if len(candidatas) > 1:
                encontradas.append((frase, [i.id for i in candidatas]))
        return encontradas
