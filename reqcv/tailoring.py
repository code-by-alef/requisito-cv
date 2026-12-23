"""Emphasize documented work without converting requirements into candidate facts."""
import re

from .coaching import personal_only
from .posting import parse_posting
from .relevance import TECH, Target, has
from .schemas import AdaptRequest, Section, compact, group, source_draft


GOAL = re.compile(r"^(?:I (?:am seeking|am looking for|seek|want to|aim to)|I['’]m looking for|"
                  r"Busco|Procuro|Desejo atuar|Em busca de|Pretendo atuar)\b", re.I)
QUALIFIER = re.compile(r"\b(?:only|without|not|never|no experience|sem|não|nunca|somente|apenas)\b|\d", re.I)
SENTENCES = re.compile(r"(?<=[.!?])\s+(?=[A-ZÀ-Ú])")
STOP = set("with from this your ability experience professional required skills conhecimento experiência "
           "profissional para como vaga trabalho desejável obrigatório and the dos das com uma".split())
# Related activities can rank examples. They never count as a match in the assessment.
REVIEW = re.compile(r"\b(?:code|coding|código|programação)\b", re.I)
CHECK = re.compile(r"\b(?:test\w*|validat\w*|valid[aeio]\w*|verific\w*|debug\w*|corrig\w*|correct\w*|"
                   r"review\w*|revis\w*|troubleshoot\w*|diagnos\w*|resolv\w*)\b", re.I)


def _terms(text):
    return set(re.findall(r"[\w+#]{3,}", compact(text))) - STOP


def skill_label(requirement):
    """Accept only a short, unqualified skill phrase, never a numeric or availability requirement."""
    value = re.sub(r"^(?:conhecimentos? (?:em|de)|habilidade (?:com|em)|knowledge of|skills in)\s+",
                   "", requirement.strip(" .:;"), flags=re.I)
    if (not 1 <= len(value.split()) <= 4 or re.search(
            r"\d|\b(?:dispon\w*|availab\w*|resid\w*|experi\w+|moradia|nível|degree|formação|completo|"
            r"advanced|proficien\w*|flu\w*|avançad\w*|obrigatório|certif\w*|idade|age|must|ensino)\b", value, re.I)):
        return ""
    return value


def mentions(label, line):
    if not label or re.search(r"\b(?:sem|não|nunca|nenhum|not|without|never|no experience|learning|aprendendo)\b", line, re.I):
        return None
    return re.search(r"(?<![\w+#])" + re.escape(label) + r"(?![\w+#])", line, re.I)


class Focus:
    def __init__(self, request):
        self.posting = parse_posting(request.job)
        if request.target_role:
            self.posting.role = request.target_role
        target = " ".join([self.posting.role, *self.posting.duties, *(c.text for c in self.posting.criteria)])
        self.terms = _terms(target)
        self.code = REVIEW.search(target)
        self.evidence = []
        self.skills = []
        if request.analysis:
            for item in request.analysis.findings:
                if item.status == "matched" and item.resume_quote and compact(item.job_quote) in compact(request.job):
                    self.evidence.append(compact(item.resume_quote))

    def select_skills(self, draft):
        lines = [line for section in draft.sections if group(section.heading) == "skills" for line in section.lines]
        for item in sorted(self.posting.criteria, key=lambda c: c.kind != "required"):
            label = skill_label(item.text)
            for line in lines:
                hit = mentions(label, line)
                if hit and hit[0] not in self.skills:
                    self.skills.append(hit[0])
                    break
            if len(self.skills) == 3:
                break

    def score(self, text):
        value = compact(text)
        cited = any(quote in value for quote in self.evidence)
        related = bool(self.code and CHECK.search(text))
        return 5 * cited + 2 * related + len(self.terms & _terms(text))


def _projects(lines, focus, target):
    # Move complete blocks only. A title without a recognizable boundary stays in place.
    blocks = []
    for line in lines:
        if "|" in line and len(line) < 165:
            blocks.append([line])
        elif blocks:
            blocks[-1].append(line)
        else:
            return lines
    if any(len(block) < 2 for block in blocks):
        return lines
    blocks = [block for block in blocks if target.project_relevant(block)]
    blocks.sort(key=lambda block: -focus.score(" ".join(block)))
    return [line for block in blocks for line in block]


def _skills(lines, focus):
    result = []
    for line in lines:
        delimiter = " | " if "|" in line else ", "
        parts = [s.strip() for s in line.split(delimiter.strip())]
        if len(parts) > 1 and all(0 < len(s.split()) <= 4 and not re.search(r"[.!?]$|[:;]", s)
                                  and not QUALIFIER.search(s) for s in parts):
            line = delimiter.join(sorted(parts, key=lambda part: -focus.score(part)))
        result.append(line)
    if focus.skills and all(line.endswith(".") for line in result):
        # Sentences such as "Knowledge of X. Projects using Y." stay intact.
        return sorted(result, key=lambda line: -sum(bool(mentions(label, line)) for label in focus.skills))
    return result


def _summary(lines, focus, english):
    if not lines or not focus.posting.role:
        return lines
    parts = SENTENCES.split(lines[0])
    if not GOAL.search(parts[0]) or QUALIFIER.search(parts[0]):
        return lines
    # A separate objective already identifies the target. Lead with the applicant's own
    # complete factual sentences and retain the original in the editor's undo control.
    rest = parts[1:] + lines[1:]
    if len(rest) > 1 and re.match(r"^(?:Tenho interesse em|I am interested in)\b", rest[0], re.I) and not QUALIFIER.search(rest[0]):
        rest = rest[1:]
    if rest and (GOAL.search(rest[0]) or len(rest[0].split()) < 5):
        return lines
    if rest and re.match(r"^(?:This|It|These|Essa|Isso|Esse|Para isso)\b", rest[0], re.I):
        return lines
    labels = [word.lower() if compact(word) in {"comunicação", "organização", "trabalho em equipe",
                                               "teamwork", "communication", "organization", "data validation"}
              else word for word in focus.skills]
    if labels:
        connector = " and " if english else " e "
        listed = ", ".join(labels[:-1]) + connector + labels[-1] if len(labels) > 1 else labels[0]
        rest.insert(0, ("My skills include " if english else "Tenho habilidades em ") + listed + ".")
    result = " ".join(rest)
    return [result] if result and len(result) <= 1200 else lines


def tailor(request: AdaptRequest):
    draft = source_draft(request.resume)
    focus = Focus(request)
    focus.select_skills(draft)
    changes = []
    english = any(b.heading in ("Summary", "Objective", "Skills", "Education", "Work Experience", "Projects",
                                "Relevant Courses", "Languages") for b in draft.sections)
    target = Target(focus.posting, draft, english, request.analysis)
    focus.proposals = target.proposals
    objective = target.objective()
    summary = target.summary()
    intent = target.intent()
    for key, heading, content in (("objective", "Objective" if english else "Objetivo", objective),
                                  ("summary", "Summary" if english else "Resumo", summary or intent),
                                  ("skills", "Skills" if english else "Habilidades", target.labels)):
        if content and len(draft.sections) < 18 and not any(group(b.heading) == key for b in draft.sections):
            before = ("objective", "summary", "skills")
            position = sum(group(b.heading) in before[:before.index(key)] for b in draft.sections)
            draft.sections.insert(position, Section(heading=heading, lines=[]))
    for index, block in enumerate(draft.sections):
        kind = group(block.heading)
        if kind == "objective" and objective:
            revised = [objective]
        elif kind == "summary" and (objective or intent):
            generic = not block.lines or GOAL.search(block.lines[0])
            if summary and (generic or (not target.source["experience"] and target.focused)):
                revised = [summary]
            elif objective:
                revised = _summary(block.lines, focus, english)
            else:
                revised = block.lines
            if intent and intent not in " ".join(revised) and len(revised) < 65:
                revised = [*revised, intent]
        elif kind == "projects":
            revised = _projects(block.lines, focus, target)
        elif kind == "skills":
            if target.labels and len(target.source["skills"]) == len(block.lines):
                revised = target.labels
            elif target.operations and not target.technical and all(has(TECH, line) for line in block.lines):
                revised = []
            else:
                revised = _skills([line for line in block.lines if not personal_only(line)], focus)
        elif kind == "courses" and target.code and not target.office and not target.data and block.heading in ("Relevant Courses", "Cursos relevantes"):
            revised = [line for line in block.lines if not re.match(r"^(?:Microsoft )?Excel\b", line, re.I)
                       or "excel" in target.text]
        else:
            continue
        if revised != block.lines:
            changes.append({"section": index, "kind": kind, "original": block.lines})
            block.lines = revised
    return draft, changes, focus
