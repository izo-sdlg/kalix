import os
import PyPDF2
import docx

try:
    from kalix_paths import data_path as _kalix_data_path
except Exception:
    _kalix_data_path = None


class FileReader:
    """
    Módulo Lector Universal de KALIX.
    Búsqueda Heurística (Fuzzy Search) de documentos.
    """

    TIPOS_ARCHIVO = {
        "word": (".docx", ".doc"),
        "docx": (".docx", ".doc"),
        "doc": (".doc", ".docx"),
        "excel": (".xlsx", ".xls", ".csv"),
        "xlsx": (".xlsx", ".xls"),
        "hoja de calculo": (".xlsx", ".xls", ".csv"),
        "powerpoint": (".pptx", ".ppt"),
        "pptx": (".pptx", ".ppt"),
        "presentacion": (".pptx", ".ppt"),
        "pdf": (".pdf",),
        "html": (".html", ".htm"),
        "htm": (".html", ".htm"),
        "python": (".py",),
        "script": (".py", ".bat", ".cmd", ".ps1"),
        "texto": (".txt", ".md"),
        "txt": (".txt",),
        "markdown": (".md",),
        "json": (".json",),
        "csv": (".csv",),
        "exe": (".exe",),
        "ejecutable": (".exe", ".msi", ".bat", ".cmd"),
    }

    def __init__(self):
        self.user_home = os.path.expanduser("~")
        self.ultimo_error = ""

        # Carpetas reales (incluye OneDrive en Windows y el workspace de KALIX)
        self.search_dirs = self._construir_carpetas_busqueda()

    _CARPETAS_IGNORADAS = frozenset({
        ".git", ".hg", ".svn", "node_modules", "venv", ".venv", "__pycache__",
        ".pytest_cache", "appdata", "build", "dist", "kalix_backups",
        "$recycle.bin", "system volume information", "windows", "program files",
        "program files (x86)", "programdata",
    })

    def _construir_carpetas_busqueda(self):
        candidatas = [
            os.path.join(self.user_home, "OneDrive", "Desktop"),
            os.path.join(self.user_home, "OneDrive", "Escritorio"),
            os.path.join(self.user_home, "Desktop"),
            os.path.join(self.user_home, "Escritorio"),
            os.path.join(self.user_home, "OneDrive", "Documents"),
            os.path.join(self.user_home, "OneDrive", "Documentos"),
            os.path.join(self.user_home, "Documents"),
            os.path.join(self.user_home, "Documentos"),
            os.path.join(self.user_home, "Downloads"),
            os.path.join(self.user_home, "Descargas"),
            os.path.join(self.user_home, "OneDrive", "Pictures"),
            os.path.join(self.user_home, "Pictures"),
            os.path.join(self.user_home, "Imágenes"),
            os.path.join(self.user_home, "Videos"),
            os.path.join(self.user_home, "Music"),
            os.path.join(self.user_home, "Música"),
        ]
        if callable(_kalix_data_path):
            candidatas.append(_kalix_data_path("kalix_workspace"))
        candidatas.append(os.getcwd())

        unicas, vistas = [], set()
        for ruta in candidatas:
            clave = os.path.normcase(os.path.abspath(ruta))
            if clave not in vistas:
                vistas.add(clave)
                unicas.append(ruta)
        return unicas

    def _mapa_alias_carpetas(self):
        home = self.user_home
        return {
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
            "imagenes": [
                os.path.join(home, "OneDrive", "Pictures"),
                os.path.join(home, "Pictures"),
                os.path.join(home, "Imágenes"),
            ],
            "fotos": [
                os.path.join(home, "OneDrive", "Pictures"),
                os.path.join(home, "Pictures"),
                os.path.join(home, "Imágenes"),
            ],
            "videos": [
                os.path.join(home, "Videos"),
                os.path.join(home, "Vídeos"),
            ],
            "musica": [
                os.path.join(home, "Music"),
                os.path.join(home, "Música"),
            ],
            "workspace": (
                [_kalix_data_path("kalix_workspace")] if callable(_kalix_data_path) else []
            ) + [os.getcwd()],
        }

    def _buscar_carpetas_en(self, raices, query_limpio, palabras_clave, max_profundidad=3):
        """Explora directorios en `raices` hasta `max_profundidad` (1 = hijos directos)."""
        exactas, parciales, vistas = [], [], set()
        cola = []
        for raiz in raices:
            if not raiz or not os.path.isdir(raiz):
                continue
            clave = os.path.normcase(os.path.abspath(raiz))
            if clave not in vistas:
                vistas.add(clave)
                cola.append((raiz, 0))

        carpetas_revisadas = 0
        while cola and carpetas_revisadas < 1200:
            actual, prof = cola.pop(0)
            if prof >= max_profundidad:
                continue
            try:
                entradas = list(os.scandir(actual))
            except OSError:
                continue
            for entrada in entradas:
                if not entrada.is_dir(follow_symlinks=False):
                    continue
                nombre = entrada.name
                if nombre.startswith(".") or nombre.lower() in self._CARPETAS_IGNORADAS:
                    continue
                carpetas_revisadas += 1
                ruta = entrada.path
                clave = os.path.normcase(os.path.abspath(ruta))
                if clave in vistas:
                    continue
                vistas.add(clave)

                norm = self._normalizar_nombre(nombre)
                if norm == query_limpio:
                    exactas.append((prof + 1, ruta))
                elif all(p in norm for p in palabras_clave):
                    parciales.append((prof + 1, ruta))

                if prof + 1 < max_profundidad:
                    cola.append((ruta, prof + 1))

        return self._mas_superficiales(exactas), self._mas_superficiales(parciales)

    @staticmethod
    def _mas_superficiales(items):
        """Conserva solo los resultados de la menor profundidad para evitar falsas ambigüedades."""
        if not items:
            return []
        min_prof = min(p for p, _ in items)
        return [ruta for p, ruta in items if p == min_prof]

    def _resolver_subcarpeta_por_nombre(self, nombre_carpeta, max_profundidad=3):
        """
        Busca una subcarpeta nombrada por el usuario (ej. 'universidad', 'proyectos')
        dentro del perfil del usuario y las carpetas principales.
        """
        objetivo = self._normalizar_nombre(nombre_carpeta)
        if not objetivo:
            return []
        palabras = objetivo.split()

        raices = list(self.search_dirs)
        if self.user_home and os.path.isdir(self.user_home):
            raices.append(self.user_home)

        exactas, parciales = self._buscar_carpetas_en(
            raices, objetivo, palabras, max_profundidad=max_profundidad
        )
        return exactas or parciales

    def _carpetas_para(self, carpeta=None):
        """Resuelve un alias de carpeta, una ruta absoluta o una subcarpeta nombrada."""
        if not carpeta:
            return list(self.search_dirs)
        clave = self._limpiar_texto(carpeta).strip()
        mapa = self._mapa_alias_carpetas()
        if clave in mapa:
            existentes = [r for r in mapa[clave] if os.path.isdir(r)]
            return existentes or mapa[clave]
        ruta = os.path.expanduser(str(carpeta).strip().strip('"'))
        if os.path.isabs(ruta) and os.path.isdir(ruta):
            return [ruta]
        encontradas = self._resolver_subcarpeta_por_nombre(carpeta)
        if encontradas:
            return encontradas
        return []

    def _limpiar_texto(self, texto):
        """Elimina acentos y pasa a minúsculas para comparaciones perfectas."""
        texto = str(texto).lower()
        for a, b in zip("áéíóúü", "aeiouu"):
            texto = texto.replace(a, b)
        return texto

    def _normalizar_nombre(self, texto):
        """Normaliza separadores (_ y -) a espacios para igualar 'Nikola_Tesla' con 'nikola tesla'."""
        limpio = self._limpiar_texto(texto).replace("_", " ").replace("-", " ")
        return " ".join(limpio.split())

    def _explorar_carpetas(self, carpetas, query_limpio, palabras_clave, exts, max_profundidad=0):
        """Busca archivos en `carpetas` hasta `max_profundidad` (0 = solo primer nivel)."""
        exactas, parciales, por_tipo, vistas = [], [], [], set()
        carpetas_vistas = set()
        cola = []
        for directory in carpetas:
            if not os.path.isdir(directory):
                continue
            clave_dir = os.path.normcase(os.path.abspath(directory))
            if clave_dir not in carpetas_vistas:
                carpetas_vistas.add(clave_dir)
                cola.append((directory, 0))

        archivos_revisados = 0
        while cola and archivos_revisados < 4000:
            actual, prof = cola.pop(0)
            try:
                entradas = list(os.scandir(actual))
            except Exception:
                continue

            for entrada in entradas:
                nombre = entrada.name
                try:
                    if entrada.is_dir(follow_symlinks=False):
                        if (
                            prof < max_profundidad
                            and not nombre.startswith(".")
                            and nombre.lower() not in self._CARPETAS_IGNORADAS
                        ):
                            clave_sub = os.path.normcase(os.path.abspath(entrada.path))
                            if clave_sub not in carpetas_vistas:
                                carpetas_vistas.add(clave_sub)
                                cola.append((entrada.path, prof + 1))
                        continue
                    if not entrada.is_file(follow_symlinks=False):
                        continue
                except OSError:
                    continue

                if nombre.startswith("~$"):
                    continue  # Archivos temporales de bloqueo de Word/Excel

                archivos_revisados += 1
                ruta = entrada.path
                identidad = os.path.normcase(os.path.abspath(ruta))
                if identidad in vistas:
                    continue
                vistas.add(identidad)

                ext = os.path.splitext(nombre)[1].lower()
                if exts and ext not in exts:
                    continue

                if not palabras_clave:
                    por_tipo.append((prof, ruta))
                    continue

                file_limpio = self._limpiar_texto(nombre)
                file_norm = self._normalizar_nombre(nombre)
                base_norm = self._normalizar_nombre(os.path.splitext(nombre)[0])

                if file_norm == query_limpio or base_norm == query_limpio:
                    exactas.append((prof, ruta))
                elif all(
                    (palabra in file_limpio or palabra in file_norm)
                    for palabra in palabras_clave
                ):
                    parciales.append((prof, ruta))

        return (
            self._mas_superficiales(exactas),
            self._mas_superficiales(parciales),
            self._mas_superficiales(por_tipo),
        )

    def find_file(self, query, carpeta=None, extensiones=None):
        """
        Busca un archivo basándose en fragmentos de su nombre, carpeta opcional
        y/o extensiones de tipo de archivo (ej. word -> .docx/.doc).

        Pasada 1: primer nivel de las carpetas objetivo (instantánea).
        Pasada 2: si no aparece nada, busca en subcarpetas (hasta profundidad 3)
        ignorando carpetas del sistema o pesadas.
        """
        self.ultimo_error = ""
        consulta = os.path.expanduser(str(query or "").strip().strip('"'))
        if consulta and os.path.isabs(consulta) and os.path.isfile(consulta):
            return os.path.abspath(consulta)

        exts = tuple(
            e.lower() if e.startswith(".") else f".{e.lower()}"
            for e in (extensiones or ())
            if e
        )

        query_limpio = self._normalizar_nombre(consulta)
        palabras_clave = query_limpio.split()

        if not palabras_clave and not exts:
            return None

        carpetas = self._carpetas_para(carpeta)
        if not carpetas:
            self.ultimo_error = f"No encontré ninguna carpeta llamada '{carpeta}'."
            return None

        exactas, parciales, por_tipo = self._explorar_carpetas(
            carpetas, query_limpio, palabras_clave, exts, max_profundidad=0
        )
        candidatas = exactas or parciales or por_tipo
        if not candidatas:
            exactas, parciales, por_tipo = self._explorar_carpetas(
                carpetas, query_limpio, palabras_clave, exts, max_profundidad=3
            )
            candidatas = exactas or parciales or por_tipo

        if len(candidatas) == 1:
            return candidatas[0]
        if candidatas:
            nombres = [os.path.basename(c) for c in candidatas[:4]]
            if len(set(n.lower() for n in nombres)) < len(nombres):
                etiquetas = [
                    f"{os.path.basename(c)} (en {os.path.basename(os.path.dirname(c))})"
                    for c in candidatas[:4]
                ]
            else:
                etiquetas = nombres
            self.ultimo_error = (
                "Hay varios archivos que coinciden. Dime cuál quieres abrir: "
                f"{', '.join(etiquetas)}"
            )
        return None

    def find_folder(self, query, carpeta_padre=None, max_profundidad=3):
        """
        Busca una carpeta por ruta absoluta, alias conocido o nombre (exacto o
        parcial), opcionalmente acotada dentro de `carpeta_padre` (ej. 'escritorio').

        Pasada 1: hijos directos de las carpetas objetivo (instantánea).
        Pasada 2: subcarpetas hasta `max_profundidad` ignorando carpetas del sistema.
        """
        self.ultimo_error = ""
        consulta = os.path.expanduser(str(query or "").strip().strip('"'))
        if consulta and os.path.isabs(consulta) and os.path.isdir(consulta):
            return os.path.abspath(consulta)

        query_limpio = self._normalizar_nombre(consulta)
        palabras_clave = query_limpio.split()

        if not palabras_clave:
            if carpeta_padre:
                candidatas = [r for r in self._carpetas_para(carpeta_padre) if os.path.isdir(r)]
                if candidatas:
                    return candidatas[0]
                self.ultimo_error = f"No encontré ninguna carpeta llamada '{carpeta_padre}'."
            return None

        if not carpeta_padre:
            clave_alias = self._limpiar_texto(consulta).strip()
            mapa = self._mapa_alias_carpetas()
            if clave_alias in mapa:
                existentes = [r for r in mapa[clave_alias] if os.path.isdir(r)]
                if existentes:
                    return existentes[0]

        if carpeta_padre:
            raices = self._carpetas_para(carpeta_padre)
            if not raices or not any(os.path.isdir(r) for r in raices):
                self.ultimo_error = f"No encontré ninguna carpeta llamada '{carpeta_padre}'."
                return None
        else:
            raices = list(self.search_dirs)
            if self.user_home and os.path.isdir(self.user_home):
                raices.append(self.user_home)

        exactas, parciales = self._buscar_carpetas_en(
            raices, query_limpio, palabras_clave, max_profundidad=1
        )
        candidatas = exactas or parciales
        if not candidatas and max_profundidad > 1:
            exactas, parciales = self._buscar_carpetas_en(
                raices, query_limpio, palabras_clave, max_profundidad=max_profundidad
            )
            candidatas = exactas or parciales

        if len(candidatas) == 1:
            return candidatas[0]
        if candidatas:
            nombres = [os.path.basename(c) for c in candidatas[:4]]
            if len(set(n.lower() for n in nombres)) < len(nombres):
                etiquetas = [
                    f"{os.path.basename(c)} (en {os.path.basename(os.path.dirname(c))})"
                    for c in candidatas[:4]
                ]
            else:
                etiquetas = nombres
            self.ultimo_error = (
                "Hay varias carpetas que coinciden. Dime cuál quieres abrir: "
                f"{', '.join(etiquetas)}"
            )
        return None

    def extract_text(self, filename_query):
        """
        Extrae texto del archivo encontrado mediante búsqueda difusa.
        """
        filepath = self.find_file(filename_query)
        
        if not filepath:
            if self.ultimo_error:
                return f"Error_Archivo: {self.ultimo_error}"
            return f"Error_Archivo: No pude encontrar ningún archivo que coincida con '{filename_query}'."

        ext = os.path.splitext(filepath)[1].lower()
        
        try:
            if ext == '.txt':
                with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                    return f.read()
                    
            elif ext == '.pdf':
                texto = ""
                with open(filepath, 'rb') as f:
                    lector = PyPDF2.PdfReader(f)
                    for pagina in lector.pages:
                        texto += (pagina.extract_text() or "") + "\n"
                return texto
                
            elif ext == '.docx':
                doc = docx.Document(filepath)
                texto = "\n".join([parrafo.text for parrafo in doc.paragraphs])
                return texto
                
            else:
                return f"Error_Formato: Encontré el archivo '{os.path.basename(filepath)}', pero su formato ({ext}) no es soportado."
                
        except Exception as e:
            return f"Error_Lectura: Fallo al extraer texto de '{os.path.basename(filepath)}'. Detalles: {str(e)}"
