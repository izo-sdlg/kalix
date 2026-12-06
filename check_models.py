import os
import requests
from dotenv import load_dotenv
from kalix_paths import data_path

import kalix_console  # noqa: F401  (blinda los print() con emoji en consolas cp1252)

TIMEOUT_CONSULTA = 10


def main():
    """Consulta los modelos con una espera limitada y diagnóstico de fallos."""
    load_dotenv(data_path(".env"))
    api_key = os.getenv("GEMINI_API_KEY")

    print("\n=========================================")
    print("   ESCANEO DE MODELOS DE GOOGLE")
    print("=========================================")
    if not api_key:
        print("No encontré GEMINI_API_KEY. Configúrala antes de consultar los modelos.")
        return 1

    print("Consultando a los servidores...\n")
    url = "https://generativelanguage.googleapis.com/v1beta/models"
    estado = 0
    try:
        res = requests.get(url, params={"key": api_key}, timeout=TIMEOUT_CONSULTA)
        if res.status_code == 200:
            modelos = res.json().get("models", [])
            print("¡Conexión exitosa! Tienes acceso gratuito a estos modelos:\n")
            for modelo in modelos:
                if "generateContent" in modelo.get("supportedGenerationMethods", []):
                    nombre_exacto = modelo.get("name", "").replace("models/", "")
                    print(f"👉 {nombre_exacto}")
        else:
            print(f"Error al consultar: {res.status_code}")
            estado = 1
    except requests.exceptions.Timeout:
        print("La consulta tardó demasiado. Revisa tu conexión e inténtalo otra vez.")
        estado = 1
    except requests.exceptions.RequestException:
        # El texto de la excepción puede incluir la URL con la clave API.
        print("No pude consultar los modelos. Revisa tu conexión e inténtalo otra vez.")
        estado = 1
    except ValueError:
        print("El servidor devolvió una respuesta que no pude interpretar.")
        estado = 1

    print("\n=========================================\n")
    return estado


if __name__ == "__main__":
    raise SystemExit(main())
