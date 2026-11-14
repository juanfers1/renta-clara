import io
import json
import unittest
from unittest.mock import patch

import isa


class LocalIsaTests(unittest.TestCase):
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
        for line in ("Tu saldo es $900.000.", "Veamos https://dian.example.", "Veamos cómo ya se aprobó tu declaración.",
                     "La declaración está presentada.", "Revisemos tus certificados. Todo está pagado."):
            with self.subTest(line=line):
                self.assertIsNone(isa.validated_orientation(line))
