import os
import requests
from dotenv import load_dotenv

import kalix_console  # noqa: F401  (blinda los print() con emoji en consolas cp1252)

# Cargar tu API Key desde el archivo .env
load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")

print("\n=========================================")
print("   ESCANEO DE MODELOS DE GOOGLE")
print("=========================================")
print("Consultando a los servidores...\n")

url = f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}"
res = requests.get(url)

if res.status_code == 200:
    print("¡Conexión exitosa! Tienes acceso gratuito a estos modelos:\n")
    for m in res.json().get("models", []):
        # Filtramos solo los que sirven para generar texto (generateContent)
        if "generateContent" in m.get("supportedGenerationMethods", []):
            # Limpiamos el texto para que solo te muestre el nombre exacto
            nombre_exacto = m.get('name', '').replace('models/', '')
            print(f"👉 {nombre_exacto}")
else:
    print(f"Error al consultar: {res.status_code}")
    
print("\n=========================================\n")