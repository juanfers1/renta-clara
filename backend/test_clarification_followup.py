"""Synthetic regression checks for closing one answered clarification."""
import unittest
import io
import json
import zipfile
import test_shared_review as fixtures


class FollowupTests(unittest.TestCase):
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

    def respond(self, request_id):
        snap = self.snap()
        payload = {"kind":"response", "text":"Respuesta sintética del titular.", "revision":snap["revision"], "review_revision":snap["review_revision"], "response_to":request_id}
        self.assertEqual(self.a.request(f"/api/cases/{self.case}/notes", payload)[0], 201)

    def close(self, client, request_id):
        snap = client.request(f"/api/cases/{self.case}")[1]
        return client.request(f"/api/cases/{self.case}/reviews", {"kind":"followup", "text":"Leí la respuesta; el saldo sigue pendiente.", "request_id":request_id, "review_revision":snap["review_revision"], "grant_id":snap["grant_id"]})

    def test_incomplete_case_can_close_followup_without_claiming_approval(self):
        self.grant()
        request = self.event("request", "Por favor aclara esta cifra ficticia.")[1]["id"]
        self.respond(request)
        self.assertFalse(self.snap()["comparison"]["comparable"])
        self.assertEqual(self.event("comment", "Una observación no cierra por sí misma.")[0], 201)
        self.assertEqual(self.snap()["human_review"], "aclaracion_respondida")
        self.assertEqual(self.close(self.b, request)[0], 201)
        snap = self.snap()
        self.assertEqual(snap["human_review"], "observaciones_registradas")
        self.assertFalse(snap["prepared"])
        self.assertEqual(snap["filing"], "no_presentada")
        self.assertFalse(snap["comparison"]["comparable"])
        self.assertTrue(any("Falta" in item for item in snap["unresolved"]))
        self.assertEqual(snap["reviews"][-1]["closes_request"], request)
        self.assertEqual(self.close(self.b, request)[0], 422)
        report = self.a.request(f"/api/cases/{self.case}/report")[1].decode()
        self.assertIn("Seguimiento de aclaración cerrado", report)
        package = self.a.request(f"/api/cases/{self.case}/package")[1]
        with zipfile.ZipFile(io.BytesIO(package)) as archive:
            manifest = json.loads(archive.read("manifiesto.json"))
            self.assertEqual(manifest["reviews"][-1]["closes_request"], request)

    def test_another_reviewer_cannot_close_someone_elses_request(self):
        self.grant(); self.grant(email="outsider@example.test")
        request = self.event("request", "Necesito aclarar mi solicitud ficticia.")[1]["id"]
        self.respond(request)
        self.assertEqual(self.close(self.c, request)[0], 422)
        self.assertEqual(self.snap()["human_review"], "aclaracion_respondida")

    def test_other_pending_reviewers_remain_pending(self):
        self.grant(); self.grant(email="outsider@example.test")
        first = self.event("request", "Primera solicitud de prueba.")[1]["id"]
        second = self.event("request", "Segunda solicitud de prueba.", client=self.c)[1]["id"]
        self.respond(first)
        self.assertEqual(self.close(self.b, first)[0], 201)
        snap = self.snap()
        self.assertEqual(snap["human_review"], "requiere_aclaracion")
        self.assertEqual([item["id"] for item in snap["active_clarifications"]], [second])

    def test_changed_evidence_prevents_closing_an_old_followup(self):
        self.grant()
        request = self.event("request", "Pregunta de una versión anterior.")[1]["id"]
        self.respond(request)
        self.assertEqual(self.a.upload(self.case, "bank")[0], 201)
        reviewer = self.b.request(f"/api/cases/{self.case}")[1]
        self.assertEqual(reviewer["my_answered_clarifications"], [])
        self.assertEqual(self.close(self.b, request)[0], 422)
        self.assertEqual(self.snap()["human_review"], "solo_registros_anteriores")


if __name__ == "__main__":
    unittest.main()
