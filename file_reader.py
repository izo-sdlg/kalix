import os
import PyPDF2
import docx

class FileReader:
    """
    Módulo Lector Universal de KALIX.
    Búsqueda Heurística (Fuzzy Search) de documentos.
    """
    def __init__(self):
        self.user_home = os.path.expanduser("~")
        self.ultimo_error = ""
        
        # KALIX buscará en todas estas carpetas simultáneamente
        self.search_dirs = [
            os.path.join(self.user_home, "Desktop"),
            os.path.join(self.user_home, "Documents"),
            os.path.join(self.user_home, "Downloads"),
            os.path.join(self.user_home, "Escritorio"),
            os.path.join(self.user_home, "Documentos"),
            os.path.join(self.user_home, "Descargas"),
            os.getcwd()
        ]

    def _limpiar_texto(self, texto):
        """Elimina acentos y pasa a minúsculas para comparaciones perfectas."""
        texto = str(texto).lower()
        for a, b in zip("áéíóú", "aeiou"):
            texto = texto.replace(a, b)
        return texto

    def find_file(self, query):
        """
        Busca un archivo basándose en fragmentos de su nombre.
        Si buscas 'calculo 1', encontrará '2026-1 SIL CALCULO I.pdf'
        """
        self.ultimo_error = ""
        if not query:
            return None
        consulta = os.path.expanduser(str(query).strip().strip('"'))
        if os.path.isabs(consulta) and os.path.isfile(consulta):
            return os.path.abspath(consulta)
        query_limpio = self._limpiar_texto(consulta)
        palabras_clave = query_limpio.split()
        
        if not palabras_clave:
            return None

        exactas, parciales, vistas = [], [], set()
        # Se revisan todas las carpetas antes de decidir: una coincidencia
        # parcial temprana no debe ganar al nombre exacto de otra carpeta.
        for directory in self.search_dirs:
            if not os.path.exists(directory):
                continue
                
            try:
                for filename in os.listdir(directory):
                    # Ignoramos si es una carpeta, solo queremos archivos
                    ruta = os.path.join(directory, filename)
                    if not os.path.isfile(ruta):
                        continue
                    identidad = os.path.normcase(os.path.abspath(ruta))
                    if identidad in vistas:
                        continue
                    vistas.add(identidad)
                        
                    file_limpio = self._limpiar_texto(filename)
                    
                    if (file_limpio == query_limpio
                            or self._limpiar_texto(os.path.splitext(filename)[0]) == query_limpio):
                        exactas.append(ruta)
                    elif all(palabra in file_limpio for palabra in palabras_clave):
                        parciales.append(ruta)
            except Exception:
                pass # Ignoramos carpetas bloqueadas por Windows
                
        candidatas = exactas or parciales
        if len(candidatas) == 1:
            return candidatas[0]
        if candidatas:
            ejemplos = "; ".join(candidatas[:3])
            self.ultimo_error = ("Hay varios archivos que coinciden. Indica su nombre completo "
                                 f"o su ruta: {ejemplos}")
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
