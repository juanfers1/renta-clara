# Historial de cambios

## Sin publicar

- **Isa.** En Mi año, la conversación se abre sin salir del paso. Muestra la pregunta enseguida, propone seguimientos según la respuesta y permite abrir la fuente y volver a la conversación. La demo admite Qwen local con respaldo de la guía integrada.
- **Orientación DIAN y tarjetas de hechos con Isa.** Isa incorpora una biblioteca curada para AG 2025 (`backend/knowledge/2025.json`, gobernada por `docs/fuentes-isa.md`), distingue hechos confirmados, datos recibidos o reportados por terceros («Recibido/Reportado»), pendientes, «Por aclarar» y casos que requieren revisión, conserva como presentación sin comprobar la constancia PDF aportada sin verificación ante la DIAN, cita enlaces oficiales con sección y fecha de revisión, y mantiene bloqueados cambios de estado o mezclas con cifras anteriores del caso.
- **Seguimiento con Isa.** «No entiendo» conserva el tema y la guía DIAN anterior, distingue un renglón del desglose frente al saldo estimado y permite explicar de nuevo una cifra respaldada por el caso. Una cifra desconocida o ambigua pide aclaración. Las preguntas sobre pendientes identifican el certificado que falta cargar o confirmar.
- **Mi año.** El progreso muestra cuatro pasos (Tu año, Certificados, Tu situación y Resultado) y marca los completados. El resultado cierra con «¿Qué sigue?»: descargar el resumen, presentar en la DIAN y guardar la constancia.
- **Interfaz.** Correcciones de diseño en la app funcional: navegación móvil, tabla de cifras, enlaces y controles de formulario. Las preguntas de Sí, No y No sé usan tarjetas de opción, y las notas sobre la versión de desarrollo se reúnen al pie de cada página.
- **Soportes y banco.** El cotejo pendiente lleva a la Exógena o al certificado que requiere atención. Los saldos muestran su celda o página y los controles de reemplazo e historial se consultan desde cada soporte.

## v0.8.0 · 2026-11-14

Primera base versionada en GitHub, a partir de la demo v8.

- **Mi año.** Importación de la Exógena, lectura y confirmación de certificados, revisión de obligación y estimación para el perfil laboral acotado de 2025.
- **Evidencia.** Referencias a celdas y páginas, cotejo bancario por cuenta y entidad, revisiones locales y exportación del resumen con soportes.
- **Constancia.** Archivo de un PDF aportado por el titular, con la presentación sin comprobar.
- **Colaboración.** Guías para el equipo y asistentes de IA, tareas iniciales, plantillas y verificación automática de PR.
