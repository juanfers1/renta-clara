"""Targeted security regression checks; synthetic data only, not a pentest."""
import base64
import io
import zipfile
import unittest
import sqlite3
from openpyxl import Workbook
import test_mvp as fixtures
Client = fixtures.Client


class SecurityReviewTests(unittest.TestCase):
    setUp = fixtures.MVPTests.setUp
    tearDown = fixtures.MVPTests.tearDown
    snap = fixtures.MVPTests.snap

    def test_cross_origin_wrong_csrf_and_wrong_host_are_denied(self):
        path = f"/api/cases/{self.case}/notes"
        data = {"kind":"note", "text":"Texto sintético", "revision":self.snap()["revision"]}
        self.assertEqual(self.a.request(path, data, {"Origin":"https://attacker.example"})[0], 403)
        self.assertEqual(self.a.request(path, data, {"Sec-Fetch-Site":"cross-site"})[0], 403)
        self.assertEqual(self.a.request(path, data, {"X-CSRF-Token":"incorrecto"})[0], 403)
        self.assertEqual(self.a.request(path, data, {"Host":"attacker.example"})[0], 403)
        self.assertEqual(self.snap()["notes"], [])

    def test_session_cookie_and_sensitive_responses_have_expected_headers(self):
        client = Client(self.server.server_port)
        status, body, headers = client.request("/api/auth/login", {"email":"owner@example.test", "password":"Long-local-test-password-2026"})
        self.assertEqual(status, 200)
        cookie = headers["Set-Cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertIn("frame-ancestors 'self'", headers["Content-Security-Policy"])
        # The local HTTP-only prototype intentionally does not claim Secure/HSTS.

    def test_untrusted_case_label_is_escaped_in_preliminary_html(self):
        label = '<img src=x onerror="alert(1)">'
        status, case, _ = self.a.request("/api/cases", {"identity":"1000000001", "year":"2025", "label":label})
        self.assertEqual(status, 201)
        status, html, _ = self.a.request(f"/api/cases/{case['id']}/report")
        self.assertEqual(status, 200)
        self.assertNotIn(label.encode(), html)
        self.assertIn(b"&lt;img", html)

    def test_malicious_xml_is_rejected_without_persisting_report(self):
        w = Workbook(); s = w.active; s.title = "Reporte"
        for cell, value in {"A4":"Año al que se refiere la consulta:", "C4":"2025", "A14":"NIT", "B14":"Nombre / Razón Social", "E14":"Detalle", "F14":"Valor", "E20":"SYNTHETIC_MARKER", "F20":100}.items():
            s[cell] = value
        source = io.BytesIO(); w.save(source); attack = io.BytesIO()
        with zipfile.ZipFile(source) as original, zipfile.ZipFile(attack, "w") as output:
            for info in original.infolist():
                data = original.read(info.filename)
                if info.filename == "xl/worksheets/sheet1.xml":
                    data = b'<!DOCTYPE worksheet [<!ENTITY injected "SYNTHETIC_EXPANSION">]>' + data.replace(b"SYNTHETIC_MARKER", b"&injected;")
                output.writestr(info, data)
        payload = {"name":"attack.xlsx", "base64":base64.b64encode(attack.getvalue()).decode(), "save":True, "expected_report_id":None}
        status, result, _ = self.a.request(f"/api/cases/{self.case}/exogena", payload)
        self.assertEqual(status, 422, result)
        self.assertEqual(self.snap()["exogena_reports"], [])

    def test_direct_private_files_and_export_are_not_public(self):
        for path in ("/var/renta-clara/data.sqlite", "/static/../backend/server.py", f"/api/cases/{self.case}/report", f"/api/cases/{self.case}/package"):
            self.assertIn(Client(self.server.server_port).request(path)[0], (401, 404))

    def test_sqlite_connection_closes_and_secure_delete_is_enabled(self):
        with self.server.store.connect() as db:
            self.assertEqual(db.execute("PRAGMA secure_delete").fetchone()[0], 1)
        with self.assertRaises(sqlite3.ProgrammingError):
            db.execute("SELECT 1")


if __name__ == "__main__":
    unittest.main()
