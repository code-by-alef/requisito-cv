import re
import unicodedata
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def compact(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split()).casefold()


def clean_line(text: str) -> str:
    return " ".join(text.split())


class Inputs(StrictModel):
    job: str = Field(min_length=15, max_length=14000)
    resume: str = Field(min_length=15, max_length=18000)


class Vacancy(StrictModel):
    url: str = Field(max_length=2048)


class Finding(StrictModel):
    requirement: str = Field(min_length=1, max_length=250)
    job_quote: str = Field(min_length=1, max_length=700)
    category: Literal["required", "desired", "unclear"]
    status: Literal["matched", "conflict", "uncertain"]
    resume_quote: str = Field(max_length=600)
    explanation: str = Field(min_length=1, max_length=500)


class Analysis(StrictModel):
    findings: list[Finding] = Field(min_length=1, max_length=32)


class Section(StrictModel):
    heading: str = Field(min_length=1, max_length=80)
    lines: list[str] = Field(max_length=65)

    @field_validator("lines")
    @classmethod
    def validate_lines(cls, lines):
        if any(len(line) > 1200 for line in lines):
            raise ValueError("Cada linha pode ter até 1.200 caracteres.")
        return [value for line in lines if (value := clean_line(line))]


class Draft(StrictModel):
    name: str = Field(max_length=140)
    contact: str = Field(max_length=400)
    sections: list[Section] = Field(max_length=18)


class Suggestion(StrictModel):
    source_id: int = Field(ge=1, le=300)
    replacement: str = Field(min_length=8, max_length=700)
    reason: str = Field(min_length=1, max_length=400)


class Rewrite(StrictModel):
    suggestions: list[Suggestion] = Field(min_length=1, max_length=6)


class AdaptRequest(Inputs):
    analysis: Analysis | None = None


class ExportRequest(StrictModel):
    draft: Draft
    profile: Literal["general", "greenhouse", "lever"] = "general"


HEADINGS = {
    "resumo": "Resumo profissional", "resumo profissional": "Resumo profissional",
    "objetivo": "Objetivo profissional", "objetivo profissional": "Objetivo profissional",
    "experiência": "Experiência profissional", "experiência profissional": "Experiência profissional",
    "experiências profissionais": "Experiência profissional", "histórico profissional": "Experiência profissional",
    "formação": "Formação acadêmica", "formação acadêmica": "Formação acadêmica",
    "escolaridade": "Formação acadêmica", "educação": "Formação acadêmica",
    "competências": "Competências", "habilidades": "Competências",
    "conhecimentos técnicos": "Conhecimentos técnicos", "cursos": "Cursos",
    "cursos e certificações": "Cursos e certificações", "certificações": "Certificações",
    "projetos": "Projetos", "idiomas": "Idiomas", "informações adicionais": "Informações adicionais",
    "professional summary": "Professional Summary", "work experience": "Work Experience",
    "experience": "Work Experience", "education": "Education", "skills": "Skills",
    "projects": "Projects", "certifications": "Certifications", "languages": "Languages",
}


def source_draft(resume: str) -> Draft:
    lines = [value for line in resume.splitlines() if (value := clean_line(line))]
    lines = [" ".join(line[index:index + 1000].split()) for line in lines for index in range(0, len(line), 1000)]
    name, contact = "", []
    if lines and len(lines[0]) <= 110 and compact(lines[0].rstrip(":")) not in HEADINGS:
        name, *lines = lines
    while lines and len(" ".join(contact + lines[:1])) <= 400 and re.search(
        r"@|https?://|linkedin\.com|(?:\+?\d[\d ().-]{7,}\d)", lines[0], re.I
    ):
        contact.append(lines.pop(0))
    sections: list[Section] = []
    heading, items = "Informações profissionais", []
    for line in lines:
        label = HEADINGS.get(compact(line.rstrip(":")))
        if label or len(items) == 65:
            if items:
                sections.append(Section(heading=heading, lines=items))
            heading, items = label or heading, []
        if not label:
            items.append(line.lstrip("• ").removeprefix("- "))
    if items or not sections:
        sections.append(Section(heading=heading, lines=items))
    if len(sections) > 18:
        from .errors import UserError
        raise UserError("Resuma o currículo em até 18 seções antes de adaptar.")
    return Draft(name=name, contact="\n".join(contact), sections=sections)
