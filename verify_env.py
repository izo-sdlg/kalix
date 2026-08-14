"""
KALIX - Auditoría del Entorno
=============================
Revisa que todo lo que KALIX necesita esté instalado y configurado,
agrupado por fase del proyecto. Ejecutar con:

    venv\\Scripts\\python.exe verify_env.py

No modifica nada: solo diagnostica y te dice qué falta y cómo arreglarlo.
"""

import importlib
import os
import shutil
import subprocess
import sys

# (módulo_a_importar, nombre_para_pip, es_obligatorio)
DEPENDENCIAS = {
    "FASE 1.1 - Machine Learning": [
        ("torch", "torch", True),
        ("sklearn", "scikit-learn", True),
        ("spacy", "spacy", True),
        ("nltk", "nltk", True),
        ("numpy", "numpy", True),
        ("tensorflow", "tensorflow", False),
    ],
    "FASE 1.1 - Interfaz Gráfica": [
        ("PyQt6.QtWidgets", "PyQt6", True),
        ("qdarktheme", "pyqtdarktheme", True),
    ],
    "FASE 1.2 - Capa LLM Híbrida": [
        ("google.genai", "google-genai", True),
        ("requests", "requests", True),
        ("dotenv", "python-dotenv", True),
    ],
    "FASE 1.3 - Canal de Voz": [
        ("edge_tts", "edge-tts", True),
        ("pygame", "pygame", True),
        ("speech_recognition", "SpeechRecognition", True),
        ("pyaudio", "PyAudio", True),
    ],
    "FASE 2 - Control del Sistema": [
        ("psutil", "psutil", True),
        ("pyautogui", "pyautogui", True),
        ("pynput", "pynput", True),
        ("pywhatkit", "pywhatkit", False),
        ("pyperclip", "pyperclip", True),
        ("pygetwindow", "PyGetWindow", True),
        ("pycaw", "pycaw", True),
        ("screen_brightness_control", "screen_brightness_control", False),
        ("win32gui", "pywin32", True),
        ("wmi", "WMI", False),
        ("openrgb", "openrgb-python", False),
    ],
    "FASE 2 - Archivos e Inventario": [
        ("send2trash", "Send2Trash", True),
        ("PyPDF2", "PyPDF2", True),
        ("docx", "python-docx", True),
    ],
    "FASE 3 - Google Cloud": [
        ("googleapiclient", "google-api-python-client", True),
        ("google_auth_oauthlib", "google-auth-oauthlib", True),
    ],
    "FASE 4 - Visión Computarizada": [
        ("mss", "mss", True),
        ("cv2", "opencv-contrib-python", True),
        ("easyocr", "easyocr", True),
        ("PIL", "pillow", True),
    ],
    "FASE 5 - Memoria Vectorial": [
        ("chromadb", "chromadb", True),
    ],
    "FASE 6 - Multimedia": [
        ("yt_dlp", "yt-dlp", True),
    ],
}

# Claves del .env: (nombre, para_qué_sirve, es_obligatoria)
CLAVES_ENV = [
    ("GEMINI_API_KEY", "Cerebro principal en la nube (Gemini)", False),
    ("OPENROUTER_API_KEY", "Catálogo multi-modelo (Claude, GPT, Llama)", False),
    ("OLLAMA_URL", "Cerebro local sin internet (Ollama)", False),
    ("DEFAULT_MODEL", "Modelo de IA por defecto", False),
    ("DEFAULT_CITY", "Ciudad por defecto para el clima", False),
]

ARCHIVOS_CONFIG = [
    ("kalix_config.json", "Preferencias de interfaz y sistema", False),
    ("credentials.json", "Credenciales OAuth de Google (Calendar/Drive)", False),
    ("token.json", "Sesión de Google ya autorizada", False),
    ("iot_secrets.json", "Clave IFTTT para Smart Home", False),
]

VERDE, ROJO, AMARILLO, AZUL, GRIS, RESET = (
    "\033[92m", "\033[91m", "\033[93m", "\033[96m", "\033[90m", "\033[0m"
)

# Símbolos bonitos por defecto; si la consola no puede con Unicode se
# sustituyen por ASCII en _preparar_consola().
OK, FALLA, OPC, VINETA = "✓", "✗", "○", "▸"


def _preparar_consola():
    """
    La consola de Windows arranca en cp1252 y revienta con UnicodeEncodeError
    al imprimir '✓' o '▸'. Forzamos UTF-8; si el terminal no lo soporta,
    degradamos a símbolos ASCII en vez de fallar.
    """
    global OK, FALLA, OPC, VINETA

    if os.name == "nt":
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            # 7 = ENABLE_PROCESSED_OUTPUT | ENABLE_WRAP_AT_EOL | ENABLE_VIRTUAL_TERMINAL_PROCESSING
            kernel32.SetConsoleMode(kernel32.GetStdHandle(-11), 7)
        except Exception:
            pass

    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    # Comprobamos si el destino real aguanta los símbolos antes de usarlos.
    try:
        "".join((OK, FALLA, OPC, VINETA)).encode(sys.stdout.encoding or "utf-8")
    except Exception:
        OK, FALLA, OPC, VINETA = "[OK]", "[X]", "[-]", ">"


def revisar_modulo(nombre_modulo):
    """Intenta importar el módulo. Devuelve (disponible, versión_o_error)."""
    try:
        modulo = importlib.import_module(nombre_modulo)
        version = getattr(modulo, "__version__", "")
        if not version:
            raiz = sys.modules.get(nombre_modulo.split(".")[0])
            version = getattr(raiz, "__version__", "") if raiz else ""
        return True, version
    except Exception as e:
        return False, type(e).__name__


def revisar_ffmpeg():
    """ffmpeg no es un paquete de Python: se busca como ejecutable en el PATH."""
    ruta = shutil.which("ffmpeg")
    if not ruta:
        return False, ""
    try:
        salida = subprocess.run(
            ["ffmpeg", "-version"], capture_output=True, text=True, timeout=10
        )
        primera_linea = salida.stdout.split("\n")[0] if salida.stdout else ""
        version = primera_linea.replace("ffmpeg version", "").split()[0] if primera_linea else ""
        return True, version
    except Exception:
        return True, ""


def main():
    _preparar_consola()

    print(f"\n{AZUL}{'=' * 62}{RESET}")
    print(f"{AZUL}   AUDITORÍA DEL ENTORNO KALIX{RESET}")
    print(f"{AZUL}{'=' * 62}{RESET}")
    print(f"Python      : {sys.version.split()[0]}")
    print(f"Ejecutable  : {sys.executable}")
    print(f"Directorio  : {os.getcwd()}")

    faltantes_criticos = []
    faltantes_opcionales = []

    # --- 1. Dependencias de Python, agrupadas por fase ---
    for fase, paquetes in DEPENDENCIAS.items():
        print(f"\n{AZUL}{VINETA} {fase}{RESET}")
        for modulo, nombre_pip, obligatorio in paquetes:
            disponible, detalle = revisar_modulo(modulo)
            if disponible:
                version = f" {GRIS}v{detalle}{RESET}" if detalle else ""
                print(f"  {VERDE}{OK}{RESET} {nombre_pip:32}{version}")
            else:
                if obligatorio:
                    faltantes_criticos.append(nombre_pip)
                    print(f"  {ROJO}{FALLA}{RESET} {nombre_pip:32} {ROJO}FALTA (obligatorio){RESET}")
                else:
                    faltantes_opcionales.append(nombre_pip)
                    print(f"  {AMARILLO}{OPC}{RESET} {nombre_pip:32} {GRIS}opcional, no instalado{RESET}")

    # --- 2. Herramientas externas del sistema ---
    print(f"\n{AZUL}{VINETA} Herramientas externas del sistema{RESET}")
    ffmpeg_ok, ffmpeg_ver = revisar_ffmpeg()
    if ffmpeg_ok:
        version = f" {GRIS}v{ffmpeg_ver}{RESET}" if ffmpeg_ver else ""
        print(f"  {VERDE}{OK}{RESET} {'ffmpeg':32}{version}")
    else:
        print(f"  {ROJO}{FALLA}{RESET} {'ffmpeg':32} {ROJO}FALTA{RESET} {GRIS}-> winget install Gyan.FFmpeg{RESET}")
        faltantes_criticos.append("ffmpeg (sistema)")

    # --- 3. Claves de API en el .env ---
    print(f"\n{AZUL}{VINETA} Claves de API (.env){RESET}")
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except Exception:
        pass

    hay_algun_cerebro = False
    for clave, descripcion, _ in CLAVES_ENV:
        valor = os.getenv(clave, "")
        if valor and valor != "AQUI_PONDREMOS_TU_CLAVE":
            if clave in ("GEMINI_API_KEY", "OPENROUTER_API_KEY", "OLLAMA_URL"):
                hay_algun_cerebro = True
            # Nunca imprimimos la clave completa
            enmascarada = valor[:6] + "…" if len(valor) > 10 else "configurada"
            print(f"  {VERDE}{OK}{RESET} {clave:24} {GRIS}{enmascarada}  — {descripcion}{RESET}")
        else:
            print(f"  {AMARILLO}{OPC}{RESET} {clave:24} {GRIS}sin configurar — {descripcion}{RESET}")

    # --- 4. Archivos de configuración local ---
    print(f"\n{AZUL}{VINETA} Archivos de configuración{RESET}")
    for archivo, descripcion, _ in ARCHIVOS_CONFIG:
        if os.path.exists(archivo):
            print(f"  {VERDE}{OK}{RESET} {archivo:24} {GRIS}— {descripcion}{RESET}")
        else:
            print(f"  {AMARILLO}{OPC}{RESET} {archivo:24} {GRIS}no existe — {descripcion}{RESET}")

    # --- 5. Estado real de los cerebros de IA ---
    print(f"\n{AZUL}{VINETA} Cerebros de IA operativos{RESET}")
    try:
        from llm_router import LLMRouter
        router = LLMRouter()
        activos = router.proveedores_activos()
        if activos:
            for proveedor in activos:
                print(f"  {VERDE}{OK}{RESET} {proveedor}")
            modelos_locales = router.listar_modelos_ollama()
            if modelos_locales:
                print(f"  {GRIS}  modelos Ollama descargados: {', '.join(modelos_locales)}{RESET}")
        else:
            print(f"  {ROJO}{FALLA}{RESET} Ningún proveedor de IA disponible.")
    except Exception as e:
        print(f"  {AMARILLO}{OPC}{RESET} No pude evaluar el router: {e}")

    # --- Veredicto ---
    print(f"\n{AZUL}{'=' * 62}{RESET}")
    if faltantes_criticos:
        print(f"{ROJO}! FALTAN {len(faltantes_criticos)} DEPENDENCIAS OBLIGATORIAS{RESET}")
        print(f"{GRIS}  {', '.join(faltantes_criticos)}{RESET}")
        print(f"\n  Instálalas con:\n    {AZUL}pip install -r requirements.txt{RESET}")
    elif not hay_algun_cerebro:
        print(f"{AMARILLO}! Entorno completo, pero KALIX no tiene ningún cerebro de IA.{RESET}")
        print(f"{GRIS}  Configura al menos una clave (Gemini u OpenRouter) o levanta Ollama.{RESET}")
    else:
        print(f"{VERDE}{OK} ENTORNO COMPLETO Y FUNCIONAL — KALIX está listo para arrancar.{RESET}")

    if faltantes_opcionales:
        print(f"{GRIS}\n  Opcionales sin instalar (KALIX funciona sin ellos, con capacidades reducidas):")
        print(f"  {', '.join(faltantes_opcionales)}{RESET}")

    print(f"{AZUL}{'=' * 62}{RESET}\n")
    return 1 if faltantes_criticos else 0


if __name__ == "__main__":
    sys.exit(main())
