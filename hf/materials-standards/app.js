const COPY = {
  en: {
    eyebrow: "Materials laboratory",
    name: "Standards desk",
    themeLight: "Light",
    themeDark: "Dark",
    themeLabel: "Appearance",
    langLabel: "Language",
    kicker: "ISO / DIN · metallography · hardness",
    title: "Ask the laboratory standards",
    lede: "Questions about ISO and DIN standards, metallographic preparation, hardness testing, and material properties. The answer is drawn from the textbook pages in this desk.",
    question: "Your question",
    placeholder: "What is the Vickers hardness test procedure?",
    library: "The whole library is searched.",
    libraryN: "All {n} textbooks are searched.",
    searched: "All {pdfs} textbooks were read, {passages} passages.",
    search: "Search",
    samples: "Sample questions",
    samplesLabel: "Sample questions",
    note: "Laboratory note",
    answer: "Answer",
    sourcesHead: "Sources",
    time: "Response time",
    used: "Sources used",
    length: "Answer length",
    foot: "Local FAISS index · LangChain · Groq. The textbook pages stay on this desk. This is a study aid, not a controlled copy of the standard.",
    page: "p.",
    kindThesis: "Thesis",
    kindPaper: "Paper",
    empty: "Please enter a question.",
    searching: "Searching the standards…",
    failed: "The search did not complete.",
    offline: "The desk could not be reached. Try the question again.",
    nokey: "The answering key is not set on this desk yet.",
    loading: "The knowledge base is still loading.",
    docTitle: "Standards desk",
  },
  de: {
    eyebrow: "Werkstofflabor",
    name: "Normenauskunft",
    themeLight: "Hell",
    themeDark: "Dunkel",
    themeLabel: "Darstellung",
    langLabel: "Sprache",
    kicker: "ISO / DIN · Metallographie · Härte",
    title: "Fragen an die Laboratoriumsnormen",
    lede: "Fragen zu ISO- und DIN-Normen, zur metallographischen Präparation, zur Härteprüfung und zu Werkstoffeigenschaften. Die Antwort kommt aus den Lehrbuchseiten auf diesem Pult.",
    question: "Ihre Frage",
    placeholder: "Wie läuft die Härteprüfung nach Vickers?",
    library: "Die gesamte Bibliothek wird durchsucht.",
    libraryN: "Alle {n} Lehrbücher werden durchsucht.",
    searched: "Alle {pdfs} Lehrbücher wurden gelesen, {passages} Stellen.",
    search: "Suchen",
    samples: "Beispielfragen",
    samplesLabel: "Beispielfragen",
    note: "Labornotiz",
    answer: "Antwort",
    sourcesHead: "Quellen",
    time: "Antwortzeit",
    used: "Verwendete Quellen",
    length: "Antwortlänge",
    foot: "Lokaler FAISS-Index · LangChain · Groq. Die Lehrbuchseiten bleiben auf diesem Pult. Dies ist eine Lernhilfe, keine kontrollierte Fassung der Norm.",
    page: "S.",
    kindThesis: "Arbeit",
    kindPaper: "Beitrag",
    empty: "Bitte eine Frage eingeben.",
    searching: "Die Normen werden durchsucht…",
    failed: "Die Suche wurde nicht abgeschlossen.",
    offline: "Das Pult ist nicht erreichbar. Bitte die Frage erneut stellen.",
    nokey: "Der Antwortschlüssel ist auf diesem Pult noch nicht gesetzt.",
    loading: "Die Wissensbasis wird noch geladen.",
    docTitle: "Normenauskunft",
  },
};

const SAMPLES = {
  en: [
    "What are differences between Brinell and Vickers hardness testing?",
    "How is grain size measured according to ISO 643?",
    "What are mechanical properties of EN-AC44300 aluminum alloy?",
    "What is austenitic grain size?",
    "Explain SEM imaging techniques",
  ],
  de: [
    "Worin unterscheiden sich die Härteprüfung nach Brinell und nach Vickers?",
    "Wie wird die Korngröße nach ISO 643 gemessen?",
    "Welche mechanischen Eigenschaften hat die Aluminiumlegierung EN-AC44300?",
    "Was ist die austenitische Korngröße?",
    "Erläutern Sie die bildgebenden Verfahren am REM.",
  ],
};

const API = "https://shyam-sunder-chiliveri-materials-intelligence.hf.space/rag";
// A sleeping Space takes a few minutes to boot; keep the loading state until then.
const WAKE_MS = 300000;

let LANG = localStorage.getItem("standards-lang") === "de" ? "de" : "en";
let statusKey = "";
let lastSources = [];
let libraryCount = 0;
let libraryPassages = 0;

const question = document.getElementById("question");
const form = document.getElementById("ask");
const search = document.getElementById("search");
const status = document.getElementById("status");
const result = document.getElementById("result");
const answer = document.getElementById("answer");
const sources = document.getElementById("sources");

function t(key) {
  return COPY[LANG][key];
}

function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  localStorage.setItem("standards-theme", theme);
  document.getElementById("theme-light").setAttribute("aria-pressed", theme !== "dark" ? "true" : "false");
  document.getElementById("theme-dark").setAttribute("aria-pressed", theme === "dark" ? "true" : "false");
}

function sampleIndex(value) {
  const en = SAMPLES.en.indexOf(value);
  if (en >= 0) return en;
  return SAMPLES.de.indexOf(value);
}

function renderSamples() {
  const kept = result.hidden ? sampleIndex(question.value) : -1;
  document.getElementById("samples").innerHTML = SAMPLES[LANG].map((text, index) => (
    `<button type="button" class="sample" data-index="${index}"><span class="sample-no">${String(index + 1).padStart(2, "0")}</span><span>${escapeText(text)}</span></button>`
  )).join("");
  if (kept >= 0) question.value = SAMPLES[LANG][kept];
}

function applyLang() {
  document.documentElement.lang = LANG;
  localStorage.setItem("standards-lang", LANG);
  document.title = t("docTitle");
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    el.textContent = t(el.dataset.i18n);
  });
  document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
    el.placeholder = t(el.dataset.i18nPlaceholder);
  });
  document.querySelectorAll("[data-i18n-aria]").forEach((el) => {
    el.setAttribute("aria-label", t(el.dataset.i18nAria));
  });
  document.querySelectorAll("[data-lang]").forEach((button) => {
    const on = button.dataset.lang === LANG;
    button.setAttribute("aria-pressed", on ? "true" : "false");
  });
  renderSamples();
  writeLibrary();
  if (statusKey) showStatus(statusKey);
  if (lastSources.length) renderSources(lastSources);
}

function writeLibrary() {
  const line = libraryCount ? t("libraryN").replace("{n}", String(libraryCount)) : t("library");
  document.getElementById("library").textContent = line;
  const searched = document.getElementById("searched");
  if (!libraryCount) {
    searched.textContent = "";
    return;
  }
  const passages = libraryPassages.toLocaleString(LANG === "de" ? "de-DE" : "en-GB");
  searched.textContent = t("searched").replace("{pdfs}", String(libraryCount)).replace("{passages}", passages);
}

function showStatus(key) {
  statusKey = key || "";
  status.hidden = !statusKey;
  status.textContent = statusKey ? t(statusKey) : "";
}

function escapeText(text) {
  return text.replace(/[&<>]/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[char]));
}

function formatText(raw) {
  return escapeText(raw)
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[\s(])\*([^*\n]+)\*/g, "$1<em>$2</em>");
}

function renderMath(expr, display) {
  const clean = String(expr || "").trim();
  if (!clean) return "";
  if (window.katex) {
    return katex.renderToString(clean, { displayMode: display, throwOnError: false, output: "html" });
  }
  return `<code class="formula-raw">${escapeText(clean)}</code>`;
}

function inline(raw) {
  const pattern = /\\\[([\s\S]+?)\\\]|\\\(([\s\S]+?)\\\)/g;
  let html = "";
  let last = 0;
  let match = pattern.exec(raw);
  while (match) {
    html += formatText(raw.slice(last, match.index));
    html += renderMath(match[1] != null ? match[1] : match[2], match[1] != null);
    last = match.index + match[0].length;
    match = pattern.exec(raw);
  }
  return html + formatText(raw.slice(last));
}

function isTableRow(line) {
  const trimmed = line.trim();
  return trimmed.startsWith("|") && trimmed.includes("|", 1);
}

function isHeading(line) {
  return /^#{1,3}\s+\S/.test(line.trim());
}

function isBoldTitle(line) {
  return /^\*\*[^*]+\*\*$/.test(line.trim());
}

function isRule(line) {
  return /^-{3,}$/.test(line.trim());
}

function isBullet(line) {
  return /^[-*]\s+\S/.test(line.trim());
}

function isNumbered(line) {
  return /^\d+\.\s+\S/.test(line.trim());
}

function isDisplayMath(line) {
  return /^\\\[/.test(line.trim());
}

function isBlockStart(line) {
  return isTableRow(line) || isHeading(line) || isBoldTitle(line) || isRule(line) || isBullet(line) || isNumbered(line) || isDisplayMath(line);
}

function splitRow(row) {
  return row.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((cell) => cell.trim());
}

function renderTable(rows) {
  const parsed = rows.map(splitRow);
  let header = null;
  let body = parsed;
  if (parsed.length > 1 && parsed[1].every((cell) => /^:?-{3,}:?$/.test(cell))) {
    header = parsed[0];
    body = parsed.slice(2);
  }
  const head = header
    ? `<thead><tr>${header.map((cell) => `<th>${inline(cell)}</th>`).join("")}</tr></thead>`
    : "";
  const bodyHtml = body.map((row) => `<tr>${row.map((cell) => `<td>${inline(cell)}</td>`).join("")}</tr>`).join("");
  return `<div class="compare"><table>${head}<tbody>${bodyHtml}</tbody></table></div>`;
}

function renderAnswer(text) {
  const lines = String(text || "").replace(/\r\n/g, "\n").split("\n");
  const html = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) {
      i += 1;
      continue;
    }
    if (isTableRow(line)) {
      const rows = [];
      while (i < lines.length && isTableRow(lines[i])) {
        rows.push(lines[i]);
        i += 1;
      }
      html.push(renderTable(rows));
      continue;
    }
    if (isDisplayMath(line)) {
      let chunk = line;
      while (!/\\\]/.test(chunk) && i + 1 < lines.length) {
        i += 1;
        chunk += `\n${lines[i]}`;
      }
      i += 1;
      const expr = chunk.replace(/\\\[/, "").replace(/\\\]/, "");
      html.push(`<div class="formula">${renderMath(expr, true)}</div>`);
      continue;
    }
    if (isHeading(line)) {
      html.push(`<h3>${inline(line.trim().replace(/^#{1,3}\s+/, ""))}</h3>`);
      i += 1;
      continue;
    }
    if (isBoldTitle(line)) {
      html.push(`<h3>${escapeText(line.trim().slice(2, -2))}</h3>`);
      i += 1;
      continue;
    }
    if (isRule(line)) {
      html.push("<hr>");
      i += 1;
      continue;
    }
    if (isBullet(line) || isNumbered(line)) {
      const ordered = isNumbered(line);
      const items = [];
      while (i < lines.length && (ordered ? isNumbered(lines[i]) : isBullet(lines[i]))) {
        items.push(lines[i].trim().replace(ordered ? /^\d+\.\s+/ : /^[-*]\s+/, ""));
        i += 1;
      }
      const tag = ordered ? "ol" : "ul";
      html.push(`<${tag}>${items.map((item) => `<li>${inline(item)}</li>`).join("")}</${tag}>`);
      continue;
    }
    const para = [];
    while (i < lines.length && lines[i].trim() && !isBlockStart(lines[i])) {
      para.push(lines[i].trim());
      i += 1;
    }
    html.push(`<p>${inline(para.join(" "))}</p>`);
  }
  return html.join("");
}

function classify(name) {
  const din = name.match(/DIN(?:[_\s.-]*EN)?(?:[_\s.-]*ISO)?[_\s.-]*(\d{3,5})/i);
  if (din) {
    const parts = ["DIN"];
    if (/EN/i.test(din[0])) parts.push("EN");
    if (/ISO/i.test(din[0])) parts.push("ISO");
    return { kind: "din", code: `${parts.join(" ")} ${din[1]}` };
  }
  const iso = name.match(/ISO[_\s.-]*(\d{3,5})/i);
  if (iso) return { kind: "iso", code: `ISO ${iso[1]}` };
  const readable = name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ").replace(/\s+/g, " ").trim();
  if (/thesis|master|abschluss/i.test(name)) return { kind: "thesis", code: readable };
  return { kind: "paper", code: readable };
}

function renderSources(items) {
  sources.innerHTML = items.map((item) => {
    const pageMatch = String(item).match(/\(Page (\d+)\)/);
    const file = String(item).replace(/\s*\(Page \d+\)/, "");
    const cite = classify(file);
    const kindLabel = { iso: "ISO", din: "DIN", thesis: t("kindThesis"), paper: t("kindPaper") }[cite.kind];
    const page = pageMatch ? `${t("page")} ${pageMatch[1]}` : "";
    return `<li class="cite"><span class="cite-kind ${cite.kind}">${escapeText(kindLabel)}</span><span class="cite-code">${escapeText(cite.code)}</span><span class="cite-page">${escapeText(page)}</span><span class="cite-file">${escapeText(file)}</span></li>`;
  }).join("");
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function deskHealth() {
  try {
    const response = await fetch(`${API}/health`, { cache: "no-store" });
    const data = await response.json();
    if (data.pdfs) libraryCount = data.pdfs;
    if (data.passages) libraryPassages = data.passages;
    writeLibrary();
    return data;
  } catch (error) {
    return null;
  }
}

async function waitForDesk() {
  const until = Date.now() + WAKE_MS;
  for (;;) {
    const data = await deskHealth();
    if ((data && data.index) || Date.now() > until) return data;
    showStatus("loading");
    await sleep(5000);
  }
}

async function postQuestion(text) {
  const until = Date.now() + WAKE_MS;
  for (;;) {
    try {
      const response = await fetch(`${API}/ask`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: text }),
      });
      if (response.status < 500 || Date.now() > until) return response;
    } catch (error) {
      if (Date.now() > until) throw error;
    }
    showStatus("loading");
    await waitForDesk();
    showStatus("searching");
  }
}

setTheme(localStorage.getItem("standards-theme") === "dark" ? "dark" : "light");
applyLang();

document.getElementById("theme-light").addEventListener("click", () => setTheme("light"));
document.getElementById("theme-dark").addEventListener("click", () => setTheme("dark"));
document.querySelectorAll("[data-lang]").forEach((button) => {
  button.addEventListener("click", () => {
    LANG = button.dataset.lang === "de" ? "de" : "en";
    applyLang();
  });
});

document.getElementById("samples").addEventListener("click", (event) => {
  const button = event.target.closest(".sample");
  if (!button) return;
  question.value = SAMPLES[LANG][Number(button.dataset.index)];
  question.focus();
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = question.value.trim();
  if (!text) {
    showStatus("empty");
    return;
  }
  search.disabled = true;
  result.hidden = true;
  showStatus("searching");
  try {
    const ready = await waitForDesk();
    if (!ready) {
      showStatus("offline");
      return;
    }
    showStatus("searching");
    const response = await postQuestion(text);
    const data = await response.json();
    if (!response.ok) {
      showStatus("failed");
      return;
    }
    showStatus("");
    document.getElementById("asked").textContent = text;
    answer.innerHTML = renderAnswer(data.answer || "");
    lastSources = data.sources || [];
    if (data.pdfs) libraryCount = data.pdfs;
    if (data.passages) libraryPassages = data.passages;
    writeLibrary();
    renderSources(lastSources);
    document.getElementById("seconds").textContent = `${data.seconds}s`;
    document.getElementById("count").textContent = String(lastSources.length);
    document.getElementById("words").textContent = String(data.words);
    result.hidden = false;
    result.scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (error) {
    showStatus("offline");
  } finally {
    search.disabled = false;
  }
});

waitForDesk().then((data) => {
  if (search.disabled) return;
  if (!data) showStatus("offline");
  else if (!data.key) showStatus("nokey");
  else if (!data.index) showStatus("loading");
  else if (statusKey === "loading") showStatus("");
});
