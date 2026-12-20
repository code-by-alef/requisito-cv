import unittest

from reqcv.local_ai import _safe_rewrite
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
        self.assertEqual(draft.sections[1].lines, ["Traduzi manuais de manutenção de motores."])
        self.assertEqual(draft.sections[2].lines, ["Espanhol, Design"])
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
