"use strict";
/* Visualisation d'un échange HTTP (requête + réponse) pour les pages du serveur de test /__test/ */
(function () {
  const EX = JSON.parse(document.getElementById("exchange").textContent);
  const REF = EX.ref;
  const DEMO = EX.demo;
  const app = document.getElementById("app");

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const cls = (c) => c >= 100 && c < 600 ? Math.floor(c / 100) + "xx" : "err";
  const st = (c) => REF.statuses.find((s) => s.code === c);
  const mi = (m) => REF.methods.find((x) => x.name === m);
  const chipM = (m) => `<span class="meth m-${esc(m)}">${esc(m)}</span>`;
  const chipC = (c) => `<span class="code c${cls(c)}">${c || "—"}</span>`;
  const fmtSize = (n) => n < 1024 ? n + " o" : (n / 1024).toFixed(1) + " Ko";

  /* ---------------------------------------------------------------- mise en forme JSON */
  function highlight(text) {
    let pretty = text;
    try { pretty = JSON.stringify(JSON.parse(text), null, 2); } catch (e) { return esc(text); }
    return esc(pretty).replace(/(&quot;(?:[^&]|&(?!quot;))*?&quot;)(\s*:)?|\b(true|false|null)\b|(-?\d+(?:\.\d+)?)/g,
      (m, str, colon, kw, num) => str ? `<span class="${colon ? "k" : "s"}">${str}</span>${colon || ""}`
        : kw ? `<span class="b">${kw}</span>` : `<span class="n">${num}</span>`);
  }

  function headersTable(list, extra = {}) {
    if (!list.length) return `<p class="muted">Aucun en-tête.</p>`;
    return `<table class="hdrs">${list.map(([k, v]) => `<tr><th>${esc(k)}</th><td>${esc(v)}${extra[k.toLowerCase()] || ""}</td></tr>`).join("")}</table>`;
  }

  /* ---------------------------------------------------------------- rendu d'un échange */
  // ex = { request:{method,url,version,headers,body}, response:{status,reason,version,headers,body}, ms, note, auth_decoded }
  function renderExchange(ex, title) {
    const rq = ex.request, rs = ex.response;
    const s = st(rs.status), m = mi(rq.method);
    const c = cls(rs.status);
    const authNote = ex.auth_decoded ? { authorization: `<div class="decoded">base64 décodé → <b>${esc(ex.auth_decoded)}</b></div>` } : {};
    const respBody = rs.body
      ? `<pre class="code-block">${highlight(rs.body)}</pre>`
      : `<p class="muted">${rq.method === "HEAD" ? "HEAD : la réponse ne contient jamais de corps, seulement les en-têtes."
        : [204, 205, 304].includes(rs.status) ? `Le code ${rs.status} n'a jamais de corps de réponse.` : "Pas de corps."}</p>`;
    return `
    <section class="exchange">
      <div class="ex-head">
        <span class="ex-title">${esc(title)}</span>
        ${chipM(rq.method)} <span class="mono path">${esc(rq.url)}</span>
        <span class="arrow">→</span> ${chipC(rs.status)} <b>${esc(rs.reason)}</b>
        ${ex.ms != null ? `<span class="muted">· ${ex.ms} ms</span>` : ""}
      </div>
      <div class="explain e${c}">
        <b>${esc(REF.classes[c] || "Erreur")}</b>${s ? " — " + esc(s.desc) : ""}
        ${m ? `<br><span class="muted">${esc(m.name)} : ${esc(m.desc)}</span>` : ""}
        ${ex.note ? `<br><span class="muted">${ex.note}</span>` : ""}
      </div>
      <div class="cols">
        <div class="card req">
          <h3><span class="dir">➜</span> Requête <small>envoyée par le client</small></h3>
          <div class="line mono">${chipM(rq.method)} ${esc(rq.url)} <span class="muted">${esc(rq.version || "HTTP/1.1")}</span></div>
          <h4>En-têtes (${rq.headers.length})</h4>
          ${headersTable(rq.headers, authNote)}
          <h4>Corps</h4>
          ${rq.body ? `<pre class="code-block">${highlight(rq.body)}</pre>` : `<p class="muted">Aucun corps (${["GET", "HEAD", "DELETE", "OPTIONS"].includes(rq.method) ? rq.method + " n'en envoie généralement pas" : "vide"}).</p>`}
        </div>
        <div class="card res r${c}">
          <h3><span class="dir">⬅</span> Réponse <small>renvoyée par le serveur</small></h3>
          <div class="line mono"><span class="muted">${esc(rs.version || "HTTP/1.1")}</span> ${chipC(rs.status)} <b>${esc(rs.reason)}</b></div>
          <h4>En-têtes (${rs.headers.length})</h4>
          ${headersTable(rs.headers)}
          <h4>Corps ${rs.body ? `<small>${fmtSize(new Blob([rs.body]).size)}</small>` : ""}</h4>
          ${respBody}
        </div>
      </div>
    </section>`;
  }

  /* ---------------------------------------------------------------- connexion (Basic) */
  const proxied = location.pathname.match(/^\/b\/(https?:\/\/[^/]+)/);
  const LINK = proxied ? "/b/" + proxied[1] : "";   // reste dans le proxy du navigateur
  const path = location.pathname.replace(/^\/b\/https?:\/\/[^/]+/, "");
  const isAuthPage = /\/__test\/(auth|status\/401)/.test(path);

  function authBox(ok = EX.response.status === 200) {
    if (!isAuthPage) return "";
    if (ok) {
      return `<div class="auth ok" id="authBox"><div class="big">✔ Connecté en tant que <b>${esc(DEMO.user)}</b></div>
        Le navigateur a renvoyé la requête avec l'en-tête <code>Authorization: Basic …</code> ; le serveur a vérifié
        l'identifiant et le mot de passe et répond <b>200 OK</b>.
        <div class="muted">Pour vous déconnecter, fermez puis rouvrez la fenêtre (le navigateur mémorise les identifiants).</div></div>`;
    }
    return `<div class="auth ko" id="authBox"><div class="big">🔒 Authentification requise (401 Unauthorized)</div>
      <p>Compte de démonstration : utilisateur <code>${esc(DEMO.user)}</code> · mot de passe <code>${esc(DEMO.pass)}</code></p>
      <form id="loginForm" class="login">
        <label>Utilisateur <input id="lu" value="${esc(DEMO.user)}" autocomplete="off"></label>
        <label>Mot de passe <input id="lp" type="password" value="" placeholder="${esc(DEMO.pass)}"></label>
        <button class="primary">Se connecter</button>
        <button type="button" id="loginPopup">Utiliser la fenêtre du navigateur</button>
      </form>
      <p class="muted">Le message « connexion non sécurisée » du navigateur est normal : le serveur est local (<code>http://</code>,
      pas <code>https://</code>). L'authentification Basic encode les identifiants en base64 mais ne les chiffre pas.</p></div>`;
  }

  /* ---------------------------------------------------------------- formulaire d'envoi */
  const J = "Content-Type: application/json";
  const PRESETS = [
    ["GET liste des items → 200", "GET", "/__test/items"],
    ["HEAD → 200 sans corps", "HEAD", "/__test/items"],
    ["POST création → 201", "POST", "/__test/items", J, '{"nom": "Casque", "prix": 59}'],
    ["POST doublon → 409", "POST", "/__test/items", J, '{"nom": "Clavier"}'],
    ["POST sans « nom » → 422", "POST", "/__test/items", J, '{"prix": 3}'],
    ["POST JSON invalide → 400", "POST", "/__test/items", J, "{nom: oups"],
    ["POST mauvais Content-Type → 415", "POST", "/__test/items", "Content-Type: text/plain", "bonjour"],
    ["GET item 1 → 200", "GET", "/__test/items/1"],
    ["GET item 999 → 404", "GET", "/__test/items/999"],
    ["PUT remplacer item 2 → 200", "PUT", "/__test/items/2", J, '{"nom": "Souris sans fil", "prix": 19}'],
    ["PUT créer item 10 → 201", "PUT", "/__test/items/10", J, '{"nom": "Webcam", "prix": 45}'],
    ["PATCH item 1 → 200", "PATCH", "/__test/items/1", J, '{"prix": 30}'],
    ["PATCH avec If-Match faux → 412", "PATCH", "/__test/items/1", J + '\nIf-Match: "faux"', '{"prix": 1}'],
    ["DELETE item 3 → 204 (puis 404)", "DELETE", "/__test/items/3"],
    ["DELETE collection → 405", "DELETE", "/__test/items"],
    ["OPTIONS → 204 + Allow", "OPTIONS", "/__test/items"],
    ["GET conditionnel → 304", "GET", "/__test/cache", 'If-None-Match: "v1-cache-demo"'],
    ["Connexion admin/admin123 → 200", "GET", "/__test/auth", "Authorization: Basic " + btoa(DEMO.user + ":" + DEMO.pass)],
    ["Connexion mauvais mot de passe → 401", "GET", "/__test/auth", "Authorization: Basic " + btoa(DEMO.user + ":faux")],
    ["Redirection 302 (suivie)", "GET", "/__test/status/302"],
    ["403 Forbidden", "GET", "/__test/status/403"],
    ["418 I'm a teapot", "GET", "/__test/status/418"],
    ["429 Too Many Requests", "GET", "/__test/status/429"],
    ["500 Internal Server Error", "GET", "/__test/status/500"],
    ["503 Service Unavailable", "GET", "/__test/status/503"],
    ["POST reset des données → 205", "POST", "/__test/reset"],
  ];

  function sendForm() {
    return `<details class="sender" open><summary>Envoyer une requête HTTP depuis cette page</summary>
      <form id="sendForm">
        <div class="row">
          <select id="sm">${["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"].map((m) => `<option>${m}</option>`).join("")}</select>
          <input id="su" class="mono" value="/__test/items">
          <button class="primary">Envoyer</button>
        </div>
        <div class="row"><select id="sp"><option value="">— Scénarios prêts à l'emploi —</option>
          ${PRESETS.map((p, i) => `<option value="${i}">${esc(p[0])}</option>`).join("")}</select></div>
        <div class="row two">
          <label>En-têtes (un par ligne)<textarea id="sh" rows="3" class="mono"></textarea></label>
          <label>Corps<textarea id="sb" rows="3" class="mono"></textarea></label>
        </div>
      </form>
      <p class="muted">TRACE et CONNECT ne peuvent pas être envoyés par un script de page web : utilisez l'onglet « Client HTTP » du navigateur.</p>
    </details>`;
  }

  async function send(method, url, headerText, body) {
    const headers = {};
    headerText.split("\n").forEach((l) => { const i = l.indexOf(":"); if (i > 0) headers[l.slice(0, i).trim()] = l.slice(i + 1).trim(); });
    const opts = { method, headers, credentials: "omit", cache: "no-store" };
    if (body && !["GET", "HEAD"].includes(method)) opts.body = body;
    const t0 = performance.now();
    const ex = { request: { method, url, version: "HTTP/1.1", headers: Object.entries(headers), body: opts.body || "" } };
    const auth = headers.Authorization || headers.authorization;
    if (auth && /^basic /i.test(auth)) { try { ex.auth_decoded = atob(auth.slice(6).trim()); } catch (e) {} }
    try {
      const res = await fetch(url, opts);
      const text = method === "HEAD" ? "" : await res.text();
      ex.ms = Math.round(performance.now() - t0);
      ex.response = {
        status: res.status, reason: res.statusText || (st(res.status) || {}).phrase || "", version: "HTTP/1.1",
        headers: [...res.headers.entries()], body: text,
      };
      if (res.redirected) ex.note = `Le navigateur a suivi automatiquement une redirection (3xx) vers <code>${esc(res.url.replace(/^.*?\/b\/https?:\/\/[^/]+/, ""))}</code> : vous voyez la réponse finale.`;
    } catch (e) {
      ex.ms = Math.round(performance.now() - t0);
      ex.response = { status: 0, reason: "Échec réseau", version: "", headers: [], body: String(e) };
    }
    history.unshift(ex);
    renderHistory();
    document.getElementById("history").scrollIntoView({ behavior: "smooth", block: "start" });
    return ex;
  }

  /* ---------------------------------------------------------------- page */
  const NAV = [["Accueil", "/__test/"], ["Items", "/__test/items"], ["Item 1", "/__test/items/1"], ["404", "/__test/items/999"],
    ["Connexion", "/__test/auth"], ["Écho", "/__test/echo?x=1"], ["302", "/__test/status/302"], ["403", "/__test/status/403"],
    ["418", "/__test/status/418"], ["500", "/__test/status/500"], ["503", "/__test/status/503"], ["Cache", "/__test/cache?max-age=10"]];
  const history = [];

  function renderHistory() {
    document.getElementById("history").innerHTML = history.length
      ? `<h2>Requêtes envoyées depuis cette page (${history.length})</h2>` + history.map((ex, i) => renderExchange(ex, "#" + (history.length - i))).join("")
      : "";
  }

  app.innerHTML = `
    <header class="top">
      <div class="brand">Serveur de test HTTP <small>Navigateur Cache</small></div>
      <nav>${NAV.map(([l, u]) => `<a href="${LINK + u}" class="${path === u.split("?")[0] ? "on" : ""}">${l}</a>`).join("")}</nav>
    </header>
    <main class="wrap">
      ${authBox()}
      ${renderExchange(EX, "Chargement de la page")}
      ${sendForm()}
      <div id="history"></div>
    </main>`;

  /* ---------------------------------------------------------------- événements */
  const $ = (s) => document.querySelector(s);
  $("#sendForm").onsubmit = (e) => { e.preventDefault(); send($("#sm").value, $("#su").value.trim(), $("#sh").value, $("#sb").value); };
  $("#sp").onchange = () => {
    const p = PRESETS[$("#sp").value];
    if (!p) return;
    $("#sm").value = p[1]; $("#su").value = p[2]; $("#sh").value = p[3] || ""; $("#sb").value = p[4] || "";
  };
  const lf = $("#loginForm");
  if (lf) {
    lf.onsubmit = (e) => {
      e.preventDefault();
      const user = $("#lu").value, pass = $("#lp").value;
      send("GET", "/__test/auth", "Authorization: Basic " + btoa(unescape(encodeURIComponent(user + ":" + pass))), "")
        .then((ex) => {
          if (ex.response.status === 200) $("#authBox").outerHTML = authBox(true);
          else alert("401 Unauthorized : identifiant ou mot de passe incorrect.\nUtilisez " + DEMO.user + " / " + DEMO.pass);
        });
    };
    $("#loginPopup").onclick = () => location.reload();
  }
})();
