"""Opt-in macOS integration checks. Use the dedicated Colima socket and synthetic data."""
import base64
import io
import os
import secrets
import selectors
import ssl
import subprocess
import sys
import tempfile
import unittest
import urllib.request
from contextlib import contextmanager
from http.cookiejar import CookieJar
from pathlib import Path

from openpyxl import Workbook
from test_mvp import ROOT, Client
from vault import attach, copy_locked, create, detach, file_digest, is_encrypted, reset_account
from worker import IsolatedWorker

SOCKET = os.environ.get("RC_TEST_WORKER_SOCKET")
IMAGE = "renta-clara-worker:local"
PASSWORD = "Long-local-test-password-2026"


@unittest.skipUnless(sys.platform == "darwin" and SOCKET, "Requiere macOS y RC_TEST_WORKER_SOCKET")
class ProtectedModeTests(unittest.TestCase):
    @contextmanager
    def server(self, image, mount, cert, key):
        args = [sys.executable, ROOT / "backend/server.py", "--port", "0", "--vault-image", image,
                "--vault-mount", mount, "--worker-socket", SOCKET, "--tls-cert", cert, "--tls-key", key]
        with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as process:
            try:
                with selectors.DefaultSelector() as ready:
                    ready.register(process.stdout, selectors.EVENT_READ)
                    self.assertTrue(ready.select(20), "El arranque protegido agotó el tiempo.")
                line = process.stdout.readline()
                if not line and process.poll() is not None:
                    self.fail(process.stderr.read())
                self.assertIn("modo protegido", line)
                yield line.strip().split("https://127.0.0.1:")[1]
            finally:
                if process.poll() is None:
                    process.terminate()
                process.wait(timeout=45)

    def client(self, port, cert):
        client = Client(port)
        client.base = f"https://127.0.0.1:{port}"
        client.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()),
                                                    urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=str(cert))))
        return client

    def test_container_blocks_host_network_and_caps_resident_memory(self):
        worker = IsolatedWorker(SOCKET, IMAGE)
        probe = """import os, socket
assert os.getuid() == 65534
assert sorted(os.listdir('/sys/class/net')) == ['lo']
assert not os.path.exists('/var/run/docker.sock')
assert not os.path.exists('/Users')
assert open('/sys/fs/cgroup/memory.max').read().strip() == '536870912'
assert open('/sys/fs/cgroup/memory.swap.max').read().strip() == '0'
assert open('/sys/fs/cgroup/pids.max').read().strip() == '32'
try:
    open('/app/host-write-check', 'w')
except OSError:
    pass
else:
    raise AssertionError('filesystem writable')
"""
        def run(code):
            command = worker.flags("rc-probe-" + secrets.token_hex(6))
            return subprocess.run([*worker.command, *command, "--entrypoint", "python", worker.image, "-c", code],
                                  env=worker.environment, capture_output=True, timeout=35)
        self.assertEqual(run(probe).returncode, 0)
        memory = run("blocks=[]\nfor i in range(650): blocks.append(bytearray(b'x' * (1024*1024)))")
        self.assertEqual(memory.returncode, 137, memory.stderr)

    def test_https_encrypted_backup_recovery_and_case_erasure(self):
        os.umask(0o077)
        with tempfile.TemporaryDirectory(prefix="rc-protected-test-") as d:
            root = Path(d)
            image, backup, restored = (root / f"{name}.sparseimage" for name in ("active", "backup", "restored"))
            mount, cert, key = root / "mount", root / "tls.crt", root / "tls.key"
            secret = secrets.token_urlsafe(32).encode() + b"\0"
            subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
                            "-nodes", "-days", "1", "-subj", "/CN=localhost",
                            "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1", "-keyout", key, "-out", cert],
                           check=True, capture_output=True)
            create(image, secret, size="256m")
            self.assertTrue(is_encrypted(image))
            with self.assertRaises(ValueError):
                attach(image, mount, b"incorrect-password\0")
            data = attach(image, mount, secret)
            try:
                with self.server(image, mount, cert, key) as port:
                    owner, reviewer = self.client(port, cert), self.client(port, cert)
                    status, signed_in, headers = owner.request("/api/auth/register", {"email": "owner@example.test", "password": PASSWORD})
                    self.assertEqual(status, 200, signed_in)
                    self.assertIn("; Secure", headers["Set-Cookie"])
                    owner.csrf = signed_in["csrf"]
                    self.assertEqual(owner.request("/api/cases", {}, {"Origin": f"http://127.0.0.1:{port}"})[0], 403)
                    self.assertEqual(owner.request("/api/auth/forgot", {"email": "owner@example.test"})[0], 422)
                    self.assertFalse((data / "mail-development").exists())
                    reviewer.register("reviewer@example.test")
                    status, result, _ = owner.request("/api/cases", {
                        "identity": "1000000001", "year": "2025", "label": "Expediente sintético aislado", "workflow": "exogena",
                    })
                    self.assertEqual(status, 201, result)
                    case = "/api/cases/" + result["id"]
                    status, doc, _ = owner.upload(result["id"], "bank")
                    self.assertEqual(status, 201, doc)
                    file_route = "/api/documents/" + doc["id"]
                    self.assertTrue(owner.request(file_route + "/page/1")[1].startswith(b"\x89PNG"))
                    bank = owner.request(case)[1]["documents"][0]
                    fields = {k: {"value": v["raw"], "page": v["page"], "reason": ""} for k, v in bank["extracted"]["fields"].items()}
                    self.assertEqual(owner.request(file_route + "/confirm", {"fields": fields})[0], 200)
                    book = Workbook()
                    ws = book.active
                    ws.title = "Reporte"
                    for cell, value in {
                        "A4": "Año al que se refiere la consulta:", "C4": "2025", "A7": "Identificación:", "C7": "1000000001",
                        "A14": "NIT", "B14": "Nombre / Razón Social", "E14": "Detalle", "F14": "Valor",
                        "H14": "Uso en la declaración sugerida", "I14": "Información adicional",
                        "A20": "900000001", "E20": "Saldo cuentas bancarias (Titular Principal)", "F20": 42805000,
                        "H20": "Casilla 29 (ejemplo)", "I20": "Número de Cuenta / Documento: 8000003812",
                    }.items():
                        ws[cell] = value
                    raw = io.BytesIO()
                    book.save(raw)
                    status, excel, _ = owner.request(case + "/exogena", {"save": True, "name": "synthetic.xlsx", "base64": base64.b64encode(raw.getvalue()).decode()})
                    self.assertEqual(status, 201, excel)
                    self.assertEqual(owner.request(case + "/exogena-confirm", {
                        "report_id": excel["id"], "row_number": 20, "expected_confirmation": 0, "ack": True,
                    })[0], 200)
                    cotejo = owner.request(case)[1]["exogena_comparison"]
                    self.assertTrue(cotejo["comparable"])
                    self.assertEqual((cotejo["difference"], cotejo["issuer_page"], cotejo["usage_cell"]), ("4500000", 1, "H20"))
                    self.assertEqual(owner.request(case + "/annual-profile", {"employments": "one"})[0], 200)
                    status, labor, _ = owner.upload(result["id"], "employment_first", (ROOT / "samples/empleo-1-sintetico.pdf").read_bytes())
                    self.assertEqual(status, 201, labor)
                    certificate = owner.request(case)[1]["annual"]["certificates"][0]
                    fields = {k: {"value": v["raw"], "page": v["page"], "reason": ""} for k, v in certificate["extracted"]["fields"].items()}
                    labor_file = "/api/documents/" + labor["id"]
                    self.assertEqual(owner.request(labor_file + "/confirm", {"fields": fields})[0], 200)
                    self.assertEqual(owner.request(case)[1]["annual"]["totals"]["wages"], "3840000000")
                    proof = base64.b64encode((ROOT / "samples/constancia-sintetica.pdf").read_bytes()).decode()
                    status, receipt, _ = owner.request(case + "/upload", {
                        "kind": "filing_receipt", "name": "constancia-sintetica.pdf", "base64": proof, "ack_receipt": True,
                    })
                    self.assertEqual(status, 201, receipt)
                    receipt_file = "/api/documents/" + receipt["id"]
                    self.assertTrue(owner.request(receipt_file + "/page/1")[1].startswith(b"\x89PNG"))
                    self.assertEqual(owner.request(case + "/access", {"email": "reviewer@example.test", "ack_access": True})[0], 201)
                    self.assertEqual(reviewer.request(labor_file + "/page/1")[0], 404)
                    self.assertEqual(reviewer.request(receipt_file + "/file")[0], 404)
                    self.assertEqual(reviewer.request(case + "/erase", {"confirm": "ELIMINAR"})[0], 404)
                    with self.assertRaises(ValueError):
                        copy_locked(image, backup)
            finally:
                detach(image, mount)
            copy_locked(image, backup)
            self.assertEqual(file_digest(image), file_digest(backup))
            copy_locked(backup, restored)
            restored_data = attach(restored, mount, secret)
            try:
                new_password = "New-local-test-password-2026"
                reset_account(restored, mount, "owner@example.test", new_password)
                with self.server(restored, mount, cert, key) as port:
                    owner = self.client(port, cert)
                    self.assertEqual(owner.request("/api/auth/login", {"email": "owner@example.test", "password": PASSWORD})[0], 422)
                    status, signed_in, _ = owner.request("/api/auth/login", {"email": "owner@example.test", "password": new_password})
                    self.assertEqual(status, 200, signed_in)
                    owner.csrf = signed_in["csrf"]
                    self.assertEqual(owner.request(case)[1]["case"]["label"], "Expediente sintético aislado")
                    self.assertEqual(owner.request(case)[1]["exogena_comparison"], cotejo)
                    self.assertEqual(owner.request(case)[1]["annual"]["totals"]["wages"], "3840000000")
                    self.assertEqual(owner.request(case)[1]["annual"]["receipt"]["id"], receipt["id"])
                    self.assertEqual(owner.request(file_route + "/file")[1], (ROOT / "samples/bank.pdf").read_bytes())
                    self.assertEqual(owner.request("/api/exogena/" + excel["id"] + "/file")[1], raw.getvalue())
                    self.assertEqual(owner.request(case + "/erase", {"confirm": "eliminar"})[0], 422)
                    self.assertEqual(owner.request(case + "/erase", {"confirm": "ELIMINAR"})[1], {"ok": True, "cleanup_pending": False})
                    self.assertEqual(owner.request(case)[0], 404)
                    self.assertEqual(owner.request(file_route + "/file")[0], 404)
                    self.assertEqual(owner.request(labor_file + "/file")[0], 404)
                    self.assertEqual(owner.request(receipt_file + "/file")[0], 404)
                    self.assertEqual(owner.request("/api/exogena/" + excel["id"] + "/file")[0], 404)
                    self.assertFalse((restored_data / "files" / doc["id"]).exists())
                    self.assertFalse((restored_data / "files" / labor["id"]).exists())
                    self.assertFalse((restored_data / "files" / receipt["id"]).exists())
            finally:
                detach(restored, mount)
