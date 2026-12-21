import unittest
from unittest.mock import patch

from reqcv.coaching import coaching
from reqcv.documents import ats_docx, read_docx, verify_order
from reqcv.local_ai import Choice, Decisions, _assess, analyze
from reqcv.posting import Criterion, parse_posting
from reqcv.schemas import AdaptRequest, Inputs, group
from reqcv.tailoring import tailor


GENERAL = """Descrição completa da vaga
Venha fazer parte de nossa equipe!
**Responsabilidades e atribuições**
- Apoiar nas rotinas administrativas;
- Realizar organização e atualização de documentos e planilhas;
- Auxiliar no atendimento interno e externo.
**Requisitos e qualificações**
- Conhecimento básico em Pacote Office;
- Boa comunicação e organização;
- Vontade de aprender e se desenvolver profissionalmente;
- Facilidade para trabalhar em equipe.
**Informações adicionais**
Vale-transporte
Auxílio para cursos de programação"""

CANDIDATE = """Rafa Teste
Objetivo
Estágio em informática
Resumo
Busco minha primeira oportunidade em TI. Programei um aplicativo de agenda.
Habilidades
Conhecimentos em JavaScript e Python. Git, Microsoft Excel, comunicação e organização.
Trabalho em equipe, adaptabilidade e resolução de problemas.
Educação
Tecnologia da informação
Projetos
Agenda | Python
Desenvolvi uma aplicação para reservas.
Validei conflitos entre horários."""


def section(draft, name):
    return " ".join(line for s in draft.sections if group(s.heading) == name for line in s.lines)


class TargetingTests(unittest.TestCase):
    def test_summary_links_each_action_to_its_project_without_repeating_the_whole_bullet(self):
        job = "Software Developer\nResponsibilities\nEvaluate code.\nRequirements\nTesting."
        cv = ("Sami Test\nSkills\nPython, Git\nProjects\nShop | Python\n"
              "Validated order totals and applied a discount.\nEvents | Python\n"
              "Built a calendar that automatically detects conflicting times.")
        draft = tailor(AdaptRequest(job=job, resume=cv))[0]
        summary = section(draft, "summary")
        self.assertIn("validating order totals in Shop", summary)
        self.assertIn("detecting conflicting times in Events", summary)
        self.assertNotIn("applied a discount", summary)
        self.assertIn("applied a discount", section(draft, "projects"))

    def test_duties_do_not_change_the_denominator_or_pick_up_benefits(self):
        post = parse_posting(GENERAL)
        self.assertEqual(len(post.criteria), 4)
        self.assertEqual(len(post.duties), 3)
        self.assertFalse(post.role)
        self.assertNotIn("programação", str(post.duties))

    def test_missing_title_uses_duties_without_inventing_seniority(self):
        draft, changes, _ = tailor(AdaptRequest(resume=CANDIDATE, job=GENERAL))
        self.assertEqual(draft.sections[0].heading, "Objetivo")
        self.assertIn("rotinas administrativas", section(draft, "objective"))
        self.assertNotIn("Aprendiz", draft.model_dump_json())
        self.assertIn("Estágio", changes[0]["original"][0])

    def test_supplied_title_drives_selection_and_omitted_sections_are_recoverable(self):
        request = AdaptRequest(job=GENERAL, resume=CANDIDATE, target_role="Jovem Aprendiz")
        draft, changes, _ = tailor(request)
        self.assertTrue(section(draft, "objective").startswith("Atuar como Jovem Aprendiz"))
        self.assertIn("primeira oportunidade na área administrativa", section(draft, "summary"))
        self.assertIn("planilhas", section(draft, "summary"))
        self.assertIn("atendimento interno e externo", section(draft, "summary"))
        self.assertTrue(all(skill in section(draft, "skills") for skill in
                            ("Microsoft Excel", "Comunicação", "Organização", "Trabalho em equipe", "Adaptabilidade")))
        text = read_docx(ats_docx(draft))
        self.assertFalse(verify_order(text, draft))
        self.assertLess(text.index("OBJETIVO"), text.index("RESUMO"))
        for word in ("JavaScript", "Python", "Git", "Pacote Office", "PROJETOS", "proatividade"):
            self.assertNotIn(word, text)
        self.assertIn("Agenda | Python", next(c for c in changes if c["kind"] == "projects")["original"])
        self.assertIn("Python", request.resume)

    def test_same_source_different_duties_and_skills(self):
        other = "Desenvolvedor\nAtividades\nRevisar código de aplicativos.\nRequisitos\nPython."
        tech = tailor(AdaptRequest(job=other, resume=CANDIDATE))[0]
        office = tailor(AdaptRequest(job=GENERAL, resume=CANDIDATE))[0]
        self.assertIn("Python", section(tech, "skills"))
        self.assertIn("Validei", section(tech, "summary"))
        self.assertNotIn("Excel", section(tech, "skills"))
        self.assertTrue(section(tech, "projects"))
        self.assertNotEqual(section(tech, "summary"), section(office, "summary"))
        self.assertNotIn("Revisar", section(tech, "summary"))

    def test_english_uses_duties_only_as_an_objective(self):
        job = ("Quality Engineer\nResponsibilities\nEvaluate code for correctness.\n"
               "Requirements\nProfessional software development experience.")
        cv = ("Riley Test\nSummary\nI am looking for my first job.\nSkills\nPython, Excel, Git\n"
              "Projects\nBooking | Python\nValidated dates against the booking calendar.")
        draft, _, _ = tailor(AdaptRequest(job=job, resume=cv))
        self.assertIn("evaluate code", section(draft, "objective"))
        self.assertIn("validated dates", section(draft, "summary"))
        self.assertNotIn("Professional", draft.model_dump_json())
        self.assertNotIn("Excel", section(draft, "skills"))

    def test_motivation_is_a_reviewable_intention_not_a_claim_of_experience(self):
        job = "Requisitos\nVontade de aprender e se desenvolver profissionalmente."
        with patch("reqcv.local_ai._ask", return_value=Decisions(
                choices=[Choice(job=1, cv=1, kind="required", status="matched")])):
            request = AdaptRequest(job=job, resume=CANDIDATE, analysis=analyze(Inputs(job=job, resume=CANDIDATE)))
            finding = request.analysis.findings[0]
            self.assertEqual(finding.status, "uncertain")
            self.assertEqual(finding.question_label, "Vontade de aprender")
            draft = tailor(request)[0]
            prompts = coaching(request, draft)["pending"]
            self.assertEqual(prompts[0]["section"], "Resumo")
            self.assertIn("vontade de aprender", prompts[0]["value"])
            self.assertIn("Proatividade", [p["label"] for p in prompts])
            self.assertNotIn("proatividade", draft.model_dump_json().lower())
            for sentence in ("Tenho disposição para aprender.", "Tenho interesse em aprender."):
                result = analyze(Inputs(job=job, resume="Rafa Teste\nResumo\n" + sentence))
                self.assertEqual(result.findings[0].status, "matched")

    def test_inference_does_not_turn_related_education_or_skills_into_proof(self):
        for req, text in (("Conhecimento básico em Pacote Office", "Microsoft Excel"),
                          ("Ensino fundamental/médio completo", "Tecnologia em sistemas"),
                          ("Inglês fluente e vontade de aprender", "Tenho vontade de aprender."),
                          ("Vontade de aprender", "Não tenho vontade de aprender.")):
            self.assertEqual(_assess(Criterion(req, "required"), "matched", "skills", text)[0], "uncertain")
