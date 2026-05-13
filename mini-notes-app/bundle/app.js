/**
 * Mini Notes App — Bundle controller
 *
 * Connects to Anna via AnnaAppRuntime SDK.
 * Uses anna.tools.invoke to call the notes-summarizer Executa tool.
 */

const TOOL_ID = "tool-mini-notes-summarizer-00000001";
const TOOL_METHOD = "summarize";

const $ = (sel) => document.querySelector(sel);

const els = {
  noteInput: $("#note-input"),
  addBtn: $("#add-btn"),
  notesList: $("#notes-list"),
  noteCount: $("#note-count"),
  summarizeBtn: $("#summarize-btn"),
  summaryBox: $("#summary-box"),
  connStatus: $("#conn-status"),
};

let anna = null;
let notes = [];

// ---------------------------------------------------------------------------
// Bootstrap
// ---------------------------------------------------------------------------

async function init() {
  bindUi();
  renderNotes();

  try {
    if (typeof AnnaAppRuntime === "undefined") {
      throw new Error("AnnaAppRuntime SDK not loaded");
    }
    anna = await AnnaAppRuntime.connect();
    setConn(true);
  } catch (e) {
    setConn(false);
    console.warn("[mini-notes] running standalone:", e?.message || e);
  }
}

// ---------------------------------------------------------------------------
// Note management
// ---------------------------------------------------------------------------

function addNote() {
  const text = els.noteInput.value.trim();
  if (!text) return;

  notes.push({
    id: Date.now(),
    text: text,
    createdAt: new Date(),
  });

  els.noteInput.value = "";
  renderNotes();
}

function deleteNote(id) {
  notes = notes.filter((n) => n.id !== id);
  renderNotes();
}

// ---------------------------------------------------------------------------
// Summarize via Executa tool
// ---------------------------------------------------------------------------

async function summarize() {
  if (notes.length === 0) {
    els.summaryBox.innerHTML = '<p class="muted">没有笔记可以总结。</p>';
    return;
  }

  els.summaryBox.classList.add("is-loading");
  els.summaryBox.innerHTML = '<p class="muted">正在生成总结...</p>';
  els.summarizeBtn.disabled = true;

  const noteTexts = notes.map((n) => n.text);

  try {
    let result;

    if (anna) {
      result = await anna.tools.invoke({
        tool_id: TOOL_ID,
        method: TOOL_METHOD,
        args: { notes: noteTexts },
      });
    } else {
      result = await invokeLocal(noteTexts);
    }

    const data = result?.data || result;
    els.summaryBox.innerHTML = `<p>${escapeHtml(data.summary)}</p>`;
  } catch (e) {
    els.summaryBox.innerHTML = `<p style="color:var(--danger)">总结失败: ${escapeHtml(e?.message || String(e))}</p>`;
  } finally {
    els.summaryBox.classList.remove("is-loading");
    els.summarizeBtn.disabled = false;
  }
}

async function invokeLocal(noteTexts) {
  const categories = {
    "开发": ["bug", "fix", "代码", "开发", "修复", "登录", "接口", "部署", "测试", "code", "dev"],
    "协作": ["沟通", "会议", "讨论", "协作", "客户", "follow", "sync", "meeting", "设计", "需求"],
    "内容准备": ["准备", "提纲", "workshop", "文档", "写", "整理", "内容", "方案", "ppt"],
  };

  const categorized = {};
  for (const note of noteTexts) {
    const lower = note.toLowerCase();
    let matched = false;
    for (const [cat, keywords] of Object.entries(categories)) {
      if (keywords.some((kw) => lower.includes(kw))) {
        categorized[cat] = (categorized[cat] || 0) + 1;
        matched = true;
        break;
      }
    }
    if (!matched) {
      categorized["其他"] = (categorized["其他"] || 0) + 1;
    }
  }

  const parts = Object.entries(categorized).map(([cat, count]) => `${cat}(${count}条)`);
  const summary = `当前共有 ${noteTexts.length} 条待处理事项，主要集中在${parts.join("、")}。`;

  return { data: { summary, count: noteTexts.length, categories: categorized } };
}

// ---------------------------------------------------------------------------
// Rendering
// ---------------------------------------------------------------------------

function renderNotes() {
  els.noteCount.textContent = `${notes.length} 条笔记`;

  if (notes.length === 0) {
    els.notesList.innerHTML =
      '<li class="notes-list__empty">暂无笔记，请在上方输入并保存。</li>';
    return;
  }

  els.notesList.innerHTML = "";
  notes.forEach((note, index) => {
    const li = document.createElement("li");
    li.className = "note-item";

    const indexSpan = document.createElement("span");
    indexSpan.className = "note-item__index";
    indexSpan.textContent = `#${index + 1}`;

    const content = document.createElement("span");
    content.className = "note-item__content";
    content.textContent = note.text;

    const meta = document.createElement("span");
    meta.className = "note-item__meta";

    const time = document.createElement("span");
    time.className = "note-item__time";
    time.textContent = note.createdAt.toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
    });

    const delBtn = document.createElement("button");
    delBtn.className = "btn btn--danger";
    delBtn.textContent = "删除";
    delBtn.type = "button";
    delBtn.addEventListener("click", () => deleteNote(note.id));

    meta.append(time, delBtn);
    li.append(indexSpan, content, meta);
    els.notesList.appendChild(li);
  });
}

// ---------------------------------------------------------------------------
// UI binding + utilities
// ---------------------------------------------------------------------------

function bindUi() {
  els.addBtn.addEventListener("click", addNote);
  els.noteInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") addNote();
  });
  els.summarizeBtn.addEventListener("click", summarize);
}

function setConn(on) {
  if (!els.connStatus) return;
  els.connStatus.classList.toggle("dot--off", !on);
  els.connStatus.classList.toggle("dot--on", !!on);
  els.connStatus.title = on ? "Connected to Anna" : "Standalone mode";
}

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str;
  return div.innerHTML;
}

document.addEventListener("DOMContentLoaded", init);
