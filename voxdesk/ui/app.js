"use strict";
const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];
let api = null;
let settings = null;
let voices = null;

const LANGS = [["en", "English"], ["sv", "Swedish"], ["ar", "Arabic"], ["de", "German"], ["fr", "French"],
  ["es", "Spanish"], ["it", "Italian"], ["nl", "Dutch"], ["pt", "Portuguese"], ["tr", "Turkish"]];

function toast(text) {
  const t = $("#toast");
  t.textContent = text;
  t.classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => t.classList.remove("show"), 2600);
}
function setMsg(el, text, kind) {
  el.textContent = text || "";
  el.className = "msg" + (kind ? " " + kind : "");
}
function esc(s) {
  return String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}
function busy(btn, on, label) {
  btn.disabled = on;
  if (label) { btn.dataset.label ??= btn.innerHTML; btn.innerHTML = on ? label : btn.dataset.label; }
}

/* ------------------------------------------------------------------ tabs */
function showTab(name) {
  $$(".tabs button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.tab === name)));
  $$(".page").forEach((p) => (p.hidden = p.id !== "tab-" + name));
  if (name === "calls") loadCalls();
  if (name === "settings") loadSettings();
  if (name === "setup") loadSetup();
}
$$(".tabs button").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));
document.addEventListener("click", (e) => {
  const go = e.target.closest("[data-goto]");
  if (go) showTab(go.dataset.goto);
  const url = e.target.closest("[data-url]");
  if (url) api.open_url(url.dataset.url);
});

/* ------------------------------------------------------------------ status */
async function refresh() {
  const s = await api.status();
  const box = $("#status");
  box.className = "status" + (s.busy ? " busy" : s.running ? " on" : !s.ready ? " warn" : "");
  $("#svc-toggle").checked = s.running;
  $("#svc-label").textContent = s.running ? "On" : "Off";
  if (s.busy) {
    $("#status-title").textContent = "On a call";
    $("#status-sub").textContent = s.current;
  } else if (s.running) {
    $("#status-title").textContent = "Listening";
    $("#status-sub").textContent = { all: "Answering every call.", listed: "Answering your contacts only.", off: "Not answering. You can still place calls." }[s.mode];
  } else if (!s.ready) {
    $("#status-title").textContent = "Setup needed";
    $("#status-sub").innerHTML = esc(s.needs) + ' <button class="link" data-goto="setup">Open Setup</button>';
  } else {
    $("#status-title").textContent = "Off";
    $("#status-sub").textContent = "Turn the service on to answer calls.";
  }
  for (const [k, state] of Object.entries(s.lines)) {
    const el = $("#line-" + k);
    el.classList.toggle("ok", state === "running");
    el.title = state === "not English" ? "Set WhatsApp's language to English: VoxDesk finds its buttons by their English names." : "";
    el.querySelector("b").textContent = { running: "Running", "not running": "Not running", "not English": "Unavailable: not English" }[state] || state;
  }
  $$("#mode button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.mode === s.mode)));
  $("#last-event").textContent = s.last_event || "";
  return s;
}

$("#svc-toggle").addEventListener("change", async (e) => {
  const r = await api.toggle_service(e.target.checked);
  if (!r.ok) { toast(r.error); e.target.checked = false; }
  refresh();
});
$$("#mode button").forEach((b) => b.addEventListener("click", async () => {
  await api.save_settings({ inbound: { mode: b.dataset.mode } });
  refresh();
}));

/* ------------------------------------------------------------------ new call */
$("#call-channel").addEventListener("change", (e) => ($("#cell-note").hidden = e.target.value !== "cellular"));
$("#call-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = $("#call-btn");
  busy(btn, true);
  const r = await api.place_call($("#call-channel").value, $("#call-number").value, $("#call-task").value);
  busy(btn, false);
  setMsg($("#call-msg"), r.ok ? "Calling…" : r.error, r.ok ? "ok" : "err");
  if (r.ok) setTimeout(() => setMsg($("#call-msg"), ""), 5000);
  refresh();
});

/* ------------------------------------------------------------------ calls */
function callRow(c) {
  const icon = c.direction === "inbound" ? "i-in" : "i-out";
  const line = c.channel === "whatsapp" ? "WhatsApp" : "Phone Link";
  return `<li data-id="${esc(c.id)}"><svg class="ico dir"><use href="#${icon}"/></svg>
    <span class="who">${esc(c.contact)}</span><span class="when">${esc(line)} · ${esc(c.date.slice(5))} ${esc(c.time.slice(0, 5))}</span></li>`;
}
async function loadRecent() {
  const calls = await api.list_calls(4);
  $("#recent").innerHTML = calls.map(callRow).join("");
}
async function loadCalls() {
  $("#call-view").hidden = true;
  $("#calls-list-view").hidden = false;
  const calls = await api.list_calls(50);
  $("#calls-list").innerHTML = calls.map(callRow).join("");
}
async function openCall(id) {
  const c = await api.get_call(id);
  if (!c) return toast("That call is gone.");
  showTab("calls");
  $("#calls-list-view").hidden = true;
  $("#call-view").hidden = false;
  const first = c.text.split("\n")[0] || "";
  const m = first.match(/info: (\w+) (\w+) call with (.*?) \| task: (.*)/);
  $("#cv-title").textContent = m ? m[3] : id;
  $("#cv-sub").textContent = m ? `${m[2] === "inbound" ? "Incoming" : "Outgoing"} ${m[1] === "whatsapp" ? "WhatsApp" : "Phone Link"} call · Task: ${m[4]}` : "";
  const rows = c.text.split("\n").slice(1).map((ln) => {
    const r = ln.match(/^\[(\d\d:\d\d:\d\d)\] (agent|them|error|info): (.*)$/);
    if (!r) return "";
    const said = r[3].replace(/\[[a-zA-Z_ ]+\]\s*/g, "");
    if (r[2] === "info" || r[2] === "error") {
      if (/hang-up steps|conversation id/.test(said)) return "";
      return `<div class="event">${esc(r[1].slice(0, 5))} · ${esc(said)}</div>`;
    }
    return `<div class="bubble ${r[2]}"><span class="t">${r[2] === "agent" ? "Assistant" : "Caller"} · ${esc(r[1])}</span>${esc(said)}</div>`;
  });
  $("#cv-body").innerHTML = rows.join("") || '<p class="muted">Nothing was said.</p>';
}
document.addEventListener("click", (e) => {
  const li = e.target.closest(".list li[data-id]");
  if (li) openCall(li.dataset.id);
});
$("#call-back").addEventListener("click", loadCalls);

/* ------------------------------------------------------------------ voices */
async function fillVoices(select, current) {
  if (!voices) {
    const r = await api.list_voices();
    if (!r.ok) { select.innerHTML = `<option value="">${esc(r.error)}</option>`; return; }
    voices = r.voices;
  }
  const groups = { cloned: "Your voices", professional: "Your voices", generated: "Your voices", premade: "ElevenLabs voices" };
  const byGroup = {};
  for (const v of voices) (byGroup[groups[v.category] || "Other"] ??= []).push(v);
  select.innerHTML = '<option value="">Choose a voice</option>' + Object.entries(byGroup).map(([g, vs]) =>
    `<optgroup label="${esc(g)}">${vs.map((v) => `<option value="${esc(v.id)}">${esc(v.name)}</option>`).join("")}</optgroup>`).join("");
  select.value = current || "";
}

/* ------------------------------------------------------------------ settings */
function mcpSnippet(cfg) {
  return JSON.stringify(cfg.mcp_config, null, 2);
}
async function loadSettings() {
  settings = await api.get_settings();
  const s = settings;
  $("#s-owner").value = s.owner_name;
  $("#s-greeting").value = s.inbound.greeting;
  $("#s-greeting").placeholder = s.default_greeting;
  $("#s-task").value = s.inbound.default_task;
  $("#s-prompt").value = s.prompt;
  $("#s-prompt").placeholder = "Using the built-in neutral prompt.";
  $("#s-max").value = s.max_call_seconds;
  $("#s-ring").value = s.inbound.ring_seconds_before_answer;
  $("#s-groups").checked = s.inbound.answer_groups;
  $("#s-hold").checked = s.hold_music;
  $("#s-notify").checked = s.notify.enabled;
  $("#s-notify-number").value = s.notify.whatsapp_number;
  $("#s-notify-row").hidden = !s.notify.enabled;
  $("#s-autostart").checked = s.autostart;
  $("#s-onlaunch").checked = s.service_on_at_launch;
  $("#s-key").textContent = s.key_masked || "not set";
  $("#s-langs").innerHTML = LANGS.map(([code, name]) =>
    `<label><input type="checkbox" value="${code}" ${s.languages.includes(code) ? "checked" : ""}>${name}</label>`).join("");
  $("#mcp-snippet").textContent = mcpSnippet(s);
  $("#s-about").textContent = `VoxDesk ${s.version} · data in ${s.data_dir}`;
  fillVoices($("#s-voice"), s.voice_id);
}
$("#s-notify").addEventListener("change", (e) => ($("#s-notify-row").hidden = !e.target.checked));
$("#s-prompt-reset").addEventListener("click", () => { $("#s-prompt").value = settings.default_prompt; });
$("#mcp-copy").addEventListener("click", async () => {
  await navigator.clipboard.writeText($("#mcp-snippet").textContent);
  toast("Copied");
});
$("#settings-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const langs = $$("#s-langs input:checked").map((i) => i.value);
  if (!langs.length) return setMsg($("#s-msg"), "Pick at least one language.", "err");
  if ($("#s-notify").checked && $("#s-notify-number").value.replace(/\D/g, "").length < 6)
    return setMsg($("#s-msg"), "Enter your WhatsApp number with country code.", "err");
  const prompt = $("#s-prompt").value.trim() === settings.default_prompt.trim() ? "" : $("#s-prompt").value;
  await api.save_settings({
    owner_name: $("#s-owner").value.trim(), voice_id: $("#s-voice").value, languages: langs, prompt,
    max_call_seconds: Math.max(20, Math.min(600, +$("#s-max").value || 60)), hold_music: $("#s-hold").checked,
    service_on_at_launch: $("#s-onlaunch").checked, autostart: $("#s-autostart").checked,
    inbound: { greeting: $("#s-greeting").value.trim(), default_task: $("#s-task").value.trim(),
      ring_seconds_before_answer: Math.max(0, Math.min(30, +$("#s-ring").value || 0)), answer_groups: $("#s-groups").checked },
    notify: { enabled: $("#s-notify").checked, whatsapp_number: $("#s-notify-number").value.trim() },
  });
  const btn = e.submitter;
  busy(btn, true, "Updating agent…");
  const r = await api.setup_agent();
  busy(btn, false, "Updating agent…");
  setMsg($("#s-msg"), r.ok ? "Saved. The agent is up to date." : "Saved here, but: " + r.error, r.ok ? "ok" : "err");
});

/* ------------------------------------------------------------------ setup */
async function loadSetup() {
  settings = await api.get_settings();
  $("#step-key").classList.toggle("done", !!settings.key_masked);
  if (settings.key_masked) $("#k-input").placeholder = settings.key_masked + " (saved)";
  $("#step-agent").classList.toggle("done", !!settings.agent_id);
  $("#g-owner").value = settings.owner_name;
  if (settings.key_masked) fillVoices($("#g-voice"), settings.voice_id);
}
$("#k-save").addEventListener("click", async () => {
  const btn = $("#k-save");
  busy(btn, true, "Checking…");
  const r = await api.save_key($("#k-input").value);
  busy(btn, false, "Checking…");
  setMsg($("#k-msg"), r.message, r.ok ? "ok" : "err");
  if (r.ok) { $("#k-input").value = ""; voices = null; loadSetup(); refresh(); }
});
$("#a-check").addEventListener("click", async () => {
  const r = await api.check_audio();
  $("#step-audio").classList.toggle("done", r.problems.length === 0);
  setMsg($("#a-msg"), r.problems.length ? r.problems.join(" ") : `OK · speakers: ${r.speaker}`, r.problems.length ? "err" : "ok");
});
$("#g-create").addEventListener("click", async () => {
  const owner = $("#g-owner").value.trim();
  if (!owner) return setMsg($("#g-msg"), "Enter your name.", "err");
  if (!$("#g-voice").value) return setMsg($("#g-msg"), "Choose a voice.", "err");
  await api.save_settings({ owner_name: owner, voice_id: $("#g-voice").value });
  const btn = $("#g-create");
  busy(btn, true, "Creating…");
  const r = await api.setup_agent();
  busy(btn, false, "Creating…");
  setMsg($("#g-msg"), r.ok ? "Your assistant is ready." : r.error, r.ok ? "ok" : "err");
  if (r.ok) { loadSetup(); refresh(); }
});

/* ------------------------------------------------------------------ start */
window.addEventListener("pywebviewready", async () => {
  api = window.pywebview.api;
  const s = await refresh();
  loadRecent();
  if (!s.ready) showTab("setup");
  setInterval(() => { refresh(); if (!$("#tab-dashboard").hidden) loadRecent(); }, 2000);
});
