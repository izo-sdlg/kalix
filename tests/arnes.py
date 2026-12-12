"""
Arnés de caracterización del despachador de KALIX (Paso 1).

Objetivo: poder preguntar "¿a qué rama cae esta frase?" sin arrancar el
micrófono, la cámara, ChromaDB ni Google, y sin ejecutar ninguna acción
real.

Cómo funciona
-------------
1. Antes de importar kalix_neural se siembran módulos dobles en
   sys.modules. Cuando kalix_neural haga `from vision_engine import
   VisionEngine` recibirá un doble, así que torch/easyocr/chromadb nunca
   llegan a cargarse. El import baja de ~13 s a menos de 1 s.

2. Los dobles devuelven un objeto que es a la vez llamable y falso
   (`Vacio`). Eso importa: si un atributo devolviera una función normal
   sería *verdadero*, y una guarda como `if self.simplificador.activa:`
   capturaría todas las frases. Falso por defecto mantiene el flujo por
   donde va en la realidad cuando no hay nada activo.

3. Se ejecuta procesar_comando() bajo sys.settrace anotando qué líneas
   de kalix_neural.py se ejecutan. El inventario (inventario.py) sabe qué
   rango de líneas ocupa el cuerpo de cada rama, así que la rama que se
   disparó es aquella cuyo rango contiene alguna línea ejecutada.

Este arnés es temporal por diseño: cuando el Paso 2 sustituya la cascada
de condicionales por un registro de intenciones, la clasificación será
directa y el trazado sobrará. Lo que debe sobrevivir es el golden que
genera.
"""
import importlib.util
import io
import json
import os
import sys
import threading
import types
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ARCHIVO_DESPACHADOR = RAIZ / "kalix_neural.py"

# Módulos que kalix_neural importa y que aquí se sustituyen por dobles.
# pyautogui incluido: mueve el ratón de verdad si se le deja.
MODULOS_DOBLES = [
    "voice_engine", "llm_router", "system_controller", "dev_agent",
    "file_reader", "vision_engine", "google_agent", "iot_controller",
    "kalix_database", "macro_engine", "rgb_controller", "file_controller",
    "inventory_manager", "media_downloader", "file_processor",
    "autopilot_engine", "retroarch_controller", "config_manager",
    "comms_manager", "student_mode", "task_simplifier", "terminal_agent",
    "native_ui", "kalix_scan_ip", "kalix_heart", "kalix_console",
    "pyautogui",
]


class Vacio:
    """
    Valor de retorno universal de los dobles.

    Llamable (para métodos), falso (para guardas), vacío como texto (para
    interpolaciones) y sin __iter__ a propósito: si un manejador intenta
    desempaquetar el resultado en una tupla, revienta — y eso está bien,
    porque para entonces el trazador ya anotó en qué rama estábamos.
    """

    __slots__ = ()

    def __call__(self, *a, **k):
        return Vacio()

    def __getattr__(self, nombre):
        return Vacio()

    def __bool__(self):
        return False

    def __str__(self):
        return ""

    def __repr__(self):
        return "<vacio>"


class DobleClase:
    """Sustituye a una clase colaboradora: instanciarla no hace nada."""

    def __init__(self, *a, **k):
        pass

    def __getattr__(self, nombre):
        return Vacio()


class DobleModulo(types.ModuleType):
    """Módulo que entrega una DobleClase por cualquier nombre que le pidan."""

    def __getattr__(self, nombre):
        if nombre.startswith("__"):
            raise AttributeError(nombre)
        return type(nombre, (DobleClase,), {})


_MODULOS_PREVIOS = {}


def _sembrar_dobles():
    for nombre in MODULOS_DOBLES:
        _MODULOS_PREVIOS[nombre] = sys.modules.get(nombre)
        sys.modules[nombre] = DobleModulo(nombre)


def _restaurar_modulos():
    """
    Devuelve sys.modules a como estaba.

    Importante para no contaminar al resto de la suite: sin esto, un test
    que importe system_controller recibe el doble en vez del módulo de
    verdad, y falla por razones que no tienen nada que ver con lo que
    estaba probando. kalix_neural no se entera: ya guardó las referencias
    a los dobles en sus propias variables al importarse.
    """
    for nombre in MODULOS_DOBLES:
        anterior = _MODULOS_PREVIOS.get(nombre)
        if anterior is None:
            sys.modules.pop(nombre, None)
        else:
            sys.modules[nombre] = anterior


# Cargar una copia aislada de kalix_neural ligada a los dobles, aunque otro
# test anterior ya haya importado el módulo real en sys.modules.
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

_kalix_neural_previo = sys.modules.pop("kalix_neural", None)
_sembrar_dobles()
try:
    _spec = importlib.util.spec_from_file_location("kalix_neural", ARCHIVO_DESPACHADOR)
    kalix_neural = importlib.util.module_from_spec(_spec)
    sys.modules["kalix_neural"] = kalix_neural
    _spec.loader.exec_module(kalix_neural)
finally:
    _restaurar_modulos()
    if _kalix_neural_previo is None:
        sys.modules.pop("kalix_neural", None)
    else:
        sys.modules["kalix_neural"] = _kalix_neural_previo

# El kill switch llama a os._exit(0), que mataría el proceso de pruebas
# sin que pytest pudiera siquiera informar. Se neutraliza aquí.
os._exit = lambda *a, **k: (_ for _ in ()).throw(_KillSwitch())


class _KillSwitch(Exception):
    """Marca que la frase llegó al apagado del sistema."""


# Los manejadores lanzan hilos para hablar. Con dobles, esos hilos revientan
# al desempaquetar resultados vacíos y ensucian la salida con trazas que no
# aportan nada: la rama ya quedó identificada antes de llegar ahí.
threading.excepthook = lambda args: None


def nuevo_despachador():
    """
    Una instancia limpia de NeuralThread, con todos sus colaboradores
    dobles. Se crea una por frase: algunas ramas dejan estado (modo
    silencio, centinela, simplificador) que contaminaría a las
    siguientes.
    """
    despachador = kalix_neural.NeuralThread()
    # Es un import diferido dentro del manejador: los dobles sembrados al
    # importar el núcleo no lo interceptan. Clasificar "modo gestos" no
    # debe cargar MediaPipe ni arrancar el hilo de cámara.
    despachador._arrancar_gestos = lambda: setattr(despachador, "gestos_activos", True)
    return despachador


def clasificar(frase, inventario, origen="voz", estado=None):
    """
    Devuelve (id_rama, emisiones) para una frase.

    id_rama es None si ninguna rama la capturó, lo que significa que cayó
    al chat con la IA (la rama 11) o que se descartó antes de entrar.
    """
    despachador = nuevo_despachador()
    for atributo, valor in (estado or {}).items():
        setattr(despachador, atributo, valor)

    emisiones = []
    despachador.terminal_signal.connect(emisiones.append)

    lineas = set()
    archivo = str(ARCHIVO_DESPACHADOR)

    def trazar(marco, evento, arg):
        if marco.f_code.co_filename != archivo:
            return None
        if evento == "line":
            lineas.add(marco.f_lineno)
        return trazar

    despachador.ultima_intencion = None

    anterior = sys.gettrace()
    sys.settrace(trazar)
    try:
        despachador.procesar_comando(frase, origen=origen)
    except _KillSwitch:
        pass
    except Exception:
        # Los manejadores fallan con dobles (desempaquetados, índices...).
        # Da igual: lo que importa es por dónde pasó, no que termine.
        pass
    finally:
        sys.settrace(anterior)

    # Durante la migración del Paso 2 conviven las dos formas: lo que ya
    # está en el registro se identifica por su id, y lo que sigue en la
    # cascada, por las líneas que se ejecutaron.
    if getattr(despachador, "ultima_intencion", None):
        return despachador.ultima_intencion, emisiones

    return _rama_de(lineas, inventario), emisiones


#: Ninguna rama capturó la frase: se fue al chat con la IA (la rama 11 del
#: despachador, que no es un `if` y por tanto no está en el inventario).
CHAT_IA = "chat_ia"


def _rama_de(lineas, inventario):
    """
    Identifica la rama a partir de las líneas ejecutadas.

    Puede haber más de una candidata cuando una rama del despachador
    delega en otra función que también está inventariada; se queda con la
    más específica, es decir, la del rango más estrecho.
    """
    candidatas = [
        r for r in inventario
        if any(r["cuerpo_ini"] <= n <= r["cuerpo_fin"] for n in lineas)
    ]
    if not candidatas:
        return CHAT_IA
    candidatas.sort(key=lambda r: r["cuerpo_fin"] - r["cuerpo_ini"])
    return candidatas[0]["id"]


def ids_conocidos(inventario):
    """
    Todas las intenciones que existen, vengan de donde vengan.

    Durante la migración del Paso 2 están repartidas: las ya migradas en
    el registro y las demás en la cascada. Cualquier recuento que mire
    solo una de las dos fuentes da un número sin sentido.
    """
    del_registro = {intencion.id for intencion in nuevo_despachador().registro}
    de_la_cascada = {rama["id"] for rama in inventario}
    return del_registro | de_la_cascada


def cargar_inventario(ruta=None):
    ruta = ruta or (Path(__file__).parent / "inventario_intenciones.json")
    with io.open(ruta, encoding="utf-8") as f:
        return json.load(f)
