"""Run a parser in the dedicated local Linux VM without host mounts or network."""
import base64
import json
import os
import re
import selectors
import shutil
import stat
import subprocess
import time
from pathlib import Path
from uuid import uuid4

MAX_OUTPUT = 32 * 1024 * 1024


class WorkerUnavailable(Exception):
    """The configured isolation service could not be reached."""


def exchange(process, raw, timeout):
    """Read and write concurrently, limiting output even if the child is compromised."""
    deadline = time.monotonic() + timeout
    output = bytearray()
    remaining = memoryview(raw)
    with selectors.DefaultSelector() as ready:
        for stream, event in ((process.stdin, selectors.EVENT_WRITE), (process.stdout, selectors.EVENT_READ)):
            os.set_blocking(stream.fileno(), False)
            ready.register(stream, event)
        while ready.get_map():
            left = deadline - time.monotonic()
            if left <= 0 or not (events := ready.select(left)):
                raise subprocess.TimeoutExpired(process.args, timeout)
            for key, event in events:
                if event == selectors.EVENT_WRITE:
                    try:
                        remaining = remaining[os.write(key.fd, remaining[:65536]):]
                    except BrokenPipeError:
                        remaining = remaining[:0]
                    if not remaining:
                        ready.unregister(key.fileobj)
                        process.stdin.close()
                else:
                    chunk = os.read(key.fd, 65536)
                    if not chunk:
                        ready.unregister(key.fileobj)
                    output.extend(chunk)
                    if len(output) > MAX_OUTPUT:
                        raise ValueError("La salida del documento superó el límite de procesamiento.")
    process.wait(timeout=max(0, deadline - time.monotonic()))
    return output


class IsolatedWorker:
    def __init__(self, socket, image):
        binary = shutil.which("docker")
        socket = Path(socket).expanduser().resolve(strict=True)
        if not binary or not stat.S_ISSOCK(socket.stat().st_mode):
            raise WorkerUnavailable("El procesador aislado requiere el socket local de Docker.")
        self.command = [binary, "--host", f"unix://{socket}"]
        self.environment = {"PATH": os.defpath, "HOME": str(Path.home())}
        try:
            limits = self.control("info", "--format", "{{.OSType}} {{.MemoryLimit}} {{.SwapLimit}} {{.PidsLimit}}")
            image_id = self.control("image", "inspect", "--format", "{{.Id}}", image)
        except (OSError, subprocess.SubprocessError) as error:
            raise WorkerUnavailable("Inicia la máquina aislada y construye su imagen de procesamiento.") from error
        if limits != "linux true true true" or not re.fullmatch(r"sha256:[0-9a-f]{64}", image_id):
            raise WorkerUnavailable("El procesador requiere Linux con límites de memoria, swap y procesos.")
        self.image = image_id

    def control(self, *args):
        return subprocess.run([*self.command, *args], check=True, capture_output=True, text=True,
                              timeout=8, env=self.environment).stdout.strip()

    def flags(self, name):
        return ["run", "--rm", "--interactive", "--pull", "never", "--name", name,
                "--network", "none", "--read-only", "--cap-drop", "ALL",
                "--security-opt", "no-new-privileges=true", "--user", "65534:65534",
                "--memory", "512m", "--memory-swap", "512m", "--cpus", "1",
                "--pids-limit", "32", "--ulimit", "core=0:0", "--log-driver", "none",
                "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=48m,mode=1777"]

    def run(self, kind, raw, directory=None):
        name = "renta-clara-" + uuid4().hex
        try:
            with subprocess.Popen([*self.command, *self.flags(name), self.image, kind],
                                  env=self.environment, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL) as process:
                try:
                    output = exchange(process, raw, timeout=35)
                finally:
                    if process.poll() is None:
                        process.kill()
                        process.wait()
                if process.returncode == 125:
                    raise WorkerUnavailable("El procesador aislado no está disponible. Vuelve a iniciarlo.")
                payload = json.loads(output)
                if not isinstance(payload, dict):
                    raise ValueError("Respuesta del procesador no válida.")
                if process.returncode or "error" in payload:
                    error = payload.get("error")
                    raise ValueError(error[:220] if isinstance(error, str) else "El documento superó los límites de procesamiento.")
                result = payload["result"]
                if not isinstance(result, dict):
                    raise ValueError("Respuesta del procesador no válida.")
                if directory is not None:
                    images = payload["images"]
                    if not isinstance(images, list) or not 1 <= len(images) == len(result["pages"]) <= 20:
                        raise ValueError("Vistas previas incompletas.")
                    for index, image in enumerate(images, 1):
                        png = base64.b64decode(image, validate=True)
                        if not png.startswith(b"\x89PNG\r\n\x1a\n"):
                            raise ValueError("Vista previa no válida.")
                        (directory / f"{index}.png").write_bytes(png)
                return result
        except (json.JSONDecodeError, UnicodeError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
            raise ValueError("El documento no es legible o superó los límites de procesamiento.") from error
        finally:
            # On timeout the CLI can die before the container exits.
            if "process" in locals() and process.returncode != 0:
                try:
                    self.control("rm", "--force", name)
                except (OSError, subprocess.SubprocessError):
                    pass
