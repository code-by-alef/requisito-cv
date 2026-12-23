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
METADATA = re.compile(
    r"^(?:(?:dados|detalhes|informações) (?:da|sobre a) vaga|job details|(?:efetivo[\s,-]*)?(?:clt|pj)|"
    r"(?:de |local(?:ização)?: )?[\wÀ-ÿ .'-]{2,55}(?:,\s*|/)[a-z]{2}|(?:tempo integral|meio período))[:.]?$", re.I)
INSTRUCTIONS = re.compile(
    r"^(?:a vaga (?:é|será) para atuaç[ãa]o|os interessados|para se candidatar|envie (?:seu|o) curr[ií]culo|"
    r"candidaturas? (?:por|pelo)|como se candidatar|how to apply|apply (?:now|here))\b", re.I)
WORK = re.compile(
    r"^(?:(?:o|a) (?:profissional|candidat[oa]|colaborador[a]?|pessoa(?: contratada)?|selecionad[oa]) )?"
    r"(?:será responsável por|será encarregad[oa] de|irá|deverá|terá como atribuições|suas atividades incluem)\s+(.+)", re.I)
PROFILE = re.compile(
    r"^(?:procuramos|buscamos|precisamos de|queremos|estamos (?:em busca de|procurando)) "
    r"(?:(?:um(?:a|\(a\))?|o|a) )?(?:profissional|pessoa|candidato|candidata|perfil|alguém) "
    r"(?:(?:com perfil|com|que tenha|que seja) )?(.+)", re.I)
PREFERENCE = re.compile(r"^(?:é |seria )?(?:desejável|preferível|desejamos|de preferência) "
                        r"(?:(?:possuir|ter|que possua|que tenha) )?(.+)", re.I)
SCHOOL = re.compile(r"^(?:escolaridade(?: mínima)?\s*:\s*)?(?:ensino médio|2[º°o] grau|segundo grau)"
                    r"(?: completo)?(?: \(2[º°o] grau\))?[.]?$", re.I)
INTRO = re.compile(
    r"^(?:(.{1,85}?)\s+)??(?:is (?:looking for|seeking|hiring)|we.re hiring|we are (?:hiring|looking for|seeking)"
    r"|estamos (?:em busca de|contratando|buscando|procurando)|busca(?:mos)?|procuramos|contrata(?:mos)?|vaga (?:para|de))\s+"
    r"(?:(?:a|an|um(?:a|\(a\))?)\s+)?(.{2,100}?)(?=\s+(?:to|for|who|with|based|para|que|com|em)\b|[.,;!]|$)", re.I)


def _identity(lines):
    role = company = ""
    for line in lines[:10]:
        if label := TITLE.match(line):
            role = label[1]
        elif employer := re.match(r"^(?:empresa|company|employer)\s*:\s*(.+)", line, re.I):
            company = employer[1]
        elif PROFILE.match(line) or INSTRUCTIONS.match(line):
            continue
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
            and not (HEADING.match(first) or BOUNDARY.match(first) or EXCLUDED.search(first) or METADATA.match(first)
                     or PROFILE.match(first) or INSTRUCTIONS.match(first) or WORK.match(first) or DUTIES.match(first)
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


def _list_items(text):
    """Keep the quoted wording, separating independent attributes and named tools."""
    if re.search(r"\b(?:não|dispensável|sem necessidade de|not required|no need for)\b", text, re.I):
        yield text
        return
    for item in re.split(r",\s+(?!(?:\d|ou\b|or\b|inclusive\b|como\b|por exemplo\b))|"
                         r"\s+(?:e|and)\s+(?=(?:comprometid|responsável|organiza|proativ|facilidade|"
                         r"atenção|disposição|vontade|interesse em contribuir|trabalho em equipe|"
                         r"empatia|pontualidade|comunica|adaptabilidade|iniciativa|teamwork|communication|"
                         r"(?:microsoft )?(?:word|excel|powerpoint|outlook|access|power bi)\b))", text, flags=re.I):
        item = re.sub(r"^(?:que (?:tenha|seja)|especialmente|principalmente|e)\s+", "", item.strip(), flags=re.I)
        if len(item) > 1 and not re.match(r"interesse em contribuir\b", item, re.I):
            yield item


def _criteria(items):
    seen = {}
    for item in items:
        key = compact(item.text.rstrip("."))
        if SCHOOL.fullmatch(key):
            key = "ensino médio"
        elif re.fullmatch(r"organizad[oa]|organização", key):
            key = "organização"
        current = seen.get(key)
        if not current or (current.kind != "required" and item.kind == "required"):
            seen[key] = item
    return list(seen.values())


def parse_posting(text: str) -> Posting:
    lines = list(_lines(text))
    if not lines:
        return Posting("", "", [], [])
    role, company = _identity(lines)
    notes = []
    if re.search(r"\b(?:ip address|endereço ip)\b", text, re.I):
        notes.append("Confira o país e o IP exigidos ao se candidatar. O endereço do currículo não comprova o IP de acesso.")
    explicit, fallback, duties = [], [], []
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
        elif (index == 0 and line == role) or ignore or TITLE.match(line) or METADATA.fullmatch(line):
            continue
        for part in re.split(r";\s*|(?<=[.!?])\s+(?=[A-ZÀ-Ú])", line):
            part = part.strip(" •·▪–-")
            if len(part) < 2 or EXCLUDED.search(part) or METADATA.fullmatch(part) or INSTRUCTIONS.match(part):
                continue
            key = compact(part.strip("."))
            if SCHOOL.fullmatch(part) and key.startswith("escolaridade"):
                explicit.append(Criterion(part, "required"))
                continue
            profile, preference = PROFILE.match(part), PREFERENCE.match(part)
            if profile or preference:
                traits = (profile or preference)[1]
                level = "desired" if preference else kind or "required"
                explicit.extend(Criterion(value[:700], level) for value in _list_items(traits))
                continue
            if INTRO.match(part):
                continue
            duty = WORK.match(part)
            if in_duties or duty:
                for task in re.split(r",\s*(?:além de )?(?=[a-zà-ú]+[aei]r )|\s+e (?=auxiliar nos? )",
                                     (duty[1] if duty else part).rstrip("."), flags=re.I):
                    if len(duties) < 16:
                        duties.append(task[:240])
                continue
            category = kind
            if re.search(r"\b(?:desejável|diferencial|preferred|nice to have|a plus)\b", key):
                category = "desired"
            elif re.search(r"\b(?:must|required|necessári[oa]|obrigatóri[oa])\b", key):
                category = "required"
            if category:
                explicit.extend(Criterion(value[:700], category) for value in _list_items(part))
            else:
                fallback.append(Criterion(part[:700], "unclear"))
    criteria = _criteria(explicit or fallback or [Criterion(line, "unclear") for line in duties])
    if len(criteria) > 32 or any(len(item.text) == 700 for item in criteria):
        notes.append("Há trechos extensos na descrição. Revise os requisitos e divida o texto para conferir o restante.")
    return Posting(role, company, criteria[:32], notes, duties)
