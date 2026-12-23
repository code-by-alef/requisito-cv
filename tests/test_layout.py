import unittest

from reqcv.documents import ats_docx, docx_entries, parse_xml, read_docx, verify_order
from reqcv.schemas import source_draft
from reqcv.templates import NS, field_values


class LayoutTests(unittest.TestCase):
    def test_long_skill_lists_wrap_between_labels_and_preserve_order(self):
        skills = ["Organização", "Comunicação", "Trabalho em equipe", "Planejamento", "Digitação",
                  "Atenção aos detalhes", "Agendamento", "Atendimento ao público"]
        draft = source_draft("Tainá Teste\nHabilidades\n" + "\n".join(skills))
        data = ats_docx(draft)
        xml = parse_xml(docx_entries(data)["word/document.xml"])
        self.assertTrue(xml.xpath("//w:br", namespaces=NS))
        self.assertFalse(verify_order(read_docx(data), draft))

    def test_english_pdf_wraps_and_academic_projects_are_separate(self):
        draft = source_draft("""Jamie Stone
Belo Horizonte, MG, Brazil | (31) 00000-0000 | jamie@example.com
github.com/example
PROFESSIONAL SUMMARY
Built a tool to display
retail prices on a map.
retail prices on a map.
EDUCATION
Example College
ACADEMIC AND PERSONAL PROJECTS
Maps | JavaScript
Displayed prices on a map.
SKILLS
Presentation
COURSES
Writing
LANGUAGES
English""")
        values = field_values(draft)
        self.assertEqual(values["experience"], "")
        self.assertEqual(values["courses"], "Writing")
        self.assertEqual(values["summary"], "Built a tool to display retail prices on a map.")
        self.assertIn("Maps", values["projects"])
        self.assertEqual(draft.contact.splitlines()[1], "jamie@example.com | github.com/example")
        self.assertEqual([s.heading for s in draft.sections],
                         ["Summary", "Skills", "Education", "Relevant Courses", "Languages", "Projects"])
        docx = ats_docx(draft)
        xml = parse_xml(docx_entries(docx)["word/document.xml"])
        self.assertEqual(len(xml.xpath("//w:hyperlink", namespaces=NS)), 2)
        self.assertTrue(xml.xpath("//w:shd", namespaces=NS))
        self.assertFalse(xml.xpath("//w:tbl", namespaces=NS))
        self.assertEqual(verify_order(read_docx(docx), draft), [])

    def test_reference_sections_with_inline_labels_and_dates(self):
        draft = source_draft("""Marta Silva
Objetivo: Editora
Resumo: Revisei livros.
Experiência profissional
Editora | Estúdio Azul 2022 – 2024
Editei livros.
Atividades de liderança e interesse
Coordenei um clube de leitura.
Competências
Leitura
Revisão""")
        docx = ats_docx(draft)
        text = read_docx(docx)
        self.assertIn("OBJETIVO: Editora", text)
        self.assertIn("Leitura | Revisão", text)
        xml = parse_xml(docx_entries(docx)["word/document.xml"])
        self.assertTrue(xml.xpath("//w:tabs/w:tab[@w:val='right']", namespaces=NS))
        self.assertLess(text.index("ATIVIDADES"), text.index("EXPERIÊNCIAS"))
        self.assertEqual(verify_order(text, draft), [])
        self.assertIn("2022", field_values(draft)["experience"])
