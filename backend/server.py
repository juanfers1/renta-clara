"""Renta Clara local MVP. Public files are explicitly separated from private data."""
import argparse
import base64
import hashlib
import json
import mimetypes
import os
import re
import secrets
import shutil
import signal
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import ExitStack, nullcontext
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse
import annual
import isa
from extraction import ANNUAL_PRIVATE_KINDS, EMPLOYMENT_KINDS, EMPLOYMENT_SCHEMA, FILING_RECEIPT
from store import Store, uid, digest, money
from worker import IsolatedWorker, WorkerUnavailable

ROOT = Path(__file__).resolve().parent.parent
MAX_FILE = 10 * 1024 * 1024
workers = threading.BoundedSemaphore(2)
rate_lock = threading.Lock()
attempts = {}
AUTH_WINDOW = 900
AUTH_IDENTITY_LIMIT = 10
AUTH_GLOBAL_LIMIT = 300
AUTH_LOGIN = "/api/auth/login"


def _decode_pdf_payload(data):
    """Validate and decode a base64 PDF request body without touching disk."""
    name = str(data.get("name", ""))
    if not name.lower().endswith(".pdf") or not 1 <= len(name) <= 150 or any(ord(c) < 32 for c in name):
        raise ValueError("Solo archivos PDF, con nombre de hasta 150 caracteres.")
    try:
        raw = base64.b64decode(data.get("base64", ""), validate=True)
    except Exception:
        raise ValueError("Archivo no válido.")
    if not raw.startswith(b"%PDF-") or not 0 < len(raw) <= MAX_FILE:
        raise ValueError("Solo PDF válido de hasta 10 MiB.")
    return name, raw


class RateLimited(Exception):
    pass


def auth_identity_key(path, identity):
    return ("identity", digest(path + "\0" + identity.strip().lower()[:256]))


def cleanup_expired_resets(store, db):
    """Remove expired development messages only when their token matches the DB."""
    expired = {row["token"] for row in db.execute("SELECT token FROM resets WHERE expires<=?", (int(time.time()),))}
    if not expired:
        return
    inbox = store.root / "mail-development"
    if inbox.is_dir() and not inbox.is_symlink():
        for file in inbox.glob("*.json"):
            try:
                if file.is_symlink() or not file.is_file() or file.stat().st_size > 4096:
                    continue
                token = json.loads(file.read_text()).get("reset_token")
                if isinstance(token, str) and digest(token) in expired:
                    file.unlink()
            except OSError:
                # Keep the DB row for a future attempt if filesystem cleanup failed.
                return
            except (ValueError, TypeError, AttributeError):
                continue  # An unrelated malformed file is not ours to delete.
    db.executemany("DELETE FROM resets WHERE token=? AND expires<=?", ((token, int(time.time())) for token in expired))


def password_hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1, maxmem=64 * 1024 * 1024).hex()


class LocalServer(ThreadingHTTPServer):
    """Bound idle and simultaneous connections for the local development server."""
    daemon_threads = True
    header_timeout = 15

    def __init__(self, address, handler, *, tls=None, processor=None):
        self.connection_slots = threading.BoundedSemaphore(32)
        self.tls = tls
        self.scheme = "https" if tls else "http"
        self.processor = processor
        self.daemon_threads = not tls
        super().__init__(address, handler)

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(self.header_timeout)
        return connection, address

    def process_request(self, request, client_address):
        if not self.connection_slots.acquire(blocking=False):
            try:
                if not self.tls:
                    request.sendall(b"HTTP/1.1 503 Service Unavailable\r\nConnection: close\r\nContent-Length: 0\r\nRetry-After: 15\r\n\r\n")
            except OSError:
                pass
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.connection_slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            if self.tls:
                try:
                    request = self.tls.wrap_socket(request, server_side=True)
                except (OSError, ssl.SSLError):
                    self.shutdown_request(request)
                    return
            super().process_request_thread(request, client_address)
        finally:
            self.connection_slots.release()


class Handler(BaseHTTPRequestHandler):
    server_version = "RentaClaraLocal"

    def log_message(self, *_):
        pass  # Do not log identifiers, filenames, queries, PDF content or amounts.

    def clear_development_mail(self, email):
        inbox = self.server.store.root / "mail-development"
        if not inbox.is_dir() or inbox.is_symlink():
            return
        for file in inbox.glob("*.json"):
            try:
                if file.is_symlink() or not file.is_file() or file.stat().st_size > 4096:
                    continue
                if json.loads(file.read_text()).get("to") == email:
                    file.unlink()
            except (OSError, ValueError, TypeError, AttributeError):
                continue

    def send(self, status, content, content_type="application/json", headers=None):
        if not isinstance(content, bytes):
            content = json.dumps(content, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-src 'self'; frame-ancestors 'self'; object-src 'none'; base-uri 'none'; form-action 'self'")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(content)

    def body(self, max_length=14 * 1024 * 1024):
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 < length <= max_length:
            raise ValueError("Solicitud vacía o demasiado grande. Revisa los datos e inténtalo de nuevo.")
        try:
            self.connection.settimeout(15)
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise ValueError("Carga interrumpida. No se guardó el archivo; vuelve a seleccionarlo e intenta de nuevo.")
            data = json.loads(raw)
        except TimeoutError:
            raise ValueError("La carga se interrumpió o tardó demasiado. No se guardó el archivo; intenta de nuevo.")
        except (ValueError, UnicodeError):
            if len(raw) != length:
                raise ValueError("Carga interrumpida. No se guardó el archivo; vuelve a seleccionarlo e intenta de nuevo.")
            raise ValueError("Solicitud no válida.")
        if not isinstance(data, dict):
            raise ValueError("Solicitud no válida.")
        return data

    def session(self, db):
        jar = cookies.SimpleCookie()
        try:
            jar.load(self.headers.get("Cookie", ""))
        except cookies.CookieError:
            return None
        token = jar.get("rc_session")
        if not token:
            return None
        return db.execute("SELECT * FROM sessions WHERE token=? AND expires>?", (digest(token.value), int(time.time()))).fetchone()

    def require(self, db, writing=False):
        session = self.session(db)
        if not session:
            raise PermissionError("Inicia sesión para continuar.")
        if writing and not secrets.compare_digest(self.headers.get("X-CSRF-Token", ""), session["csrf"]):
            raise PermissionError("La sesión cambió. Actualiza la página e intenta de nuevo.")
        return session

    def login(self, db, user):
        token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        db.execute("INSERT INTO sessions VALUES(?,?,?,?)", (digest(token), user["id"], csrf, int(time.time()) + 28800))
        self.server.store.audit(db, user["id"], "sesion_iniciada", user["id"])
        return {"user": {"id": user["id"], "email": user["email"]}, "csrf": csrf}, {
            "Set-Cookie": self.session_cookie(token, 28800)}

    def session_cookie(self, token, age):
        secure = "; Secure" if self.server.tls else ""
        return f"rc_session={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={age}{secure}"

    def throttle(self, path, data):
        # This local server sees all clients as loopback. Keep a global ceiling,
        # but isolate normal account limits so one account cannot exhaust it alone.
        identity = str(data.get("token" if path.endswith("/reset") else "email", ""))
        key = auth_identity_key(path, identity)
        global_key = ("global", self.client_address[0])
        now = time.monotonic()
        with rate_lock:
            for old_key in list(attempts):
                attempts[old_key] = [t for t in attempts[old_key] if t > now - AUTH_WINDOW]
                if not attempts[old_key]:
                    del attempts[old_key]
            history, total = attempts.get(key, []), attempts.get(global_key, [])
            if len(history) >= AUTH_IDENTITY_LIMIT or len(total) >= AUTH_GLOBAL_LIMIT:
                raise RateLimited()
            if path != AUTH_LOGIN:
                attempts[key] = history + [now]
            attempts[global_key] = total + [now]

    def verify_login(self, email, password, user):
        key = auth_identity_key(AUTH_LOGIN, email)
        # BEGIN IMMEDIATE serializes credential checks, so concurrent requests
        # admitted by throttle() must recheck after earlier requests finish.
        with rate_lock:
            cutoff = time.monotonic() - AUTH_WINDOW
            if sum(stamp > cutoff for stamp in attempts.get(key, ())) >= AUTH_IDENTITY_LIMIT:
                raise RateLimited()
        if len(password) <= 128:
            salt = user["salt"] if user else "00" * 16
            candidate = password_hash(password, salt)
            if user and secrets.compare_digest(candidate, user["password"]):
                return
        with rate_lock:
            attempts.setdefault(key, []).append(time.monotonic())
        raise ValueError("Correo o contraseña no válidos.")

    def do_GET(self):
        self.handle_request(False)

    def do_POST(self):
        self.handle_request(True)

    def handle_request(self, writing):
        try:
            host = self.headers.get("Host", "")
            if host not in (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"):
                return self.send(403, {"error": "Origen no permitido."})
            if writing:
                origin = self.headers.get("Origin")
                if origin and origin != f"{self.server.scheme}://{host}":
                    return self.send(403, {"error": "Origen no permitido."})
                if self.headers.get("Sec-Fetch-Site") == "cross-site":
                    return self.send(403, {"error": "Origen no permitido."})
            path = unquote(urlparse(self.path).path)
            if ".." in Path(path).parts or "\x00" in path:
                raise LookupError("Recurso no disponible.")
            if not path.startswith("/api/"):
                if writing:
                    raise LookupError("Recurso no disponible.")
                return self.static(path)
            small = path.startswith("/api/auth/") or path.endswith(("/guide-question", "/annual-profile", "/annual-answers"))
            data = self.body(8192 if small else 14 * 1024 * 1024) if writing else None
            if writing and path in ("/api/auth/register", AUTH_LOGIN, "/api/auth/forgot", "/api/auth/reset"):
                self.throttle(path, data)
            # Export/read private bytes and deletion cannot race over the filesystem.
            file_operation = path.endswith(("/package", "/annual-package", "/delete", "/file", "/erase")) or "/page/" in path
            with self.server.store.file_lock if file_operation else nullcontext():
                with self.server.store.connect() as db:
                    result = self.api(db, path, data)
                if result and result[0] == 200 and path.endswith(("/erase", "/delete")) and writing:
                    result[1]["cleanup_pending"] = self.server.store.finish_file_deletions()
            if result is not None:
                self.send(*result)
        except (BrokenPipeError, ConnectionResetError):
            pass  # A lost response may follow a committed operation; retries use its key.
        except RateLimited:
            self.send(429, {"error": "Demasiados intentos. Espera 15 minutos y vuelve a intentarlo."}, headers={"Retry-After": "900"})
        except WorkerUnavailable:
            self.send(503, {"error": "El procesador aislado no está disponible. Reinícialo y vuelve a intentar la carga."})
        except PermissionError as error:
            self.send(401 if "Inicia sesión" in str(error) else 403, {"error": str(error)})
        except LookupError:
            self.send(404, {"error": "Recurso no disponible."})
        except (ValueError, TypeError, KeyError, OverflowError):
            # ValueError messages are our own validation, never parser tracebacks or payloads.
            error = sys.exception()
            message = str(error) if type(error) is ValueError and len(str(error)) < 230 else "Datos incompletos o no válidos."
            self.send(422, {"error": message})
        except Exception:
            self.send(500, {"error": "No pudimos completar esta operación. Intenta de nuevo."})

    def static(self, path):
        if path in ("/", "/index.html"):
            file = ROOT / "functional" / "index.html"
        elif path.startswith("/static/"):
            file = ROOT / "prototype" / path.removeprefix("/static/")
        elif path.startswith("/demo/"):
            file = ROOT / "prototype" / (path.removeprefix("/demo/") or "index.html")
        elif path in ("/mvp.js", "/mvp.css", "/preview.html", "/preview.js", "/contrast.html"):
            file = ROOT / "functional" / path[1:]
        elif re.fullmatch(r"/samples/(?:(?:draft|bank|empleo-[12]-sintetico|constancia-sintetica)\.pdf|exogena-mi-anio-sintetica\.xlsx)", path):
            file = ROOT / "samples" / Path(path).name
        else:
            raise LookupError()
        if not file.is_file() or file.is_symlink():
            raise LookupError()
        mime = "application/javascript" if file.suffix == ".mjs" else mimetypes.guess_type(file)[0] or "application/octet-stream"
        return self.send(200, file.read_bytes(), mime)

    def api(self, db, path, data):
        writing = data is not None
        upload = path.endswith(("/upload", "/exogena"))
        self.operation = None
        question_case = re.fullmatch(r"/api/cases/([a-f0-9]{32})/guide-question", path)
        if writing and question_case:
            return self.answer_guide(db, question_case[1], data)
        if not upload:
            # Read snapshots are consistent; mutations serialize their read/check/write.
            # Exports also write an audit event: reserve the writer before reading.
            db.execute("BEGIN IMMEDIATE" if writing or path.endswith(("/report", "/package", "/annual-package")) else "BEGIN")
        if writing and not path.startswith("/api/auth/"):
            session = self.require(db, True)
            # Authorization also applies to cached responses after access revocation.
            case_route = re.fullmatch(r"/api/cases/([a-f0-9]{32})(?:/(.*))?", path)
            doc_route = re.fullmatch(r"/api/documents/([a-f0-9]{32})/.*", path)
            if case_route:
                case_id, action = case_route.groups()
                if action == "reviews":
                    _, role, grant_id = self.server.store.read_case(db, session["user_id"], case_id)
                    if role != "reviewer":
                        raise ValueError("La revisión la registra otra cuenta con acceso explícito.")
                    if data.get("grant_id") != grant_id:
                        raise ValueError("El acceso cambió. Actualiza antes de guardar o reintentar esta revisión.")
                else:
                    self.server.store.own_case(db, session["user_id"], case_id)
            if doc_route:
                self.server.store.own_doc(db, session["user_id"], doc_route[1])
            # A temporary inspection must never enter the persistent retry cache.
            key = None if path.endswith("/erase") or (path.endswith("/exogena") and data.get("save") is not True) else data.get("operation_id")
            if key is not None:
                if not isinstance(key, str) or not re.fullmatch(r"[a-f0-9]{32}", key):
                    raise ValueError("Identificador de operación no válido.")
                fingerprint = digest(json.dumps(data, sort_keys=True, ensure_ascii=False))
                self.operation = (session["user_id"], key, path, fingerprint)
                cached = self.replay(db)
                if cached:
                    return cached
        result = self.dispatch(db, path, data)
        if self.operation:
            user, key, route, fingerprint = self.operation
            db.execute("INSERT INTO operations VALUES(?,?,?,?,?,?)",
                       (user, key, route, fingerprint, result[0], json.dumps(result[1])))
        return result

    def replay(self, db):
        if not self.operation:
            return None
        user, key, path, fingerprint = self.operation
        row = db.execute("SELECT * FROM operations WHERE owner=? AND id=?", (user, key)).fetchone()
        if row:
            if row["path"] != path or row["fingerprint"] != fingerprint:
                raise ValueError("Esta operación ya guardó otros datos. Revisa el resultado antes de volver a enviar.")
            response = json.loads(row["response"])
            if path.endswith("/access"):
                grant = db.execute("SELECT revoked FROM case_access WHERE id=?", (response["id"],)).fetchone()
                if not grant or grant["revoked"] is not None:
                    raise ValueError("Este acceso fue revocado después del envío. Para compartir de nuevo, confirma una nueva concesión de acceso.")
            if path.endswith("/exogena") and response.get("saved"):
                current = db.execute("SELECT id FROM exogena_reports WHERE case_id=(SELECT case_id FROM exogena_reports WHERE id=?) ORDER BY version DESC LIMIT 1", (response["id"],)).fetchone()
                if not current or current["id"] != response["id"]:
                    raise ValueError("El reporte guardado fue eliminado o reemplazado. Actualiza antes de continuar.")
            if path.endswith("/upload"):
                current = db.execute("SELECT d.id FROM docs d WHERE d.id=? AND d.deleted=0 AND d.id=(SELECT id FROM docs WHERE case_id=d.case_id AND kind=d.kind AND deleted=0 ORDER BY version DESC LIMIT 1)", (response.get("id"),)).fetchone()
                if not current:
                    raise ValueError("El soporte guardado fue eliminado o reemplazado. Actualiza antes de continuar.")
            return (row["status"], response)
        return None

    def dispatch(self, db, path, data):
        store = self.server.store
        writing = data is not None
        if path == "/api/auth/session" and not writing:
            session = self.session(db)
            if not session:
                return (200, {"user": None, "csrf": None})
            user = db.execute("SELECT id,email FROM users WHERE id=?", (session["user_id"],)).fetchone()
            return (200, {"user": dict(user), "csrf": session["csrf"]})
        if path in ("/api/auth/register", AUTH_LOGIN, "/api/auth/forgot", "/api/auth/reset") and writing:
            if self.server.tls and path.endswith(("forgot", "reset")):
                return (422, {"error": "Pide a quien administra el volumen que restablezca tu acceso desde el equipo local."})
            email = str(data.get("email", "")).strip().lower()
            password = str(data.get("password", ""))
            if path.endswith("reset"):
                token = digest(str(data.get("token", "")))
                row = db.execute("SELECT * FROM resets WHERE token=? AND expires>?", (token, int(time.time()))).fetchone()
                if not row:
                    raise ValueError("Enlace vencido o no válido. Solicita uno nuevo.")
                if not 12 <= len(password) <= 128:
                    raise ValueError("Usa una contraseña de 12 a 128 caracteres.")
                salt = secrets.token_hex(16)
                reset_user = db.execute("SELECT email FROM users WHERE id=?", (row["user_id"],)).fetchone()
                db.execute("UPDATE users SET salt=?,password=? WHERE id=?", (salt, password_hash(password, salt), row["user_id"]))
                db.execute("DELETE FROM resets WHERE user_id=?", (row["user_id"],))
                db.execute("DELETE FROM sessions WHERE user_id=?", (row["user_id"],))
                if reset_user:
                    self.clear_development_mail(reset_user["email"])
                store.audit(db, row["user_id"], "clave_recuperada", row["user_id"])
                return (200, {"ok": True})
            if not re.fullmatch(r"[^\s@]{1,80}@[^\s@]{1,100}\.[^\s@]{2,20}", email):
                raise ValueError("Ingresa un correo válido.")
            user = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
            if path.endswith("forgot"):
                cleanup_expired_resets(store, db)
                if user:
                    db.execute("DELETE FROM resets WHERE user_id=?", (user["id"],))
                    self.clear_development_mail(email)
                    token = secrets.token_urlsafe(32)
                    db.execute("INSERT INTO resets VALUES(?,?,?)", (digest(token), user["id"], int(time.time()) + 1800))
                    inbox = store.root / "mail-development"
                    inbox.mkdir(exist_ok=True, mode=0o700)
                    file = inbox / (uid() + ".json")
                    file.write_text(json.dumps({"to": email, "reset_token": token, "expires_in_minutes": 30,
                                               "notice": "Development only; email not sent."}))
                    file.chmod(0o600)
                return (200, {"ok": True, "delivery": "buzon_privado_local", "message": "Si existe la cuenta, se generó un enlace en el buzón privado de desarrollo. No hay envío de correo configurado."})
            if path.endswith("register"):
                if not 12 <= len(password) <= 128:
                    raise ValueError("Usa una contraseña de 12 a 128 caracteres.")
                if user:
                    raise ValueError("No se pudo crear la cuenta. Prueba iniciar sesión o recuperar el acceso.")
                salt, user_id = secrets.token_hex(16), uid()
                db.execute("INSERT INTO users VALUES(?,?,?,?)", (user_id, email, salt, password_hash(password, salt)))
                user = {"id": user_id, "email": email}
            else:
                self.verify_login(email, password, user)
            result, headers = self.login(db, user)
            return (200, result, "application/json", headers)
        session = self.require(db, writing)
        user = session["user_id"]
        if path == "/api/auth/logout" and writing:
            db.execute("DELETE FROM sessions WHERE token=?", (session["token"],))
            return (200, {"ok": True}, "application/json", {"Set-Cookie": self.session_cookie("", 0)})
        if path == "/api/cases":
            if writing:
                from extraction import normalize
                identity, year = normalize("identity", data.get("identity", "")), normalize("year", data.get("year", ""))
                label = str(data.get("label", "")).strip()
                if not 1 <= len(label) <= 100:
                    raise ValueError("Pon un nombre al caso (máximo 100 caracteres).")
                workflow = data.get("workflow", "draft")
                if workflow not in ("draft", "exogena"):
                    raise ValueError("Elige cotejar el certificado con la Exógena o con un anexo del borrador.")
                case_id = uid()
                db.execute("INSERT INTO cases(id,owner,identity,year,label,created,workflow) VALUES(?,?,?,?,?,?,?)", (case_id, user, identity, year, label, int(time.time()), workflow))
                store.audit(db, user, "caso_creado", case_id, case_id)
                return (201, {"id": case_id})
            return (200, {"cases": store.list_cases(db, user)})
        match = re.fullmatch(r"/api/cases/([a-f0-9]{32})(?:/(upload|inspect-f210|exogena|exogena-confirm|exogena-delete|annual-profile|annual-answers|annual-report|annual-package|notes|report|package|access|reviews|erase|access/[a-f0-9]{32}/revoke))?", path)
        if match:
            case_id, action = match.groups()
            case, role, _ = store.read_case(db, user, case_id)
            if not action and not writing:
                return (200, store.snapshot(db, user, case_id))
            if action == "annual-profile" and writing:
                return (200, store.set_annual_profile(db, user, case_id, data.get("employments")))
            if action == "annual-answers" and writing:
                return (200, store.set_annual_answers(db, user, case_id, data))
            if action == "annual-report" and not writing:
                if role != "owner" or not annual.supported(case):
                    raise LookupError()
                return (200, annual.report(store.snapshot(db, user, case_id), money), "text/html; charset=utf-8")
            if action == "annual-package" and not writing:
                if role != "owner" or not annual.supported(case):
                    raise LookupError()
                package = store.annual_package(store.snapshot(db, user, case_id))
                store.audit(db, user, "resumen_laboral_exportado", case_id, case_id)
                return (200, package, "application/zip", {"Content-Disposition": 'attachment; filename="renta-clara-resumen-2025.zip"'})
            if action == "erase" and writing:
                if data.get("confirm") != "ELIMINAR":
                    raise ValueError("Escribe ELIMINAR para confirmar.")
                store.erase_case(db, user, case_id)
                return (200, {"ok": True})
            if action == "access" and writing:
                if data.get("ack_access") is not True:
                    raise ValueError("Confirma el alcance del acceso y que los archivos ya descargados no pueden recuperarse.")
                email = str(data.get("email", "")).strip().lower()
                return (201, store.grant_access(db, user, case_id, email))
            if action and action.startswith("access/") and writing:
                if data.get("confirm") != "revocar":
                    raise ValueError("Confirma la revocación del acceso.")
                return (200, store.revoke_access(db, user, case_id, action.split("/")[1]))
            if action == "reviews" and writing:
                return (201, store.add_review(db, user, case_id, data))
            if action == "upload" and writing:
                if case["workflow"] == "exogena" and data.get("kind") == "draft":
                    raise ValueError("Este caso solo pide el certificado bancario y el Excel de Exógena.")
                if data.get("kind") in ANNUAL_PRIVATE_KINDS and not annual.supported(case):
                    raise ValueError("Los soportes de Mi año se reciben en la guía de 2025.")
                if data.get("kind") == FILING_RECEIPT and data.get("ack_receipt") is not True:
                    raise ValueError("Confirma que estás guardando un PDF de este caso.")
                return self.upload(db, user, case_id, data)
            if action == "exogena" and writing:
                return self.inspect_exogena(db, user, case_id, data)
            if action == "inspect-f210" and writing:
                return self.inspect_f210(db, user, case_id, data)
            if action == "exogena-confirm" and writing:
                return (200, store.confirm_exogena(db, user, case_id, data))
            if action == "exogena-delete" and writing:
                if data.get("confirm") != "eliminar":
                    raise ValueError("Confirma la eliminación de los reportes.")
                current = db.execute("SELECT id FROM exogena_reports WHERE case_id=? ORDER BY version DESC LIMIT 1", (case_id,)).fetchone()
                if not current or current["id"] != data.get("expected_report_id"):
                    raise ValueError("El reporte cambió. Actualiza antes de eliminar.")
                db.execute("DELETE FROM exogena_confirmations WHERE report_id IN (SELECT id FROM exogena_reports WHERE case_id=?)", (case_id,))
                db.execute("DELETE FROM exogena_reports WHERE case_id=?", (case_id,))
                db.execute("INSERT INTO exogena_epochs(case_id,token) VALUES(?,?) ON CONFLICT(case_id) DO UPDATE SET token=excluded.token", (case_id, uid()))
                store.audit(db, user, "exogena_y_versiones_eliminadas", case_id, case_id)
                return (200, {"ok": True})
            if action == "notes" and writing:
                snap = store.snapshot(db, user, case_id)
                kind, text = data.get("kind"), str(data.get("text", "")).strip()
                if kind not in ("note", "request", "proposal", "response") or not 5 <= len(text) <= 4000:
                    raise ValueError("Escribe de 5 a 4.000 caracteres y elige un tipo de contexto.")
                if data.get("revision") != snap["revision"]:
                    raise ValueError("La evidencia cambió. Actualiza antes de guardar el contexto.")
                if kind == "proposal" and not snap["active_comparable"]:
                    raise ValueError("Primero confirma fuentes comparables. Una nota o solicitud no prepara el asunto.")
                if kind == "response":
                    if data.get("review_revision") != snap["review_revision"]:
                        raise ValueError("La revisión cambió. Actualiza antes de responder.")
                    if data.get("response_to") not in [event["id"] for event in snap["active_clarifications"]]:
                        raise ValueError("La solicitud ya no está pendiente. Actualiza antes de responder.")
                note_id = uid()
                db.execute("INSERT INTO notes VALUES(?,?,?,?,?,?,?)", (note_id, case_id, kind, text, snap["revision"], user, int(time.time())))
                if kind == "response":
                    db.execute("INSERT INTO review_responses VALUES(?,?)", (note_id, data["response_to"]))
                store.audit(db, user, "contexto_guardado_" + kind, note_id, case_id)
                return (201, {"id": note_id})
            if action in ("report", "package") and not writing:
                snap = store.snapshot(db, user, case_id)
                store.audit(db, user, "informe_exportado", snap["revision"], case_id)
                if action == "report":
                    return (200, store.report(snap), "text/html; charset=utf-8")
                return (200, store.package(snap), "application/zip", {"Content-Disposition": 'attachment; filename="renta-clara-informe-preliminar.zip"'})
        match_exo = re.fullmatch(r"/api/exogena/([a-f0-9]{32})/file", path)
        if match_exo and not writing:
            row = db.execute("SELECT case_id,original FROM exogena_reports WHERE id=?", (match_exo[1],)).fetchone()
            if not row:
                raise LookupError()
            store.own_case(db, user, row["case_id"])
            return (200, row["original"], "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", {"Content-Disposition": 'attachment; filename="reporte-exogena.xlsx"'})
        match = re.fullmatch(r"/api/documents/([a-f0-9]{32})/(file|confirm|delete|page/(\d+))", path)
        if match:
            doc_id, action, page = match.groups()
            doc = store.own_doc(db, user, doc_id) if writing else store.read_doc(db, user, doc_id)
            if action == "confirm" and writing:
                if type(data.get("expected_revision")) is not int or data["expected_revision"] < 0:
                    raise ValueError("Actualiza la página antes de confirmar: falta la revisión de evidencia que estás editando.")
                store.confirm(db, user, doc_id, data.get("fields", {}), data.get("expected_revision"))
                return (200, {"ok": True})
            if action == "delete" and writing:
                if data.get("confirm") != "eliminar":
                    raise ValueError("Confirma la eliminación.")
                latest = db.execute("SELECT id FROM docs WHERE case_id=? AND kind=? AND deleted=0 ORDER BY version DESC LIMIT 1", (doc["case_id"], doc["kind"])).fetchone()
                if not latest or latest["id"] != doc_id:
                    raise ValueError("El soporte cambió en otra ventana. Actualiza antes de eliminar sus versiones.")
                # Purge all versions of this slot to avoid resurrecting an old balance.
                docs = db.execute("SELECT id FROM docs WHERE case_id=? AND kind=? AND deleted=0", (doc["case_id"], doc["kind"])).fetchall()
                for old in docs:
                    db.execute("DELETE FROM revisions WHERE doc_id=?", (old["id"],))
                    db.execute("UPDATE docs SET deleted=1,name='Documento eliminado',extracted='{}',sha='' WHERE id=?", (old["id"],))
                    db.execute("INSERT OR IGNORE INTO pending_file_deletions VALUES(?)", (old["id"],))
                store.audit(db, user, "documento_y_versiones_eliminados", doc_id, doc["case_id"])
                return (200, {"ok": True})
            if not writing and action == "file":
                return (200, (store.root / "files" / doc_id / "original.pdf").read_bytes(), "application/pdf", {"Content-Disposition": 'attachment; filename="soporte.pdf"'})
            if not writing and page:
                extracted = json.loads(doc["extracted"])
                if not 1 <= int(page) <= len(extracted["pages"]):
                    raise LookupError()
                return (200, (store.root / "files" / doc_id / f"{int(page)}.png").read_bytes(), "image/png")
        raise LookupError()

    def answer_guide(self, db, case_id, data):
        db.execute("BEGIN")
        session = self.require(db, True)
        user = session["user_id"]
        store = self.server.store
        case = store.own_case(db, user, case_id)
        if not annual.supported(case):
            raise LookupError()
        question, goal, focus, previous, previous_amount, previous_guidance = isa.options(data)
        topic = isa.select_topic(question, goal, focus, previous, case["year"])
        snap = store.snapshot(db, user, case_id)
        direct = isa.direct_reply(snap, question)
        if direct:
            return (200, direct)
        guide = self.server.guide
        if not guide or isa.isa_context.is_mutation_attempt(question):
            return (200, isa.answer(snap, topic, goal, question, previous_amount=previous_amount, previous_guidance=previous_guidance))

        # Release the read transaction before waiting on local inference.
        sanitized_state = isa.isa_context.model_state(snap, topic, previous_guidance)
        db.commit()
        model = (guide.respond(question, goal, focus, previous, topic, snap["annual"], sanitized_state)
                 if isinstance(guide, isa.LocalGuide)
                 else guide.respond(question, goal, focus, previous, topic, snap["annual"]))
        db.execute("BEGIN")
        if self.require(db, True)["user_id"] != user:
            raise PermissionError("La sesión cambió. Actualiza la página e intenta de nuevo.")
        store.own_case(db, user, case_id)
        latest = store.snapshot(db, user, case_id)
        if snap["revision"] != latest["revision"] or annual.evidence_stamp(snap) != annual.evidence_stamp(latest):
            return (409, {"error": "Tus soportes cambiaron. Vuelve a preguntar con los datos actualizados."})
        if model and len(model) == 3:
            reply = isa.answer(latest, topic, goal, question, previous_amount=previous_amount, previous_guidance=previous_guidance)
            suggested = isa.GUIDE_QUESTIONS.get(model[2])
            if suggested and reply["topic"] == "otra" and not reply.get("guidance") and not reply.get("clarification"):
                reply.update(
                    text="¿Esta pregunta se parece a lo que quieres revisar? Abajo puedes abrir la guía de Isa sobre ese tema.",
                    local_ai=True,
                    followup=suggested,
                )
            return (200, reply)
        if model and (not focus or model[0] == focus):
            return (200, isa.answer(latest, model[0], goal, question, model[1], previous_amount, previous_guidance))
        return (200, isa.answer(latest, topic, goal, question, previous_amount=previous_amount, previous_guidance=previous_guidance))

    def inspect_exogena(self, db, user, case_id, data):
        from exogena_reader import REPORT_SCHEMA
        case = self.server.store.own_case(db, user, case_id)
        name = data.get("name", "")
        if not isinstance(name, str) or not name.lower().endswith(".xlsx") or len(name) > 150:
            raise ValueError("Selecciona un archivo XLSX de la DIAN.")
        try:
            raw = base64.b64decode(data.get("base64", ""), validate=True)
        except Exception:
            raise ValueError("No pudimos leer el archivo.") from None
        if not raw.startswith(b"PK\x03\x04") or len(raw) > MAX_FILE:
            raise ValueError("Selecciona un archivo XLSX válido de hasta 10 MiB.")
        if not workers.acquire(blocking=False):
            raise ValueError("Hay dos archivos en proceso. Intenta de nuevo en un momento.")
        try:
            if self.server.processor:
                parsed = self.server.processor.run("xlsx", raw)
            else:
                result = subprocess.run([sys.executable, str(ROOT / "backend/exogena_reader.py")], input=raw, capture_output=True, timeout=30)
                parsed = json.loads(result.stdout)
                if result.returncode or "error" in parsed:
                    raise ValueError(parsed.get("error", "Excel no legible o no compatible."))
            if parsed.get("esquema") != REPORT_SCHEMA:
                raise WorkerUnavailable("El lector de Exógena requiere la imagen de procesamiento actualizada.")
            identity = parsed.pop("identificacion", None)
            if identity is not None:
                from extraction import normalize
                try:
                    identity = normalize("identity", identity)
                except ValueError:
                    identity = ""
            parsed["titular_coincide"] = None if identity is None else identity == case["identity"]
            if data.get("match_case") is True and (parsed["anio"] != case["year"] or parsed["titular_coincide"] is not True):
                raise ValueError("El año o la identificación del Excel no coinciden con este caso. Elige el reporte correspondiente.")
            self.require(db, True)
            self.server.store.own_case(db, user, case_id)
            if data.get("save") is True:
                db.execute("BEGIN IMMEDIATE")
                self.require(db, True)
                self.server.store.own_case(db, user, case_id)
                cached = self.replay(db)
                if cached:
                    self.operation = None
                    return cached
                current = db.execute("SELECT id,sha,version,extracted FROM exogena_reports WHERE case_id=? ORDER BY version DESC LIMIT 1", (case_id,)).fetchone()
                if (current["id"] if current else None) != data.get("expected_report_id"):
                    raise ValueError("El reporte cambió en otra ventana. Actualiza antes de reemplazarlo.")
                sha = hashlib.sha256(raw).hexdigest()
                if current and current["sha"] == sha and json.loads(current["extracted"]).get("esquema") == REPORT_SCHEMA:
                    return (200, {"saved": True, "id": current["id"], "duplicate": True})
                report_id = uid()
                version = current["version"] + 1 if current else 1
                db.execute("INSERT INTO exogena_reports VALUES(?,?,?,?,?,?,?,?)", (report_id, case_id, version, name, sha, raw, json.dumps(parsed), int(time.time())))
                db.execute("INSERT INTO exogena_epochs(case_id,token) VALUES(?,?) ON CONFLICT(case_id) DO UPDATE SET token=excluded.token", (case_id, uid()))
                self.server.store.audit(db, user, "exogena_recibida", report_id, case_id)
                return (201, {"saved": True, "id": report_id, "duplicate": False})
            return (200, parsed)
        except (subprocess.TimeoutExpired, json.JSONDecodeError):
            raise ValueError("No se pudo procesar el Excel. Intenta con otra copia.") from None
        finally:
            workers.release()

    def inspect_f210(self, db, user, case_id, data):
        """Statelessly extract casillas from a draft DIAN Form 210 PDF without storing it."""
        case = self.server.store.own_case(db, user, case_id)
        _, raw = _decode_pdf_payload(data)
        if not workers.acquire(blocking=False):
            raise ValueError("Hay dos archivos en proceso. Intenta de nuevo en un momento.")
        try:
            if self.server.processor:
                parsed = self.server.processor.run("f210", raw)
            else:
                with tempfile.TemporaryDirectory() as directory:
                    original = Path(directory) / "f210.pdf"
                    original.write_bytes(raw)
                    result = subprocess.run(
                        [sys.executable, str(ROOT / "backend/extraction.py"), str(original), directory, "f210"],
                        capture_output=True, timeout=30,
                    )
                    parsed = json.loads(result.stdout)
                    if result.returncode or "error" in parsed:
                        raise ValueError(parsed.get("error", "No pudimos leer este Formulario 210."))
            identity = parsed.pop("identificacion", None)
            parsed["titular_coincide"] = None if identity is None else identity == case["identity"]
            parsed["anio_coincide"] = None if parsed.get("anio") is None else parsed["anio"] == case["year"]
            parsed["saved"] = False
            self.require(db, True)
            self.server.store.own_case(db, user, case_id)
            return (200, parsed)
        except (subprocess.TimeoutExpired, json.JSONDecodeError):
            raise ValueError("No pudimos procesar el PDF del Formulario 210. Escribe las cifras a mano.") from None
        finally:
            workers.release()

    def upload(self, db, user, case_id, data):
        kind = data.get("kind")
        employment = kind in EMPLOYMENT_KINDS
        if kind not in ("draft", "bank", *ANNUAL_PRIVATE_KINDS):
            raise ValueError("Selecciona un soporte admitido.")
        name, raw = _decode_pdf_payload(data)
        sha = hashlib.sha256(raw).hexdigest()
        def same_version(row):
            return row and row["sha"] == sha and (not employment or json.loads(row["extracted"]).get("esquema_laboral") == EMPLOYMENT_SCHEMA)

        current = db.execute("SELECT * FROM docs WHERE case_id=? AND kind=? AND deleted=0 ORDER BY version DESC LIMIT 1", (case_id, kind)).fetchone()
        if same_version(current):
            return (200, {"id": current["id"], "duplicate": True})
        if not workers.acquire(blocking=False):
            raise ValueError("Hay dos archivos en proceso. Intenta de nuevo en un momento.")
        doc_id = uid()
        directory = self.server.store.root / "files" / doc_id
        try:
            directory.mkdir(parents=True, mode=0o700)
            original = directory / "original.pdf"
            original.write_bytes(raw)
            original.chmod(0o600)
            mode = "employment" if employment else "receipt" if kind == FILING_RECEIPT else "pdf"
            if self.server.processor:
                extracted = self.server.processor.run(mode, raw, directory)
            else:
                command = [sys.executable, str(ROOT / "backend/extraction.py"), str(original), str(directory)]
                if mode != "pdf":
                    command.append(mode)
                result = subprocess.run(command, capture_output=True, timeout=30)
                extracted = json.loads(result.stdout)
                if result.returncode or "error" in extracted:
                    raise ValueError(extracted.get("error", "No pudimos procesar el archivo."))
            if employment and extracted.get("esquema_laboral") != EMPLOYMENT_SCHEMA:
                raise WorkerUnavailable("Reconstruye la imagen para procesar certificados laborales con la versión actual.")
            for file in directory.iterdir():
                file.chmod(0o600)
                if self.server.tls:
                    with file.open("rb") as source:
                        os.fsync(source.fileno())
            if self.server.tls:
                for parent in (directory, directory.parent):
                    fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY)
                    try:
                        os.fsync(fd)
                    finally:
                        os.close(fd)
            # Lock only after the worker finishes. Recheck latest version under write lock.
            db.execute("BEGIN IMMEDIATE")
            self.require(db, True)  # Expiry/logout during processing must not commit a PDF.
            self.server.store.own_case(db, user, case_id)
            cached = self.replay(db)
            if cached:
                shutil.rmtree(directory)
                self.operation = None
                return cached
            current = db.execute("SELECT * FROM docs WHERE case_id=? AND kind=? AND deleted=0 ORDER BY version DESC LIMIT 1", (case_id, kind)).fetchone()
            if same_version(current):
                shutil.rmtree(directory)
                return (200, {"id": current["id"], "duplicate": True})
            version = db.execute("SELECT coalesce(max(version),0)+1 FROM docs WHERE case_id=? AND kind=?", (case_id, kind)).fetchone()[0]
            db.execute("INSERT INTO docs(id,case_id,kind,version,name,sha,extracted,created) VALUES(?,?,?,?,?,?,?,?)", (doc_id, case_id, kind, version, name, sha, json.dumps(extracted), int(time.time())))
            self.server.store.audit(db, user, "documento_recibido", doc_id, case_id)
            return (201, {"id": doc_id, "duplicate": False})
        except (subprocess.TimeoutExpired, json.JSONDecodeError):
            shutil.rmtree(directory)
            raise ValueError("El procesamiento excedió el límite o el PDF no es legible. Prueba otra copia.")
        except Exception:
            if directory.exists():
                shutil.rmtree(directory)
            raise
        finally:
            workers.release()


def make_server(port, data_dir, *, tls=None, processor=None, guide=None):
    os.umask(0o077)
    server = LocalServer(("127.0.0.1", port), Handler, tls=tls, processor=processor)
    server.guide = guide
    try:
        server.store = Store(data_dir)
        with server.store.connect() as db:
            cleanup_expired_resets(server.store, db)
            if tls:
                db.execute("DELETE FROM sessions")
                db.execute("DELETE FROM resets")
                server.store.queue_orphan_files(db)
        server.store.finish_file_deletions()
    except BaseException:
        server.server_close()
        raise
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=4176)
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--vault-image", type=Path)
    parser.add_argument("--vault-mount", type=Path)
    parser.add_argument("--worker-socket", type=Path)
    parser.add_argument("--worker-image", default="renta-clara-worker:local")
    parser.add_argument("--tls-cert", type=Path)
    parser.add_argument("--tls-key", type=Path)
    parser.add_argument("--guide-port", type=int, help="Puerto del servidor compatible con OpenAI en este equipo.")
    parser.add_argument("--guide-model", default="renta-clara-qwen", help="Identificador del modelo local de Isa.")
    args = parser.parse_args()
    protected = (args.vault_image, args.vault_mount, args.worker_socket, args.tls_cert, args.tls_key)
    if any(protected) and (not all(protected) or args.data_dir):
        parser.error("El modo protegido requiere volumen, procesador aislado y certificado HTTPS juntos.")
    if any(protected) and args.guide_port is not None:
        parser.error("La integración local con Qwen está disponible en desarrollo.")
    from vault import image_lock, mounted_lock, mounted_store
    data_dir = args.data_dir or ROOT / "var/renta-clara"
    processor = tls = None
    try:
        with ExitStack() as stack:
            if all(protected):
                stack.enter_context(image_lock(args.vault_image))
                stack.enter_context(mounted_lock(args.vault_mount.resolve(strict=True)))
                data_dir = mounted_store(args.vault_image, args.vault_mount)
                tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                tls.minimum_version = ssl.TLSVersion.TLSv1_2
                tls.load_cert_chain(args.tls_cert, args.tls_key)
                processor = IsolatedWorker(args.worker_socket, args.worker_image)
            guide = isa.LocalGuide(args.guide_port, args.guide_model, os.environ.get("RENTA_CLARA_GUIDE_API_KEY")) if args.guide_port is not None else None
            with make_server(args.port, data_dir, tls=tls, processor=processor, guide=guide) as server:
                print(f"Renta Clara · {'modo protegido' if tls else 'desarrollo local'} · {server.scheme}://127.0.0.1:{server.server_port}", flush=True)
                def stop(*_):
                    raise KeyboardInterrupt
                signal.signal(signal.SIGTERM, stop)
                try:
                    server.serve_forever()
                except KeyboardInterrupt:
                    pass
    except (ValueError, OSError, WorkerUnavailable) as error:
        parser.exit(1, f"{error}\n")
