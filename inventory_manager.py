import sqlite3
from datetime import datetime
from kalix_paths import data_path


class InventoryManager:
    """
    Gestor de Inventario de KALIX.
    Administra un inventario local (objetos físicos, insumos, etc.) persistido
    en la misma base de datos lógica que usan Macros y Scheduler.
    """

    def __init__(self, db_path=None):
        self.db_path = db_path if db_path is not None else data_path("kalix_logic.db")
        self._crear_tabla()

    def _get_connection(self):
        return sqlite3.connect(self.db_path)

    def _crear_tabla(self):
        conexion = self._get_connection()
        cursor = conexion.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS inventario (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT UNIQUE NOT NULL,
                cantidad INTEGER NOT NULL DEFAULT 0,
                categoria TEXT DEFAULT '',
                ubicacion TEXT DEFAULT '',
                fecha_actualizacion TEXT NOT NULL
            )
        ''')
        conexion.commit()
        conexion.close()

    def agregar_item(self, nombre, cantidad=1, categoria="", ubicacion=""):
        """Suma cantidad a un ítem existente, o lo crea si no existe todavía."""
        nombre = nombre.strip().lower()
        fecha_actual = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conexion = self._get_connection()
        cursor = conexion.cursor()
        cursor.execute("SELECT cantidad FROM inventario WHERE nombre = ?", (nombre,))
        existente = cursor.fetchone()

        if existente:
            nueva_cantidad = existente[0] + cantidad
            cursor.execute(
                "UPDATE inventario SET cantidad = ?, fecha_actualizacion = ? WHERE nombre = ?",
                (nueva_cantidad, fecha_actual, nombre)
            )
        else:
            nueva_cantidad = cantidad
            cursor.execute('''
                INSERT INTO inventario (nombre, cantidad, categoria, ubicacion, fecha_actualizacion)
                VALUES (?, ?, ?, ?, ?)
            ''', (nombre, cantidad, categoria, ubicacion, fecha_actual))

        conexion.commit()
        conexion.close()
        return nueva_cantidad

    def quitar_item(self, nombre, cantidad=1):
        """Resta cantidad a un ítem. Si llega a 0 o menos, lo elimina del inventario."""
        nombre = nombre.strip().lower()
        conexion = self._get_connection()
        cursor = conexion.cursor()
        cursor.execute("SELECT cantidad FROM inventario WHERE nombre = ?", (nombre,))
        existente = cursor.fetchone()

        if not existente:
            conexion.close()
            return None

        nueva_cantidad = existente[0] - cantidad
        if nueva_cantidad <= 0:
            cursor.execute("DELETE FROM inventario WHERE nombre = ?", (nombre,))
            nueva_cantidad = 0
        else:
            fecha_actual = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            cursor.execute(
                "UPDATE inventario SET cantidad = ?, fecha_actualizacion = ? WHERE nombre = ?",
                (nueva_cantidad, fecha_actual, nombre)
            )
        conexion.commit()
        conexion.close()
        return nueva_cantidad

    def actualizar_cantidad(self, nombre, cantidad):
        """Fija la cantidad exacta de un ítem (no suma ni resta)."""
        nombre = nombre.strip().lower()
        fecha_actual = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conexion = self._get_connection()
        cursor = conexion.cursor()
        cursor.execute("SELECT id FROM inventario WHERE nombre = ?", (nombre,))
        existente = cursor.fetchone()

        if existente:
            cursor.execute(
                "UPDATE inventario SET cantidad = ?, fecha_actualizacion = ? WHERE nombre = ?",
                (cantidad, fecha_actual, nombre)
            )
        else:
            cursor.execute('''
                INSERT INTO inventario (nombre, cantidad, categoria, ubicacion, fecha_actualizacion)
                VALUES (?, ?, '', '', ?)
            ''', (nombre, cantidad, fecha_actual))

        conexion.commit()
        conexion.close()
        return cantidad

    def eliminar_item(self, nombre):
        """Elimina un ítem del inventario por completo, sin importar la cantidad."""
        nombre = nombre.strip().lower()
        conexion = self._get_connection()
        cursor = conexion.cursor()
        cursor.execute("DELETE FROM inventario WHERE nombre = ?", (nombre,))
        filas = cursor.rowcount
        conexion.commit()
        conexion.close()
        return filas > 0

    def buscar_item(self, nombre):
        """Búsqueda parcial (LIKE) por nombre. Devuelve la lista de coincidencias."""
        nombre = nombre.strip().lower()
        conexion = self._get_connection()
        cursor = conexion.cursor()
        cursor.execute(
            "SELECT nombre, cantidad, categoria, ubicacion FROM inventario WHERE nombre LIKE ?",
            (f"%{nombre}%",)
        )
        resultados = cursor.fetchall()
        conexion.close()
        return resultados

    def listar_inventario(self):
        """Devuelve el inventario completo, ordenado alfabéticamente."""
        conexion = self._get_connection()
        cursor = conexion.cursor()
        cursor.execute("SELECT nombre, cantidad, categoria, ubicacion FROM inventario ORDER BY nombre ASC")
        resultados = cursor.fetchall()
        conexion.close()
        return resultados
