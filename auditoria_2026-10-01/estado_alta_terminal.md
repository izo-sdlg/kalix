# P1 K01/K02: terminal

Estado: implementados y verificados, sin ejecutar ningún comando real. Archivos modificados: terminal_agent.py y nuevo tests/test_prioridad_alta_terminal.py. Se conservan K03 (revalidar al confirmar) y K04 (directorio relativo al agente).

| ID | Corrección | Evidencia |
| --- | --- | --- |
| K01 | Un ampersand simple recibe la misma política que encadenamientos, pipes, punto y coma y líneas múltiples. Redirección, expansión, escapes y agrupación de shell requieren revisión. La política es conservadora: tampoco declara seguros esos caracteres si están entre comillas o escapados. Los patrones PROHIBIDOS conservan prioridad. | dir & copy a.txt b.txt y 16 variantes no llegan al ejecutor en estricto; normal pide confirmar y conserva comando/timeout originales; forzar no elude estricto. |
| K02 | Las funciones de consulta/mutación se distinguen por parámetros, no solo por el ejecutable. Nombres simples entre comillas y sufijo .exe comparten política. Las variantes desconocidas se consideran PELIGROSO, no SEGURO. | 41 formas mutadoras bloqueadas en estricto; seis grupos piden confirmación en normal; 33 consultas explícitas siguen permitidas. |

## Política elegida

- date/time: /t y /? son consulta. Sin argumentos pueden pedir una nueva fecha/hora, por lo que requieren confirmación; los argumentos de establecimiento también.
- route: ayuda/sin argumentos y print con destino opcional y opciones /p, -p, /4, -4, /6, -6 son consulta. /f y -f modifican aunque se combinen con print. add/change/delete y opciones desconocidas requieren confirmación.
- arp: ayuda y visualización mediante -a/-g/-v, dirección opcional y -N de interfaz son consulta. -d/-s y variantes con slash/argumentos compactos se consideran mutadores; los parámetros no reconocidos requieren confirmación.
- chcp: sin argumentos y /? son consulta; código de página u otros parámetros requieren confirmación.
- ipconfig: se cerró el mismo defecto de K02 en esta otra entrada de COMANDOS_SEGUROS. Solo consulta de configuración, DNS y class IDs admite ejecución directa; /release, /renew, variantes IPv6, /flushdns, /registerdns y /setclassid no se declaran consulta.
- Los niveles mantienen sus contratos: normal confirma PELIGROSO, estricto permite únicamente SEGURO, bajo permite PELIGROSO sin preguntar. PROHIBIDO continúa bloqueado para todos.

Las formas interactivas de [date](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/date) y [time](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/time), las opciones de [route](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/route_ws2008), [arp](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/arp), [chcp](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/chcp) e [ipconfig](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/ipconfig), y los metacaracteres de [CMD](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/cmd) se contrastaron con documentación oficial de Microsoft.

## Verificación

`tests/test_prioridad_alta_terminal.py`, `tests/test_terminal_confirmacion.py` y `tests/test_terminal_directorio.py`: **120 passed en 0.58 s**. Son 112 casos nuevos y ocho regresiones existentes. El clasificador se carga mediante AST, el ejecutor está sustituido por Mock y la navegación existente usa carpetas temporales. No se llamó subprocess.run real.

git diff --check de los archivos asignados sin errores de whitespace. Suite global mediante validar_medias.py a cargo de root.

## Coordinación K60

Settings debe sincronizar `neural.terminal.actualizar_nivel_seguridad(nivel_nuevo)` al guardar. Recargar únicamente neural.config no basta: los manejadores confirmar_comando/confirmar llaman a terminal.confirmar sin pasar por el manejador de ejecutar, que es quien actualiza el nivel desde config. Si el objeto sigue en normal, un pendiente anterior podría confirmarse después de guardar estricto. K03 ya revalida correctamente contra el nivel actual del objeto. Root fue avisado; esta tarea no modifica Settings ni Neural.
