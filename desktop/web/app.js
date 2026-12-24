// OwlMate local app. Plain JavaScript, no build step. Routes:
//   #/who              "Who's practising?": pick a student
//   #/register         register a new student
//   #/pin/<student>    enter that student's PIN
//   #/                 chapters to practise
//   #/play/<round>     answer questions one at a time
//   #/results/<round>  score and review
//   #/progress         progress per chapter, and backup
"use strict";

const app = document.getElementById("app");
const whoBox = document.getElementById("who");
let me = null; // the signed-in student, or null

// ---- helpers --------------------------------------------------------------------------------

// h("p", {class: "x"}, "text", child) builds an element. Text is always set as text, never HTML.
function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "class") el.className = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat(Infinity)) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

async function api(path, options = {}) {
  const res = await fetch("/api" + path, {
    headers: { "Content-Type": "application/json" },
    ...options,
    body: options.body ? JSON.stringify(options.body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = data.detail;
    const err = new Error(
      typeof detail === "string" ? detail
        : detail && detail.message ? detail.message
        : Array.isArray(detail) ? "Please check what you typed."
        : `Request failed (${res.status})`);
    err.status = res.status;
    err.fields = (detail && detail.fields) || {};
    throw err;
  }
  return data;
}

function show(...nodes) {
  app.replaceChildren(...nodes.flat(Infinity).filter((n) => n !== null && n !== undefined && n !== false));
  window.scrollTo(0, 0);
}

function showError(err) {
  show(h("p", { class: "error" }, err.message || String(err)),
       h("p", {}, h("a", { href: "#/" }, "Back to chapters")));
}

function renderWho() {
  document.querySelector(".top nav").hidden = !me;
  whoBox.replaceChildren(me
    ? h("span", {}, h("span", { class: "who-name" }, `${me.first_name} · Grade ${me.grade}${me.section ? "-" + me.section : ""}`),
        h("button", { class: "linkish", onclick: signOut }, "Switch student"))
    : "");
}

async function signOut() {
  await api("/session", { method: "DELETE" }).catch(() => {});
  me = null;
  renderWho();
  location.hash = "#/who";
}

function setNav(name) {
  document.querySelectorAll("[data-nav]").forEach((a) =>
    a.classList.toggle("active", a.dataset.nav === name));
}

function percentText(p) { return p === null || p === undefined ? "–" : `${p}%`; }

function cheer(percent) {
  if (percent === 100) return "Perfect score! 🌟";
  if (percent >= 80) return "Great work! 🎉";
  if (percent >= 50) return "Good effort, keep going! 💪";
  return "Every mistake is a lesson. Try the wrong ones again! 🦉";
}

function optionText(item, key) {
  const o = (item.options || []).find((x) => x.key === key);
  return o ? `${o.key}. ${o.text}` : key;
}

let keyHandler = null;
function onKeys(fn) {
  if (keyHandler) document.removeEventListener("keydown", keyHandler);
  keyHandler = fn;
  if (fn) document.addEventListener("keydown", fn);
}

// ---- pages ----------------------------------------------------------------------------------

async function homePage() {
  setNav("home");
  const [chapters, progress] = await Promise.all([api("/chapters"), api("/progress")]);
  const byKey = Object.fromEntries(progress.chapters.map((c) => [c.key, c]));
  if (!chapters.length) {
    show(h("h1", {}, `No Grade ${me.grade} chapters yet`),
         h("p", { class: "muted" }, `Add question files to data/grade${me.grade}/<subject>/chNN.json, then restart.`));
    return;
  }
  const groups = {};
  for (const c of chapters) (groups[c.subject_name] ||= []).push(c);

  const sections = Object.entries(groups).map(([subject, list]) => [
    h("h2", {}, subject),
    list.map((c) => {
      const p = byKey[c.key] || {};
      const start = async (ev) => {
        ev.target.disabled = true;
        try {
          const round = await api("/rounds", { method: "POST", body: { chapter_key: c.key } });
          playRound(round);
        } catch (err) { showError(err); }
      };
      return h("div", { class: "card chapter" },
        h("div", {},
          h("h3", {}, `Chapter ${c.chapter_no}: ${c.title}`),
          h("div", { class: "muted small" },
            `${c.practice_count} questions to practise`,
            c.later_count ? ` · ${c.later_count} written questions coming later` : "",
            p.rounds ? ` · best ${percentText(p.best_percent)}` : "")),
        c.practice_count
          ? h("button", { onclick: start }, p.rounds ? "Practise again" : "Start")
          : h("span", { class: "muted small" }, "Not ready yet"));
    }),
  ]);
  show(h("h1", {}, `Hi ${me.first_name}! What shall we practise today?`),
       h("p", { class: "muted" }, "Pick a chapter. You'll see if each answer is right straight away."),
       sections);
}

// Resume a round after a page reload: show only the questions not yet answered.
async function resumePage(roundId) {
  setNav("home");
  const r = await api(`/rounds/${roundId}`);
  if (r.finished_at) { location.hash = `#/results/${roundId}`; return; }
  const questions = r.items.filter((i) => i.chosen === null).map((i) => ({
    id: i.id, type: i.type, stem: i.stem, options: i.options,
    sub_topic: i.sub_topic, difficulty: i.difficulty, marks: i.marks,
  }));
  if (!questions.length) { await finishRound(roundId); return; }
  playRound({ round_id: r.round_id, kind: r.kind, chapter: r.chapter, questions }, r.answered, r.total);
}

function playRound(round, alreadyDone = 0, total = null) {
  setNav("home");
  total = total || round.questions.length;
  if (location.hash !== `#/play/${round.round_id}`) {
    // pushState doesn't fire hashchange, so this doesn't re-render; Back returns to the last page.
    history.pushState(null, "", `#/play/${round.round_id}`);
  }
  let index = 0;

  function render() {
    const q = round.questions[index];
    const done = alreadyDone + index;
    let answered = false;
    let nextButton = null;

    const optionButtons = q.options.map((o) =>
      h("button", { class: "option", "data-key": o.key, onclick: () => choose(o.key) },
        h("span", { class: "key" }, o.key), h("span", {}, o.text)));
    const feedback = h("div");
    const actions = h("div", { class: "actions" });

    async function choose(key) {
      if (answered) return;
      answered = true;
      optionButtons.forEach((b) => (b.disabled = true));
      let res;
      try {
        res = await api(`/rounds/${round.round_id}/answers`, {
          method: "POST", body: { question_id: q.id, chosen: key },
        });
      } catch (err) {
        answered = false;
        optionButtons.forEach((b) => (b.disabled = false));
        feedback.replaceChildren(h("p", { class: "error" }, err.message));
        return;
      }
      for (const b of optionButtons) {
        if (b.dataset.key === res.correct_answer) b.classList.add("right");
        else if (b.dataset.key === key) b.classList.add("wrong");
      }
      feedback.replaceChildren(h("div", { class: `feedback ${res.is_correct ? "right" : "wrong"}` },
        h("strong", {}, res.is_correct ? "✅ Correct!" : `❌ Not quite. The answer is ${optionText(q, res.correct_answer)}`),
        res.explanation));
      const last = index === round.questions.length - 1;
      const next = h("button", { onclick: () => (last ? finishRound(round.round_id) : (index++, render())) },
        last ? "See my results" : "Next question");
      nextButton = next;
      actions.replaceChildren(next);
      next.focus();
    }

    const isTF = q.type === "true_false";
    show(
      h("div", { class: "muted small" },
        `${round.chapter ? round.chapter.title : ""}${round.kind === "retry_wrong" ? " · Retrying wrong answers" : ""}`),
      h("div", { class: "muted small" }, `Question ${done + 1} of ${total}`),
      h("div", { class: "bar" }, h("span", { style: `width:${(100 * done) / total}%` })),
      h("div", { class: "card" },
        h("div", {}, h("span", { class: "tag" }, q.sub_topic), h("span", { class: "tag" }, q.difficulty)),
        h("p", { class: "stem" }, q.stem),
        isTF ? h("div", { class: "hint" }, "Think of your reason first, then choose. The explanation will show a model reason.") : null,
        h("div", { class: "options" }, optionButtons),
        feedback,
        actions),
      h("p", { class: "muted small" }, "Tip: press ",
        q.options.map((o, i) => [h("kbd", {}, o.key), i < q.options.length - 1 ? " " : ""]),
        " to answer, ", h("kbd", {}, "Enter"), " for the next question."));

    onKeys((ev) => {
      if (ev.metaKey || ev.ctrlKey || ev.altKey) return;
      const k = ev.key.toUpperCase();
      if (!answered && q.options.some((o) => o.key === k)) { ev.preventDefault(); choose(k); }
      else if (ev.key === "Enter" && nextButton && !ev.repeat) { ev.preventDefault(); nextButton.click(); }
    });
  }
  render();
}

async function finishRound(roundId) {
  try {
    await api(`/rounds/${roundId}/finish`, { method: "POST" });
    location.hash = `#/results/${roundId}`;
  } catch (err) { showError(err); }
}

async function resultsPage(roundId) {
  setNav("home");
  const r = await api(`/rounds/${roundId}`);
  const retry = async (ev) => {
    ev.target.disabled = true;
    try {
      const round = await api("/rounds", { method: "POST", body: { kind: "retry_wrong", from_round_id: r.round_id } });
      playRound(round);
    } catch (err) { showError(err); }
  };
  const again = async (ev) => {
    ev.target.disabled = true;
    try {
      const round = await api("/rounds", { method: "POST", body: { chapter_key: r.chapter.key } });
      playRound(round);
    } catch (err) { showError(err); }
  };

  show(
    h("div", { class: "muted small" }, r.chapter.title, r.kind === "retry_wrong" ? " · Retry round" : ""),
    h("div", { class: "card" },
      h("p", { class: "score" }, `${r.correct} / ${r.total}`),
      h("p", {}, `${r.percent}% · ${cheer(r.percent)}`),
      r.answered < r.total ? h("p", { class: "muted small" }, `${r.total - r.answered} skipped`) : null,
      h("div", { class: "actions" },
        r.to_retry ? h("button", { onclick: retry }, `Retry wrong (${r.to_retry})`) : null,
        h("button", { class: "secondary", onclick: again }, "Practise whole chapter"),
        h("a", { class: "button secondary", href: "#/" }, "Choose another chapter"))),
    h("h2", {}, "Review"),
    r.items.map((i) => h("div", { class: `card result-item ${i.is_correct ? "right" : "wrong"}` },
      h("div", {}, h("span", { class: "tag" }, i.sub_topic)),
      h("p", { class: "stem" }, i.stem),
      h("p", {}, i.is_correct ? "✅ " : "❌ ", "Your answer: ",
        i.chosen ? optionText(i, i.chosen) : h("em", {}, "skipped")),
      i.is_correct ? null : h("p", {}, "Correct answer: ", h("strong", {}, optionText(i, i.correct_answer))),
      h("p", { class: "muted small" }, i.explanation))));
}

async function progressPage() {
  setNav("progress");
  const [p, backups] = await Promise.all([api("/progress"), api("/backups")]);
  const played = p.chapters.filter((c) => c.rounds);

  const backupList = h("div");
  function renderBackups(list) {
    backupList.replaceChildren(list.length
      ? h("ul", { class: "small" }, list.slice(0, 5).map((b) =>
          h("li", {}, h("a", { href: `/api/backups/${encodeURIComponent(b.name)}` }, b.name),
            ` (${Math.max(1, Math.round(b.bytes / 1024))} KB)`)))
      : h("p", { class: "muted small" }, "No backups yet."));
  }
  renderBackups(backups);
  const backupNow = async (ev) => {
    ev.target.disabled = true;
    try {
      const b = await api("/backups", { method: "POST" });
      renderBackups(await api("/backups"));
      location.href = `/api/backups/${encodeURIComponent(b.name)}`;
    } catch (err) { backupList.replaceChildren(h("p", { class: "error" }, err.message)); }
    ev.target.disabled = false;
  };

  show(
    h("h1", {}, "Progress"),
    h("div", { class: "stats" },
      h("div", { class: "card stat" }, h("b", {}, p.days_practised), h("span", { class: "muted small" }, "days practised")),
      h("div", { class: "card stat" }, h("b", {}, p.answers), h("span", { class: "muted small" }, "answers given")),
      h("div", { class: "card stat" }, h("b", {}, played.length), h("span", { class: "muted small" }, "chapters started"))),
    h("h2", {}, "Chapters"),
    p.chapters.length ? h("div", { class: "card" }, h("table", {},
      h("thead", {}, h("tr", {}, ["Chapter", "Rounds", "Best", "Latest", "Mastered"].map((t) => h("th", {}, t)))),
      h("tbody", {}, p.chapters.map((c) => h("tr", {},
        h("td", {}, `${c.subject_name} ${c.chapter_no}: ${c.title}`),
        h("td", {}, c.rounds),
        h("td", {}, percentText(c.best_percent)),
        h("td", {}, c.latest_round_id ? h("a", { href: `#/results/${c.latest_round_id}` }, percentText(c.latest_percent)) : "–"),
        h("td", {}, `${c.mastered} / ${c.practice_count}`)))))) : null,
    h("h2", {}, "Needs more practice"),
    (() => {
      const weak = p.chapters.flatMap((c) => c.weak_sub_topics.map((w) => ({ ...w, chapter: c })));
      if (!weak.length) {
        return h("p", { class: "muted" }, played.length ? "Nothing weak right now. Well done! 🌟" : "Play a round to see this.");
      }
      return h("div", { class: "card" }, h("ul", {}, weak.map((w) =>
        h("li", {}, h("strong", {}, w.sub_topic), ` (${w.chapter.subject_name} ch ${w.chapter.chapter_no}): `,
          `${w.right} of ${w.seen} right last time`))));
    })(),
    h("h2", {}, "Backup"),
    h("div", { class: "card" },
      h("p", { class: "small" }, "All progress is in one file on this Mac. Make a backup now and then, and copy it somewhere safe (iCloud Drive, a USB stick)."),
      h("button", { onclick: backupNow }, "Back up now"),
      h("h3", { class: "small" }, "Recent backups"),
      backupList));
}

// ---- students ------------------------------------------------------------------------------

async function whoPage() {
  setNav("");
  const list = await api("/students");
  if (!list.length) { location.hash = "#/register"; return; }
  show(
    h("h1", {}, "Who's practising? 🦉"),
    h("div", { class: "students" }, list.map((s) =>
      h("a", { class: "card student", href: `#/pin/${s.id}` },
        h("span", { class: "avatar" }, s.first_name.slice(0, 1).toUpperCase()),
        h("span", {}, h("strong", {}, `${s.first_name} ${s.last_name}`),
          h("span", { class: "muted small" }, ` Grade ${s.grade}${s.section ? "-" + s.section : ""}`))))),
    h("p", {}, h("a", { class: "button secondary", href: "#/register" }, "+ Register a new student")));
}

async function pinPage(studentId) {
  setNav("");
  const s = (await api("/students")).find((x) => x.id === studentId);
  if (!s) { location.hash = "#/who"; return; }
  const input = h("input", {
    id: "pin", type: "password", inputmode: "numeric", autocomplete: "off", maxlength: "4",
    pattern: "[0-9]{4}", class: "pin-input", "aria-label": "4-digit PIN", required: true,
  });
  const msg = h("p", { class: "field-error", role: "alert" });
  const go = h("button", { type: "submit" }, "Start");
  const submit = async (ev) => {
    ev.preventDefault();
    go.disabled = true;
    msg.textContent = "";
    try {
      me = await api("/session", { method: "POST", body: { student_id: studentId, pin: input.value } });
      renderWho();
      location.hash = "#/";
    } catch (err) {
      msg.textContent = err.message;
      input.value = "";
      input.focus();
    }
    go.disabled = false;
  };
  show(
    h("p", {}, h("a", { href: "#/who" }, "← Not you?")),
    h("form", { class: "card narrow", onsubmit: submit },
      h("h1", {}, `Hi ${s.first_name}!`),
      h("label", { for: "pin" }, "Type your 4-digit PIN"),
      input, msg, h("div", { class: "actions" }, go)),
    h("p", { class: "muted small" }, "Forgot the PIN? A parent can set a new one: in Terminal, run ",
      h("code", {}, ".venv/bin/python -m owlmate_local reset-pin"), " from the desktop folder."));
  input.focus();
}

async function registerPage() {
  setNav("");
  const anyStudents = (await api("/students")).length > 0;
  const field = (name, label, input, hint) => h("div", { class: "field" },
    h("label", { for: name }, label, input.required ? "" : h("span", { class: "muted small" }, " (optional)")),
    input,
    hint ? h("div", { class: "muted small" }, hint) : null,
    h("div", { class: "field-error", id: `${name}-error` }));
  const input = (name, attrs = {}) => {
    const el = h("input", { id: name, name, ...attrs });
    return el;
  };
  const select = (name, options, attrs = {}) => h("select", { id: name, name, ...attrs },
    h("option", { value: "" }, "Choose…"),
    options.map(([v, t]) => h("option", { value: v }, t)));

  const grades = Array.from({ length: 12 }, (_, i) => [String(i + 1), `Grade ${i + 1}`]);
  const today = new Date().toISOString().slice(0, 10);
  const status = h("p", { class: "field-error", role: "alert" });
  const save = h("button", { type: "submit" }, "Register");

  const form = h("form", { class: "card", novalidate: true },
    h("div", { class: "grid2" },
      field("first_name", "First name", input("first_name", { required: true, maxlength: "50", autocomplete: "given-name" })),
      field("last_name", "Last name", input("last_name", { required: true, maxlength: "50", autocomplete: "family-name" }))),
    field("school", "School", input("school", { required: true, maxlength: "120" })),
    h("div", { class: "grid3" },
      field("board", "Board", select("board", [["CBSE", "CBSE"], ["ICSE", "ICSE"], ["STATE", "State board"], ["OTHER", "Other"]], { required: true })),
      field("grade", "Grade", select("grade", grades, { required: true })),
      field("section", "Section", input("section", { maxlength: "10", placeholder: "e.g. B" }))),
    h("div", { class: "grid2" },
      field("date_of_birth", "Date of birth", input("date_of_birth", { type: "date", max: today })),
      field("parent_email", "Parent's email", input("parent_email", { type: "email", maxlength: "254", autocomplete: "email" }),
        "Kept on this Mac only. Nothing is sent anywhere.")),
    h("div", { class: "grid2" },
      field("pin", "Choose a 4-digit PIN", input("pin", { type: "password", inputmode: "numeric", maxlength: "4", required: true, autocomplete: "new-password" })),
      field("pin_confirm", "Type the PIN again", input("pin_confirm", { type: "password", inputmode: "numeric", maxlength: "4", required: true, autocomplete: "new-password" }))),
    status,
    h("div", { class: "actions" }, save, anyStudents ? h("a", { class: "button secondary", href: "#/who" }, "Cancel") : null));

  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    form.querySelectorAll(".field-error").forEach((e) => (e.textContent = ""));
    form.querySelectorAll("[aria-invalid]").forEach((e) => e.removeAttribute("aria-invalid"));
    status.textContent = "";
    save.disabled = true;
    const body = Object.fromEntries(new FormData(form));
    try {
      me = await api("/students", { method: "POST", body });
      renderWho();
      location.hash = "#/";
    } catch (err) {
      status.textContent = err.message;
      let first = null;
      for (const [name, message] of Object.entries(err.fields || {})) {
        const box = document.getElementById(`${name}-error`);
        const el = document.getElementById(name);
        if (box) box.textContent = message;
        if (el) { el.setAttribute("aria-invalid", "true"); first ||= el; }
      }
      if (first) first.focus();
    }
    save.disabled = false;
  });

  show(h("h1", {}, "Register a student"),
       h("p", { class: "muted" }, "This stays on this Mac. Each student gets their own progress."),
       form);
  document.getElementById("first_name").focus();
}

// ---- router ---------------------------------------------------------------------------------

const OPEN_PAGES = new Set(["who", "register", "pin"]);

async function route() {
  onKeys(null);
  const [, page, id] = location.hash.split("/");
  try {
    if (OPEN_PAGES.has(page)) {
      if (page === "who") await whoPage();
      else if (page === "register") await registerPage();
      else await pinPage(Number(id));
      return;
    }
    if (!me) {
      try { me = await api("/me"); } catch (err) {
        if (err.status !== 401) throw err;
        location.hash = "#/who";
        return;
      }
      renderWho();
    }
    if (page === "play" && id) await resumePage(Number(id));
    else if (page === "results" && id) await resultsPage(Number(id));
    else if (page === "progress") await progressPage();
    else await homePage();
  } catch (err) {
    if (err.status === 401) { me = null; renderWho(); location.hash = "#/who"; return; }
    showError(err);
  }
}

window.addEventListener("hashchange", route);
renderWho();
route();
