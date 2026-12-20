"""Emphasize documented work without converting requirements into candidate facts."""
import re

from .posting import parse_posting
from .schemas import AdaptRequest, Section, compact, group, source_draft


GOAL = re.compile(r"^(?:I (?:am seeking|am looking for|seek|want to|aim to)|I['’]m looking for|"
                  r"Busco|Procuro|Desejo atuar|Em busca de|Pretendo atuar)\b", re.I)
QUALIFIER = re.compile(r"\b(?:only|without|not|never|no experience|sem|não|nunca|somente|apenas)\b|\d", re.I)
SENTENCES = re.compile(r"(?<=[.!?])\s+(?=[A-ZÀ-Ú])")
STOP = set("with from this your ability experience professional required skills conhecimento experiência "
           "profissional para como vaga trabalho desejável obrigatório".split())
# Related activities can rank examples. They never count as a match in the assessment.
REVIEW = re.compile(r"\b(?:code|coding|código|programação)\b", re.I)
CHECK = re.compile(r"\b(?:test\w*|validat\w*|valid[aeio]\w*|verific\w*|debug\w*|corrig\w*|correct\w*|"
                   r"review\w*|revis\w*|troubleshoot\w*|diagnos\w*|resolv\w*)\b", re.I)


def _terms(text):
    return set(re.findall(r"[\w+#]{3,}", compact(text))) - STOP


class Focus:
    def __init__(self, request):
        self.posting = parse_posting(request.job)
        target = " ".join([self.posting.role, *(c.text for c in self.posting.criteria)])
        self.terms = _terms(target)
        self.code = REVIEW.search(target)
        self.evidence = []
        if request.analysis:
            for item in request.analysis.findings:
                if item.status == "matched" and item.resume_quote and compact(item.job_quote) in compact(request.job):
                    self.evidence.append(compact(item.resume_quote))

    def score(self, text):
        value = compact(text)
        cited = any(quote in value for quote in self.evidence)
        related = bool(self.code and CHECK.search(text))
        return 5 * cited + 2 * related + len(self.terms & _terms(text))


def _projects(lines, focus):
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
    return result


def _summary(lines, focus):
    if not lines or not focus.posting.role:
        return lines
    parts = SENTENCES.split(lines[0])
    if not GOAL.search(parts[0]) or QUALIFIER.search(parts[0]):
        return lines
    # A separate objective already identifies the target. Lead with the applicant's own
    # complete factual sentences and retain the original in the editor's undo control.
    rest = [s for s in [" ".join(parts[1:]), *lines[1:]] if s]
    if not rest or GOAL.search(rest[0]) or len(rest[0].split()) < 5:
        return lines
    if re.match(r"^(?:This|It|These|Essa|Isso|Esse|Para isso)\b", rest[0], re.I):
        return lines
    return rest


def tailor(request: AdaptRequest):
    draft = source_draft(request.resume)
    focus = Focus(request)
    role = focus.posting.role
    changes = []
    if role and len(draft.sections) < 18 and not any(group(b.heading) == "objective" for b in draft.sections):
        english = any(b.heading in ("Summary", "Skills", "Education", "Work Experience", "Projects",
                                    "Relevant Courses", "Languages") for b in draft.sections)
        draft.sections.insert(0, Section(heading="Objective" if english else "Objetivo", lines=[role]))
        changes.append({"section": 0, "kind": "objective", "original": []})
    for index, block in enumerate(draft.sections):
        kind = group(block.heading)
        if kind == "summary" and not any(group(b.heading) == "objective" for b in draft.sections):
            continue
        operation = {"projects": _projects, "skills": _skills, "summary": _summary}.get(kind)
        if operation:
            revised = operation(block.lines, focus)
            if revised != block.lines:
                changes.append({"section": index, "kind": kind, "original": block.lines})
                block.lines = revised
    return draft, changes, focus
