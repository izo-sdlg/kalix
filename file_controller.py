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
        candidatos_mapa = {
            "escritorio": [
                os.path.join(home, "OneDrive", "Desktop"),
                os.path.join(home, "OneDrive", "Escritorio"),
                os.path.join(home, "Desktop"),
                os.path.join(home, "Escritorio"),
            ],
            "desktop": [
                os.path.join(home, "OneDrive", "Desktop"),
                os.path.join(home, "Desktop"),
            ],
            "documentos": [
                os.path.join(home, "OneDrive", "Documents"),
                os.path.join(home, "OneDrive", "Documentos"),
                os.path.join(home, "Documents"),
                os.path.join(home, "Documentos"),
            ],
            "documents": [
                os.path.join(home, "OneDrive", "Documents"),
                os.path.join(home, "Documents"),
            ],
            "descargas": [
                os.path.join(home, "Downloads"),
                os.path.join(home, "Descargas"),
            ],
            "downloads": [
                os.path.join(home, "Downloads"),
            ],
        }
        texto = str(carpeta or "").strip().strip('"')
        candidatos = candidatos_mapa.get(texto.lower())
        if candidatos:
            for ruta in candidatos:
                if os.path.isdir(ruta):
                    return ruta
            return candidatos[-1]
        ruta = os.path.expanduser(texto)
        return ruta if os.path.isabs(ruta) else None

    @staticmethod
    def _mismo_archivo(origen, destino):
        return (os.path.normcase(os.path.realpath(origen))
                == os.path.normcase(os.path.realpath(destino)))

    @staticmethod
    def _destino_ocupado(ruta):
        return (f"Ya existe '{os.path.basename(ruta)}' en la carpeta de destino. "
                "No sobrescribí nada; usa un nombre distinto.")

    @staticmethod
    def _es_nombre_simple(nombre):
        """Solo nombres de archivo simples: sin rutas, separadores, unidades ni '..'."""
        if not nombre or nombre in (".", ".."):
            return False
        if os.path.isabs(nombre) or os.path.splitdrive(nombre)[0]:
            return False
        if "/" in nombre or "\\" in nombre or "\x00" in nombre:
            return False
        return os.path.basename(nombre) == nombre

    @staticmethod
    def _dentro_de(carpeta, ruta):
        raiz = os.path.realpath(carpeta)
        destino = os.path.realpath(ruta)
        try:
            return (os.path.normcase(os.path.commonpath([raiz, destino]))
                    == os.path.normcase(raiz) and destino != raiz)
        except ValueError:
            return False

    def crear_archivo(self, nombre_archivo, contenido="", carpeta="documentos"):
        """Crea un archivo de texto nuevo en la carpeta indicada (Documentos por defecto)."""
        self.ultima_ruta_creada = None
        nombre_archivo = str(nombre_archivo or "").strip()
        if not nombre_archivo:
            return "No entendí qué nombre darle al archivo."
        if not self._es_nombre_simple(nombre_archivo):
            return "El nombre del archivo no es válido; usa solo el nombre sin rutas ni subcarpetas."
        if not os.path.splitext(nombre_archivo)[1]:
            nombre_archivo += ".txt"

        carpeta_destino = self._resolver_carpeta(carpeta)
        if not carpeta_destino:
            return f"No reconocí la carpeta '{carpeta}'. Usa escritorio, documentos, descargas o una ruta absoluta."
        try:
            ruta = os.path.join(carpeta_destino, nombre_archivo)
            if not self._dentro_de(carpeta_destino, ruta):
                return "El nombre del archivo no puede salir de la carpeta de destino."
            if os.path.lexists(ruta):
                return self._destino_ocupado(ruta)
            os.makedirs(carpeta_destino, exist_ok=True)
            try:
                # La exclusividad también cubre un archivo creado entre la
                # comprobación anterior y la apertura, sin truncarlo.
                with open(ruta, "x", encoding="utf-8") as f:
                    f.write(contenido)
            except FileExistsError:
                return self._destino_ocupado(ruta)
            self.ultima_ruta_creada = os.path.abspath(ruta)
            return f"Archivo '{nombre_archivo}' creado en {carpeta}."
        except Exception as e:
            return f"Error al crear el archivo: {e}"

    def eliminar_archivo(self, query):
        """Busca el archivo por coincidencia difusa y lo manda a la papelera de reciclaje."""
        ruta = self.buscador.find_file(query)
        if not ruta:
            return (getattr(self.buscador, "ultimo_error", "")
                    or f"No encontré ningún archivo que coincida con '{query}'.")
        try:
            send2trash(ruta)
            return f"Archivo '{os.path.basename(ruta)}' enviado a la papelera de reciclaje."
        except Exception as e:
            return f"Error al eliminar el archivo: {e}"

    def renombrar_archivo(self, query, nuevo_nombre):
        """Busca el archivo por coincidencia difusa y lo renombra, conservando la extensión."""
        ruta = self.buscador.find_file(query)
        if not ruta:
            return (getattr(self.buscador, "ultimo_error", "")
                    or f"No encontré ningún archivo que coincida con '{query}'.")
        try:
            carpeta = os.path.dirname(ruta)
            ext_original = os.path.splitext(ruta)[1]
            nuevo_nombre = str(nuevo_nombre or "").strip()
            if not nuevo_nombre:
                return "No entendí qué nuevo nombre darle al archivo."
            if not self._es_nombre_simple(nuevo_nombre):
                return "El nuevo nombre no es válido; usa solo el nombre sin rutas ni subcarpetas."
            if not os.path.splitext(nuevo_nombre)[1]:
                nuevo_nombre += ext_original
            nueva_ruta = os.path.join(carpeta, nuevo_nombre)
            if not self._dentro_de(carpeta, nueva_ruta):
                return "El nuevo nombre no puede salir de la carpeta original."
            if self._mismo_archivo(ruta, nueva_ruta):
                return "Origen y destino apuntan al mismo archivo; no hice cambios."
            if os.path.lexists(nueva_ruta):
                return self._destino_ocupado(nueva_ruta)
            try:
                # En Windows rename rechaza un destino ocupado de forma
                # atómica, aunque aparezca después de comprobarlo.
                os.rename(ruta, nueva_ruta)
            except FileExistsError:
                return self._destino_ocupado(nueva_ruta)
            return f"Archivo renombrado a '{nuevo_nombre}'."
        except Exception as e:
            return f"Error al renombrar el archivo: {e}"

    def mover_archivo(self, query, carpeta_destino):
        """Busca el archivo por coincidencia difusa y lo mueve a otra carpeta conocida."""
        ruta = self.buscador.find_file(query)
        if not ruta:
            return (getattr(self.buscador, "ultimo_error", "")
                    or f"No encontré ningún archivo que coincida con '{query}'.")
        try:
            destino_dir = self._resolver_carpeta(carpeta_destino)
            if not destino_dir:
                return f"No reconocí la carpeta '{carpeta_destino}'. Usa escritorio, documentos, descargas o una ruta absoluta."
            nueva_ruta = os.path.join(destino_dir, os.path.basename(ruta))
            if self._mismo_archivo(ruta, nueva_ruta):
                return "Origen y destino apuntan al mismo archivo; no hice cambios."
            if os.path.lexists(nueva_ruta):
                return self._destino_ocupado(nueva_ruta)
            os.makedirs(destino_dir, exist_ok=True)
            try:
                os.rename(ruta, nueva_ruta)
            except FileExistsError:
                return self._destino_ocupado(nueva_ruta)
            except OSError as exc:
                import errno
                if exc.errno != errno.EXDEV and getattr(exc, "winerror", None) != 17:
                    raise
                if os.path.lexists(nueva_ruta):
                    return self._destino_ocupado(nueva_ruta)
                import shutil
                shutil.move(ruta, nueva_ruta)
            return f"Archivo movido a {carpeta_destino}."
        except Exception as e:
            return f"Error al mover el archivo: {e}"
