import unittest
from unittest.mock import patch

from reqcv.local_ai import Choice, Decisions, _safe_rewrite, analyze, prepare_draft
from reqcv.posting import parse_posting
from reqcv.schemas import AdaptRequest, Inputs


JOB = """About the role
North Park is looking for landscape designers to plan public gardens.
Responsibilities
Build gardens.
Requirements
Professional landscape design experience.
Ability to interpret technical drawings.
Availability of at least 20 hours per week.
Current residence in Brazil.
Compensation and working conditions
Working hours: Minimum of 20 hours per week
Hourly rate: negotiable
Contract type: fixed
Selection and onboarding process
Applicants must complete a technical assessment.
Location eligibility
Applicants must reside in Brazil and use an approved IP address."""
CV = """Jo Silva
Curitiba, PR, Brazil
Education
Garden Design
Courses
Drawing course, 20 hours per week
Academic and personal projects
I designed a personal garden for the class."""


def decide(job=JOB, resume=CV, ids=(4, 90, 3, 0)):
    results = Decisions(choices=[Choice(job=i, cv=cv, status="matched", kind="required")
                                 for i, cv in enumerate(ids, 1)])
    with patch("reqcv.local_ai._ask", return_value=results):
        return analyze(Inputs(job=job, resume=resume))


class EvidenceTests(unittest.TestCase):
    def test_hours_location_and_personal_projects(self):
        analysis = decide()
        self.assertEqual((analysis.role, analysis.company), ("Landscape Designer", "North Park"))
        self.assertEqual([f.status for f in analysis.findings], ["uncertain"] * 3 + ["matched"])
        self.assertIn("Projetos", analysis.findings[0].explanation)
        self.assertIn("IP", analysis.notes[0])
        self.assertEqual(analysis.findings[-1].resume_quote, "Curitiba, PR, Brazil")
        self.assertEqual(analysis.findings[1].resume_quote, "")
        self.assertTrue(all(f.job_quote in JOB for f in analysis.findings))

    def test_country_in_a_course_does_not_confirm_residence(self):
        analysis = decide(resume="Jo Test\nCourses\nGarden design, Brazil", ids=(0, 0, 0, 1))
        self.assertEqual(analysis.findings[-1].status, "uncertain")

    def test_inline_criteria_and_qualifications_without_a_fixed_occupation(self):
        vacancy = parse_posting("Cargo: Barista\nEmpresa: Café Azul\nRequisitos: Inglês; Moagem.\n"
                                "Desejável: Desenhos com leite.\nBenefícios\nTransporte.")
        self.assertEqual((vacancy.role, vacancy.company), ("Barista", "Café Azul"))
        self.assertEqual([c.kind for c in vacancy.criteria], ["required", "required", "desired"])
        self.assertEqual(parse_posting("Estamos contratando veterinária para o plantão.\nRequisitos: CRMV.").role,
                         "Veterinária")
        self.assertEqual(parse_posting("Mechanic\nRequirements\nWelding\nWelding.\nSalary: 3000").role, "Mechanic")
        self.assertEqual(len(parse_posting("Mechanic\nRequirements\nWelding\nWelding.\nSalary: 3000").criteria), 1)

    def test_generic_project_cannot_prove_code_review(self):
        result = decide("Requirements\nAbility to evaluate code and solve engineering problems.",
                        "Jo Silva\nProjects\nDeveloped an educational game.", (1,))
        self.assertEqual(result.findings[0].status, "uncertain")

    def test_one_paragraph_and_portuguese_headers(self):
        posting = parse_posting("Descrição completa da vaga " + JOB.replace("\n", " "))
        self.assertEqual(posting.company, "North Park")
        self.assertEqual(len(posting.criteria), 4)
        localized = parse_posting("Vaga para agente de viagens. Requisitos e qualificações: Inglês; CNH."
                                  " Benefícios: auxílio.")
        self.assertEqual([c.text for c in localized.criteria], ["Inglês", "CNH."])

    def test_shift_conflict_preserved_when_model_is_uncertain(self):
        choices = Decisions(choices=[Choice(job=1, cv=1, status="uncertain", kind="required")])
        with patch("reqcv.local_ai._ask", return_value=choices):
            result = analyze(Inputs(job="Obrigatório: Disponibilidade no período noturno.",
                                    resume="Jo Silva\nResumo\nSem disponibilidade à noite."))
        self.assertEqual(result.findings[0].status, "conflict")

    def test_only_skills_already_in_source_can_be_prioritized(self):
        draft = prepare_draft(AdaptRequest(job="Requisitos: Fotografia; Iluminação.",
                                           resume="Jo Silva\nHabilidades\nRedação | Fotografia"))
        self.assertEqual(draft.sections[0].lines, ["Fotografia | Redação"])

    def test_explicit_time_conflict(self):
        result = decide("Requirements\nAvailability of at least 20 hours per week.",
                        "Jo Silva\nSummary\nAvailable only 10 hours per week.", (1,))
        self.assertEqual(result.findings[0].status, "conflict")

    def test_adaptation_adds_target_only_as_objective(self):
        draft = prepare_draft(AdaptRequest(job=JOB, resume=CV))
        self.assertEqual(draft.sections[0].heading, "Objective")
        self.assertEqual(draft.sections[0].lines, ["Work as a Landscape Designer to build gardens."])
        self.assertFalse(any(b.heading == "Work Experience" for b in draft.sections))
        self.assertFalse(_safe_rewrite("Fiz consultas de vendas.", "Fiz consultas de vendas em SQL."))
        self.assertFalse(_safe_rewrite("Fiz consultas de vendas.", "Fiz 4 consultas de vendas."))
