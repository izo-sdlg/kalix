# Núcleo P1: K55, K56, K60 y K66

Correcciones implementadas; comprobación global documentada en el informe principal. Las pruebas usan gestores reales con transportes simulados, configuración temporal y funciones del núcleo cargadas sin hardware.

| ID | Corrección |
| --- | --- |
| K55 | Cancelar, también durante el aviso hablado, desarma la acción irreversible, la terminal y el borrador de comunicaciones. El aviso no vuelve a armar el pendiente después del corte. |
| K56 | El freno y el cierre descartan los tres gestores. Confirmar posteriormente no ejecuta la acción ni el comando y no envía el mensaje cancelado. |
| K60 | El Panel recarga la instancia viva de configuración y sincroniza la seguridad de terminal inmediatamente después de guardar el JSON, antes de escribir las claves. Ambas confirmaciones de terminal releen el nivel vigente. El trabajador de historial comprueba privacidad y running al comenzar. Los errores de persistencia/recarga se muestran sin afirmar que todo se aplicó; un fallo del archivo de claves ya no deja la seguridad anterior activa. |
| K66 | Las intenciones de la aplicación exigen una petición al inicio. Se conservan el nombre de activación y los prefijos explícitos de cortesía, sin alterar el contenido literal. Preguntas, negaciones y menciones en los argumentos dejan de activar otra acción. Silencio, RGB y RetroArch usan también el inicio de la orden. |

La integración K17 cancela los motores del núcleo, ventana y HUD. Cancelar reproducción y detener grabación son operaciones independientes: el fallo de una no omite la otra. El cierre corta primero los tres motores y después espera su liberación con un límite de 0,5 s por motor. Detener/reiniciar no deja la macro previa retomando entradas. El apagado por voz emite una señal conectada al cierre de la ventana en Qt; se utiliza la misma limpieza que al cerrar o reiniciar.

Regresiones principales: [test_prioridad_alta_nucleo.py](C:/Users/USUARio/Documents/kalix/tests/test_prioridad_alta_nucleo.py), [test_prioridad_alta_intenciones.py](C:/Users/USUARio/Documents/kalix/tests/test_prioridad_alta_intenciones.py), [test_prioridad_alta_ajustes.py](C:/Users/USUARio/Documents/kalix/tests/test_prioridad_alta_ajustes.py) y [test_prioridad_alta_macros.py](C:/Users/USUARio/Documents/kalix/tests/test_prioridad_alta_macros.py).

Revisiones independientes: [intenciones y pendientes](C:/Users/USUARio/Documents/kalix/auditoria_2026-10-01/estado_alta_revision_nucleo.md), [ajustes](C:/Users/USUARio/Documents/kalix/auditoria_2026-10-01/estado_alta_ajustes.md) y [macros](C:/Users/USUARio/Documents/kalix/auditoria_2026-10-01/estado_alta_macros.md).

La cancelación desarma pendientes y evita nuevos eventos de las macros canceladas. Las acciones ya consumidas y comenzadas no se revierten. La espera al cerrar es acotada; las pruebas comprueban liberación con controladores simulados. No se probaron equipos, servicios o cuentas reales. PLAN_GESTOS.md conserva los cambios previos del usuario; no se crearon commits.
