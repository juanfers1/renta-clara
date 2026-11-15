# Mi año · renta de 2025

La guía empieza con el Excel de información exógena. Muestra los reportantes, importes y celdas de los pagos por salarios que reconoce. El titular puede seguir con sus certificados si todavía no tiene el Excel. Los valores reportados por terceros se usan para orientar y cotejar. [Información exógena y declaración sugerida de la DIAN](https://micrositios.dian.gov.co/renta-personas-naturales-ag-2025/preparese-para-la-declaracion/)

La app pide un certificado a la vez y muestra los campos leídos en la misma pantalla. El titular confirma el valor y la página. Puede transcribir un campo que falta indicando su origen. El lector reconoce etiquetas acotadas y filas con casilla del Formulario 220 para salarios, ingresos brutos, aportes obligatorios a salud y pensión y retenciones. Las variantes de formato que el lector no identifica se pueden revisar manualmente. [Formulario 220 e instructivo](https://www.dian.gov.co/atencionciudadano/formulariosinstructivos/Formularios/2025/Formulario_220_2025.pdf)

## Revisión de obligación y cálculo

- La guía cubre un perfil inicial con residencia fiscal en Colombia, una primera declaración, uno o dos empleadores, ingresos laborales ordinarios, aportes obligatorios y la exención laboral general. Las respuestas «No sé» y los conceptos fuera de ese perfil dejan la estimación pendiente y permiten descargar el avance.
- La revisión de obligación usa los criterios publicados para 2025 y distingue los límites inclusivos y exclusivos. Si un criterio ya se cumple, evita pedir los demás movimientos para decidir la obligación. Un campo vacío se conserva como dato pendiente. [Criterios de la DIAN](https://micrositios.dian.gov.co/renta-personas-naturales-ag-2025/todo-lo-que-usted-debe-saber-sobre-renta/)
- El cálculo en centavos aplica los aportes confirmados, la exención del artículo 206.10, el límite del artículo 336, la tarifa del artículo 241 y el anticipo de primera declaración del artículo 807. La UVT de 2025 es $49.799. El borrador base conserva vacíos los campos sin confirmar (patrimonio casilla 29, deudas casilla 30, patrimonio líquido casilla 31 y anticipo casilla 133 cuando ya declaraste antes), distingue que en MUISCA el beneficio del 1 % por compras con factura electrónica (casilla 28) se calcula automáticamente desde la base ingresada en la casilla auxiliar 299, y no convierte en deuda propia un reporte ambiguo de cuentas por pagar de terceros en Exógena. Las casillas del Formulario 210 (`28`/`299`, `29–33`, `36–37`, `41–42`, `58–59`, `74`, `77`, `91–93`, `97`, `111–115`, `129–134` y `136–137`) provienen del formulario prescrito por la [Resolución DIAN 000044 de 2024](https://normograma.dian.gov.co/dian/compilacion/docs/resolucion_dian_0044_2024.htm), compilada en la [Resolución Única 000227 de 2025 (arts. 1.2.2.12–1.2.2.14)](https://normograma.dian.gov.co/dian/compilacion/docs/resolucion_dian_0227_2025.htm). [Estatuto Tributario](https://normograma.dian.gov.co/dian/compilacion/docs/estatuto_tributario.htm), [UVT de 2025](https://normograma.dian.gov.co/dian/compilacion/docs/resolucion_dian_0193_2024.htm), [Formulario 210 e instructivo](https://www.dian.gov.co/atencionciudadano/formulariosinstructivos/Formularios/2026/Formulario_210_2026.pdf)
- Se bloquea la estimación cuando faltan aportes o ingresos brutos, cuando los certificados y el Excel presentan una diferencia laboral reconocida o cuando un soporte identifica un concepto fuera del alcance. El total de bienes y deudas es informado por el titular. Un certificado de una cuenta permite detectar un total incompatible, pero el saldo individual se mantiene separado del total de bienes.
- El saldo es una **estimación previa a sanciones e intereses**. Quedan fuera la liquidación por extemporaneidad y los perfiles que requieren tratamiento tributario adicional. El cierre remite a la guía de la DIAN para diligenciar, firmar y presentar. [Presentación y pago](https://micrositios.dian.gov.co/renta-personas-naturales-ag-2025/como-hacer-su-declaracion/)

## Resumen y constancia

El titular puede descargar un ZIP con un resumen HTML independiente y las versiones actuales de sus certificados laborales confirmados. Las referencias indican la página de origen. El ZIP incluye las filas laborales reconocidas de la Exógena como referencias a celdas. El Excel completo, los originales bancarios y la constancia se conservan como archivos separados del caso.

La constancia es un PDF que el titular vincula voluntariamente al expediente. Se guarda como archivo aportado, con presentación sin comprobar. El acceso de una persona revisora al cotejo bancario no incluye los certificados laborales, el resumen laboral ni la constancia. El titular puede sustituir o retirar la constancia. El modo protegido requiere reconstruir el procesador de documentos tras actualizar el código. [Operación en modo protegido](operacion-modo-protegido.md)

## Probar con datos sintéticos

1. Crea un caso con identificación **1000000001**, año **2025** y la opción **Entender mi año y preparar mi borrador**.
2. Carga el [Excel de ejemplo](../samples/exogena-mi-anio-sintetica.xlsx). Aparecen Bosque Ejemplo SAS en F21 y Nube Ejemplo SAS en F22.
3. Elige **Dos empresas**, carga y confirma el [primer certificado](../samples/empleo-1-sintetico.pdf) y el [segundo certificado](../samples/empleo-2-sintetico.pdf).
4. En la revisión de obligación, elige residencia en Colombia, primera declaración, sin responsabilidad de IVA y sin otras situaciones para este caso. Ingresa **42.850.000** en bienes y **0** en deudas. El caso sintético muestra $70.000.000 en ingresos brutos, $5.600.000 en aportes, $48.300.000 en base estimada y $2.000.000 de saldo estimado a favor antes de recargos.
5. Prueba «¿Me toca declarar?», descarga el resumen y abre las páginas de los soportes. Para ensayar el archivo de la constancia, usa la [muestra sintética](../samples/constancia-sintetica.pdf).
6. Desde «¿Qué sigue?» o en `#/caso/<id>/mi-anio/antes-de-firmar`, abre **Antes de firmar**, pulsa «Usar el borrador de ejemplo» (habilitado para el caso sintético `1000000001` de `2025`), marca hechos adicionales si deseas y pulsa «Comparar con mis soportes» para revisar el cruce contra tus certificados confirmados, la referencia a `Nube Ejemplo SAS`, el enlace al soporte PDF y el mensaje editable sin guardar las cifras en el servidor. También puedes cargar un PDF MUISCA estándar del Formulario 210 mediante `POST /api/cases/<id>/inspect-f210` (endpoint exclusivo de la cuenta propietaria): lee en memoria las casillas en el trabajador acotado sin escribir el PDF ni las cifras en el expediente, y aplica `_validate_safe_pdf`, donde `/OpenAction` se admite únicamente como arreglo de destino (p. ej. zoom/ajuste de página) y sigue rechazándose como diccionario de acción (`/Named`, `/JavaScript`, etc.) en todas las cargas PDF.

### Arranque local con la guía integrada

```sh
rc_demo_dir=$(mktemp -d /tmp/rc-mi-anio-XXXXXX)
.venv/bin/python backend/server.py --port 4190 --data-dir "$rc_demo_dir"
```

### Probar a Isa

Abre **Hablar con Isa** para ver preguntas sugeridas según el paso o escribir la tuya. En **Cómo quieres avanzar**, selecciona **Tengo información de la DIAN** y toca la pregunta sugerida para identificar lo que reportó cada empleador. Con **La revisaré con mi contador** puedes pedir una pregunta para conversar y descargar el avance. Para seguir por tu cuenta, selecciona **La quiero preparar yo**.

En el resultado, usa **Explícame esta cifra** y pregunta «¿Dónde veo esos $800.000?». Abre el PDF de la retención desde la respuesta. Al cerrarlo vuelves a la conversación, y al cerrar Isa vuelves a la cifra. La pestaña conserva las últimas cuatro respuestas del caso mientras la evidencia siga vigente.

Puedes continuar con «No entiendo» o **Explícamelo más fácil**. Isa vuelve a explicar el tema y comprueba el importe anterior contra los soportes actuales. Pregunta luego «¿En qué documento aparece?» para conservar la referencia a ese importe. Una cifra que no se puede identificar genera una petición de aclaración. Los años y números de formulario se mantienen fuera de la búsqueda de importes.

Para comprobarlo con las muestras, pregunta por los **$2.000.000** del resultado y después por los **$800.000** del segundo empleo. La primera respuesta conserva el desglose de la estimación y la segunda señala el segundo certificado. «No entiendo» debe mantener esa retención y su página. «¿Y esos $999.999?» debe pedir que aclares la cifra. Antes de completar ambos certificados, «¿Qué datos me falta revisar?» debe nombrar el certificado que falta cargar o confirmar y llevarte a ese paso.

Justo después de cargar el Excel sintético, pregunta «¿De dónde salen los $38.400.000?». Isa muestra **Reportado · por confirmar**, el concepto, Bosque Ejemplo SAS y un enlace al Excel vigente con la referencia **Reporte!F21**. Puedes continuar con «¿En qué celda?». Si varias filas tienen el mismo importe, incluye el valor y la celda en tu pregunta para elegir la fila.

La guía integrada (**Isa · Guía del caso**) está activa por defecto con el arranque normal y **basta para desarrollar, probar la app y ejecutar todas las pruebas**: no hace falta GPU ni modelo local para contribuir.

#### Opción con Qwen local (opcional, no necesaria para contribuir)

Para probar el modo generativo (**Isa · IA local**), inicia un servidor local con API compatible con OpenAI en `127.0.0.1`. Hasta ahora esta opción solo se ha comprobado en macOS (Apple Silicon) con `oMLX`; `backend/isa.py` espera respuesta JSON estricta en `12` segundos (`timeout=12`) y envía `"chat_template_kwargs": {"enable_thinking": False}` específico de Qwen (otros modelos pequeños o servidores fuera de Mac siguen pendientes de prueba en el [issue #9](https://github.com/juanfers1/renta-clara/issues/9)).

```sh
# Apple Silicon únicamente (macOS · comando verificado):
omlx serve --model-dir /ruta/a/modelos --host 127.0.0.1 --port 8915 --headless --no-cache
.venv/bin/python backend/server.py --port 4190 --data-dir "$rc_demo_dir" \
  --guide-port 8915 --guide-model Qwen3.8-27B-oQ4

# Linux o WSL 2 sin Mac (llama.cpp · comando por validar en #9):
llama-server --model /ruta/a/modelo.gguf --alias renta-clara-qwen --host 127.0.0.1 --port 8915
.venv/bin/python backend/server.py --port 4190 --data-dir "$rc_demo_dir" --guide-port 8915
```

Con `llama-server`, el alias `renta-clara-qwen` permite omitir `--guide-model`; en otros servidores indica en `--guide-model` el identificador que publique `/v1/models`. Si tu servidor local exige autenticación, pasa la clave al proceso mediante `RENTA_CLARA_GUIDE_API_KEY`.

**Isa · IA local** indica que Qwen interpretó la consulta y redactó la introducción. La app produce la explicación con los importes, estados, tarjetas de hechos y fuentes del expediente. Para dudas generales del proceso (RUT, firma electrónica, residencia fiscal, soportes de patrimonio, perfiles fuera del cálculo automático o presentación ante la DIAN), Isa consulta la biblioteca curada por año gravable en [fuentes de Isa](fuentes-isa.md) y cita la sección oficial de la DIAN y su fecha de revisión. El modelo recibe la pregunta con correos, números y enlaces enmascarados, además de banderas sanitizadas del estado del caso. El uso generativo se limita al modo de desarrollo. Si tarda demasiado o la respuesta queda fuera del formato admitido, **Isa · Guía del caso** muestra la explicación integrada.

La sugerida y los borradores de un contador se revisan con orientación y los soportes disponibles. Esta versión lee el Excel de exógena y los certificados compatibles. El trámite oficial se completa en la DIAN; Isa no confirma soportes ni radica declaraciones desde la conversación.

## Comprobación de esta versión

En la revisión de continuidad de Isa del 14 de noviembre de 2026 se comprobaron en navegador la carga y confirmación de dos certificados, las preguntas de seguimiento, los errores y reintentos, las fuentes con retorno de foco y las vistas a 1440, 390 y 320 px con insumos sintéticos y la guía integrada. En la comprobación en navegador sobre la revisión previa con el caso sintético `1000000001` / `2025`, **Antes de firmar** completó sin errores de consola ni desbordamiento horizontal a 1440, 390 y 320 px el borrador de ejemplo, la selección de hechos, el hallazgo de «2 cifras coinciden · 2 no coinciden» (incluida la diferencia de `$ 800.000` en retenciones atribuible a `Nube Ejemplo SAS`), la apertura y cierre del visor PDF de `Empleo 2 · página 1` sin perder el estado, la copia del mensaje y la edición con «Cambiar las cifras».

Tras incorporar la biblioteca DIAN 2025, las tarjetas de hechos («Recibido/Reportado» para Exógena disponible y constancia PDF sin comprobar), las citas oficiales, las correcciones de revisión de la guía local, el ajuste de etapa para Isa en `antes-de-firmar`, la lectura temporal del Formulario 210 y la disciplina estricta de campos vacíos en el borrador base (`29`, `30`, `31`, `133` y `casilla 28` / `299`), la suite automatizada suma **163 pruebas de backend** (`161` aprobadas y `2` omitidas sin `RC_TEST_WORKER_SOCKET` activo: `test_container_blocks_host_network_and_caps_resident_memory` y `test_https_encrypted_backup_recovery_and_case_erasure`) y **64 pruebas de frontend** (`41` funcionales y `23` de prototipo). En navegador real (1440, 390 y 320 px, sin errores de consola ni página) con `Qwen3.8-27B-oQ4` (`omlx serve` + `RENTA_CLARA_GUIDE_API_KEY`) se verificaron en el hito previo el distintivo **Isa · IA local**, las tarjetas de hechos, las citas DIAN AG 2025 con fecha de revisión, la etapa de resultado en `antes-de-firmar`, la apertura del PDF de soporte, el rechazo sin mutación ante «Confirma mis certificados» y el respaldo automático a **Isa · Guía del caso** al detener Qwen. Queda pendiente contrastar la estimación con un profesional, evaluar la comparación con personas que delegan normalmente, probar las variantes de certificados fuera de tests en campo y realizar una observación directa de usuario (una corrida de desarrollo no sustituye la prueba con usuarios).

Los expedientes anteriores conservan sus archivos y confirmaciones. Si un certificado guardado con el lector anterior carece de ingresos brutos o aportes, se pueden transcribir los campos desde la página de origen o volver a cargar el PDF con el lector actualizado y confirmar la nueva versión.
