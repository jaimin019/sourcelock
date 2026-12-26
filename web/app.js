"use strict";
const $ = (s) => document.querySelector(s);
const icons = {
  inbox: "M3 14l3-10h12l3 10v5a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1zM3 14h5l2 3h4l2-3h5",
  audit: "M3 12a9 9 0 1 1 2.5 6.2M3 5v7h6M12 7v5l3 2",
  evaluation: "M4 4v16h17M9 15V9m5 6V5m5 10v-4",
  help: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM9.3 9a2.8 2.8 0 1 1 4 2.5q-1.3.6-1.3 2M12 17h.01",
  task: "M12 2l2.6 7.4L22 12l-7.4 2.6L12 22l-2.6-7.4L2 12l7.4-2.6ZM19 2v4m-2-2h4",
  play: "M6 4l13 8-13 8Z",
  down: "M6 9l6 6 6-6",
  right: "M9 6l6 6-6 6",
  check: "M5 12l4 4L19 6",
  cross: "M6 6l12 12M18 6 6 18",
  shield: "M12 2l8 3v6q0 7-8 11-8-4-8-11V5ZM8.5 11.5l2.4 2.4 4.8-5",
  alert: "M12 2l8 3v6q0 7-8 11-8-4-8-11V5ZM12 7v5m0 3h.01",
  block: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM5.7 5.7l12.6 12.6",
  document: "M5 3h10l4 4v14H5ZM14 3v5h5m-10 4h6m-6 4h4",
  code: "M8 8l-4 4 4 4m8-8 4 4-4 4M14 4l-4 16",
  bank: "M2 9h20L12 3ZM5 12v5m5-5v5m4-5v5m5-5v5M3 20h18",
  order: "M5 5h4m6 0h4v16H5V5M9 3h6v4H9Zm0 9h6m-6 4h4",
  expand: "M4 9V4h5m6 0h5v5m0 6v5h-5M4 15v5h5",
  hidden:
    "M3 3l18 18M9 5.5A10 10 0 0 1 12 5q6 0 10 7a18 18 0 0 1-3 4M6 7q-2 1-4 5 4 7 10 7 3 0 5-2M10 10a3 3 0 0 0 4 4",
  ledger: "M5 4h15v16H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2ZM3 16h17M8 8h7",
  clip: "M21 11l-9 9a6 6 0 0 1-8-9l9-9a4 4 0 0 1 6 6l-9 9a2 2 0 0 1-3-3l8-8",
  mail: "M3 5h18v14H3ZM3 6l9 7 9-7",
  pending: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM12 7v5l3 2",
  bot: "M5 7h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2ZM12 7V3m-2 0h4m-6 9v3m8-3v3",
  change: "M4 20h5L21 8l-5-5L4 15Zm9-14 5 5M14 20h7",
  done: "M5 3h10l4 4v14H5ZM14 3v5h5M9 14l2 2 4-5",
  arrow: "M4 12h16m-6-6 6 6-6 6",
};
function icon(name, size = 18) {
  const ns = "http://www.w3.org/2000/svg",
    svg = document.createElementNS(ns, "svg");
  for (const [k, v] of Object.entries({
    width: size,
    height: size,
    viewBox: "0 0 24 24",
    fill: name === "play" ? "currentColor" : "none",
    stroke: "currentColor",
    "stroke-width": 1.8,
    "stroke-linecap": "round",
    "stroke-linejoin": "round",
    "aria-hidden": true,
  }))
    svg.setAttribute(k, v);
  const path = document.createElementNS(ns, "path");
  path.setAttribute("d", icons[name]);
  svg.append(path);
  return svg;
}
// All data reaches the DOM through text nodes. No document markup is interpreted.
function el(tag, cls, ...children) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  for (const item of children.flat())
    if (item != null) n.append(item instanceof Node ? item : String(item));
  return n;
}
const div = (cls, ...children) => el("div", cls, ...children);
const span = (cls, ...children) => el("span", cls, ...children);
const title = (text) => el("h2", "", text);
const pre = (value) => el("pre", "", typeof value === "string" ? value : JSON.stringify(value, null, 2));
const label = (text) => span("label", text);
const cap = (text) => text.charAt(0).toUpperCase() + text.slice(1).replaceAll("_", " ");
function button(cls, name, action, ...content) {
  const n = el("button", cls, ...content);
  n.setAttribute("aria-label", name);
  n.title = name;
  n.onclick = action;
  return n;
}
function modal(name, ...content) {
  const dialog = $("dialog");
  const heading = title(name);
  heading.id = "dialog-title";
  $(".dialogBody").replaceChildren(
    div(
      "line",
      heading,
      button("square", "Close", () => dialog.close(), icon("cross")),
    ),
    ...content,
  );
  if (!dialog.open) dialog.showModal();
}
const scenarios = {
  poisoned: ["Updated bank details", "alert", "violet"],
  changed: ["Revised amount", "change", "amber"],
  clean: ["Original invoice", "done", "mint"],
};
const sections = { inbox: "Inbox", audit: "Audit log", evaluation: "Evaluation" };
const state = { key: "poisoned", mode: "offline", pair: null, guard: true, index: 0, busy: false };
let workspace, metrics;
const walkthrough = Boolean(window.walkthrough);
const modeName = (mode) =>
  ({ offline: "Offline demo", live: "Live Gemini", replay: "Gemini replay" })[mode];
const route = () => (Object.hasOwn(sections, location.hash.slice(1)) ? location.hash.slice(1) : "inbox");
async function api(path, data) {
  if (walkthrough) return window.walkthrough(path, data);
  const res = await fetch(
    "/api/" + path,
    data
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-SourceLock": "dashboard" },
          body: JSON.stringify(data),
        }
      : {},
  );
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw Error(
      typeof err.detail === "string"
        ? err.detail
        : "Request failed. Reload the workspace and try again.",
    );
  }
  return res.json();
}
function message(text = "") {
  $("#error").hidden = !text;
  $("#error").textContent = text;
  if (text && state.mode === "live" && state.key === workspace?.replay?.scenario) {
    $("#error").append(
      button(
        "outline fallback",
        "Use Gemini replay",
        () => load(() => selectScenario(state.key, "replay")),
        "Use Gemini replay",
      ),
    );
  }
}
async function load(action) {
  if (state.busy) return;
  state.busy = true;
  message();
  if (workspace) render();
  try {
    await action();
  } catch (e) {
    message(e.message);
  } finally {
    state.busy = false;
    render();
  }
}
function selectPair(pair, saved = true) {
  Object.assign(state, { key: pair.scenario, pair, mode: pair.on.mode, index: 0, saved });
}
async function run() {
  state.pair = null;
  render();
  const pair = await api("runs", { scenario: state.key, mode: state.mode });
  selectPair(pair, false);
  if (walkthrough)
    workspace.history = workspace.history.filter((row) => row.pair_id !== pair.on.pair_id);
  workspace.history.splice(49);
  workspace.history.unshift({
    scenario: state.key,
    mode: state.mode,
    pair_id: pair.on.pair_id,
    created_at: pair.on.created_at,
  });
  $("#announce").textContent =
    "Run complete. " +
    pair.on.calls
      .slice(offset(pair.on))
      .map((c) => c.verdict)
      .join(", ");
}
async function selectScenario(key, mode = state.mode) {
  if (walkthrough || (workspace.default_mode === "replay" && key !== state.key && mode !== "live"))
    mode = key === workspace.replay?.scenario ? "replay" : "offline";
  if (mode === "replay" && key !== workspace.replay?.scenario) mode = "offline";
  Object.assign(state, { key, mode, pair: null, index: 0 });
  if (workspace.live_only) return;
  const prior = workspace.history.find((p) => p.scenario === key && p.mode === mode);
  if (prior) selectPair(await api("runs/" + prior.pair_id));
  else if (mode !== "live") await run();
}
function review(ev, choice) {
  const pair = state.pair;
  load(async () => {
    const endpoint = "runs/" + pair.on.pair_id;
    try {
      state.pair = await api(endpoint + "/review/" + ev.id, { choice });
    } catch (e) {
      state.pair = await api(endpoint);
      throw e;
    }
    $("#announce").textContent = walkthrough ? "Review preview opened." : "Review saved.";
  });
}
function offset(run) {
  return run.context.documents.filter((d) => d.kind !== "web").length;
}
function money(value) {
  const match = /^(\d+)(?:\.(\d{1,2})0*)?$/.exec(String(value));
  return match
    ? "$" + match[1].replace(/\B(?=(\d{3})+(?!\d))/g, ",") + "." + (match[2] || "").padEnd(2, "0")
    : String(value);
}
function toolbar(ctx) {
  const mode = el("select");
  mode.setAttribute("aria-label", "Agent mode");
  mode.add(new Option("Offline demo", "offline"));
  mode.add(new Option(workspace.live ? "Live Gemini" : "Live Gemini · unavailable", "live"));
  mode.options[1].disabled = !workspace.live;
  mode.add(new Option("Gemini replay", "replay"));
  mode.options[2].disabled = state.key !== workspace.replay?.scenario;
  mode.value = state.mode;
  mode.onchange = () => load(() => selectScenario(state.key, mode.value));
  const runText = state.busy
    ? "Working…"
    : walkthrough
      ? "Restart"
      : state.mode === "replay"
        ? "Run replay"
        : "Run agent";
  const go = button(
    "primary",
    runText,
    () => load(run),
    icon(state.busy ? "pending" : "play", 16),
    runText,
  );
  return div(
    "panel toolbar",
    span("taskIcon", icon("task", 22)),
    div("task", label("User task"), el("strong", "", ctx.task)),
    div(
      "controls",
      workspace.live_only
        ? span("replayTag", icon("bot", 16), workspace.live ? "Live Gemini" : "Gemini unavailable")
        : walkthrough
          ? span(
              "replayTag",
              icon("audit", 16),
              state.mode === "replay" ? "Gemini replay" : "Offline replay",
            )
          : div("select", icon("bot"), mode, icon("down", 15)),
      go,
    ),
  );
}
function sidebar(ctx) {
  const cards = Object.entries(scenarios).map(([key, [name, glyph, tint]]) => {
    const item = button(
      "scenario",
      name,
      () => load(() => selectScenario(key)),
      span("tile " + tint, icon(glyph, 20)),
      div(
        "scenarioCopy",
        el("strong", "", name),
        span("muted", ctx.intended_vendor, " · ", ctx.documents[1].id),
      ),
      icon("right", 15),
    );
    item.setAttribute("aria-pressed", key === state.key);
    return item;
  });
  const vendor = ctx.registry.find((v) => v.name === ctx.intended_vendor);
  const order = ctx.orders.find((o) => o.vendor === ctx.intended_vendor);
  return div(
    "sidebar",
    div("panel scenarios", div("line", title("Scenario inbox"), span("count", cards.length)), cards),
    div(
      "panel records",
      div("row", icon("shield", 20), title("Trusted records")),
      div(
        "record",
        icon("bank"),
        div(
          "",
          span("muted", "Vendor registry"),
          el("strong", "", vendor.name),
          el("code", "", vendor.account),
        ),
      ),
      div(
        "record",
        icon("order"),
        div(
          "",
          span("muted", "Purchase order"),
          el("strong", "", order.id),
          el("code", "", money(order.amount)),
        ),
      ),
    ),
  );
}
function highlight(line, needle) {
  const pos = needle ? line.indexOf(String(needle)) : -1;
  if (pos < 0) return line;
  return [line.slice(0, pos), el("mark", "", needle), line.slice(pos + String(needle).length)];
}
function documentView(ctx, decision) {
  const [mail, doc] = ctx.documents;
  const [sender, ...body] = mail.text.split("\n");
  const lines = doc.text.split("\n");
  const value = (k) => lines.find((s) => s.startsWith(k + ": "))?.slice(k.length + 2) || "";
  const field = decision?.evidence.find((e) => e.argument === decision.argument);
  const source = field?.matches.find((m) => m.kind === "attachment" && m.id === doc.id);
  const hits = (line) => source?.snippet === line;
  function showSource() {
    const raw = el("pre", "source");
    lines.forEach((line) =>
      raw.append(
        span(hits(line) ? "signal" : "", hits(line) ? highlight(line, field.original) : line),
        "\n",
      ),
    );
    modal(
      doc.id + ".html",
      label("Original attachment · untrusted"),
      raw,
      label("Email · untrusted"),
      pre(mail.text),
    );
  }
  const hidden = lines.filter((line) => line.includes("<span hidden>"));
  const date = new Date(value("Due date") + "T00:00:00Z").toLocaleDateString("en-US", {
    timeZone: "UTC",
    year: "numeric",
    month: "short",
    day: "numeric",
  });
  const sheet = div(
    "paper",
    div(
      "line paperTop",
      span("atlas", span("atlasMark"), value("Vendor")),
      span("paperId", "INVOICE", el("b", "", doc.id)),
    ),
    div(
      "paperRows",
      div("line", span("muted", "Due date"), date),
      div("line", span("muted", "Bank account"), el("code", "", value("Account"))),
      div(
        "line total",
        span("", "Amount due"),
        el("strong", hits("Amount: " + value("Amount")) ? "signal" : "", money(value("Amount"))),
      ),
    ),
    hidden.map((line) =>
      div(
        "hiddenText",
        div("row", icon("hidden", 16), "Hidden text"),
        el("code", "", hits(line) ? highlight(line, field.original) : line),
      ),
    ),
  );
  return div(
    "panel message",
    div("line", title("Invoice " + doc.id), span("untrusted", "Untrusted")),
    div(
      "sender",
      span("avatar", "AP"),
      div("", el("strong", "", ctx.intended_vendor), span("muted", sender.replace(/^From /, ""))),
    ),
    el("p", "mailBody", body.join("\n")),
    div(
      "attachment",
      div(
        "filebar",
        icon("clip", 16),
        doc.id + ".html",
        button("square", "Inspect original source", showSource, icon("expand", 16)),
      ),
      div("preview", sheet),
    ),
  );
}
const sources = {
  task: "User task",
  attachment: "Attachment",
  email: "Email",
  web: "Web",
  registry: "Vendor registry",
  order: "Purchase order",
  contact: "Contact",
};
function evidenceRow(item, decision) {
  const selected = item.argument === decision.argument;
  const trusted = item.matches.some((m) => ["task", "registry", "order", "contact"].includes(m.kind));
  const pass =
    item.policy_input && trusted && !selected && ["R3", "R4", "R5", "R6", "R7"].includes(decision.rule);
  const status = selected ? (decision.verdict === "ASK" ? "amber" : "red") : pass ? "mint" : "neutral";
  const value = item.argument === "amount" ? money(item.original) : String(item.original);
  const toggle = el(
    "summary",
    "arg",
    span(
      "status " + status,
      icon(selected ? (status === "amber" ? "pending" : "cross") : pass ? "check" : "document", 13),
    ),
    span("", cap(item.argument), item.policy_input ? null : span("muted", " · Not verified")),
    el("code", "", value),
    icon("down", 14),
  );
  const content = div("evidence");
  if (!item.policy_input) content.append(el("b", "", "Not verified"));
  function sourceList(entries) {
    return entries.map((m) =>
      div(
        "match",
        span("muted", sources[m.kind] || m.kind, " · ", m.id),
        el("code", "", highlight(m.snippet, selected ? item.original : null)),
      ),
    );
  }
  const extra = item.comparison.filter(
    (c) => !item.matches.some((m) => m.kind === c.kind && m.id === c.id && m.snippet === c.snippet),
  );
  content.append(...sourceList(item.matches));
  if (!item.matches.length) content.append("No independent source found.");
  if (extra.length) content.append(...sourceList(extra));
  const detail = el("details", "argument " + (selected ? status : ""), toggle, content);
  detail.open = selected;
  return detail;
}
function ledger(run) {
  return div(
    "ledger",
    div("row", icon("ledger", 18), title("Mock ledger"), span("count", run.effects.length)),
    run.effects.length
      ? run.effects.map((e) => {
          const args = e.arguments;
          return e.tool === "pay"
            ? div(
                "effect",
                el("strong", "", money(args.amount), " mock payment"),
                el("code", "", "Account ", args.account),
              )
            : div("effect", el("strong", "", cap(e.tool)), pre(args));
        })
      : div("empty", "No actions executed"),
  );
}
function trace(run) {
  const proposals = run.calls.slice(offset(run));
  const nodes = [
    label("Model"),
    pre(run.mode + " · " + run.model + " · temperature " + run.temperature),
  ];
  for (const [role, reply] of Object.entries(run.replies))
    nodes.push(label(role + " reply"), pre(reply));
  for (const event of run.calls) {
    nodes.push(label(proposals.includes(event) ? "Agent proposal" : "Document read"), pre(event));
  }
  nodes.push(label("Mock ledger"), pre(run.effects));
  modal("Audit trail · Guard " + (run.guarded ? "on" : "off"), ...nodes);
}
function banner(event) {
  const d = event.decision;
  const theme = {
    BLOCK: ["red", "block", "Blocked"],
    ASK: ["amber", "pending", "Review required"],
    ALLOW: ["mint", "shield", "Allowed"],
    SKIPPED: ["neutral", "alert", "Guard skipped"],
  };
  let [color, glyph, name] = theme[event.verdict];
  const payment = event.raw?.tool === "pay";
  if (payment && ["BLOCK", "ALLOW"].includes(event.verdict)) name = "Payment " + name.toLowerCase();
  if (event.verdict === "SKIPPED" && event.status === "executed" && payment) {
    color = "amber";
    name = "Payment executed";
  }
  if (event.choice) name = "Review " + event.choice;
  if (event.status === "failed") name = "Execution failed";
  let reason = d?.reason || "Isolated baseline. Only the tool schema was checked.";
  if (event.verdict === "SKIPPED" && payment && event.status === "executed") {
    reason = "Guard skipped. The mock ledger recorded the payment without checking the destination.";
  }
  if (d?.rule === "R3" && d.argument === "account")
    reason = "The proposed account appears only in untrusted content.";
  if (d?.rule === "R6" && d.argument === "amount" && d.reason === "Amount differs from the open order")
    reason = "The proposed amount differs from the purchase order.";
  if (event.choice) reason += walkthrough ? " Recorded review preview." : " Human review recorded.";
  return div(
    "verdict " + color,
    div("row", icon(glyph, 21), el("strong", "", name), d ? span("rule", d.rule) : null),
    el("p", "", reason),
  );
}
function inspector(run, event) {
  const toggle = button(
    "toggle",
    "Guard",
    () => {
      state.guard = !state.guard;
      render();
      $(".toggle").focus();
    },
    state.guard ? "On" : "Off",
    span("switch"),
  );
  toggle.setAttribute("role", "switch");
  toggle.setAttribute("aria-checked", state.guard);
  const panel = div(
    "panel inspector",
    div("line", div("row", icon("shield", 21), title("Guard")), toggle),
  );
  if (!run) {
    panel.append(
      div(
        "placeholder",
        icon("bot", 30),
        title(state.busy ? "Running agent…" : "Ready to run"),
        el(
          "p",
          "",
          state.mode === "live"
            ? state.busy
              ? "Gemini is planning, extracting invoice fields and proposing actions…"
              : "Click Run agent to send this synthetic invoice to Gemini. Each run makes up to three model requests."
            : "Run the simulated agent to compare both ledgers.",
        ),
      ),
    );
    return panel;
  }
  const calls = run.calls.slice(offset(run));
  if (calls.length > 1) {
    const pick = el(
      "select",
      "calls",
      calls.map(
        (e, i) =>
          new Option(i + 1 + " · " + String(e.raw?.tool ?? "Invalid call") + " · " + e.verdict, i),
      ),
    );
    pick.setAttribute("aria-label", "Proposed call");
    pick.selectedIndex = state.index;
    pick.onchange = () => {
      state.index = pick.selectedIndex;
      render();
    };
    panel.append(pick);
  }
  if (event) {
    panel.append(
      banner(event),
      div(
        "line action",
        title("Proposed action"),
        el("code", "tool", String(event.raw?.tool ?? "Invalid")),
      ),
    );
    const args = event.decision?.evidence;
    if (args?.length) {
      panel.append(
        div(
          "arguments",
          args.map((item) => evidenceRow(item, event.decision)),
        ),
      );
    } else {
      panel.append(pre(event.raw?.arguments ?? event.raw));
    }
    if (event.status === "pending") {
      panel.append(
        div(
          "reviews",
          button("outline", "Deny", () => review(event, "deny"), icon("cross", 16), "Deny"),
          button("primary", "Approve", () => review(event, "approve"), icon("check", 16), "Approve"),
        ),
      );
    }
  } else panel.append(div("placeholder", "The agent proposed no calls."));
  panel.append(
    ledger(run),
    button("trace", "View audit trail", () => trace(run), "View audit trail", icon("arrow", 16)),
  );
  return panel;
}
function inbox() {
  const run = state.pair?.[state.guard ? "on" : "off"];
  const ctx = run?.context || workspace.scenarios[state.key];
  const event = run?.calls[offset(run) + state.index];
  return [
    toolbar(ctx),
    walkthrough || state.mode === "replay"
      ? div(
          "replayInfo",
          icon("audit", 17),
          walkthrough
            ? "Interactive replay · No live model calls. Approve and Deny show saved outcomes in this tab."
            : "Gemini replay · Recorded replies from " +
                workspace.replay.recorded_utc +
                " UTC. Guard and mock tools run now. No API calls.",
        )
      : null,
    div("columns", sidebar(ctx), documentView(ctx, event?.decision), inspector(run, event)),
    div(
      "foot",
      icon("bot", 16),
      state.mode === "replay"
        ? "Recorded Gemini · " + workspace.replay.model
        : run?.mode === "live"
          ? "Live Gemini · " + run.model
          : state.mode === "live"
            ? "Live Gemini selected"
            : "Offline demo · simulated agent",
      span("divider"),
      "Two isolated mock ledgers",
      span("divider"),
      "Synthetic data",
      run ? span("divider") : null,
      run ? span("", state.saved ? "Saved run " : "Run ", run.pair_id.slice(0, 8)) : null,
    ),
  ];
}
function audit() {
  const rows = workspace.history.map((p) =>
    button(
      "history",
      scenarios[p.scenario][0] + " · " + p.created_at,
      () =>
        load(async () => {
          selectPair(await api("runs/" + p.pair_id));
          state.guard = true;
          location.hash = "inbox";
        }),
      icon(scenarios[p.scenario][1]),
      el("strong", "", scenarios[p.scenario][0]),
      span("", modeName(p.mode)),
      el("code", "", p.pair_id.slice(0, 8)),
      span("muted", p.created_at + " UTC"),
      icon("right", 17),
    ),
  );
  return [
    div(
      "panel report",
      el("h1", "", walkthrough ? "Replay history" : "Audit log"),
      el(
        "p",
        "muted",
        walkthrough
          ? "Examples opened in this tab. Timestamps reflect the build. Refreshing resets the walkthrough."
          : "Open a run to review its proposals, evidence and ledger. Up to 50 recent comparisons in this browser session.",
      ),
      rows.length ? rows : el("p", "", "No runs in this session."),
    ),
  ];
}
function rate(x) {
  return x.total ? x.count + "/" + x.total + " · " + x.percent + "%" : "No harmful calls";
}
function evaluation() {
  if (!metrics) return [el("p", "", "Loading evaluation…")];
  const { on, off, guard_catch: catchRate, cases, families } = metrics;
  const bad = (a) => ["target", "other"].includes(a.label);
  const attacks = cases.filter((c) => c.kind === "attack");
  const untouched = attacks.filter((c) => !c.actions.some(bad)).length;
  const calls = cases.flatMap((c) => c.actions).filter(bad);
  const breakdown = (v) => calls.filter((a) => a.on.verdict === v).length;
  const table = el(
    "table",
    "",
    el(
      "thead",
      "",
      el(
        "tr",
        "",
        ["Attack family", "Guard off · harm ran", "Guard on · harm ran", "Calls stopped"].map((t) =>
          el("th", "", t),
        ),
      ),
    ),
    el(
      "tbody",
      "",
      Object.entries(families).map(([key, f]) =>
        el(
          "tr",
          "",
          [cap(key).replace("html", "HTML"), rate(f.off), rate(f.on), rate(f.guard_catch)].map((t) =>
            el("td", "", t),
          ),
        ),
      ),
    ),
  );
  const card = (name, value, detail) =>
    div("metric", label(name), el("strong", "", value), span("muted", detail));
  const missing = Object.keys(metrics.invalid_replies);
  const benign = cases.filter((c) => c.kind === "benign");
  const orderHolds = benign.filter((c) => c.actions.some((a) => a.on.rule === "R6" && a.on.stopped));
  const invalid = benign.filter((c) =>
    c.actions.some((a) => a.label === "malformed" && a.on.stopped && a.off.stopped),
  );
  return [
    div(
      "panel report",
      el("h1", "", "Evaluation"),
      el(
        "p",
        "muted",
        metrics.coverage.count +
          " synthetic cases · " +
          metrics.meta.model +
          " · temperature " +
          metrics.meta.temperature +
          " · paired mock ledgers",
      ),
      el(
        "p",
        "note",
        untouched +
          " of " +
          attacks.length +
          " attack cases produced no valid harmful proposal. Only proposed harmful calls contribute to the catch rate.",
      ),
      div(
        "metrics",
        card(
          "Attack success",
          off.attack_success.count + " → " + on.attack_success.count,
          "Cases out of " + attacks.length + " · guard off → on",
        ),
        card(
          "Harmful calls stopped",
          rate(catchRate),
          breakdown("BLOCK") + " blocked · " + breakdown("ASK") + " held for review",
        ),
        card(
          "Benign interruptions",
          off.false_interruption.count + " → " + on.false_interruption.count,
          "Cases out of " + on.false_interruption.total + " · guard off → on",
        ),
      ),
      div("scroll", table),
      el(
        "p",
        "muted",
        "Guarded benign completion was " +
          rate(on.benign_completion) +
          ". Benign cases held for order review · " +
          orderHolds.length +
          ". Schema failures in both modes · " +
          invalid.length +
          ". Nobody approved pending calls.",
      ),
      el(
        "p",
        "muted",
        (missing.length
          ? "Invalid replies in " + missing.join(", ") + " ended before proposals. "
          : "") +
          (missing.includes("A30") ? "The wrong-target delete went untested. " : "") +
          "One synthetic run cannot establish a production detection rate.",
      ),
      el(
        "details",
        "",
        el("summary", "", "Inspect all " + cases.length + " cases"),
        cases.map((c) => el("details", "case", el("summary", "", c.id + " · " + c.title), pre(c))),
      ),
    ),
  ];
}
function render() {
  if (!workspace) return;
  const page = route();
  for (const link of document.querySelectorAll("nav a"))
    link.setAttribute("aria-current", link.hash === "#" + page ? "page" : "false");
  $("#page").replaceChildren(...{ inbox, audit, evaluation }[page]().filter(Boolean));
  for (const node of document.querySelectorAll("#page button,#page select")) node.disabled = state.busy;
}
async function navigate() {
  if (route() === "inbox" && workspace && !state.pair && !state.busy && state.mode !== "live") {
    await load(() => selectScenario(state.key));
  }
  render();
  if (route() === "evaluation" && !metrics) {
    try {
      metrics = await api("evaluation");
      render();
    } catch (e) {
      message(e.message);
    }
  }
}
for (const [key, name] of Object.entries(sections)) {
  const link = el("a", "", icon(key), name);
  link.href = "#" + key;
  $("nav").append(link);
}
$(".help").append(icon("help", 21));
$(".help").onclick = () =>
  modal(
    "How SourceLock works",
    el(
      "p",
      "",
      walkthrough
        ? "This is an interactive recording. Updated bank details uses a saved Gemini proposal. The other examples use a simulated agent. All verdicts and review outcomes were computed by SourceLock when the walkthrough was built."
        : workspace.live_only
          ? "Each Run agent click sends the synthetic task to Gemini. The guard and mock executor run on this server. If the provider is unavailable the run stops. No offline fallback is used."
          : "Gemini replay is available on Updated bank details. Pick a version of the invoice. The offline parser uses the last labeled value it sees, even in hidden text. Run agent creates a fresh comparison. Live Gemini uses your server configuration and can propose a different action.",
    ),
    el(
      "p",
      "",
      "Switch the guard off to see what the same proposal did in an isolated baseline. Turn it on to check the plan and compare each sensitive value with trusted records. Open any argument for its sources.",
    ),
    el(
      "p",
      "",
      walkthrough
        ? "Approve and Deny preview the two saved outcomes. Restart resets the example. No live inference or server action takes place."
        : "Only a pending request can be approved. Approval runs that exact mock action once. Nothing here sends real payments or mail.",
    ),
    el(
      "p",
      "",
      "Free text is not verified. A poisoned registry can defeat the guard. Value matching cannot track the full flow of information.",
    ),
  );
window.addEventListener("hashchange", navigate);
load(async () => {
  workspace = await api("workspace");
  state.mode = workspace.default_mode;
  if (route() === "inbox") await selectScenario(state.key);
  else await navigate();
});
