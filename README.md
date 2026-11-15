# Renta Clara

App local del Grupo 8 para entender y preparar la declaración de renta en Colombia. La versión actual guía un caso laboral de 2025 desde la Exógena y los certificados hasta una estimación explicada. Cada cifra puede rastrearse hasta su soporte. El cotejo bancario, la revisión compartida local y el archivo de una constancia son recorridos independientes.

El cálculo cubre una primera declaración de una persona residente fiscal en Colombia con uno o dos empleadores y dentro del perfil documentado. El resultado es preliminar y excluye sanciones e intereses. La presentación oficial se realiza en la DIAN. Para desarrollo y pruebas, usa las muestras sintéticas de `samples/`.

## Arrancar la app

Necesitas Git, Python 3.12 y Node.js 24 para las pruebas de interfaz. Los comandos están escritos para macOS o Linux; en Windows requieren **WSL 2** (Ubuntu/Linux).

```sh
git clone https://github.com/juanfers1/renta-clara.git
cd renta-clara
python3.12 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
.venv/bin/python backend/server.py --port 4176
```

Abre [Renta Clara](http://127.0.0.1:4176/), crea una cuenta de prueba con un correo como `demo@example.test` y sigue la [guía de Mi año](docs/mi-anio.md). Usa la identificación ficticia **1000000001** y el año **2025**. Si quieres un entorno descartable, agrega `--data-dir "$(mktemp -d)"` al comando del servidor. El arranque normal guarda los expedientes en `var/renta-clara/`.

### Windows con WSL 2 (paso a paso)

La opción soportada hoy en Windows es **WSL 2**. Windows nativo sigue sin soporte (ver [#8](https://github.com/juanfers1/renta-clara/issues/8)).

1. Instala WSL 2 con Ubuntu desde PowerShell (Administrador):
   ```powershell
   wsl --install -d Ubuntu
   ```
2. Reinicia Windows, abre Ubuntu y crea tu usuario Linux.
3. Dentro de Ubuntu, instala herramientas base:
   ```sh
   sudo apt update
   sudo apt install -y git python3.12 python3.12-venv curl
   ```
4. Instala Node.js 24 en WSL (con `nvm`):
   ```sh
   curl -fsSL https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.3/install.sh | bash
   . "$HOME/.nvm/nvm.sh"
   nvm install 24
   node -v
   ```
5. Clona y trabaja **dentro del sistema de archivos Linux** (`/home/<usuario>/...`), no en `/mnt/c/...`:
   ```sh
   cd ~
   git clone https://github.com/juanfers1/renta-clara.git
   cd renta-clara
   ```
6. Arranca la app:
   ```sh
   python3.12 -m venv .venv
   .venv/bin/python -m pip install -r backend/requirements.txt
   .venv/bin/python backend/server.py --port 4176
   ```
7. Verifica en [http://127.0.0.1:4176/](http://127.0.0.1:4176/) que puedas cargar un Excel y un PDF de `samples/` sin el error «no legible o no compatible».
8. Ejecuta las suites:
   ```sh
   .venv/bin/python -m unittest discover -s backend -p 'test_*.py' -v
   node --test functional/*.test.mjs prototype/*.test.mjs
   ```

### Qué necesitas según tu equipo

- **macOS y Linux:** funcionan de forma nativa. GitHub Actions ejecuta en Linux todas las pruebas unitarias y de API (salvo las dos del modo protegido).
- **Windows (WSL 2 obligatorio hoy):** la app **no funciona todavía en Windows nativo**. Los lectores de PDF y Excel (`backend/extraction.py`, `backend/exogena_reader.py` y `backend/worker_entry.py`) importan el módulo `resource` de Unix —por lo que todas las cargas fallan en Windows nativo—, dos pruebas de `backend/test_mvp.py` validan permisos POSIX y los comandos usan `.venv/bin/python` y `mktemp`. Trabaja dentro del sistema de archivos Linux de WSL 2 (ver [#8](https://github.com/juanfers1/renta-clara/issues/8)).
- **Qwen local es opcional:** la app, el recorrido en navegador y las suites funcionan sin GPU ni modelo local usando la guía integrada (**Isa · Guía del caso**). El modo generativo (`Isa · IA local`) es opcional y hasta ahora solo se ha probado con `oMLX` en Apple Silicon (ver [guía de Mi año](docs/mi-anio.md#probar-a-isa) y [#9](https://github.com/juanfers1/renta-clara/issues/9)).
- **Modo protegido solo en macOS (mantenedores):** la ejecución aislada con Colima y `.sparseimage` (`hdiutil`) es exclusiva de macOS y está pensada para mantenedores ([operación en modo protegido](docs/operacion-modo-protegido.md#retest)). Si contribuyes desde Linux o WSL 2, puedes omitir esos dos tests de `test_protected_mode` (se saltan automáticamente cuando no se define `RC_TEST_WORKER_SOCKET`).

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
