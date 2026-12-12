from contextlib import closing
import sqlite3
import json
from datetime import datetime

import kalix_console  # noqa: F401  (blinda los print() con emoji en consolas cp1252)
from kalix_paths import data_path

class KalixDatabase:
    """
    Memoria Estructurada Lógica de KALIX.
    Maneja persistencia estricta para Macros, Scheduler (Tareas Programadas) y Logs.
    """
    def __init__(self, db_path=None):
        self.db_path = db_path if db_path is not None else data_path("kalix_logic.db")
        # Al instanciar, nos aseguramos de que las tablas existan
        self._crear_tablas()

    def _get_connection(self):
        """Devuelve una conexión segura a la base de datos."""
        return sqlite3.connect(self.db_path, timeout=10)

    def _crear_tablas(self):
        """Crea las tablas maestras si no existen, y repara tablas viejas
        que les falten columnas (migración ligera, sin perder datos)."""
        with closing(self._get_connection()) as conexion, conexion:
            cursor = conexion.cursor()

            # 1. Tabla de Macros (Grabación de teclado y mouse)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS macros (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    nombre TEXT UNIQUE NOT NULL,
                    secuencia TEXT NOT NULL, -- Se guarda la lista de teclas/clics como JSON
                    fecha_creacion TEXT NOT NULL
                )
            ''')

            # 2. Tabla de Tareas Programadas (Scheduler)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS tareas (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    descripcion TEXT NOT NULL,
                    comando TEXT NOT NULL,
                    hora_ejecucion TEXT NOT NULL,
                    estado TEXT DEFAULT 'pendiente', -- 'pendiente' o 'completada'
                    fecha_creacion TEXT NOT NULL,
                    repeticion TEXT DEFAULT 'una_vez',   -- una_vez | diaria | laborables | semanal
                    dia_semana INTEGER DEFAULT -1,       -- 0=lunes .. 6=domingo (solo si es semanal)
                    ultima_ejecucion TEXT DEFAULT ''     -- 'YYYY-MM-DD' del último disparo
                )
            ''')

            # 3. Tabla de Eventos (Logs y Auditoría)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS eventos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tipo TEXT NOT NULL,
                    mensaje TEXT NOT NULL,
                    fecha_hora TEXT NOT NULL
                )
            ''')

            # --- AUTO-MIGRACIÓN: repara tablas creadas con un esquema antiguo ---
            # CREATE TABLE IF NOT EXISTS no modifica tablas que ya existen, así que
            # si el archivo .db viene de una versión anterior de KALIX con menos
            # columnas, lo detectamos aquí y lo actualizamos sin borrar nada.
            self._migrar_columnas_faltantes(cursor, "tareas", {
                "estado": "TEXT DEFAULT 'pendiente'",
                "fecha_creacion": "TEXT DEFAULT ''",
                "repeticion": "TEXT DEFAULT 'una_vez'",
                "dia_semana": "INTEGER DEFAULT -1",
                "ultima_ejecucion": "TEXT DEFAULT ''",
            })
            self._migrar_columnas_faltantes(cursor, "macros", {
                "fecha_creacion": "TEXT DEFAULT ''"
            })

    def _migrar_columnas_faltantes(self, cursor, tabla, columnas_esperadas):
        """
        Compara el esquema real de 'tabla' contra las columnas que el código
        actual espera. Si falta alguna (porque la tabla es de una versión
        anterior de KALIX), la agrega con ALTER TABLE sin tocar las filas
        que ya existen.
        """
        cursor.execute(f"PRAGMA table_info({tabla})")
        columnas_actuales = {fila[1] for fila in cursor.fetchall()}  # fila[1] = nombre de columna

        for columna, definicion_sql in columnas_esperadas.items():
            if columna not in columnas_actuales:
                print(f"[KALIX DATABASE] 🔧 Migrando esquema: agregando columna '{columna}' a la tabla '{tabla}'...")
                cursor.execute(f"ALTER TABLE {tabla} ADD COLUMN {columna} {definicion_sql}")

    # Módulo de macros
    def guardar_macro(self, nombre, secuencia_eventos):
        """Guarda o sobrescribe una macro en formato JSON."""
        secuencia_json = json.dumps(secuencia_eventos)
        fecha_actual = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        with closing(self._get_connection()) as conexion, conexion:
            cursor = conexion.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO macros (nombre, secuencia, fecha_creacion)
                VALUES (?, ?, ?)
            ''', (nombre, secuencia_json, fecha_actual))

        print(f"[KALIX DATABASE] 💾 Macro '{nombre}' guardada/actualizada con éxito.")

    def cargar_macro(self, nombre):
        """Recupera la secuencia de una macro por su nombre."""
        with closing(self._get_connection()) as conexion:
            cursor = conexion.cursor()
            cursor.execute("SELECT secuencia FROM macros WHERE nombre = ?", (nombre,))
            return cursor.fetchone()

    def obtener_todas_macros(self):
        """Devuelve una lista con los nombres de todas las macros guardadas."""
        with closing(self._get_connection()) as conexion:
            cursor = conexion.cursor()
            cursor.execute("SELECT nombre FROM macros")
            resultados = cursor.fetchall()
        return [r[0] for r in resultados]

    # Módulo de Scheduler (tareas programadas)
    def agregar_tarea(self, descripcion, comando, hora_ejecucion, repeticion="una_vez", dia_semana=-1):
        """
        Programa un evento en el tiempo.

        repeticion: 'una_vez'    - se ejecuta y se archiva
                    'diaria'     - todos los días a esa hora
                    'laborables' - de lunes a viernes
                    'semanal'    - solo el día indicado en dia_semana (0=lunes);
                                   si falta, usa el día de creación
        """
        ahora = datetime.now()
        if repeticion == "semanal" and (dia_semana is None or dia_semana < 0):
            dia_semana = ahora.weekday()

        fecha_actual = ahora.strftime("%Y-%m-%d %H:%M:%S")

        with closing(self._get_connection()) as conexion, conexion:
            cursor = conexion.cursor()
            cursor.execute('''
                INSERT INTO tareas
                    (descripcion, comando, hora_ejecucion, estado, fecha_creacion, repeticion, dia_semana, ultima_ejecucion)
                VALUES (?, ?, ?, 'pendiente', ?, ?, ?, '')
            ''', (descripcion, comando, hora_ejecucion, fecha_actual, repeticion, dia_semana))
            nuevo_id = cursor.lastrowid

        print(f"[KALIX DATABASE] ⏰ Tarea programada ({repeticion}): '{descripcion}' a las {hora_ejecucion}.")
        return nuevo_id

    def obtener_tareas_pendientes(self):
        """
        Devuelve las tareas activas como tuplas de 4 elementos:
        (id, comando, descripcion, hora_ejecucion).

        Se mantiene con exactamente 4 columnas a propósito: hay código que
        desempaqueta el resultado directamente. Para los campos de recurrencia
        usa obtener_tareas_programadas().
        """
        with closing(self._get_connection()) as conexion:
            cursor = conexion.cursor()
            cursor.execute("SELECT id, comando, descripcion, hora_ejecucion FROM tareas WHERE estado = 'pendiente'")
            return cursor.fetchall()

    def obtener_tareas_programadas(self):
        """
        Igual que obtener_tareas_pendientes() pero devuelve diccionarios con
        toda la información de recurrencia. Lo usa el Scheduler.
        """
        with closing(self._get_connection()) as conexion:
            cursor = conexion.cursor()
            cursor.execute('''
                SELECT id, comando, descripcion, hora_ejecucion, repeticion, dia_semana,
                       ultima_ejecucion, fecha_creacion
                FROM tareas WHERE estado = 'pendiente'
            ''')
            filas = cursor.fetchall()

        return [
            {
                "id": fila[0],
                "comando": fila[1],
                "descripcion": fila[2],
                "hora": (fila[3] or "").strip(),
                "repeticion": fila[4] or "una_vez",
                "dia_semana": fila[5] if fila[5] is not None else -1,
                "ultima_ejecucion": fila[6] or "",
                "fecha_creacion": fila[7] or "",
            }
            for fila in filas
        ]

    def registrar_ejecucion(self, tarea_id, fecha):
        """
        Deja constancia de que la tarea ya corrió hoy.

        Es lo que evita que una tarea recurrente se dispare una y otra vez:
        el Scheduler revisa la agenda cada 5 segundos, así que sin esta marca
        una tarea de las 8:00 se ejecutaría 12 veces durante ese minuto.
        """
        with closing(self._get_connection()) as conexion, conexion:
            cursor = conexion.cursor()
            cursor.execute("UPDATE tareas SET ultima_ejecucion = ? WHERE id = ?", (fecha, tarea_id))

    def marcar_tarea_completada(self, tarea_id):
        """Cambia el estado de una tarea para que no se vuelva a ejecutar."""
        with closing(self._get_connection()) as conexion, conexion:
            cursor = conexion.cursor()
            cursor.execute("UPDATE tareas SET estado = 'completada' WHERE id = ?", (tarea_id,))

    def eliminar_tarea(self, tarea_id):
        """Elimina un evento del tiempo por su ID."""
        with closing(self._get_connection()) as conexion, conexion:
            cursor = conexion.cursor()
            cursor.execute("DELETE FROM tareas WHERE id = ?", (tarea_id,))
            filas = cursor.rowcount
        return filas > 0

    # ==========================================================
    # 📜 MÓDULO DE LOGS (Auditoría)
    # ==========================================================
    def registrar_evento(self, tipo, mensaje):
        """Guarda un registro silencioso de lo que ocurre (Seguridad)."""
        with closing(self._get_connection()) as conexion, conexion:
            cursor = conexion.cursor()
            cursor.execute(
                "INSERT INTO eventos (tipo, mensaje, fecha_hora) VALUES (?, ?, ?)",
                (tipo, mensaje, datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
            )

# Prueba aislada si ejecutas este archivo directamente
if __name__ == "__main__":
    db = KalixDatabase()
    print("[KALIX DATABASE] OK - Base de datos operativa y estructurada.")
