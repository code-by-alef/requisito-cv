"""Short review questions for possible skills. Hints never count as evidence."""
from dataclasses import dataclass
import re

from .schemas import compact, group, source_draft


@dataclass(frozen=True)
class Topic:
    pt: str
    en: str
    phrase: str
    clue: str
    question: str
    tip: str
    optional: bool = True


WILLING = Topic("Vontade de aprender", "Willingness to learn",
                r"(?:vontade|disposi[cç][aã]o|interesse|desejo|motiva[cç][aã]o) (?:de|em|para) aprender|"
                r"(?:dispost[oa]|abert[oa]) a aprender|quero aprender|(?:eager|willing|willingness) to learn",
                r"curso|course|estud\w*|aprend\w*|learn\w*",
                "Você quer aprender as atividades desta vaga e se desenvolver na função?",
                "Confirme sua intenção no resumo. Se quiser, cite uma rotina que gostaria de aprender.", False)

TOPICS = (
    WILLING,
    Topic("Facilidade com equipamentos eletrônicos", "Comfortable using electronic devices",
          r"(?:facilidade|familiaridade|habilidade|afinidade|prática|experiência|conhecimento)"
          r" (?:em|no uso de|com|de|para) (?:usar |operar |utilizar |lidar com )?(?:aparelhos? |equipamentos? |dispositivos? )?eletr[oô]nic[oa]s?"
          r"|(?:uso|manuseio|operação) de (?:aparelhos? |equipamentos? |dispositivos? )?eletr[oô]nicos?"
          r"|(?:uso|usar|utilizo|utilizar|opero|operar|manuseio|manusear) (?:aparelhos? |equipamentos? |dispositivos? )?eletr[oô]nicos?"
          r"|(?:using|use|with|operate|operating|handling) (?:electronic (?:equipment|devices?)|electronics)",
          r"informática|software|programação|tecnologia|sistemas|aplicativo|computador|computer|python|javascript",
          "Quais aparelhos você usa com autonomia e para fazer o quê?",
          "Um projeto de tecnologia pode ajudar a lembrar exemplos. Cite aparelhos que já usou e uma tarefa real. Saber usar um aparelho e saber consertá-lo são habilidades diferentes.", False),
    Topic("Facilidade de aprendizado", "Quick learner",
          r"facilidade (?:de|em|para) (?:aprend\w*|assimilar)|f[áa]cil de aprender|"
          r"aprend\w* (?:com facilidade|f[áa]cil|r[áa]pid[oa]\w*)|"
          r"r[áa]pid[oa] aprend\w*|quick learner|learn\w* quickly|fast learner",
          r"aprend\w*|estud\w*|curso|course|developed|desenvolv\w*|implementei|implemented",
          "Que ferramenta ou rotina você aprendeu e depois usou sem ajuda?",
          "Conte como aprendeu e onde aplicou. Mencione o tempo apenas se lembrar dele."),
    Topic("Comunicação", "Communication",
          r"comunica(?:[cç][aã]o|tiv[oa]s?|r)|communication|communicative",
          r"apresent\w*|orient\w*|expliqu\w*|atendi\w*|equipe|team|presented|explained|customers?",
          "Quando você precisou explicar algo ou tirar a dúvida de alguém?",
          "Diga para quem explicou e como verificou se a pessoa entendeu."),
    Topic("Trabalho em equipe", "Teamwork",
          r"trabalh\w* (?:bem )?em (?:equipe|grupo)|espírito de equipe|colaborativ[oa]|teamwork|team player|"
          r"worked (?:on|in|with) a team",
          r"equipe|grupo|colabor\w*|contribu\w*|team|collaborat\w*|contributed",
          "Qual foi a sua parte em uma tarefa feita em grupo?",
          "Identifique o que fez com a equipe e qual entrega ficou sob sua responsabilidade."),
    Topic("Organização", "Organization",
          r"organiza(?:ção|d[oa]s?)|organizei|organi[sz]ation(?:al)?|organi[sz]ed",
          r"planilha\w*|excel|arquiv\w*|controle|registros|pedidos|spreadsheet\w*|records",
          "Como costuma organizar prazos, documentos ou informações?",
          "Cite um método que você já usou para acompanhar tarefas e evitar esquecimentos."),
    Topic("Proatividade", "Initiative",
          r"proativ\w*|iniciativa|proactive|initiative",
          r"propus|sugeri|melhorei|criei|identified|improved|proposed",
          "Você resolveu algum problema antes de alguém pedir?",
          "Explique o que percebeu, a ação que tomou e o que mudou."),
    Topic("Adaptabilidade", "Adaptability",
          r"adaptabilidade|adaptável|facilidade de adaptação|adaptability|adaptable",
          r"mudanç\w*|ajust\w*|adaptei|migrei|adapted|changed",
          "Em qual situação você precisou mudar a forma de trabalhar?",
          "Descreva como se adaptou a uma nova ferramenta, equipe ou rotina."),
)


def _matches(pattern, text):
    return bool(re.search(r"\b(?:" + pattern + r")\b", text, re.I))


def requested_topics(text):
    return [topic for topic in TOPICS if _matches(topic.phrase, text)]


def _positive(text):
    return not _matches(r"sem|nunca|n[aã]o|never|without|not|no experience|quero aprender|interesse em|interested in", text)


def unconfirmed_skill(requirement, quote):
    for topic in requested_topics(requirement):
        if topic is WILLING and willing(quote):
            continue
        if not _positive(quote) or not _matches(topic.phrase, quote):
            return topic.question
    return ""


def willing(text):
    return _matches(WILLING.phrase, text) and not _matches(
        r"sem|nunca|n[aã]o|never|without|not|no willingness|unwilling", text)


def _question(text, explanation):
    for pattern, prompt in (
        (r"dispon|availab|horas? por semana|shift", "Em quais dias e horários você realmente pode trabalhar?"),
        (r"pacote office|microsoft office|office suite", "Quais programas do Office você já usou e para quais tarefas?"),
        (r"experi[eê]ncia|experience", "Em qual função, contexto e período você realizou essa atividade?"),
        (r"escolaridade|ensino|graduação|education|degree", "Qual é o curso e qual etapa você já concluiu?"),
        (r"idioma|inglês|english|fluente|espanhol|spanish", "Em quais situações você já usou o idioma e em qual nível?"),
        (r"caixa|atendimento|clientes?|customer", "Você já realizou essa tarefa diretamente? Como foi?"),
    ):
        if re.search(pattern, text, re.I):
            return prompt
    return "Em que situação você demonstrou esse requisito?" if explanation else "Que fato você quer acrescentar?"


def coaching(request, draft):
    """Keep proposed content outside the exportable draft until the applicant accepts it."""
    english = any(b.heading in ("Objective", "Summary", "Skills", "Education", "Projects", "Work Experience",
                                "Relevant Courses", "Languages") for b in draft.sections)
    original = compact(request.resume)
    lines = [line for section in source_draft(request.resume).sections
             if group(section.heading) != "objective" for line in section.lines
             if compact(line) in original and _positive(line)]
    existing = []
    pending = []
    optional = []
    covered = set()
    for topic in TOPICS:
        if any(group(block.heading) == "skills" and any(_positive(text) and _matches(topic.phrase, text)
               for text in block.lines) for block in draft.sections):
            existing.append(topic.pt)
            covered.add(topic.pt)

    def add(topic, requested, evidence=""):
        if topic.pt in covered:
            return
        covered.add(topic.pt)
        excerpt = next((line for line in lines if _matches(topic.clue, line)), "")
        if evidence and compact(evidence) in original and _positive(evidence):
            excerpt = evidence
        target = pending if requested else optional
        if topic is WILLING:
            value = ("I am eager to learn the duties of this role and develop professionally." if english else
                     "Tenho vontade de aprender as rotinas da função e de me desenvolver profissionalmente.")
            activities = " ".join(request.analysis.activities) if request.analysis else ""
            if not english and _matches(r"lançamentos em sistemas internos", activities):
                value = "Tenho vontade de aprender a fazer lançamentos em sistemas internos e de me desenvolver na área."
            target.append({"label": topic.pt, "question": topic.question, "tip": topic.tip,
                           "excerpt": excerpt[:230], "value": value, "section": "Summary" if english else "Resumo"})
            return
        target.append({"label": topic.pt, "question": topic.question, "tip": topic.tip,
                       "excerpt": excerpt[:230], "value": topic.en if english else topic.pt,
                       "section": "Skills" if english else "Habilidades"})

    for item in request.analysis.findings if request.analysis else ():
        topics = requested_topics(item.requirement)
        if item.status == "uncertain":
            for topic in topics:
                add(topic, True)
                if topic is WILLING:
                    # Initiative is a separate claim, never a synonym for motivation.
                    add(next(t for t in TOPICS if t.pt == "Proatividade"), True)
            if not topics or all(topic.pt in existing for topic in topics):
                pending.append({"label": item.requirement, "question": _question(item.requirement, item.explanation),
                                "tip": item.explanation, "excerpt": "", "value": "",
                                "section": "Additional Information" if english else "Informações adicionais"})
        elif item.status == "matched":
            for topic in topics:
                # A supporting activity can be worth highlighting in Skills, with consent.
                if topic is not WILLING:
                    add(topic, True, item.resume_quote)
    duties = " ".join(request.analysis.activities) if request.analysis else ""
    for topic in TOPICS:
        relevant = (_matches(topic.phrase, duties) or any(_matches(topic.clue, line) for line in lines)
                    or (topic.pt == "Adaptabilidade" and _matches(r"rotinas|agendas?|atendimento|shifts?", duties)))
        if topic.optional and relevant:
            add(topic, False)
    return {"pending": pending, "optional": optional, "existing": existing}
