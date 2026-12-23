import io
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

from reqcv.app import app
from reqcv.documents import ats_docx, convert_documents, office_path, pdf_text, read_docx, verify_order
from reqcv.local_ai import Choice, Decisions, adapt, analyze
from reqcv.schemas import AdaptRequest, Draft, Inputs, Rewrite, Section, Suggestion
from reqcv.templates import example_template, fill_template, template_info
from reqcv.vacancies import extract_article


DRAFT = Draft(name="Lúcia Mendes", contact="lucia@example.com", sections=[
    Section(heading="Educação", lines=["Ensino médio completo."]),
    Section(heading="Experiências anteriores", lines=["Organizei documentos e conferi pedidos."]),
])
JOB = "Obrigatório: conferência de pedidos. Desejável: Excel."
RESUME = """Lúcia Mendes
lucia@example.com
Experiência profissional
Organizei documentos e conferi pedidos.
Formação acadêmica
Ensino médio completo."""


def picture():
    buffer = io.BytesIO()
    Image.new("RGB", (120, 180), (168, 99, 80)).save(buffer, "PNG")
    return buffer.getvalue()


class ComparisonTests(unittest.TestCase):
    def test_invalid_evidence_cannot_mark_a_requirement_as_matched(self):
        choices = Decisions(choices=[
            Choice(job=1, cv=2, status="matched", kind="required"),
            # Excel was resolved locally. The English requirement is the second remaining item.
            Choice(job=2, cv=999, status="matched", kind="required"),
            Choice(job=30, cv=1, status="conflict", kind="required"),
        ])
        with patch("reqcv.local_ai._ask", return_value=choices):
            result = analyze(Inputs(job=JOB + " Obrigatório: inglês.", resume=RESUME))
        self.assertEqual([(item.category, item.status) for item in result.findings],
                         [("required", "matched"), ("desired", "uncertain"), ("required", "uncertain")])
        self.assertEqual(result.findings[2].resume_quote, "")

    def test_adaptation_keeps_source_and_filters_unsourced_excel_and_numbers(self):
        candidates = Rewrite(suggestions=[
            Suggestion(source_id=2, replacement="Conferi 42 pedidos"),
            Suggestion(source_id=2, replacement="Conferi pedidos usando Excel"),
            Suggestion(source_id=2, replacement="Conferi pedidos e organizei documentos."),
        ])
        with patch("reqcv.local_ai._ask", return_value=candidates):
            draft, suggestions = adapt(AdaptRequest(job=JOB, resume=RESUME))
        self.assertEqual(draft, DRAFT)
        self.assertEqual([entry["replacement"] for entry in suggestions], ["Conferi pedidos e organizei documentos."])


class DocumentTests(unittest.TestCase):
    def test_ats_docx_reading_order(self):
        from reqcv.documents import docx_entries, parse_xml
        from reqcv.templates import NS

        docx = ats_docx(DRAFT)
        self.assertEqual(verify_order(read_docx(docx), DRAFT), [])
        styles = parse_xml(docx_entries(docx)["word/styles.xml"])
        self.assertEqual(styles.xpath("//w:style[@w:styleId='Title']/w:pPr/w:pBdr/w:bottom/@w:val", namespaces=NS), ["nil"])

    @unittest.skipUnless(office_path(), "LibreOffice não configurado")
    def test_ats_pdf_reextracts_and_custom_render_keeps_text(self):
        ats, plain, with_photo = convert_documents(
            ats_docx(DRAFT),
            fill_template(example_template(False), DRAFT, None),
            fill_template(example_template(True), DRAFT, picture()),
        )
        ats_text, pages = pdf_text(ats)
        self.assertEqual(pages, 1)
        self.assertEqual(verify_order(ats_text, DRAFT), [])
        for custom in (plain, with_photo):
            self.assertIn("Lúcia Mendes", pdf_text(custom)[0])

    def test_template_photo_respects_the_existing_slot(self):
        from reqcv.documents import docx_entries, parse_xml
        from reqcv.templates import NS

        without = example_template(False)
        with_photo = example_template(True)
        self.assertFalse(template_info(without)["photo"])
        self.assertTrue(template_info(with_photo)["photo"])
        plain = fill_template(without, DRAFT, picture())
        self.assertFalse(any("rIdRequisitoCV" in name for name in docx_entries(plain)))
        filled = docx_entries(fill_template(with_photo, DRAFT, picture()))
        old = parse_xml(docx_entries(with_photo)["word/document.xml"])
        new = parse_xml(filled["word/document.xml"])
        self.assertEqual(old.xpath("//wp:extent/@cx | //wp:extent/@cy", namespaces=NS),
                         new.xpath("//wp:extent/@cx | //wp:extent/@cy", namespaces=NS))
        self.assertIn("rIdRequisitoCV", new.xpath("//a:blip/@r:embed", namespaces=NS)[0])
        self.assertIn("Lúcia Mendes", read_docx(plain))


class EndpointTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app, base_url="http://127.0.0.1")

    def test_loopback_and_privacy_headers(self):
        response = self.client.get("/")
        self.assertIn("RequisitoCV", response.text)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(self.client.get("/api/health", headers={"Origin": "https://example.com"}).status_code, 403)

    def test_local_preview_and_draft_do_not_wait_for_generation(self):
        data = {"job": "Recepcionista\n" + JOB, "resume": RESUME}
        with patch("reqcv.local_ai._ask", side_effect=AssertionError("Unexpected model request")):
            preview = self.client.post("/api/prepare", json=data).json()
            draft = self.client.post("/api/draft", json=data).json()
        self.assertEqual(preview["role"], "Recepcionista")
        self.assertEqual(preview["count"], 2)
        self.assertEqual(draft["sections"][0]["lines"], ["Atuar como Recepcionista."])
        self.assertEqual(self.client.get("/assets/examples.js").status_code, 404)
        self.assertNotIn("Carregar exemplo", self.client.get("/").text)

    def test_public_link_guard_and_structured_job_extraction(self):
        response = self.client.post("/api/vacancy", json={"url": "http://127.0.0.1/"})
        self.assertEqual(response.status_code, 422)
        html = b'<script type="application/ld+json">{"@graph":[{"@type":"JobPosting","title":"Atendente","description":"<p>Atender no caixa.</p>"}]}</script>'
        self.assertEqual(extract_article(html), "Atendente\nAtender no caixa.")

    def test_import_applies_platform_profile_or_reports_a_text_fallback(self):
        body = b"<main>Atendente de restaurante. Recepcione clientes, organize pedidos e confira as reservas durante o turno.</main>"
        with patch("reqcv.vacancies._get_public", side_effect=[(None, body), (None, b"<p>Pouco texto</p>")]):
            first = self.client.post("/api/vacancy", json={"url": "https://jobs.lever.co/exemplo/vaga"})
            second = self.client.post("/api/vacancy", json={"url": "https://example.com/vaga"})
        self.assertEqual(first.json()["profile"], "lever")
        self.assertEqual(second.status_code, 422)
        self.assertIn("Cole a descrição", second.json()["message"])

    def test_missing_local_model_gives_actionable_error(self):
        with patch("reqcv.local_ai.runtime_status", return_value="missing"):
            response = self.client.post("/api/analyze", json={"job": JOB, "resume": RESUME})
        self.assertEqual(response.status_code, 503)
        self.assertIn("Ollama", response.json()["message"])

    def test_export_from_normal_route(self):
        result = self.client.post("/api/export/docx", json={"draft": DRAFT.model_dump()})
        self.assertEqual(result.status_code, 200)
        self.assertIn("Lúcia Mendes", read_docx(result.content))
        template = example_template(True)
        fields = self.client.post("/api/template/inspect", files={"file": ("model.docx", template)})
        self.assertEqual(fields.status_code, 200)
        self.assertTrue(fields.json()["photo"])
        missing = self.client.post("/api/template/docx", files={"file": ("model.docx", template)},
                                   data={"draft": DRAFT.model_dump_json()})
        self.assertEqual(missing.status_code, 422)
        self.assertIn("foto", missing.json()["message"])
