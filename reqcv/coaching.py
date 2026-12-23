"""Personal qualities in the editable draft are separate from proof in the source."""
from dataclasses import dataclass
import re

from .schemas import compact, group, source_draft


@dataclass(frozen=True)
class Topic:
    pt: str
    en: str
    phrase: str


WILLING = Topic("Vontade de aprender", "Willingness to learn",
                r"(?:vontade|disposi[cç][aã]o|interesse|desejo|motiva[cç][aã]o) (?:de|em|para) aprender|"
                r"(?:dispost[oa]|abert[oa]) a aprender|quero aprender|(?:eager|willing|willingness) to learn")
DEVICES = Topic("Facilidade com equipamentos eletrônicos", "Comfortable using electronic devices",
                r"(?:facilidade|familiaridade|habilidade|afinidade|prática|experiência|conhecimento)"
                r" (?:em|no uso de|com|de|para) (?:usar |operar |utilizar |lidar com )?(?:aparelhos? |equipamentos? |dispositivos? )?eletr[oô]nic[oa]s?"
                r"|(?:uso|manuseio|operação) de (?:aparelhos? |equipamentos? |dispositivos? )?eletr[oô]nicos?"
                r"|(?:uso|usar|utilizo|utilizar|opero|operar|manuseio|manusear) (?:aparelhos? |equipamentos? |dispositivos? )?eletr[oô]nicos?"
                r"|(?:using|use|with|operate|operating|handling) (?:electronic (?:equipment|devices?)|electronics)")
TOPICS = (
    WILLING, DEVICES,
    Topic("Facilidade de aprendizado", "Quick learner",
          r"facilidade (?:de|em|para) (?:aprend\w*|assimilar)|f[áa]cil de aprender|"
          r"aprend\w* (?:com facilidade|f[áa]cil|r[áa]pid[oa]\w*)|"
          r"r[áa]pid[oa] aprend\w*|quick learner|learn\w* quickly|fast learner"),
    Topic("Comunicação", "Communication",
          r"comunica(?:[cç][aã]o|tiv[oa]s?|r)|communication|communicative"),
    Topic("Trabalho em equipe", "Teamwork",
          r"trabalh\w* (?:bem )?em (?:equipe|grupo)|espírito de equipe|colaborativ[oa]|teamwork|team player|"
          r"worked (?:on|in|with) a team"),
    Topic("Organização", "Organization",
          r"organiza(?:[cç][aã]o|d[oa]s?)|organizei|organi[sz]ation(?:al)?|organi[sz]ed"),
    Topic("Proatividade", "Initiative", r"pro[ -]?ativ\w*|iniciativa|proactive|initiative"),
    Topic("Adaptabilidade", "Adaptability",
          r"adaptabilidade|adaptável|facilidade de adaptação|adaptability|adaptable|"
          r"facilidade (?:para|em) lidar com (?:diferentes|várias|diversas) (?:atividades|tarefas)"),
    Topic("Responsabilidade", "Responsibility", r"responsabilidade|responsável(?! (?:por|pel[oa]))|responsible(?! for)"),
    Topic("Comprometimento", "Commitment", r"comprometid[oa]s?|comprometimento|commitment|committed"),
    Topic("Atenção aos detalhes", "Attention to detail", r"atenção a(?:os)? detalhes|atent[oa] aos detalhes|attention to detail|detail.oriented"),
    Topic("Empatia", "Empathy", r"empatia|empátic[oa]|empathy|empathetic"),
    Topic("Pontualidade", "Punctuality", r"pontualidade|pontual|punctual(?:ity)?"),
    Topic("Resolução de problemas", "Problem-solving", r"(?:re)?solução de problemas|problem[ -]solving"),
)


def _matches(pattern, text):
    return bool(re.search(r"\b(?:" + pattern + r")\b", text, re.I))


def requested_topics(text):
    return [topic for topic in TOPICS if _matches(topic.phrase, text)]


def _positive(text):
    return not _matches(r"sem|nunca|n[aã]o|never|without|not|no experience|quero aprender|interesse em|interested in", text)


def willing(text):
    return _matches(WILLING.phrase, text) and not _matches(
        r"sem|nunca|n[aã]o|never|without|not|no willingness|unwilling", text)


def supported(topic, text):
    if topic is WILLING:
        return willing(text)
    return _positive(text) and _matches(topic.phrase, text)


def unconfirmed_skill(requirement, quote):
    for topic in requested_topics(requirement):
        if not supported(topic, quote):
            return ("Confirme quais aparelhos você utilizou e para qual tarefa." if topic is DEVICES else
                    "O trecho não menciona " + topic.pt.lower() + ".")
    return ""


def personal_only(text):
    """Recognize a profile description without swallowing credentials or technical requirements."""
    topics = requested_topics(text)
    if not topics or DEVICES in topics:
        return False
    for topic in topics:
        text = re.sub(r"\b(?:" + topic.phrase + r")\b", "", text, flags=re.I)
    rest = re.sub(r"\b(?:e se desenvolver profissionalmente|e crescer profissionalmente|verbal e escrita|"
                  r"oral e escrita|facilidade (?:para|de|em)|habilidades? (?:de|em)|boa|bom|excelente|perfil|ter|demonstrar|"
                  r"e|and|good|strong|skills|written and verbal|verbal and written)\b", "", text, flags=re.I)
    return not re.search(r"\w", rest)


def profile_for(posting, draft, analysis):
    """Use the vacancy's own requirements, never the employer's narrative or a fixed default list."""
    source = [line for block in draft.sections if group(block.heading) in ("skills", "summary", "experience", "projects", "activities")
              for line in block.lines]
    conflicts = {topic for item in analysis.findings if item.status == "conflict"
                 for topic in requested_topics(item.requirement)} if analysis else set()
    profile = {}
    for item in posting.criteria:
        if re.search(r"\b(?:sem|não|not|without|dispensável|desnecessári[oa])\b", item.text, re.I):
            continue
        for topic in requested_topics(item.text):
            if topic is DEVICES or topic in conflicts:
                continue
            if any(_matches(topic.phrase, line) and _matches(r"sem|não|nunca|not|without|never", line) for line in source):
                continue
            if not personal_only(item.text) and not any(supported(topic, line) for line in source):
                continue
            profile[topic] = any(supported(topic, line) for line in source)
    return profile


def _question(text):
    for pattern, prompt in (
        (r"dispon|availab|horas? por semana|shift", "Em quais dias e horários você realmente pode trabalhar?"),
        (r"pacote office|microsoft office|office suite", "Quais programas do Office você já usou e para quais tarefas?"),
        (r"\b(?:word|excel|powerpoint)\b", "Que tarefa você já realizou com essa ferramenta?"),
        (r"experi[eê]ncia|experience", "Em qual função, contexto e período você realizou essa atividade?"),
        (r"escolaridade|ensino|graduação|education|degree", "Qual é o curso e qual etapa você já concluiu?"),
        (r"idioma|inglês|english|fluente|espanhol|spanish", "Em quais situações você já usou o idioma e em qual nível?"),
        (r"caixa|atendimento|clientes?|customer", "Você já realizou essa tarefa diretamente? Como foi?"),
    ):
        if re.search(pattern, text, re.I):
            return prompt
    return "Em que situação você demonstrou esse requisito?"


def coaching(request, draft):
    """Reserve follow-up questions for facts and equipment, not personal qualities."""
    english = any(b.heading in ("Objective", "Summary", "Skills", "Education", "Projects", "Work Experience",
                                "Relevant Courses", "Languages") for b in draft.sections)
    original = compact(request.resume)
    pending = []
    for item in request.analysis.findings if request.analysis else ():
        if item.status != "uncertain" or personal_only(item.requirement):
            continue
        if DEVICES in requested_topics(item.requirement):
            clue = r"informática|software|programação|tecnologia|sistemas|aplicativo|computador|computer|python|javascript"
            excerpt = next((line for b in source_draft(request.resume).sections if group(b.heading) != "objective"
                            for line in b.lines if _positive(line) and _matches(clue, line) and compact(line) in original), "")
            pending.append({"label": DEVICES.pt, "question": "Quais aparelhos você usa com autonomia e para fazer o quê?",
                            "tip": "Cite um aparelho que já usou e uma tarefa real.", "excerpt": excerpt[:230],
                            "value": DEVICES.en if english else DEVICES.pt, "section": "Skills" if english else "Habilidades"})
        else:
            pending.append({"label": item.requirement, "question": _question(item.requirement),
                            "tip": item.explanation, "excerpt": "", "value": "",
                            "section": "Additional Information" if english else "Informações adicionais"})
    return {"pending": pending}
