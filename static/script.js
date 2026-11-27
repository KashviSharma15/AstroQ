(() => {
  "use strict";

  const $ = (sel) => document.querySelector(sel);
  const views = { home: $("#view-home"), generate: $("#view-generate"), results: $("#view-results") };

  const HINTS = {
    Beginner: "Example: What is a satellite?",
    Intermediate: "Example: How does a geostationary satellite maintain its position?",
    Advanced: "Example: What factors influence orbital decay?",
  };
  const TYPE_LABEL = { mcq: "Multiple choice", short: "Short answer" };

  const form = $("#gen-form");
  const topicSelect = $("#topic-select");
  const topicCustom = $("#topic-custom");
  const topicError = $("#topic-error");
  const statusBox = $("#status");
  const cardsBox = $("#cards");

  let lastParams = null;   // settings used for the current quiz
  let lastQuestions = [];  // questions currently on screen
  let requestId = 0;       // ignore stale responses

  /* ---------- navigation ---------- */
  function showView(name) {
    Object.entries(views).forEach(([key, el]) => { el.hidden = key !== name; });
    window.scrollTo({ top: 0 });
  }
  document.querySelectorAll("[data-go]").forEach((el) => {
    el.addEventListener("click", (e) => { e.preventDefault(); showView(el.dataset.go); });
  });

  /* ---------- form ---------- */
  const checked = (name) => form.querySelector(`input[name="${name}"]:checked`).value;

  function updateHint() { $("#difficulty-hint").textContent = HINTS[checked("difficulty")]; }
  form.querySelectorAll('input[name="difficulty"]').forEach((r) => r.addEventListener("change", updateHint));
  updateHint();

  topicSelect.addEventListener("change", () => {
    const custom = topicSelect.value === "__custom";
    topicCustom.hidden = !custom;
    if (custom) topicCustom.focus();
    clearTopicError();
  });
  topicCustom.addEventListener("input", clearTopicError);

  function currentTopic() {
    return (topicSelect.value === "__custom" ? topicCustom.value : topicSelect.value).trim().replace(/\s+/g, " ");
  }
  function clearTopicError() {
    topicError.hidden = true;
    topicSelect.classList.remove("invalid");
    topicCustom.classList.remove("invalid");
  }
  function showTopicError(msg) {
    topicError.textContent = msg;
    topicError.hidden = false;
    (topicSelect.value === "__custom" ? topicCustom : topicSelect).classList.add("invalid");
  }

  function resetAll() {
    form.reset();
    topicCustom.hidden = true;
    clearTopicError();
    updateHint();
    lastParams = null;
    lastQuestions = [];
    requestId++;
    cardsBox.replaceChildren();
    statusBox.hidden = true;
    showView("generate");
  }
  $("#reset-form").addEventListener("click", resetAll);
  $("#reset-results").addEventListener("click", resetAll);

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const topic = currentTopic();
    if (topic.length < 2) {
      showTopicError(topicSelect.value === "__custom" ? "Type a topic to continue." : "Choose a topic to continue.");
      return;
    }
    lastParams = {
      topic,
      difficulty: checked("difficulty"),
      count: Number(checked("count")),
      qtype: checked("qtype"),
    };
    generate(false);
  });

  $("#regen").addEventListener("click", () => { if (lastParams) generate(true); });

  /* ---------- API ---------- */
  async function generate(isRegenerate) {
    const myId = ++requestId;
    const p = lastParams;
    const avoid = isRegenerate ? lastQuestions.map((q) => q.question) : [];

    $("#res-meta").textContent = `${p.difficulty} · ${p.count} questions`;
    $("#res-title").textContent = p.topic;
    cardsBox.replaceChildren();
    showLoading(p);
    $("#regen").disabled = true;
    showView("results");

    try {
      const res = await fetch("/api/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...p, avoid }),
      });
      let data = {};
      try { data = await res.json(); } catch (_) { /* non-JSON response */ }
      if (myId !== requestId) return;
      if (!res.ok) throw new Error(data.error || "Something went wrong. Please try again.");
      if (!Array.isArray(data.questions) || !data.questions.length) throw new Error("No questions came back. Please try again.");

      lastQuestions = data.questions;
      statusBox.hidden = true;
      renderCards(data.questions);
    } catch (err) {
      if (myId !== requestId) return;
      const msg = err instanceof TypeError ? "Could not reach the AstroQ server. Is it still running?" : err.message;
      showError(msg);
    } finally {
      if (myId === requestId) $("#regen").disabled = false;
    }
  }

  /* ---------- status ---------- */
  function showLoading(p) {
    statusBox.className = "status";
    statusBox.replaceChildren();
    const wrap = el("div", "loader");
    wrap.append(el("i"), el("span", "", `Writing ${p.count} ${p.difficulty.toLowerCase()} questions on ${p.topic}…`));
    statusBox.append(wrap);
    statusBox.hidden = false;
  }
  function showError(msg) {
    statusBox.className = "status error";
    statusBox.replaceChildren();
    statusBox.append(el("strong", "", "Couldn’t generate questions"), el("p", "", msg));
    const row = el("div");
    const retry = el("button", "btn btn-secondary", "Try again");
    retry.type = "button";
    retry.addEventListener("click", () => generate(false));
    const back = el("button", "btn btn-ghost", "Change settings");
    back.type = "button";
    back.addEventListener("click", () => showView("generate"));
    row.append(retry, " ", back);
    statusBox.append(row);
    statusBox.hidden = false;
  }

  /* ---------- rendering (textContent only, so AI text can never inject HTML) ---------- */
  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function renderCards(questions) {
    const frag = document.createDocumentFragment();
    questions.forEach((q, i) => frag.append(q.type === "mcq" ? mcqCard(q, i, questions.length) : shortCard(q, i, questions.length)));
    cardsBox.replaceChildren(frag);
  }

  function cardShell(q, i, total) {
    const card = el("article", "card");
    const top = el("div", "card-top");
    top.append(el("span", "", `Question ${i + 1} of ${total}`), el("span", "tag", TYPE_LABEL[q.type]));
    card.append(top, el("h3", "q-text", q.question));
    return card;
  }

  function explanationLine(text) {
    if (!text) return null;
    const p = el("p", "exp");
    p.append(el("span", "exp-label", "Why: "), document.createTextNode(text));
    return p;
  }

  function mcqCard(q, i, total) {
    const card = cardShell(q, i, total);
    const list = el("ul", "options");
    let selected = -1;
    const buttons = q.options.map((text, idx) => {
      const li = el("li");
      const b = el("button", "opt");
      b.type = "button";
      b.setAttribute("aria-pressed", "false");
      b.append(el("b", "", "ABCD"[idx]), el("span", "", text));
      b.addEventListener("click", () => {
        selected = idx;
        buttons.forEach((x, n) => x.setAttribute("aria-pressed", String(n === idx)));
        check.disabled = false;
      });
      li.append(b);
      list.append(li);
      return b;
    });

    const check = el("button", "btn btn-secondary", "Check answer");
    check.type = "button";
    check.disabled = true;
    check.addEventListener("click", () => {
      if (selected < 0) return;
      buttons.forEach((b, n) => {
        b.disabled = true;
        if (n === q.answer_index) b.classList.add("correct");
        else if (n === selected) b.classList.add("wrong");
      });
      check.remove();
      const right = selected === q.answer_index;
      const box = el("div", right ? "answer-box" : "answer-box miss");
      box.setAttribute("role", "status");
      box.append(el("p", "verdict", right ? "Correct." : `Not quite. The answer is ${"ABCD"[q.answer_index]}: ${q.options[q.answer_index]}`));
      const ex = explanationLine(q.explanation);
      if (ex) box.append(ex);
      card.append(box);
    });

    card.append(list, check);
    return card;
  }

  function shortCard(q, i, total) {
    const card = cardShell(q, i, total);
    const input = el("textarea");
    input.placeholder = "Write your answer here (optional), then show the expected answer.";
    input.setAttribute("aria-label", `Your answer to question ${i + 1}`);
    const show = el("button", "btn btn-secondary", "Show answer");
    show.type = "button";
    show.addEventListener("click", () => {
      show.remove();
      const box = el("div", "answer-box");
      box.setAttribute("role", "status");
      const v = el("p", "verdict");
      v.append(el("span", "exp-label", "Expected answer: "), document.createTextNode(q.answer));
      box.append(v);
      const ex = explanationLine(q.explanation);
      if (ex) box.append(ex);
      card.append(box);
    });
    card.append(input, show);
    return card;
  }
})();
