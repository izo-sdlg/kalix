import os
from send2trash import send2trash
from file_reader import FileReader


class FileController:
    """
    Controlador CRUD de KALIX.
    Crea, mueve, renombra y elimina archivos locales, reutilizando la
    búsqueda difusa de FileReader para localizar el archivo objetivo.
    Las eliminaciones van a la papelera de reciclaje (recuperables), nunca
    se borra nada de forma permanente.
    """

    def __init__(self):
        self.buscador = FileReader()

    def _resolver_carpeta(self, carpeta):
        home = os.path.expanduser("~")
        mapa = {
            "escritorio": os.path.join(home, "Desktop"),
            "desktop": os.path.join(home, "Desktop"),
            "documentos": os.path.join(home, "Documents"),
            "documents": os.path.join(home, "Documents"),
            "descargas": os.path.join(home, "Downloads"),
            "downloads": os.path.join(home, "Downloads"),
        }
        return mapa.get(carpeta.strip().lower(), os.path.join(home, "Documents"))

    def crear_archivo(self, nombre_archivo, contenido="", carpeta="documentos"):
        """Crea un archivo de texto nuevo en la carpeta indicada (Documentos por defecto)."""
        nombre_archivo = nombre_archivo.strip()
        if not nombre_archivo:
            return "No entendí qué nombre darle al archivo."
        if not os.path.splitext(nombre_archivo)[1]:
            nombre_archivo += ".txt"

        carpeta_destino = self._resolver_carpeta(carpeta)
        try:
            os.makedirs(carpeta_destino, exist_ok=True)
            ruta = os.path.join(carpeta_destino, nombre_archivo)
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(contenido)
            return f"Archivo '{nombre_archivo}' creado en {carpeta}."
        except Exception as e:
            return f"Error al crear el archivo: {e}"

    def eliminar_archivo(self, query):
        """Busca el archivo por coincidencia difusa y lo manda a la papelera de reciclaje."""
        ruta = self.buscador.find_file(query)
        if not ruta:
            return f"No encontré ningún archivo que coincida con '{query}'."
        try:
            send2trash(ruta)
            return f"Archivo '{os.path.basename(ruta)}' enviado a la papelera de reciclaje."
        except Exception as e:
            return f"Error al eliminar el archivo: {e}"

    def renombrar_archivo(self, query, nuevo_nombre):
        """Busca el archivo por coincidencia difusa y lo renombra, conservando la extensión."""
        ruta = self.buscador.find_file(query)
        if not ruta:
            return f"No encontré ningún archivo que coincida con '{query}'."
        try:
            carpeta = os.path.dirname(ruta)
            ext_original = os.path.splitext(ruta)[1]
            nuevo_nombre = nuevo_nombre.strip()
            if not os.path.splitext(nuevo_nombre)[1]:
                nuevo_nombre += ext_original
            nueva_ruta = os.path.join(carpeta, nuevo_nombre)
            os.rename(ruta, nueva_ruta)
            return f"Archivo renombrado a '{nuevo_nombre}'."
        except Exception as e:
            return f"Error al renombrar el archivo: {e}"

    def mover_archivo(self, query, carpeta_destino):
        """Busca el archivo por coincidencia difusa y lo mueve a otra carpeta conocida."""
        ruta = self.buscador.find_file(query)
        if not ruta:
            return f"No encontré ningún archivo que coincida con '{query}'."
        try:
            destino_dir = self._resolver_carpeta(carpeta_destino)
            os.makedirs(destino_dir, exist_ok=True)
            nueva_ruta = os.path.join(destino_dir, os.path.basename(ruta))
            os.replace(ruta, nueva_ruta)
            return f"Archivo movido a {carpeta_destino}."
        except Exception as e:
            return f"Error al mover el archivo: {e}"
