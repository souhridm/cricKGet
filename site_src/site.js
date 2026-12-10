// cricKGet site pages: theme toggle (all pages) and player/team search (home page).
(function () {
  const root = document.documentElement;
  const dark = () => root.dataset.theme ? root.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  const btn = document.getElementById("themeBtn");
  function paint() {
    if (btn) btn.textContent = dark() ? "Light" : "Dark";
  }
  if (btn) btn.onclick = () => {
    root.dataset.theme = dark() ? "light" : "dark";
    try { localStorage.setItem("crick-theme", root.dataset.theme); } catch (e) {}
    paint();
  };
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", paint);
  paint();
})();

(function () {
  const form = document.getElementById("searchForm");
  if (!form) return;
  const q = document.getElementById("q"), out = document.getElementById("results");
  let IDX = null, scope = "all", loading = null;
  const fmt = n => n.toLocaleString("en-GB");
  const norm = s => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9 ]/g, " ").replace(/\s+/g, " ").trim();
  const el = (tag, attrs = {}, text) => { const e = document.createElement(tag); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); if (text != null) e.textContent = text; return e; };

  function load() {
    if (!loading) loading = fetch("data/search.json").then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(d => {
      for (const p of d.players) p._k = norm(p.name + " " + p.id);
      for (const t of d.teams) t._k = norm([t.name, t.slug, ...t.names].join(" "));
      IDX = d; return d;
    });
    return loading;
  }
  q.addEventListener("focus", load, {once: true});

  function score(key, words, whole) {
    if (!words.every(w => key.includes(w))) return 0;
    let s = 1;
    if (key.startsWith(whole)) s += 3;
    for (const w of words) if ((" " + key).includes(" " + w)) s += 1;
    return s;
  }
  function search(text) {
    const whole = norm(text), words = whole.split(" ").filter(Boolean);
    if (!words.length) return [];
    const hits = [];
    if (scope !== "player") for (const t of IDX.teams) { const s = score(t._k, words, whole); if (s) hits.push({kind: "team", o: t, s: s + 2 + (t.slug === whole ? 5 : 0)}); }
    if (scope !== "team") for (const p of IDX.players) { const s = score(p._k, words, whole); if (s) hits.push({kind: "player", o: p, s: s + Math.min(2, p.m / 100)}); }
    return hits.sort((a, b) => b.s - a.s).slice(0, 12);
  }
  const teamName = slug => (IDX.teams.find(t => t.slug === slug) || {name: slug}).name;
  const range = (a, b) => a === b ? String(a) : `${a}-${b}`;

  let NAME_ID = null;   // player name -> id, names shared by two players left out
  function nameId() {
    if (NAME_ID) return NAME_ID;
    const m = new Map(), dup = new Set();
    for (const p of IDX.players) { if (m.has(p.name)) dup.add(p.name); else m.set(p.name, p.id); }
    for (const d of dup) m.delete(d);
    return NAME_ID = m;
  }
  function playerCard(p) {
    const c = el("article", {class: "card"});
    c.append(el("h2", {}, p.name));
    const bits = [p.country, p.dob ? "born " + p.dob.slice(0, 4) : null, `IPL ${range(p.y0, p.y1)}`].filter(Boolean);
    c.append(el("p", {class: "muted", style: "margin:0"}, bits.join(", ")));
    const f = el("div", {class: "facts"});
    for (const [v, k] of [[p.m, "matches"], [p.r, "runs"], [p.w, "wickets"], [p.ct, "catches"]]) { const d = el("div"); d.append(el("b", {}, fmt(v)), el("span", {}, k)); f.append(d); }
    c.append(f);
    c.append(el("h3", {}, "Teams"));
    const ch = el("div", {class: "chips"});
    for (const t of p.teams) ch.append(el("a", {class: "chip", href: `explore.html#${t.t}/p=${encodeURIComponent(p.id)}`, title: "Open this player in the team's network"}, `${teamName(t.t)} ${range(t.y0, t.y1)}, ${t.m} matches`));
    c.append(ch);
    if (p.mates.length) {
      c.append(el("h3", {style: "margin-top:22px"}, "Played most with"));
      const ul = el("ul", {class: "mates"});
      for (const [name, games] of p.mates) {
        const li = el("li"), id = nameId().get(name);
        li.append(id ? el("a", {class: "plink", href: `#p=${encodeURIComponent(id)}`, title: `Open ${name}'s player card`}, name) : el("span", {}, name), el("span", {class: "muted num"}, `${games} games`));
        ul.append(li);
      }
      c.append(ul);
    }
    const main = p.teams.slice().sort((a, b) => b.m - a.m)[0];
    const ctas = el("div", {class: "ctas"});
    ctas.append(el("a", {class: "btn primary", href: `explore.html#${main.t}/p=${encodeURIComponent(p.id)}`}, "Open in network"));
    c.append(ctas);
    return c;
  }
  function teamCard(t) {
    const c = el("article", {class: "card"});
    c.append(el("h2", {}, t.name));
    const other = t.names.filter(n => n !== t.name);
    c.append(el("p", {class: "muted", style: "margin:0"}, `${t.active ? "Current team" : "Former team"}, ${range(t.y0, t.y1)}` + (other.length ? `. Also played as ${other.join(", ")}.` : "")));
    const f = el("div", {class: "facts"});
    for (const [v, k] of [[t.m, "matches"], [t.n, "players"], [t.seasons, "seasons"], [t.wins, "wins"]]) { const d = el("div"); d.append(el("b", {}, fmt(v)), el("span", {}, k)); f.append(d); }
    c.append(f);
    c.append(el("h3", {}, "Most matches for the team"));
    const ul = el("ul", {class: "mates"});
    for (const [name, m] of t.top) { const li = el("li"); li.append(el("span", {}, name), el("span", {class: "muted num"}, `${m} matches`)); ul.append(li); }
    c.append(ul);
    const ctas = el("div", {class: "ctas"});
    ctas.append(el("a", {class: "btn primary", href: `explore.html#${t.slug}/tab=net`}, "Open network"),
      el("a", {class: "btn ghost", href: `explore.html#${t.slug}/tab=comp`}, "Squad completeness"),
      el("a", {class: "btn ghost", href: `explore.html#${t.slug}/tab=auc`}, "How squads were built"));
    c.append(ctas);
    return c;
  }

  // pick: index of the hit to open, or a player id (from a #p=<id> link) to open that player's card
  async function run(text, pick = 0) {
    out.hidden = false;
    out.replaceChildren(el("p", {class: "empty"}, "Loading the player list..."));
    try { await load(); } catch (e) { out.replaceChildren(el("p", {class: "empty"}, "The player list could not be loaded. Reload the page to try again.")); return; }
    const hits = search(text);
    if (typeof pick === "string") {
      const id = pick; pick = hits.findIndex(h => h.kind === "player" && h.o.id === id);
      if (pick < 0) { const p = IDX.players.find(p => p.id === id); if (p) hits.unshift({kind: "player", o: p, s: 99}); pick = 0; }
    }
    if (!text.trim()) { out.hidden = true; return; }
    if (!hits.length) {
      out.replaceChildren(el("p", {class: "empty"}, `No player or team matches "${text}". Try a surname, like Narine, or a team, like KKR.`));
      return;
    }
    const wrap = el("div", {class: "res"}), list = el("ul", {class: "res-list", "aria-label": "Matches"}), detail = el("div");
    hits.forEach((h, i) => {
      const li = el("li"), b = el("button", {type: "button"});
      b.append(el("div", {}, h.o.name), el("div", {class: "kind"}, h.kind === "team" ? `Team, ${range(h.o.y0, h.o.y1)}` : `Player, ${range(h.o.y0, h.o.y1)}, ${h.o.m} matches`));
      b.onclick = () => show(i);
      li.append(b); list.append(li);
    });
    function show(i) {
      list.querySelectorAll("button").forEach((b, j) => b.setAttribute("aria-current", String(i === j)));
      detail.replaceChildren(hits[i].kind === "team" ? teamCard(hits[i].o) : playerCard(hits[i].o));
    }
    wrap.append(list, detail); out.replaceChildren(wrap); show(pick);
    if (hits.length === 1) { list.hidden = true; wrap.style.gridTemplateColumns = "minmax(0, 1fr)"; }
  }
  form.addEventListener("submit", e => { e.preventDefault(); run(q.value); out.scrollIntoView({behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start"}); });
  async function openFromHash() {
    const m = location.hash.match(/^#p=(.+)$/);
    if (!m) return;
    const id = decodeURIComponent(m[1]);
    try { await load(); } catch (e) { return run(id); }
    const p = IDX.players.find(p => p.id === id);
    q.value = p ? p.name : id;
    await run(q.value, p ? id : 0);
    out.scrollIntoView({block: "start"});
  }
  addEventListener("hashchange", openFromHash);
  openFromHash();
  let t; q.addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => run(q.value), 180); });
  for (const b of document.querySelectorAll(".scope button")) b.onclick = () => {
    scope = b.dataset.scope;
    document.querySelectorAll(".scope button").forEach(x => x.setAttribute("aria-pressed", String(x === b)));
    if (q.value.trim()) run(q.value);
  };
})();
