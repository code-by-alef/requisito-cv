import unittest
from unittest.mock import patch

from reqcv.coaching import coaching
from reqcv.evidence import resolve
from reqcv.local_ai import analyze, Choice, Decisions
from reqcv.posting import Criterion, parse_posting
from reqcv.schemas import AdaptRequest, Inputs, group
from reqcv.tailoring import tailor


POST = """Dados da vaga
R$ 2.500 por mês
Efetivo CLT
De Natal, RN
Descrição completa da vaga
Estamos em busca de um(a) Auxiliar de Escritório para nossa equipe. Procuramos um profissional organizado, proativo, responsável e comprometido, que tenha facilidade para trabalhar em equipe.
O profissional será responsável por arquivar documentos, atualizar planilhas e relatórios, controlar prazos.
É desejável possuir ensino médio completo, conhecimentos em informática, especialmente Excel e Word, boa comunicação verbal e escrita, organização, atenção aos detalhes e facilidade para lidar com diferentes atividades. Experiência anterior em escritório será considerada um diferencial.
A vaga é para atuação presencial em Natal. Os interessados devem enviar o currículo.
Escolaridade Mínima: Ensino Médio (2º Grau)"""

CV = """Lia Teste
Resumo
Busco meu primeiro emprego.
Habilidades
Pacote Office básico
JavaScript, Microsoft Excel, comunicação e organização.
Trabalho em equipe.
Educação
Tecnologia em Logística
Universidade Exemplo | Cursando
Projetos
Agenda | Python
Desenvolvi um aplicativo para reservar horários."""


class NarrativeTests(unittest.TestCase):
    def test_role_and_independent_criteria_in_paragraphs(self):
        posting = parse_posting(POST)
        self.assertEqual(posting.role, "Auxiliar de Escritório")
        self.assertEqual(posting.company, "")
        self.assertEqual(len(posting.duties), 3)
        self.assertIn("atualizar planilhas e relatórios", posting.duties)
        self.assertEqual(len(posting.criteria), 13)
        for item in posting.criteria:
            self.assertIn(item.text, POST)
            self.assertNotRegex(item.text, "Natal|CLT|R\\$|enviar|Estamos|prazos")
        school = [c for c in posting.criteria if "ensino médio" in c.text.lower()]
        self.assertEqual([c.kind for c in school], ["required"])
        self.assertEqual({c.text for c in posting.criteria if c.text in {"Excel", "Word"}}, {"Excel", "Word"})

    def test_comparison_and_adaptation_do_not_confuse_profile_with_proof(self):
        with patch("reqcv.local_ai._ask") as model:
            result = analyze(Inputs(job=POST, resume=CV))
            model.assert_not_called()
        facts = {item.requirement: item.status for item in result.findings}
        for term in ("Organizado", "Facilidade para trabalhar em equipe", "Excel",
                     "Conhecimentos em informática", "Boa comunicação verbal e escrita"):
            self.assertEqual(facts[term], "matched")
        self.assertEqual(facts["Proativo"], "uncertain")
        self.assertEqual(facts["Word"], "partial")
        gap = next(f for f in result.findings if f.status == "conflict")
        self.assertEqual(gap.category, "desired")
        self.assertIn("primeiro emprego", gap.resume_quote)
        request = AdaptRequest(job=POST, resume=CV, analysis=result)
        draft, _, focus = tailor(request)
        self.assertFalse(coaching(request, draft)["pending"])
        self.assertIn("Proatividade", focus.proposals)
        self.assertNotIn("Comunicação", focus.proposals)
        self.assertTrue(draft.sections[0].lines[0].startswith("Atuar como Auxiliar de Escritório"))
        self.assertIn("meu primeiro emprego", draft.sections[1].lines[0])
        self.assertIn("atenção aos detalhes", " ".join(draft.sections[1].lines))
        skills = next(b.lines for b in draft.sections if group(b.heading) == "skills")
        self.assertCountEqual(skills, ["Comunicação", "Organização", "Trabalho em equipe", "Microsoft Excel",
                                       "Proatividade", "Adaptabilidade", "Pacote Office básico"])
        self.assertNotIn("Word", draft.model_dump_json())

    def test_new_job_does_not_inherit_unrequested_traits(self):
        for cv in (CV, "Lia Teste\nHabilidades\nProatividade"):
            job = "Recepcionista\nRequisitos\nEmpatia e comunicação."
            draft, _, focus = tailor(AdaptRequest(job=job, resume=cv))
            self.assertNotIn("Proatividade", draft.model_dump_json())
            self.assertIn("Empatia", focus.proposals)
            self.assertNotIn("Adaptabilidade", focus.proposals)
        draft = tailor(AdaptRequest(job="Estoquista\nRequisitos\nExcel.", resume="Lia Teste\nHabilidades\nProatividade"))[0]
        self.assertNotIn("Proatividade", draft.model_dump_json())

    def test_first_job_is_different_from_switching_careers(self):
        item = Criterion("Experiência anterior na área comercial", "desired")
        self.assertEqual(resolve(item, [("summary", "Procuro minha primeira oportunidade na área de vendas.")])[0],
                         "uncertain")
        for phrase in ("Busco meu primeiro emprego em vendas.", "Tenho interesse em vendas."):
            self.assertIsNone(resolve(item, [("summary", phrase)]))
        self.assertIsNone(resolve(item, [("summary", "Busco meu primeiro emprego."),
                                         ("experience", "Estágio em vendas")]))
        self.assertIsNone(resolve(Criterion("Não é necessária experiência anterior", "unclear"),
                                  [("summary", "Busco meu primeiro emprego.")]))

    def test_negation_and_duties_do_not_create_personal_traits(self):
        for job, resume in (("Requisitos\nNão exigimos proatividade e organização.", CV),
                            ("Requisitos\nProatividade.", "Rafa Teste\nResumo\nNão sou proativo."),
                            ("Responsabilidades\nOrganizar documentos.", CV)):
            draft, _, focus = tailor(AdaptRequest(job="Auxiliar de escritório\n" + job, resume=resume))
            self.assertFalse(focus.proposals)
            self.assertNotIn("Proatividade", draft.model_dump_json())

    def test_degree_inference_requires_studies_not_an_institution_or_a_plan(self):
        item = Criterion("Ensino médio completo", "required")
        for value in ("Universidade Exemplo", "Pretendo iniciar graduação", "Curso livre de logística",
                      "Ensino médio incompleto", "Curso técnico", "Ensino médio cursando"):
            self.assertEqual(resolve(item, [("education", value)])[0], "uncertain")
        for value in ("Graduação em andamento", "Cursando bacharelado em Física"):
            status, quote, reason = resolve(item, [("education", value)])
            self.assertEqual((status, quote), ("matched", value))
            self.assertIn("inferência", reason)
        self.assertIsNone(resolve(Criterion("Ensino superior completo", "required"),
                                  [("education", "Graduação em andamento")]))

    def test_partial_support_does_not_grant_specific_software_or_advanced_levels(self):
        item = Criterion("Word", "desired")
        skills = [("skills", "Pacote Office básico")]
        self.assertEqual(resolve(item, skills)[0], "partial")
        self.assertIsNone(resolve(Criterion("Word avançado", "required"), skills))
        self.assertEqual(resolve(item, [("skills", "Excel")])[0], "uncertain")
        self.assertEqual(resolve(item, skills + [("skills", "Não uso Word")])[0], "uncertain")
        self.assertEqual(resolve(item, [("skills", "Microsoft Word")])[0], "matched")

    def test_model_ids_refer_only_to_unresolved_items(self):
        job = "Auxiliar\nRequisitos\nExcel.\nInglês.\nOrganização."
        with patch("reqcv.local_ai._ask", return_value=Decisions(
                choices=[Choice(job=1, cv=1, kind="required", status="matched")])) as model:
            result = analyze(Inputs(job=job, resume="Lia Teste\nHabilidades\nExcel e organização."))
        self.assertEqual([row["pedido"] for row in model.call_args.args[2]["vaga"]], ["Inglês."])
        self.assertEqual([item.status for item in result.findings], ["matched", "uncertain", "matched"])
