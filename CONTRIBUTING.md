# Contribuir a Renta Clara

## Elegir una tarea

Revisa el [trabajo pendiente](docs/pendientes.md) y los [issues abiertos](https://github.com/juanfers1/renta-clara/issues). Elige una tarea con criterio de aceptación y anúnciala en el issue para evitar duplicar trabajo. Una persona implementa y otra del grupo comprueba el cambio. Mantén cada PR centrado en un problema.

## Qué necesitas según tu equipo

- **Windows requiere WSL 2:** hoy la app no corre en Windows nativo (`backend/extraction.py`, `backend/exogena_reader.py` y `backend/worker_entry.py` importan `resource` de Unix, dos tests de `backend/test_mvp.py` comprueban permisos POSIX y la guía usa `.venv/bin/python` y `mktemp`). Trabaja dentro de WSL 2 (Ubuntu/Linux); sigue el [paso a paso del README](README.md#windows-con-wsl-2-paso-a-paso) y la decisión documentada en [#8](https://github.com/juanfers1/renta-clara/issues/8).
- **Qwen es opcional:** no necesitas GPU ni servidor LLM local para contribuir. La guía integrada (**Isa · Guía del caso**) y las suites de CI cubren todo el flujo sin Qwen; la integración opcional con Qwen local (`Isa · IA local`) solo se ha verificado hasta ahora en Apple Silicon con `oMLX` (ver [#9](https://github.com/juanfers1/renta-clara/issues/9)).
- **Modo protegido solo en macOS (mantenedores):** las dos pruebas de `test_protected_mode` requieren Colima y `hdiutil` en macOS ([operación en modo protegido](docs/operacion-modo-protegido.md#retest)). Quienes contribuyen en Linux o WSL 2 pueden omitirlas; sin `RC_TEST_WORKER_SOCKET` la suite las salta y CI en Linux cubre todo el resto.

## De una rama al pull request

1. Actualiza `main` y crea una rama. Usa `feat/`, `fix/`, `test/` o `docs/` y un nombre corto.
2. Haz el cambio y ejecútalo por el flujo normal de la app. Sigue la [guía de pruebas](docs/pruebas.md) y añade una regresión si el cambio corrige un fallo que las pruebas actuales no detectan.
3. Revisa `git diff` y agrega archivos concretos. Usa mensajes como `fix: conserva la página del certificado`.
4. Sube la rama y abre un PR hacia `main`. Vincula el issue, explica qué cambia, qué verificaste y qué queda por verificar. Adjunta evidencias con datos sintéticos cuando cambie la interfaz.
5. Pide la revisión de otra persona. Integra por **Squash and merge** cuando las pruebas estén en verde y la revisión esté resuelta.

```sh
git switch main
git pull --ff-only
git switch -c fix/pagina-del-certificado
# Después de hacer y probar el cambio, agrega solo los archivos editados.
git status --short
git add -- backend/extraction.py backend/test_synthetic_corpus.py
git commit -m "fix: conserva la página del certificado"
git push -u origin fix/pagina-del-certificado
```

## Versiones

El proyecto arranca en `v0.8.0`, la base v8 de la demo. Usa versiones `MAJOR.MINOR.PATCH`: correcciones compatibles incrementan PATCH y mejoras compatibles incrementan MINOR. Si un cambio rompe formatos o flujos existentes, plantea la migración y el cambio de versión en el PR. Mientras el proyecto siga en `0.x`, acuerden explícitamente cada cambio incompatible.

Cuando un cambio merezca notas de versión, registra su efecto en **Sin publicar** en el [historial de cambios](CHANGELOG.md). Al publicar, mueve esas notas a la nueva versión, etiqueta el commit de `main` después de pasar las pruebas y crea la Release. Las correcciones a una versión publicada llevan una nueva etiqueta.

## Empezar un cambio con IA

Abre la carpeta del repositorio clonado en tu asistente y dale el número de issue. Puedes iniciar con este mensaje:

> Lee AGENTS.md, CONTRIBUTING.md y docs/pruebas.md. Voy a trabajar en el issue #N. Revisa qué hace hoy la app, encuentra los archivos relevantes y trabaja en una rama nueva. Usa sus criterios de aceptación y datos sintéticos. Al terminar, explica cómo probar el cambio, qué pruebas pasaron y qué queda pendiente para la revisión del PR.

## Datos, seguridad y cambios tributarios

- Usa cuentas `@example.test`, identificaciones ficticias y soportes generados. Antes de subir revisa los archivos preparados con `git diff --cached --name-only`. La carpeta `samples/` es para muestras sintéticas.
- Conserva la separación entre titular y revisor. Si el cambio toca autenticación, acceso, exportación o archivos, prueba con dos cuentas y ejerce también los enlaces directos.
- Si modificas un cálculo, incluye el año gravable, la fuente oficial, los supuestos y ejemplos con valor esperado. Contrasta los casos límite y pide revisión del cálculo antes de integrarlo.
- Un asistente de IA puede ayudar a implementar o probar. La persona que abre el PR comprueba sus resultados, cita las fuentes y describe las pruebas que ejecutó.
