import { examples } from "./examples.js";

const $ = id => document.getElementById(id);
const state = {
  analysis: null, profile: "general", profiles: {}, template: null,
  previewUrl: null, revision: 0, pending: false,
};
const statuses = {
  matched: { icon: "✓", label: "Comprovado" },
  conflict: { icon: "×", label: "Divergência" },
  uncertain: { icon: "?", label: "A confirmar" },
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
  for (const id of ["import-job", "analyze", "adapt", "ats-docx", "ats-pdf", "clear"]) $(id).disabled = active;
  $("template-preview").disabled = active || !state.template;
  $("template-docx").disabled = active || !state.template;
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
  $("comparison").hidden = true;
  $("adaptation").hidden = true;
  $("editor").replaceChildren();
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
  if (!field.value.trim() || !field.reportValidity()) {
    notify("Informe um link público ou cole a descrição da vaga.", "error");
    return;
  }
  run("Buscando o anúncio…", async current => {
    const result = await (await api("/api/vacancy", { url: field.value.trim() })).json();
    if (!current()) return;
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

$("example").addEventListener("change", () => {
  const sample = examples[$("example").value];
  if (!sample || state.pending) return;
  sourceChanged();
  state.profile = "general";
  $("job-source").textContent = "Se o link não abrir, cole a descrição abaixo.";
  $("url").value = "";
  $("job").value = sample.job;
  $("resume").value = sample.resume;
  $("resume-file").value = "";
  $("resume-source").textContent = "Currículo fictício do exemplo.";
  notify();
});

$("job").addEventListener("input", sourceChanged);
$("resume").addEventListener("input", sourceChanged);
$("url").addEventListener("input", () => {
  if (state.profile !== "general") {
    state.profile = "general";
    $("job-source").textContent = "Se o link não abrir, cole a descrição abaixo.";
    sourceChanged();
  }
});

$("clear").addEventListener("click", () => {
  if (!window.confirm("Limpar os textos, a comparação e a adaptação desta sessão?")) return;
  $("source-form").reset();
  $("example").value = "";
  $("format").value = "ats";
  $("filter").value = "all";
  $("job-source").textContent = "Se o link não abrir, cole a descrição abaixo.";
  $("resume-source").textContent = "DOCX ou PDF com texto selecionável.";
  state.profile = "general";
  sourceChanged();
  notify("Sessão limpa.");
  $("job").focus();
});

function renderFindings() {
  const items = state.analysis?.findings || [];
  const metrics = $("metrics");
  metrics.replaceChildren();
  for (const [key, status] of Object.entries(statuses)) {
    const total = items.filter(item => item.status === key);
    const metric = element("div", "metric");
    const required = total.filter(item => item.category === "required").length;
    const desired = total.filter(item => item.category === "desired").length;
    metric.append(element("strong", "", String(total.length)),
      element("span", "state " + key, status.icon + " " + status.label),
      element("p", "", required + (required === 1 ? " obrigatório" : " obrigatórios") + " · " +
        desired + (desired === 1 ? " desejável" : " desejáveis")));
    metrics.append(metric);
  }

  const container = $("findings");
  container.replaceChildren();
  const filter = $("filter").value;
  for (const item of items.filter(row => filter === "all" || row.status === filter)) {
    const status = statuses[item.status];
    const card = element("article", "panel finding");
    const line = element("div", "top");
    line.append(element("h3", "", item.requirement), element("span", "state " + item.status, status.icon + " " + status.label));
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
  sourceChanged();
  run("A IA local está comparando a vaga e o currículo…", async current => {
    const result = await (await api("/api/analyze", sourceData())).json();
    if (!current()) return;
    state.analysis = result;
    $("filter").value = "all";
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

function renderDraft(data) {
  $("candidate").value = data.draft.name;
  $("contact").value = data.draft.contact;
  $("editor").replaceChildren();
  const areas = data.draft.sections.map(item => renderSection(item.heading, item.lines));
  const target = $("suggestions");
  target.replaceChildren(element("h3", "", "Sugestões da IA"));
  for (const change of data.suggestions) {
    const card = element("article", "suggestion");
    const apply = element("button", "button outline small", "Aplicar");
    const ignore = element("button", "button outline small", "Dispensar");
    const actions = element("div", "downloads");
    actions.append(apply, ignore);
    card.append(element("p", "", "Original: " + change.source),
      element("strong", "", change.replacement), element("p", "", change.reason), actions);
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
  if (!data.suggestions.length) target.append(element("p", "field-note", "A IA deixou o texto original para sua revisão."));
  applyProfile();
}

$("adapt").addEventListener("click", () => run("Preparando sugestões de adaptação…", async current => {
  const result = await (await api("/api/adapt", { ...sourceData(), analysis: state.analysis })).json();
  if (!current()) return;
  renderDraft(result);
  $("adaptation").hidden = false;
  step("adaptation", true);
}));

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
  if (!custom) resetPreview();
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

$("template-preview").addEventListener("click", () => run("Renderizando a prévia no LibreOffice local…", async current => {
  const response = await api("/api/template/preview", templateForm());
  if (!current()) return;
  resetPreview();
  state.previewUrl = URL.createObjectURL(await response.blob());
  $("preview-note").hidden = response.headers.get("X-Template-Review") !== "needed";
  $("preview-note").textContent = "Revise o espaço do modelo. A prévia ganhou páginas ou contém trechos que não foram localizados.";
  $("preview-link").href = state.previewUrl;
  $("preview-frame").src = state.previewUrl;
  $("visual-preview").hidden = false;
  $("visual-preview").scrollIntoView({ block: "start" });
}));

window.addEventListener("pagehide", resetPreview);
refreshTools();
