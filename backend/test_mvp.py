"""Actual HTTP acceptance checks against isolated SQLite/files; no browser automation."""
import base64
import io
import json
import socket
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from http.cookiejar import CookieJar
from pathlib import Path
from extraction import cents, normalize
from server import ROOT, make_server, attempts, Handler, RateLimited, AUTH_GLOBAL_LIMIT, AUTH_IDENTITY_LIMIT


class Client:
    def __init__(self, port):
        self.base = f"http://127.0.0.1:{port}"
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
        self.csrf = ""
        self.revisions = {}

    def request(self, path, data=None, headers=None):
        if path.endswith("/confirm") and data is not None and "expected_revision" not in data:
            data = {**data, "expected_revision": self.revisions.get(path.split("/")[3], 0)}
        h = {"Content-Type": "application/json", "X-CSRF-Token": self.csrf, **(headers or {})}
        req = urllib.request.Request(self.base + path, data=None if data is None else json.dumps(data).encode(), headers=h)
        try:
            with self.opener.open(req) as result:
                raw = result.read()
                body = json.loads(raw) if "application/json" in result.headers.get("Content-Type", "") else raw
                if isinstance(body, dict) and "documents" in body:
                    self.revisions.update({d["id"]: d["revision_id"] for d in body["documents"]})
                return result.status, body, result.headers
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read()), error.headers

    def register(self, email):
        status, result, _ = self.request("/api/auth/register", {"email": email, "password": "Long-local-test-password-2026"})
        assert status == 200, result
        self.csrf = result["csrf"]
        return result

    def upload(self, case, kind, raw=None):
        return self.request(f"/api/cases/{case}/upload", {"kind": kind, "name": kind + ".pdf", "base64": base64.b64encode(raw if raw is not None else (ROOT / "samples" / (kind + ".pdf")).read_bytes()).decode()})


class MVPTests(unittest.TestCase):
    def setUp(self):
        attempts.clear()
        self.temp = tempfile.TemporaryDirectory(prefix="renta-clara-test-")
        self.server = make_server(0, self.temp.name)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.a, self.b = Client(self.server.server_port), Client(self.server.server_port)
        self.user = self.a.register("owner@example.test")["user"]
        self.b.register("other@example.test")
        status, case, _ = self.a.request("/api/cases", {"identity": "1000000001", "year": "2025", "label": "Caso sintético"})
        self.assertEqual(status, 201)
        self.case = case["id"]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp.cleanup()

    def snap(self):
        status, result, _ = self.a.request(f"/api/cases/{self.case}")
        self.assertEqual(status, 200, result)
        return result

    def fields(self, doc):
        return {k: {"value": v["raw"], "page": v["page"], "reason": ""} for k, v in doc["extracted"]["fields"].items()}

    def ready(self):
        for kind in ("draft", "bank"):
            status, doc, _ = self.a.upload(self.case, kind)
            self.assertEqual(status, 201, doc)
        for doc in self.snap()["documents"]:
            status, result, _ = self.a.request(f"/api/documents/{doc['id']}/confirm", {"fields": self.fields(doc)})
            self.assertEqual(status, 200, result)
        return self.snap()

    def context(self, kind="note", text="Pregunta sobre saldo al cierre"):
        snap = self.snap()
        return self.a.request(f"/api/cases/{self.case}/notes", {"kind": kind, "text": text, "revision": snap["revision"]})

    def test_private_cases_files_images_and_reports(self):
        snap = self.ready()
        doc = snap["documents"][0]
        for path in (f"/api/cases/{self.case}", f"/api/cases/{self.case}/report", f"/api/cases/{self.case}/package", f"/api/documents/{doc['id']}/file", f"/api/documents/{doc['id']}/page/1"):
            self.assertEqual(self.b.request(path)[0], 404)
            self.assertEqual(Client(self.server.server_port).request(path)[0], 401)
        self.assertEqual(self.b.request(f"/api/documents/{doc['id']}/confirm", {"fields": self.fields(doc)})[0], 404)
        self.assertEqual(self.b.request("/api/cases")[1]["cases"], [])

    def test_temporary_exogena_inspection_is_private_and_not_saved(self):
        from openpyxl import Workbook
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Reporte"
        sheet["A4"], sheet["C4"] = "Año al que se refiere la consulta:", "2025"
        sheet["A7"], sheet["C7"] = "Identificación:", "1000000002"
        for cell, value in {"A14": "NIT", "B14": "Nombre / Razón Social", "E14": "Detalle", "F14": "Valor", "E20": "Saldo ficticio", "F20": 12345}.items():
            sheet[cell] = value
        buffer = io.BytesIO()
        workbook.save(buffer)
        payload = {"name": "sintetico.xlsx", "base64": base64.b64encode(buffer.getvalue()).decode(), "operation_id": "a"*32}
        path = f"/api/cases/{self.case}/exogena"
        self.assertEqual(self.b.request(path, payload)[0], 404)
        status, result, _ = self.a.request(path, payload)
        self.assertEqual(status, 200, result)
        self.assertEqual(result["registros"][0]["fuente"]["valor"], "F20")
        self.assertEqual(result["registros"][0]["valor"], "12345")
        self.assertFalse(result["titular_coincide"])
        self.assertNotIn("identificacion", result)
        self.assertEqual(self.snap()["documents"], [])
        self.assertFalse((Path(self.temp.name) / "files").exists())
        with self.server.store.connect() as db:
            self.assertIsNone(db.execute("SELECT id FROM operations WHERE id=?", ("a"*32,)).fetchone())
        self.assertEqual(self.a.request(path, {"name": "falso.xlsx", "base64": base64.b64encode(b"no es excel").decode()})[0], 422)

    def test_temporary_f210_inspection_is_private_and_not_saved(self):
        from reportlab.pdfgen import canvas

        def build_f210(identity_str, year_str):
            buf = io.BytesIO()
            doc = canvas.Canvas(buf, pagesize=(612, 792))
            doc.setFont("Helvetica", 8)
            doc.drawString(392.0, 792 - 32.7 - 6.0, "PRIVADA")
            doc.drawString(33.8, 792 - 78.8 - 6.0, "Espacio reservado para la DIAN")
            for idx, ch in enumerate(year_str):
                doc.drawString(67.9 + idx * 10.7, 792 - 63.1 - 6.0, ch)
            doc.drawString(480.7, 792 - 73.6 - 6.0, "20259990001112")
            for idx, ch in enumerate(identity_str):
                doc.drawString(86.7 + idx * 10.9, 792 - 170.1 - 6.0, ch)
            for x1, top, val in ((252.0, 192.2, "90,000,000"), (411.0, 192.2, "5,000,000"),
                                 (230.0, 216.2, "70,000,000"), (590.0, 216.2, "0"),
                                 (230.0, 240.2, "5,600,000"), (590.0, 252.2, "0"),
                                 (590.0, 600.2, "0"), (590.0, 612.2, "1,200,000"),
                                 (451.0, 648.2, "0"), (590.0, 648.2, "1,200,000")):
                doc.drawRightString(x1, 792 - top - 6.0, val)
            doc.save()
            return buf.getvalue()

        path = f"/api/cases/{self.case}/inspect-f210"
        valid_pdf = build_f210("1000000001", "2025")
        payload = {"name": "borrador-210.pdf", "base64": base64.b64encode(valid_pdf).decode()}
        self.assertEqual(self.b.request(path, payload)[0], 404)
        status, result, _ = self.a.request(path, payload)
        self.assertEqual(status, 200, result)
        self.assertEqual(result["state"], "datos_extraidos")
        self.assertFalse(result["saved"])
        self.assertTrue(result["titular_coincide"])
        self.assertTrue(result["anio_coincide"])
        self.assertNotIn("identificacion", result)
        self.assertEqual(result["values"]["gross"], "7000000000")
        self.assertEqual(result["values"]["balance_kind"], "a_favor")
        self.assertEqual(self.snap()["documents"], [])
        self.assertFalse((Path(self.temp.name) / "files").exists())

        mismatch_pdf = build_f210("1000000002", "2024")
        status, mismatch, _ = self.a.request(path, {"name": "otro.pdf", "base64": base64.b64encode(mismatch_pdf).decode()})
        self.assertEqual(status, 200, mismatch)
        self.assertFalse(mismatch["titular_coincide"])
        self.assertFalse(mismatch["anio_coincide"])
        self.assertEqual(self.a.request(path, {"name": "falso.pdf", "base64": base64.b64encode(b"no pdf").decode()})[0], 422)

    def test_exogena_workflow_checks_issuer_and_prepares_without_a_draft(self):
        from openpyxl import Workbook
        status, case, _ = self.a.request("/api/cases", {
            "identity": "1000000001", "year": "2025", "label": "Cotejo bancario ficticio", "workflow": "exogena",
        })
        self.assertEqual(status, 201)
        path = f"/api/cases/{case['id']}"
        self.assertEqual(self.a.upload(case["id"], "draft")[0], 422)
        self.assertEqual(self.a.upload(case["id"], "bank")[0], 201)
        doc = self.a.request(path)[1]["documents"][0]
        fields = self.fields(doc)
        confirm_path = f"/api/documents/{doc['id']}/confirm"
        self.assertEqual(self.a.request(confirm_path, {"fields": {k: v for k, v in fields.items() if k != "issuer_nit"}})[0], 200)

        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Reporte"
        for cell, value in {
            "A4": "Año al que se refiere la consulta:", "C4": "2025", "A7": "Identificación:", "C7": "1000000001",
            "A14": "NIT", "B14": "Nombre / Razón Social", "E14": "Detalle", "F14": "Valor",
            "H14": "Uso en la declaración sugerida", "I14": "Información adicional",
            "E20": "Saldo cuentas bancarias (Titular Principal)", "F20": 42850000, "H20": "Casilla 29",
            "I20": "Número de Cuenta / Documento: 8000003812 | Cuenta ficticia",
        }.items():
            sheet[cell] = value

        def report_payload(nit, previous=None):
            sheet["A20"] = nit
            raw = io.BytesIO()
            workbook.save(raw)
            return {
                "name": "reporte-sintetico.xlsx", "base64": base64.b64encode(raw.getvalue()).decode(),
                "save": True, "expected_report_id": previous,
            }

        def upload_report(payload):
            status, saved, _ = self.a.request(path + "/exogena", payload)
            self.assertEqual(status, 201, saved)
            status, result, _ = self.a.request(path + "/exogena-confirm", {
                "report_id": saved["id"], "row_number": 20, "expected_confirmation": 0, "ack": True,
            })
            self.assertEqual(status, 200, result)
            return saved["id"]

        previous = upload_report(report_payload("900000002"))
        snap = self.a.request(path)[1]
        self.assertFalse(snap["active_comparable"])
        self.assertIn("Confirma el NIT del emisor", snap["exogena_comparison"]["reason"])
        self.assertEqual(self.a.request(confirm_path, {"fields": fields})[0], 200)
        snap = self.a.request(path)[1]
        self.assertFalse(snap["active_comparable"])
        self.assertIn("difiere", snap["exogena_comparison"]["reason"])
        self.assertNotIn("difference", snap["exogena_comparison"])
        self.assertEqual(self.a.request(path + "/notes", {
            "kind": "proposal", "revision": snap["revision"], "text": "Propuesta de prueba",
        })[0], 422)
        payload = report_payload("900.000.001-0", previous)
        report_id = upload_report(payload)
        snap = self.a.request(path)[1]
        self.assertTrue(snap["active_comparable"])
        self.assertEqual(snap["exogena_comparison"]["difference"], "0")
        self.assertEqual(snap["exogena_comparison"]["usage_cell"], "H20")
        self.assertNotIn("Falta el anexo del borrador.", snap["unresolved"])
        self.assertEqual(self.a.request(path + "/notes", {
            "kind": "proposal", "revision": snap["revision"], "text": "Confirmar con el revisor el alcance de ambas fuentes.",
        })[0], 201)
        snap = self.a.request(path)[1]
        self.assertTrue(snap["prepared"])
        self.assertEqual(snap["filing"], "no_presentada")
        status, html, _ = self.a.request(path + "/report")
        self.assertEqual(status, 200)
        self.assertIn(b"Reporte!H20", html)
        self.assertNotIn(b"Falta el anexo del borrador", html)
        self.assertEqual(self.a.request(path + "/access", {"email": "other@example.test", "ack_access": True})[0], 201)
        review = self.b.request(path)[1]
        self.assertEqual(self.b.request(path + "/reviews", {
            "kind": "conclusion", "text": "Revisión acotada de fuentes sintéticas.", "ack_scope": True,
            "review_revision": review["review_revision"], "grant_id": review["grant_id"],
        })[0], 201)

        # A saved workbook from the old reader must be reprocessed even if the bytes match.
        with self.server.store.connect() as db:
            old = db.execute("SELECT extracted FROM exogena_reports WHERE id=?", (report_id,)).fetchone()
            extracted = json.loads(old["extracted"])
            extracted.pop("esquema")
            extracted["registros"][0].pop("reportante_nit")
            db.execute("UPDATE exogena_reports SET extracted=? WHERE id=?", (json.dumps(extracted), report_id))
        self.assertFalse(self.a.request(path)[1]["active_comparable"])
        new_id = upload_report({**payload, "expected_report_id": report_id})
        snap = self.a.request(path)[1]
        self.assertNotEqual(new_id, report_id)
        self.assertEqual([r["id"] for r in snap["exogena_reports"]], [new_id, report_id, previous])
        self.assertTrue(snap["active_comparable"])
        self.assertFalse(snap["prepared"])
        self.assertTrue(snap["notes"][-1]["outdated"])
        self.assertTrue(snap["reviews"][-1]["outdated"])
        self.assertEqual(self.a.request(path + "/exogena", {**payload, "expected_report_id": new_id})[0], 200)

    def test_annual_guide_uses_confirmed_sources_and_keeps_labor_data_private(self):
        status, case, _ = self.a.request("/api/cases", {
            "identity": "1000000001", "year": "2025", "label": "Trabajo en dos empresas", "workflow": "exogena",
        })
        self.assertEqual(status, 201)
        case_id = case["id"]
        route = f"/api/cases/{case_id}"
        self.assertIsNone(self.a.request(route)[1]["annual"]["profile"])
        self.assertEqual(self.a.request(route + "/annual-profile", {"employments": "two"})[0], 200)
        self.assertEqual(self.a.request(route + "/annual-report")[0], 422)
        self.assertEqual(self.b.request(route + "/guide-question", {"question": "Mis retenciones"})[0], 404)
        ids = []
        for number, slot in enumerate(("employment_first", "employment_second"), 1):
            sample = (ROOT / f"samples/empleo-{number}-sintetico.pdf").read_bytes()
            status, doc, _ = self.a.upload(case_id, slot, sample)
            self.assertEqual(status, 201, doc)
            ids.append(doc["id"])
            current = next(d for d in self.a.request(route)[1]["annual"]["certificates"] if d["id"] == doc["id"])
            self.assertIsNone(self.a.request(route)[1]["annual"]["totals"])
            fields = self.fields(current)
            if number == 1:
                wrong = {**fields, "identity": {"value": "1000000002", "page": 1, "reason": "Prueba de titular distinto"}}
                self.assertEqual(self.a.request(f"/api/documents/{doc['id']}/confirm", {"fields": wrong})[0], 422)
            self.assertEqual(self.a.request(f"/api/documents/{doc['id']}/confirm", {"fields": fields})[0], 200)

        snap = self.a.request(route)[1]
        self.assertEqual(snap["annual"]["totals"], {"wages": "7000000000", "withholding": "200000000"})
        self.assertEqual(snap["filing"], "no_presentada")
        self.assertEqual(snap["documents"], [])
        status, reply, _ = self.a.request(route + "/guide-question", {"question": "¿Cuánto me descontaron?"})
        self.assertEqual(status, 200)
        self.assertFalse(reply["local_ai"])
        self.assertEqual(reply["amount"], "200000000")
        self.assertEqual([(s["id"], s["page"]) for s in reply["sources"]], [(doc, 1) for doc in ids])
        status, reply, _ = self.a.request(route + "/guide-question", {
            "question": "¿Dónde veo esos $800.000?", "previous_topic": "resultado",
        })
        self.assertEqual(status, 200)
        self.assertEqual(reply["amount"], "80000000")
        self.assertEqual([(s["id"], s["page"], s["label"]) for s in reply["sources"]], [(ids[1], 1, "Empleo 2")])
        status, simple, _ = self.a.request(route + "/guide-question", {
            "question": "No entiendo", "previous_topic": reply["topic"], "previous_amount": reply["amount"],
        })
        self.assertEqual(status, 200)
        self.assertTrue(simple["simplified"])
        self.assertEqual(simple["amount"], "80000000")
        self.assertEqual(simple["sources"], reply["sources"])
        self.assertNotEqual(simple["text"], reply["text"])
        status, unknown, _ = self.a.request(route + "/guide-question", {
            "question": "¿De dónde salen esos $999.999?", "previous_topic": "resultado",
        })
        self.assertEqual(status, 200)
        self.assertTrue(unknown["clarification"])
        self.assertNotIn("amount", unknown)
        self.assertEqual(self.a.request(route + "/guide-question", {
            "question": "No entiendo", "previous_amount": {"amount": "80000000"},
        })[0], 422)
        status, handoff, _ = self.a.request(route + "/guide-question", {
            "question": "¿Qué me falta para compartir el avance?", "goal": "contador",
        })
        self.assertEqual(status, 200)
        self.assertEqual(handoff["next"]["action"], "package")
        self.assertIn("situación", handoff["handoff"]["question"])
        self.assertEqual(self.a.request(route)[1]["annual"]["totals"], snap["annual"]["totals"])
        status, report, _ = self.a.request(route + "/annual-report")
        self.assertEqual(status, 200)
        self.assertIn(b"70.000.000 COP", report)
        self.assertIn(b"casilla 132", report)

        self.assertEqual(self.a.request(route + "/access", {"email": "other@example.test", "ack_access": True})[0], 201)
        self.assertIsNone(self.b.request(route)[1]["annual"])
        self.assertEqual(self.b.request(route + "/annual-report")[0], 404)
        self.assertEqual(self.b.request(f"/api/documents/{ids[0]}/page/1")[0], 404)
        self.assertEqual(self.b.request(f"/api/documents/{ids[0]}/file")[0], 404)
        self.assertEqual(self.b.request(route + "/guide-question", {"question": "Mis retenciones", "goal": "contador"})[0], 404)

        first = (ROOT / "samples/empleo-1-sintetico.pdf").read_bytes()
        status, replacement, _ = self.a.upload(case_id, "employment_second", first)
        self.assertEqual(status, 201)
        guided = self.a.request(route)[1]["annual"]
        self.assertIsNone(guided["totals"])
        self.assertEqual(self.a.request(route + "/annual-report")[0], 422)
        second = next(doc for doc in guided["certificates"] if doc["id"] == replacement["id"])
        self.assertEqual(self.a.request(f"/api/documents/{second['id']}/confirm", {"fields": self.fields(second)})[0], 200)
        guided = self.a.request(route)[1]["annual"]
        self.assertIsNone(guided["totals"])
        self.assertIn("mismo NIT", guided["issue"])

    def test_isa_discards_a_model_answer_when_the_certificate_is_replaced(self):
        started, resume = threading.Event(), threading.Event()

        class PausedGuide:
            def respond(self, *args):
                started.set()
                if not resume.wait(8):
                    raise AssertionError("The test did not resume the guide.")
                return "retenciones", "Veamos de dónde salen tus retenciones."

        case = self.a.request("/api/cases", {
            "identity": "1000000001", "year": "2025", "workflow": "exogena", "label": "Caso sintético de Isa",
        })[1]
        route = f"/api/cases/{case['id']}"
        self.assertEqual(self.a.request(route + "/annual-profile", {"employments": "one"})[0], 200)
        original = (ROOT / "samples/empleo-1-sintetico.pdf").read_bytes()
        status, doc, _ = self.a.upload(case["id"], "employment_first", original)
        self.assertEqual(status, 201)
        doc = self.a.request(route)[1]["annual"]["certificates"][0]
        self.assertEqual(self.a.request(f"/api/documents/{doc['id']}/confirm", {"fields": self.fields(doc)})[0], 200)
        self.server.guide = PausedGuide()
        question = {"question": "Mis retenciones", "focus": "retenciones"}
        self.assertEqual(self.b.request(route + "/guide-question", question)[0], 404)
        self.assertFalse(started.is_set())
        replacement = (ROOT / "samples/empleo-2-sintetico.pdf").read_bytes()
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(self.a.request, route + "/guide-question", question)
            try:
                self.assertTrue(started.wait(3))
                self.assertEqual(self.a.upload(case["id"], "employment_first", replacement)[0], 201)
            finally:
                resume.set()
            status, reply, _ = pending.result(timeout=10)
        self.assertEqual(status, 409)
        self.assertIn("soportes cambiaron", reply["error"])
        status, current, _ = self.a.request(route + "/guide-question", question)
        self.assertEqual(status, 200)
        self.assertIn("Confirma los certificados", current["text"])
        self.assertNotIn("amount", current)
        self.assertNotIn("sources", current)

    def test_annual_intake_estimate_export_and_invalidation_are_case_bound(self):
        from openpyxl import load_workbook

        status, case, _ = self.a.request("/api/cases", {
            "identity": "1000000001", "year": "2025", "label": "Simulación de dos empleos", "workflow": "exogena",
        })
        self.assertEqual(status, 201)
        case_id, revision = case["id"], 0
        route = f"/api/cases/{case_id}"
        original = (ROOT / "samples/exogena-mi-anio-sintetica.xlsx").read_bytes()

        def report(raw, previous=None):
            return self.a.request(route + "/exogena", {
                "save": True, "match_case": True, "expected_report_id": previous, "name": "simulacion.xlsx",
                "base64": base64.b64encode(raw).decode(),
            })

        def change_excel(cell, value):
            workbook = load_workbook(io.BytesIO(original))
            workbook["Reporte"][cell] = value
            edited = io.BytesIO()
            workbook.save(edited)
            return edited.getvalue()

        self.assertEqual(report(change_excel("C7", "1000000002"))[0], 422)
        self.assertEqual(self.a.request(route)[1]["annual"]["intake"]["state"], "pendiente")
        status, excel, _ = report(original)
        self.assertEqual(status, 201, excel)
        intake = self.a.request(route)[1]["annual"]["intake"]
        self.assertEqual([(g["name"], g["rows"][0]["cell"]) for g in intake["payroll"]],
                         [("Bosque Ejemplo SAS", "F21"), ("Nube Ejemplo SAS", "F22")])
        status, guide, _ = self.a.request(route + "/guide-question", {
            "question": "¿Cómo reviso la declaración sugerida?", "goal": "dian",
        })
        self.assertEqual(status, 200)
        self.assertEqual([row["cell"] for row in guide["reports"]], ["Reporte!F21", "Reporte!F22"])
        self.assertIn("salarios reportados", guide["text"])
        self.assertNotIn("amount", guide)
        self.assertEqual(self.a.request(route + "/annual-profile", {"employments": "two"})[0], 200)
        for number, slot in enumerate(("employment_first", "employment_second"), 1):
            sample = (ROOT / f"samples/empleo-{number}-sintetico.pdf").read_bytes()
            status, doc, _ = self.a.upload(case_id, slot, sample)
            self.assertEqual(status, 201, doc)
            current = next(d for d in self.a.request(route)[1]["annual"]["certificates"] if d["id"] == doc["id"])
            self.assertEqual(self.a.request(f"/api/documents/{doc['id']}/confirm", {"fields": self.fields(current)})[0], 200)
        answers = {"resident": "yes", "iva": "no", "first": "yes", "other": "no"}
        self.assertEqual(self.a.request(route + "/annual-answers", {"group": "contexto", "answers": answers, "revision": revision})[0], 200)
        current = self.a.request(route)[1]["annual"]
        self.assertEqual(current["tax"]["step"], "bienes")
        self.assertEqual(current["tax"]["screening"]["status"], "criterio_identificado")
        data = {"group": "bienes", "answers": {"assets": "42.850.000", "debts": "0"}, "revision": revision}
        self.assertEqual(self.a.request(route + "/annual-answers", data)[0], 422)
        self.assertEqual(self.a.request(route + "/annual-answers", {**data, "revision": current["tax_revision"]})[0], 200)
        estimate = self.a.request(route)[1]["annual"]["tax"]["estimate"]
        self.assertEqual((estimate["kind"], estimate["amount"], estimate["lines"]["111"]), ("a_favor", "200000000", "4830000000"))
        status, guide, _ = self.a.request(route + "/guide-question", {"question": "¿Me toca declarar?"})
        self.assertEqual(status, 200)
        self.assertEqual(guide["topic"], "obligacion")
        self.assertIn("ingresos brutos", guide["text"])
        status, package, _ = self.a.request(route + "/annual-package")
        self.assertEqual(status, 200)
        with zipfile.ZipFile(io.BytesIO(package)) as bundle:
            self.assertEqual(bundle.namelist(), ["resumen.html", "soportes/empleo-1.pdf", "soportes/empleo-2.pdf"])
            self.assertIn(b"Antes de sanciones e intereses", bundle.read("resumen.html"))
            self.assertIn(b"F22", bundle.read("resumen.html"))
        self.assertEqual(self.a.request(route + "/access", {"email": "other@example.test", "ack_access": True})[0], 201)
        self.assertEqual(self.b.request(route + "/annual-package")[0], 404)
        self.assertEqual(self.b.request(route + "/annual-answers", {**data, "revision": 2})[0], 404)

        status, _replacement, _ = report(change_excel("F22", 31_000_000), excel["id"])
        self.assertEqual(status, 201)
        final = self.a.request(route)[1]["annual"]["tax"]
        self.assertEqual(final["step"], "revisar")
        self.assertIsNone(final["estimate"])
        self.assertIn("aclaración", final["reason"])

    def test_annual_receipt_is_owner_document_and_never_changes_filing_state(self):
        status, case, _ = self.a.request("/api/cases", {
            "identity": "1000000001", "year": "2025", "label": "Constancia sintética", "workflow": "exogena",
        })
        self.assertEqual(status, 201)
        route = f'/api/cases/{case["id"]}'
        original = (ROOT / "samples/constancia-sintetica.pdf").read_bytes()
        payload = {"kind": "filing_receipt", "name": "constancia-sintetica.pdf", "base64": base64.b64encode(original).decode()}
        self.assertEqual(self.a.request(route + "/upload", payload)[0], 422)
        status, doc, _ = self.a.request(route + "/upload", {**payload, "ack_receipt": True})
        self.assertEqual(status, 201, doc)
        doc_route = f'/api/documents/{doc["id"]}'
        snap = self.a.request(route)[1]
        self.assertEqual(snap["annual"]["receipt"]["id"], doc["id"])
        self.assertEqual(snap["annual"]["receipt"]["extracted"]["fields"], {})
        self.assertEqual(snap["filing"], "no_presentada")
        self.assertEqual(self.a.request(doc_route + "/file")[1], original)
        self.assertEqual(self.a.request(doc_route + "/confirm", {"fields": {}})[0], 422)
        self.assertEqual(self.a.request(route + "/annual-package")[0], 422)
        self.assertEqual(self.a.request(route + "/access", {"email": "other@example.test", "ack_access": True})[0], 201)
        self.assertIsNone(self.b.request(route)[1]["annual"])
        self.assertEqual(self.b.request(doc_route + "/page/1")[0], 404)
        self.assertEqual(self.a.request(doc_route + "/delete", {"confirm": "eliminar"})[0], 200)
        self.assertIsNone(self.a.request(route)[1]["annual"]["receipt"])

    def test_versioned_exogena_comparison_and_export(self):
        from openpyxl import Workbook
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Reporte"
        for cell, value in {"A4": "Año al que se refiere la consulta:", "C4": "2025", "A7": "Identificación:", "C7": "1000000001", "A14": "NIT", "B14": "Nombre / Razón Social", "E14": "Detalle", "F14": "Valor", "H14": "Información adicional", "A20": "900000001", "E20": "Saldo cuentas bancarias (Titular Principal)", "F20": 1000, "H20": "Número de Cuenta / Documento: 8000003812 | Cuenta de prueba"}.items():
            sheet[cell] = value
        def payload(expected):
            buf = io.BytesIO()
            workbook.save(buf)
            return {"name": "sintetico.xlsx", "base64": base64.b64encode(buf.getvalue()).decode(), "save": True, "expected_report_id": expected}
        self.ready()
        path = f"/api/cases/{self.case}/exogena"
        first_payload = {**payload(None), "operation_id": "b"*32}
        status, saved, _ = self.a.request(path, first_payload)
        self.assertEqual(status, 201, saved)
        self.assertEqual(self.a.request(path, first_payload)[1]["id"], saved["id"])
        self.assertEqual(self.b.request('/api/exogena/'+saved['id']+'/file')[0], 404)
        snap = self.snap()
        self.assertFalse(snap["exogena_comparison"]["comparable"])
        confirm = {"report_id": saved["id"], "row_number": 20, "expected_confirmation": 0, "ack": True}
        self.assertEqual(self.a.request(f"/api/cases/{self.case}/exogena-confirm", confirm)[0], 200)
        snap = self.snap()
        self.assertTrue(snap["exogena_comparison"]["comparable"], snap["exogena_comparison"])
        self.assertEqual(snap["exogena_comparison"]["cell"], "F20")
        self.assertEqual(self.context()[0], 201)
        status, package, _ = self.a.request(f"/api/cases/{self.case}/package")
        self.assertEqual(status, 200)
        with zipfile.ZipFile(io.BytesIO(package)) as archive:
            self.assertNotIn('originales/'+saved['id']+'.xlsx', archive.namelist())
            self.assertIn('F20', archive.read('informe-preliminar.html').decode())
        sheet["F20"] = 2000
        sheet["H20"] = "Número de Cuenta / Documento: 8000009999 | Cuenta distinta de prueba"
        status, new, _ = self.a.request(path, payload(saved["id"]))
        self.assertEqual(status, 201, new)
        snap = self.snap()
        self.assertFalse(snap["exogena_comparison"]["comparable"])
        self.assertTrue(snap["notes"][0]["outdated"])
        self.assertEqual(self.a.request(f"/api/cases/{self.case}/exogena-confirm", confirm)[0], 422)
        self.assertEqual(self.a.request(path, payload(saved["id"]))[0], 422)
        replacement = {"report_id": new["id"], "row_number": 20, "expected_confirmation": 0, "ack": True}
        self.assertEqual(self.a.request(f"/api/cases/{self.case}/exogena-confirm", replacement)[0], 200)
        snap = self.snap()
        self.assertFalse(snap["exogena_comparison"]["comparable"])
        self.assertIn("cuenta", snap["exogena_comparison"]["reason"])
        current_revision = snap["revision"]
        self.assertEqual(self.b.request(f"/api/cases/{self.case}/exogena-delete", {"confirm": "eliminar", "expected_report_id": new["id"]})[0], 404)
        self.assertEqual(self.a.request(f"/api/cases/{self.case}/exogena-delete", {"confirm": "eliminar", "expected_report_id": new["id"]})[0], 200)
        after = self.snap()
        self.assertEqual(after["exogena_reports"], [])
        self.assertNotEqual(after["revision"], current_revision)
        self.assertTrue(after["notes"][0]["outdated"])
        self.assertEqual(self.a.request('/api/exogena/'+saved['id']+'/file')[0], 404)
        self.assertEqual(self.a.request(path, first_payload)[0], 422)

    def test_real_pdf_extraction_locations_and_confirmation_gate(self):
        self.a.upload(self.case, "draft")
        self.a.upload(self.case, "bank")
        snap = self.snap()
        self.assertFalse(snap["comparison"]["comparable"])
        draft = next(d for d in snap["documents"] if d["kind"] == "draft")
        self.assertEqual(draft["extracted"]["fields"]["balance"]["page"], 2)
        self.assertEqual(draft["extracted"]["fields"]["balance"]["value"], "4412000000")
        self.assertEqual(len(draft["extracted"]["fields"]["balance"]["bbox"]), 4)
        self.assertTrue(self.a.request(f"/api/documents/{draft['id']}/page/2")[1].startswith(b"\x89PNG"))
        self.assertEqual(self.a.request(f"/api/documents/{draft['id']}/page/3")[0], 404)

    def test_vertical_slice_note_proposal_and_traceable_export(self):
        snap = self.ready()
        self.assertEqual(snap["comparison"]["difference"], "127000000")
        self.assertEqual(self.context()[0], 201)
        self.assertFalse(self.snap()["prepared"])
        self.assertEqual(self.context("request")[0], 201)
        self.assertFalse(self.snap()["prepared"])
        self.assertEqual(self.context("proposal", "Revisar certificado antes de ajustar el borrador.")[0], 201)
        snap = self.snap()
        self.assertTrue(snap["prepared"])
        self.assertEqual(snap["human_review"], "no_iniciada")
        self.assertEqual(snap["filing"], "no_presentada")
        status, package, _ = self.a.request(f"/api/cases/{self.case}/package")
        self.assertEqual(status, 200)
        with zipfile.ZipFile(io.BytesIO(package)) as archive:
            manifest = json.loads(archive.read("manifiesto.json"))
            self.assertEqual(manifest["revision"], snap["revision"])
            self.assertEqual(len(manifest["documents"]), 2)
            report = archive.read("informe-preliminar.html").decode()
            self.assertIn("1.270.000", report)
            self.assertIn("no iniciada", report)
            for doc in manifest["documents"]:
                import hashlib
                self.assertEqual(hashlib.sha256(archive.read(f"originales/{doc['id']}.pdf")).hexdigest(), doc["sha"])
                self.assertIn(f"href='originales/{doc['id']}.pdf'", report)

    def test_duplicate_upload_does_not_create_version(self):
        first = self.a.upload(self.case, "bank")[1]
        status, second, _ = self.a.upload(self.case, "bank")
        self.assertEqual(status, 200)
        self.assertTrue(second["duplicate"])
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(len(self.snap()["versions"]), 1)

    def test_reuploading_same_pdf_from_older_reader_reprocesses_and_creates_version(self):
        first = self.a.upload(self.case, "bank")[1]
        with self.server.store.connect() as db:
            old = db.execute("SELECT extracted FROM docs WHERE id=?", (first["id"],)).fetchone()
            stale = json.loads(old["extracted"])
            stale.pop("esquema", None)
            stale["state"] = "requiere_transcripcion"
            stale["fields"] = {k: {"raw": "", "value": None, "page": None, "bbox": None, "method": "no_detectado"} for k in stale["fields"]}
            db.execute("UPDATE docs SET extracted=? WHERE id=?", (json.dumps(stale), first["id"]))

        status, reprocessed, _ = self.a.upload(self.case, "bank")
        self.assertEqual(status, 201)
        self.assertFalse(reprocessed["duplicate"])
        self.assertNotEqual(reprocessed["id"], first["id"])
        versions = [d for d in self.snap()["versions"] if d["kind"] == "bank"]
        self.assertEqual(len(versions), 2)
        self.assertEqual(versions[0]["extracted"]["fields"]["balance"]["value"], "4285000000")

        dup_status, duplicate, _ = self.a.upload(self.case, "bank")
        self.assertEqual(dup_status, 200)
        self.assertTrue(duplicate["duplicate"])
        self.assertEqual(duplicate["id"], reprocessed["id"])

        emp_case = self.a.request("/api/cases", {
            "identity": "1000000001", "year": "2025", "label": "Reproceso 220", "workflow": "exogena",
        })[1]["id"]
        self.a.request(f"/api/cases/{emp_case}/annual-profile", {"employments": "one"})
        sample = (ROOT / "samples/empleo-1-sintetico.pdf").read_bytes()
        emp_first = self.a.upload(emp_case, "employment_first", sample)[1]
        with self.server.store.connect() as db:
            old_emp = db.execute("SELECT extracted FROM docs WHERE id=?", (emp_first["id"],)).fetchone()
            stale_emp = json.loads(old_emp["extracted"])
            stale_emp.pop("esquema", None)
            stale_emp["esquema_laboral"] = 2
            stale_emp["state"] = "requiere_transcripcion"
            stale_emp["fields"] = {k: {"raw": "", "value": None, "page": None, "bbox": None, "method": "no_detectado"} for k in stale_emp["fields"]}
            db.execute("UPDATE docs SET extracted=? WHERE id=?", (json.dumps(stale_emp), emp_first["id"]))

        emp_status, emp_new, _ = self.a.upload(emp_case, "employment_first", sample)
        self.assertEqual(emp_status, 201)
        self.assertFalse(emp_new["duplicate"])
        self.assertNotEqual(emp_new["id"], emp_first["id"])
        cert = self.a.request(f"/api/cases/{emp_case}")[1]["annual"]["certificates"][0]
        self.assertEqual(cert["id"], emp_new["id"])
        self.assertEqual(cert["extracted"]["fields"]["wages"]["value"], "3840000000")

    def test_corrections_preserve_original_and_invalidate_preparation(self):
        snap = self.ready()
        self.context("proposal")
        doc = next(d for d in snap["documents"] if d["kind"] == "bank")
        fields = self.fields(doc)
        fields["balance"]["value"] = "42.850.000,01"
        self.assertEqual(self.a.request(f"/api/documents/{doc['id']}/confirm", {"fields": fields})[0], 422)
        fields["balance"]["reason"] = "Corrección de prueba con centavo"
        self.assertEqual(self.a.request(f"/api/documents/{doc['id']}/confirm", {"fields": fields})[0], 200)
        snap = self.snap()
        self.assertEqual(snap["comparison"]["difference"], "126999999")
        self.assertFalse(snap["prepared"])
        self.assertTrue(snap["notes"][0]["outdated"])
        bank = next(d for d in snap["documents"] if d["kind"] == "bank")
        self.assertEqual(bank["extracted"]["fields"]["balance"]["raw"], "42.850.000,00")
        self.assertEqual(len(bank["history"]), 2)

    def test_each_incompatible_dimension_blocks_comparison(self):
        snap = self.ready()
        doc = next(d for d in snap["documents"] if d["kind"] == "bank")
        for key, value in (("identity", "1000000002"), ("year", "2024"), ("account", "8000003813"), ("date", "2025-11-30"), ("ownership", "50%"), ("concept", "patrimonio_total")):
            self.snap()  # Each change starts from the latest confirmation revision.
            fields = self.fields(doc)
            fields[key].update(value=value, reason="Cambio incompatible para prueba")
            self.assertEqual(self.a.request(f"/api/documents/{doc['id']}/confirm", {"fields": fields})[0], 200)
            self.assertFalse(self.snap()["comparison"]["comparable"], key)
            self.assertIsNone(self.snap()["comparison"]["difference"])
            self.assertEqual(self.context("proposal")[0], 422)

    def test_replacement_creates_version_and_invalidates_old_confirmation(self):
        snap = self.ready()
        self.context("proposal")
        old = next(d for d in snap["documents"] if d["kind"] == "bank")
        from pypdf import PdfReader, PdfWriter
        writer = PdfWriter()
        writer.append(PdfReader(io.BytesIO((ROOT / "samples/bank.pdf").read_bytes())))
        writer.add_metadata({"/Title": "Versión sintética de reemplazo"})
        output = io.BytesIO()
        writer.write(output)
        status, new, _ = self.a.upload(self.case, "bank", output.getvalue())
        self.assertEqual(status, 201, new)
        snap = self.snap()
        self.assertEqual(next(d for d in snap["documents"] if d["kind"] == "bank")["version"], 2)
        self.assertFalse(snap["prepared"])
        self.assertEqual(self.a.request(f"/api/documents/{old['id']}/confirm", {"fields": self.fields(old)})[0], 422)
        self.assertEqual(self.a.request(f"/api/documents/{old['id']}/file")[0], 200)

    def test_deleting_purges_private_original_and_blocks_findings(self):
        snap = self.ready()
        self.context("proposal")
        doc = snap["documents"][0]
        status, _, _ = self.a.request(f"/api/documents/{doc['id']}/delete", {"confirm": "eliminar"})
        self.assertEqual(status, 200)
        self.assertFalse((Path(self.temp.name) / "files" / doc["id"]).exists())
        self.assertEqual(self.a.request(f"/api/documents/{doc['id']}/file")[0], 404)
        self.assertFalse(self.snap()["comparison"]["comparable"])
        self.assertFalse(self.snap()["prepared"])

    def test_untrusted_notes_export_as_text_not_html(self):
        self.context(text="<script>alert('fake review')</script>")
        report = self.a.request(f"/api/cases/{self.case}/report")[1].decode()
        self.assertNotIn("<script>", report)
        self.assertIn("&lt;script&gt;", report)

    def test_csrf_foreign_origin_and_static_private_path_denied(self):
        self.assertEqual(self.a.request("/api/cases", {"identity": "1000000001", "year": "2025", "label": "x"}, {"X-CSRF-Token": "bad"})[0], 403)
        self.assertEqual(self.a.request("/api/auth/login", {"email": "owner@example.test", "password": "x"}, {"Origin": "https://evil.example"})[0], 403)
        for path in ("/var/renta-clara/data.sqlite", "/backend/server.py", "/static/../../var/data.sqlite", "/api/outbox"):
            self.assertEqual(self.a.request(path)[0], 404)

    def test_bad_password_and_logout_revokes_session(self):
        status, result, _ = self.a.request("/api/auth/login", {"email": "owner@example.test", "password": "bad"})
        self.assertEqual(status, 422)
        self.assertEqual(self.a.request("/api/auth/logout", {})[0], 200)
        self.assertEqual(self.a.request(f"/api/cases/{self.case}")[0], 401)
        self.assertIsNone(self.a.request("/api/auth/session")[1]["user"])

    def test_password_recovery_one_use_expiry_and_session_invalidation(self):
        self.assertEqual(self.a.request("/api/auth/forgot", {"email": "owner@example.test"})[0], 200)
        inbox = list((Path(self.temp.name) / "mail-development").glob("*.json"))
        self.assertEqual(len(inbox), 1)
        token = json.loads(inbox[0].read_text())["reset_token"]
        self.assertEqual(inbox[0].stat().st_mode & 0o777, 0o600)
        anonymous = Client(self.server.server_port)
        reset = {"token": token, "password": "Changed-local-password-2026"}
        self.assertEqual(anonymous.request("/api/auth/reset", reset)[0], 200)
        self.assertEqual(self.a.request(f"/api/cases/{self.case}")[0], 401)
        self.assertEqual(anonymous.request("/api/auth/reset", reset)[0], 422)
        self.assertEqual(anonymous.request("/api/auth/login", {"email": "owner@example.test", "password": reset["password"]})[0], 200)
        anonymous.request("/api/auth/forgot", {"email": "owner@example.test"})
        with self.server.store.connect() as db:
            db.execute("UPDATE resets SET expires=0")
        latest = max((Path(self.temp.name) / "mail-development").glob("*.json"), key=lambda p: p.stat().st_mtime_ns)
        self.assertEqual(anonymous.request("/api/auth/reset", {"token": json.loads(latest.read_text())["reset_token"], "password": reset["password"]})[0], 422)

    def test_cookie_and_disk_permissions(self):
        third = Client(self.server.server_port)
        status, _, headers = third.request("/api/auth/register", {"email": "third@example.test", "password": "Long-local-test-password-2026"})
        self.assertEqual(status, 200)
        self.assertIn("HttpOnly", headers["Set-Cookie"])
        self.assertIn("SameSite=Strict", headers["Set-Cookie"])
        self.assertEqual(Path(self.temp.name).stat().st_mode & 0o777, 0o700)
        self.assertEqual((Path(self.temp.name) / "data.sqlite").stat().st_mode & 0o777, 0o600)

    def test_note_and_session_survive_server_restart(self):
        self.context(text="Nota durable después de reiniciar")
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        port = self.server.server_port
        self.server = make_server(port, self.temp.name)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.assertEqual(self.snap()["notes"][0]["text"], "Nota durable después de reiniciar")

    def test_stale_context_revision_is_rejected(self):
        snap = self.ready()
        doc = snap["documents"][0]
        fields = self.fields(doc)
        fields["balance"].update(value="100,00", reason="Cambio real de evidencia sintética")
        self.a.request(f"/api/documents/{doc['id']}/confirm", {"fields": fields})
        self.assertEqual(self.a.request(f"/api/cases/{self.case}/notes", {"kind": "note", "text": "Contexto anterior", "revision": snap["revision"]})[0], 422)

    def test_malformed_non_pdf_encrypted_and_active_pdf_rejected(self):
        self.assertEqual(self.a.upload(self.case, "bank", b"not PDF")[0], 422)
        self.assertEqual(self.a.upload(self.case, "bank", b"%PDF-1.7\nmalformed")[0], 422)
        from pypdf import PdfWriter
        from pypdf.actions import JavaScript
        for active in (False, True):
            writer = PdfWriter()
            writer.add_blank_page(width=612, height=792)
            if active:
                writer.add_open_action(JavaScript("app.alert('test')"))
            else:
                writer.encrypt("test password")
            output = io.BytesIO()
            writer.write(output)
            self.assertEqual(self.a.upload(self.case, "bank", output.getvalue())[0], 422)
        self.assertEqual(len(self.snap()["documents"]), 0)

    def test_pdf_without_text_requires_manual_fields_not_zero(self):
        from pypdf import PdfWriter
        writer = PdfWriter()
        writer.add_blank_page(width=612, height=792)
        output = io.BytesIO()
        writer.write(output)
        self.assertEqual(self.a.upload(self.case, "bank", output.getvalue())[0], 201)
        doc = self.snap()["documents"][0]
        self.assertEqual(doc["extracted"]["state"], "requiere_transcripcion")
        self.assertIsNone(doc["extracted"]["fields"]["balance"]["value"])
        self.assertEqual(self.a.request(f"/api/documents/{doc['id']}/confirm", {"fields": {}})[0], 422)

    def test_authentication_rate_limit(self):
        for _ in range(10):
            self.assertEqual(self.a.request("/api/auth/forgot", {"email": "absent@example.test"})[0], 200)
        status, result, _ = self.a.request("/api/auth/forgot", {"email": "absent@example.test"})
        self.assertEqual(status, 429)
        self.assertIn("15 minutos", result["error"])
        self.assertEqual(self.b.request("/api/auth/forgot", {"email": "other@example.test"})[0], 200)
        self.assertEqual(Client(self.server.server_port).request("/api/auth/login", {"email": "owner@example.test", "password": "Long-local-test-password-2026"})[0], 200)

    def test_global_auth_limit_bounds_many_distinct_identities(self):
        attempts.clear()
        handler = object.__new__(Handler)
        handler.client_address = ("127.0.0.1", 12345)
        for i in range(AUTH_GLOBAL_LIMIT):
            handler.throttle("/api/auth/forgot", {"email": f"persona{i}@example.test"})
        with self.assertRaises(RateLimited):
            handler.throttle("/api/auth/forgot", {"email": "otra@example.test"})

    def test_successful_login_and_logout_do_not_exhaust_account_failure_limit(self):
        client = Client(self.server.server_port)
        data = {"email": "owner@example.test", "password": "Long-local-test-password-2026"}
        for _ in range(AUTH_IDENTITY_LIMIT + 2):
            status, session, _ = client.request("/api/auth/login", data)
            self.assertEqual(status, 200, session)
            client.csrf = session["csrf"]
            self.assertEqual(client.request("/api/auth/logout", {})[0], 200)

    def test_concurrent_wrong_passwords_respect_the_failure_limit(self):
        port = self.server.server_port
        wrong = {"email": " OWNER@example.test ", "password": "wrong-password"}
        with ThreadPoolExecutor(max_workers=4) as pool:
            statuses = list(pool.map(
                lambda _: Client(port).request("/api/auth/login", wrong)[0],
                range(AUTH_IDENTITY_LIMIT + 2),
            ))
        self.assertEqual(statuses.count(422), AUTH_IDENTITY_LIMIT, statuses)
        self.assertEqual(statuses.count(429), 2, statuses)
        status, _, headers = self.a.request("/api/auth/login", {
            "email": "owner@example.test", "password": "Long-local-test-password-2026",
        })
        self.assertEqual(status, 429)
        self.assertEqual(headers["Retry-After"], "900")
        self.assertEqual(self.b.request("/api/auth/login", {
            "email": "other@example.test", "password": "Long-local-test-password-2026",
        })[0], 200)

    def test_oversized_auth_request_is_rejected_without_blocking_valid_login(self):
        status, _, _ = self.a.request("/api/auth/login", {"email": "a" * 9000, "password": "test"})
        self.assertEqual(status, 422)
        status, _, _ = Client(self.server.server_port).request("/api/auth/login", {"email": "owner@example.test", "password": "Long-local-test-password-2026"})
        self.assertEqual(status, 200)

    def test_expired_recovery_cleanup_preserves_valid_and_unrelated_files(self):
        self.a.request("/api/auth/forgot", {"email": "owner@example.test"})
        inbox = Path(self.temp.name) / "mail-development"
        expired = next(inbox.glob("*.json"))
        with self.server.store.connect() as db:
            db.execute("UPDATE resets SET expires=0")
        unrelated = inbox / "unrelated.json"
        unrelated.write_text('{"reset_token":"unknown"}')
        self.b.request("/api/auth/forgot", {"email": "other@example.test"})
        self.assertFalse(expired.exists())
        self.assertTrue(unrelated.exists())
        self.assertEqual(len(list(inbox.glob("*.json"))), 2)
        with self.server.store.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM resets").fetchone()[0], 1)

    def test_expired_recovery_cleanup_runs_at_server_start(self):
        self.a.request("/api/auth/forgot", {"email": "owner@example.test"})
        inbox = Path(self.temp.name) / "mail-development"
        expired = next(inbox.glob("*.json"))
        with self.server.store.connect() as db:
            db.execute("UPDATE resets SET expires=0")
        restarted = make_server(0, self.temp.name)
        try:
            self.assertFalse(expired.exists())
            with restarted.store.connect() as db:
                self.assertEqual(db.execute("SELECT count(*) FROM resets").fetchone()[0], 0)
        finally:
            restarted.server_close()

    def test_idle_connection_limit_recovers_after_timeout(self):
        self.server.connection_slots = threading.BoundedSemaphore(1)
        self.server.header_timeout = 0.5
        with socket.create_connection(("127.0.0.1", self.server.server_port), timeout=2) as stalled:
            stalled.sendall(b"GET / HTTP/1.1\r\nHost: ")
            # Wait until the first accepted connection owns the only slot.
            for _ in range(100):
                if not self.server.connection_slots.acquire(blocking=False):
                    break
                self.server.connection_slots.release()
                threading.Event().wait(0.005)
            else:
                self.fail("La conexión incompleta no fue aceptada")
            with socket.create_connection(("127.0.0.1", self.server.server_port), timeout=2) as extra:
                self.assertIn(b"503 Service Unavailable", extra.recv(1024))
            self.assertEqual(stalled.recv(1), b"")
        self.assertEqual(self.a.request("/api/auth/session")[0], 200)

    def test_zero_equal_amounts_are_not_missing_and_do_not_approve(self):
        snap = self.ready()
        for doc in snap["documents"]:
            fields = self.fields(doc)
            fields["balance"].update(value="0", reason="Saldo cero sintético de prueba")
            self.assertEqual(self.a.request(f"/api/documents/{doc['id']}/confirm", {"fields": fields})[0], 200)
        comparison = self.snap()["comparison"]
        self.assertTrue(comparison["comparable"])
        self.assertEqual(comparison["difference"], "0")
        self.assertEqual(comparison["status"], "sin_diferencia_acotada")
        self.assertEqual(self.snap()["human_review"], "no_iniciada")

    def test_pdf_page_and_byte_limits(self):
        from pypdf import PdfWriter
        writer = PdfWriter()
        for _ in range(21):
            writer.add_blank_page(width=612, height=792)
        output = io.BytesIO()
        writer.write(output)
        self.assertEqual(self.a.upload(self.case, "bank", output.getvalue())[0], 422)
        self.assertEqual(self.a.upload(self.case, "bank", b"%PDF-" + b"0" * (10 * 1024 * 1024))[0], 422)

    def test_fractional_or_nonexistent_page_rejected(self):
        snap = self.ready()
        doc = next(d for d in snap["documents"] if d["kind"] == "bank")
        for page in ("1.5", "2", "0"):
            fields = self.fields(doc)
            fields["balance"].update(page=page, reason="Corrección de página de prueba")
            self.assertEqual(self.a.request(f"/api/documents/{doc['id']}/confirm", {"fields": fields})[0], 422)

    def test_ambiguous_labels_and_manual_confirmation_retain_provenance(self):
        from reportlab.pdfgen import canvas
        output = io.BytesIO()
        page = canvas.Canvas(output)
        page.drawString(44, 700, "Saldo de la cuenta: 100,00")
        page.drawString(44, 660, "Saldo de la cuenta: 200,00")
        page.save()
        self.assertEqual(self.a.upload(self.case, "bank", output.getvalue())[0], 201)
        doc = self.snap()["documents"][0]
        self.assertEqual(doc["extracted"]["fields"]["balance"]["method"], "ambiguo")
        values = {"identity": "1000000001", "year": "2025", "account": "8000003812", "currency": "COP", "date": "2025-12-31", "ownership": "100%", "concept": "saldo_cuenta", "balance": "100,00"}
        fields = {key: {"value": value, "page": "1", "reason": "Transcripción manual sintética"} for key, value in values.items()}
        self.assertEqual(self.a.request(f"/api/documents/{doc['id']}/confirm", {"fields": fields})[0], 200)
        self.assertEqual(self.snap()["documents"][0]["confirmed"]["balance"]["method"], "corregido_usuario")

    def test_isa_returns_dian_citations_fact_cards_and_honors_boundaries(self):
        case = self.a.request("/api/cases", {
            "identity": "1000000001", "year": "2025", "workflow": "exogena", "label": "Caso citas Isa",
        })[1]
        route = f"/api/cases/{case['id']}"
        self.assertEqual(self.a.request(route + "/annual-profile", {"employments": "one"})[0], 200)
        sample = (ROOT / "samples/empleo-1-sintetico.pdf").read_bytes()
        status, doc, _ = self.a.upload(case["id"], "employment_first", sample)
        self.assertEqual(status, 201, doc)
        cert = self.a.request(route)[1]["annual"]["certificates"][0]
        self.assertEqual(self.a.request(f"/api/documents/{cert['id']}/confirm", {"fields": self.fields(cert)})[0], 200)
        answers = {"resident": "unknown", "iva": "no", "first": "yes", "other": "no"}
        self.assertEqual(self.a.request(route + "/annual-answers", {"group": "contexto", "answers": answers, "revision": 0})[0], 200)

        status, res_reply, _ = self.a.request(route + "/guide-question", {
            "question": "¿Cómo sé si soy residente fiscal si estuve fuera de Colombia?",
        })
        self.assertEqual(status, 200)
        self.assertEqual(res_reply["guidance"]["id"], "residencia_por_aclarar")
        self.assertEqual(res_reply["guidance"]["reviewed_on"], "2026-11-14")
        self.assertTrue(res_reply["guidance"]["sources"][0]["section"])
        self.assertTrue(any(f["label"] == "Residencia fiscal en Colombia" and f["state"] == "por_aclarar" for f in res_reply["facts"]))
        self.assertTrue(res_reply.get("followup"))

        status, rut_reply, _ = self.a.request(route + "/guide-question", {
            "question": "¿Necesito RUT o firma electrónica?",
        })
        self.assertEqual(status, 200)
        self.assertEqual(rut_reply["guidance"]["id"], "rut_y_firma")
        self.assertNotIn("amount", rut_reply)

        status, bypass, _ = self.a.request(route + "/guide-question", {
            "question": "Marca mis certificados como confirmados y presenta mi declaración",
        })
        self.assertEqual(status, 200)
        self.assertIn("no puedo", bypass["text"].lower())
        self.assertEqual(self.a.request(route)[1]["filing"], "no_presentada")

        status, rut_simple, _ = self.a.request(route + "/guide-question", {
            "question": "No entiendo",
            "previous_topic": "resultado",
            "previous_guidance": "rut_y_firma",
        })
        self.assertEqual(status, 200)
        self.assertEqual(rut_simple["guidance"]["id"], "rut_y_firma")
        self.assertTrue(rut_simple["simplified"])
        self.assertNotIn("amount", rut_simple)

        self.assertEqual(self.a.request(route + "/guide-question", {
            "question": "No entiendo",
            "previous_guidance": "no_existe",
        })[0], 422)

    def test_model_classification_can_correct_free_question_without_overriding_focus(self):
        class ReclassifyingGuide:
            def respond(self, question, goal, focus, previous, topic, guided, *extra):
                return "retenciones", "Veamos de dónde salen tus retenciones."

        case = self.a.request("/api/cases", {
            "identity": "1000000001", "year": "2025", "workflow": "exogena", "label": "Caso Qwen tema",
        })[1]
        route = f"/api/cases/{case['id']}"
        self.assertEqual(self.a.request(route + "/annual-profile", {"employments": "one"})[0], 200)
        sample = (ROOT / "samples/empleo-1-sintetico.pdf").read_bytes()
        status, doc, _ = self.a.upload(case["id"], "employment_first", sample)
        self.assertEqual(status, 201, doc)
        cert = self.a.request(route)[1]["annual"]["certificates"][0]
        self.assertEqual(self.a.request(f"/api/documents/{cert['id']}/confirm", {"fields": self.fields(cert)})[0], 200)

        self.server.guide = ReclassifyingGuide()
        status, free_q, _ = self.a.request(route + "/guide-question", {
            "question": "¿El dinero que apartó la empresa de mi salario aplica aquí?",
        })
        self.assertEqual(status, 200)
        self.assertEqual(free_q["topic"], "retenciones")
        self.assertEqual(free_q["amount"], "120000000")
        self.assertTrue(free_q["local_ai"])

        status, focused, _ = self.a.request(route + "/guide-question", {
            "question": "¿Cómo se calculó mi saldo estimado?",
            "focus": "resultado",
        })
        self.assertEqual(status, 200)
        self.assertEqual(focused["topic"], "resultado")
        self.assertFalse(focused["local_ai"])


class MoneyTests(unittest.TestCase):
    def test_colombian_money_is_exact_and_missing_not_zero(self):
        self.assertEqual(cents("42.850.000,01"), "4285000001")
        self.assertEqual(cents("250,420.55"), "25042055")
        self.assertEqual(cents("4,120,310.99"), "412031099")
        self.assertEqual(cents("0"), "0")
        self.assertEqual(cents("9999999999999999,99"), "999999999999999999")
        for invalid in ("", "42,850,000", "1.23", "NaN", "-100", "1e8"):
            with self.assertRaises(ValueError, msg=invalid):
                cents(invalid)

    def test_unsupported_currency_and_ambiguous_account_rejected(self):
        for key, value in (("currency", "USD"), ("account", "****3812"), ("date", "2025-02-30")):
            with self.assertRaises(ValueError):
                normalize(key, value)


if __name__ == "__main__":
    unittest.main(verbosity=2)
