// OwlMate local app. Plain JavaScript, no build step. Routes:
//   #/login            student login (username + password); #/login/parent for parents
//   #/register         parent registration (email + password)
//   #/verify/<email>   type the 6-digit code emailed to confirm the address
//   #/forgot           ask for a parent password reset code
//   #/reset/<email>    type the code and choose a new password
// Students:  #/  #/play/<round>  #/results/<round>  #/progress
// Parents:   #/parent  #/parent/add  #/parent/profile  #/parent/child/<id>[/edit|/login|/round/<r>]
//   #/                 chapters to practise
//   #/play/<round>     answer questions one at a time
//   #/results/<round>  score and review
//   #/progress         progress per chapter, and backup
"use strict";

const app = document.getElementById("app");
const whoBox = document.getElementById("who");
let me = null; // {role: "parent"|"child", profile: {...}} when logged in, otherwise null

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
       h("p", {}, h("a", { href: me && me.role === "parent" ? "#/parent" : "#/" }, "Back")));
}

function renderWho() {
  const nav = document.getElementById("nav");
  nav.hidden = !me;
  if (!me) { nav.replaceChildren(); whoBox.replaceChildren(); return; }
  const p = me.profile;
  const out = h("button", { class: "linkish", onclick: logOut }, "Log out");
  if (me.role === "parent") {
    nav.replaceChildren(h("a", { href: "#/parent", "data-nav": "family" }, "My family"));
    whoBox.replaceChildren(h("span", { class: "badge" }, "Parent"), h("span", { class: "who-name" }, p.first_name), out);
  } else {
    nav.replaceChildren(
      h("a", { href: "#/", "data-nav": "home" }, "Practice"),
      h("a", { href: "#/progress", "data-nav": "progress" }, "Progress"));
    whoBox.replaceChildren(
      h("span", { class: "who-name" }, `${p.first_name} · Grade ${p.grade}${p.section ? "-" + p.section : ""}`), out);
  }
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
    show(h("h1", {}, `No Grade ${me.profile.grade} chapters yet`),
         h("p", { class: "muted" }, `Add question files to data/grade${me.profile.grade}/<subject>/chNN.json, then restart.`));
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
  show(h("h1", {}, `Hi ${me.profile.first_name}! What shall we practise today?`),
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

async function resultsPage(roundId, childId = null) {
  const parentView = childId !== null;
  setNav(parentView ? "family" : "home");
  const r = await api(parentView ? `/parent/children/${childId}/rounds/${roundId}` : `/rounds/${roundId}`);
  const who = parentView ? `${r.child.first_name}'s` : "Your";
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
    parentView ? h("p", {}, h("a", { href: `#/parent/child/${childId}` }, `← ${r.child.first_name}'s progress`)) : null,
    h("div", { class: "muted small" }, r.chapter.title, r.kind === "retry_wrong" ? " · Retry round" : ""),
    h("div", { class: "card" },
      h("p", { class: "score" }, `${r.correct} / ${r.total}`),
      h("p", {}, parentView ? `${r.percent}%` : `${r.percent}% · ${cheer(r.percent)}`),
      r.answered < r.total ? h("p", { class: "muted small" }, `${r.total - r.answered} skipped`) : null,
      parentView ? null : h("div", { class: "actions" },
        r.to_retry ? h("button", { onclick: retry }, `Retry wrong (${r.to_retry})`) : null,
        h("button", { class: "secondary", onclick: again }, "Practise whole chapter"),
        h("a", { class: "button secondary", href: "#/" }, "Choose another chapter"))),
    h("h2", {}, "Review"),
    r.items.map((i) => h("div", { class: `card result-item ${i.is_correct ? "right" : "wrong"}` },
      h("div", {}, h("span", { class: "tag" }, i.sub_topic)),
      h("p", { class: "stem" }, i.stem),
      h("p", {}, i.is_correct ? "✅ " : "❌ ", `${who} answer: `,
        i.chosen ? optionText(i, i.chosen) : h("em", {}, "skipped")),
      i.is_correct ? null : h("p", {}, "Correct answer: ", h("strong", {}, optionText(i, i.correct_answer))),
      h("p", { class: "muted small" }, i.explanation))));
}

// The stats, chapter table and weak topics. `roundHref(id)` says where a round's results live.
function progressView(p, roundHref) {
  const played = p.chapters.filter((c) => c.rounds);
  return [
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
        h("td", {}, c.latest_round_id ? h("a", { href: roundHref(c.latest_round_id) }, percentText(c.latest_percent)) : "–"),
        h("td", {}, `${c.mastered} / ${c.practice_count}`)))))) : null,
    h("h2", {}, "Needs more practice"),
    (() => {
      const weak = p.chapters.flatMap((c) => c.weak_sub_topics.map((w) => ({ ...w, chapter: c })));
      if (!weak.length) {
        return h("p", { class: "muted" }, played.length ? "Nothing weak right now. Well done! 🌟" : "Nothing to show until a round is played.");
      }
      return h("div", { class: "card" }, h("ul", {}, weak.map((w) =>
        h("li", {}, h("strong", {}, w.sub_topic), ` (${w.chapter.subject_name} ch ${w.chapter.chapter_no}): `,
          `${w.right} of ${w.seen} right last time`))));
    })(),
  ];
}

async function progressPage() {
  setNav("progress");
  const p = await api("/progress");
  show(h("h1", {}, "Progress"), progressView(p, (id) => `#/results/${id}`));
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

function loginPage(tab = "student") {
  setNav("");
  const isParent = tab === "parent";
  const status = h("p", { class: "field-error", role: "alert" });
  const go = h("button", { type: "submit" }, "Log in");
  const form = isParent
    ? h("form", { class: "card narrow", novalidate: true },
        h("h1", {}, "Parent login"),
        field("email", "Email", h("input", { id: "email", name: "email", type: "email", required: true, autocomplete: "username", maxlength: "254" })),
        field("password", "Password", pwInput("password", "current-password")),
        status,
        h("div", { class: "actions" }, go),
        h("p", { class: "small" }, h("a", { href: "#/forgot" }, "Forgot your password?")))
    : h("form", { class: "card narrow", novalidate: true },
        h("h1", {}, "Student login 🦉"),
        field("username", "Username", h("input", { id: "username", name: "username", required: true, autocomplete: "username", maxlength: "60", autocapitalize: "none" })),
        field("password", "Password", pwInput("password", "current-password")),
        status,
        h("div", { class: "actions" }, go),
        h("p", { class: "small muted" }, "Forgot your password? Ask a parent to set a new one."));
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    clearErrors(form);
    status.textContent = "";
    go.disabled = true;
    const body = Object.fromEntries(new FormData(form));
    try {
      me = await api(isParent ? "/session/parent" : "/session/child", { method: "POST", body });
      renderWho();
      location.hash = isParent ? "#/parent" : "#/";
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
  show(
    h("div", { class: "tabs", role: "tablist" },
      h("a", { href: "#/login", role: "tab", "aria-selected": String(!isParent), class: isParent ? "" : "active" }, "I'm a student"),
      h("a", { href: "#/login/parent", role: "tab", "aria-selected": String(isParent), class: isParent ? "active" : "" }, "I'm a parent")),
    form,
    h("p", {}, isParent ? "New here? " : "A parent needs to register first. ", h("a", { href: "#/register" }, "Register as a parent")));
  form.querySelector(isParent ? "#email" : "#username").focus();
}

async function registerPage() {
  setNav("");
  const status = h("p", { class: "field-error", role: "alert" });
  const save = h("button", { type: "submit" }, "Register");
  const health = await api("/health");

  const form = h("form", { class: "card", novalidate: true },
    health.email_configured ? null
      : h("p", { class: "error" }, "Email isn't set up yet, so the confirmation code can't be sent. See desktop/README.md, 'Email setup'."),
    h("div", { class: "grid2" },
      field("first_name", "First name", h("input", { id: "first_name", name: "first_name", required: true, maxlength: "50", autocomplete: "given-name" })),
      field("last_name", "Last name", h("input", { id: "last_name", name: "last_name", required: true, maxlength: "50", autocomplete: "family-name" }))),
    field("email", "Your email", h("input", { id: "email", name: "email", type: "email", required: true, maxlength: "254", autocomplete: "username" }),
      "We'll send a code to confirm it. It's your parent login name."),
    h("div", { class: "grid2" },
      field("password", "Choose a password", pwInput("password", "new-password"), "At least 8 characters."),
      field("password_confirm", "Type the password again", pwInput("password_confirm", "new-password"))),
    status,
    h("div", { class: "actions" }, save, h("a", { class: "button secondary", href: "#/login/parent" }, "Cancel")));

  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    clearErrors(form);
    status.textContent = "";
    save.disabled = true;
    const body = Object.fromEntries(new FormData(form));
    try {
      const r = await api("/parents", { method: "POST", body });
      location.hash = `#/verify/${encodeURIComponent(r.email)}`;
      return;
    } catch (err) {
      showFieldErrors(form, status, err);
    }
    save.disabled = false;
  });

  show(h("h1", {}, "Register as a parent"),
       h("p", { class: "muted" }, "You'll add your children (as many as you like) once your email is confirmed. They log in with a username and password you give them, so they don't need an email."),
       form,
       h("p", {}, "Already registered? ", h("a", { href: "#/login/parent" }, "Parent login")));
  form.querySelector("#first_name").focus();
}

// A 6-digit code box with Resend. `onSubmit(code)` does the work and throws on failure.
function codeForm({ email, title, intro, button, onSubmit, resend, extra = [], back = ["#/login/parent", "Back to log in"] }) {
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
    h("p", { class: "small" }, resendBtn, " · ", h("a", { href: back[0] }, back[1])));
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
      location.hash = "#/parent";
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
    h("p", { class: "muted" }, "Parents: type your email and we'll send a code to choose a new password. (Students: ask a parent to set a new one.)"),
    field("email", "Email", h("input", { id: "email", name: "email", type: "email", required: true, maxlength: "254", autocomplete: "username" })),
    status,
    h("div", { class: "actions" }, go, h("a", { class: "button secondary", href: "#/login/parent" }, "Cancel")));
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
      location.hash = "#/login/parent";
    },
    resend: () => api("/password/forgot", { method: "POST", body: { email } }),
  });
  show(form);
  code.focus();
}

// ---- parent area ----------------------------------------------------------------------------

const childLabel = (c) => `Grade ${c.grade}${c.section ? "-" + c.section : ""}`;

function backupsCard() {
  const list = h("div");
  const draw = (files) => list.replaceChildren(files.length
    ? h("ul", { class: "small" }, files.slice(0, 5).map((b) =>
        h("li", {}, h("a", { href: `/api/parent/backups/${encodeURIComponent(b.name)}` }, b.name),
          ` (${Math.max(1, Math.round(b.bytes / 1024))} KB)`)))
    : h("p", { class: "muted small" }, "No backups yet."));
  const now = async (ev) => {
    ev.target.disabled = true;
    try {
      const b = await api("/parent/backups", { method: "POST" });
      draw(await api("/parent/backups"));
      location.href = `/api/parent/backups/${encodeURIComponent(b.name)}`;
    } catch (err) { list.replaceChildren(h("p", { class: "error" }, err.message)); }
    ev.target.disabled = false;
  };
  api("/parent/backups").then(draw).catch((err) => list.replaceChildren(h("p", { class: "error" }, err.message)));
  return h("div", { class: "card" },
    h("p", { class: "small" }, "Everyone's progress and logins are in one file on this Mac. Make a backup now and then, and copy it somewhere safe (iCloud Drive, a USB stick). Backups contain every account, so keep them private."),
    h("button", { onclick: now }, "Back up now"),
    h("h3", { class: "small" }, "Recent backups"),
    list);
}

async function parentHome() {
  setNav("family");
  const children = await api("/parent/children");
  const p = me.profile;
  show(
    h("h1", {}, `Hi ${p.first_name}! 👋`),
    h("p", { class: "muted" }, "Your children and how they're doing. To keep their practice private, this area locks after 20 minutes without use."),
    h("h2", {}, children.length > 1 ? "Your children" : "Your child"),
    children.length ? children.map((c) => h("div", { class: "card chapter" },
      h("div", {},
        h("h3", {}, `${c.first_name} ${c.last_name}`),
        h("div", { class: "muted small" }, `${childLabel(c)} · ${c.school} · username: ${c.username || "not set"}`),
        h("div", { class: "small" }, c.latest_round
          ? `Latest: ${c.latest_round.percent}% in ${c.latest_round.chapter_title} · ${c.days_practised} day${c.days_practised === 1 ? "" : "s"} practised`
          : c.answers ? `${c.answers} answer${c.answers === 1 ? "" : "s"} so far, round not finished yet`
          : "Hasn't practised yet"),
        c.has_password ? null : h("div", { class: "small", style: "color:var(--bad)" }, "No login yet: set a username and password.")),
      h("a", { class: "button", href: `#/parent/child/${c.id}` }, "View progress")))
      : h("p", { class: "muted" }, "No children yet."),
    h("p", {}, h("a", { class: "button", href: "#/parent/add" }, "+ Add a child")),
    h("h2", {}, "Backup"),
    backupsCard(),
    h("h2", {}, "Your account"),
    h("div", { class: "card" },
      h("p", { class: "small" }, `${p.first_name} ${p.last_name} · ${p.email}`),
      h("a", { class: "button secondary", href: "#/parent/profile" }, "Edit my name")));
}

async function childPage(childId) {
  setNav("family");
  const p = await api(`/parent/children/${childId}/progress`);
  const c = p.child;
  show(
    h("p", {}, h("a", { href: "#/parent" }, "← My family")),
    h("h1", {}, `${c.first_name} ${c.last_name}`),
    h("p", { class: "muted" }, `${childLabel(c)} · ${c.school} · ${c.board_name} · username: ${c.username || "not set"}`),
    c.has_password ? null : h("p", { class: "error" }, "No login yet: choose a username and password so they can log in."),
    h("div", { class: "actions" },
      h("a", { class: "button secondary", href: `#/parent/child/${childId}/edit` }, "Edit details"),
      h("a", { class: c.has_password ? "button secondary" : "button", href: `#/parent/child/${childId}/login` }, c.has_password ? "Change username or password" : "Set up their login"),
      h("a", { class: "button danger", href: `#/parent/child/${childId}/remove` }, "Remove child")),
    progressView(p, (id) => `#/parent/child/${childId}/round/${id}`));
}

// Add a child (childId null) or edit one's details.
async function childFormPage(childId) {
  setNav("family");
  const editing = childId !== null;
  const existing = editing ? (await api("/parent/children")).find((c) => c.id === childId) : null;
  if (editing && !existing) { location.hash = "#/parent"; return; }
  const val = (k) => (existing && existing[k] !== null && existing[k] !== undefined ? existing[k] : "");
  const select = (name, options, attrs = {}) => h("select", { id: name, name, ...attrs },
    h("option", { value: "" }, "Choose…"),
    options.map(([v, t]) => h("option", { value: v, selected: String(val(name)) === v ? true : null }, t)));
  const text = (name, attrs = {}) => h("input", { id: name, name, value: val(name), ...attrs });
  const grades = Array.from({ length: 12 }, (_, i) => [String(i + 1), `Grade ${i + 1}`]);
  const today = new Date().toISOString().slice(0, 10);
  const status = h("p", { class: "field-error", role: "alert" });
  const save = h("button", { type: "submit" }, editing ? "Save changes" : "Add child");

  const form = h("form", { class: "card", novalidate: true },
    h("div", { class: "grid2" },
      field("first_name", "First name", text("first_name", { required: true, maxlength: "50" })),
      field("last_name", "Last name", text("last_name", { required: true, maxlength: "50" }))),
    field("school", "School", text("school", { required: true, maxlength: "120" })),
    h("div", { class: "grid3" },
      field("board", "Board", select("board", [["CBSE", "CBSE"], ["ICSE", "ICSE"], ["STATE", "State board"], ["OTHER", "Other"]], { required: true })),
      field("grade", "Grade", select("grade", grades, { required: true })),
      field("section", "Section", text("section", { maxlength: "10", placeholder: "e.g. B" }))),
    field("date_of_birth", "Date of birth", text("date_of_birth", { type: "date", max: today })),
    editing ? null : h("div", {},
      h("h2", {}, "Their login"),
      h("p", { class: "muted small" }, "They log in with this username and password, not an email, so they don't need one. You can change both later."),
      h("div", { class: "grid2" },
        field("username", "Username", h("input", { id: "username", name: "username", required: true, maxlength: "20", autocapitalize: "none", autocomplete: "off" }), "3 to 20 letters or numbers. It must be unique on this Mac."),
        h("div")),
      h("div", { class: "grid2" },
        field("password", "Password", pwInput("password", "new-password"), "At least 6 characters."),
        field("password_confirm", "Type it again", pwInput("password_confirm", "new-password")))),
    status,
    h("div", { class: "actions" }, save,
      h("a", { class: "button secondary", href: editing ? `#/parent/child/${childId}` : "#/parent" }, "Cancel")));

  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    clearErrors(form);
    status.textContent = "";
    save.disabled = true;
    const body = Object.fromEntries(new FormData(form));
    try {
      const c = editing
        ? await api(`/parent/children/${childId}`, { method: "PATCH", body })
        : await api("/parent/children", { method: "POST", body });
      flash = editing ? "Saved." : `${c.first_name} is added. They can log in as "${c.username}".`;
      location.hash = `#/parent/child/${c.id}`;
      return;
    } catch (err) { showFieldErrors(form, status, err); }
    save.disabled = false;
  });

  show(h("p", {}, h("a", { href: editing ? `#/parent/child/${childId}` : "#/parent" }, "← Back")),
       h("h1", {}, editing ? `Edit ${existing.first_name}` : "Add a child"),
       form);
  form.querySelector("#first_name").focus();
}

async function childLoginPage(childId) {
  setNav("family");
  const c = (await api("/parent/children")).find((x) => x.id === childId);
  if (!c) { location.hash = "#/parent"; return; }
  const status = h("p", { class: "field-error", role: "alert" });
  const save = h("button", { type: "submit" }, "Save login");
  const form = h("form", { class: "card narrow", novalidate: true },
    h("p", { class: "muted small" }, `${c.first_name} will be logged out everywhere and must use the new login.`),
    field("username", "Username", h("input", { id: "username", name: "username", value: c.username || "", required: true, maxlength: "20", autocapitalize: "none", autocomplete: "off" })),
    field("password", "New password", pwInput("password", "new-password"), "At least 6 characters."),
    field("password_confirm", "Type it again", pwInput("password_confirm", "new-password")),
    h("hr"),
    field("parent_password", "Your own password", pwInput("parent_password", "current-password"), "To make sure it's you."),
    status,
    h("div", { class: "actions" }, save, h("a", { class: "button secondary", href: `#/parent/child/${childId}` }, "Cancel")));
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    clearErrors(form);
    status.textContent = "";
    save.disabled = true;
    const body = Object.fromEntries(new FormData(form));
    try {
      await api(`/parent/children/${childId}/login`, { method: "POST", body });
      flash = `${c.first_name}'s login is updated.`;
      location.hash = `#/parent/child/${childId}`;
      return;
    } catch (err) { showFieldErrors(form, status, err); }
    save.disabled = false;
  });
  show(h("p", {}, h("a", { href: `#/parent/child/${childId}` }, "← Back")),
       h("h1", {}, `${c.first_name}'s login`), form);
  form.querySelector("#password").focus();
}

function parentProfilePage() {
  setNav("family");
  const p = me.profile;
  const status = h("p", { class: "field-error", role: "alert" });
  const save = h("button", { type: "submit" }, "Save");
  const form = h("form", { class: "card narrow", novalidate: true },
    field("first_name", "First name", h("input", { id: "first_name", name: "first_name", value: p.first_name, required: true, maxlength: "50" })),
    field("last_name", "Last name", h("input", { id: "last_name", name: "last_name", value: p.last_name, required: true, maxlength: "50" })),
    status,
    h("div", { class: "actions" }, save, h("a", { class: "button secondary", href: "#/parent" }, "Cancel")));
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    clearErrors(form);
    status.textContent = "";
    save.disabled = true;
    try {
      me = await api("/parent/profile", { method: "PATCH", body: Object.fromEntries(new FormData(form)) });
      renderWho();
      flash = "Saved.";
      location.hash = "#/parent";
      return;
    } catch (err) { showFieldErrors(form, status, err); }
    save.disabled = false;
  });
  show(h("p", {}, h("a", { href: "#/parent" }, "← Back")), h("h1", {}, "Your account"), form,
       h("h2", {}, "Login email"),
       h("div", { class: "card narrow" },
         h("p", {}, p.email),
         p.pending_email ? h("p", { class: "small muted" }, `A change to ${p.pending_email} is waiting for its code.`) : null,
         h("a", { class: "button secondary", href: "#/parent/email" }, p.pending_email ? "Finish changing email" : "Change email")));
  form.querySelector("#first_name").focus();
}

// Change the parent's login email: ask for the new address and the password, then type the code
// that was sent to the new address. The old email keeps working until the code is typed.
function parentEmailPage() {
  setNav("family");
  const p = me.profile;
  if (p.pending_email) { emailCodeStep(p.pending_email); return; }
  const status = h("p", { class: "field-error", role: "alert" });
  const go = h("button", { type: "submit" }, "Send me a code");
  const form = h("form", { class: "card narrow", novalidate: true },
    h("p", { class: "muted small" }, `Your login email is ${p.email}. We'll send a code to the new address; the old one keeps working until you type it.`),
    field("email", "New email", h("input", { id: "email", name: "email", type: "email", required: true, maxlength: "254", autocomplete: "off" })),
    field("password", "Your password", pwInput("password", "current-password"), "To make sure it's you."),
    status,
    h("div", { class: "actions" }, go, h("a", { class: "button secondary", href: "#/parent/profile" }, "Cancel")));
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    clearErrors(form);
    status.textContent = "";
    go.disabled = true;
    try {
      me = await api("/parent/email/change", { method: "POST", body: Object.fromEntries(new FormData(form)) });
      renderWho();
      emailCodeStep(me.profile.pending_email);
      return;
    } catch (err) { showFieldErrors(form, status, err); }
    go.disabled = false;
  });
  show(h("p", {}, h("a", { href: "#/parent/profile" }, "← Back")), h("h1", {}, "Change your email"), form);
  form.querySelector("#email").focus();
}

function emailCodeStep(newEmail) {
  const { form, code } = codeForm({
    email: newEmail,
    title: "Check your new email 📬",
    intro: `We sent a 6-digit code to ${newEmail}. Type it here to finish the change. It works for 15 minutes.`,
    button: "Change my email",
    back: ["#/parent/profile", "Cancel"],
    onSubmit: async (value) => {
      me = await api("/parent/email/confirm", { method: "POST", body: { code: value } });
      renderWho();
      flash = `Your login email is now ${me.profile.email}. Other devices have been logged out.`;
      location.hash = "#/parent";
    },
    resend: async () => {
      // Asking again needs the password again, so send them back to the first step.
      location.hash = "#/parent/profile";
    },
  });
  show(h("p", {}, h("a", { href: "#/parent/profile" }, "← Back")), form);
  code.focus();
}

// Remove a child and everything they did. The parent types their password and the child's first
// name; the app saves a backup first.
async function childRemovePage(childId) {
  setNav("family");
  const c = (await api("/parent/children")).find((x) => x.id === childId);
  if (!c) { location.hash = "#/parent"; return; }
  const status = h("p", { class: "field-error", role: "alert" });
  const go = h("button", { type: "submit", class: "danger" }, "Remove permanently");
  const form = h("form", { class: "card narrow", novalidate: true },
    h("p", {}, `This removes ${c.first_name}'s login, every round they've played and all their answers. `,
      "It can't be undone from the app, but a full backup is saved first."),
    field("confirm_name", `Type ${c.first_name}'s first name`, h("input", { id: "confirm_name", name: "confirm_name", required: true, maxlength: "100", autocomplete: "off" })),
    field("parent_password", "Your own password", pwInput("parent_password", "current-password"), "To make sure it's you."),
    status,
    h("div", { class: "actions" }, go, h("a", { class: "button secondary", href: `#/parent/child/${childId}` }, "Keep them")));
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    clearErrors(form);
    status.textContent = "";
    go.disabled = true;
    try {
      const r = await api(`/parent/children/${childId}/delete`, { method: "POST", body: Object.fromEntries(new FormData(form)) });
      flash = `${c.first_name} was removed. A backup from just before is saved as ${r.backup}.`;
      location.hash = "#/parent";
      return;
    } catch (err) { showFieldErrors(form, status, err); }
    go.disabled = false;
  });
  show(h("p", {}, h("a", { href: `#/parent/child/${childId}` }, "← Back")),
       h("h1", {}, `Remove ${c.first_name}?`), form);
  form.querySelector("#confirm_name").focus();
}

// ---- router ---------------------------------------------------------------------------------

let flash = null; // a one-time message shown on the next page
const OPEN_PAGES = new Set(["login", "register", "verify", "forgot", "reset"]);

function showFlash() {
  if (flash) { app.prepend(h("p", { class: "ok", role: "status" }, flash)); flash = null; }
}

async function route() {
  onKeys(null);
  const [, page, a, b, c, d] = location.hash.split("/");
  try {
    if (OPEN_PAGES.has(page)) {
      const arg = a ? decodeURIComponent(a) : "";
      if (page === "login") loginPage(arg === "parent" ? "parent" : "student");
      else if (page === "register") await registerPage();
      else if (page === "forgot") forgotPage();
      else if (!arg) { location.hash = "#/login"; return; }
      else if (page === "verify") verifyPage(arg);
      else resetPage(arg);
      showFlash();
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

    if (me.role === "parent") {
      if (page !== "parent") { location.hash = "#/parent"; return; }
      if (a === "add") await childFormPage(null);
      else if (a === "profile") parentProfilePage();
      else if (a === "email") parentEmailPage();
      else if (a === "child" && b) {
        const id = Number(b);
        if (c === "edit") await childFormPage(id);
        else if (c === "login") await childLoginPage(id);
        else if (c === "remove") await childRemovePage(id);
        else if (c === "round" && d) await resultsPage(Number(d), id);
        else await childPage(id);
      } else await parentHome();
      showFlash();
      return;
    }

    // a student: the parent area is not for them
    if (page === "parent") { location.hash = "#/"; return; }
    if (page === "play" && b === undefined && a) await resumePage(Number(a));
    else if (page === "results" && a) await resultsPage(Number(a));
    else if (page === "progress") await progressPage();
    else await homePage();
  } catch (err) {
    if (err.status === 401) {  // never logged in, or the session ended (a parent's locks after 20 idle minutes)
      const wasParent = me !== null && me.role === "parent";
      if (wasParent) flash = "For safety, the parent area locks after 20 minutes without use. Please log in again.";
      me = null;
      renderWho();
      location.hash = wasParent ? "#/login/parent" : "#/login";
      return;
    }
    showError(err);
  }
}

window.addEventListener("hashchange", route);
renderWho();
route();
