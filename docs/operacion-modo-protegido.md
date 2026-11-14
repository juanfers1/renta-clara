# Renta Clara en modo protegido en macOS

El servidor protegido escucha en `127.0.0.1` mediante HTTPS. Requiere los tres controles al arrancar: un volumen APFS dentro de una imagen cifrada, el procesador aislado y un certificado TLS. La instalación de desarrollo conserva su directorio y su modo de arranque anterior. El modo protegido abre un almacén propio dentro del volumen.

## Preparar el procesador

Con Colima y Docker CLI instalados, crear un perfil dedicado. No habilitar carpetas compartidas, reenvío de puertos ni el agente SSH. Esta configuración arranca una máquina Linux independiente sin cambiar el contexto Docker activo.

```sh
colima start renta-clara --activate=false --template=false --ssh-config=false \
  --mount none --port-forwarder none --cpus 2 --memory 2 --disk 10 \
  --root-disk 10 --runtime docker --vm-type vz
docker --context colima-renta-clara build -t renta-clara-worker:local \
  -f backend/Worker.Dockerfile backend
```

Después de actualizar el código, vuelve a construir la imagen con el comando anterior antes de reiniciar el servidor protegido. El servidor comprueba que el lector de Exógena entregue el formato vigente antes de aceptar el resultado.

Cada tarea recibe un único PDF o XLSX por entrada estándar. El contenedor se ejecuta con usuario sin privilegios, raíz de solo lectura, sin red, sin montaje del anfitrión, sin registro de salida en Docker, con memoria de 512 MiB sin swap del contenedor, un núcleo, 32 procesos y 48 MiB de almacenamiento temporal en memoria. El servidor limita a dos tareas concurrentes y acota tiempo y tamaño de la respuesta. Un fallo de arranque o pérdida de Docker interrumpe la carga. El modo protegido carece de procesamiento de respaldo en el anfitrión. El socket de Docker sigue bajo control de la cuenta operadora y debe apuntar al perfil dedicado. [Parámetros de aislamiento de Docker](https://docs.docker.com/reference/cli/docker/container/run/).

## Crear el almacén y arrancar

Desde Terminal, con el entorno del proyecto preparado según el README:

```sh
umask 077
mkdir -p "$HOME/RentaClaraPrivado"
vault_dir="$HOME/RentaClaraPrivado"
.venv/bin/python backend/vault.py crear "$vault_dir/expedientes.sparseimage"
.venv/bin/python backend/vault.py abrir "$vault_dir/expedientes.sparseimage" "$vault_dir/abierto"
```

Deja libre la ruta `$vault_dir/abierto`. macOS crea ese directorio al montar el volumen y lo retira al desmontarlo. Si la ruta ya está ocupada, usa una ruta nueva.

El comando solicita una contraseña del volumen, separada de las contraseñas de la app. Guardar una copia de recuperación de la contraseña en un gestor o custodia fuera del volumen y verificar que abre la copia de seguridad. macOS solicita la contraseña cada vez que se monta con esta herramienta. Al desmontar el volumen, la imagen contiene cifrados SQLite, su diario, los soportes y sus vistas previas. Los procesos de la misma cuenta pueden leer el volumen mientras está montado. [Imágenes de disco cifradas en macOS](https://support.apple.com/en-euro/guide/disk-utility/dskutl11888/mac).

Para una prueba local controlada, generar una credencial TLS del servidor:

```sh
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 \
  -nodes -days 30 -subj '/CN=localhost' \
  -addext 'subjectAltName=DNS:localhost,IP:127.0.0.1' \
  -keyout "$vault_dir/abierto/tls.key" -out "$vault_dir/abierto/tls.crt"
.venv/bin/python backend/server.py --port 4176 \
  --vault-image "$vault_dir/expedientes.sparseimage" \
  --vault-mount "$vault_dir/abierto" \
  --worker-socket "$HOME/.colima/renta-clara/docker.sock" \
  --tls-cert "$vault_dir/abierto/tls.crt" --tls-key "$vault_dir/abierto/tls.key"
```

El certificado anterior se puede verificar en una prueba con `curl --cacert "$vault_dir/abierto/tls.crt" https://127.0.0.1:4176/api/auth/session`. Para un navegador, configurar confianza en el certificado aprobado por quien opera el equipo. Mantener la clave privada dentro del volumen y renovar el certificado antes del vencimiento. El servidor solo se enlaza a loopback, utiliza TLS 1.2 o posterior y marca la cookie de sesión `Secure`. Cada arranque protegido cierra sesiones anteriores. La revisión compartida sigue siendo entre cuentas de esta instalación local. Un despliegue en red pública requeriría una arquitectura y una operación diferentes.

## Recuperar una cuenta

La recuperación protegida se hace desde Terminal por quien administra y puede abrir el volumen. Con el servidor detenido y el volumen abierto:

```sh
.venv/bin/python backend/vault.py recuperar-cuenta "$vault_dir/expedientes.sparseimage" "$vault_dir/abierto"
```

Se pide el correo y se captura la nueva contraseña sin mostrarla. Se invalidan las sesiones y enlaces de esa cuenta. Este procedimiento requiere que quien opera el volumen compruebe la identidad de la persona antes de restablecer la cuenta. El volumen mismo se recupera con su contraseña custodiada.

## Copiar, restaurar y eliminar

Detener el servidor y desmontar el volumen con el comando de cierre. La copia requiere la imagen desmontada y crea un archivo nuevo después de verificar su SHA-256. Conserva el archivo de copia y la contraseña en lugares separados.

```sh
.venv/bin/python backend/vault.py cerrar "$vault_dir/expedientes.sparseimage" "$vault_dir/abierto"
.venv/bin/python backend/vault.py copiar "$vault_dir/expedientes.sparseimage" "$vault_dir/copia.sparseimage"
.venv/bin/python backend/vault.py restaurar "$vault_dir/copia.sparseimage" "$vault_dir/restaurado.sparseimage"
.venv/bin/python backend/vault.py abrir "$vault_dir/restaurado.sparseimage" "$vault_dir/abierto"
```

Verificar en la imagen restaurada el inicio de sesión, los soportes y los accesos compartidos antes de usarla como almacén principal. La copia representa su fecha de captura y puede recuperar accesos y expedientes eliminados después de esa fecha. El arranque protegido invalida las sesiones que venían en ella.

En **Resultado → Eliminar este caso**, el titular confirma escribiendo `ELIMINAR`. Se retiran del almacén activo los soportes, versiones, exógena, contexto, accesos y resultados de reintentos asociados. El servidor retoma la limpieza física pendiente al reiniciar. Quien administra el volumen debe aplicar el plazo de conservación acordado a las copias y las exportaciones. Las descargas y copias previas se administran en sus destinos. SQLite activa `secure_delete`; el borrado de un caso es lógico y no acredita eliminación forense de bloques, instantáneas o descargas.

## Retest

```sh
RC_TEST_WORKER_SOCKET="$HOME/.colima/renta-clara/docker.sock" \
  .venv/bin/python -m unittest discover -s backend -p 'test_*.py' -v
node --test functional/*.test.mjs prototype/*.test.mjs
```

La prueba protegida usa volúmenes y cuentas sintéticas, valida una restauración de extremo a extremo y provoca una salida por límite real de memoria. La revisión independiente debe repetir estas pruebas y ampliar los casos adversarios. El acceso de la aplicación al volumen depende del sistema operativo y de la custodia de la cuenta operadora. Los resultados de este recorrido no acreditan verificación profesional, cálculo de impuestos ni aptitud para un servicio público.
