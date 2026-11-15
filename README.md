# Renta Clara

App local del Grupo 8 para entender y preparar la declaración de renta en Colombia. La versión actual guía un caso laboral de 2025 desde la Exógena y los certificados hasta una estimación explicada. Cada cifra puede rastrearse hasta su soporte. El cotejo bancario, la revisión compartida local y el archivo de una constancia son recorridos independientes.

El cálculo cubre una primera declaración de una persona residente fiscal en Colombia con uno o dos empleadores y dentro del perfil documentado. El resultado es preliminar y excluye sanciones e intereses. La presentación oficial se realiza en la DIAN. Para desarrollo y pruebas, usa las muestras sintéticas de `samples/`.

## Arrancar la app

Necesitas Git, Python 3.12 y Node.js 24 para las pruebas de interfaz. Los comandos están escritos para macOS o Linux; en Windows requieren **WSL 2** (Ubuntu/Linux). En Ubuntu o Debian instala antes `python3.12-venv`.

```sh
git clone https://github.com/juanfers1/renta-clara.git
cd renta-clara
python3.12 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
.venv/bin/python backend/server.py --port 4176
```

Abre [Renta Clara](http://127.0.0.1:4176/), crea una cuenta de prueba con un correo como `demo@example.test` y sigue la [guía de Mi año](docs/mi-anio.md). Usa la identificación ficticia **1000000001** y el año **2025**. Si quieres un entorno descartable, agrega `--data-dir "$(mktemp -d)"` al comando del servidor. El arranque normal guarda los expedientes en `var/renta-clara/`.

### Qué necesitas según tu equipo

- **macOS y Linux:** funcionan de forma nativa. GitHub Actions ejecuta en Linux todas las pruebas unitarias y de API (salvo las dos del modo protegido).
- **Windows (WSL 2 obligatorio hoy):** la app **no funciona todavía en Windows nativo**. Los lectores de PDF y Excel (`backend/extraction.py`, `backend/exogena_reader.py` y `backend/worker_entry.py`) importan el módulo `resource` de Unix —por lo que todas las cargas fallan en Windows nativo—, dos pruebas de `backend/test_mvp.py` validan permisos POSIX y los comandos usan `.venv/bin/python` y `mktemp`. Sigue [Windows con WSL 2, paso a paso](#windows-con-wsl-2-paso-a-paso) y trabaja dentro del sistema de archivos Linux de WSL 2 (ver [#8](https://github.com/juanfers1/renta-clara/issues/8)).
- **Qwen local es opcional:** la app, el recorrido en navegador y las suites funcionan sin GPU ni modelo local usando la guía integrada (**Isa · Guía del caso**). El modo generativo (`Isa · IA local`) es opcional y hasta ahora solo se ha probado con `oMLX` en Apple Silicon (ver [guía de Mi año](docs/mi-anio.md#probar-a-isa) y [#9](https://github.com/juanfers1/renta-clara/issues/9)).
- **Modo protegido solo en macOS (mantenedores):** la ejecución aislada con Colima y `.sparseimage` (`hdiutil`) es exclusiva de macOS y está pensada para mantenedores ([operación en modo protegido](docs/operacion-modo-protegido.md#retest)). Si contribuyes desde Linux o WSL 2, puedes omitir esos dos tests de `test_protected_mode` (se saltan automáticamente cuando no se define `RC_TEST_WORKER_SOCKET`).

### Windows con WSL 2, paso a paso

1. **Instala Ubuntu 24.04 en WSL 2.** Abre PowerShell como administrador, ejecuta el comando y reinicia el equipo. Necesitas Windows 11 o Windows 10 versión 2004 o posterior. Al terminar, abre **Ubuntu** desde el menú Inicio y crea tu usuario de Linux. Si el nombre de la distribución cambió, consúltalo con `wsl --list --online`. [Guía de Microsoft](https://learn.microsoft.com/windows/wsl/install)

   ```powershell
   wsl --install -d Ubuntu-24.04
   ```

2. **Prepara Ubuntu.** Dentro de la ventana de Ubuntu, instala Git y el paquete de entornos virtuales. Ubuntu 24.04 trae Python 3.12, pero sin ese paquete `python3.12 -m venv` se detiene con el aviso «install the python3-venv package».

   ```sh
   sudo apt update && sudo apt install -y python3.12-venv git
   ```

3. **Clona y arranca dentro de tu carpeta de Linux.** Usa `~` y evita `/mnt/c`: desde allí las herramientas de Linux trabajan más lento y los permisos de archivo de Windows pueden hacer fallar las pruebas.

   ```sh
   cd ~
   git clone https://github.com/juanfers1/renta-clara.git
   cd renta-clara
   python3.12 -m venv .venv
   .venv/bin/python -m pip install -r backend/requirements.txt
   .venv/bin/python backend/server.py --port 4176
   ```

4. **Abre la app.** En el navegador de Windows entra a [http://127.0.0.1:4176/](http://127.0.0.1:4176/) y sigue desde «crea una cuenta de prueba» en la sección anterior.

5. **Solo si vas a correr las pruebas de interfaz**, instala Node.js 24 desde [nodejs.org](https://nodejs.org/) o con `nvm`. El paquete `nodejs` de Ubuntu 24.04 es la versión 18.

Los pasos 2, 3 y 5 se comprobaron el 15 de noviembre de 2026 en un Ubuntu 24.04 limpio (contenedor arm64, con una copia exportada de `main` en lugar del clon): la instalación termina, la app arranca y pasan 163 pruebas de backend (2 omitidas, las del modo protegido) y 64 de frontend. Los pasos 1 y 4 y un equipo Windows real todavía están sin comprobar. Si los sigues, cuenta en [#8](https://github.com/juanfers1/renta-clara/issues/8) qué pasó.

El [demo ilustrado](http://127.0.0.1:4176/demo/#/inicio) funciona en el mismo servidor y guarda su progreso de demostración en el navegador. Para probar el cotejo sobre PDF y Excel, sigue la [guía del cotejo bancario](docs/exogena-experimento.md).

## Pruebas y trabajo en equipo

```sh
.venv/bin/python -m unittest discover -s backend -p 'test_*.py' -v
node --test functional/*.test.mjs prototype/*.test.mjs
```

GitHub Actions ejecuta ambas suites en cada pull request hacia `main` y en cada cambio integrado. Las pruebas del [modo protegido en macOS](docs/operacion-modo-protegido.md#retest) necesitan Colima y un volumen temporal cifrado.

| Para qué | Dónde empezar |
| --- | --- |
| Elegir una tarea y abrir un PR | [Cómo contribuir](CONTRIBUTING.md) · [Trabajo pendiente](docs/pendientes.md) |
| Orientar a un asistente de IA | [AGENTS.md](AGENTS.md) |
| Entender el código | [Arquitectura](docs/arquitectura.md) |
| Probar el recorrido en el navegador | [Guía de pruebas](docs/pruebas.md) |
| Revisar versiones y cambios | [CHANGELOG.md](CHANGELOG.md) |
| Reportar una falla de seguridad | [SECURITY.md](SECURITY.md) |
