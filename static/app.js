"use strict";
const P = "/b/";
const $ = (s) => document.querySelector(s);
const view = $("#view");
const urlInput = $("#url");
const STATUSES = ["HIT", "MISS", "EXPIRED", "REVALIDATED", "STALE", "BYPASS", "TUNNEL", "ERROR"];
const METHODS = ["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE"];
const CLASSES = ["1xx", "2xx", "3xx", "4xx", "5xx", "échec"];

let lastId = 0;
let allReqs = [];
let selectedId = null;
let currentUrl = "";
const hidden = new Set();
const hiddenClasses = new Set();
let REF = { methods: [], statuses: [], classes: {} };
let codesSeen = {};

/* ------------------------------------------------------------------ utilitaires */
const fmtSize = (n) => n < 1024 ? n + " o" : n < 1048576 ? (n / 1024).toFixed(1) + " Ko" : (n / 1048576).toFixed(2) + " Mo";
const fmtTime = (ts) => new Date(ts * 1000).toLocaleTimeString("fr-FR");
const fmtSec = (s) => s < 0 ? "expiré" : s < 60 ? Math.round(s) + " s" : s < 3600 ? Math.round(s / 60) + " min" : (s / 3600).toFixed(1) + " h";
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const badge = (s) => `<span class="badge ${esc(s)}">${esc(s)}</span>`;
const api = (path, opts) => fetch("/__api/" + path, opts).then((r) => r.json());
const classOf = (code) => code >= 100 && code < 600 ? Math.floor(code / 100) + "xx" : "échec";
const clsKey = (c) => c === "échec" ? "err" : c;
const codeChip = (code) => typeof code === "string"
  ? `<span class="code c${clsKey(code)}">${esc(code)}</span>`
  : `<span class="code c${clsKey(classOf(code))}">${code || "—"}</span>`;
const methodChip = (m) => `<span class="meth m-${esc(m)}">${esc(m)}</span>`;
const statusInfo = (code) => REF.statuses.find((s) => s.code === code);
const methodInfo = (m) => REF.methods.find((x) => x.name === m);

/* ------------------------------------------------------------------ navigation */
function normalize(text) {
  text = text.trim();
  if (!text) return null;
  if (/^https?:\/\//i.test(text)) return text;
  if (text.startsWith("/")) return location.origin + text;                       // ex. /__test/auth
  if (/^(localhost|127\.0\.0\.1|\[::1\])(:\d+)?(\/|$)/i.test(text)) return "http://" + text; // serveur local : pas de HTTPS
  if (/^[^\s]+\.[^\s]{2,}/.test(text) && !text.includes(" ")) return "https://" + text;
  return "https://html.duckduckgo.com/html/?q=" + encodeURIComponent(text);
}

function go(url) {
  if (!url) return;
  view.removeAttribute("srcdoc");
  view.src = P + url;
  urlInput.value = url;
}

$("#urlForm").addEventListener("submit", (e) => { e.preventDefault(); go(normalize(urlInput.value)); urlInput.blur(); });
$("#btnBack").onclick = () => { try { view.contentWindow.history.back(); } catch (e) {} };
$("#btnFwd").onclick = () => { try { view.contentWindow.history.forward(); } catch (e) {} };
$("#btnReload").onclick = () => { try { view.contentWindow.location.reload(); } catch (e) { go(currentUrl); } };
$("#btnHard").onclick = async () => {
  if (!currentUrl) return;
  await api("cache/delete?url=" + encodeURIComponent(currentUrl), { method: "POST" });
  go(currentUrl);
};
$("#btnHome").onclick = showHome;
$("#btnPanel").onclick = () => document.body.classList.toggle("nopanel");

view.addEventListener("load", () => {
  try {
    const loc = view.contentWindow.location;
    if (loc.pathname.startsWith(P)) {
      currentUrl = decodeURI(loc.pathname.slice(P.length)) + loc.search + loc.hash;
      urlInput.value = currentUrl;
      document.title = (view.contentDocument.title || currentUrl) + " – Navigateur Cache";
    }
  } catch (e) { /* page hors proxy */ }
  updatePageBadge();
});

function updatePageBadge() {
  const b = $("#pageBadge");
  const hit = [...allReqs].reverse().find((r) => r.url === currentUrl);
  b.className = "badge " + (hit ? hit.cache : "");
  b.textContent = hit ? hit.cache : "-";
  b.title = hit ? "Statut cache du document principal" : "";
}

function showHome() {
  currentUrl = "";
  urlInput.value = "";
  view.removeAttribute("src");
  const link = (u, label) => `<li><a href="#" onclick="parent.postMessage({go:'${u}'},'*');return false">${label || u}</a></li>`;
  const act = (a, label) => `<li><a href="#" onclick="parent.postMessage({act:'${a}'},'*');return false">${label}</a></li>`;
  view.srcdoc = `<!DOCTYPE html><html><body style="font-family:Segoe UI,sans-serif;max-width:680px;margin:50px auto;color:#1f2328;line-height:1.5">
  <h1>Navigateur Cache</h1>
  <p>Navigateur personnalisé dont chaque requête passe par un <b>serveur proxy-cache HTTP</b> écrit en Python.
  Le panneau de droite montre en direct chaque requête : sa <b>méthode</b>, son <b>code de réponse</b> et son <b>statut de cache</b>.</p>
  <h3>1. Naviguer à travers le cache</h3>
  <p>Ouvrez une page puis rechargez-la : les requêtes passent de <b style="color:#cf222e">MISS</b> à <b style="color:#1a7f37">HIT</b>.</p>
  <ul>${link("http://example.com")}${link("https://fr.wikipedia.org/wiki/Cache_web")}${link("https://developer.mozilla.org/fr/docs/Web/HTTP/Status")}${link("https://news.ycombinator.com")}</ul>
  <h3>2. Toutes les méthodes et toutes les réponses HTTP</h3>
  <ul>
    ${act("client", "Ouvrir le <b>Client HTTP</b> : GET, HEAD, POST, PUT, PATCH, DELETE, OPTIONS, TRACE")}
    ${act("runall", "Lancer <b>tous les scénarios</b> de démonstration (2xx, 3xx, 4xx, 5xx, erreur réseau)")}
    ${act("ref", "Voir le <b>référentiel</b> des méthodes et des codes d'état")}
  </ul>
  <h3>3. Pages de test (servies localement)</h3>
  <ul>${link(location.origin + "/__test/")}${link(location.origin + "/__test/items")}${link(location.origin + "/__test/status/404")}${link(location.origin + "/__test/auth", location.origin + "/__test/auth (connexion : admin / admin123)")}${link(location.origin + "/__test/cache?max-age=10", location.origin + "/__test/cache?max-age=10 (rechargez : HIT puis REVALIDATED)")}</ul>
  </body></html>`;
}
addEventListener("message", (e) => {
  const d = e.data || {};
  if (d.go) go(d.go);
  if (d.act === "client") openTab("client");
  if (d.act === "ref") openTab("ref");
  if (d.act === "runall") { openTab("client"); runAll(); }
});

/* ------------------------------------------------------------------ journal des requêtes */
const chips = $("#chips");
chips.innerHTML = STATUSES.map((s) => `<span class="badge ${s}" data-s="${s}">${s}</span>`).join("");
chips.onclick = (e) => {
  const s = e.target.dataset.s;
  if (!s) return;
  hidden.has(s) ? hidden.delete(s) : hidden.add(s);
  e.target.classList.toggle("off");
  renderReqs(true);
};
const classChips = $("#classChips");
classChips.innerHTML = CLASSES.map((c) => `<span class="code c${clsKey(c)}" data-c="${c}">${c}</span>`).join("");
classChips.onclick = (e) => {
  const c = e.target.dataset.c;
  if (!c) return;
  hiddenClasses.has(c) ? hiddenClasses.delete(c) : hiddenClasses.add(c);
  e.target.classList.toggle("off");
  renderReqs(true);
};
$("#methodFilter").innerHTML += [...METHODS, "CONNECT"].map((m) => `<option>${m}</option>`).join("");
$("#methodFilter").onchange = () => renderReqs(true);
$("#filter").oninput = () => renderReqs(true);
$("#btnClearLog").onclick = async () => {
  await api("log/clear", { method: "POST" });
  allReqs = []; selectedId = null; $("#details").classList.add("hidden");
  renderReqs(true);
};

function reqRow(r, isNew) {
  return `<tr data-id="${r.id}" class="${r.id === selectedId ? "sel" : ""}${isNew ? " new" : ""}" title="${esc(r.method + " " + r.url + " → " + r.status + " " + (r.reason || ""))}">
    <td class="num">${r.id}</td><td>${fmtTime(r.ts)}</td><td>${methodChip(r.method)}</td>
    <td>${codeChip(r.status)}</td><td>${badge(r.cache)}</td>
    <td>${esc(r.url)}</td><td class="num">${fmtSize(r.size)}</td><td class="num">${r.ms} ms</td></tr>`;
}

function visible(r) {
  const f = $("#filter").value.toLowerCase();
  const m = $("#methodFilter").value;
  return !hidden.has(r.cache) && !hiddenClasses.has(classOf(r.status)) && (!m || r.method === m)
    && (!f || r.url.toLowerCase().includes(f));
}

function renderReqs(full, fresh = []) {
  const tbody = $("#reqTable tbody");
  if (full) {
    tbody.innerHTML = allReqs.filter(visible).reverse().map((r) => reqRow(r, false)).join("");
  } else if (fresh.length) {
    tbody.insertAdjacentHTML("afterbegin", fresh.filter(visible).reverse().map((r) => reqRow(r, true)).join(""));
    while (tbody.rows.length > 1500) tbody.deleteRow(-1);
  }
  $("#reqCount").textContent = allReqs.length;
}

$("#reqTable tbody").onclick = async (e) => {
  const tr = e.target.closest("tr");
  if (!tr) return;
  selectedId = +tr.dataset.id;
  document.querySelectorAll("#reqTable tr.sel").forEach((x) => x.classList.remove("sel"));
  tr.classList.add("sel");
  const r = allReqs.find((x) => x.id === selectedId);
  if (r) showDetails(r);
};

const MODES = { browse: "navigateur intégré", proxy: "proxy HTTP", tunnel: "tunnel HTTPS", client: "client HTTP" };

async function showDetails(r) {
  const d = $("#details");
  d.classList.remove("hidden");
  const entry = r.mode !== "tunnel" && (r.method === "GET" || r.method === "HEAD")
    ? await api("cache/entry?url=" + encodeURIComponent(r.url)) : null;
  const si = statusInfo(r.status), mi = methodInfo(r.method);
  let h = `<h4>Requête #${r.id} ${methodChip(r.method)} ${codeChip(r.status)} ${badge(r.cache)}</h4><div class="url">${esc(r.method)} ${esc(r.url)}</div>
  <table>
    <tr><td>Mode</td><td>${MODES[r.mode] || esc(r.mode)}</td></tr>
    <tr><td>Méthode</td><td><b>${esc(r.method)}</b>${mi ? " — " + esc(mi.desc) : ""}</td></tr>
    <tr><td>Code HTTP</td><td><b>${r.status || "aucun"} ${esc(r.reason || (si && si.phrase) || "")}</b>
      ${si ? " — " + esc(si.desc) : r.status ? "" : " — pas de réponse du serveur"}
      <br><span class="muted">${REF.classes[classOf(r.status)] || "Échec réseau"}</span></td></tr>
    <tr><td>Type</td><td>${esc(r.type)}</td></tr>
    <tr><td>Taille</td><td>${fmtSize(r.size)}</td></tr>
    <tr><td>Durée</td><td>${r.ms} ms</td></tr>
    ${r.error ? `<tr><td>Erreur</td><td>${esc(r.error)}</td></tr>` : ""}
  </table>`;
  if (entry) {
    h += `<h4>Entrée du cache ${badge(entry.fresh ? "HIT" : "EXPIRED").replace(/>(HIT|EXPIRED)</, entry.fresh ? ">fraîche<" : ">périmée<")}</h4>
    <table>
      <tr><td>Stockée à</td><td>${fmtTime(entry.stored_at)} (il y a ${fmtSec(entry.age)})</td></tr>
      <tr><td>Expire</td><td>${fmtTime(entry.expires_at)} (${entry.fresh ? "dans " + fmtSec(entry.ttl_left) : "expirée"})</td></tr>
      <tr><td>Hits / revalidations</td><td>${entry.hits} / ${entry.revalidations}</td></tr>
      <tr><td>ETag</td><td>${esc(entry.etag || "—")}</td></tr>
      <tr><td>Last-Modified</td><td>${esc(entry.last_modified || "—")}</td></tr>
    </table><h4>En-têtes de réponse stockés</h4><table>
      ${entry.headers.map(([k, v]) => `<tr><td>${esc(k)}</td><td>${esc(v)}</td></tr>`).join("")}
    </table>`;
  } else if (r.mode !== "tunnel") {
    h += `<p><i>${r.method === "GET" || r.method === "HEAD" ? "Cette URL n'est pas (ou plus) dans le cache." : `Les requêtes ${esc(r.method)} ne sont jamais mises en cache.`}</i></p>`;
  }
  d.innerHTML = h;
}

async function pollLog() {
  if ($("#pause").checked) return;
  try {
    const data = await api("log?since=" + lastId);
    if (data.entries.length) {
      if (data.last < lastId) { allReqs = []; }
      allReqs.push(...data.entries);
      if (allReqs.length > 3000) allReqs.splice(0, allReqs.length - 3000);
      lastId = data.last;
      renderReqs(false, data.entries);
      updatePageBadge();
    }
  } catch (e) { /* serveur arrêté */ }
}

/* ------------------------------------------------------------------ client HTTP */
const J = { "Content-Type": "application/json" };
// [libellé, méthode, url, en-têtes, corps]
const PRESETS = [
  ["POST /reset → 205 Reset Content", "POST", "/__test/reset"],
  ["GET liste → 200 OK", "GET", "/__test/items"],
  ["HEAD → 200 (en-têtes seulement)", "HEAD", "/__test/items"],
  ["POST création → 201 Created", "POST", "/__test/items", J, '{"nom": "Câble HDMI", "prix": 9}'],
  ["POST doublon → 409 Conflict", "POST", "/__test/items", J, '{"nom": "Clavier"}'],
  ["POST sans « nom » → 422 Unprocessable", "POST", "/__test/items", J, '{"prix": 3}'],
  ["POST JSON invalide → 400 Bad Request", "POST", "/__test/items", J, "{nom: oups"],
  ["POST mauvais type → 415 Unsupported Media Type", "POST", "/__test/items", { "Content-Type": "text/plain" }, "bonjour"],
  ["GET un item → 200 OK", "GET", "/__test/items/1"],
  ["GET item inexistant → 404 Not Found", "GET", "/__test/items/999"],
  ["GET id invalide → 400 Bad Request", "GET", "/__test/items/abc"],
  ["GET conditionnel (If-None-Match) → 304 Not Modified", "GET", "/__test/cache", { "If-None-Match": '"v1-cache-demo"' }],
  ["PUT remplacement → 200 OK", "PUT", "/__test/items/2", J, '{"nom": "Souris sans fil", "prix": 19}'],
  ["PUT nouvelle ressource → 201 Created", "PUT", "/__test/items/10", J, '{"nom": "Webcam", "prix": 45}'],
  ["PATCH modification partielle → 200 OK", "PATCH", "/__test/items/1", J, '{"prix": 30}'],
  ["PATCH If-Match faux → 412 Precondition Failed", "PATCH", "/__test/items/1", { ...J, "If-Match": '"faux"' }, '{"prix": 1}'],
  ["DELETE → 204 No Content", "DELETE", "/__test/items/3"],
  ["DELETE déjà supprimé → 404 Not Found", "DELETE", "/__test/items/3"],
  ["DELETE sur la collection → 405 Method Not Allowed", "DELETE", "/__test/items"],
  ["OPTIONS → 204 + en-tête Allow", "OPTIONS", "/__test/items"],
  ["TRACE → écho de la requête", "TRACE", "/__test/echo"],
  ["GET → 301 Moved Permanently", "GET", "/__test/status/301"],
  ["GET → 302 Found", "GET", "/__test/status/302"],
  ["POST → 307 Temporary Redirect", "POST", "/__test/status/307", J, "{}"],
  ["GET → 401 Unauthorized", "GET", "/__test/status/401"],
  ["Auth Basic sans identifiants → 401", "GET", "/__test/auth"],
  ["Auth Basic mauvais mot de passe → 401", "GET", "/__test/auth", { Authorization: "Basic " + btoa("admin:faux") }],
  ["Auth Basic admin / admin123 → 200 OK", "GET", "/__test/auth", { Authorization: "Basic " + btoa("admin:admin123") }],
  ["GET → 403 Forbidden", "GET", "/__test/status/403"],
  ["GET → 418 I'm a teapot", "GET", "/__test/status/418"],
  ["GET → 429 Too Many Requests", "GET", "/__test/status/429"],
  ["GET → 500 Internal Server Error", "GET", "/__test/status/500"],
  ["GET → 501 Not Implemented", "GET", "/__test/status/501"],
  ["GET → 502 Bad Gateway", "GET", "/__test/status/502"],
  ["GET → 503 Service Unavailable", "GET", "/__test/status/503"],
  ["GET → 504 Gateway Timeout", "GET", "/__test/status/504"],
  ["GET site externe → http://example.com", "GET", "http://example.com"],
  ["Échec réseau (hôte inexistant)", "GET", "http://hote-inexistant.invalid/"],
];

$("#cMethod").innerHTML = METHODS.map((m) => `<option>${m}</option>`).join("");
$("#cPreset").innerHTML += PRESETS.map((p, i) => `<option value="${i}">${esc(p[0])}</option>`).join("");
$("#cPreset").onchange = () => { const p = PRESETS[$("#cPreset").value]; if (p) loadRequest(...p.slice(1)); };
$("#cMethod").onchange = showMethodInfo;
$("#cSend").onclick = () => sendRequest();
$("#cUrl").addEventListener("keydown", (e) => { if (e.key === "Enter") sendRequest(); });
$("#cRunAll").onclick = runAll;

function loadRequest(method, url, headers = {}, body = "") {
  $("#cMethod").value = method;
  $("#cUrl").value = url;
  $("#cHeaders").value = Object.entries(headers).map(([k, v]) => `${k}: ${v}`).join("\n");
  $("#cBody").value = body;
  showMethodInfo();
}

function showMethodInfo() {
  const mi = methodInfo($("#cMethod").value);
  $("#cMethodInfo").innerHTML = mi ? `${methodChip(mi.name)} ${esc(mi.desc)}
    <span class="muted">· ${mi.safe ? "sûre" : "non sûre"} · ${mi.idempotent ? "idempotente" : "non idempotente"} · ${mi.body ? "avec corps" : "sans corps"}</span>` : "";
}

function parseHeaders(text) {
  const h = {};
  text.split("\n").forEach((line) => {
    const i = line.indexOf(":");
    if (i > 0) h[line.slice(0, i).trim()] = line.slice(i + 1).trim();
  });
  return h;
}

async function sendRequest() {
  const req = {
    method: $("#cMethod").value, url: $("#cUrl").value.trim(),
    headers: parseHeaders($("#cHeaders").value), body: $("#cBody").value,
    use_cache: $("#cCache").checked,
  };
  if (!req.url) return;
  $("#cResp").innerHTML = `<p class="muted">Envoi de ${esc(req.method)} ${esc(req.url)}…</p>`;
  const res = await api("send", { method: "POST", headers: J, body: JSON.stringify(req) });
  renderResponse(res);
  return res;
}

function prettyBody(res) {
  if (res.binary) return `[contenu binaire : ${fmtSize(res.size)}]`;
  if (!res.body) return "";
  try { return JSON.stringify(JSON.parse(res.body), null, 2); } catch (e) { return res.body; }
}

function renderResponse(res) {
  if (res.error) {
    $("#cResp").innerHTML = `<div class="statusline">${codeChip(0)} <b>Aucune réponse</b> · ${res.ms ?? "?"} ms ${badge("ERROR")}</div>
      <div class="info">La requête n'a pas pu aboutir (DNS, connexion refusée, délai dépassé…). Le navigateur afficherait une page d'erreur ; en mode proxy, le serveur renvoie <b>502 Bad Gateway</b>.</div>
      <pre>${esc(res.error)}</pre>`;
    return;
  }
  const si = statusInfo(res.status);
  const isHtml = (res.headers.find(([k]) => k.toLowerCase() === "content-type") || [, ""])[1].includes("html");
  const body = prettyBody(res);
  $("#cResp").innerHTML = `
    <div class="statusline">${methodChip(res.method)} ${codeChip(res.status)} <b>${esc(res.reason)}</b>
      · ${res.ms} ms · ${fmtSize(res.size)} ${badge(res.cache)}
      ${isHtml && res.method === "GET" ? `<button id="cOpen">Ouvrir dans le navigateur</button>` : ""}</div>
    <div class="info"><b>${REF.classes[classOf(res.status)] || ""}</b>${si ? " — " + esc(si.desc) : ""}</div>
    <div class="url">${esc(res.url)}</div>
    <details open><summary>En-têtes de réponse (${res.headers.length})</summary>
      <table>${res.headers.map(([k, v]) => `<tr><td>${esc(k)}</td><td>${esc(v)}</td></tr>`).join("")}</table></details>
    <details open><summary>Corps de la réponse ${body ? "" : "(vide)"}${res.truncated ? " — tronqué" : ""}</summary>
      ${body ? `<pre>${esc(body)}</pre>` : `<p class="muted">${res.method === "HEAD" ? "HEAD : le serveur n'envoie jamais de corps." : [204, 205, 304].includes(res.status) ? `Le code ${res.status} n'a jamais de corps.` : "Pas de contenu."}</p>`}</details>`;
  const open = $("#cOpen");
  if (open) open.onclick = () => go(res.url);
}

let running = false;
async function runAll() {
  if (running) return;
  running = true;
  $("#cRunAll").disabled = true;
  try {
    for (let i = 0; i < PRESETS.length; i++) {
      $("#cPreset").value = i;
      loadRequest(...PRESETS[i].slice(1));
      $("#cRunAll").textContent = `${i + 1}/${PRESETS.length}…`;
      await sendRequest();
      await new Promise((r) => setTimeout(r, 250));
    }
  } finally {
    running = false;
    $("#cRunAll").disabled = false;
    $("#cRunAll").innerHTML = "&#9654; Tout tester";
  }
}

/* ------------------------------------------------------------------ référentiel méthodes / codes */
const TRY = {
  GET: ["GET", "/__test/items"], HEAD: ["HEAD", "/__test/items"],
  POST: ["POST", "/__test/items", J, '{"nom": "Nouveau", "prix": 1}'],
  PUT: ["PUT", "/__test/items/2", J, '{"nom": "Souris", "prix": 15}'],
  PATCH: ["PATCH", "/__test/items/1", J, '{"prix": 27}'],
  DELETE: ["DELETE", "/__test/items/3"], OPTIONS: ["OPTIONS", "/__test/items"], TRACE: ["TRACE", "/__test/echo"],
};
const yes = (b) => b ? "✔" : "—";

function renderRef() {
  $("#methodTable tbody").innerHTML = REF.methods.map((m) => `<tr>
    <td>${methodChip(m.name)}</td><td class="wrap">${esc(m.desc)}</td>
    <td class="c">${yes(m.safe)}</td><td class="c">${yes(m.idempotent)}</td><td class="c">${yes(m.body)}</td>
    <td class="num" data-mseen="${m.name}">0</td>
    <td>${TRY[m.name] ? `<button data-try="${m.name}">Essayer</button>` : `<span class="muted" title="Visible quand un autre navigateur utilise ce serveur comme proxy pour du HTTPS">proxy</span>`}</td></tr>`).join("");
  renderStatusRef();
}

function renderStatusRef() {
  const f = $("#refFilter").value.toLowerCase();
  const onlySeen = $("#refSeen").checked;
  const groups = {};
  REF.statuses.forEach((s) => {
    if (f && !`${s.code} ${s.phrase} ${s.desc}`.toLowerCase().includes(f)) return;
    if (onlySeen && !codesSeen[s.code]) return;
    (groups[classOf(s.code)] = groups[classOf(s.code)] || []).push(s);
  });
  $("#statusRef").innerHTML = Object.entries(groups).map(([cls, list]) => `
    <h5>${codeChip(cls)} ${esc(REF.classes[cls])}</h5>
    <table class="reftable stable"><tbody>${list.map((s) => `<tr>
      <td style="width:46px">${codeChip(s.code)}</td><td style="width:170px"><b>${esc(s.phrase)}</b></td>
      <td class="wrap">${esc(s.desc)}</td>
      <td class="num" style="width:34px" data-seen="${s.code}" title="nombre de fois observé">${codesSeen[s.code] || 0}</td>
      <td style="width:58px">${s.code >= 200 ? `<button data-test="${s.code}">Tester</button>` : `<span class="muted" title="réponse intermédiaire, jamais finale">interm.</span>`}</td>
    </tr>`).join("")}</tbody></table>`).join("") || `<p class="muted">Aucun code.</p>`;
}

$("#refFilter").oninput = renderStatusRef;
$("#refSeen").onchange = renderStatusRef;
$("#tab-ref").onclick = async (e) => {
  const t = e.target.dataset;
  if (t.try) { loadRequest(...TRY[t.try]); openTab("client"); sendRequest(); }
  if (t.test) { loadRequest("GET", "/__test/status/" + t.test); openTab("client"); sendRequest(); }
};

function updateSeen(stats) {
  codesSeen = stats.codes || {};
  document.querySelectorAll("[data-seen]").forEach((el) => {
    const n = codesSeen[el.dataset.seen] || 0;
    el.textContent = n;
    el.classList.toggle("seen", n > 0);
  });
  document.querySelectorAll("[data-mseen]").forEach((el) => {
    const n = (stats.methods || {})[el.dataset.mseen] || 0;
    el.textContent = n;
    el.classList.toggle("seen", n > 0);
  });
}

/* ------------------------------------------------------------------ cache */
$("#cacheFilter").oninput = refreshCache;
$("#btnClearCache").onclick = async () => {
  if (!confirm("Vider entièrement le cache ?")) return;
  await api("cache/clear", { method: "POST" });
  refreshCache();
};
$("#cacheTable tbody").onclick = async (e) => {
  const del = e.target.closest(".del");
  if (del) {
    await api("cache/delete?url=" + encodeURIComponent(del.dataset.url), { method: "POST" });
    refreshCache();
  }
};

async function refreshCache() {
  try {
    const { entries } = await api("cache");
    const f = $("#cacheFilter").value.toLowerCase();
    $("#cacheCount").textContent = entries.length;
    $("#cacheTable tbody").innerHTML = entries.filter((e) => !f || e.url.toLowerCase().includes(f)).map((e) => `
      <tr title="${esc(e.url)}">
        <td><span class="badge ${e.fresh ? "fresh" : "stale"}">${e.fresh ? "frais" : "périmé"}</span></td>
        <td>${esc(e.url)}</td><td>${esc((e.type || "").replace(/^(application|text|image)\//, ""))}</td>
        <td class="num">${fmtSize(e.size)}</td><td class="num">${fmtSec(e.age)}</td>
        <td class="num">${e.fresh ? fmtSec(e.ttl_left) : "—"}</td><td class="num">${e.hits}</td>
        <td><button class="del" data-url="${esc(e.url)}" title="Supprimer du cache">✕</button></td>
      </tr>`).join("");
  } catch (e) {}
}

/* ------------------------------------------------------------------ stats */
let cfgLoaded = false;
async function refreshStats() {
  try {
    const s = await api("stats");
    updateSeen(s);
    const served = STATUSES.filter((k) => k !== "TUNNEL" && k !== "ERROR").reduce((a, k) => a + (s[k] || 0), 0);
    const fromCache = (s.HIT || 0) + (s.REVALIDATED || 0) + (s.STALE || 0);
    const ratio = served ? Math.round((fromCache / served) * 100) : 0;
    $("#cacheSize").textContent = `${fmtSize(s.cache_size)} / ${fmtSize(s.cache_max)}`;
    const card = (v, l) => `<div class="card"><div class="v">${v}</div><div class="l">${l}</div></div>`;
    const byClass = {};
    Object.entries(s.codes || {}).forEach(([c, n]) => { const k = classOf(+c); byClass[k] = (byClass[k] || 0) + n; });
    const methods = Object.entries(s.methods || {}).sort((a, b) => b[1] - a[1]);
    $("#statsBox").innerHTML = `
      <h4>Cache</h4>
      <div class="cards">
        ${card(ratio + " %", "taux de succès du cache")}
        ${card(fmtSize(s.bytes_cache), "servis depuis le cache")}
        ${card(fmtSize(s.bytes_network), "téléchargés du réseau")}
        ${card(s.cache_entries, "entrées en cache")}
        ${card(fmtSize(s.cache_size), "occupé sur " + fmtSize(s.cache_max))}
        ${card(s.evictions, "évictions (LRU)")}
      </div>
      <div class="bar">${STATUSES.map((k) => s[k] ? `<div class="${k}" style="flex:${s[k]}" title="${k} : ${s[k]}"></div>` : "").join("")}</div>
      <div>${STATUSES.map((k) => `${badge(k)} ${s[k] || 0}`).join(" &nbsp;")}</div>
      <h4>Réponses par classe</h4>
      <div class="bar">${CLASSES.map((k) => byClass[k] ? `<div class="c${clsKey(k)}" style="flex:${byClass[k]}" title="${k} : ${byClass[k]}"></div>` : "").join("")}</div>
      <div>${CLASSES.map((k) => `${codeChip(k)} ${byClass[k] || 0}`).join(" &nbsp;")}</div>
      <h4>Requêtes par méthode</h4>
      <div>${methods.length ? methods.map(([m, n]) => `${methodChip(m)} ${n}`).join(" &nbsp;") : '<span class="muted">aucune</span>'}</div>`;
    if (!cfgLoaded) {
      $("#cfgTtl").value = s.default_ttl;
      $("#cfgMax").value = Math.round(s.cache_max / 1048576);
      cfgLoaded = true;
    }
  } catch (e) {}
}
$("#btnSaveCfg").onclick = async () => {
  await api(`config?ttl=${+$("#cfgTtl").value}&max_mb=${+$("#cfgMax").value}`, { method: "POST" });
  refreshStats();
};

/* ------------------------------------------------------------------ à propos */
async function renderAbout() {
  let p = {};
  try { p = await api("projet"); } catch (e) {}
  const members = (p.membres || []).map((m) => `<li>${esc(m.nom)} ${esc(m.prenom)}</li>`).join("");
  $("#aboutBox").innerHTML = `
    <h3>${esc(p.titre || "Navigateur Cache")}</h3>
    ${p.error ? `<p class="danger">${esc(p.error)}</p>` : ""}
    <h4>Équipe</h4>
    <ul>${members || "<li class='muted'>à compléter dans projet.json</li>"}</ul>
    <p><b>Groupe de TD :</b> ${esc(p.groupe_td || "—")} ${p.module ? "· <b>Module :</b> " + esc(p.module) : ""}</p>
    <h4>Environnement technique</h4>
    <table class="reftable"><tbody>
      <tr><td>Langages</td><td class="wrap">Python 3 (serveur proxy-cache) · JavaScript ES2020, HTML5, CSS3 (interface)</td></tr>
      <tr><td>Bibliothèques</td><td class="wrap">Bibliothèque standard Python uniquement : <code>http.server</code> (ThreadingHTTPServer),
        <code>urllib.request</code> (requêtes amont), <code>socket</code>/<code>select</code> (tunnel CONNECT), <code>threading</code>,
        <code>gzip</code>/<code>zlib</code>, <code>json</code>, <code>re</code>, <code>hashlib</code> (ETag) · API Web natives : <code>fetch</code>, DOM, <code>postMessage</code></td></tr>
      <tr><td>Frameworks</td><td class="wrap">Aucun (pas de dépendance à installer) — tout est écrit « à la main »</td></tr>
      <tr><td>Outils</td><td class="wrap">VS Code, Git &amp; GitHub, Microsoft Edge / Google Chrome (mode application), curl pour les tests</td></tr>
    </tbody></table>
    <h4>Dépôt GitHub</h4>
    <p>${p.github ? `<a href="${esc(p.github)}" target="_blank">${esc(p.github)}</a>` : "—"}</p>
    <h4>Installation &amp; exécution</h4>
    <ol>
      <li>Installer <b>Python 3.8+</b> (cocher « Add Python to PATH » sous Windows).</li>
      <li><code>git clone ${esc(p.github || "<url du dépôt>")}</code> puis <code>cd</code> dans le dossier.</li>
      <li>Lancer <code>python server.py</code> (ou double-clic sur <code>lancer.bat</code>).</li>
      <li>La fenêtre s'ouvre seule ; sinon aller sur <code>${esc(location.origin)}/</code>.</li>
      <li>Options : <code>--port 8765 --ttl 120 --max-mb 100 --no-open</code></li>
    </ol>`;
}

/* ------------------------------------------------------------------ onglets & séparateur */
function openTab(name) {
  document.body.classList.remove("nopanel");
  document.querySelectorAll(".tabs button, .tab").forEach((x) => x.classList.remove("active"));
  document.querySelector(`.tabs button[data-tab="${name}"]`).classList.add("active");
  $("#tab-" + name).classList.add("active");
}
document.querySelectorAll(".tabs button").forEach((b) => b.onclick = () => openTab(b.dataset.tab));

$("#splitter").onmousedown = (e) => {
  e.preventDefault();
  document.body.classList.add("dragging");
  const move = (ev) => { $("#panel").style.width = Math.max(300, window.innerWidth - ev.clientX) + "px"; };
  const up = () => { document.body.classList.remove("dragging"); removeEventListener("mousemove", move); removeEventListener("mouseup", up); };
  addEventListener("mousemove", move);
  addEventListener("mouseup", up);
};

/* ------------------------------------------------------------------ démarrage */
(async () => {
  try { REF = await api("http-ref"); } catch (e) {}
  renderRef();
  loadRequest(...PRESETS[1].slice(1));
  renderAbout();
  showHome();
  setInterval(pollLog, 700);
  setInterval(refreshCache, 2000);
  setInterval(refreshStats, 1500);
  pollLog(); refreshCache(); refreshStats();
  // Ouverture directe d'un onglet : /#client, /#ref, /#cache, /#stats, /#about, /#runall
  const h = location.hash.slice(1);
  const pre = h.match(/^client(\d+)$/);   // ex. /#client3 : envoie le scénario n°3
  if (pre && PRESETS[+pre[1]]) { openTab("client"); $("#cPreset").value = pre[1]; loadRequest(...PRESETS[+pre[1]].slice(1)); sendRequest(); }
  else if (h === "runall") { openTab("client"); runAll(); }
  else if (h.startsWith("open=")) go(decodeURIComponent(h.slice(5)));   // ex. /#open=http://example.com
  else if (document.getElementById("tab-" + h)) openTab(h);
})();
