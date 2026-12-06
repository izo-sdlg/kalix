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
import unicodedata
from dataclasses import dataclass, field
from typing import Callable, Optional


def sin_tildes(texto):
    """
    Quita las tildes y las diéresis, deja la ñ en paz.

    Los transcriptores no son fiables con los acentos escritos. Whisper
    entrega "apagate" tan a menudo como "apágate" -es la misma palabra
    dicha igual de bien, solo cambia la ortografía-, y el emparejado
    literal del despachador no las daba por iguales.

    Eso tenía dos consecuencias, y la segunda es peor que la primera:

      1. 24 frases disparadoras eran inalcanzables si se perdía la tilde
         ('detén el piloto', 'qué tengo pendiente', 'búscame'...).
      2. "apagate" no casaba con el apagado de emergencia y acababa en
         `iot_dispositivo`, que intentaba apagar un aparato de la casa
         llamado "te". Una orden bien reconocida hacía otra cosa, en
         silencio.

    La ñ se conserva a propósito: en español distingue palabras
    ("año"/"ano"), no es un adorno como la tilde. Se saca de la
    descomposición, se procesa el resto y se vuelve a poner.
    """
    if not texto:
        return ""
    # La ñ y la Ñ se protegen antes de descomponer.
    protegido = texto.replace("ñ", "\0n").replace("Ñ", "\0N")
    descompuesto = unicodedata.normalize("NFD", protegido)
    limpio = "".join(c for c in descompuesto
                     if unicodedata.category(c) != "Mn")
    return limpio.replace("\0n", "ñ").replace("\0N", "Ñ")


def normalizar(texto):
    """
    Lo que se compara de verdad: minúsculas y sin tildes.

    NO recorta los espacios, y eso es deliberado. Media docena de frases
    disparadoras terminan en espacio a propósito -"recuerda que ",
    "escribe ", "pon "- para exigir que venga algo detrás, y `requiere`
    usa piezas como " a " donde los espacios SON la condición. Recortar
    aquí convertía `requiere=[" a "]` en `"a"`, que aparece dentro de
    "renombr**a**" y hacía casar la intención sin el argumento.
    """
    return sin_tildes((texto or "").lower())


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


def _distancia_edicion(a, b, limite=2):
    """Distancia de Levenshtein acotada; devuelve limite + 1 si se pasa."""
    if a == b:
        return 0
    if abs(len(a) - len(b)) > limite:
        return limite + 1
    fila = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        anterior = fila[0]
        fila[0] = i
        minimo_fila = i
        for j, cb in enumerate(b, 1):
            temp = fila[j]
            coste = 0 if ca == cb else 1
            fila[j] = min(fila[j] + 1, fila[j - 1] + 1, anterior + coste)
            anterior = temp
            if fila[j] < minimo_fila:
                minimo_fila = fila[j]
        if minimo_fila > limite:
            return limite + 1
    return fila[-1]


def prefijo_orden_casa(inicio, prefijos):
    """
    Comprueba si `inicio` (ya normalizado y sin signos al principio) abre con
    algún prefijo de orden.

    Primero busca coincidencia exacta por límite de palabra. Si no hay ninguna,
    aplica una tolerancia difusa conservadora SOLO sobre la primera palabra
    cuando mide al menos 5 letras y comparte raíz inicial (3 letras) con un
    verbo de orden de una sola palabra. Así errores típicos de transcripción
    como "reproduzco" o "reproduse" casan con "reproduce" sin abrir falsos
    positivos en preguntas o negaciones ("qué", "no", "explícame").
    """
    prefijos_norm = [normalizar(p).rstrip() for p in prefijos if p and p.strip()]
    if any(re.match(r"^" + re.escape(p) + r"(?:\b|$)", inicio)
           for p in prefijos_norm):
        return True

    coincidencia = re.match(r"^([a-zñ]+)", inicio)
    if not coincidencia:
        return False
    primera = coincidencia.group(1)
    if len(primera) < 5:
        return False

    for pref in prefijos_norm:
        if " " in pref or len(pref) < 5:
            continue
        if primera[:3] != pref[:3]:
            continue
        limite = 1 if min(len(primera), len(pref)) < 7 else 2
        if _distancia_edicion(primera, pref, limite=limite) <= limite:
            return True
    return False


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
    solo_gesto: bool = False
    descripcion: str = ""
    prefijos_orden: list = field(default_factory=list)

    MODOS = ("contiene", "empieza", "exacto", "todas")

    def __post_init__(self):
        if self.modo not in self.MODOS:
            raise ValueError(
                f"Intención '{self.id}': modo '{self.modo}' desconocido. "
                f"Válidos: {', '.join(self.MODOS)}")
        # Una intención de gesto no tiene frases y no puede tenerlas: no
        # llega por texto, llega por su id desde el intérprete de gestos.
        # Sin esta excepción, la validación de abajo -que existe para
        # cazar intenciones inalcanzables- las rechazaría todas.
        if self.solo_gesto:
            if self.frases or self.condicion is not None:
                raise ValueError(
                    f"Intención '{self.id}': solo_gesto no admite frases ni "
                    f"condición. Se alcanza por id, no por texto.")
        elif not self.frases and self.condicion is None:
            raise ValueError(
                f"Intención '{self.id}': sin frases y sin condición, "
                f"no puede dispararse nunca.")

        # Las versiones sin tildes se calculan UNA vez, al construir la
        # tabla, y no en cada frase que llega. Duplicados aparte: la tabla
        # traía 58 frases escritas dos veces, con y sin tilde, para esquivar
        # a mano lo que ahora se resuelve aquí; si quedan, se colapsan.
        self._frases_norm = list(dict.fromkeys(normalizar(f) for f in self.frases))
        self._requiere_norm = [normalizar(p) for p in self.requiere]
        self._excluye_norm = [normalizar(p) for p in self.excluye]

    def casa(self, texto, origen="voz"):
        """¿Esta intención atiende este texto?"""
        # Nunca, por ningún texto. Es lo que impide que decir "clic" en
        # mitad de una frase dispare el gesto del clic.
        if self.solo_gesto:
            return False
        if self.solo_voz and origen != "voz":
            return False

        # A la condición se le pasa el texto TAL CUAL. Son expresiones
        # regulares y consultas de estado escritas contra el texto real; si
        # se les quitaran las tildes por debajo, un patrón que busca
        # "envía|envia" seguiría funcionando pero otro que solo espere la
        # forma acentuada dejaría de casar sin que nadie se entere.
        if self.condicion is not None and not self.condicion(texto):
            return False

        normalizado = normalizar(texto)

        # Las intenciones de la aplicación exigen una petición al inicio.
        # Una orden citada dentro de una pregunta o de un argumento no
        # autoriza a ejecutarla, aunque coincida con una frase de disparo.
        if self.prefijos_orden:
            inicio = normalizado.lstrip(" \t\n¿¡")
            if not prefijo_orden_casa(inicio, self.prefijos_orden):
                return False

        if self.frases and not self._casan_las_frases(normalizado):
            return False

        if any(pieza not in normalizado for pieza in self._requiere_norm):
            return False

        if any(pieza in normalizado for pieza in self._excluye_norm):
            return False

        return True

    def _casan_las_frases(self, texto):
        """`texto` llega ya normalizado desde casa()."""
        if self.modo == "contiene":
            return any(f in texto for f in self._frases_norm)
        if self.modo == "empieza":
            return texto.startswith(tuple(self._frases_norm))
        if self.modo == "exacto":
            return texto.strip() in self._frases_norm
        if self.modo == "todas":
            return coincide_por_raices(texto, self._frases_norm)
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

    def por_id(self, id_intencion):
        """
        La intención que se llama así, o None.

        El despachador resuelve por texto porque la voz y el teclado
        traen texto. Los gestos no: el intérprete devuelve el NOMBRE de
        una intención, y esta es la puerta por la que entra. Sin ella
        habría que inventarle a cada gesto una frase falsa que resolver,
        y esa frase acabaría casando con algo dicho en voz alta.
        """
        return next((i for i in self._intenciones if i.id == id_intencion), None)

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

    def frases_redundantes(self):
        """
        Frases que solo se diferencian de otra en las tildes.

        Antes hacían falta -el emparejado era literal- y hoy sobran. Sirve
        para limpiar la tabla y, sobre todo, para que una intención nueva
        no tenga que acordarse de duplicar nada.
        """
        sobrantes = []
        for intencion in self._intenciones:
            vistas = {}
            for frase in intencion.frases:
                clave = normalizar(frase)
                if clave in vistas:
                    sobrantes.append((intencion.id, vistas[clave], frase))
                else:
                    vistas[clave] = frase
        return sobrantes
