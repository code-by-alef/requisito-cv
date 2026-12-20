import unittest

from reqcv.coaching import coaching
from reqcv.local_ai import _assess, _safe_rewrite
from reqcv.posting import Criterion
from reqcv.schemas import AdaptRequest, Analysis, Finding
from reqcv.tailoring import tailor


def review(cv, text, quote=""):
    entry = Finding(requirement=text, job_quote=text, category="required", status="matched" if quote else "uncertain",
                    resume_quote=quote, explanation="Confira o trecho.")
    request = AdaptRequest(resume=cv, job="Vaga para vendedor\nRequisitos\n" + text, analysis=Analysis(findings=[entry]))
    draft, _, _ = tailor(request)
    return draft, coaching(request, draft)


class CoachingTests(unittest.TestCase):
    def test_highlight_an_activity_as_a_skill_only_after_confirmation(self):
        line = "Trabalhei em equipe para organizar um evento."
        draft, tips = review("Lia Teste\nProjetos\n" + line, "Trabalho em equipe", line)
        self.assertEqual(tips["pending"][0]["excerpt"], line)
        self.assertEqual(tips["pending"][0]["value"], "Trabalho em equipe")
        self.assertNotIn("Habilidades", draft.model_dump_json())

    def test_device_skills_are_not_invoices_or_repair_certificates(self):
        for text in ("Emissão de nota fiscal eletrônica", "Manutenção de equipamentos eletrônicos",
                     "Diploma de técnico em eletrônica"):
            _, tips = review("Lia Teste\nProjetos\nOrganizei documentos.", text)
            self.assertEqual(tips["pending"][0]["value"], "")
        req = Criterion("Facilidade com eletronico", "required")
        for line in ("Emiti notas fiscais eletrônicas.", "Curso de eletrônica.", "Sem facilidade com eletrônicos."):
            self.assertEqual(_assess(req, "matched", "skills", line)[0], "uncertain")
        self.assertEqual(_assess(req, "matched", "skills", "Uso equipamentos eletrônicos.")[0], "matched")

    def test_questions_recognize_informal_wording_and_block_invented_rewrites(self):
        _, tips = review("Lia Teste\nProjetos\nOrganizei documentos.", "Comunicativo e facil de aprender")
        self.assertEqual({t["label"] for t in tips["pending"]}, {"Comunicação", "Facilidade de aprendizado"})
        self.assertFalse(_safe_rewrite("Criei uma planilha para acompanhar as tarefas da loja.",
                                       "Com proatividade, criei uma planilha para acompanhar as tarefas da loja."))

    def test_computing_is_a_clue_and_does_not_confirm_electronics(self):
        req = "Facilidade com eletrônicos"
        line = "Criei um aplicativo para organizar reservas."
        draft, tips = review("Lia Teste\nProjetos\n" + line, req)
        self.assertEqual(_assess(Criterion(req, "required"), "matched", "projects", line)[0], "uncertain")
        self.assertEqual(tips["pending"][0]["excerpt"], line)
        self.assertEqual(tips["pending"][0]["section"], "Habilidades")
        self.assertNotIn("eletrônicos", draft.model_dump_json())

    def test_existing_skills_are_not_suggested_twice(self):
        draft, tips = review("Lia Teste\nHabilidades\nComunicação, organização e trabalho em equipe.",
                             "Facilidade de aprender")
        self.assertIn("Comunicação", tips["existing"])
        self.assertIn("Trabalho em equipe", tips["existing"])
        self.assertEqual(tips["pending"][0]["label"], "Facilidade de aprendizado")
        self.assertNotIn("aprendizado", draft.model_dump_json())
        self.assertTrue(all(t["label"] not in tips["existing"] for t in tips["optional"]))

    def test_english_and_multiple_skills(self):
        draft, tips = review("Jamie Test\nProjects\nContributed to a team assignment.", "Communication and teamwork")
        self.assertEqual([t["value"] for t in tips["pending"]], ["Communication", "Teamwork"])
        self.assertTrue(all(t["section"] == "Skills" for t in tips["pending"]))
        self.assertNotIn("Communication", draft.model_dump_json())

    def test_never_prefill_availability_credentials_or_numbers(self):
        for req in ("Disponibilidade de 20 horas por semana", "Certificação em segurança", "Experiência profissional"):
            _, tips = review("Lia Teste\nCursos\nIntrodução à escrita.", req)
            self.assertEqual(tips["pending"][0]["value"], "")
            self.assertEqual(tips["pending"][0]["section"], "Informações adicionais")
