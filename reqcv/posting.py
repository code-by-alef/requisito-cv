"""Extract candidate criteria separately from pay, hiring steps and employer information."""
from dataclasses import dataclass, field
from html import unescape
import re

from .schemas import clean_line, compact


@dataclass(frozen=True)
class Criterion:
    text: str
    kind: str


@dataclass
class Posting:
    role: str
    company: str
    criteria: list[Criterion]
    notes: list[str]
    duties: list[str] = field(default_factory=list)


REQUIRED = (r"(?:requisitos? e qualificações|requisitos?|qualificações|exigências)(?: (?:obrigatóri[oa]s?|mínim[oa]s?|necessários?|técnicos?))?"
            r"|obrigatóri[oa]s?|o que (?:buscamos|esperamos de você|você precisa ter)"
            r"|(?:(?:minimum|basic|required|essential|key|job) )?(?:requirements?|qualifications?|skills)"
            r"|must[- ]haves?|what (?:you.ll need|we.re looking for)")
DESIRED = (r"(?:requisitos? |qualificações )?(?:desejáv(?:el|eis)|diferencia(?:l|is))|será um diferencial"
           r"|(?:preferred|optional|desirable)(?: skills| qualifications| requirements)?|nice[- ]to[- ]haves?|bonus points")
HEADING = re.compile(rf"^(?:(?P<desired>{DESIRED})|{REQUIRED})(?:\s*[:–-]\s*(.*)|[.?!]?)$", re.I)
DUTIES = re.compile(r"^(?:responsabilidades(?: e atribuições)?|(?:principais )?atividades|atribuições|"
                    r"responsibilities|(?:key |main )?(?:duties|responsibilities)|what you.ll do)"
                    r"(?:\s*[:–-]\s*(.*)|[.?!]?)$", re.I)
BOUNDARY = re.compile(
    r"^(?:compensation|benefits|salary|pay|selection|hiring process|interview process|onboarding|"
    r"location eligibility|about\b|responsibilities|what (?:we offer|you.ll do)|working conditions|"
    r"benefícios|remuneração|salário|contratação|processo seletivo|como se candidatar|sobre (?:nós|a empresa)|"
    r"o que oferecemos|atividades|responsabilidades|descriç[ãa]o|informações adicionais|etapas|local de trabalho)\b", re.I)
EXCLUDED = re.compile(
    r"^(?:job type|contract type|work(?:ing)? (?:hours|location)|expected hours|hourly rate|pay|salary|"
    r"tipo de contrato|faixa salarial|salário|benefícios|local de trabalho|vaga|empresa|company|cargo|position)\s*:"
    r"|(?:\b(?:bonus|bônus|onboarding|remuneração|selection process|technical (?:coding )?assessment"
    r"|processo seletivo|IP address|endereço IP)\b|(?:USD|R\$)\s*\d)", re.I)
TITLE = re.compile(r"^(?:cargo|posição|vaga(?: de| para)?|position|job title|role)\s*[:–-]\s*(.+)", re.I)
INTRO = re.compile(
    r"^(?:(.{1,85}?)\s+)?(?:is (?:looking for|seeking|hiring)|we.re hiring|we are (?:hiring|looking for|seeking)"
    r"|busca(?:mos)?|estamos (?:contratando|buscando)|contrata(?:mos)?|vaga (?:para|de))\s+"
    r"(?:(?:a|an|um|uma)\s+)?(.{2,100}?)(?=\s+(?:to|for|who|with|based|para|que|com|em)\b|[.,;!]|$)", re.I)


def _identity(lines):
    role = company = ""
    for line in lines[:10]:
        if label := TITLE.match(line):
            role = label[1]
        elif employer := re.match(r"^(?:empresa|company|employer)\s*:\s*(.+)", line, re.I):
            company = employer[1]
        elif intro := INTRO.match(line):
            name, position = intro.groups()
            if name and not company and compact(name) not in ("we", "our team"):
                company = re.sub(r"^(?:(?:descrição completa da vaga|about the role|sobre a vaga)\s+)+", "", name, flags=re.I)
            if " is " in line or re.match(r"we\b", line, re.I):
                position = re.sub(r"(?i)(er|or|ist|ant|ian|yst)s$", r"\1", position)
            if not role:
                role = position.title() if position.islower() and " is " in line else position[0].upper() + position[1:]
    first = lines[0]
    if (len(first) <= 95 and len(first.split()) <= 12 and not first.endswith((".", "!", "?"))
            and not (HEADING.match(first) or BOUNDARY.match(first) or EXCLUDED.search(first)
                     or INTRO.match(first) or TITLE.match(first))
            and not re.search(r"[:;]|\b(?:experiência|experience|must|necessário|conhecimento)\b", first, re.I)):
        # The posting's explicit headline takes precedence over an introductory paragraph.
        role = first
    return role[:140], company[:140]


def _lines(text):
    text = unescape(text).replace("**", "").replace("__", "")
    text = re.sub(rf"(?i)\s+(?=(?:{REQUIRED}|{DESIRED})\s*:)", "\n", text)
    text = re.sub(r"(?i)(?<=[.!?])\s+(?=(?:requirements|requisitos|responsibilities|"
                  r"compensation and working conditions|selection and onboarding process|"
                  r"benefícios|responsabilidades|remuneração)\b)", "\n", text)
    for raw in text.splitlines():
        line = clean_line(raw).lstrip(" \t•·▪*#–—-").rstrip(" \t\\")
        if not HEADING.match(line):
            line = re.sub(r"^((?i:requirements|requisitos))\s+(?=[A-ZÀ-Ú])", r"\1: ", line)
        if line:
            yield line


def parse_posting(text: str) -> Posting:
    lines = list(_lines(text))
    if not lines:
        return Posting("", "", [], [])
    role, company = _identity(lines)
    notes = []
    if re.search(r"\b(?:ip address|endereço ip)\b", text, re.I):
        notes.append("Confira o país e o IP exigidos ao se candidatar. O endereço do currículo não comprova o IP de acesso.")
    explicit, fallback, seen, duties = [], [], set(), []
    structured = any(HEADING.match(line) for line in lines)
    kind = None
    ignore = False
    in_duties = False
    for index, line in enumerate(lines):
        if heading := HEADING.match(line):
            in_duties = False
            kind = "desired" if heading["desired"] else "required"
            ignore = False
            line = heading[2] or ""
        elif task := DUTIES.match(line):
            in_duties, ignore, kind = True, False, None
            line = task[1] or ""
        elif BOUNDARY.match(line):
            in_duties = False
            kind = None
            ignore = bool(re.match(r"compensation|benefits|selection|onboarding|benefícios|etapas|processo seletivo", line, re.I))
            continue
        elif (index == 0 and line == role) or ignore or TITLE.match(line):
            continue
        for part in re.split(r";\s*|(?<=[.!?])\s+(?=[A-ZÀ-Ú])", line):
            part = part.strip(" •·▪–-")
            if len(part) < 2 or EXCLUDED.search(part):
                continue
            key = compact(part.strip("."))
            if in_duties and len(duties) < 16:
                duties.append(part.rstrip(".")[:240])
            category = kind
            if re.search(r"\b(?:desejável|diferencial|preferred|nice to have|a plus)\b", key):
                category = "desired"
            elif re.search(r"\b(?:must|required|necessári[oa]|obrigatóri[oa])\b", key):
                category = "required"
            if category and structured:
                if key not in seen:
                    explicit.append(Criterion(part[:700], category))
                    seen.add(key)
            else:
                fallback.append(Criterion(part[:700], category or "unclear"))
    criteria = explicit or list(dict.fromkeys(fallback))
    if len(criteria) > 32 or any(len(item.text) == 700 for item in criteria):
        notes.append("Há trechos extensos na descrição. Revise os requisitos e divida o texto para conferir o restante.")
    return Posting(role, company, criteria[:32], notes, duties)
