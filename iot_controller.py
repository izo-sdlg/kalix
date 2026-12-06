import os
import json
import requests
import threading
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
            with open(self.config_file, "w", encoding="utf-8") as f:
                json.dump(default_devices, f, indent=4)
            return default_devices
        try:
            with open(self.config_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def reload_devices(self):
        """Actualiza la memoria de KALIX cuando el usuario cambia algo en Settings."""
        self.devices = self._load_devices()

    def _send_trigger(self, event_name):
        url = self.base_url.format(event=event_name)
        try:
            response = requests.get(url, timeout=5)
            if response.status_code == 200:
                print(f"[KALIX IoT] ✅ Pulso físico enviado: '{event_name}'.")
            else:
                print(f"[KALIX IoT] ⚠️ Sin respuesta del hardware. Código: {response.status_code}")
        except Exception as e:
            print(f"[ERROR IoT]: Red física inalcanzable -> {str(e)}")

    def control_device(self, device_name, action):
        device = self.devices.get(device_name)
        if not device:
            return f"El dispositivo '{device_name}' no está configurado en tu red."

        # FIX #18: antes, sin clave configurada, el hilo se lanzaba igual y el request
        # fallaba en silencio (solo se veía un print en consola), mientras el usuario
        # recibía un "Encendiendo X." como si hubiera funcionado. Ahora avisamos antes
        # de intentar nada.
        if not self.webhook_key or self.webhook_key == "CLAVE_NO_CONFIGURADA":
            return "No puedo controlar tus dispositivos todavía: falta configurar tu clave de IFTTT en Ajustes."

        event = device.get(action)
        if not event:
            return f"El dispositivo '{device_name}' no tiene configurada la acción '{action}'."

        threading.Thread(target=self._send_trigger, args=(event,), daemon=True).start()
        accion_str = "Encendiendo" if action == "on" else "Apagando"
        return f"{accion_str} {device_name}."

    def activate_scene(self, scene_name):
        if scene_name in ["cine", "película"]:
            resultado = self.control_device("luces", "off")
            if resultado.startswith("Encendiendo") or resultado.startswith("Apagando"):
                return "Modo cine activado. Oscureciendo el entorno."
            return resultado
        elif scene_name in ["buenos días", "despertar"]:
            resultado = self.control_device("luces", "on")
            if resultado.startswith("Encendiendo") or resultado.startswith("Apagando"):
                return "Buenos días. Iniciando rutina de despertar."
            return resultado
        return "No tengo una configuración de hardware para esa escena."
