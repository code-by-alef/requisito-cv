import unittest
from urllib.parse import urlsplit
from unittest.mock import patch

from reqcv.errors import UserError
from reqcv.vacancies import extract_article, import_vacancy


class VacancyTests(unittest.TestCase):
    def test_main_description_preserves_phrases_and_ignores_surrounding_text(self):
        html = """<nav>Login</nav><h1>Chef de cozinha</h1>
        <div data-testid="inlineHeader-companyName">Restaurante Cinza</div>
        <div id="jobDescriptionText"><b>Requisitos</b><ul><li>Experiência em <strong>cozinha</strong>.</li>
        <li>Higiene.</li></ul></div><aside>Outro cargo</aside>"""
        self.assertEqual(extract_article(html.encode()), "Chef de cozinha\nEmpresa: Restaurante Cinza\n"
                         "Requisitos\nExperiência em cozinha.\nHigiene.")

    def test_structured_data_uses_employer_and_preserves_list(self):
        html = b'''<script type="application/ld+json">{"@type":"JobPosting","title":"Editor",
        "hiringOrganization":{"name":"Books"},"description":"<ul><li>Proofreading</li><li>Design</li></ul>"}</script>'''
        self.assertEqual(extract_article(html), "Editor\nEmpresa: Books\nProofreading\nDesign")

    def test_challenge_and_http_denial_prompt_manual_paste(self):
        with self.assertRaisesRegex(UserError, "portal"):
            extract_article(b"<title>Just a moment...</title>")
        with patch("reqcv.vacancies._public_url", return_value=(
            urlsplit("https://example.org/"),
            "example.org", 443, ["1.2.3.4"]
        )), patch("reqcv.vacancies.urllib3.HTTPSConnectionPool") as pool:
            pool.return_value.urlopen.return_value.status = 401
            with self.assertRaisesRegex(UserError, "401.*cole"):
                import_vacancy("https://example.org/")
