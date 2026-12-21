import unittest

from unittest.mock import patch

from reqcv.local_ai import Choice, Decisions, _safe_rewrite, analyze
from reqcv.schemas import Inputs
from reqcv.schemas import AdaptRequest
from reqcv.tailoring import tailor


class TailoringTests(unittest.TestCase):
    def test_focus_preserves_authorship_and_keeps_the_original_for_undo(self):
        job = "Quality Engineer\nRequirements\nReview code and diagnose errors.\nProfessional experience."
        cv = """Jamie Lee
Summary
I am seeking my first job. I helped a team develop a booking tool.
Projects
Design | CSS
Created a color palette.
Calendar | JavaScript
Validated overlapping appointments.
Added a date filter."""
        draft, changes, _ = tailor(AdaptRequest(job=job, resume=cv))
        self.assertEqual(draft.sections[1].lines, ["I helped a team develop a booking tool."])
        self.assertEqual(draft.sections[2].lines, [
            "Calendar | JavaScript", "Validated overlapping appointments.", "Added a date filter.",
            "Design | CSS", "Created a color palette."])
        self.assertEqual([c["kind"] for c in changes], ["objective", "summary", "projects"])
        self.assertIn("seeking my first job", changes[1]["original"][0])
        self.assertNotIn("Professional experience", draft.model_dump_json())

    def test_generic_objective_can_be_undone_without_adding_unverified_skills(self):
        job = "Tradutor\nRequisitos\nEspanhol\nRevisão\nAlemão."
        cv = "Júlia Lima\nResumo\nBusco uma oportunidade. Traduzi manuais de manutenção de motores.\nHabilidades\nDesign, Espanhol"
        draft, changes, _ = tailor(AdaptRequest(job=job, resume=cv))
        self.assertEqual(draft.sections[1].lines, ["Tenho habilidades em Espanhol. Traduzi manuais de manutenção de motores."])
        self.assertEqual(draft.sections[2].lines, ["Espanhol"])
        self.assertEqual(changes[2]["original"], ["Design, Espanhol"])
        self.assertNotIn("Alemão", draft.model_dump_json())
        self.assertEqual(changes[2]["original"], ["Design, Espanhol"])

    def test_limitations_and_ambiguous_project_boundaries_are_kept(self):
        job = "Archivist\nRequirements\nCataloguing."
        cv = """Jamie Lee
Summary
I am seeking only remote work. I contributed to a library project.
Projects
School library
Cataloguing | Python
Digitized the files."""
        draft, changes, _ = tailor(AdaptRequest(job=job, resume=cv))
        self.assertEqual([c["kind"] for c in changes], ["objective"])
        self.assertIn("only remote work", draft.sections[1].lines[0])
        self.assertEqual(draft.sections[2].lines[0], "School library")

    def test_rewrite_must_not_inflate_a_contribution_or_imply_code_review(self):
        self.assertFalse(_safe_rewrite("Helped implement a stock counter.", "Implemented a stock counter."))
        self.assertFalse(_safe_rewrite("I wrote code for the calendar.", "I reviewed code for the calendar."))
        self.assertFalse(_safe_rewrite("Built a calendar for customers.", "Led a calendar for customers."))
        self.assertTrue(_safe_rewrite("I helped validate customer records.", "Helped validate customer records."))


class CrossRoleTests(unittest.TestCase):
    def compare(self, requirement, cv):
        choices = Decisions(choices=[Choice(job=1, cv=1, kind="required", status="matched")])
        with patch("reqcv.local_ai._ask", return_value=choices):
            return analyze(Inputs(job="Requisitos\n" + requirement, resume="Alex Lima\n" + cv)).findings[0]

    def test_an_unrelated_quote_does_not_hide_an_explicit_shift_conflict(self):
        result = self.compare("Disponibilidade no período noturno.",
                              "Resumo\nOrganizei os pedidos.\nExperiência\nSem disponibilidade à noite.")
        self.assertEqual(result.status, "conflict")
        self.assertIn("noite", result.resume_quote)
        result = self.compare("Disponibilidade no período noturno.", "Educação\nCurso noturno.")
        self.assertEqual(result.status, "uncertain")

    def test_exact_skills_and_generic_tools_remain_distinct(self):
        cv = "Resumo\nParticipei de uma feira.\nHabilidades\nExcel, organização e comunicação."
        self.assertEqual(self.compare("Conhecimento de Excel.", cv).status, "matched")
        self.assertEqual(self.compare("Excel avançado.", cv).status, "uncertain")
        self.assertEqual(self.compare("Atendimento ao público.", cv).status, "uncertain")
        self.assertEqual(self.compare("Operação de caixa.", cv).status, "uncertain")
        self.assertEqual(self.compare("Conferência de documentos.", cv).status, "uncertain")
        self.assertEqual(self.compare("Operação de caixa.", "Experiência\nOperei o caixa e recebi pagamentos.").status, "matched")

    def test_language_level_cannot_come_from_another_language(self):
        cv = "Languages\nNative French | Basic English"
        self.assertEqual(self.compare("Fluent English.", cv).status, "uncertain")
        self.assertEqual(self.compare("Fluent French.", cv).status, "matched")

    def test_same_resume_suggests_different_emphasis_without_inventing_a_job(self):
        cv = ("Ariel Dias\nResumo\nBusco uma oportunidade. Tenho interesse em arte. "
              "Participei da organização de uma feira de livros.\nHabilidades\nComunicação, organização e Excel.")
        for role, skill in [("Atendente", "comunicação"), ("Auxiliar de compras", "Excel"), ("Aprendiz", "organização")]:
            request = AdaptRequest(job=role + "\nRequisitos\n" + skill + ".\nDesejável: Italiano.", resume=cv)
            draft, changes, _ = tailor(request)
            self.assertEqual(draft.sections[0].lines, [f"Atuar como {role}."])
            summary = draft.sections[1].lines[0]
            self.assertIn(skill.lower(), summary.lower().split(".")[0])
            self.assertNotIn("Italiano", summary)
            self.assertNotIn("interesse em arte", summary)
            self.assertIn("interesse em arte", changes[1]["original"][0])
            self.assertNotIn("Experiências anteriores", draft.model_dump_json())
