# Renta Clara

App local del Grupo 8 para entender y preparar la declaración de renta en Colombia. La versión actual guía un caso laboral de 2025 desde la Exógena y los certificados hasta una estimación explicada. Cada cifra puede rastrearse hasta su soporte. El cotejo bancario, la revisión compartida local y el archivo de una constancia son recorridos independientes.

El cálculo cubre una primera declaración de una persona residente fiscal en Colombia con uno o dos empleadores y dentro del perfil documentado. El resultado es preliminar y excluye sanciones e intereses. La presentación oficial se realiza en la DIAN. Para desarrollo y pruebas, usa las muestras sintéticas de `samples/`.

## Arrancar la app

Necesitas Git, Python 3.12 y Node.js 24 para las pruebas de interfaz. Los comandos están escritos para macOS o Linux. En Windows se puede usar WSL.

```sh
git clone https://github.com/juanfers1/renta-clara.git
cd renta-clara
python3.12 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
.venv/bin/python backend/server.py --port 4176
```

Abre [Renta Clara](http://127.0.0.1:4176/), crea una cuenta de prueba con un correo como `demo@example.test` y sigue la [guía de Mi año](docs/mi-anio.md). Usa la identificación ficticia **1000000001** y el año **2025**. Si quieres un entorno descartable, agrega `--data-dir "$(mktemp -d)"` al comando del servidor. El arranque normal guarda los expedientes en `var/renta-clara/`. La app y las pruebas funcionan con la guía integrada y sin GPU.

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
