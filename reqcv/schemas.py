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
    question_label: str = Field(default="", max_length=120)


class Analysis(StrictModel):
    findings: list[Finding] = Field(min_length=1, max_length=32)
    role: str = Field(default="", max_length=140)
    company: str = Field(default="", max_length=140)
    notes: list[str] = Field(default_factory=list, max_length=6)
    activities: list[str] = Field(default_factory=list, max_length=16)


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


class Rewrite(StrictModel):
    suggestions: list[Suggestion] = Field(min_length=1, max_length=3)


class AdaptRequest(Inputs):
    analysis: Analysis | None = None
    target_role: str = Field(default="", max_length=140, pattern=r"^[^\r\n]*$")


class ExportRequest(StrictModel):
    draft: Draft
    profile: Literal["general", "greenhouse", "lever"] = "general"


# Canonical labels are shared by the editor, the ATS layout and tagged Word templates.
GROUPS = {
    "objective": {
        "Objetivo": ["objetivo profissional"], "Objective": ["career objective", "professional objective"]},
    "summary": {
        "Resumo": ["resumo profissional", "perfil", "perfil profissional", "sobre mim"],
        "Summary": ["professional summary", "profile", "professional profile", "about me"]},
    "skills": {
        "Habilidades": ["competências", "conhecimentos técnicos", "habilidades técnicas", "competências técnicas"],
        "Skills": ["technical skills", "core skills", "key skills", "skills and tools"]},
    "education": {
        "Educação": ["formação", "formação acadêmica", "escolaridade"],
        "Education": ["academic background", "academic education"]},
    "courses": {
        "Cursos relevantes": ["cursos"], "Certificações": [], "Cursos e certificações": [],
        "Relevant Courses": ["courses", "coursework"], "Certifications": [],
        "Courses and Certifications": ["courses & certifications"]},
    "languages": {"Idiomas": [], "Languages": []},
    "activities": {
        "Atividades de liderança e interesse": ["atividades", "interesses", "voluntariado"],
        "Leadership and Interests": ["activities", "interests", "volunteering", "leadership and activities"]},
    "experience": {
        "Experiências anteriores": ["experiência", "experiência profissional", "experiências profissionais",
                                    "histórico profissional", "experiências"],
        "Work Experience": ["experience", "professional experience", "employment history", "previous experience"]},
    "projects": {
        "Projetos": ["projetos pessoais", "projetos acadêmicos", "projetos acadêmicos e pessoais"],
        "Projects": ["academic and personal projects", "academic projects", "personal projects", "selected projects"]},
    "other": {"Informações adicionais": [], "Additional Information": []},
}
HEADINGS = {compact(alias): label for labels in GROUPS.values()
            for label, aliases in labels.items() for alias in (label, *aliases)}
CONTACT = re.compile(r"@|https?://|(?:linkedin|github)\.com|(?:\+?\d[\d ().-]{7,}\d)", re.I)


def group(heading: str) -> str:
    label = HEADINGS.get(compact(heading.rstrip(":")))
    return next((key for key, labels in GROUPS.items() if label in labels), "other")


def _label(line):
    title, _, value = line.partition(":")
    return HEADINGS.get(compact(title)), value.strip()


def _contacts(lines):
    contacts = []
    while lines and len(" | ".join([*contacts, lines[0]])) <= 390:
        line = lines[0]
        if not CONTACT.search(line):
            location = re.search(r",\s*(?:[A-Z]{2}\b|Brasil|Brazil)|\b(?:Brasil|Brazil)$", line)
            if not location or len(line) > 75 or _label(line)[0]:
                break
        contacts.extend(part.strip() for part in lines.pop(0).split("|") if part.strip())
    # Print place and phone together, followed by email and web profiles.
    digital = [part for part in contacts if re.search(r"@|https?://|(?:linkedin|github)\.com", part, re.I)]
    rows = [[part for part in contacts if part not in digital], digital]
    return "\n".join(" | ".join(row) for row in rows if row)


def _append(items, line, section):
    bullet = line.startswith(("•", "- ", "· ", "▪"))
    text = line.lstrip("•·▪ ").removeprefix("- ").strip()
    if not text or (items and text == items[-1]):
        return
    if items and not bullet and len(items[-1]) + len(text) < 1199:
        previous = items[-1]
        # Join soft wraps without attaching a new title or bullet to its predecessor.
        if previous.endswith(" " + text) and len(text.split()) >= 3:
            return
        continuing = text[0].islower() or previous.endswith((",", "|", " and", " e"))
        if (section in ("summary", "objective") or continuing) and not (
                previous.endswith((".", "!", "?", ":")) or
                (section == "projects" and "|" in previous) or "|" in text):
            items[-1] += " " + text
            return
    items.append(text)


def source_draft(resume: str) -> Draft:
    lines = [value for line in resume.splitlines() if (value := clean_line(line))]
    lines = [line[i:i + 1000] for line in lines for i in range(0, len(line), 1000)]
    name = ""
    if lines and len(lines[0]) <= 110 and not _label(lines[0])[0] and not CONTACT.search(lines[0]):
        name = lines.pop(0)
    contact = _contacts(lines)
    english = any(_label(line)[0] in ("Education", "Skills", "Summary", "Work Experience", "Projects",
                                      "Languages", "Relevant Courses", "Objective") for line in lines)
    sections = []
    heading, items = "Summary" if english else "Resumo", []
    for line in lines:
        label, value = _label(line)
        if label or len(items) == 65:
            if items:
                sections.append(Section(heading=heading, lines=items))
            heading, items = label or heading, []
        _append(items, value if label else line, group(heading))
    if items or not sections:
        sections.append(Section(heading=heading, lines=items))
    if len(sections) > 18:
        from .errors import UserError
        raise UserError("Resuma o currículo em até 18 seções antes de adaptar.")
    sections.sort(key=lambda block: list(GROUPS).index(group(block.heading)))
    return Draft(name=name, contact=contact, sections=sections)
