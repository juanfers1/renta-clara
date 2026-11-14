# Cómo funciona Renta Clara

La aplicación tiene un servidor Python, una base SQLite y un cliente JavaScript sin dependencias de construcción. El servidor sirve la interfaz y los archivos públicos en localhost. Los archivos privados se consultan por la API con sesión y permisos del caso.

| Área | Archivos | Responsabilidad |
| --- | --- | --- |
| Interfaz funcional | `functional/index.html`, `functional/mvp.js`, `functional/mvp.css` | Inicio de sesión, Mi año, soportes, cotejo y resultado. Conserva entradas y permite reintentar operaciones. |
| API y persistencia | `backend/server.py`, `backend/store.py` | Valida sesión, permisos y revisiones de evidencia. Guarda casos, documentos, confirmaciones y notas. Proyecta los estados y prepara exportaciones. |
| Lectura de fuentes | `backend/extraction.py`, `backend/exogena_reader.py` | Extrae campos reconocidos con página o celda. Un documento puede requerir transcripción. |
| Mi año | `backend/annual.py`, `backend/renta_2025.py` | Organiza la evidencia laboral, decide el siguiente paso, explica el caso y estima dentro del perfil documentado. |
| Modo protegido | `backend/vault.py`, `backend/worker.py`, `backend/worker_entry.py` | Monta el almacén cifrado local y procesa archivos en un contenedor sin red. |
| Demo ilustrado | `prototype/` | Recorrido independiente con datos ficticios, persistencia en el navegador e identidad visual. |

## Recorrido de los datos

1. El titular crea un expediente por año gravable, carga un PDF o XLSX y revisa los campos que la app pudo leer.
2. La app guarda el original, su versión y los datos confirmados con la página o celda de origen. El cotejo bancario exige una cuenta individual y un emisor compatibles.
3. Mi año usa los certificados laborales confirmados y las respuestas de ese expediente. La estimación se ejecuta en Python para el perfil acotado de 2025. La guía contesta a partir del estado vigente. Si se conecta Qwen local, el modelo ayuda a identificar el tema de la pregunta y la app conserva la responsabilidad de obtener los importes y sus fuentes.
4. El titular puede exportar un resumen o guardar un PDF de constancia. La API controla el acceso de las cuentas revisoras a los originales, manifiestos y estados autorizados. El acceso al cotejo bancario mantiene los documentos laborales y la constancia en el ámbito del titular.

La interfaz conserva la identidad, los estados de evidencia y los principios recogidos en la [dirección de diseño](design-direction.md). Las decisiones tributarias y el recorrido se detallan en [Mi año](mi-anio.md) y [cotejo bancario](exogena-experimento.md).
