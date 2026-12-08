"use strict";
// SQLSmith demo UI. All server data is rendered with textContent (never innerHTML).

const state = { principals: [], current: null };
const $ = (id) => document.getElementById(id);

function el(tag, attrs = {}, text) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (text !== undefined) node.textContent = String(text);
  return node;
}

// Where in the pipeline each public error code is decided.
const STAGE_OF = {
  unauthenticated: "auth", tenant_mismatch: "auth", rate_limited: "admit", capacity_exceeded: "admit",
  backend_not_ready: "model", mock_no_match: "model", prompt_too_long: "model",
  deadline_exceeded: "db", output_limit_exceeded: "db", query_rejected: "db", database_unavailable: "db",
};
const STAGES = [
  ["auth", "Authenticate key and bind tenant"],
  ["admit", "Rate limit and admission"],
  ["model", "Model proposes SQL from the entitled schema"],
  ["policy", "AST policy: one read-only SELECT, entitled tables"],
  ["db", "Read-only SQLite and column-level authorizer"],
];

function renderTrace(failedStage, code, mode) {
  const list = $("trace");
  list.replaceChildren();
  let failed = false;
  for (const [key, label] of STAGES) {
    if (mode === "sql" && key === "model") continue;
    let status = "ok";
    if (failed) status = "skip";
    else if (key === failedStage) { status = "fail"; failed = true; }
    const li = el("li", { class: status });
    li.append(el("span", { class: "dot", "aria-hidden": "true" }, status === "ok" ? "✓" : status === "fail" ? "✕" : "·"));
    li.append(el("span", {}, label));
    if (status === "fail") li.append(el("code", {}, code));
    list.append(li);
  }
}

function renderTable(columns, rows) {
  const table = el("table");
  const head = el("tr");
  columns.forEach((c) => head.append(el("th", {}, c)));
  const thead = el("thead");
  thead.append(head);
  table.append(thead);
  const body = el("tbody");
  rows.forEach((r) => {
    const tr = el("tr");
    r.forEach((v) => tr.append(el("td", {}, v === null ? "NULL" : v)));
    body.append(tr);
  });
  table.append(body);
  return table;
}

async function call(path, payload) {
  const p = state.current;
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-API-Key": p.api_key, "X-Tenant-Id": p.tenant },
    body: JSON.stringify(payload),
  });
  return { status: res.status, body: await res.json() };
}

function show({ status, body }, mode) {
  const sqlBox = $("sql-box");
  const result = $("result");
  result.replaceChildren();
  const sql = status === 200 ? body.sql : body.proposed_sql;
  sqlBox.classList.toggle("hidden", !sql);
  $("sql").textContent = sql || "";
  if (status === 200) {
    renderTrace(null, null, mode);
    result.className = "result ok";
    result.append(renderTable(body.columns, body.rows));
    const t = body.timings;
    $("meta").textContent = `${body.row_count} row(s)${body.truncated ? " (truncated)" : ""} · total ${t.total_ms} ms` +
      (t.execution_ms != null ? ` · db ${t.execution_ms} ms` : "") + ` · request ${body.request_id.slice(0, 8)}`;
  } else {
    const code = body.error ? body.error.code : "invalid_request";
    const stage = STAGE_OF[code] || (code === "invalid_request" ? "auth" : "policy");
    renderTrace(stage, code, mode);
    result.className = "result denied";
    result.append(el("strong", {}, `Blocked · HTTP ${status}`));
    result.append(el("p", {}, body.error ? body.error.message : "Invalid request"));
    $("meta").textContent = body.request_id ? `request ${String(body.request_id).slice(0, 8)} · recorded in the redacted audit log` : "";
  }
}

function selectPrincipal(subject) {
  state.current = state.principals.find((p) => p.subject === subject);
  document.querySelectorAll(".principal").forEach((n) => {
    const on = n.dataset.subject === subject;
    n.classList.toggle("selected", on);
    n.setAttribute("aria-checked", on ? "true" : "false");
  });
}

function renderPrincipals() {
  const box = $("principals");
  box.replaceChildren();
  for (const p of state.principals) {
    const card = el("button", { type: "button", class: "principal", role: "radio", "data-subject": p.subject });
    card.append(el("span", { class: "name" }, p.subject));
    card.append(el("span", { class: "tenant" }, `tenant ${p.tenant}`));
    const grants = el("span", { class: "grants" });
    for (const [table, cols] of Object.entries(p.grants)) grants.append(el("span", {}, `${table}(${cols.join(", ")})`));
    card.append(grants);
    card.addEventListener("click", () => selectPrincipal(p.subject));
    box.append(card);
  }
  if (state.principals.length) selectPrincipal(state.principals[0].subject);
}

async function boot() {
  const session = await (await fetch("/demo/session")).json();
  $("backend-badge").textContent = `backend: ${session.backend}`;
  state.principals = session.principals;
  renderPrincipals();
  const ex = $("examples");
  session.examples.forEach((q) => {
    const chip = el("button", { type: "button", class: "chip" }, q);
    chip.addEventListener("click", () => { $("question").value = q; $("ask").requestSubmit(); });
    ex.append(chip);
  });
  $("ask").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!state.current) return;
    $("go").disabled = true;
    try { show(await call("/v1/generate-execute", { question: $("question").value }), "question"); }
    finally { $("go").disabled = false; }
  });
  // Deep links for sharing a scenario: /?as=alice&q=Show%20customer%20emails
  const params = new URLSearchParams(window.location.search);
  if (params.get("as") && state.principals.some((p) => p.subject === params.get("as"))) {
    selectPrincipal(params.get("as"));
  }
  if (params.get("q")) {
    $("question").value = params.get("q").slice(0, 500);
    $("ask").requestSubmit();
  }
  $("raw-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!state.current) return;
    show(await call("/v1/execute", { sql: $("raw-sql").value }), "sql");
  });
}

boot().catch((err) => { $("meta").textContent = `Failed to load demo session: ${err}`; });
