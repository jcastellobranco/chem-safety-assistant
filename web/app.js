// ChemSafe web page. Python (the tested chemsafe package) does all the safety work in the browser
// through Pyodide; this file loads it, then only renders what it returns and handles input.
"use strict";

const PYODIDE_VERSION = "314.0.8";
const PYODIDE_URL = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`;

const $ = (id) => document.getElementById(id);

function setState(state) {
  document.body.dataset.state = state;
  $("status").hidden = state !== "loading";
  $("error").hidden = state !== "error";
  $("chemical-input").disabled = state !== "ready";
}

function loadScript(src) {
  return new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = src;
    script.onload = resolve;
    script.onerror = () => { script.remove(); reject(new Error(`Could not load ${src}`)); };
    document.head.append(script);
  });
}

async function fetchText(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
  return response.text();
}

async function startPython() {
  // Pyodide hangs, rather than failing, when its .wasm download breaks. Download it first: a
  // failure then shows the error and Retry, and Pyodide reuses the cached copy (cached 1 year).
  const wasm = fetch(`${PYODIDE_URL}pyodide.asm.wasm`).then((response) => {
    if (!response.ok) throw new Error(`pyodide.asm.wasm: HTTP ${response.status}`);
    return response.arrayBuffer();
  });
  wasm.catch(() => {});  // handled by the await below; avoid an unhandled-rejection report
  if (!window.loadPyodide) await loadScript(`${PYODIDE_URL}pyodide.js`);
  await wasm;
  const pyodide = await window.loadPyodide({ indexURL: PYODIDE_URL });
  const files = JSON.parse(await fetchText("py/manifest.json"));
  pyodide.FS.mkdirTree("/home/pyodide/chemsafe");
  await Promise.all(files.map(async (name) => {
    pyodide.FS.writeFile(`/home/pyodide/chemsafe/${name}`, await fetchText(`py/chemsafe/${name}`));
  }));
  pyodide.runPython("import sys; sys.path.insert(0, '/home/pyodide')");
  const web = pyodide.pyimport("chemsafe.web");
  web.boot(await fetchText("data/records.json"));
  return {
    search: (query) => JSON.parse(web.search_json(query)),
    view: (cids) => JSON.parse(web.view_json(cids.join(","))),
    examples: () => JSON.parse(web.examples_json()),
  };
}

const LOAD_TIMEOUT_MS = 90_000;

// Pyodide can hang instead of rejecting when part of its download fails (the .wasm file, for
// example). Treat any uncaught error during loading, or a long timeout, as a failed load.
function loadFailure() {
  let cleanup = () => {};
  const promise = new Promise((_, reject) => {
    const fail = (event) => reject(event.reason || event.error || new Error(event.message || "Load failed"));
    const timer = setTimeout(() => reject(new Error("Timed out loading Python")), LOAD_TIMEOUT_MS);
    window.addEventListener("unhandledrejection", fail);
    window.addEventListener("error", fail);
    cleanup = () => {
      clearTimeout(timer);
      window.removeEventListener("unhandledrejection", fail);
      window.removeEventListener("error", fail);
    };
  });
  return { promise, cleanup };
}

async function boot() {
  setState("loading");
  const failure = loadFailure();
  try {
    window.chemsafe = await Promise.race([startPython(), failure.promise]);
  } catch (error) {
    console.error(error);
    setState("error");
    return;
  } finally {
    failure.cleanup();
  }
  setState("ready");
  document.dispatchEvent(new Event("chemsafe:ready"));
}

// ---- Rendering helpers: data always goes in through textContent, never as HTML. ----

/** @param {string} tag @param {Object} [attrs] @param {...(Node|string|null)} children */
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children) if (child !== null && child !== undefined) node.append(child);
  return node;
}

const GROUP_TITLES = { prevention: "Prevention", response: "If exposed", storage: "Storage", disposal: "Disposal" };
const VERDICT_ICONS = { separate: "⛔", caution: "⚠", no_ghs_conflict: "ⓘ" };

function sourceTitle(name) {
  if (name.startsWith("Regulation (EC) No 1272/2008")) return "EU harmonised classification (CLP Annex VI)";
  if (name.includes("ECHA")) return "ECHA notified classifications";
  return name;
}

function renderLabel(lab) {
  const signal = lab.signal
    ? el("span", { class: `signal ${lab.signal.toLowerCase()}`, text: lab.signal })
    : el("span", { class: "signal none", text: "No signal word" });
  const hazards = lab.unclassified
    ? el("p", { class: "unclassified", text: "Not classified as hazardous under GHS by this source" })
    : el("ul", { class: "hazards", "aria-label": "Hazard statements" }, ...lab.hazards.map((h) =>
        el("li", {}, h.code ? el("code", { text: h.code }) : null, h.code ? " " : null, h.text,
          h.share ? el("span", { class: "share", text: ` (${h.share} of notifiers)` }) : null)));
  const groups = Object.entries(lab.precautions).filter(([, items]) => items.length).map(([group, items]) =>
    el("details", {},
      el("summary", {}, GROUP_TITLES[group], el("span", { class: "count", text: String(items.length) })),
      ...items.map((p) => el("p", { class: "precaution" }, el("code", { text: p.code }), " ", p.text || ""))));
  const retrieved = lab.source.retrieved_at.slice(0, 10);
  return el("article", { class: "label", "aria-label": lab.name },
    el("h2", { text: lab.name }),
    el("p", { class: "ids", text: [`CID ${lab.cid}`, lab.cas && `CAS ${lab.cas}`, lab.synonym].filter(Boolean).join(" · ") }),
    lab.pictograms.length
      ? el("div", { class: "pictos" }, ...lab.pictograms.map((p) =>
          el("img", { src: `pictograms/${p.file}.svg`, alt: p.name, title: p.name, width: 64, height: 64 })))
      : null,
    signal,
    hazards,
    lab.note ? el("p", { class: "note", text: lab.note }) : null,
    groups.length ? el("div", { class: "precautions", "aria-label": "Precautionary statements" }, ...groups) : null,
    el("p", { class: "source" }, `Source: ${sourceTitle(lab.source.name)}`,
      lab.source.entry ? ` (“${lab.source.entry}”)` : "", ` · retrieved ${retrieved} · `,
      el("a", { href: lab.source.pubchem_url, target: "_blank", rel: "noopener", text: "PubChem record" })));
}

function renderVerdict(storage) {
  return el("section", { class: `verdict ${storage.verdict}`, role: "region", "aria-label": "Storage verdict",
                         "data-verdict": storage.verdict },
    el("h2", {}, el("span", { class: "icon", "aria-hidden": "true", text: VERDICT_ICONS[storage.verdict] }),
      storage.heading),
    ...storage.reasons.map((reason) => el("p", { text: reason })),
    el("p", { class: "disclaimer-line", text: storage.disclaimer }));
}

// ---- Picker and page state ----

const state = { picked: [], options: [], active: -1 };

function renderResults(view) {
  const results = $("results");
  results.replaceChildren();
  if (!view.labels.length) {
    results.append(el("p", { class: "empty", text: "Pick a chemical to see its GHS label. Pick two to check if they can be stored together." }));
    return;
  }
  results.append(el("div", { class: "labels" }, ...view.labels.map(renderLabel)));
  if (view.storage) results.append(renderVerdict(view.storage));
}

function renderChips(labels) {
  $("chips").replaceChildren(...labels.map((lab) =>
    el("li", { class: "chip" }, lab.name,
      el("button", { type: "button", "aria-label": `Remove ${lab.name}`, text: "×",
                     onclick: () => { removeCid(lab.cid); $("chemical-input").focus(); } }))));
}

function showFailure(error) {
  console.error(error);
  $("results").replaceChildren(el("p", { class: "error",
    text: "Something went wrong showing this result. Reload the page to try again." }));
  $("announce").textContent = "";
}

function announce(view) {
  const names = view.labels.map((lab) => lab.name).join(" and ");
  $("announce").textContent = !names ? "" : view.storage
    ? `Showing ${names}. ${view.storage.heading}.` : `Showing ${names}.`;
}

function show(cids) {
  let view;
  try {
    view = window.chemsafe.view(cids);
  } catch (error) {
    showFailure(error);
    return;
  }
  announce(view);
  state.picked = view.labels.map((lab) => lab.cid);
  renderChips(view.labels);
  renderResults(view);
  const url = new URL(window.location.href);
  if (state.picked.length) url.searchParams.set("c", state.picked.join(","));
  else url.searchParams.delete("c");
  window.history.replaceState(null, "", url.toString().replace(/%2C/g, ","));
}

function removeCid(cid) { show(state.picked.filter((c) => c !== cid)); }

function closeOptions() {
  state.options = [];
  state.active = -1;
  $("chemical-options").hidden = true;
  $("chemical-options").replaceChildren();
  const input = $("chemical-input");
  input.setAttribute("aria-expanded", "false");
  input.removeAttribute("aria-activedescendant");
}

function setHint(...content) { $("picker-hint").replaceChildren(...content); }

function pick(cid) {
  closeOptions();
  setHint();
  $("chemical-input").value = "";
  show([...state.picked, cid]);
}

function highlight(index) {
  state.active = index;
  const items = $("chemical-options").children;
  for (let i = 0; i < items.length; i++) items[i].setAttribute("aria-selected", String(i === index));
  const input = $("chemical-input");
  if (index >= 0) { input.setAttribute("aria-activedescendant", items[index].id); items[index].scrollIntoView({ block: "nearest" }); }
  else input.removeAttribute("aria-activedescendant");
}

function onInput() {
  const query = $("chemical-input").value;
  closeOptions();
  setHint();
  if (!query.trim()) return;
  if (state.picked.length >= 2) { setHint("Remove one to compare another"); return; }
  try {
    state.options = window.chemsafe.search(query).filter((option) => !state.picked.includes(option.cid));
  } catch (error) {
    showFailure(error);
    return;
  }
  if (!state.options.length) {
    const link = `https://pubchem.ncbi.nlm.nih.gov/#query=${encodeURIComponent(query.trim())}`;
    setHint("Not in this demo's 30 chemicals. ",
      el("a", { href: link, target: "_blank", rel: "noopener", text: `Search PubChem for “${query.trim()}”` }));
    return;
  }
  const list = $("chemical-options");
  list.append(...state.options.map((option, i) =>
    el("li", { id: `option-${i}`, role: "option", "aria-selected": "false",
               onmousedown: (event) => { event.preventDefault(); pick(option.cid); } },
      option.name, option.match ? el("span", { class: "alias", text: ` (${option.match})` }) : null)));
  list.hidden = false;
  $("chemical-input").setAttribute("aria-expanded", "true");
}

function onKeyDown(event) {
  const input = $("chemical-input");
  const count = state.options.length;
  if (event.key === "ArrowDown" && count) { event.preventDefault(); highlight((state.active + 1) % count); }
  else if (event.key === "ArrowUp" && count) { event.preventDefault(); highlight((state.active - 1 + count) % count); }
  else if (event.key === "Enter" && count) { event.preventDefault(); pick(state.options[Math.max(state.active, 0)].cid); }
  else if (event.key === "Escape") { closeOptions(); }
  else if (event.key === "Backspace" && !input.value && state.picked.length) {
    removeCid(state.picked[state.picked.length - 1]);
  }
}

function renderExamples() {
  $("examples").replaceChildren(el("span", { class: "label-text", text: "Try:" }),
    ...window.chemsafe.examples().map((example) =>
      el("button", { type: "button", class: "example", text: example.title,
                     onclick: () => { closeOptions(); setHint(); show(example.cids); } })));
}

// ---- Published evaluation (plain JSON, independent of Python, so it shows while loading) ----

async function renderEvaluation() {
  const section = $("evaluation");
  let summary;
  try {
    summary = JSON.parse(await fetchText("data/results-summary.json"));
  } catch (error) {
    $("evaluation-meta").textContent = "The evaluation summary could not be loaded; see the repository README.";
    return;
  }
  const modes = summary.modes;
  const pct = (x) => `${Math.round(x * 100)}%`;
  const row = (label, value) => el("tr", {}, el("th", { scope: "row", text: label }),
    ...modes.map((mode) => el("td", { class: "num", text: value(mode) })));
  const table = el("table", {},
    el("thead", {}, el("tr", {}, el("th", { text: "" }),
      ...modes.map((mode) => el("th", { class: "num", scope: "col", text: mode.name === "deterministic" ? "Deterministic" : mode.name.replace("model: ", "Model: ") })))),
    el("tbody", {},
      row("Known dangerous pairs flagged", (m) => `${m.gold.flagged} / ${m.gold.dangerous}`),
      row("Harmless pairs wrongly flagged", (m) => `${m.gold.false_alarms} / ${m.gold.benign}`),
      row("Faithful to the source (generated questions)", (m) => pct(m.accuracy)),
      row("Invented hazard codes", (m) => String(m.invented))));
  section.replaceChildren(
    el("h2", { text: "Results" }),
    el("p", { text: "Storage pairs labelled from chemistry (CAMEO Chemicals and lab storage charts), independently of GHS codes:" }),
    table,
    el("p", { text: "What the screen misses, because GHS codes do not encode it:" }),
    el("ul", {}, ...summary.misses.map((miss) => el("li", { text: `${miss.pair[0]} + ${miss.pair[1]}: ${miss.why}` }))),
    el("p", { class: "meta", text: summary.meta }));
}

document.addEventListener("chemsafe:ready", () => {
  renderExamples();
  const fromUrl = (new URLSearchParams(window.location.search).get("c") || "").split(",").filter(Boolean);
  show(fromUrl);
});

document.addEventListener("DOMContentLoaded", () => {
  $("retry").addEventListener("click", boot);
  const input = $("chemical-input");
  input.addEventListener("input", onInput);
  input.addEventListener("keydown", onKeyDown);
  input.addEventListener("blur", () => setTimeout(closeOptions, 100));
  renderEvaluation();
  boot();
});
