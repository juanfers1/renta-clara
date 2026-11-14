"""Regression checks for the independent audit, using synthetic accounts only."""
import base64
import io
import json
import unittest
import zipfile
from openpyxl import Workbook
import test_shared_review as fixtures


class IndependentAuditFixes(unittest.TestCase):
    setUp = fixtures.SharedReviewTests.setUp
    setUp_base = fixtures.SharedReviewTests.setUp_base
    tearDown = fixtures.SharedReviewTests.tearDown
    snap = fixtures.SharedReviewTests.snap
    fields = fixtures.SharedReviewTests.fields
    ready = fixtures.SharedReviewTests.ready
    context = fixtures.SharedReviewTests.context
    grant = fixtures.SharedReviewTests.grant
    event = fixtures.SharedReviewTests.event
    revoke = fixtures.SharedReviewTests.revoke

    def report_payload(self):
        w = Workbook(); s = w.active; s.title = "Reporte"
        for cell, value in {"A4":"Año al que se refiere la consulta:", "C4":"2025", "A7":"Identificación:", "C7":"1000000001", "A14":"NIT", "B14":"Nombre / Razón Social", "E14":"Detalle", "F14":"Valor", "H14":"Información adicional", "A20":"900000001", "E20":"Saldo cuentas bancarias (Titular Principal)", "F20":1000, "H20":"Número de Cuenta / Documento: 8000003812 | prueba", "E21":"FILA_PRIVADA_NO_COMPARTIDA", "F21":9999}.items(): s[cell] = value
        b = io.BytesIO(); w.save(b)
        return {"name":"demo.xlsx", "base64":base64.b64encode(b.getvalue()).decode(), "save":True, "expected_report_id":None}

    def test_preparation_is_invalidated_but_old_proposal_is_preserved(self):
        self.ready(); self.context("proposal", "Propuesta sintética original para revisar.")
        self.assertTrue(self.snap()["prepared"])
        status, report, _ = self.a.request(f"/api/cases/{self.case}/exogena", self.report_payload())
        self.assertEqual(status, 201, report)
        snap = self.snap()
        self.assertFalse(snap["prepared"])
        self.assertTrue(snap["notes"][0]["outdated"])
        self.assertEqual(snap["notes"][0]["text"], "Propuesta sintética original para revisar.")
        self.context("proposal", "Propuesta revisada con la evidencia actual.")
        self.assertTrue(self.snap()["prepared"])

    def test_response_links_to_request_and_requires_new_review(self):
        self.ready(); self.grant()
        request = self.event("request", "¿Puedes aclarar la diferencia de esta cuenta?")[1]["id"]
        snap = self.snap()
        self.assertEqual(snap["human_review"], "requiere_aclaracion")
        data = {"kind":"response", "text":"La diferencia es un dato de prueba.", "revision":snap["revision"], "review_revision":snap["review_revision"], "response_to":request}
        self.assertEqual(self.a.request(f"/api/cases/{self.case}/notes", data)[0], 201)
        snap = self.snap()
        self.assertEqual(snap["human_review"], "aclaracion_respondida")
        self.assertTrue(snap["reviews"][-1]["response_received"])
        self.assertEqual(snap["notes"][-1]["response_to"], request)
        self.assertTrue(any("nueva revisión" in item for item in snap["unresolved"]))
        report = self.a.request(f"/api/cases/{self.case}/report")[1].decode()
        self.assertIn("Aclaración respondida · pendiente de nueva revisión", report)
        package = self.a.request(f"/api/cases/{self.case}/package")[1]
        with zipfile.ZipFile(io.BytesIO(package)) as archive:
            manifest = json.loads(archive.read("manifiesto.json"))
            self.assertTrue(manifest["reviews"][-1]["response_received"])
            self.assertEqual(manifest["notes"][-1]["response_to"], manifest["reviews"][-1]["id"])
        self.assertEqual(self.a.request(f"/api/cases/{self.case}/notes", data)[0], 422)
        self.assertEqual(self.event("conclusion", "Revisé la respuesta y el contexto sintético.")[0], 201)
        self.assertEqual(self.snap()["human_review"], "revision_acotada_registrada")

    def test_export_and_other_reviewers_do_not_receive_hidden_data(self):
        self.ready()
        self.context("request", "BORRADOR_PRIVADO_NO_ENVIADO")
        status, saved, _ = self.a.request(f"/api/cases/{self.case}/exogena", self.report_payload())
        self.assertEqual(status, 201, saved)
        self.assertEqual(self.a.request(f"/api/cases/{self.case}/exogena-confirm", {"report_id":saved["id"], "row_number":20, "expected_confirmation":0, "ack":True})[0], 200)
        old_grant = self.grant()[1]["id"]
        self.event("comment", "Observación de primer revisor ficticio.")
        self.revoke(old_grant)
        self.grant(email="outsider@example.test")
        status, view, _ = self.c.request(f"/api/cases/{self.case}")
        self.assertEqual(status, 200)
        self.assertEqual(view["reviews"][0]["author_email"], "Otra persona revisora")
        serialized = json.dumps(view)
        self.assertNotIn("other@example.test", serialized)
        self.assertNotIn("BORRADOR_PRIVADO_NO_ENVIADO", serialized)
        self.assertNotIn("FILA_PRIVADA_NO_COMPARTIDA", serialized)
        self.assertEqual(self.c.request('/api/exogena/'+saved['id']+'/file')[0], 404)
        status, package, _ = self.a.request(f"/api/cases/{self.case}/package")
        self.assertEqual(status, 200)
        with zipfile.ZipFile(io.BytesIO(package)) as archive:
            manifest = json.loads(archive.read('manifiesto.json'))
            self.assertNotIn('access', manifest)
            self.assertEqual(len(manifest['exogena_reports'][0]['registros']), 1)
            self.assertNotIn('originales/'+saved['id']+'.xlsx', archive.namelist())
            for name in ('manifiesto.json', 'informe-preliminar.html'):
                content = archive.read(name).decode()
                for hidden in ('other@example.test','outsider@example.test','BORRADOR_PRIVADO_NO_ENVIADO','FILA_PRIVADA_NO_COMPARTIDA'):
                    self.assertNotIn(hidden, content)

    def test_old_pdf_version_cannot_delete_newer_version(self):
        from audit_fixtures import bank_replacement
        first = self.a.upload(self.case, "bank")[1]["id"]
        second = self.a.upload(self.case, "bank", bank_replacement())[1]["id"]
        status, _, _ = self.a.request(f"/api/documents/{first}/delete", {"confirm":"eliminar"})
        self.assertEqual(status, 422)
        self.assertEqual(self.snap()["documents"][0]["id"], second)
        self.assertEqual(self.a.request(f"/api/documents/{second}/file")[0], 200)

    def test_grouped_identity_matches_but_formula_outside_amount_is_rejected(self):
        payload = self.report_payload()
        raw = base64.b64decode(payload["base64"])
        from openpyxl import load_workbook
        workbook = load_workbook(io.BytesIO(raw)); sheet = workbook["Reporte"]
        sheet["C7"] = "1.000.000.001"
        buffer = io.BytesIO(); workbook.save(buffer)
        payload.update(save=False, base64=base64.b64encode(buffer.getvalue()).decode())
        status, report, _ = self.a.request(f"/api/cases/{self.case}/exogena", payload)
        self.assertEqual(status, 200, report)
        self.assertTrue(report["titular_coincide"])
        sheet["H20"] = '="Número de Cuenta / Documento: 8000003812"'
        buffer = io.BytesIO(); workbook.save(buffer)
        payload["base64"] = base64.b64encode(buffer.getvalue()).decode()
        status, report, _ = self.a.request(f"/api/cases/{self.case}/exogena", payload)
        self.assertEqual(status, 422, report)

    def test_new_reset_invalidates_previous_and_cleans_consumed_mail(self):
        inbox = self.server.store.root / "mail-development"
        self.a.request("/api/auth/forgot", {"email":"owner@example.test"})
        first_file = next(inbox.glob("*.json"))
        old_token = json.loads(first_file.read_text())["reset_token"]
        self.a.request("/api/auth/forgot", {"email":"other@example.test"})
        self.a.request("/api/auth/forgot", {"email":"owner@example.test"})
        files = [json.loads(p.read_text()) for p in inbox.glob("*.json")]
        self.assertEqual(len(files), 2)
        new_token = next(x["reset_token"] for x in files if x["to"] == "owner@example.test")
        password = "Synthetic-reset-password-2026"
        self.assertEqual(self.a.request("/api/auth/reset", {"token":old_token, "password":password})[0], 422)
        self.assertEqual(self.a.request("/api/auth/reset", {"token":new_token, "password":password})[0], 200)
        self.assertEqual([json.loads(p.read_text())["to"] for p in inbox.glob("*.json")], ["other@example.test"])

    def test_restoring_extracted_value_does_not_keep_old_correction_reason(self):
        snap = self.ready(); doc = next(d for d in snap["documents"] if d["kind"] == "bank")
        fields = self.fields(doc)
        fields["balance"].update(value="40.000.000,00", reason="Corrección temporal ficticia")
        self.assertEqual(self.a.request(f"/api/documents/{doc['id']}/confirm", {"fields":fields})[0], 200)
        current = next(d for d in self.snap()["documents"] if d["kind"] == "bank")
        restored = {k:{"value":v["entered"], "page":v["page"], "reason":v["reason"]} for k,v in current["confirmed"].items()}
        restored["balance"]["value"] = "42.850.000,00"
        self.assertEqual(self.a.request(f"/api/documents/{doc['id']}/confirm", {"fields":restored})[0], 200)
        balance = next(d for d in self.snap()["documents"] if d["kind"] == "bank")["confirmed"]["balance"]
        self.assertEqual(balance["method"], "confirmado_usuario")
        self.assertEqual(balance["reason"], "")

    def test_only_latest_proposal_for_current_evidence_is_current(self):
        self.ready()
        self.context("proposal", "Primera propuesta sintética.")
        self.context("proposal", "Segunda propuesta sintética.")
        proposals = [n for n in self.snap()["notes"] if n["kind"] == "proposal"]
        self.assertEqual(sum(not n["superseded"] for n in proposals), 1)
        self.assertEqual(next(n for n in proposals if not n["superseded"])["text"], "Segunda propuesta sintética.")

    def test_request_remains_superseded_after_reply_and_pending_after_note(self):
        self.ready(); self.grant()
        first = self.event("request", "Primera pregunta sintética.")[1]["id"]
        second = self.event("request", "Segunda pregunta sintética.")[1]["id"]
        self.context("note", "Nota sintética antes de la respuesta.")
        snap = self.snap()
        self.assertEqual(snap["human_review"], "requiere_aclaracion")
        self.assertTrue(next(e for e in snap["reviews"] if e["id"] == first)["superseded"])
        self.assertTrue(next(e for e in snap["reviews"] if e["id"] == second)["response_pending"])
        response = {"kind":"response", "text":"Respuesta sintética del titular.", "revision":snap["revision"], "review_revision":snap["review_revision"], "response_to":second}
        self.assertEqual(self.a.request(f"/api/cases/{self.case}/notes", response)[0], 201)
        snap = self.snap()
        self.assertTrue(next(e for e in snap["reviews"] if e["id"] == first)["superseded"])
        self.assertTrue(next(e for e in snap["reviews"] if e["id"] == second)["response_received"])

    def test_other_reviewers_conclusion_does_not_close_pending_followup(self):
        self.ready(); self.grant()
        request = self.event("request", "Solicitud de revisión sintética.")[1]["id"]
        snap = self.snap()
        self.a.request(f"/api/cases/{self.case}/notes", {"kind":"response", "text":"Respuesta sintética enviada.", "revision":snap["revision"], "review_revision":snap["review_revision"], "response_to":request})
        self.grant(email="outsider@example.test")
        self.assertEqual(self.event("conclusion", "Otra persona revisó el caso sintético.", client=self.c)[0], 201)
        snap = self.snap()
        self.assertEqual(snap["human_review"], "aclaracion_respondida")
        self.assertTrue(any("Otra persona registró" in item for item in snap["unresolved"]))
        self.assertEqual(self.event("conclusion", "Revisé la respuesta a mi aclaración.")[0], 201)
        self.assertEqual(self.snap()["human_review"], "revision_acotada_registrada")

    def test_reviewer_sees_current_versions_and_no_audit_log(self):
        from audit_fixtures import bank_replacement
        self.ready(); self.grant()
        previous = next(d for d in self.snap()["documents"] if d["kind"] == "bank")
        current_id = self.a.upload(self.case, "bank", bank_replacement())[1]["id"]
        view = self.b.request(f"/api/cases/{self.case}")[1]
        self.assertEqual(view["audit"], [])
        self.assertNotIn(previous["id"], [doc["id"] for doc in view["versions"]])
        self.assertEqual(self.b.request(f"/api/documents/{previous['id']}/file")[0], 404)
        self.assertEqual(self.b.request(f"/api/documents/{current_id}/file")[0], 200)
        self.assertEqual(self.a.request(f"/api/documents/{previous['id']}/file")[0], 200)

    def test_reviewer_can_identify_own_review_without_exposing_email(self):
        self.ready(); self.grant()
        self.event("comment", "Comentario sintético propio.")
        self.assertEqual(self.b.request(f"/api/cases/{self.case}")[1]["reviews"][0]["author_email"], "Tú (persona revisora)")

    def test_excel_without_bank_balance_explains_why_it_cannot_compare(self):
        payload = self.report_payload()
        from openpyxl import load_workbook
        workbook = load_workbook(io.BytesIO(base64.b64decode(payload["base64"])))
        workbook["Reporte"]["E20"] = "Ingresos laborales"
        b = io.BytesIO(); workbook.save(b)
        payload["base64"] = base64.b64encode(b.getvalue()).decode()
        self.assertEqual(self.a.request(f"/api/cases/{self.case}/exogena", payload)[0], 201)
        comparison = self.snap()["exogena_comparison"]
        self.assertFalse(comparison["comparable"])
        self.assertIn("no incluye filas", comparison["reason"])

    def test_identity_with_grouped_points_is_normalized_at_case_creation(self):
        from extraction import normalize
        self.assertEqual(normalize("identity", "1.000.000.001"), "1000000001")
        self.assertEqual(self.a.request("/api/cases", {"identity":"1.000.000.001", "year":"2025", "label":"Otro caso ficticio"})[0], 201)
        with self.assertRaises(ValueError):
            normalize("identity", "10.00.000.001")
        with self.assertRaises(ValueError):
            normalize("account", "800.000.3812")
