"""Shared-review HTTP contracts. All identities, storage and PDFs are synthetic."""
import io
import json
import threading
import unittest
import zipfile
import base64
import test_mvp as fixtures
from test_mvp import Client
from server import make_server


class SharedReviewTests(unittest.TestCase):
    setUp_base = fixtures.MVPTests.setUp
    tearDown = fixtures.MVPTests.tearDown
    snap = fixtures.MVPTests.snap
    fields = fixtures.MVPTests.fields
    ready = fixtures.MVPTests.ready
    context = fixtures.MVPTests.context

    def setUp(self):
        self.setUp_base()
        self.c = Client(self.server.server_port)
        self.c.register("outsider@example.test")

    def grant(self, client=None, email="other@example.test", **extras):
        return (client or self.a).request(f"/api/cases/{self.case}/access", {"email": email, "ack_access": True, **extras})

    def shared(self):
        return self.b.request(f"/api/cases/{self.case}")[1]

    def event(self, kind="comment", text="Observación sintética del saldo individual.", client=None, **extras):
        client = client or self.b
        snap = client.request(f"/api/cases/{self.case}")[1]
        return client.request(f"/api/cases/{self.case}/reviews", {"kind": kind, "text": text, "review_revision": snap["review_revision"], "grant_id": snap["grant_id"], "ack_scope": kind == "conclusion", **extras})

    def revoke(self, grant_id):
        return self.a.request(f"/api/cases/{self.case}/access/{grant_id}/revoke", {"confirm": "revocar"})

    def paths(self, snap):
        doc = snap["documents"][0]
        return [f"/api/cases/{self.case}", f"/api/cases/{self.case}/report", f"/api/cases/{self.case}/package", f"/api/documents/{doc['id']}/file", f"/api/documents/{doc['id']}/page/1"]

    def test_access_is_explicit_and_scoped_to_one_case(self):
        snap = self.ready()
        for path in self.paths(snap):
            self.assertEqual(self.b.request(path)[0], 404)
        self.assertEqual(self.grant()[0], 201)
        for path in self.paths(snap):
            self.assertEqual(self.b.request(path)[0], 200)
            self.assertEqual(self.c.request(path)[0], 404)
            self.assertEqual(Client(self.server.server_port).request(path)[0], 401)
        other = self.a.request("/api/cases", {"identity": "1000000001", "year": "2024", "label": "Otro caso privado"})[1]["id"]
        self.assertEqual(self.b.request("/api/cases/" + other)[0], 404)
        listing = self.b.request("/api/cases")[1]["cases"]
        self.assertEqual([(r["id"], r["role"]) for r in listing], [(self.case, "reviewer")])
        self.assertEqual(self.shared()["access"], [])
        self.assertEqual(self.snap()["role"], "owner")

    def test_shared_exogena_source_is_scoped_and_review_history_tracks_it(self):
        from openpyxl import Workbook
        self.ready()
        w = Workbook(); s = w.active; s.title = "Reporte"
        for cell, value in {"A4":"Año al que se refiere la consulta:", "C4":"2025", "A7":"Identificación:", "C7":"1000000001", "A14":"NIT", "B14":"Nombre / Razón Social", "E14":"Detalle", "F14":"Valor", "H14":"Información adicional", "A20":"900000001", "E20":"Saldo cuentas bancarias (Titular Principal)", "F20":1000, "H20":"Número de Cuenta / Documento: 8000003812 | prueba"}.items(): s[cell] = value
        b = io.BytesIO(); w.save(b)
        path = f"/api/cases/{self.case}/exogena"
        doc = self.a.request(path, {"name":"demo.xlsx", "base64":base64.b64encode(b.getvalue()).decode(), "save":True, "expected_report_id":None})[1]["id"]
        self.a.request(f"/api/cases/{self.case}/exogena-confirm", {"report_id":doc, "row_number":20, "expected_confirmation":0, "ack":True})
        self.assertEqual(self.b.request(f"/api/exogena/{doc}/file")[0], 404)
        grant = self.grant()[1]["id"]
        self.assertEqual(self.b.request(f"/api/exogena/{doc}/file")[0], 404)
        self.assertEqual(self.c.request(f"/api/exogena/{doc}/file")[0], 404)
        self.assertEqual(self.event()[0], 201)
        source = next(x for x in self.snap()["reviews"][0]["sources"] if x["kind"] == "exogena")
        self.assertEqual(source["cell"], "F20")
        self.assertEqual(self.revoke(grant)[0], 200)
        self.assertEqual(self.b.request(f"/api/exogena/{doc}/file")[0], 404)

    def test_reviewer_cannot_mutate_owner_data_or_delegate(self):
        snap = self.ready()
        grant = self.grant()[1]["id"]
        doc = snap["documents"][0]
        denied = [
            (f"/api/documents/{doc['id']}/confirm", {"fields": self.fields(doc)}),
            (f"/api/documents/{doc['id']}/delete", {"confirm": "eliminar"}),
            (f"/api/cases/{self.case}/notes", {"kind": "proposal", "text": "No soy el titular.", "revision": snap["revision"]}),
            (f"/api/cases/{self.case}/access", {"email": "outsider@example.test", "ack_access": True}),
            (f"/api/cases/{self.case}/access/{grant}/revoke", {"confirm": "revocar"}),
        ]
        for path, data in denied:
            self.assertEqual(self.b.request(path, data)[0], 404, path)
        self.assertEqual(self.b.upload(self.case, "bank")[0], 404)
        self.assertEqual(self.snap()["revision"], snap["revision"])
        self.assertFalse(self.snap()["prepared"])

    def test_grant_requires_ack_exact_existing_other_account(self):
        path = f"/api/cases/{self.case}/access"
        self.assertEqual(self.a.request(path, {"email": "other@example.test"})[0], 422)
        for email in ("owner@example.test", "missing@example.test", "other", "@example.test"):
            self.assertEqual(self.grant(email=email)[0], 422)
        self.assertEqual(self.grant(email=" OTHER@EXAMPLE.TEST ")[0], 201)
        self.assertEqual(len(self.snap()["access"]), 1)

    def test_grants_and_review_retries_are_idempotent(self):
        self.ready()
        grant = self.grant(operation_id="a" * 32)[1]
        self.assertEqual(self.grant(operation_id="a" * 32)[1], grant)
        self.assertTrue(self.grant()[1]["already_shared"])
        event = self.event(operation_id="b" * 32)[1]
        self.assertEqual(self.event(operation_id="b" * 32)[1], event)
        self.assertEqual(len(self.snap()["reviews"]), 1)
        self.assertEqual(self.event(text="Otro contenido en el mismo envío.", operation_id="b" * 32)[0], 422)

    def test_replaying_a_revoked_grant_cannot_report_it_as_active(self):
        grant = self.grant(operation_id="d" * 32)[1]["id"]
        self.assertEqual(self.revoke(grant)[0], 200)
        status, body, _ = self.grant(operation_id="d" * 32)
        self.assertEqual(status, 422)
        self.assertIn("revocado", body["error"])
        self.assertEqual(self.b.request(f"/api/cases/{self.case}")[0], 404)
        new_grant = self.grant(operation_id="e" * 32)[1]["id"]
        self.assertNotEqual(new_grant, grant)
        self.assertEqual(self.b.request(f"/api/cases/{self.case}")[0], 200)

    def test_owner_and_unshared_account_cannot_self_review(self):
        self.ready()
        self.assertEqual(self.event(client=self.a)[0], 422)
        self.assertEqual(self.c.request(f"/api/cases/{self.case}/reviews", {"kind": "comment", "text": "No autorizado"})[0], 404)

    def test_observation_request_and_conclusion_have_distinct_states(self):
        self.ready()
        self.grant()
        self.event()
        self.assertEqual(self.snap()["human_review"], "observaciones_registradas")
        self.event("request", "¿Qué documento explica esta diferencia al cierre?")
        self.assertEqual(self.snap()["human_review"], "requiere_aclaracion")
        self.event("conclusion", "Revisé solo la comparación; la causa sigue pendiente.")
        snap = self.snap()
        self.assertEqual(snap["human_review"], "revision_acotada_registrada")
        self.assertFalse(snap["prepared"])
        self.assertEqual(snap["filing"], "no_presentada")
        self.assertTrue(any("pendiente de explicación" in s for s in snap["unresolved"]))
        self.assertTrue(snap["reviews"][1]["superseded"])
        self.assertFalse(snap["reviews"][2]["superseded"])

    def test_conclusion_requires_comparable_sources_and_explicit_scope(self):
        self.grant()
        self.assertEqual(self.event("conclusion")[0], 422)
        self.ready()
        self.assertEqual(self.event("conclusion", ack_scope=False)[0], 422)
        self.assertEqual(self.event("comment", text="x")[0], 422)
        self.assertEqual(self.event("approved")[0], 422)
        self.assertEqual(self.event("conclusion")[0], 201)

    def test_field_correction_invalidates_review_and_preserves_old_source_value(self):
        snap = self.ready()
        self.grant()
        self.event("conclusion")
        doc = next(d for d in snap["documents"] if d["kind"] == "bank")
        fields = self.fields(doc)
        fields["balance"].update(value="42.000.000,00", reason="Corrección sintética desde el original")
        self.assertEqual(self.a.request(f"/api/documents/{doc['id']}/confirm", {"fields": fields})[0], 200)
        new = self.snap()
        self.assertEqual(new["human_review"], "solo_registros_anteriores")
        self.assertTrue(new["reviews"][0]["outdated"])
        source = next(s for s in new["reviews"][0]["sources"] if s["kind"] == "bank")
        self.assertEqual(source["fields"]["balance"]["value"], "4285000000")
        self.assertEqual(source["fields"]["balance"]["page"], 1)
        self.assertEqual(new["comparison"]["difference"], "212000000")

    def test_context_changes_invalidate_review_without_changing_evidence(self):
        self.ready()
        self.context("proposal")
        self.grant()
        self.event("conclusion")
        old = self.snap()
        self.context(text="Nueva explicación que el revisor no vio todavía.")
        new = self.snap()
        self.assertEqual(old["revision"], new["revision"])
        self.assertNotEqual(old["review_revision"], new["review_revision"])
        self.assertTrue(new["prepared"])
        self.assertTrue(new["reviews"][0]["outdated"])
        self.assertEqual(new["human_review"], "solo_registros_anteriores")

    def test_stale_revision_and_stale_grant_cannot_save(self):
        self.ready()
        self.grant()
        old = self.shared()
        self.context()
        self.assertEqual(self.event(review_revision=old["review_revision"])[0], 422)
        self.assertEqual(self.event(grant_id="f" * 32)[0], 422)
        self.assertEqual(self.snap()["reviews"], [])

    def test_revocation_denies_all_direct_paths_and_cached_writes(self):
        snap = self.ready()
        grant = self.grant()[1]["id"]
        old = self.shared()
        payload = {"kind": "conclusion", "text": "Revisión acotada de prueba, no aprobación.", "review_revision": old["review_revision"], "grant_id": grant, "ack_scope": True, "operation_id": "c" * 32}
        self.assertEqual(self.b.request(f"/api/cases/{self.case}/reviews", payload)[0], 201)
        self.assertEqual(self.revoke(grant)[0], 200)
        for path in self.paths(snap):
            self.assertEqual(self.b.request(path)[0], 404)
        self.assertEqual(self.b.request(f"/api/cases/{self.case}/reviews", payload)[0], 404)
        self.assertEqual(self.b.request("/api/cases")[1]["cases"], [])
        self.assertEqual(self.snap()["human_review"], "solo_registros_anteriores")
        self.assertTrue(self.snap()["reviews"][0]["access_revoked"])

    def test_new_grant_does_not_reactivate_old_review(self):
        self.ready()
        old_grant = self.grant()[1]["id"]
        self.event("conclusion")
        self.revoke(old_grant)
        new_grant = self.grant()[1]["id"]
        self.assertNotEqual(old_grant, new_grant)
        self.assertEqual(self.shared()["human_review"], "solo_registros_anteriores")
        self.assertEqual(self.event(grant_id=old_grant)[0], 422)
        self.event("conclusion")
        self.assertEqual(self.snap()["human_review"], "revision_acotada_registrada")
        self.assertTrue(self.snap()["reviews"][0]["access_revoked"])
        self.assertFalse(self.snap()["reviews"][1]["access_revoked"])

    def test_export_preserves_author_scope_sources_and_html_escaping(self):
        self.ready()
        self.grant()
        self.event("conclusion", "<script>No ejecutar</script> Revisión limitada a saldo COP.")
        status, raw, _ = self.b.request(f"/api/cases/{self.case}/package")
        self.assertEqual(status, 200)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            manifest = json.loads(archive.read("manifiesto.json"))
            report = archive.read("informe-preliminar.html").decode()
            event = manifest["reviews"][0]
            self.assertNotIn("author_email", event)
            self.assertEqual(event["review_revision"], manifest["review_revision"])
            self.assertEqual(len(event["sources"]), 2)
            self.assertNotIn("other@example.test", report)
            self.assertNotIn("<script>", report)
            self.assertIn("&lt;script&gt;", report)
            self.assertIn("no presentada", report)
            self.assertIn("condición profesional", report)
            for source in event["sources"]:
                self.assertNotIn("fields", source)
                self.assertIn(f"confirmación {source['revision_id']}", report)
            self.assertIn("solo los originales actuales, no las versiones históricas", report)

    def test_each_reviewer_has_independent_access_and_open_question_takes_priority(self):
        self.ready()
        grant_b = self.grant()[1]["id"]
        self.grant(email="outsider@example.test")
        self.event("conclusion")
        self.event("request", client=self.c)
        self.assertEqual(self.snap()["human_review"], "requiere_aclaracion")
        self.revoke(grant_b)
        self.assertEqual(self.c.request(f"/api/cases/{self.case}")[0], 200)
        self.assertEqual(self.b.request(f"/api/cases/{self.case}")[0], 404)

    def test_access_and_review_survive_server_restart(self):
        self.ready()
        self.grant()
        self.event("conclusion")
        expected = self.shared()["reviews"]
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.server = make_server(0, self.temp.name)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        for client in (self.a, self.b, self.c):
            client.base = f"http://127.0.0.1:{self.server.server_port}"
        self.assertEqual(self.shared()["reviews"], expected)
        self.assertEqual(self.shared()["human_review"], "revision_acotada_registrada")
        self.assertEqual(self.c.request(f"/api/cases/{self.case}")[0], 404)

    def test_deleted_original_is_denied_but_historical_review_remains(self):
        snap = self.ready()
        grant = self.grant()[1]["id"]
        self.event("conclusion")
        doc = snap["documents"][0]
        self.a.request(f"/api/documents/{doc['id']}/delete", {"confirm": "eliminar"})
        self.assertEqual(self.b.request(f"/api/documents/{doc['id']}/file")[0], 404)
        self.assertTrue(self.shared()["reviews"][0]["outdated"])
        self.assertNotIn("grant_id", self.shared()["reviews"][0])

    def test_replacement_preserves_reviewed_version_and_page_without_inheriting_review(self):
        from audit_fixtures import bank_replacement
        snap = self.ready()
        self.grant()
        self.event("conclusion")
        old = next(d for d in snap["documents"] if d["kind"] == "bank")
        status, result, _ = self.a.upload(self.case, "bank", bank_replacement())
        self.assertEqual(status, 201)
        new = next(d for d in self.snap()["documents"] if d["kind"] == "bank")
        self.assertEqual(new["id"], result["id"])
        self.assertEqual(self.a.request(f"/api/documents/{new['id']}/confirm", {"fields": self.fields(new)})[0], 200)
        current = self.shared()
        self.assertEqual(current["human_review"], "solo_registros_anteriores")
        self.assertEqual(current["comparison"]["difference"], "212000000")
        self.assertEqual(new["extracted"]["fields"]["balance"]["page"], 2)
        old_source = next(s for s in current["reviews"][0]["sources"] if s["kind"] == "bank")
        self.assertEqual(old_source["id"], old["id"])
        self.assertIsNone(old_source["fields"])
        owner_old_source = next(s for s in self.snap()["reviews"][0]["sources"] if s["kind"] == "bank")
        self.assertEqual(owner_old_source["fields"]["balance"]["page"], 1)
        self.assertEqual(self.b.request(f"/api/documents/{old['id']}/file")[0], 404)
        self.assertEqual(self.b.request(f"/api/documents/{old['id']}/page/1")[0], 404)
        self.assertEqual(self.a.request(f"/api/documents/{old['id']}/file")[0], 200)
        manifest = json.loads(zipfile.ZipFile(io.BytesIO(self.b.request(f"/api/cases/{self.case}/package")[1])).read("manifiesto.json"))
        self.assertTrue(manifest["reviews"][0]["outdated"])

    def test_concurrent_context_and_review_never_leave_stale_review_current(self):
        self.ready()
        self.grant()
        old = self.shared()
        barrier = threading.Barrier(2)
        result = []
        def review():
            barrier.wait()
            result.append(self.b.request(f"/api/cases/{self.case}/reviews", {"kind": "conclusion", "text": "Revisión concurrente acotada, sintética.", "review_revision": old["review_revision"], "grant_id": old["grant_id"], "ack_scope": True})[0])
        thread = threading.Thread(target=review)
        thread.start()
        barrier.wait()
        self.context(text="Información nueva en una ventana concurrente.")
        thread.join()
        self.assertIn(result[0], (201, 422))
        snap = self.snap()
        self.assertNotEqual(snap["human_review"], "revision_acotada_registrada")
        self.assertTrue(all(r["outdated"] for r in snap["reviews"]))


if __name__ == "__main__":
    unittest.main()
