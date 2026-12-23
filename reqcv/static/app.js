const $ = id => document.getElementById(id);
function setTheme(dark) {
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  $("theme").textContent = dark ? "☀ Claro" : "☾ Escuro";
  $("theme").setAttribute("aria-pressed", String(dark));
  $("theme").title = dark ? "Mudar para tema claro" : "Mudar para tema escuro";
}
let preference;
try { preference = localStorage.getItem("reqcv-theme"); } catch { /* storage disabled */ }
setTheme(preference ? preference === "dark" : matchMedia("(prefers-color-scheme: dark)").matches);
$("theme").addEventListener("click", () => {
  setTheme(document.documentElement.dataset.theme !== "dark");
  try { localStorage.setItem("reqcv-theme", document.documentElement.dataset.theme); } catch { /* tab only */ }
});

const state = {
  analysis: null, profile: "general", profiles: {}, template: null,
  previewUrl: null, revision: 0, pending: false,
};
const statuses = {
  matched: { icon: "✓", label: "Comprovado" },
  conflict: { icon: "×", label: "Divergência" },
  uncertain: { icon: "?", label: "A confirmar" },
  partial: { icon: "≈", label: "Indício parcial" },
};
const categories = { required: "Obrigatório", desired: "Desejável", unclear: "Tipo a confirmar" };
const fieldNames = {
  name: "nome", contact: "contato", summary: "resumo", experience: "experiência", education: "formação",
  skills: "competências", projects: "projetos", courses: "cursos", languages: "idiomas",
  other: "informações adicionais", body: "seções do currículo", photo: "foto",
};

function element(name, classes, text) {
  const node = document.createElement(name);
  if (classes) node.className = classes;
  if (text !== undefined) node.textContent = text;
  return node;
}

async function api(path, body) {
  const multipart = body instanceof FormData;
  const response = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: multipart ? undefined : { "Content-Type": "application/json" },
    body: multipart ? body : JSON.stringify(body),
  });
  if (!response.ok) {
    const info = await response.json().catch(() => ({}));
    throw new Error(info.message || "O aplicativo local não conseguiu concluir a operação.");
  }
  return response;
}

function notify(text = "", mode = "", scroll = false) {
  const feedback = $("feedback");
  feedback.textContent = text;
  feedback.className = "feedback" + (mode ? " " + mode : "");
  feedback.hidden = !text;
  if (text && scroll) feedback.scrollIntoView({ block: "nearest" });
}

function busy(active) {
  state.pending = active;
  for (const id of ["import-job", "resume-file", "template-file", "analyze", "next", "adapt", "ats-docx", "ats-pdf", "ats-preview", "clear", "paste-job"]) $(id).disabled = active;
  $("template-preview").disabled = active || !state.template;
  $("template-docx").disabled = active || !state.template;
}

function timer(target) {
  const start = performance.now();
  const update = () => {
    const seconds = Math.floor((performance.now() - start) / 1000);
    target.textContent = Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
  };
  update();
  const id = setInterval(update, 1000);
  return () => clearInterval(id);
}

async function run(message, action) {
  if (state.pending) return;
  busy(true);
  const revision = state.revision;
  notify(message, "pending");
  try {
    await action(() => revision === state.revision);
  } catch (error) {
    notify(error.message, "error", true);
  } finally {
    busy(false);
    if ($("feedback").classList.contains("pending")) notify();
  }
}

function step(name, scroll = false) {
  for (const link of document.querySelectorAll("[data-step]")) {
    const current = link.dataset.step === name;
    link.classList.toggle("current", current);
    if (current) link.setAttribute("aria-current", "step");
    else link.removeAttribute("aria-current");
  }
  if (scroll) $(name).scrollIntoView({ block: "start" });
}

for (const link of document.querySelectorAll("[data-step]")) {
  link.addEventListener("click", event => {
    event.preventDefault();
    const name = link.dataset.step;
    if (!$(name).hidden) step(name, true);
  });
}

function resetPreview() {
  $("visual-preview").hidden = true;
  $("preview-frame").removeAttribute("src");
  $("preview-link").removeAttribute("href");
  if (state.previewUrl) URL.revokeObjectURL(state.previewUrl);
  state.previewUrl = null;
}

function resetTemplate(clearFile = true) {
  state.template = null;
  $("photo-field").hidden = true;
  $("photo").value = "";
  $("template-fields").textContent = "";
  $("template-preview").disabled = true;
  $("template-docx").disabled = true;
  if (clearFile) $("template-file").value = "";
  resetPreview();
}

function sourceChanged() {
  state.revision += 1;
  state.analysis = null;
  $("target-role").value = "";
  $("target-role").readOnly = false;
  $("activity-list").replaceChildren();
  $("comparison").hidden = true;
  $("adaptation").hidden = true;
  for (const id of ["role", "company", "terms", "metrics", "warnings", "profile-notice", "findings", "evidence-count", "progress-detail", "questions"]) {
    $(id).replaceChildren();
  }
  $("editor").replaceChildren();
  $("changes").replaceChildren();
  $("suggestions").replaceChildren();
  $("candidate").value = "";
  $("contact").value = "";
  resetTemplate();
  step("materials");
}

function sourceData() {
  return { job: $("job").value.trim(), resume: $("resume").value.trim() };
}

async function refreshTools() {
  try {
    const [statusResponse, profileResponse] = await Promise.all([api("/api/status"), api("/api/profiles")]);
    const status = await statusResponse.json();
    state.profiles = await profileResponse.json();
    const badge = $("runtime");
    const messages = [];
    badge.replaceChildren(element("i"));
    badge.append(status.ollama === "ready" ? "IA local pronta" : "IA local indisponível");
    badge.classList.toggle("ready", status.ollama === "ready");
    if (status.ollama !== "ready") messages.push("Inicie o Ollama em modo local e prepare " + status.model + ".");
    if (!status.office) messages.push("Configure o LibreOffice para habilitar o PDF e a prévia visual do DOCX.");
    $("setup").replaceChildren(document.createTextNode(messages.join(" ")));
    if (messages.length) {
      const retry = element("button", "button outline small", "Verificar novamente");
      retry.addEventListener("click", refreshTools);
      $("setup").append(" ", retry);
    }
    $("setup").hidden = !messages.length;
  } catch (error) {
    $("setup").hidden = false;
    $("setup").textContent = error.message;
  }
}

$("import-job").addEventListener("click", () => {
  const field = $("url");
  let link;
  try { link = new URL(field.value.trim()); } catch { /* invalid URL */ }
  if (!link || !["https:", "http:"].includes(link.protocol) || link.username || link.password) {
    notify("Informe um link público ou cole a descrição da vaga.", "error");
    return;
  }
  run("Buscando o anúncio…", async current => {
    let result;
    try {
      result = await (await api("/api/vacancy", { url: link.href })).json();
    } catch (error) {
      if (!current()) return;
      $("job-source").textContent = error.message;
      $("manual").hidden = false;
      $("open-job").href = link.href;
      $("job").focus();
      notify();
      return;
    }
    if (!current()) return;
    $("manual").hidden = true;
    $("job").value = result.text;
    sourceChanged();
    state.profile = result.profile;
    $("job-source").textContent = "Origem: " + new URL(result.url).hostname +
      (result.truncated ? " · Texto abreviado, revise a extração." : " · Confira o texto extraído.");
    $("job-source").hidden = false;
    notify("Vaga importada. Confira o texto antes de comparar.");
  });
});

$("resume-file").addEventListener("change", () => {
  const file = $("resume-file").files[0];
  if (!file) return;
  const form = new FormData();
  form.append("file", file);
  run("Lendo o currículo…", async current => {
    const result = await (await api("/api/resume", form)).json();
    if (!current()) return;
    $("resume").value = result.text;
    sourceChanged();
    $("resume-source").textContent = file.name + (result.truncated ? " · Texto abreviado, revise a extração." : " · Texto importado.");
    notify("Currículo importado. Confira o texto antes de comparar.");
  });
});

$("paste-job").addEventListener("click", async () => {
  $("job").focus();
  const revision = state.revision;
  try {
    const text = (await navigator.clipboard.readText()).trim();
    if (revision !== state.revision || !text) return;
    if ($("job").value.trim() && !window.confirm("Substituir a descrição atual pelo texto copiado?")) return;
    $("job").value = text.slice(0, 14000);
    $("job").dispatchEvent(new Event("input"));
    if (text.length > 14000) notify("Texto abreviado. Revise os requisitos antes de comparar.");
  } catch {
    $("job-source").textContent = "Pressione Ctrl+V no campo abaixo para colar a descrição.";
  }
});

$("job").addEventListener("input", () => {
  if (!$("manual").hidden && $("job").value.trim()) {
    $("manual").hidden = true;
    $("job-source").textContent = "A comparação usará o texto abaixo.";
    state.profile = "general";
  }
  sourceChanged();
});
$("resume").addEventListener("input", sourceChanged);
$("url").addEventListener("input", () => {
  $("manual").hidden = true;
  $("open-job").removeAttribute("href");
  state.profile = "general";
  $("job-source").textContent = "Se o link não abrir, cole a descrição abaixo.";
  sourceChanged();
});

$("clear").addEventListener("click", () => {
  if (!window.confirm("Limpar os textos, a comparação e a adaptação desta sessão?")) return;
  $("source-form").reset();
  $("manual").hidden = true;
  $("open-job").removeAttribute("href");
  $("format").value = "ats";
  $("format").dispatchEvent(new Event("change"));
  $("filter").value = "all";
  $("job-source").textContent = "Se o link não abrir, cole a descrição abaixo.";
  $("resume-source").textContent = "DOCX ou PDF com texto selecionável.";
  state.profile = "general";
  sourceChanged();
  notify("Sessão limpa.");
  $("job").focus();
});

function normalized(text) {
  return text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase()
    .replace(/[^\p{L}\d+#]+/gu, " ").trim();
}

function termsFrom(text) {
  if (/^(?:boa )?comunicação (?:verbal|oral) e escrita/i.test(text)) return ["comunicação"];
  const phrase = text.replace(/^escolaridade (?:mínima)?\s*:\s*/i, "")
    .replace(/\s+será considerad[oa] um diferencial\.?$/i, "")
    .replace(/^(?:boa|ability to|current residence in|availability of at least|knowledge of|proficiency in|experiência (?:com|em)|conhecimentos? (?:básicos? )?(?:de|em)|residência (?:em|no)|domínio de|habilidade (?:em|para)|facilidade para)\s+/i, "")
    .replace(/^trabalhar em equipe/i, "trabalho em equipe");
  return phrase.split(/\s+(?:e|ou|and|or)\s+|[,;]\s+/i)
    .map(term => term.trim().replace(/[.:;]$/, ""))
    .filter(term => term.length >= 2 && term.length <= 65);
}

function isProfileSuggestion(item) {
  return item.personal && item.status === "uncertain";
}

function renderSummary() {
  const { role, company, notes, findings } = state.analysis;
  $("target-role").value = role;
  $("target-role").placeholder = "Informe o título da vaga, se souber";
  $("role-help").textContent = role ? "Confira o cargo antes de adaptar." :
    "O anúncio não informa o cargo. Se deixar em branco, o objetivo usará as atividades identificadas.";
  const duties = state.analysis.activities || [];
  $("duties").hidden = !duties.length;
  $("activity-list").replaceChildren(...duties.map(text => element("li", "", text)));
  $("role").textContent = role || "Comparação";
  $("company").textContent = company || "Requisitos da vaga";
  const profile = findings.filter(isProfileSuggestion);
  const base = findings.filter(item => !isProfileSuggestion(item));
  const count = base.filter(item => item.status === "matched").length;
  $("evidence-count").textContent = base.length ? count + " de " + base.length + " requisitos com evidência" : "Perfil solicitado pela vaga";
  $("evidence-bar").hidden = !base.length;
  $("evidence-bar").max = Math.max(1, base.length);
  const notice = $("profile-notice");
  notice.hidden = !profile.length;
  notice.replaceChildren();
  if (profile.length) {
    notice.append(element("strong", "", "Perfil pedido pela vaga"),
      element("p", "", profile.map(item => item.requirement).join(" · ")),
      element("p", "field-note", "Estas características não estão explícitas no currículo original. São sugestões para o rascunho e ficam fora da contagem acima."));
  }
  $("evidence-bar").value = count;
  $("warnings").textContent = (notes || []).join(" ");
  $("warnings").hidden = !notes?.length;
  const keywords = new Map();
  for (const item of base) {
    for (const term of termsFrom(item.job_quote)) keywords.set(normalized(term), term);
  }
  const cv = " " + normalized($("resume").value) + " ";
  const terms = $("terms");
  terms.replaceChildren();
  for (const present of [true, false]) {
    const labels = [...keywords].filter(([key]) => cv.includes(" " + key + " ") === present);
    if (!labels.length) continue;
    const row = element("div", "tags");
    row.append(element("strong", "", present ? "No currículo" : "Sem menção literal"));
    for (const [, term] of labels.slice(0, 12)) row.append(element("span", present ? "matched" : "uncertain", term));
    terms.append(row);
  }
  if (terms.childElementCount) terms.append(element("p", "field-note", "A lista compara a grafia. A IA avalia o sentido nos trechos abaixo."));
}

function renderFindings() {
  const items = (state.analysis?.findings || []).filter(item => !isProfileSuggestion(item));
  const metrics = $("metrics");
  const partial = items.some(item => item.status === "partial");
  metrics.classList.toggle("with-partial", partial);
  $("filter").querySelector('[value="partial"]').hidden = !partial;
  if (!partial && $("filter").value === "partial") $("filter").value = "all";
  metrics.replaceChildren();
  for (const [key, status] of Object.entries(statuses)) {
    if (!partial && key === "partial") continue;
    const total = items.filter(item => item.status === key);
    const metric = element("div", "metric");
    const required = total.filter(item => item.category === "required").length;
    const desired = total.filter(item => item.category === "desired").length;
    metric.append(element("strong", "", String(total.length)),
      element("span", "state " + key, status.icon + " " + status.label),
      element("p", "", required + (required === 1 ? " obrigatório" : " obrigatórios") + " · " +
        desired + (desired === 1 ? " desejável" : " desejáveis") +
        (total.length > required + desired ? " · " + (total.length - required - desired) + " sem tipo" : "")));
    metrics.append(metric);
  }

  const container = $("findings");
  container.replaceChildren();
  const filter = $("filter").value;
  for (const item of items.filter(row => filter === "all" || row.status === filter)) {
    const status = statuses[item.status];
    const card = element("article", "panel finding");
    const line = element("div", "top");
    const label = item.status === "conflict" && item.category === "desired" ? "Diferencial ausente" : status.label;
    line.append(element("h3", "", item.requirement), element("span", "state " + item.status, status.icon + " " + label));
    const quotes = element("div", "quotes");
    for (const [label, text] of [["Anúncio", item.job_quote], ["Currículo", item.resume_quote || "Evidência a confirmar"]]) {
      const quote = element("blockquote", "quote");
      quote.append(element("strong", "", label), text);
      quotes.append(quote);
    }
    card.append(line, element("p", "kind", categories[item.category]), quotes, element("p", "", item.explanation));
    container.append(card);
  }
  if (!container.childElementCount) container.append(element("p", "field-note", "Nenhum requisito nesta categoria."));
}

$("filter").addEventListener("change", renderFindings);
$("source-form").addEventListener("submit", event => {
  event.preventDefault();
  if (state.analysis) return step("comparison", true);
  run("", async current => {
    const data = sourceData();
    $("stage").textContent = "Identificando o cargo e os requisitos…";
    $("progress").hidden = false;
    $("progress").scrollIntoView({ block: "nearest" });
    const stop = timer($("elapsed"));
    let result;
    try {
      const info = await (await api("/api/prepare", data)).json();
      if (!current()) return;
      $("progress-detail").textContent = [info.role, info.company, info.count + " trechos da vaga"].filter(Boolean).join(" · ");
      $("stage").textContent = "Comparando evidências com a IA local…";
      result = await (await api("/api/analyze", data)).json();
    } finally {
      stop();
      $("progress").hidden = true;
    }
    if (!current()) return;
    state.analysis = result;
    $("filter").value = "all";
    renderSummary();
    renderFindings();
    $("comparison").hidden = false;
    step("comparison", true);
  });
});

function renderSection(heading = "", lines = []) {
  const card = element("div", "editor-section");
  const label = element("input");
  label.value = heading;
  label.maxLength = 80;
  label.placeholder = "Título da seção";
  label.setAttribute("aria-label", "Título da seção");
  const remove = element("button", "button outline small", "Remover");
  remove.type = "button";
  const row = element("div", "section-line");
  row.append(label, remove);
  const input = element("textarea");
  input.value = lines.join("\n");
  input.placeholder = "Uma informação por linha";
  input.setAttribute("aria-label", "Conteúdo da seção");
  card.append(row, input);
  $("editor").append(card);
  remove.addEventListener("click", () => {
    card.remove();
    resetPreview();
  });
  card.addEventListener("input", resetPreview);
  return input;
}

function applyProfile() {
  const profile = state.profiles[state.profile] || state.profiles.general;
  $("profile-name").textContent = profile?.name || "ATS geral";
  const formatLines = $("job").value.split("\n").filter(line => /curr[ií]culo|arquivo|anex[eo]|envie|formato/i.test(line));
  const formats = [...new Set(formatLines.flatMap(line => line.match(/\b(?:PDF|DOCX)\b/gi) || []).map(format => format.toUpperCase()))];
  const instruction = formats.length ? " O anúncio menciona " + formats.join(" ou ") + "." : "";
  $("profile-description").textContent = (profile?.format || "Siga o formato solicitado no anúncio.") + instruction;
  $("profile-source").hidden = !profile?.source;
  if (profile?.source) $("profile-source").href = profile.source;
}

function questionCard(item) {
  const details = element("details", "question-card");
  const summary = element("summary", "", item.label);
  const body = element("div", "question-content");
  body.append(element("strong", "", item.question), element("p", "", item.tip));
  if (item.excerpt) {
    const hint = element("blockquote", "quote");
    hint.append(element("strong", "", "Pista do currículo para você avaliar"), item.excerpt);
    body.append(hint);
  }
  const label = element("label", "", "Texto para " + item.section);
  const fact = element("textarea");
  fact.rows = item.value ? 2 : 3;
  fact.maxLength = 450;
  fact.value = item.value;
  fact.placeholder = "Descreva um fato que você pode confirmar.";
  label.append(fact);
  const actions = element("div", "downloads");
  const add = element("button", "button primary small", "Confirmar e incluir");
  const skip = element("button", "button outline small", "Pular");
  add.type = skip.type = "button";
  const note = element("p", "field-note");
  note.setAttribute("role", "status");
  actions.append(add, skip);
  body.append(label, actions, note);
  details.append(summary, body);
  skip.addEventListener("click", () => {
    details.open = false;
    summary.textContent = "Pulado · " + item.label;
  });
  add.addEventListener("click", () => {
    const value = fact.value.trim().replace(/\s+/g, " ");
    if (!value) {
      note.textContent = "Escreva o que deseja incluir ou escolha Pular.";
      return fact.focus();
    }
    const section = Array.from($("editor").children).find(node =>
      node.querySelector("input").value.trim().toLowerCase() === item.section.toLowerCase());
    if (!section && $("editor").childElementCount >= 18) {
      note.textContent = "Use até 18 seções. Edite uma das seções existentes.";
      return;
    }
    const area = section ? section.querySelector("textarea") : renderSection(item.section);
    const previous = area.value;
    const key = normalized(value);
    if (!key || (" " + normalized(previous) + " ").includes(" " + key + " ")) {
      if (!section) area.closest(".editor-section").remove();
      note.textContent = "Esse texto já aparece na seção. Confira antes de incluir outra versão.";
      return;
    }
    if (previous.trim().split("\n").length >= 65) {
      note.textContent = "Esta seção atingiu o limite de linhas.";
      return;
    }
    const skill = ["Habilidades", "Skills"].includes(item.section);
    const summaryLine = ["Resumo", "Summary"].includes(item.section);
    if ((skill || summaryLine) && !section) {
      const first = Array.from($("editor").children).find(node =>
        !(summaryLine ? ["objetivo", "objective"] : ["objetivo", "objective", "summary", "resumo"])
          .includes(node.querySelector("input").value.toLowerCase()));
      if (first) $("editor").insertBefore(area.closest(".editor-section"), first);
    }
    area.value = (skill ? [value, previous.trim()] : [previous.trim(), value]).filter(Boolean).join("\n");
    resetPreview();
    summary.textContent = "✓ " + item.label + " · " + item.section;
    const undo = element("button", "button outline small", "Desfazer inclusão");
    undo.type = "button";
    const accepted = element("div", "accepted");
    accepted.append(element("p", "", value), undo);
    body.hidden = true;
    details.append(accepted);
    undo.addEventListener("click", () => {
      if (area.isConnected) {
        const lines = area.value.split("\n");
        const index = lines.indexOf(value);
        if (index < 0) {
          accepted.querySelector("p").textContent = "O texto foi modificado. Revise a seção no editor.";
          return;
        }
        lines.splice(index, 1);
        area.value = lines.join("\n");
        if (!area.value && !section) area.closest(".editor-section").remove();
      }
      summary.textContent = item.label;
      accepted.remove();
      body.hidden = false;
      note.textContent = "Inclusão desfeita.";
      resetPreview();
    });
  });
  return details;
}

function renderQuestions(draft) {
  const target = $("questions");
  const {pending} = draft.coaching;
  const suggestions = draft.profile_suggestions;
  target.replaceChildren();
  target.hidden = !pending.length && !suggestions.length;
  $("review-tips").hidden = target.hidden;
  $("review-tips").textContent = pending.length ? "Dicas e perguntas" : "Perfil da vaga";
  if (suggestions.length) {
    target.append(element("h3", "", "Perfil da vaga"),
      element("p", "profile-note", suggestions.join(" · ")),
      element("p", "field-note", "O rascunho já inclui essas sugestões no resumo ou nas habilidades. Mantenha apenas o que descreve você."));
  }
  if (pending.length) {
    target.append(element("h4", "", "Informações a conferir"),
      element("p", "field-note", "Responda se desejar completar o currículo com fatos que possa confirmar. A comparação considera o original."));
    for (const item of pending) target.append(questionCard(item));
  }
}

function renderDraft(draft) {
  $("target-role").readOnly = true;
  $("role-help").textContent = "Para ajustar o objetivo, edite o texto no currículo abaixo.";
  $("candidate").value = draft.name;
  $("contact").value = draft.contact;
  $("editor").replaceChildren();
  applyProfile();
  renderQuestions(draft);
  const areas = draft.sections.map(item => renderSection(item.heading, item.lines));
  const labels = {
    objective: "Objetivo alinhado ao cargo e às atividades",
    summary: "Resumo direcionado à vaga",
    skills: "Habilidades selecionadas para esta vaga",
    projects: "Projetos selecionados para esta vaga",
    courses: "Cursos selecionados para esta vaga",
  };
  const panel = $("changes");
  panel.hidden = !draft.changes?.length;
  panel.replaceChildren(element("h3", "", "Ajustes para esta vaga"));
  for (const change of draft.changes || []) {
    const area = areas[change.section];
    const current = area.value;
    const omitted = !current && change.original.length;
    if (omitted) area.closest(".editor-section").hidden = true;
    const row = element("div", "change");
    const button = element("button", "button outline small", omitted ? "Restaurar" : "Desfazer");
    button.type = "button";
    const title = element("span", "", omitted ? draft.sections[change.section].heading + " · Fora desta versão" : labels[change.kind]);
    button.addEventListener("click", () => {
      if (!area.isConnected || area.value !== current) {
        notify("Você já modificou esta seção. Confira o texto original antes de editar.", "error", true);
        return;
      }
      if (change.original.length) {
        area.value = change.original.join("\n");
        area.closest(".editor-section").hidden = false;
      }
      else area.closest(".editor-section").remove();
      resetPreview();
      row.remove();
      if (!panel.querySelector(".change")) panel.hidden = true;
    });
    row.append(title, button);
    if (change.original.length) {
      const before = element("details");
      before.append(element("summary", "", "Ver original"), element("p", "", change.original.join("\n")));
      row.append(before);
    }
    panel.append(row);
    area.closest(".editor-section").querySelector("button").addEventListener("click", () => {
      row.remove();
      if (!panel.querySelector(".change")) panel.hidden = true;
    });
  }
  return areas;
}

function showSuggestions(data, areas) {
  const target = $("suggestions");
  target.replaceChildren(element("h3", "", "Sugestões da IA"));
  for (const change of data.suggestions) {
    const card = element("article", "suggestion");
    const apply = element("button", "button outline small", "Aplicar");
    const ignore = element("button", "button outline small", "Dispensar");
    const actions = element("div", "downloads");
    actions.append(apply, ignore);
    card.append(element("p", "", "Original: " + change.source),
      element("strong", "", change.replacement), element("p", "", "Confira se a nova frase mantém o sentido e os fatos do original."), actions);
    apply.addEventListener("click", () => {
      const area = areas[change.section];
      const lines = area.value.split("\n");
      if (!area.isConnected || lines[change.index] !== change.source) {
        notify("Esse trecho foi editado. Revise a sugestão e aplique o texto manualmente.", "error", true);
        return;
      }
      lines[change.index] = change.replacement;
      area.value = lines.join("\n");
      card.remove();
      resetPreview();
    });
    ignore.addEventListener("click", () => card.remove());
    target.append(card);
  }
  if (!data.suggestions.length) target.append(element("p", "field-note", "Não há outras reformulações sugeridas. Confira o rascunho abaixo."));
}

async function suggest(data, areas, current) {
  const elapsed = element("span");
  const target = $("suggestions");
  target.replaceChildren("Já pode editar. A IA prepara uma sugestão… ", elapsed);
  const stop = timer(elapsed);
  try {
    const result = await (await api("/api/adapt", data)).json();
    if (current()) showSuggestions(result, areas);
  } catch (error) {
    if (current()) target.textContent = error.message + " Você pode seguir com a edição manual.";
  } finally {
    stop();
  }
}

function openDraft() {
  if (!$("adaptation").hidden) return step("adaptation", true);
  return run("Organizando o currículo…", async current => {
    const data = { ...sourceData(), analysis: state.analysis, target_role: $("target-role").value.trim() };
    const draft = await (await api("/api/draft", data)).json();
    if (!current()) return;
    const areas = renderDraft(draft);
    $("adaptation").hidden = false;
    step("adaptation", true);
    void suggest(data, areas, current);
  });
}
$("adapt").addEventListener("click", openDraft);
$("next").addEventListener("click", openDraft);
$("review-tips").addEventListener("click", () => {
  $("questions").scrollIntoView({block: "start"});
  $("questions").focus({preventScroll: true});
});

$("add-section").addEventListener("click", () => {
  if ($("editor").childElementCount >= 18) return notify("Use até 18 seções no currículo.", "error", true);
  renderSection().focus();
});
$("candidate").addEventListener("input", resetPreview);
$("contact").addEventListener("input", resetPreview);

function draftData() {
  const name = $("candidate").value.trim();
  const sections = Array.from($("editor").children, card => ({
    heading: card.querySelector("input").value.trim(),
    lines: card.querySelector("textarea").value.split("\n").map(value => value.trim()).filter(Boolean),
  })).filter(section => section.lines.length);
  if (!name || !sections.length || sections.some(section => !section.heading)) {
    throw new Error("Preencha seu nome, os títulos das seções e pelo menos um texto do currículo.");
  }
  return { name, contact: $("contact").value.trim(), sections };
}

async function download(response, filename) {
  const url = URL.createObjectURL(await response.blob());
  const link = element("a");
  link.href = url;
  link.download = filename;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 15000);
}

for (const kind of ["docx", "pdf"]) {
  $("ats-" + kind).addEventListener("click", () => run("Gerando e conferindo o arquivo ATS…", async () => {
    await download(await api("/api/export/" + kind, { draft: draftData(), profile: state.profile }), "RequisitoCV-ATS." + kind);
    notify("Arquivo conferido e disponível para download.");
  }));
}

$("format").addEventListener("change", () => {
  const custom = $("format").value === "custom";
  $("ats-output").hidden = custom;
  $("custom-output").hidden = !custom;
  resetPreview();
});

$("template-file").addEventListener("change", () => {
  const file = $("template-file").files[0];
  resetTemplate(false);
  if (!file) return;
  const form = new FormData();
  form.append("file", file);
  run("Lendo os campos do modelo…", async current => {
    const result = await (await api("/api/template/inspect", form)).json();
    if (!current() || file !== $("template-file").files[0]) return;
    state.template = { ...result, file };
    $("photo-field").hidden = !result.photo;
    $("template-fields").textContent = "Campos detectados: " + result.fields.map(field => fieldNames[field]).join(", ") + ".";
  });
});

$("photo").addEventListener("change", resetPreview);

function templateForm() {
  if (!state.template) throw new Error("Selecione um modelo DOCX com campos reconhecidos.");
  const form = new FormData();
  form.append("file", state.template.file);
  form.append("draft", JSON.stringify(draftData()));
  const photo = $("photo").files[0];
  if (state.template.photo && !photo) throw new Error("Selecione a foto para o campo encontrado no modelo.");
  if (state.template.photo) form.append("photo", photo);
  return form;
}

$("template-docx").addEventListener("click", () => run("Preenchendo o modelo…", async () => {
  await download(await api("/api/template/docx", templateForm()), "RequisitoCV-Personalizado.docx");
  notify("O DOCX personalizado está disponível para download.");
}));

function preview(ats) {
  return run("Renderizando a prévia no LibreOffice local…", async current => {
    const draft = draftData();
    const response = ats ? await api("/api/export/pdf", { draft, profile: state.profile })
      : await api("/api/template/preview", templateForm());
    if (!current() || ats !== ($("format").value === "ats") || JSON.stringify(draft) !== JSON.stringify(draftData())) return;
    resetPreview();
    state.previewUrl = URL.createObjectURL(await response.blob());
    $("preview-note").hidden = response.headers.get("X-Template-Review") !== "needed";
    $("preview-note").textContent = "Revise o espaço do modelo. A prévia ganhou páginas ou contém trechos que não foram localizados.";
    $("preview-link").href = state.previewUrl;
    $("preview-frame").src = state.previewUrl;
    $("visual-preview").hidden = false;
    $("visual-preview").scrollIntoView({ block: "start" });
  });
}
$("template-preview").addEventListener("click", () => preview(false));
$("ats-preview").addEventListener("click", () => preview(true));

window.addEventListener("pagehide", resetPreview);
refreshTools();
