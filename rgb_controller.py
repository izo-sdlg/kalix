import os
from dotenv import load_dotenv
from kalix_paths import data_path

load_dotenv(data_path('.env'))


class RGBController:
    """
    Control Estético RGB de KALIX.
    Puente hacia el servidor local de OpenRGB (hub universal, soporta la
    mayoría de marcas: motherboard, RAM, periféricos, etc).
    Requiere que la app OpenRGB esté abierta con el servidor SDK activo
    (Settings -> SDK Server -> Start Server, puerto por defecto 6742).
    """

    COLORES = {
        "rojo": (255, 0, 0),
        "verde": (0, 255, 0),
        "azul": (0, 0, 255),
        "blanco": (255, 255, 255),
        "amarillo": (255, 255, 0),
        "morado": (128, 0, 255),
        "purpura": (128, 0, 255),
        "cian": (0, 255, 255),
        "naranja": (255, 128, 0),
        "rosa": (255, 0, 128),
        "celeste": (0, 191, 255),
        "verde lima": (128, 255, 0),
    }

    def __init__(self, host=None, port=None):
        self.host = host or os.getenv("OPENRGB_HOST", "127.0.0.1")
        self.port = int(port or os.getenv("OPENRGB_PORT", 6742))

    def _conectar(self):
        """Conexión perezosa: solo se conecta cuando hace falta, para no
        tumbar el arranque de KALIX si OpenRGB no está corriendo."""
        from openrgb import OpenRGBClient
        return OpenRGBClient(address=self.host, port=self.port, name="KALIX")

    def _resolver_color(self, nombre_color):
        clave = nombre_color.strip().lower()
        for a, b in zip("áéíóú", "aeiou"):
            clave = clave.replace(a, b)
        return self.COLORES.get(clave)

    def listar_dispositivos(self):
        """Devuelve los nombres de los dispositivos RGB detectados."""
        try:
            cliente = self._conectar()
            nombres = [dispositivo.name for dispositivo in cliente.devices]
            cliente.disconnect()
            if not nombres:
                return "OpenRGB está conectado, pero no detecta ningún dispositivo RGB."
            return "Dispositivos RGB detectados: " + ", ".join(nombres) + "."
        except Exception as e:
            return f"No pude conectar con OpenRGB: {e}. Verifica que la app esté abierta con el servidor SDK activo."

    def set_color(self, nombre_color):
        """Aplica un color estático a todos los dispositivos RGB."""
        rgb = self._resolver_color(nombre_color)
        if rgb is None:
            colores_disponibles = ", ".join(sorted(set(self.COLORES.keys())))
            return f"No conozco el color '{nombre_color}'. Colores disponibles: {colores_disponibles}."
        return self._aplicar_color(rgb, f"Iluminación RGB ajustada a color {nombre_color}.")

    def apagar(self):
        """Apaga (color negro) todos los dispositivos RGB."""
        return self._aplicar_color((0, 0, 0), "Iluminación RGB apagada.")

    def _aplicar_color(self, rgb, mensaje_exito):
        cliente = None
        try:
            from openrgb.utils import RGBColor, ModeColors
            cliente = self._conectar()
            if not cliente.devices:
                return "OpenRGB está conectado, pero no detecta ningún dispositivo RGB."
            color = RGBColor(*rgb)
            errores = []
            ajustados = 0
            for dispositivo in cliente.devices:
                try:
                    modos = [m for m in dispositivo.modes
                             if m.color_mode in (ModeColors.PER_LED, ModeColors.MODE_SPECIFIC)]
                    if not modos:
                        raise ValueError("no tiene un modo que permita fijar colores")
                    preferencia = {"direct": 0, "static": 1, "solid": 2, "custom": 3}
                    modo = min(modos, key=lambda m: preferencia.get(m.name.lower(), 4))
                    dispositivo.set_mode(modo.name)
                    # OpenRGB actualiza el dispositivo al cambiar el modo. Su
                    # set_color no hace nada si el modo activo es NONE/RANDOM.
                    activo = dispositivo.modes[dispositivo.active_mode]
                    if activo.color_mode not in (ModeColors.PER_LED, ModeColors.MODE_SPECIFIC):
                        raise ValueError("el modo activo no admite el color solicitado")
                    dispositivo.set_color(color)
                    ajustados += 1
                except Exception as e:
                    errores.append(f"{dispositivo.name}: {e}")
            if errores:
                return (f"Ajusté {ajustados} dispositivo(s) RGB. No pude ajustar: "
                        + "; ".join(errores) + ".")
            return mensaje_exito
        except Exception as e:
            return f"No pude conectar con OpenRGB: {e}. Verifica que la app esté abierta con el servidor SDK activo."
        finally:
            if cliente is not None:
                try:
                    cliente.disconnect()
                except Exception:
                    pass

    def encender(self, nombre_color=None):
        """Enciende la iluminación RGB (blanco por defecto, o el color pedido)."""
        return self.set_color(nombre_color or "blanco")
