"""Resolve unambiguous requirements against quoted résumé excerpts before inference."""
import re

from .coaching import WILLING, personal_only, requested_topics, supported
from .posting import SCHOOL
from .schemas import compact


MINIMUM = re.compile(r"(?:escolaridade(?: mínima)?\s*:\s*)?(?:ensino fundamental(?:\s*/\s*(?:ensino )?médio)?|"
                     r"ensino médio|2[º°o] grau|segundo grau|high school)(?: (?:cursando ou completo|completo|diploma))?[.]?$")
DEGREE = re.compile(r"\b(?:graduação|pós-graduação|tecnólogo|bacharelado|licenciatura|mestrado|doutorado|"
                    r"ensino superior|curso superior|bachelor|master['’]?s|undergraduate|phd)\b", re.I)
CAMPUS = re.compile(r"\b(?:universidade|faculdade|centro universitário|university|college)\b", re.I)
NEGATED = re.compile(r"\b(?:não|nunca|sem|pretendo|quero|interesse|planejo|curso livre|extensão|"
                     r"vestibular|preparatório|aspiring|without|not|no experience)\b", re.I)
IT = re.compile(r"\b(?:informática|excel|word|powerpoint|python|javascript|programação|computer skills|"
                r"microsoft office|pacote office|google sheets|libreoffice)\b", re.I)
TOOLS = re.compile(r"(?:conhecimentos? (?:em|de) )?(?:microsoft )?(excel|word|powerpoint|outlook|access|power bi)\.?$")
SUITE = re.compile(r"\b(?:pacote office|microsoft office|office suite)\b", re.I)
FIRST_JOB = re.compile(r"\b(?:nunca trabalhei|sem experiência profissional|ainda não trabalhei|"
                       r"(?:ainda )?não (?:tenho|possuo) experiência(?: profissional)?|"
                       r"busco (?:o |meu )?primeiro emprego|busco (?:a |minha )?primeira oportunidade profissional|"
                       r"no (?:prior )?work experience|seeking my first job)\s*(?:[.!]|$)", re.I)
PRIOR_WORK = re.compile(r"\b(?:experiência (?:anterior|prévia|profissional|na área|no cargo|na função)|"
                        r"(?:previous|prior|professional|work) (?:\w+ ){0,3}experience)\b", re.I)


def _education(text, rows):
    middle = "fundamental" in text and "médio" not in text
    can_study = "cursando" in text
    education = [line for section, line in rows if section == "education" and not NEGATED.search(line)]
    for line in education:
        explicit = re.search(r"\b(?:ensino médio|2[º°o] grau|segundo grau|high school)\b", line, re.I)
        if middle or (can_study and "fundamental" in text):
            explicit = explicit or re.search(r"\bensino fundamental\b", line, re.I)
        if explicit and not re.search(r"incompleto|interrompido|incomplete", line, re.I):
            if can_study or re.search(r"\b(?:completo|concluíd[oa]|conclusão em \d{4}|diploma|graduated)\b", line, re.I):
                return "matched", line, "A escolaridade indicada no currículo atende ao nível solicitado."
    for i, line in enumerate(education):
        next_line = education[i + 1] if i + 1 < len(education) else ""
        # A university name or a standalone course is insufficient on its own.
        paired = re.search(r"\btecnologia em\b", line, re.I) and CAMPUS.search(next_line)
        if (DEGREE.search(line) or paired) and not re.search(
                r"curso técnico|desejo|objetivo|curso de curta duração|admissão|pré[- ]|admitted|planned", line, re.I):
            quote = line + "\n" + next_line if paired and len(line + next_line) < 599 else line
            return ("matched", quote, "Nível mínimo atendido por inferência. O currículo registra estudos de nível "
                    "superior. Isso não comprova a emissão de um diploma.")
    return "uncertain", "", "Confira o nível de ensino exigido e se o currículo informa a etapa cursada ou concluída."


def resolve(criterion, rows):
    """Return a grounded decision, or leave the item for the local model."""
    text = compact(criterion.text)
    if MINIMUM.fullmatch(text) or SCHOOL.fullmatch(text):
        return _education(text, rows)
    lines = [line for section, line in rows if section not in ("contact", "objective")]
    if PRIOR_WORK.search(text) and not re.search(r"\b(?:sem|dispensável|não|without|no|not)\b", text):
        if not any(section == "experience" for section, _ in rows):
            for section, line in rows:
                if section in ("summary", "objective", "other") and FIRST_JOB.search(line):
                    reason = ("A experiência é um diferencial e não impede a candidatura." if criterion.kind == "desired"
                              else "A vaga solicita experiência anterior. Projetos não substituem um vínculo profissional.")
                    return "conflict", line, "O currículo indica busca pelo primeiro emprego. " + reason
            if (any(section == "summary" and re.search(r"\bprimeira oportunidade\b", line, re.I)
                    for section, line in rows) and not any(
                        re.search(r"\b(?:trabalhei|emprego|estágio|contratad[oa]|freelancer|experiência|atuei)\b", line, re.I)
                        for line in lines)):
                return "uncertain", "", "A busca pela primeira vaga em uma área não esclarece todo o histórico profissional."
    if personal_only(text):
        topics = requested_topics(text)
        for line in lines:
            if all(supported(topic, line) for topic in topics):
                if WILLING in topics:
                    return "matched", line, "O currículo já expressa a intenção de aprender."
                extra = ""
                if re.search(r"verbal e escrita|oral e escrita", text) and "escrita" not in compact(line):
                    extra = " O currículo menciona comunicação em geral, sem detalhar as modalidades."
                return "matched", line, "O trecho indica a habilidade pedida, inclusive por equivalência de termos." + extra
        return "uncertain", "", "Característica de perfil sem declaração direta no currículo de origem."
    if match := TOOLS.fullmatch(text):
        for line in lines:
            if re.search(r"\b" + re.escape(match[1]) + r"\b", line, re.I) and not NEGATED.search(line):
                return "matched", line, "O programa aparece no currículo. O trecho não define um nível de domínio."
        if match[1] in ("word", "excel", "powerpoint") and not any(
                re.search(r"\b" + match[1] + r"\b", line, re.I) for line in lines):
            for section, line in rows:
                if section == "skills" and SUITE.search(line) and not NEGATED.search(line) and not re.search(
                        r"\b(?:apenas|somente|only|exceto|except)\b", line, re.I):
                    return ("partial", line, "O currículo cita o Pacote Office sem especificar esse programa. "
                            "O rascunho preserva o conhecimento declarado do pacote.")
        return "uncertain", "", "A ferramenta não está identificada no currículo. Outros programas não comprovam seu uso."
    if re.fullmatch(r"(?:conhecimentos? (?:básicos? )?(?:de|em) )?(?:pacote office|microsoft office|office suite)(?: básico)?\.?", text):
        for section, line in rows:
            if section == "skills" and SUITE.search(line) and not NEGATED.search(line):
                return "matched", line, "O currículo menciona conhecimentos do Pacote Office."
    if re.fullmatch(r"(?:conhecimentos? (?:básicos? )?(?:de|em) )?informática(?: básica)?\.?", text):
        for line in lines:
            if IT.search(line) and not NEGATED.search(line):
                return "matched", line, "O uso de ferramentas digitais dá suporte ao requisito geral de informática."
    return None
