# Fuentes de orientación de Isa

Revisión documental: **14 de noviembre de 2026**. La biblioteca de [2025](../backend/knowledge/2025.json) contiene diez explicaciones redactadas para personas naturales. Es una selección de orientación pública de la DIAN, no una copia completa de su normativa ni una consulta web en vivo. No acredita revisión tributaria profesional del producto.

La biblioteca complementa la identidad de Isa como guía de Renta Clara. Ayuda a explicar el proceso y a ubicar la siguiente pregunta. Los hechos del expediente, sus importes y sus páginas o celdas deben salir del expediente vigente; las cifras de la estimación deben salir del motor de cálculo. Una explicación general no puede confirmar una fuente, resolver una discrepancia o cambiar el estado de presentación.

## Fuentes inspeccionadas

| Fuente oficial | Registros relacionados |
| --- | --- |
| [Preparación 2025](https://micrositios.dian.gov.co/renta-personas-naturales-ag-2025/preparese-para-la-declaracion/) | `exogena_reporte_terceros`, `rut_y_firma`, `presentacion_oficial` |
| [Soportes 2025](https://micrositios.dian.gov.co/renta-personas-naturales-ag-2025/como-hacer-su-declaracion/) | `certificado_laboral`, `soportes_patrimonio` |
| [Abecé 2025](https://micrositios.dian.gov.co/renta-personas-naturales-ag-2025/todo-lo-que-usted-debe-saber-sobre-renta/) | `declarar_y_pagar`, `presentacion_oficial`, `perfil_fuera_calculo` |
| [Estatuto Tributario](https://normograma.dian.gov.co/dian/compilacion/docs/estatuto_tributario.htm) | `delegacion_contador`, `residencia_por_aclarar`, `retenciones_del_ano` |

Cada entrada conserva la sección o los artículos inspeccionados. Las frases sobre lo que hace Renta Clara son límites del producto, comprobables en [arquitectura](arquitectura.md) y [Mi año](mi-anio.md); no se atribuyen a la DIAN. Los textos son paráfrasis breves y no reproducen páginas completas.

## Límites de uso

- `year` identifica el año gravable de la biblioteca. `reviewed_on` indica cuándo se revisaron las fuentes. Ninguno significa actualización automática ni vigencia indefinida.
- Las entradas explican conceptos y pasos. No contienen fechas personales de vencimiento, tablas de tarifas, decisiones de residencia ni un catálogo exhaustivo de beneficios. No autorizan ampliar el perfil que soporta el cálculo.
- No debe seleccionarse silenciosamente la biblioteca de 2025 para otro año. Si no hay material revisado para el año del expediente, hay que decirlo y conservar la pregunta sin inventar una respuesta normativa.
- Las fuentes publicadas pueden cambiar. El lector debe poder abrir el enlace y ver su sección y fecha de revisión. Los enlaces son de la DIAN; no se incluyen testimonios, contenidos comerciales ni documentos personales como autoridad tributaria.
- Una página informativa y una regla de software tienen propósitos diferentes. Los topes, operadores de comparación y cálculos esperados se revisan en el motor y sus pruebas con una fuente normativa aplicable al año. Esta biblioteca no sustituye esa revisión.
- Preguntar por un asunto no registra un consentimiento, un poder, una confirmación de lectura o una autorización para presentar. Esas decisiones conservan su flujo explícito.

## Actualizar la biblioteca

1. Abre los enlaces oficiales y localiza las secciones citadas. Revisa el año al que se refieren y si existe una norma posterior que afecte la explicación.
2. Conserva los identificadores de las entradas existentes. Para un año nuevo, crea su archivo después de revisar las fuentes correspondientes; no cambies únicamente el número de año.
3. Redacta una explicación breve y accesible. Separa lo que dice la fuente, los límites de la app y cualquier dato que todavía deba aportar el usuario. Si dos fuentes discrepan, documenta la discrepancia antes de llevarla al cálculo.
4. Registra `reviewed_on`, los enlaces, la sección y el alcance. Mantén una sola pregunta útil en `followup`. Evita copiar texto extenso o añadir cifras innecesarias.
5. Comprueba JSON válido, identificadores únicos, dominios oficiales, resúmenes de 45–85 palabras y que la selección de temas no confunda una pregunta general con un importe del expediente.
6. Ejecuta las pruebas de Isa y Mi año. Prueba preguntas sin datos, con evidencia incompleta, de otro año y fuera del perfil. Cambios en cálculos requieren además casos tributarios esperados y revisión profesional antes de afirmar que están validados.

La búsqueda utilizada para preparar estas entradas se hizo fuera de la app. Incorporarlas no inicia Qwen, no envía expedientes a una búsqueda externa y no convierte a Isa en un agente con acceso irrestricto a la normativa.
