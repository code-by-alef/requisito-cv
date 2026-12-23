"""Match the work described in a posting to source skills and project evidence."""
import re

from .coaching import WILLING, DEVICES, profile_for, requested_topics
from .evidence import FIRST_JOB
from .schemas import compact, group


# These are related activities, not job titles or additional requirements.
CODE = r"software|c[oó]digo|code|coding|programa[cç][aã]o|programming|desenvolvedor\w*|developer\w*|front.end|back.end|full.stack"
OFFICE = r"administrativ\w*|planilhas?|documentos|pacote office|office suite|spreadsheets?|paperwork|faturamento|agendas?|invoicing"
SERVICE = r"atendimento|atender|clientes?|customers?|service|público|recep[cç][aã]o|vendas|loja|balcão|atendente|retail"
RECORDS = r"estoque|inventário|inventory|warehouse|conferência|cadastro|logística|stock|data entry"
DATA = r"an[aá]lise de dados|data analy\w*|banco de dados|database\w*|business intelligence|power bi|sql"
TEAM = r"equipe|teamwork|team|colabora\w*|colaboração|collaborat\w*"
PROBLEM = r"resolu[cç][aã]o de problemas|solu[cç][aã]o de problemas|problem[ -]solving"
DEVELOPMENT = r"javascript|typescript|python|java|react(?: native)?|expo|html5?|css|github|git|docker|sql|c\+\+|c#|kotlin|rust|swift"
TECH = DEVELOPMENT + r"|software|api|aplicativo\w*|app|browser extension|programa[cç][aã]o|mobile|asyncstorage|front.end|back.end"
QUALIFIED = r"n[aã]o|sem|nunca|apenas|not|without|never|only|no experience|learning|aprendendo|iniciando|beginner|básic\w*|basic|curso|course"
CHECKS = r"valid\w*|test\w*|corrig\w*|correct\w*|detect\w*|check\w*|resolv\w*|debug\w*|diagnos\w*|verific\w*|revis\w*|review\w*"


def has(pattern, text):
    return bool(re.search(r"(?<!\w)(?:" + pattern + r")(?!\w)", text, re.I))


def joined(items, english):
    connector = " and " if english else " e "
    return ", ".join(items[:-1]) + connector + items[-1] if len(items) > 1 else "".join(items)


def project_highlight(title, line):
    """Condense a verified action, retaining the project and avoiding ownership claims."""
    if not title or len(title) > 42 or has(QUALIFIED + r"|could|would|aim|planned|helped|assisted", line):
        return ""
    actions = {"validated": "validating", "tested": "testing", "fixed": "fixing", "reviewed": "reviewing",
               "detected": "detecting", "verified": "verifying", "corrected": "correcting"}
    if action := re.match(r"^(?:I )?(\w+) (.+)", line):
        verb = actions.get(action[1].lower())
        if verb:
            obj = re.split(r" and (?:applied|implemented|developed|built|created|added|wrote) ", action[2])[0].strip(" .")
            if len(obj) <= 64 and not re.search(r"\d|[,;]", obj):
                return f"{verb} {obj} in {title}"
    if re.match(r"^(?:I )?(?:built|developed|created) ", line, re.I):
        auto = re.search(r"\bautomatically (corrects|checks|detects|validates|tests) ([^,;.!?]{2,45})\.?$", line, re.I)
        if auto:
            verbs = {"corrects": "correcting", "checks": "checking", "detects": "detecting",
                     "validates": "validating", "tests": "testing"}
            return f"automatically {verbs[auto[1].lower()]} {auto[2]} in {title}"
    return ""


def task_phrase(duties, english):
    """Only use short verb phrases from the posting as intentions, never as work history."""
    candidates = []
    for line in duties:
        if len(line) > 115 or re.search(r"[:@<>]|https?://|\b(?:you|your|você|seu|sua)\b", line, re.I):
            continue
        if english:
            if not re.match(r"^(?:develop|create|support|design|evaluate|assist|build|review|identify|organize|"
                            r"manage|prepare|monitor|maintain|coordinate|handle|process|resolve|deliver|analyze|test)\b", line, re.I):
                continue
        elif not re.match(r"^[a-záéíóúçãõ]+[aei]r\s+", line, re.I):
            continue
        line = re.sub(r" da área$", "", line)
        line = re.sub(r"^Apoiar nas ", "Apoiar as ", line, flags=re.I)
        line = re.sub(r"^Realizar (?:a )?organização e atualização de ", "Organizar e atualizar ", line, flags=re.I)
        candidates.append(line[0].lower() + line[1:])
    if not candidates:
        return ""
    if english and candidates[0].startswith(("evaluate ", "review ")):
        feedback = next((re.search(r"\bprovide (?:technical )?feedback\b", item) for item in candidates
                         if "provide" in item and "feedback" in item), None)
        if feedback and "feedback" not in candidates[0]:
            return candidates[0] + " and " + feedback[0]
    if not english and len(candidates) > 1 and len(" ".join(candidates[:2])) < 96:
        if candidates[0] == "realizar rotinas administrativas":
            return candidates[1]
        second = re.sub(r"^organizar e atualizar ", "atualizar ", candidates[1])
        return joined([candidates[0], second], False)
    return candidates[0]


class Target:
    def __init__(self, posting, draft, english, analysis=None):
        self.english = english
        self.role = posting.role
        self.duties = posting.duties
        self.text = compact(" ".join([self.role, *self.duties, *(c.text for c in posting.criteria)]))
        self.code = has(CODE, self.text)
        self.data = has(DATA, self.text)
        self.office = has(OFFICE, self.text)
        self.service = has(SERVICE, self.text)
        self.records = has(RECORDS, self.text)
        self.entry = has(r"aprendiz|apprentice|primeiro emprego|first job|entry.level", self.role)
        self.operations = self.office or self.service or self.records or self.entry
        self.technical = self.code or self.data or has(DEVELOPMENT, self.text)
        self.task = task_phrase(self.duties, english)
        self.profile = profile_for(posting, draft, analysis)
        self.focused = bool(self.role or self.task or self.operations or self.technical or self.profile)
        self.source = {key: [line for b in draft.sections if group(b.heading) == key for line in b.lines]
                       for key in ("summary", "skills", "projects", "experience", "courses")}
        self.prior = " ".join(self.source["summary"])
        self.first_job = bool(FIRST_JOB.search(self.prior))
        self.first = self.first_job or has(r"primeir[ao] (?:emprego|vaga|oportunidade|experiência)|first (?:job|role|opportunity|trainee)", self.prior)
        self.labels = self._select()
        self.priorities = []
        self.proposals = []
        for topic, stated in self.profile.items():
            label = topic.en if english else topic.pt
            if not stated:
                self.proposals.append(label)
            if topic is WILLING:
                continue
            if not stated and topic.pt in ("Responsabilidade", "Comprometimento", "Atenção aos detalhes"):
                self.priorities.append(label.lower())
            elif not any(topic in requested_topics(value) for value in self.labels):
                self.labels.append(label)

    def objective(self):
        if self.role:
            start = ("Work as " if self.english else "Atuar como ") + self.role
            if self.english and not re.match(r"^(?:a|an|the)\s", self.role, re.I):
                article = "an " if self.role[0].lower() in "aeiou" else "a "
                start = "Work as " + article + self.role
            if self.task:
                if self.english and " and provide " in self.task:
                    action = self.task.replace(" and provide ", ", then provide ")
                    return start + " to " + action + "."
                if not self.english and self.task.startswith("apoiar as ") and " e atualizar " in self.task:
                    return start + " no apoio às " + self.task.removeprefix("apoiar as ").replace(
                        " e atualizar ", " e na atualização de ") + "."
                return start + (" to " if self.english else " para ") + self.task + "."
            return start.rstrip(".") + "."
        if self.task:
            return self.task[0].upper() + self.task[1:] + "."
        if self.office:
            return "Support administrative operations." if self.english else "Atuar no apoio às rotinas administrativas."
        if self.service:
            return "Work in customer service." if self.english else "Atuar no atendimento ao público."
        if self.code:
            return "Work in software development." if self.english else "Atuar no desenvolvimento de software."
        return ""

    def _rank(self, part):
        if has(re.escape(part), self.text):
            return 10
        if has(r"trabalho em equipe|teamwork", part) and has(TEAM, self.text):
            return 9
        if self.code and has(r"data validation|valida[cç][aã]o de dados|" + PROBLEM, part):
            return 9
        if self.technical and has(DEVELOPMENT + r"|data validation|valida[cç][aã]o de dados", part):
            if self.code or has(r"sql|python|data validation|validação de dados", part):
                return 7
        if (self.office or self.records or self.data) and has(r"excel|planilhas?|spreadsheets?", part):
            return 8
        if self.service and has(r"comunica[cç][aã]o|communication|atendimento|customer service", part):
            return 7
        if (self.operations or self.technical) and has(PROBLEM, part):
            return 4
        if self.operations and has(r"organiza[cç][aã]o|organi[sz]ation|adaptabilidade|adaptability|trabalho em equipe|teamwork", part):
            return 3
        if self.code and has(r"teamwork|trabalho em equipe", part):
            return 2
        return 0

    def _select(self):
        choices = {}
        if not self.focused:
            return []
        for line in self.source["skills"]:
            for sentence in re.split(r"(?<=[.!?])\s+|[|;]", line):
                if (self.office or has(r"word|excel|powerpoint|informática", self.text)) and re.fullmatch(
                        r"(?:(?:conhecimentos? básicos? (?:em|de) )?(?:pacote office|microsoft office)"
                        r"(?:\s*[-–—(]?\s*básico\)?)?|basic microsoft office)\.?", sentence.strip(), re.I):
                    label = sentence.strip().rstrip(".")
                    choices[compact(label)] = (8, label)
                    continue
                if has(QUALIFIED, sentence) or re.search(r"\d+\s*(?:anos|meses|years|months)", sentence, re.I):
                    continue
                if has(r"projetos?|projects?|interesse|interested|usando|using|desejo|quero|busco", sentence):
                    continue
                sentence = re.sub(r"^(?:conhecimentos? (?:em|de)|knowledge of)\s+", "", sentence.strip(), flags=re.I)
                for item in re.split(r",\s*|\s+(?:e|and)\s+", sentence.strip(" .")):
                    item = item.strip(" .")
                    if not item or len(item.split()) > 5:
                        continue
                    topics = [t for t in requested_topics(item) if t is not DEVICES]
                    if topics:
                        for topic in topics:
                            if topic in self.profile and topic is not WILLING:
                                label = topic.en if self.english else topic.pt
                                choices[compact(label)] = (9, label)
                        continue
                    score = self._rank(item)
                    if score:
                        label = item[0].upper() + item[1:]
                        choices.setdefault(compact(label), (score, label))
        return [value[1] for value in sorted(choices.values(), key=lambda v: -v[0])[:9]]

    def project_relevant(self, lines):
        if self.technical or not self.focused:
            return True
        # Exclude a technical project only where there is no direct link to the work.
        text = " ".join(lines)
        if not has(TECH, text):
            return True
        terms = set(re.findall(r"\w{5,}", self.text)) - {
            "trabalho", "equipe", "comunicação", "organização", "projetos", "projeto", "experiência",
            "skills", "projects", "project", "experience", "teamwork", "communication", "ability"}
        return bool(terms.intersection(re.findall(r"\w{5,}", compact(text))))

    def _technical_summary(self):
        # Keep the applicant's own action and scope. Favor evidence of checking and fixing.
        title = ""
        actions = []
        for line in self.source["projects"]:
            if "|" in line:
                title = line.partition("|")[0].strip()
            elif 25 <= len(line) <= 175 and has(CHECKS, line) and not has(r"never|without|nunca|não|sem", line):
                actions.append((title, line))
        if not actions:
            return ""
        if len(actions) < 2 and has(r"helped|contributed|colaborei|contribuí|ajudei", self.prior):
            return ""
        if self.english and len(actions) >= 2:
            highlights = [project_highlight(title, line) for title, line in actions[:2]]
            if all(highlights):
                return "My software projects include " + joined(highlights, True) + "."
        result = []
        for name, line in actions[:2]:
            if self.english and re.match(r"^(?:Built|Created|Implemented|Developed|Validated|Tested|Fixed|Debugged|Reviewed) ", line):
                line = "I " + line[0].lower() + line[1:]
            if name and len(name) < 42 and self.english and line.startswith("I "):
                line = f"For {name}, " + line
            result.append(line.rstrip(".") + ".")
        if self.english and all(line.startswith("I ") for line in result):
            parts = [line[2:].rstrip(".") for line in result]
            if len(parts) == 2 and len(" ".join(parts)) > 140:
                return "In my software projects, " + result[0] + " " + result[1]
            return "In my software projects, I " + joined(parts, True) + "."
        return " ".join(result)

    def intent(self):
        sentences = []
        if self.priorities:
            values = joined(self.priorities, self.english)
            if self.english:
                sentences.append("I value " + values + ".")
            elif has(r"prazos", self.text):
                sentences.append("Meu foco é cumprir prazos com " + values + ".")
            else:
                sentences.append("Valorizo " + values + ".")
        if WILLING in self.profile:
            if self.english:
                sentences.append("I am eager to learn and develop professionally.")
            elif has(r"lançamentos em sistemas internos", self.text):
                sentences.append("Tenho vontade de aprender a fazer lançamentos em sistemas internos e de me desenvolver na área.")
            else:
                sentences.append("Tenho vontade de aprender as rotinas da função e de me desenvolver profissionalmente.")
        return " ".join(sentences)

    def summary(self):
        if not self.focused or has(r"apenas|somente|sem|n[aã]o|only|not|cannot|never|without", self.prior):
            return ""
        if self.code and (specific := self._technical_summary()):
            return specific
        proven = [label for label in self.labels if label not in self.proposals]
        if not proven or not (self.operations or self.technical or self.duties):
            return ""
        labels = [label if has(DEVELOPMENT + r"|excel|office|power bi", label) or label.isupper()
                  else label[0].lower() + label[1:] for label in proven]
        pieces = []
        if self.first and self.operations and not self.technical and not self.source["experience"]:
            if self.english:
                pieces.append("I am seeking my first opportunity in this field.")
            else:
                area = "na área administrativa" if self.office else "no atendimento ao público" if self.service else "nesta área"
                pieces.append("Busco meu primeiro emprego." if self.first_job else f"Busco minha primeira oportunidade {area}.")
        if self.english:
            pieces.append("My skills include " + joined(labels[:3], True) + ".")
        else:
            excel = next((item for item in labels if has("excel", item)), None)
            if excel and len(labels) > 1:
                labels = [item for item in labels if not has(r"office", item)]
            if excel and has(r"planilhas?", self.text):
                task = ("elaboração e atualização de planilhas e relatórios" if has("planilhas e relatórios", self.text)
                        else "organização de planilhas")
                pieces.append(f"Quero aplicar meus conhecimentos de {excel} na {task}.")
                labels.remove(excel)
            elif excel:
                labels.remove(excel)
                pieces.append("Tenho conhecimentos de " + excel + ".")
            if labels and not self.priorities:
                contribution = "Posso contribuir com " + joined(labels[:3], False)
                if "trabalho em equipe" in labels and "comunicação" in labels and has(r"atendimento interno e externo", self.text):
                    contribution = "Valorizo o trabalho em equipe e a comunicação clara no atendimento interno e externo"
                pieces.append(contribution + ".")
        return " ".join(pieces)
