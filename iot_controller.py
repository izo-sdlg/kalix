import os
import json
import requests
import threading
from urllib.parse import quote
from kalix_paths import data_path

import kalix_console  # noqa: F401  (blinda los print() con emoji en consolas cp1252)

class IoTController:
    """
    Controlador Universal de Hardware Físico y Smart Home (IoT).
    Lee la configuración y las claves desde archivos JSON para persistencia.
    """
    def __init__(self):
        self.config_file = data_path("iot_devices.json")
        self.secrets_file = data_path("iot_secrets.json")
        
        # Carga la clave IFTTT dinámicamente
        self.webhook_key = self._load_webhook_key()
        self.base_url = "https://maker.ifttt.com/trigger/{event}/with/key/" + self.webhook_key
        
        self.devices = self._load_devices()

    def _load_webhook_key(self):
        """Busca y carga la clave de IFTTT guardada por el usuario."""
        if os.path.exists(self.secrets_file):
            try:
                with open(self.secrets_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    return data.get("ifttt_key", "")
            except Exception:
                pass
        return "CLAVE_NO_CONFIGURADA"

    def _load_devices(self):
        """Carga la lista de dispositivos desde el archivo JSON."""
        if not os.path.exists(self.config_file):
            default_devices = {
                "luces": {"on": "luces_encender", "off": "luces_apagar"}
            }
            carpeta = os.path.dirname(self.config_file)
            if carpeta:
                os.makedirs(carpeta, exist_ok=True)
            with open(self.config_file, "w", encoding="utf-8") as f:
                json.dump(default_devices, f, indent=4)
            return default_devices
        try:
            with open(self.config_file, "r", encoding="utf-8") as f:
                datos = json.load(f)
                return datos if isinstance(datos, dict) else {}
        except Exception:
            return {}

    def reload_devices(self):
        """Actualiza dispositivos y clave IFTTT cuando el usuario cambia Ajustes."""
        self.webhook_key = self._load_webhook_key()
        self.base_url = "https://maker.ifttt.com/trigger/{event}/with/key/" + self.webhook_key
        self.devices = self._load_devices()

    def _send_trigger(self, event_name):
        evento_cod = quote(str(event_name), safe="")
        clave_cod = quote(str(self.webhook_key), safe="")
        url = f"https://maker.ifttt.com/trigger/{evento_cod}/with/key/{clave_cod}"
        try:
            response = requests.get(url, timeout=5)
            if response.status_code == 200:
                print(f"[KALIX IoT] ✅ Pulso físico enviado: '{event_name}'.")
            else:
                print(f"[KALIX IoT] ⚠️ Sin respuesta del hardware. Código: {response.status_code}")
        except Exception as e:
            print(f"[ERROR IoT]: Red física inalcanzable -> {str(e)}")

    def control_device(self, device_name, action):
        nombre = str(device_name or "").strip()
        accion = str(action or "").strip().lower()
        device = self.devices.get(nombre) or self.devices.get(nombre.lower())
        if not isinstance(device, dict):
            return f"El dispositivo '{device_name}' no está configurado en tu red."

        if not self.webhook_key or self.webhook_key == "CLAVE_NO_CONFIGURADA":
            return "No puedo controlar tus dispositivos todavía: falta configurar tu clave de IFTTT en Ajustes."

        event = device.get(accion)
        if not event:
            return f"El dispositivo '{device_name}' no tiene configurada la acción '{action}'."

        threading.Thread(target=self._send_trigger, args=(event,), daemon=True).start()
        accion_str = "Encendiendo" if accion == "on" else "Apagando"
        return f"{accion_str} {nombre}."

    def activate_scene(self, scene_name):
        escena = str(scene_name or "").strip().lower()
        if escena in ["cine", "película", "pelicula"]:
            resultado = self.control_device("luces", "off")
            if resultado.startswith("Encendiendo") or resultado.startswith("Apagando"):
                return "Modo cine activado. Oscureciendo el entorno."
            return resultado
        elif escena in ["buenos días", "buenos dias", "despertar"]:
            resultado = self.control_device("luces", "on")
            if resultado.startswith("Encendiendo") or resultado.startswith("Apagando"):
                return "Buenos días. Iniciando rutina de despertar."
            return resultado
        return "No tengo una configuración de hardware para esa escena."
