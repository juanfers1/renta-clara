# Respuesta a la auditoría independiente

Se revisó el informe de 15 hallazgos y se comparó la copia del evaluador con el proyecto principal. Los cambios de este documento se aplicaron al **proyecto principal**; la copia del evaluador no se sobrescribió. No se utilizaron documentos ni cuentas reales.

## Decisiones de producto

- **Vigencia de preparación:** se mantiene la invalidación conservadora cuando cambia la exógena o un soporte. La propuesta anterior no se borra: queda como evidencia anterior. La interfaz explica que debe revisarse y guardarse una nueva propuesta; ofrece un botón para ir a esa acción sin copiar ni aprobar texto automáticamente.
- **Aclaraciones:** el titular elige explícitamente una solicitud y guarda una respuesta vinculada a ella. El estado pasa a «Aclaración respondida · pendiente de revisión». No se presenta como aprobación. Una solicitud asociada a soportes anteriores o un acceso revocado no se reactiva con una respuesta nueva.
- **Exportación y acceso:** el manifiesto tiene campos seleccionados, sin la lista de accesos, correos de revisores, borradores de solicitud ni filas de exógena no seleccionadas. El Excel original completo ya no va en el ZIP y solo el titular puede descargarlo. La cuenta revisora recibe la fila confirmada y no las demás filas/versiones del Excel. Se anonimizan los correos de revisores en los informes y en la vista de otras personas revisoras. En el retest se restringió también el acceso del revisor a los PDF actuales: el titular conserva las versiones anteriores. Los PDF actuales completos sí se incluyen en el ZIP; los textos de notas y revisiones también se comparten y pueden contener datos personales escritos libremente.

## Correcciones adicionales comprobadas

- Se rechazan PDF cuyo grafo supera la profundidad admitida, en lugar de dejar de inspeccionarlos; se evita recorrer cíclicamente los mismos objetos y se rechazan acciones externas conocidas. Esto no sustituye un sandbox ni demuestra que se detecten todos los PDF peligrosos.
- Un reintento de carga PDF no devuelve éxito sobre una versión reemplazada o borrada; una ventana antigua no puede eliminar versiones nuevas. La eliminación avisa a otras pestañas.
- Se rechazan fórmulas en todas las columnas de las hojas XLSX, no solo en la columna de valores. Las cédulas con separación de miles válida se normalizan antes del cotejo. Explorar el Excel conserva el archivo seleccionado y se oculta la confirmación cuando el titular o el año no coinciden.
- Al restaurar el valor extraído original se descarta el motivo de una corrección anterior. Si se guardan varias propuestas para la misma evidencia, solo la última figura vigente; las anteriores quedan marcadas como sustituidas. Descartar formularios sin guardar descarta todos los formularios marcados, no solo el primero.
- Una nueva solicitud de recuperación invalida los tokens anteriores y retira los mensajes de desarrollo anteriores de esa misma cuenta; al usar el token se elimina su mensaje de desarrollo. El buzón sigue siendo una solución local de desarrollo: la limpieza no garantiza eliminación forense y los tokens vencidos no se depuran automáticamente en segundo plano.

## Límites y pendientes

No se afirman corregidos los 15 hallazgos ni se ha realizado un retest independiente. Siguen pendientes, entre otros, aislamiento y límites de memoria en macOS, almacenamiento cifrado y eliminación verificable, depuración automática de mensajes vencidos, protección de disponibilidad de autenticación, inventario de múltiples cuentas, formatos bancarios variados, pruebas de usabilidad y revisión exhaustiva de las fugas que podrían introducirse en textos o PDF compartidos. Las funciones de agente de IA mencionadas por el informe no se implementaron.

## Respuesta al retest independiente

- **RET-01:** las solicitudes anteriores conservan la marca de sustituidas después de una respuesta; una solicitud vigente conserva una etiqueta de pendiente aunque se haya añadido contexto. Cuando otra persona registra una conclusión, se muestra que existe, pero no se da por revisada la respuesta que aún debe atender quien hizo la solicitud. Esta es una decisión conservadora para no cerrar el seguimiento de una persona por la actuación de otra.
- **RET-02:** el revisor ve las propuestas sustituidas con esa etiqueta, recibe solamente los PDF actuales y no recibe la bitácora interna. Puede distinguir sus propios registros de los de otra persona sin recibir sus correos. No puede descargar ni consultar páginas de PDF reemplazados; el titular sí conserva ese acceso. Los textos de revisiones compartidas pueden contener datos identificativos escritos por sus autores.
- **RET-03:** el límite del grafo PDF se amplió a 64 niveles manteniendo el límite de objetos y el rechazo de acciones. Una muestra sintética etiquetada de ocho niveles se acepta y se rechazan acciones dentro de grafos anidados y ramas llamadas `/Parent`. Se mantuvo la inspección de esas ramas para no permitir que una clave con ese nombre oculte acciones. Esto no demuestra compatibilidad con todos los PDF etiquetados ni reemplaza el aislamiento del procesador.
- **RET-04/05:** el sistema explica cuando la exógena no tiene una fila del concepto de saldo bancario, y acepta cédulas correctamente agrupadas con puntos en creación de caso y lectura de PDF. El identificador de cuenta sigue exigiendo el número completo sin separadores.
- **SQLite:** las conexiones se cierran al salir del contexto y se activa `secure_delete` en cada conexión. Esta medida no equivale a cifrado ni garantiza la eliminación en WAL, copias, descargas o dispositivos de almacenamiento.

La validación posterior ejecutó **108 pruebas Python y 48 JavaScript** con datos ficticios. En el navegador se comprobó que, al registrar dos preguntas de un revisor y añadir contexto antes de responder, la primera aparece sustituida y la segunda pendiente. La conclusión de otro revisor y la restricción de versiones antiguas se verificaron mediante pruebas HTTP automatizadas. Este resultado aún requiere un nuevo retest independiente.

## Segundo retest: cierre explícito del seguimiento

El informe independiente verificó RET-01 a RET-05 y señaló un caso residual: cuando el titular responde a una aclaración en un caso no comparable, la persona revisora no podía dar por terminado el seguimiento sin registrar una conclusión acotada. Se añadió la acción explícita «Cerrar seguimiento de mi aclaración». Solo la cuenta que formuló una solicitud respondida y vigente puede cerrarla; una observación normal no lo hace. El cierre deja el caso en observaciones registradas o conserva las solicitudes pendientes de otras personas, no valida los importes, no aprueba la declaración y no requiere que los documentos sean comparables. El vínculo entre el cierre y la solicitud se conserva en el historial y el manifiesto.

Las pruebas sintéticas cubren casos no comparables, observaciones ordinarias, intentos de cerrar solicitudes ajenas, solicitudes de otras personas y cambio de evidencia. En el navegador se comprobó el cierre en un caso ficticio sin soportes y se observó «Observaciones registradas · declaración no presentada». Esta última modificación no ha recibido todavía un nuevo retest independiente. El cifrado en reposo, los límites de memoria en macOS y la protección de disponibilidad de autenticación continúan pendientes.

La prueba en navegador se realizó con cuentas y documentos sintéticos: la respuesta a una solicitud cambió el estado a pendiente de nueva revisión. La validación automatizada cubre además autorización, exportación y fuentes; no equivale a una prueba de seguridad independiente ni habilita un piloto con información tributaria real.

## Endurecimiento adicional del servidor local

- La autenticación ahora limita los intentos por operación y cuenta (o token de recuperación), además de mantener un techo global para todo el servidor. Un exceso devuelve 429 y una indicación de esperar; las claves internas no conservan correos en texto plano. El límite global sigue pudiendo afectar a todas las cuentas si se agota, y los límites se pierden al reiniciar: son una protección básica de disponibilidad local, no una defensa distribuida ni una solución definitiva contra bloqueo deliberado de cuentas.
- El servidor acepta hasta 32 conexiones simultáneas y cierra cabeceras incompletas tras 15 segundos; al llenarse, responde 503. No sustituye un proxy, protección contra denegación de servicio ni aislamiento de procesos.
- Al iniciar el servidor y al solicitar una recuperación, se eliminan los tokens vencidos y los archivos de desarrollo cuyo token coincide con ellos. Los archivos desconocidos se conservan. No es una limpieza periódica en segundo plano ni garantiza borrado forense; el buzón sigue sin enviar correos. Una interrupción o archivo ilegible puede requerir limpieza manual.

Siguen siendo bloqueos para pruebas con información real: cifrado en reposo con gestión de llaves y recuperación verificados; límites de memoria y aislamiento del procesamiento de documentos en macOS; despliegue seguro con TLS, copias y eliminación; y una evaluación independiente del conjunto. También faltan corpus de formatos bancarios variados y pruebas con usuarios reales. La revisión independiente de la acción de cierre de seguimiento aún está pendiente. No se ha incorporado IA ni se han procesado datos tributarios reales para estos cambios.

## Modo protegido para macOS

El modo protegido añade volumen APFS cifrado mediante la imagen AES-256 de macOS, verificación de montaje, custodia local de la contraseña, aislamiento en una máquina Linux con límites efectivos, HTTPS en loopback, recuperación de cuentas por el operador y copia cifrada en frío. El titular puede eliminar un expediente con sus versiones y accesos. Se mantienen por separado las copias y descargas según la política del operador. El [procedimiento de operación y retest](operacion-modo-protegido.md) detalla las garantías y el alcance.

Estas comprobaciones son internas y se ejecutan con datos sintéticos. La validación externa, el despliegue público y la investigación de usabilidad requieren sus propios entornos y participantes. El alcance tributario sigue acotado a comparar evidencia de un saldo individual.

## Tercer retest independiente y correcciones de la v6

El tercer retest verificó el modo protegido de la v5 y aprobó su uso en un piloto local controlado en macOS dentro del alcance del cotejo de una cuenta por expediente. El informe registró 119 pruebas de servidor, 49 de interfaz y cuatro comprobaciones adversarias aprobadas.

- **RET-V5-01.** El límite por cuenta de inicio de sesión se aplica a diez fallos en quince minutos. Los accesos exitosos se contabilizan solo en el límite general de 300 solicitudes de autenticación en quince minutos. La comprobación se repite antes de validar las credenciales para aplicar el límite también a las solicitudes concurrentes. Las demás rutas de autenticación conservan sus límites.
- **RET-V5-02.** La guía y el mensaje de error explican que macOS crea la ruta de montaje. Se mantiene el rechazo de rutas ocupadas.
