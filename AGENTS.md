# Guía para asistentes de IA

Aplica a todo Renta Clara. Empieza por [README.md](README.md), [arquitectura](docs/arquitectura.md), [trabajo pendiente](docs/pendientes.md) y [pruebas](docs/pruebas.md). Si hay un issue, usa sus criterios de aceptación. Inspecciona `git status` y los archivos pertinentes antes de editar. Conserva el trabajo de otras personas.

## Dónde trabajar

- `functional/mvp.js` y `functional/mvp.css`: app funcional, recorrido guiado y estilos.
- `backend/server.py` y `backend/store.py`: API, autenticación, permisos, revisiones y expediente.
- `backend/extraction.py`, `backend/exogena_reader.py` y `backend/worker*.py`: lectura de soportes y aislamiento.
- `backend/annual.py` y `backend/renta_2025.py`: contexto de Mi año, plan de pasos, estimación y resumen.
- `prototype/`: demo ilustrado con almacenamiento en el navegador.
- `samples/`: entradas sintéticas reproducibles. `samples/create_fixtures.py` las genera.

## Reglas del producto

- Usa español colombiano y una acción principal por paso. Enlaza cada cifra importante a su página o celda.
- Conserva estados distintos para dato recibido, lectura confirmada por el titular, cotejo, revisión humana y presentación. Un valor extraído o reportado por terceros conserva su origen. Un campo vacío sigue pendiente. Una constancia aportada conserva el estado de presentación sin comprobar.
- Mantén la autorización en el servidor. Al cambiar evidencia, comprueba que las conclusiones anteriores pierdan vigencia según corresponda.
- Trabaja con datos sintéticos. Mantén fuera de Git expedientes, volcados, credenciales, documentos tributarios y capturas con datos personales. La guía integrada basta para las pruebas. Qwen se usa solo cuando el equipo lo solicita para una prueba explícita.

## Entrega verificable

Usa una rama y cambios enfocados. Ejecuta las pruebas pertinentes y, antes de abrir un PR, las suites de [contribución](CONTRIBUTING.md). Para UI, prueba el recorrido en escritorio y móvil. Los cambios de reglas necesitan fuente oficial, año y cálculos esperados. Al terminar, enumera pruebas ejecutadas, resultados y pendientes. Presenta los cambios para revisión antes de integrarlos en `main`.
