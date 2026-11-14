# Probar Renta Clara

## Preparación

Sigue el [arranque local](../README.md#arrancar-la-app). Usa una cuenta `@example.test` y un directorio de datos separado. Para comprobar que un caso sobrevive a un reinicio, vuelve a arrancar el servidor con el mismo directorio.

## Pruebas automáticas

```sh
.venv/bin/python -m unittest discover -s backend -p 'test_*.py' -v
node --test functional/*.test.mjs prototype/*.test.mjs
```

Para verificar un cambio puntual, usa `PYTHONPATH=backend .venv/bin/python -m unittest test_renta_2025 -v`, `node --test functional/recovery.test.mjs` o el archivo correspondiente. La suite de backend cubre la API real con servidores en puertos temporales, extracción, seguridad, persistencia y reglas. Las pruebas JavaScript cubren el modelo, recorrido, recuperación y presentación con pruebas unitarias. GitHub Actions corre ambas suites en Linux. Los dos casos de integración del [modo protegido](operacion-modo-protegido.md#retest) se ejecutan en macOS con Colima.

## Recorridos manuales

| Tarea | Pasos | Resultado esperado |
| --- | --- | --- |
| Completar Mi año | Sigue [el caso de dos empleadores](mi-anio.md#probar-con-datos-sintéticos), desde cargar el Excel hasta guardar una constancia de ejemplo. | Las celdas F21 y F22 identifican los salarios reportados. Tras confirmar los certificados, la app muestra $70.000.000 en ingresos y $2.000.000 de saldo estimado a favor antes de recargos. Adjuntar una constancia conserva la presentación sin comprobar. |
| Entender un dato antes de enviar el resumen | En Mi año, pregunta «¿Me toca declarar?», abre la página de un certificado y descarga el ZIP. Abre el HTML extraído y sigue su referencia al PDF. | La guía muestra el criterio identificado. Las referencias llevan a los soportes vigentes y el informe explica que el resultado es preliminar. |
| Corregir una cifra o sustituir un soporte | Desde Soportes reemplaza un certificado de prueba. Abre mi año y el resumen. | La estimación queda pendiente mientras falte confirmar el nuevo documento. Un cotejo laboral con cifras incompatibles detiene el cálculo. |
| Revisar el acceso | Crea una segunda cuenta sintética, entra al expediente de la primera e intenta abrir el enlace directo a un soporte. Luego prueba la revisión compartida del cotejo, si el cambio la afecta. | La cuenta ajena recibe un 404. El revisor autorizado puede ver lo compartido; los documentos laborales y la constancia permanecen privados. |
| Comprobar la interfaz | Repite los pasos afectados a 1440 y 390 px. Revisa desbordes a 320 px y navega con Tab, Intro y Escape. | Los textos e importes se leen, los controles siguen accesibles y el visor devuelve el foco al enlace de origen. |

Registra el commit, plataforma, pasos, resultado y comportamiento observado. Para capturas usa los datos y documentos sintéticos. Las pruebas anteriores cubren funcionamiento y regresiones. La verificación tributaria profesional y las sesiones con usuarios se registran por separado.
