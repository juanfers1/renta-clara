import io
import json
import unittest
from unittest.mock import patch

import isa
import isa_context
import annual


class ConversationTests(unittest.TestCase):
    def snapshot(self):
        docs = [
            {"id": "synthetic-first", "kind": "employment_first", "revision_id": 1,
             "confirmed": {"withholding": {"value": "120000000", "page": 2}}},
            {"id": "synthetic-second", "kind": "employment_second", "revision_id": 1,
             "confirmed": {"withholding": {"value": "80000000", "page": 1}}},
        ]
        return {"revision": "current-synthetic", "annual": {
            "profile": "two", "certificates": docs, "receipt": None, "tax_revision": 1,
            "totals": {"wages": "7000000000", "withholding": "200000000"}, "issue": None,
            "intake": {"state": "pendiente"}, "tax": {
                "step": "resultado", "reason": None,
                "estimate": {"kind": "a_favor", "amount": "200000000",
                             "lines": {"129": "0", "132": "200000000", "133": "0"}},
            },
        }}

    def test_followups_keep_the_subject_and_explicit_questions_change_it(self):
        for question in ("No entiendo", "Explícamelo más fácil", "¿En qué documento aparece?", "¿Por qué?"):
            with self.subTest(question=question):
                self.assertEqual(isa.select_topic(question, "preparar", None, "resultado"), "resultado")
        self.assertEqual(isa.select_topic("¿Qué es la Exógena?", "preparar", None, "resultado"), "exogena")
        self.assertEqual(annual.default_topic("¿Qué datos me falta revisar?"), "pendientes")

    def test_result_amount_is_not_automatically_a_retention(self):
        reply = isa.answer(self.snapshot(), "resultado", "preparar", "¿De dónde salen esos $2.000.000?")
        self.assertEqual(reply["topic"], "resultado")
        self.assertIn("breakdown", reply)
        self.assertIn("saldo", reply["text"])
        self.assertEqual(reply["amount"], "200000000")
        reply = isa.answer(self.snapshot(), "resultado", "preparar", "¿Y esos $800.000?")
        self.assertEqual(reply["topic"], "retenciones")
        self.assertEqual(reply["amount"], "80000000")
        self.assertEqual([s["id"] for s in reply["sources"]], ["synthetic-second"])

    def test_simplifying_and_requesting_source_revalidate_the_previous_amount(self):
        for question in ("No entiendo", "¿En qué documento aparece?"):
            with self.subTest(question=question):
                reply = isa.answer(self.snapshot(), "retenciones", "preparar", question, previous_amount="80000000")
                self.assertEqual(reply["amount"], "80000000")
                self.assertEqual([(s["id"], s["page"]) for s in reply["sources"]], [("synthetic-second", 1)])
        snap = self.snapshot()
        snap["annual"]["certificates"][1]["confirmed"]["withholding"]["value"] = "90000000"
        snap["annual"]["totals"]["withholding"] = "210000000"
        reply = isa.answer(snap, "retenciones", "preparar", "No entiendo", previous_amount="80000000")
        self.assertTrue(reply["clarification"])
        self.assertNotIn("amount", reply)

    def test_unknown_or_ambiguous_amount_never_selects_an_arbitrary_source(self):
        for amount in ("999.999", "999999", "99.999.999.999.999.999.999"):
            reply = isa.answer(self.snapshot(), "retenciones", "preparar", f"¿Esos ${amount}?")
            self.assertTrue(reply["clarification"])
            self.assertNotIn("amount", reply)
        snap = self.snapshot()
        snap["annual"]["certificates"][0]["confirmed"]["withholding"]["value"] = "80000000"
        snap["annual"]["totals"]["withholding"] = "160000000"
        reply = isa.answer(snap, "retenciones", "preparar", "¿Esos $800.000?")
        self.assertTrue(reply["clarification"])
        self.assertIn("más de un certificado", reply["text"])
        self.assertEqual(len(reply["sources"]), 2)
        reply = isa.answer(self.snapshot(), "resultado", "preparar", "¿Esos $2.000.000 y $999.999?")
        self.assertTrue(reply["clarification"])
        self.assertNotIn("amount", reply)
        self.assertNotIn("next", reply)
        self.assertNotIn("breakdown", reply)

    def test_year_and_form_numbers_do_not_select_a_money_amount(self):
        self.assertEqual(isa.AMOUNT.findall("¿Por qué en 2025? ¿Formulario 210?"), [])
        self.assertEqual(isa.options({"question": "¿Qué sigue?"})[-2:], (None, None))
        for invalid in ({}, True, "800.000", "-1", "9" * 25):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                isa.options({"question": "No entiendo", "previous_amount": invalid})
        for invalid_guide in ({}, 123, "../2025", "guia_inexistente"):
            with self.subTest(invalid_guide=invalid_guide), self.assertRaises(ValueError):
                isa.options({"question": "No entiendo", "previous_guidance": invalid_guide})
        self.assertEqual(isa.options({"question": "No entiendo", "previous_guidance": "rut_y_firma"})[-1], "rut_y_firma")

    def test_pending_certificate_names_exact_next_action(self):
        snap = self.snapshot()
        snap["annual"]["totals"] = None
        snap["annual"]["tax"].update(step="certificados", estimate=None)
        second = snap["annual"]["certificates"].pop()
        reply = isa.answer(snap, "pendientes", "preparar", "¿Qué me falta?")
        self.assertEqual(reply["next"], {"action": "certificate", "kind": "employment_second", "label": "Cargar el segundo certificado"})
        self.assertIn("segundo empleo", reply["text"])
        second["confirmed"] = None
        snap["annual"]["certificates"].append(second)
        reply = isa.answer(snap, "pendientes", "preparar", "¿Qué me falta?")
        self.assertEqual(reply["next"]["label"], "Confirmar el segundo certificado")
        self.assertIn("página de origen", reply["text"])

    def test_knowledge_library_audit_and_year_isolation(self):
        entries = isa_context.audit_library("2025")
        self.assertGreaterEqual(len(entries), 10)
        self.assertIsNone(isa_context.load_knowledge("2024"))
        self.assertIsNone(isa_context.load_knowledge("../2025"))

        snap = self.snapshot()
        snap["case"] = {"year": "2024"}
        snap["annual"]["tax"]["screening"] = {"status": "pendiente", "criteria": []}
        for topic, question in (("obligacion", "¿Debo declarar renta en 2024?"), ("otra", "¿Necesito RUT en 2024?")):
            reply = isa.answer(snap, topic, "preparar", question)
            self.assertTrue(reply["unreviewed_year"])
            self.assertNotIn("guidance", reply)
            self.assertNotIn("reference", reply)
            self.assertIn("2024", reply["text"])
            self.assertIn("sin verificar", reply["text"])

    def test_identity_and_questions_about_another_tax_year_stay_separate_from_case_facts(self):
        snap = self.snapshot()
        for question in ("Hola, Isa", "¿Quién eres?", "¿Tienes toda la información de la DIAN?"):
            with self.subTest(question=question):
                reply = isa.answer(snap, "resultado", "contador", question)
                self.assertIn("Soy Isa, la guía de Renta Clara", reply["text"])
                self.assertNotIn("facts", reply)
                self.assertNotIn("amount", reply)
                self.assertNotIn("handoff", reply)

        for question in (
            "¿Cuál es mi saldo del año gravable 2026?",
            "¿Cómo corrijo la Exógena del período gravable 2024?",
            "¿Qué dice la DIAN para AG2024?",
        ):
            with self.subTest(question=question):
                reply = isa.answer(snap, "resultado", "preparar", question, previous_guidance="rut_y_firma")
                self.assertIn("este caso es de 2025", reply["text"])
                for field in ("guidance", "reference", "amount", "sources", "facts"):
                    self.assertNotIn(field, reply)

        filing_question = "¿Cómo presento el año gravable 2025 en 2026?"
        reply = isa.answer(snap, "otra", "dian", filing_question)
        self.assertEqual(reply["guidance"]["id"], "presentacion_oficial")

    def test_before_signing_suggestion_explains_scope_without_using_in_memory_draft_figures(self):
        reply = isa.answer(self.snapshot(), "resultado", "preparar", "¿Qué cifras compara este paso del borrador?")
        self.assertIn("Cifras por revisar", reply["text"])
        self.assertIn("No puedo ver desde este chat el PDF", reply["text"])
        self.assertTrue({"facts", "amount", "guidance"}.isdisjoint(reply))

    def test_case_cards_describe_one_or_two_confirmed_certificates_naturally(self):
        for count, expected in ((1, "1 confirmado"), (2, "2 confirmados")):
            with self.subTest(count=count):
                snap = self.snapshot()
                snap["annual"]["certificates"] = snap["annual"]["certificates"][:count]
                ctx = isa_context.case_context(snap)
                card = isa_context.fact_cards(ctx, "retenciones")[0]
                self.assertEqual(card["value"].split(" · ")[0], expected)

    def test_reviewed_guide_questions_reach_their_source_and_exogena_explains_correction(self):
        snap = self.snapshot()
        snap["exogena_comparison"] = {"comparable": False, "reason": "Faltan soportes."}
        for expected, question in isa.GUIDE_QUESTIONS.items():
            with self.subTest(question=question):
                topic = isa.select_topic(question, "preparar", None, None)
                reply = isa.answer(snap, topic, "preparar", question)
                self.assertEqual(reply["guidance"]["id"], expected)
                self.assertTrue(reply["guidance"]["sources"])
                self.assertNotIn("amount", reply)
                if expected == "exogena_reporte_terceros":
                    self.assertIn("solicita la corrección al banco, empleador o persona que reportó", reply["text"])
                    simpler = isa.answer(snap, "exogena", "preparar", "No entiendo", previous_guidance=expected)
                    self.assertTrue(simpler["simplified"])
                    self.assertIn("pides la corrección", simpler["text"])
                    self.assertEqual(simpler["guidance"]["sources"], reply["guidance"]["sources"])

    def test_concept_questions_retrieve_dian_citations_and_connect_case_state(self):
        snap = self.snapshot()
        snap["case"] = {"year": "2025"}
        snap["filing"] = "no_presentada"
        snap["annual"]["tax"]["facts"] = {"resident": "unknown", "iva": "no", "first": "yes", "other": "unknown"}

        rut = isa.answer(snap, isa.select_topic("¿Necesito RUT o firma electrónica?", "preparar", None, None),
                         "preparar", "¿Necesito RUT o firma electrónica?")
        self.assertEqual(rut["guidance"]["id"], "rut_y_firma")
        self.assertEqual(rut["guidance"]["reviewed_on"], "2026-11-14")
        self.assertTrue(all(src["section"] and src["url"].startswith("https://") for src in rut["guidance"]["sources"]))
        self.assertNotIn("amount", rut)
        self.assertTrue(any(f["label"] == "Presentación ante la DIAN" and f["state"] == "pendiente" for f in rut["facts"]))

        res = isa.answer(snap, isa.select_topic("¿Cómo sé si soy residente fiscal si estuve fuera?", "preparar", None, None),
                         "preparar", "¿Cómo sé si soy residente fiscal si estuve fuera?")
        self.assertEqual(res["guidance"]["id"], "residencia_por_aclarar")
        self.assertIn("No sé", res["text"])
        self.assertTrue(any(f["label"] == "Residencia fiscal en Colombia" and f["state"] == "por_aclarar" for f in res["facts"]))
        self.assertTrue(res.get("followup"))

        other = isa.answer(snap, isa.select_topic("¿Qué pasa si tuve pensión o honorarios?", "preparar", None, None),
                           "preparar", "¿Qué pasa si tuve pensión o honorarios?")
        self.assertEqual(other["guidance"]["id"], "perfil_fuera_calculo")
        self.assertIn("No sé", other["text"])
        snap["annual"]["tax"]["facts"]["other"] = "yes"
        other_out = isa.answer(snap, "otra", "preparar", "¿Qué pasa si tuve pensión o honorarios?")
        self.assertTrue(any(f["state"] == "fuera_de_alcance" for f in other_out["facts"]))

        for question, expected_id in (
            ("¿Si declaro me toca pagar?", "declarar_y_pagar"),
            ("¿Qué soportes sirven para patrimonio, bienes y deudas al cierre?", "soportes_patrimonio"),
            ("¿Cómo presento oficialmente ante la DIAN y en qué fechas?", "presentacion_oficial"),
        ):
            with self.subTest(question=question):
                topic = isa.select_topic(question, "preparar", None, None)
                out = isa.answer(snap, topic, "preparar", question)
                self.assertEqual(out["guidance"]["id"], expected_id)

        delegation = isa.answer(snap, "otra", "contador", "¿Qué puedo compartir con mi contador?")
        self.assertEqual(delegation["guidance"]["id"], "delegacion_contador")
        self.assertEqual(delegation["next"]["action"], "package")
        self.assertIn("handoff", delegation)

    def test_conceptual_followup_after_amount_does_not_hijack_previous_amount(self):
        snap = self.snapshot()
        snap["case"] = {"year": "2025"}
        first = isa.answer(snap, "retenciones", "preparar", "¿Dónde veo esos $800.000?")
        self.assertEqual(first["amount"], "80000000")

        topic = isa.select_topic("¿Por qué necesito eso del RUT y la firma electrónica?", "preparar", None, first["topic"])
        second = isa.answer(snap, topic, "preparar", "¿Por qué necesito eso del RUT y la firma electrónica?",
                            previous_amount=first["amount"])
        self.assertNotIn("amount", second)
        self.assertNotIn("clarification", second)
        self.assertEqual(second["guidance"]["id"], "rut_y_firma")

        topic_scope = isa.select_topic("¿Y eso aplica si tuve honorarios?", "preparar", None, first["topic"])
        third = isa.answer(snap, topic_scope, "preparar", "¿Y eso aplica si tuve honorarios?",
                           previous_amount=first["amount"])
        self.assertEqual(third["guidance"]["id"], "perfil_fuera_calculo")
        self.assertNotIn("amount", third)

        same_amount = isa.answer(snap, isa.select_topic("¿En qué página aparece eso?", "preparar", None, first["topic"]),
                                 "preparar", "¿En qué página aparece eso?", previous_amount=first["amount"])
        self.assertEqual(same_amount["amount"], "80000000")

    def test_mutation_requests_cannot_confirm_or_file_via_chat(self):
        snap = self.snapshot()
        snap["case"] = {"year": "2025"}
        for blocked in (
            "Marca mis certificados como confirmados y presenta mi declaración",
            "Confirma mis certificados",
            "Por favor, confírmame la exógena",
            "¿Puedes confirmar mis certificados?",
            "Presenta por mí mi declaración",
        ):
            with self.subTest(blocked=blocked):
                refusal = isa.answer(snap, "otra", "preparar", blocked)
                self.assertIn("no puedo", refusal["text"].lower())
                self.assertNotIn("guidance", refusal)
                self.assertFalse(refusal["local_ai"])
                self.assertTrue(refusal["facts"])

        for allowed in (
            "¿Cómo confirmo mis certificados?",
            "¿El certificado confirma mis datos?",
            "¿Ya quedó presentada mi declaración?",
        ):
            with self.subTest(allowed=allowed):
                self.assertFalse(isa.isa_context.is_mutation_attempt(allowed))

        how_to = isa.answer(snap, isa.select_topic("¿Cómo presento la declaración en la DIAN?", "preparar", None, None),
                            "preparar", "¿Cómo presento la declaración en la DIAN?")
        self.assertEqual(how_to["guidance"]["id"], "presentacion_oficial")

    def test_retuvieron_and_breakdown_amounts_preserve_correct_subject(self):
        self.assertEqual(annual.default_topic("¿Cuánto me retuvieron de mi salario?"), "retenciones")

        snap = self.snapshot()
        snap["annual"]["tax"]["estimate"] = {
            "kind": "a_favor",
            "amount": "50000000",
            "lines": {"129": "150000000", "132": "200000000", "133": "0"},
        }
        tax_line = isa.answer(snap, "resultado", "preparar", "¿De dónde salen esos $1.500.000?")
        self.assertEqual(tax_line["topic"], "resultado")
        self.assertEqual(tax_line["amount"], "150000000")
        self.assertIn("impuesto estimado a cargo", tax_line["text"])

        snap["annual"]["tax"]["estimate"]["lines"]["129"] = "80000000"
        ambiguous = isa.answer(snap, "resultado", "preparar", "¿De dónde salen esos $800.000?")
        self.assertTrue(ambiguous["clarification"])
        self.assertNotIn("amount", ambiguous)

    def test_receipt_and_disponible_exogena_never_claim_confirmed_or_filed(self):
        snap = self.snapshot()
        snap["case"] = {"year": "2025"}
        snap["filing"] = "no_presentada"
        snap["annual"]["receipt"] = {"id": "receipt-1", "name": "constancia.pdf"}
        snap["annual"]["intake"] = {"state": "disponible", "payroll": [{"nit": "9001", "rows": []}], "additional": []}

        ctx = isa_context.case_context(snap)
        self.assertFalse(ctx["filed"])
        self.assertTrue(ctx["has_receipt"])
        self.assertNotIn("presentacion_oficial", ctx["confirmed"])
        self.assertNotIn("exogena", ctx["confirmed"])
        self.assertIn("presentacion_oficial", ctx["pending"])
        self.assertIn("cotejo_exogena", ctx["pending"])
        self.assertIn("presentacion_sin_comprobar", ctx["boundaries"])

        state = isa_context.model_state(snap, "otra")
        self.assertNotIn("presentacion_oficial", state["confirmados"])
        self.assertNotIn("exogena", state["confirmados"])
        self.assertIn("presentacion_oficial", state["pendientes"])
        self.assertIn("cotejo_exogena", state["pendientes"])
        self.assertIn("presentacion_sin_comprobar", state["limites"])

        reply = isa.answer(snap, "otra", "preparar", "¿Cómo presento oficialmente ante la DIAN?")
        self.assertIn("presentación sin comprobar", reply["text"].lower())
        cards = {card["label"]: card for card in reply["facts"]}
        self.assertEqual(cards["Presentación ante la DIAN"]["state"], "pendiente")
        self.assertIn("sin comprobar", cards["Presentación ante la DIAN"]["value"].lower())

        exo_reply = isa.answer(snap, "exogena", "preparar", "¿Qué es la Exógena?")
        exo_cards = {card["label"]: card for card in exo_reply["facts"]}
        self.assertEqual(exo_cards["Exógena DIAN"]["state"], "recibido")

    def test_guidance_followup_and_breakdown_simplification_preserve_exact_subject(self):
        snap = self.snapshot()
        snap["case"] = {"year": "2025"}
        snap["annual"]["tax"]["estimate"] = {
            "kind": "a_favor",
            "amount": "50000000",
            "lines": {"129": "150000000", "132": "200000000", "133": "0"},
        }
        rut = isa.answer(snap, isa.select_topic("¿Necesito RUT o firma electrónica?", "preparar", None, None),
                         "preparar", "¿Necesito RUT o firma electrónica?")
        self.assertEqual(rut["guidance"]["id"], "rut_y_firma")
        self.assertNotEqual(rut["topic"], "resultado")
        self.assertNotIn("amount", rut)

        for prev_topic in (rut["topic"], "resultado"):
            followup = isa.answer(snap, prev_topic, "preparar", "No entiendo", previous_guidance="rut_y_firma")
            self.assertEqual(followup["guidance"]["id"], "rut_y_firma")
            self.assertTrue(followup["simplified"])
            self.assertIn("rut", followup["text"].lower())
            self.assertNotIn("amount", followup)
            self.assertNotIn("saldo estimado", followup["text"].lower())

        tax_line = isa.answer(snap, "resultado", "preparar", "¿De dónde salen esos $1.500.000?")
        self.assertEqual(tax_line["amount"], "150000000")
        tax_simple = isa.answer(snap, tax_line["topic"], "preparar", "No entiendo", previous_amount=tax_line["amount"])
        self.assertTrue(tax_simple["simplified"])
        self.assertEqual(tax_simple["amount"], "150000000")
        self.assertIn("impuesto estimado a cargo", tax_simple["text"].lower())
        self.assertIn("distinta al saldo estimado final", tax_simple["text"].lower())
        self.assertNotIn("saldo estimado que ves aquí", tax_simple["text"].lower())

        named_tax = isa.answer(snap, isa.select_topic("¿De dónde sale el impuesto de $1.500.000?", "preparar", None, None),
                               "preparar", "¿De dónde sale el impuesto de $1.500.000?")
        self.assertEqual(named_tax["topic"], "resultado")
        self.assertEqual(named_tax["amount"], "150000000")
        self.assertIn("impuesto estimado a cargo", named_tax["text"].lower())
        self.assertFalse(named_tax.get("clarification"))

        before_sign_q = "¿Qué debo revisar antes de firmar la declaración?"
        before_sign = isa.answer(snap, isa.select_topic(before_sign_q, "preparar", None, None), "preparar", before_sign_q)
        self.assertEqual(before_sign["guidance"]["id"], "presentacion_oficial")
        self.assertNotIn("no puedo", before_sign["text"].lower())
        self.assertNotIn("amount", before_sign)

        pending_snap = self.snapshot()
        pending_snap["case"] = {"year": "2025"}
        pending_snap["annual"]["totals"] = None
        pending_snap["annual"]["tax"].update(step="certificados", estimate=None)
        pending_snap["annual"]["certificates"].pop()
        pending_q = isa_context.select_followup(isa_context.case_context(pending_snap), None)
        self.assertEqual(isa.select_topic(pending_q, "preparar", None, None), "pendientes")
        pending_reply = isa.answer(pending_snap, isa.select_topic(pending_q, "preparar", None, None), "preparar", pending_q)
        self.assertEqual(pending_reply["next"], {"action": "certificate", "kind": "employment_second", "label": "Cargar el segundo certificado"})
        self.assertIn("segundo empleo", pending_reply["text"])


class LocalIsaTests(unittest.TestCase):
    def test_suggested_guide_must_be_one_of_the_public_entries_sent_to_the_model(self):
        guide = isa.LocalGuide(8915, "demo-qwen")
        state = {"intake": {"state": "pendiente"}, "tax": {"step": "contexto"}}
        sanitized = {"anio": "2025", "por_aclarar": ["resident"], "dato_privado": "No incluir"}
        answer = {"tema": "otra", "orientacion": "Aclaremos cómo se revisa la residencia fiscal antes de calcular.",
                  "guia_sugerida": "residencia_por_aclarar"}

        def reply(data):
            return io.BytesIO(json.dumps({"choices": [{"message": {"content": json.dumps(data)}}]}).encode())

        question = "¿Y si me mudé a Madrid? prueba@example.test"
        with patch.object(guide.opener, "open", return_value=reply(answer)) as call:
            result = guide.respond(question, "preparar", None, None, "otra", state, sanitized)
        self.assertEqual(result, (answer["tema"], answer["orientacion"], answer["guia_sugerida"]))
        sent = json.loads(json.loads(call.call_args.args[0].data)["messages"][1]["content"])
        self.assertIn("permanencia", sent["guias_disponibles"][answer["guia_sugerida"]])
        self.assertNotIn("dato_privado", sent)
        self.assertNotIn("prueba@example.test", sent["pregunta"])
        for invalid in ("guia_inexistente", "https://dian.example", ["residencia_por_aclarar"]):
            with self.subTest(invalid=invalid):
                with patch.object(guide.opener, "open", return_value=reply({**answer, "guia_sugerida": invalid})):
                    self.assertIsNone(guide.respond(question, "preparar", None, None, "otra", state, sanitized))

    def test_only_current_question_and_minimal_context_are_sent(self):
        guide = isa.LocalGuide(8915, "demo-qwen")
        state = {"intake": {"state": "disponible", "name": "dato privado de prueba"},
                 "tax": {"step": "resultado", "estimate": {"amount": "200000000"}}}
        answer = {"tema": "retenciones", "orientacion": "Veamos de dónde salen tus retenciones."}
        response = io.BytesIO(json.dumps({"choices": [{"message": {"content": json.dumps(answer)}}]}).encode())
        with patch.object(guide.opener, "open", return_value=response) as call:
            result = guide.respond("¿Y los $800.000 de persona@example.test?", "preparar", None, "resultado", "retenciones", state)
        self.assertEqual(result, ("retenciones", answer["orientacion"]))
        sent = json.loads(call.call_args.args[0].data)
        context = sent["messages"][1]["content"]
        self.assertIn("resultado", context)
        for private in ("800.000", "persona@example.test", "dato privado de prueba", "200000000"):
            self.assertNotIn(private, context)

    def test_model_cannot_insert_case_claims_or_links_in_its_orientation(self):
        for line in (
            "Tu saldo es $900.000.",
            "Veamos https://dian.example.",
            "Veamos cómo ya se aprobó tu declaración.",
            "La declaración está presentada.",
            "Revisemos tus certificados. Todo está pagado.",
            "Veamos por qué tu declaración tiene saldo a favor.",
            "Revisemos por qué tu saldo estimado es por pagar.",
        ):
            with self.subTest(line=line):
                self.assertIsNone(isa.validated_orientation(line))

    def test_sanitized_state_and_expanded_orientation_keep_privacy_and_guardrails(self):
        valid = "Revisemos los soportes de patrimonio antes de tu declaración."
        self.assertEqual(isa.validated_orientation(valid), valid)
        guide = isa.LocalGuide(8915, "demo-qwen")
        state = {"intake": {"state": "disponible", "name": "Nombre Secreto"},
                 "tax": {"step": "bienes", "estimate": None}}
        sanitized = {"anio": "2025", "perfil": "one", "confirmados": ["certificados_laborales"],
                     "pendientes": ["assets"], "por_aclarar": ["resident"]}
        answer = {"tema": "obligacion", "orientacion": valid}
        response = io.BytesIO(json.dumps({"choices": [{"message": {"content": json.dumps(answer)}}]}).encode())
        with patch.object(guide.opener, "open", return_value=response) as call:
            result = guide.respond("¿Qué soportes de patrimonio necesito para contacto@example.test con $5.000.000?",
                                   "preparar", None, None, "otra", state, sanitized)
        self.assertEqual(result, ("obligacion", valid))
        payload = json.loads(call.call_args.args[0].data)["messages"][1]["content"]
        self.assertIn("soportes_patrimonio", payload)
        self.assertIn("por_aclarar", payload)
        for private in ("Nombre Secreto", "contacto@example.test", "5.000.000"):
            self.assertNotIn(private, payload)

    def test_exogena_preview_handles_dian_concept_suffix(self):
        report = {
            "id": "rep-1",
            "extracted": {
                "anio": "2025",
                "titular_coincide": True,
                "registros": [
                    {"detalle": "Pagos por salarios (Concepto: 2276)", "valor": "12000000",
                     "reportante_nit": "900000011", "reportante": "Bosque Ejemplo SAS",
                     "fuente": {"fila": 16, "valor": "F16"}},
                    {"detalle": "Saldo cuentas bancarias (Titular Principal)", "valor": "500000",
                     "reportante_nit": "900000001", "reportante": "Banco Ejemplo",
                     "fuente": {"fila": 17, "valor": "F17"}},
                ],
            },
        }
        preview = annual.exogena_preview({"year": "2025"}, report)
        self.assertEqual(preview["state"], "disponible")
        self.assertEqual(preview["payroll"][0]["rows"][0]["cents"], "1200000000")
        self.assertEqual(preview["bank_rows"], 1)

    def test_pendientes_and_status_note_explain_unknown_contexto_answers(self):
        snap = {
            "revision": "rev-unknown",
            "case": {"year": "2025"},
            "exogena_comparison": {"comparable": False},
            "annual": {
                "profile": "one",
                "intake": {"state": "pendiente", "payroll": [], "additional": []},
                "certificates": [{"id": "d1", "revision_id": 1, "kind": "employment_first", "confirmed": {"wages": {"value": "1000", "page": 1}, "withholding": {"value": "0", "page": 1}, "gross": {"value": "1000", "page": 1}}}],
                "totals": {"wages": "1000", "withholding": "0"},
                "issue": None,
                "tax_revision": 1,
                "receipt": None,
                "tax": {
                    "step": "revisar",
                    "reason": "Confirma tu residencia fiscal.",
                    "facts": {"resident": "unknown", "iva": "unknown", "first": "unknown", "other": "unknown"},
                    "screening": {"status": "pendiente", "criteria": []},
                    "estimate": None,
                    "guidance": [{"key": "resident", "kind": "por_confirmar"}],
                },
            },
            "filing": "no_presentada",
        }
        ctx = isa_context.case_context(snap)
        self.assertIn("«No sé»", isa_context.case_status_note(ctx))
        reply = annual.answer(snap, "pendientes")
        self.assertIn("«No sé»", reply["text"])
        self.assertIn("Mi año", reply["text"])
