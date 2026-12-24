// OwlMate local app. Plain JavaScript, no build step. Routes:
//   #/login            log in with email and password
//   #/register         register a new student
//   #/verify/<email>   type the 6-digit code emailed to confirm the address
//   #/forgot           ask for a password reset code
//   #/reset/<email>    type the code and choose a new password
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
    err.code = detail && detail.code;
    err.email = detail && detail.email;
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
        h("button", { class: "linkish", onclick: logOut }, "Log out"))
    : "");
}

async function logOut() {
  await api("/session", { method: "DELETE" }).catch(() => {});
  me = null;
  renderWho();
  location.hash = "#/login";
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

// ---- login, registration and email codes ---------------------------------------------------

// One labelled form field with room for its error message.
function field(name, label, input, hint) {
  return h("div", { class: "field" },
    h("label", { for: name }, label, input.required ? "" : h("span", { class: "muted small" }, " (optional)")),
    input,
    hint ? h("div", { class: "muted small" }, hint) : null,
    h("div", { class: "field-error", id: `${name}-error` }));
}

function clearErrors(form) {
  form.querySelectorAll(".field-error").forEach((e) => (e.textContent = ""));
  form.querySelectorAll("[aria-invalid]").forEach((e) => e.removeAttribute("aria-invalid"));
}

// Show an API error on the right fields (and a summary); focus the first bad field.
function showFieldErrors(form, status, err) {
  status.textContent = err.message;
  let first = null;
  for (const [name, message] of Object.entries(err.fields || {})) {
    const box = form.querySelector(`#${name}-error`);
    const el = form.querySelector(`#${name}`);
    if (box) box.textContent = message;
    if (el) { el.setAttribute("aria-invalid", "true"); first ||= el; }
  }
  if (first) first.focus();
}

function pwInput(name, autocomplete) {
  return h("input", { id: name, name, type: "password", required: true, maxlength: "128", autocomplete });
}

function loginPage() {
  setNav("");
  const status = h("p", { class: "field-error", role: "alert" });
  const go = h("button", { type: "submit" }, "Log in");
  const form = h("form", { class: "card narrow", novalidate: true },
    h("h1", {}, "Log in 🦉"),
    field("email", "Email", h("input", { id: "email", name: "email", type: "email", required: true, autocomplete: "username", maxlength: "254" })),
    field("password", "Password", pwInput("password", "current-password")),
    status,
    h("div", { class: "actions" }, go),
    h("p", { class: "small" }, h("a", { href: "#/forgot" }, "Forgot your password?")));
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    clearErrors(form);
    status.textContent = "";
    go.disabled = true;
    const body = Object.fromEntries(new FormData(form));
    try {
      me = await api("/session", { method: "POST", body });
      renderWho();
      location.hash = "#/";
    } catch (err) {
      if (err.status === 403 && err.code === "unverified") {
        location.hash = `#/verify/${encodeURIComponent(err.email)}`;
        return;
      }
      status.textContent = err.message;
      form.querySelector("#password").value = "";
      form.querySelector("#password").focus();
    }
    go.disabled = false;
  });
  show(form, h("p", {}, "New here? ", h("a", { href: "#/register" }, "Register a student")));
  form.querySelector("#email").focus();
}

async function registerPage() {
  setNav("");
  const select = (name, options, attrs = {}) => h("select", { id: name, name, ...attrs },
    h("option", { value: "" }, "Choose…"),
    options.map(([v, t]) => h("option", { value: v }, t)));
  const grades = Array.from({ length: 12 }, (_, i) => [String(i + 1), `Grade ${i + 1}`]);
  const today = new Date().toISOString().slice(0, 10);
  const status = h("p", { class: "field-error", role: "alert" });
  const save = h("button", { type: "submit" }, "Register");
  const health = await api("/health");

  const form = h("form", { class: "card", novalidate: true },
    health.email_configured ? null
      : h("p", { class: "error" }, "Email isn't set up yet, so the confirmation code can't be sent. See desktop/README.md, 'Email setup'."),
    h("div", { class: "grid2" },
      field("first_name", "First name", h("input", { id: "first_name", name: "first_name", required: true, maxlength: "50", autocomplete: "given-name" })),
      field("last_name", "Last name", h("input", { id: "last_name", name: "last_name", required: true, maxlength: "50", autocomplete: "family-name" }))),
    field("email", "Student's email", h("input", { id: "email", name: "email", type: "email", required: true, maxlength: "254", autocomplete: "username" }),
      "We'll send a code to confirm it. It's also the login name."),
    field("school", "School", h("input", { id: "school", name: "school", required: true, maxlength: "120" })),
    h("div", { class: "grid3" },
      field("board", "Board", select("board", [["CBSE", "CBSE"], ["ICSE", "ICSE"], ["STATE", "State board"], ["OTHER", "Other"]], { required: true })),
      field("grade", "Grade", select("grade", grades, { required: true })),
      field("section", "Section", h("input", { id: "section", name: "section", maxlength: "10", placeholder: "e.g. B" }))),
    h("div", { class: "grid2" },
      field("date_of_birth", "Date of birth", h("input", { id: "date_of_birth", name: "date_of_birth", type: "date", max: today })),
      field("parent_email", "Parent's email", h("input", { id: "parent_email", name: "parent_email", type: "email", maxlength: "254" }),
        "Kept on this Mac only.")),
    h("div", { class: "grid2" },
      field("password", "Choose a password", pwInput("password", "new-password"), "At least 8 characters."),
      field("password_confirm", "Type the password again", pwInput("password_confirm", "new-password"))),
    status,
    h("div", { class: "actions" }, save, h("a", { class: "button secondary", href: "#/login" }, "Cancel")));

  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    clearErrors(form);
    status.textContent = "";
    save.disabled = true;
    const body = Object.fromEntries(new FormData(form));
    try {
      const r = await api("/students", { method: "POST", body });
      location.hash = `#/verify/${encodeURIComponent(r.email)}`;
      return;
    } catch (err) {
      showFieldErrors(form, status, err);
    }
    save.disabled = false;
  });

  show(h("h1", {}, "Register a student"),
       h("p", { class: "muted" }, "This stays on this Mac. Each student gets their own progress."),
       form,
       h("p", {}, "Already registered? ", h("a", { href: "#/login" }, "Log in")));
  form.querySelector("#first_name").focus();
}

// A 6-digit code box with Resend. `onSubmit(code)` does the work and throws on failure.
function codeForm({ email, title, intro, button, onSubmit, resend, extra = [] }) {
  const status = h("p", { class: "field-error", role: "alert" });
  const notice = h("p", { class: "small muted", role: "status" });
  const go = h("button", { type: "submit" }, button);
  const code = h("input", {
    id: "code", name: "code", inputmode: "numeric", autocomplete: "one-time-code", maxlength: "6",
    pattern: "[0-9]{6}", class: "code-input", "aria-label": "6-digit code", required: true,
  });
  const resendBtn = h("button", { type: "button", class: "linkish" }, "Send a new code");
  const form = h("form", { class: "card narrow", novalidate: true },
    h("h1", {}, title),
    h("p", {}, intro),
    field("code", "6-digit code", code),
    ...extra,
    status, notice,
    h("div", { class: "actions" }, go),
    h("p", { class: "small" }, resendBtn, " · ", h("a", { href: "#/login" }, "Back to log in")));
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    clearErrors(form);
    status.textContent = "";
    notice.textContent = "";
    go.disabled = true;
    try {
      await onSubmit(String(code.value).trim(), Object.fromEntries(new FormData(form)));
      return;
    } catch (err) {
      showFieldErrors(form, status, err);
      if (!err.fields || !Object.keys(err.fields).length) code.select();
    }
    go.disabled = false;
  });
  resendBtn.addEventListener("click", async () => {
    resendBtn.disabled = true;
    status.textContent = "";
    notice.textContent = "";
    try {
      await resend();
      notice.textContent = `A new code is on its way to ${email}.`;
    } catch (err) { status.textContent = err.message; }
    resendBtn.disabled = false;
  });
  return { form, code };
}

function verifyPage(email) {
  setNav("");
  const { form, code } = codeForm({
    email,
    title: "Check your email 📬",
    intro: `We sent a 6-digit code to ${email}. Type it here to confirm your address. It works for 15 minutes.`,
    button: "Confirm",
    onSubmit: async (value) => {
      me = await api("/verify", { method: "POST", body: { email, code: value } });
      renderWho();
      location.hash = "#/";
    },
    resend: () => api("/verify/resend", { method: "POST", body: { email } }),
  });
  show(form, h("p", { class: "muted small" }, "Can't find it? Look in spam, and check the address is right. If it isn't, ",
    h("a", { href: "#/register" }, "register again"), " with the correct one."));
  code.focus();
}

function forgotPage() {
  setNav("");
  const status = h("p", { class: "field-error", role: "alert" });
  const go = h("button", { type: "submit" }, "Send me a code");
  const form = h("form", { class: "card narrow", novalidate: true },
    h("h1", {}, "Forgot your password?"),
    h("p", { class: "muted" }, "Type your email and we'll send a code to choose a new password."),
    field("email", "Email", h("input", { id: "email", name: "email", type: "email", required: true, maxlength: "254", autocomplete: "username" })),
    status,
    h("div", { class: "actions" }, go, h("a", { class: "button secondary", href: "#/login" }, "Cancel")));
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    clearErrors(form);
    status.textContent = "";
    go.disabled = true;
    const email = form.querySelector("#email").value.trim();
    try {
      await api("/password/forgot", { method: "POST", body: { email } });
      location.hash = `#/reset/${encodeURIComponent(email)}`;
      return;
    } catch (err) { status.textContent = err.message; }
    go.disabled = false;
  });
  show(form);
  form.querySelector("#email").focus();
}

function resetPage(email) {
  setNav("");
  const { form, code } = codeForm({
    email,
    title: "Choose a new password",
    intro: `If ${email} is registered, we've sent it a 6-digit code. Type the code and your new password.`,
    button: "Change password",
    extra: [
      field("password", "New password", pwInput("password", "new-password"), "At least 8 characters."),
      field("password_confirm", "Type it again", pwInput("password_confirm", "new-password")),
    ],
    onSubmit: async (value, values) => {
      await api("/password/reset", { method: "POST", body: { email, code: value, password: values.password, password_confirm: values.password_confirm } });
      flash = "Your password is changed. Please log in.";
      location.hash = "#/login";
    },
    resend: () => api("/password/forgot", { method: "POST", body: { email } }),
  });
  show(form);
  code.focus();
}

// ---- router ---------------------------------------------------------------------------------

let flash = null; // a one-time message shown on the next page
const OPEN_PAGES = new Set(["login", "register", "verify", "forgot", "reset"]);

async function route() {
  onKeys(null);
  const [, page, id] = location.hash.split("/");
  try {
    if (OPEN_PAGES.has(page)) {
      const arg = id ? decodeURIComponent(id) : "";
      if (page === "login") loginPage();
      else if (page === "register") await registerPage();
      else if (page === "forgot") forgotPage();
      else if (!arg) { location.hash = "#/login"; return; }
      else if (page === "verify") verifyPage(arg);
      else resetPage(arg);
      if (flash) { app.prepend(h("p", { class: "ok", role: "status" }, flash)); flash = null; }
      return;
    }
    if (!me) {
      try { me = await api("/me"); } catch (err) {
        if (err.status !== 401) throw err;
        location.hash = "#/login";
        return;
      }
      renderWho();
    }
    if (page === "play" && id) await resumePage(Number(id));
    else if (page === "results" && id) await resultsPage(Number(id));
    else if (page === "progress") await progressPage();
    else await homePage();
  } catch (err) {
    if (err.status === 401) { me = null; renderWho(); location.hash = "#/login"; return; }
    showError(err);
  }
}

window.addEventListener("hashchange", route);
renderWho();
route();
