# Historial de cambios

## Sin publicar

- **Isa.** En Mi año, la conversación se abre sin salir del paso. Muestra la pregunta enseguida, propone seguimientos según la respuesta y permite abrir la fuente y volver a la conversación. La demo admite Qwen local con respaldo de la guía integrada.
- **Orientación DIAN y tarjetas de hechos con Isa.** Isa incorpora una biblioteca curada para AG 2025 (`backend/knowledge/2025.json`, gobernada por `docs/fuentes-isa.md`), distingue hechos confirmados, datos recibidos o reportados por terceros («Recibido/Reportado»), pendientes, «Por aclarar» y casos que requieren revisión, conserva como presentación sin comprobar la constancia PDF aportada sin verificación ante la DIAN, cita enlaces oficiales con sección y fecha de revisión, y mantiene bloqueados cambios de estado (incluidas órdenes directas como «Confirma mis certificados») o mezclas con cifras anteriores del caso.
- **Seguimiento con Isa.** «No entiendo» conserva el tema y la guía DIAN anterior, distingue un renglón del desglose frente al saldo estimado y permite explicar de nuevo una cifra respaldada por el caso. Una cifra desconocida o ambigua pide aclaración. Las preguntas sobre pendientes identifican el certificado que falta cargar o confirmar.
- **Mi año.** El progreso muestra cuatro pasos (Tu año, Certificados, Tu situación y Resultado) y marca los completados. El resultado cierra con «¿Qué sigue?»: descargar el resumen, presentar en la DIAN y guardar la constancia.
- **Antes de firmar.** Nueva comparación local en la pestaña del navegador (`#/caso/<id>/mi-anio/antes-de-firmar`) para contrastar las cifras del borrador del Formulario 210 frente a los certificados confirmados y los salarios reportados en Exógena. Incluye lector temporal en memoria para PDFs estándar MUISCA del Formulario 210 (`POST /api/cases/<id>/inspect-f210`, sin almacenar el PDF ni las cifras en el servidor), detección de doble suma de salud y pensión en casilla 32, tolerancia al redondeo legal DIAN a miles (art. 577 E.T.), alertas en casillas 29, 30, 74, 77 y arrastre en casilla 131; Isa conserva en este paso la etapa real del caso.
- **Mi año y borrador base 210.** Cuando faltan respuestas «No sé» en situación tributaria o el caso supera el alcance automático por topes o conceptos adicionales de Exógena, la vista «Cómo proceder con tu caso» detalla dónde consultar cada dato (RUT, F210 previo, certificados y extractos al cierre), tolera diferencias menores a `$ 1.000` por redondeo en salarios de Exógena y entrega un borrador base casilla por casilla para ajustar directamente en MUISCA.
- **Interfaz.** Correcciones de diseño en la app funcional: navegación móvil, tabla de cifras, enlaces y controles de formulario. Las preguntas de Sí, No y No sé usan tarjetas de opción, y las notas sobre la versión de desarrollo se reúnen al pie de cada página.
- **Soportes y banco.** El cotejo pendiente lleva a la Exógena o al certificado que requiere atención; el lector de Exógena admite los reportes de la DIAN con doble columna `NIT` (reportante y tercero reportado), `Uso declaración Sugerida`, señales de topes/patrimonio/compras y sufijos `(Concepto: ...)`, y la lectura monetaria acepta decimales bancarios con coma de miles y punto decimal (`250,420.55`). Los saldos muestran su celda o página y los controles de reemplazo e historial se consultan desde cada soporte.

## v0.8.0 · 2026-11-14

Primera base versionada en GitHub, a partir de la demo v8.

- **Mi año.** Importación de la Exógena, lectura y confirmación de certificados, revisión de obligación y estimación para el perfil laboral acotado de 2025.
- **Evidencia.** Referencias a celdas y páginas, cotejo bancario por cuenta y entidad, revisiones locales y exportación del resumen con soportes.
- **Constancia.** Archivo de un PDF aportado por el titular, con la presentación sin comprobar.
- **Colaboración.** Guías para el equipo y asistentes de IA, tareas iniciales, plantillas y verificación automática de PR.
