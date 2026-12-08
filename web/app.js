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
  if (!window.loadPyodide) await loadScript(`${PYODIDE_URL}pyodide.js`);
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

async function boot() {
  setState("loading");
  try {
    window.chemsafe = await startPython();
  } catch (error) {
    console.error(error);
    setState("error");
    return;
  }
  setState("ready");
  document.dispatchEvent(new Event("chemsafe:ready"));
}

document.addEventListener("DOMContentLoaded", () => {
  $("retry").addEventListener("click", boot);
  boot();
});
