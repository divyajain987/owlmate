// OwlMate local app. Plain JavaScript, no build step. Routes:
//   #/                 chapters to practise
//   #/play/<round>     answer questions one at a time
//   #/results/<round>  score and review
//   #/progress         progress per chapter, and backup
"use strict";

const app = document.getElementById("app");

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
  if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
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
    show(h("h1", {}, "No chapters yet"),
         h("p", { class: "muted" }, "Add question files to data/grade6/<subject>/chNN.json, then restart."));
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
  show(h("h1", {}, "What shall we practise today?"),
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

// ---- router ---------------------------------------------------------------------------------

async function route() {
  onKeys(null);
  const [, page, id] = location.hash.split("/");
  try {
    if (page === "play" && id) await resumePage(Number(id));
    else if (page === "results" && id) await resultsPage(Number(id));
    else if (page === "progress") await progressPage();
    else await homePage();
  } catch (err) { showError(err); }
}

window.addEventListener("hashchange", route);
route();
