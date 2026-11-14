# Renta Clara: revisión inicial y alcance para pruebas de seguridad

Fecha: 10 de noviembre de 2026. Esta es una revisión focalizada del prototipo local con información sintética. No es una certificación, una prueba de penetración independiente ni autorización para recibir datos tributarios reales.

## Hallazgos y cambios

1. **Expansión de entidades XML en Excel: reproducida y corregida para el lector.** En un libro sintético con una entidad XML se observó que el lector anterior la expandía cuando la protección opcional de `openpyxl` no estaba instalada. El procesamiento ahora exige `defusedxml` activo, falla de forma segura si no está disponible o se deshabilita, y rechaza el archivo de prueba manipulado. Se agregó una prueba mediante el servidor que comprueba que el libro no se guarda. [Documentación de seguridad de openpyxl](https://openpyxl.readthedocs.io/en/stable/index.html#security).
2. **Biblioteca PDF con avisos conocidos: actualizada.** `pypdf` estaba fijada en 6.10.0; por ejemplo, el aviso [GHSA-x284-j5p8-9c5p](https://github.com/py-pdf/pypdf/security/advisories/GHSA-x284-j5p8-9c5p) afecta versiones anteriores a 6.10.2 y [GHSA-rfv5-695j-j993](https://github.com/py-pdf/pypdf/security/advisories/GHSA-rfv5-695j-j993) a versiones anteriores a 7.0.0. Se actualizó a 7.0.1 y se adaptó la prueba de PDF activo. Los errores inesperados del lector PDF y Excel devuelven mensajes genéricos, no detalles del analizador.
3. **Variantes de nombres en contenido activo de Excel: endurecidas.** Se rechazan, sin distinguir mayúsculas, rutas conocidas de macros, objetos incrustados, ActiveX, conexiones y enlaces externos. Esto no certifica que un archivo descargado sea inocuo: el original sigue siendo contenido no confiable y no se analiza con antivirus.

## Pruebas efectuadas

- Comprobaciones HTTP con cuentas ficticias y bases temporales: separación de casos, archivos, imágenes, versiones, informes, ZIP, exógena y acceso concedido o revocado; mutaciones indebidas; autenticación y revalidación de sesión; solicitudes con origen externo, host incorrecto y token CSRF incorrecto.
- Revisión de cabeceras `no-store`, `nosniff`, CSP y atributos `HttpOnly` y `SameSite=Strict`; el servidor local usa HTTP y no afirma tener protección `Secure`, HSTS o TLS.
- HTML del informe: etiqueta de caso sintética con contenido HTML se representa escapada. Esto prueba el caso indicado, no toda la superficie XSS ni todos los navegadores.
- Cargas sintéticas: XML con entidad, macros con nombre en mayúsculas/minúsculas, datos ilegibles, PDFs cifrados o con acciones, límites de tamaño, transcripciones y reintentos. Se comprobó que el Excel con XML manipulado no se guarda. Las pruebas automáticas no prueban malware real ni hacen fuzzing exhaustivo.
- Escaneo `pip-audit` de las dependencias resueltas y del entorno `.venv` creado con Python 3.12; tras actualizar también `pip`, no se reportaron vulnerabilidades conocidas en ese inventario durante esta revisión. Esto no garantiza que no haya otras vulnerabilidades o que futuras instalaciones de dependencias transitivas sean idénticas.
- La batería final pasó con **86 pruebas Python y 45 pruebas JavaScript**. Las cinco pruebas HTTP específicas de seguridad y las pruebas de entidades XML están incluidas en esas cifras. Los datos del usuario y su sesión no se usaron en estas pruebas.

```sh
.venv/bin/python -m unittest discover -s backend -p 'test_*.py' -q
node --test functional/recovery.test.mjs prototype/model.test.mjs prototype/journey.test.mjs prototype/identity-art.test.mjs prototype/review-presentation.test.mjs
```

## Bloqueos antes de información real

- La aplicación guarda PDFs, Excel, notas y datos de cuenta en el equipo local sin cifrado específico de aplicación; los permisos del sistema no aíslan a procesos del mismo usuario. Un ZIP exportado contiene información sensible. No está definido ni probado el ciclo de retención, eliminación verificable, copias de seguridad y restauración. SQLite/WAL, copias y descargas pueden conservar datos después de borrar en la interfaz.
- No existe un despliegue preparado para Internet: el servidor de desarrollo escucha solo en loopback, usa HTTP local y no se ha validado TLS, gestión de sesiones para producción, observabilidad ni configuración de infraestructura. No exponer el puerto ni poner un túnel público sobre esta versión.
- Los procesos que analizan archivos tienen límites de tiempo y algunas restricciones, pero no están aislados por un sandbox de sistema operativo; el límite de memoria específico solo se aplica en Linux. No hay análisis de malware ni evaluación contra documentos hostiles amplios. No abrir los originales descargados sin tratar como no confiables.
- La recuperación escribe tokens en un buzón local de desarrollo y no usa correo verificado. La identidad profesional de quien recibe acceso al caso no se comprueba. Se requiere un diseño seguro de recuperación, separación de funciones y controles operativos antes del piloto.
- No se han realizado pentest independiente, modelado formal de amenazas, revisión completa de XSS/CSRF, fuzzing intensivo, pruebas de carga, disponibilidad, recuperación ante fallos de disco o análisis forense de borrado. No se ha medido la seguridad en dispositivos reales ni se han auditado todos los componentes transitivos de ejecución nativa.

## Encargo para heavy testing independiente

**Entorno:** copia aislada del código, Python 3.11+, dependencias del proyecto y carpeta de datos temporal propia; solo cuentas, datos y documentos ficticios. No usar ni copiar la carpeta `var/`, cuentas, correos, documentos ni sesiones de la persona usuaria. No exponer el servidor a la red. Arranque ilustrativo:

```sh
.venv/bin/python backend/server.py --port 4187 --data-dir /tmp/renta-clara-pentest
```

**Recorridos prioritarios:**

1. Modelar amenazas y fronteras: dueño, segunda cuenta, revisor invitado, revisor revocado, usuario anónimo y proceso local. Examinar creación de sesiones, cookies, CSRF, expiración, logout, recuperación y fuerza bruta.
2. Probar control de acceso directo y horizontal sobre cada identificador y versión de caso, PDF, imagen de página, Excel, informe, ZIP, notas y operaciones; repetir durante concesión, revocación, eliminación y reintentos concurrentes.
3. Revisar el procesamiento de PDF/XLSX con corpus generado y fuzzing controlado: entidades, archivos XML complejos, ZIP bomb, imágenes desproporcionadas, objetos activos, macros, relaciones externas, fórmulas, entrada truncada y fallos de proceso. Medir CPU, memoria y limpieza de archivos temporales.
4. Buscar inyección almacenada y reflejada en la app, reportes HTML, nombres de archivo, datos de PDF/Excel, solicitudes y notas; evaluar CSP, aislamiento de origen y navegadores. Abrir archivos maliciosos solo en un entorno de análisis desechable y aislado.
5. Examinar cifrado y permisos de archivos y bases, WAL, directorios temporales, cachés, copias, recuperación de contraseñas y persistencia tras borrar. Verificar redacción y salida de errores, logs y trazas sin datos reales.
6. Verificar concurrencia, retransmisiones, caducidad durante procesamiento, abortos, saturación, reinicios, corte de energía simulado, disco lleno y coherencia de exportaciones. Ejecutar pruebas de carga únicamente dentro de la copia aislada.
7. Entregar informe con severidad, riesgo, evidencia sintética reproducible, versión probada, corrección y resultado del retest. Clasificar cada hallazgo como confirmado o hipótesis, registrar exclusiones y no declarar aptitud para datos reales solo porque pasen las pruebas automáticas.
