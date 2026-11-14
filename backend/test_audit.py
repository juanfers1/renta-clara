"""Milestone audit: real HTTP/SQLite/PDF checks; only failure injection is mocked."""
import base64
import hashlib
import io
import json
import socket
import subprocess
import sys
import threading
import time
import unittest
import zipfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import server as server_module
import test_mvp as mvp
from server import ROOT
from audit_fixtures import bank_replacement
Client = mvp.Client


class AuditTests(unittest.TestCase):
    setUp = mvp.MVPTests.setUp
    tearDown = mvp.MVPTests.tearDown
    snap = mvp.MVPTests.snap
    fields = mvp.MVPTests.fields
    ready = mvp.MVPTests.ready
    context = mvp.MVPTests.context

    def test_repeated_confirmation_does_not_invalidate_current_proposal(self):
        snap = self.ready()
        self.context("proposal")
        doc = snap["documents"][0]
        self.a.request(f"/api/documents/{doc['id']}/confirm", {"fields": self.fields(doc)})
        current = self.snap()
        self.assertEqual(current["revision"], snap["revision"])
        self.assertTrue(current["prepared"])
        self.assertEqual(len(current["documents"][0]["history"]), 1)

    def test_retry_context_after_lost_response_is_idempotent(self):
        snap = self.ready()
        data = {"kind": "proposal", "text": "Propuesta sintética, pendiente de revisión.",
                "revision": snap["revision"], "operation_id": "a" * 32}
        path = f"/api/cases/{self.case}/notes"
        first = self.a.request(path, data)
        retry = self.a.request(path, data)
        self.assertEqual(first[1], retry[1])
        self.assertEqual(len(self.snap()["notes"]), 1)
        data["text"] = "No reutilizar una operación para datos distintos."
        self.assertEqual(self.a.request(path, data)[0], 422)

    def test_duplicate_case_submission_returns_one_case(self):
        data = {"identity": "1000000001", "year": "2025", "label": "Otro caso sintético", "operation_id": "b" * 32}
        first = self.a.request("/api/cases", data)
        second = self.a.request("/api/cases", data)
        self.assertEqual(first[1], second[1])
        self.assertEqual(len(self.a.request("/api/cases")[1]["cases"]), 2)

    def test_actual_disconnection_after_submission_can_be_retried_without_duplicate(self):
        data = {"kind":"note", "text":"Respuesta perdida de prueba sintética.", "revision":self.snap()["revision"], "operation_id":"c" * 32}
        path = f"/api/cases/{self.case}/notes"
        request = urllib.request.Request(self.a.base + path)
        for handler in self.a.opener.handlers:
            if isinstance(handler, urllib.request.HTTPCookieProcessor):
                handler.cookiejar.add_cookie_header(request)
        payload = json.dumps(data).encode()
        with socket.create_connection(("127.0.0.1", self.server.server_port), timeout=5) as connection:
            headers = f"POST {path} HTTP/1.0\r\nHost: 127.0.0.1:{self.server.server_port}\r\nCookie: {request.get_header('Cookie')}\r\nX-CSRF-Token: {self.a.csrf}\r\nContent-Type: application/json\r\nContent-Length: {len(payload)}\r\n\r\n"
            connection.sendall(headers.encode() + payload)
            # Deliberately never read the response; the operation may already commit.
        for _ in range(100):
            with self.server.store.connect() as db:
                count = db.execute("SELECT count(*) FROM operations WHERE id=?", (data["operation_id"],)).fetchone()[0]
            if count:
                break
            time.sleep(.01)
        self.assertEqual(count, 1)
        self.assertEqual(self.a.request(path, data)[0], 201)
        self.assertEqual(len(self.snap()["notes"]), 1)

    def test_upload_retry_does_not_restore_an_old_version_after_replacement(self):
        data = {"kind":"bank", "name":"bank.pdf", "base64":base64.b64encode((ROOT / "samples/bank.pdf").read_bytes()).decode(), "operation_id":"d" * 32}
        path = f"/api/cases/{self.case}/upload"
        original = self.a.request(path, data)[1]
        from pypdf import PdfReader, PdfWriter
        writer = PdfWriter(); writer.append(PdfReader(io.BytesIO((ROOT / "samples/bank.pdf").read_bytes())))
        writer.add_metadata({"/Title":"Nueva versión de prueba"})
        output = io.BytesIO(); writer.write(output)
        replacement = self.a.upload(self.case, "bank", output.getvalue())[1]
        self.assertEqual(self.a.request(path, data)[0], 422)
        self.assertEqual(self.snap()["documents"][0]["id"], replacement["id"])
        self.assertEqual(len(self.snap()["versions"]), 2)

    def test_confirmation_without_editing_revision_is_rejected(self):
        snap = self.ready(); doc = snap["documents"][0]
        # Explicit null bypasses the test client's helper: production must reject it.
        status, error, _ = self.a.request(f"/api/documents/{doc['id']}/confirm", {"fields":self.fields(doc), "expected_revision":None})
        self.assertEqual(status, 422)
        self.assertIn("Actualiza", error["error"])

    def test_parallel_reset_token_is_consumed_only_once(self):
        self.a.request("/api/auth/forgot", {"email":"owner@example.test"})
        inbox = next((self.server.store.root / "mail-development").glob("*.json"))
        token = json.loads(inbox.read_text())["reset_token"]
        clients = [Client(self.server.server_port) for _ in range(2)]
        data = {"token":token, "password":"Reset-only-synthetic-password-2026"}
        with ThreadPoolExecutor(2) as pool:
            statuses = list(pool.map(lambda client: client.request("/api/auth/reset", data)[0], clients))
        self.assertEqual(sorted(statuses), [200, 422])

    def test_stale_field_editor_cannot_overwrite_newer_confirmation(self):
        snap = self.ready()
        doc = snap["documents"][0]
        path = f"/api/documents/{doc['id']}/confirm"
        newer = self.fields(doc)
        newer["balance"].update(value="40.000.000,00", reason="Corrección sintética más reciente")
        self.assertEqual(self.a.request(path, {"fields": newer, "expected_revision": doc["revision_id"]})[0], 200)
        self.assertEqual(self.a.request(path, {"fields": self.fields(doc), "expected_revision": doc["revision_id"]})[0], 422)
        current = next(d for d in self.snap()["documents"] if d["id"] == doc["id"])
        self.assertEqual(current["confirmed"]["balance"]["value"], "4000000000")

    def test_upload_revoked_during_processing_does_not_commit(self):
        entered, resume = threading.Event(), threading.Event()
        actual = server_module.subprocess.run
        def blocked(*args, **kwargs):
            entered.set()
            self.assertTrue(resume.wait(10))
            return actual(*args, **kwargs)
        with patch.object(server_module.subprocess, "run", blocked), ThreadPoolExecutor(1) as pool:
            result = pool.submit(self.a.upload, self.case, "bank")
            self.assertTrue(entered.wait(5))
            with self.server.store.connect() as db:
                db.execute("UPDATE sessions SET expires=0 WHERE user_id=?", (self.user["id"],))
            resume.set()
            self.assertEqual(result.result(timeout=15)[0], 401)
        with self.server.store.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM docs").fetchone()[0], 0)
        self.assertEqual(list((self.server.store.root / "files").iterdir()), [])

    def test_interrupted_request_is_not_saved_and_retry_works(self):
        port = self.server.server_port
        with socket.create_connection(("127.0.0.1", port), timeout=5) as connection:
            connection.sendall((f"POST /api/cases/{self.case}/upload HTTP/1.0\r\nHost: 127.0.0.1:{port}\r\nContent-Length: 2000\r\nContent-Type: application/json\r\n\r\n" + '{"kind":"bank",').encode())
            connection.shutdown(socket.SHUT_WR)
            response = connection.recv(4096)
        self.assertIn(b"422", response)
        self.assertEqual(self.snap()["documents"], [])
        self.assertEqual(self.a.upload(self.case, "bank")[0], 201)

    def test_processing_failure_leaves_no_partial_version_and_is_retryable(self):
        with patch.object(server_module.subprocess, "run", side_effect=subprocess.TimeoutExpired("synthetic worker", 30)):
            status, error, _ = self.a.upload(self.case, "bank")
        self.assertEqual(status, 422)
        self.assertIn("Prueba otra copia", error["error"])
        self.assertEqual(self.snap()["documents"], [])
        self.assertEqual(list((self.server.store.root / "files").iterdir()), [])
        self.assertEqual(self.a.upload(self.case, "bank")[0], 201)

    def test_parallel_same_file_upload_creates_one_version(self):
        # Independent cookie jars authenticate the same account, not one shared client.
        clients = [Client(self.server.server_port) for _ in range(2)]
        for client in clients:
            _, session, _ = client.request("/api/auth/login", {"email": "owner@example.test", "password": "Long-local-test-password-2026"})
            client.csrf = session["csrf"]
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda c: c.upload(self.case, "bank"), clients))
        self.assertEqual(sorted(r[0] for r in results), [200, 201])
        self.assertEqual(results[0][1]["id"], results[1][1]["id"])
        self.assertEqual(len(self.snap()["versions"]), 1)

    def test_isolation_includes_mutations_old_versions_and_direct_paths(self):
        snap = self.ready()
        doc = snap["documents"][0]
        mutations = [(f"/api/cases/{self.case}/notes", {"kind":"note", "text":"Intento ajeno", "revision":snap["revision"]}),
                     (f"/api/documents/{doc['id']}/delete", {"confirm":"eliminar"}),
                     (f"/api/documents/{doc['id']}/confirm", {"fields":self.fields(doc)})]
        for path, data in mutations:
            self.assertEqual(self.b.request(path, data)[0], 404)
        self.assertEqual(self.b.upload(self.case, "bank")[0], 404)
        self.assertEqual(self.b.request(f"/files/{doc['id']}/original.pdf")[0], 404)
        from pypdf import PdfReader, PdfWriter
        writer = PdfWriter()
        writer.append(PdfReader(io.BytesIO((ROOT / "samples" / (doc["kind"] + ".pdf")).read_bytes())))
        writer.add_metadata({"/Title":"Replacement audit only"})
        output = io.BytesIO(); writer.write(output)
        self.a.upload(self.case, doc["kind"], output.getvalue())
        for version in self.snap()["versions"]:
            for suffix in ("file", "page/1"):
                self.assertEqual(self.b.request(f"/api/documents/{version['id']}/{suffix}")[0], 404)
        for suffix in ("", "/report", "/package"):
            self.assertEqual(self.b.request(f"/api/cases/{self.case}{suffix}")[0], 404)

    def test_exports_after_correction_match_current_sources_and_unresolved_scope(self):
        snap = self.ready()
        self.context("proposal", "Propuesta anterior de prueba, no aprobada.")
        doc = next(d for d in snap["documents"] if d["kind"] == "bank")
        fields = self.fields(doc)
        fields["balance"].update(value="42.000.000,00", reason="Corrección sintética para auditar exportación")
        self.a.request(f"/api/documents/{doc['id']}/confirm", {"fields":fields})
        current = self.snap()
        self.assertEqual(current["comparison"]["difference"], "212000000")
        report = self.a.request(f"/api/cases/{self.case}/report")[1].decode()
        self.assertIn("2.120.000", report)
        self.assertNotIn("1.270.000", report)
        self.assertIn("evidencia anterior", report)
        self.assertIn("Asuntos sin resolver", report)
        package = self.a.request(f"/api/cases/{self.case}/package")[1]
        with zipfile.ZipFile(io.BytesIO(package)) as archive:
            manifest = json.loads(archive.read("manifiesto.json"))
            self.assertEqual(manifest["revision"], current["revision"])
            self.assertFalse(manifest["prepared"])
            self.assertTrue(manifest["unresolved"])
            self.assertEqual(manifest["comparison"], current["comparison"])
            for doc in manifest["documents"]:
                self.assertEqual(hashlib.sha256(archive.read(f"originales/{doc['id']}.pdf")).hexdigest(), doc["sha"])
                self.assertIn(f"versión {doc['version']}", archive.read("informe-preliminar.html").decode())

    def test_correction_page_is_not_fabricated_original_location(self):
        snap = self.ready()
        doc = next(d for d in snap["documents"] if d["kind"] == "draft")
        fields = self.fields(doc)
        fields["balance"].update(page="1", reason="Transcripción sintética indicada por el usuario")
        self.a.request(f"/api/documents/{doc['id']}/confirm", {"fields":fields})
        current = next(d for d in self.snap()["documents"] if d["id"] == doc["id"])
        self.assertEqual(current["extracted"]["fields"]["balance"]["page"], 2)
        self.assertEqual(current["confirmed"]["balance"]["page"], 1)
        self.assertEqual(current["confirmed"]["balance"]["method"], "corregido_usuario")

    def test_replacement_moves_amount_to_new_document_page_and_export(self):
        snap = self.ready(); self.context("proposal")
        old = next(d for d in snap["documents"] if d["kind"] == "bank")
        status, result, _ = self.a.upload(self.case, "bank", bank_replacement())
        self.assertEqual(status, 201)
        changed = self.snap(); self.assertFalse(changed["prepared"])
        self.assertFalse(changed["comparison"]["comparable"])
        new = next(d for d in changed["documents"] if d["id"] == result["id"])
        self.assertEqual(new["version"], 2)
        self.assertEqual(new["extracted"]["fields"]["balance"]["page"], 2)
        self.a.request(f"/api/documents/{new['id']}/confirm", {"fields":self.fields(new)})
        current = self.snap(); self.assertEqual(current["comparison"]["difference"], "212000000")
        self.assertFalse(current["prepared"])
        with zipfile.ZipFile(io.BytesIO(self.a.request(f"/api/cases/{self.case}/package")[1])) as archive:
            manifest = json.loads(archive.read("manifiesto.json"))
            self.assertNotIn(f"originales/{old['id']}.pdf", archive.namelist())
            doc = next(d for d in manifest["documents"] if d["kind"] == "bank")
            self.assertEqual(doc["id"], new["id"])
            self.assertEqual(doc["confirmed"]["balance"]["page"], 2)
            self.assertEqual(hashlib.sha256(archive.read(f"originales/{new['id']}.pdf")).hexdigest(), new["sha"])

    def test_export_and_concurrent_correction_both_complete_consistently(self):
        snap = self.ready(); doc = next(d for d in snap["documents"] if d["kind"] == "bank")
        editor = Client(self.server.server_port)
        _, login, _ = editor.request("/api/auth/login", {"email":"owner@example.test", "password":"Long-local-test-password-2026"})
        editor.csrf = login["csrf"]
        entered, resume, corrected = threading.Event(), threading.Event(), threading.Event()
        actual = self.server.store.audit
        def blocked(db, actor, event, resource, case_id=None):
            if event == "informe_exportado":
                entered.set(); self.assertTrue(resume.wait(5))
            return actual(db, actor, event, resource, case_id)
        fields = self.fields(doc); fields["balance"].update(value="43.000.000,00", reason="Corrección sintética durante exportación")
        def correct():
            result = editor.request(f"/api/documents/{doc['id']}/confirm", {"fields":fields, "expected_revision":doc["revision_id"]})
            corrected.set(); return result
        with patch.object(self.server.store, "audit", blocked), ThreadPoolExecutor(2) as pool:
            export = pool.submit(self.a.request, f"/api/cases/{self.case}/report")
            self.assertTrue(entered.wait(5))
            correction = pool.submit(correct)
            # On a read-only export transaction the correction commits, then its audit
            # upgrade fails. A serialized export holds the writer until it completes.
            corrected.wait(.3); resume.set()
            self.assertEqual(export.result(timeout=5)[0], 200)
            self.assertEqual(correction.result(timeout=5)[0], 200)
        self.assertEqual(self.snap()["comparison"]["difference"], "112000000")

    def test_full_process_restart_and_fresh_login_preserve_evidence_and_context(self):
        # Stop the test thread, then boot/stop two independent Python processes.
        self.server.shutdown(); self.server.server_close(); self.thread.join()
        port = self.server.server_port
        command = [sys.executable, str(ROOT / "backend/server.py"), "--port", str(port), "--data-dir", self.temp.name]
        def boot():
            process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.assertIn(b"Renta Clara", process.stdout.readline())
            return process
        process = boot()
        try:
            self.a = Client(port)
            _, login, _ = self.a.request("/api/auth/login", {"email":"owner@example.test", "password":"Long-local-test-password-2026"})
            self.a.csrf = login["csrf"]
            snap = self.ready()
            self.context("proposal", "Contexto durable de prueba tras reinicio real.")
            before = self.snap()
            self.a.request("/api/auth/logout", {})
            process.terminate(); process.wait(timeout=5)
            process.stdout.close(); process.stderr.close()
            process = boot()
            self.a = Client(port)
            _, login, _ = self.a.request("/api/auth/login", {"email":"owner@example.test", "password":"Long-local-test-password-2026"})
            self.a.csrf = login["csrf"]
            after = self.snap()
            for key in ("case", "documents", "versions", "notes", "revision", "comparison", "prepared"):
                self.assertEqual(before[key], after[key], key)
            for doc in after["documents"]:
                self.assertEqual(hashlib.sha256(self.a.request(f"/api/documents/{doc['id']}/file")[1]).hexdigest(), doc["sha"])
                self.assertTrue(self.a.request(f"/api/documents/{doc['id']}/page/{doc['confirmed']['balance']['page']}")[1].startswith(b"\x89PNG"))
            self.assertEqual(self.a.request(f"/api/cases/{self.case}/package")[0], 200)
        finally:
            process.terminate(); process.wait(timeout=5)
            process.stdout.close(); process.stderr.close()
