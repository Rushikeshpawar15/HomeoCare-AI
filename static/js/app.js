const { useState, useEffect, useRef, useCallback } = React;
const ASSISTANT_NAME = "HomeoCare AI Assistant";
const API_URL = "/api/ask";
const HEALTH_URL = "/health";
const SUGGESTIONS = [
  "Which remedies are indicated for a common cold?",
  "List the key symptoms of Arsenicum album",
  "What remedies are used for fever with restlessness?",
  "Summarize the keynotes of Pulsatilla"
];
const fileName = (path = "") => path.split(/[\\/]/).pop().replace(/\.pdf$/i, "") || "Unknown source";
const pageLabel = (p) => /^\d+$/.test(String(p)) ? Number(p) + 1 : p;
const renderMarkdown = (text) => DOMPurify.sanitize(marked.parse(text || "", { breaks: true }));
async function authed(url, opts = {}) {
  const withToken = (t) => ({ ...opts, headers: { ...opts.headers || {}, ...t ? { "X-Admin-Token": t } : {} } });
  let saved = "";
  try {
    saved = sessionStorage.getItem("adminToken") || "";
  } catch (e) {
  }
  let res = await fetch(url, withToken(saved));
  if (res.status === 401) {
    const t = window.prompt("Enter the admin password to manage documents");
    if (!t) return res;
    try {
      sessionStorage.setItem("adminToken", t);
    } catch (e) {
    }
    res = await fetch(url, withToken(t));
  }
  return res;
}
const Icon = ({ d, size = 18 }) => /* @__PURE__ */ React.createElement(
  "svg",
  {
    width: size,
    height: size,
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: "2",
    strokeLinecap: "round",
    strokeLinejoin: "round",
    "aria-hidden": "true"
  },
  [].concat(d).map((p, i) => /* @__PURE__ */ React.createElement("path", { key: i, d: p }))
);
const ICONS = {
  book: ["M4 19.5A2.5 2.5 0 0 1 6.5 17H20", "M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"],
  send: ["M12 19V5", "M5 12l7-7 7 7"],
  plus: ["M12 5v14", "M5 12h14"],
  x: ["M18 6L6 18", "M6 6l12 12"],
  file: ["M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z", "M14 2v6h6"],
  upload: ["M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4", "M17 8l-5-5-5 5", "M12 3v12"],
  moon: "M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z",
  sun: ["M12 3v2", "M12 19v2", "M3 12h2", "M19 12h2", "M5.6 5.6l1.4 1.4", "M17 17l1.4 1.4", "M5.6 18.4L7 17", "M17 7l1.4-1.4", "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z"]
};
function Header({ status, theme, onToggleTheme, onReset, canReset, onDocs, docCount }) {
  const label = { ok: "Ready", bad: "Unavailable", pending: "Connecting" }[status];
  return /* @__PURE__ */ React.createElement("header", { className: "header" }, /* @__PURE__ */ React.createElement("div", { className: "brand" }, /* @__PURE__ */ React.createElement("div", { className: "logo" }, /* @__PURE__ */ React.createElement(Icon, { d: ICONS.book })), /* @__PURE__ */ React.createElement("div", null, /* @__PURE__ */ React.createElement("h1", null, ASSISTANT_NAME), /* @__PURE__ */ React.createElement("div", { className: "status" }, /* @__PURE__ */ React.createElement("span", { className: `dot ${status === "pending" ? "" : status}` }), label))), /* @__PURE__ */ React.createElement("div", { className: "actions" }, /* @__PURE__ */ React.createElement("button", { className: "btn", onClick: onDocs, "aria-label": "Manage documents" }, /* @__PURE__ */ React.createElement(Icon, { d: ICONS.file, size: 16 }), /* @__PURE__ */ React.createElement("span", { className: "label" }, "Documents", docCount != null ? ` (${docCount})` : "")), /* @__PURE__ */ React.createElement("button", { className: "btn", onClick: onReset, disabled: !canReset, "aria-label": "New chat" }, /* @__PURE__ */ React.createElement(Icon, { d: ICONS.plus, size: 16 }), /* @__PURE__ */ React.createElement("span", { className: "label" }, "New chat")), /* @__PURE__ */ React.createElement(
    "button",
    {
      className: "btn icon",
      onClick: onToggleTheme,
      "aria-label": theme === "dark" ? "Switch to light theme" : "Switch to dark theme"
    },
    /* @__PURE__ */ React.createElement(Icon, { d: theme === "dark" ? ICONS.sun : ICONS.moon, size: 16 })
  )));
}
function DocsPanel({ open, onClose, docs, busy, notice, onUpload, onRemove, maxMb }) {
  const inputRef = useRef(null);
  const [drag, setDrag] = useState(false);
  if (!open) return null;
  const pick = (files) => {
    if (files && files.length) onUpload(files);
  };
  return /* @__PURE__ */ React.createElement("div", { className: "overlay", onClick: onClose }, /* @__PURE__ */ React.createElement("aside", { className: "drawer", role: "dialog", "aria-label": "Documents", onClick: (e) => e.stopPropagation() }, /* @__PURE__ */ React.createElement("div", { className: "drawer-head" }, /* @__PURE__ */ React.createElement("h2", null, "Documents"), /* @__PURE__ */ React.createElement("button", { className: "btn icon", onClick: onClose, "aria-label": "Close" }, /* @__PURE__ */ React.createElement(Icon, { d: ICONS.x, size: 16 }))), /* @__PURE__ */ React.createElement(
    "div",
    {
      className: `drop ${drag ? "drag" : ""}`,
      onDragOver: (e) => {
        e.preventDefault();
        setDrag(true);
      },
      onDragLeave: () => setDrag(false),
      onDrop: (e) => {
        e.preventDefault();
        setDrag(false);
        pick(e.dataTransfer.files);
      }
    },
    /* @__PURE__ */ React.createElement(Icon, { d: ICONS.upload, size: 22 }),
    /* @__PURE__ */ React.createElement("p", null, "Drop files here to add them"),
    /* @__PURE__ */ React.createElement("p", { className: "hint" }, "PDF, DOCX, TXT or MD", maxMb ? `, up to ${maxMb} MB per upload` : ""),
    /* @__PURE__ */ React.createElement("button", { className: "btn", onClick: () => inputRef.current.click(), disabled: busy }, busy ? "Indexing" : "Choose files"),
    /* @__PURE__ */ React.createElement(
      "input",
      {
        ref: inputRef,
        type: "file",
        multiple: true,
        hidden: true,
        accept: ".pdf,.docx,.txt,.md",
        onChange: (e) => {
          pick(e.target.files);
          e.target.value = "";
        }
      }
    )
  ), notice && /* @__PURE__ */ React.createElement("p", { className: `notice ${notice.kind}`, role: "status" }, notice.text), /* @__PURE__ */ React.createElement("ul", { className: "doclist" }, docs === null && /* @__PURE__ */ React.createElement("li", { className: "hint" }, "Loading documents"), docs && docs.length === 0 && /* @__PURE__ */ React.createElement("li", { className: "hint" }, "No documents yet. Add one above to start asking questions."), docs && docs.map((d) => /* @__PURE__ */ React.createElement("li", { key: d.name }, /* @__PURE__ */ React.createElement(Icon, { d: ICONS.file, size: 16 }), /* @__PURE__ */ React.createElement("span", { className: "docname", title: d.name }, d.name), /* @__PURE__ */ React.createElement("span", { className: "hint" }, d.chunks, " sections"), /* @__PURE__ */ React.createElement("button", { className: "tool", onClick: () => onRemove(d.name), disabled: busy, "aria-label": `Remove ${d.name}` }, "Remove"))))));
}
function EmptyState({ onPick }) {
  return /* @__PURE__ */ React.createElement("section", { className: "empty" }, /* @__PURE__ */ React.createElement("h2", null, "Welcome to ", ASSISTANT_NAME), /* @__PURE__ */ React.createElement("p", null, "Ask about remedies, symptoms and keynotes in plain language. Answers come only from your clinic\u2019s reference books and notes, with the pages they were found on."), /* @__PURE__ */ React.createElement("div", { className: "suggest" }, SUGGESTIONS.map((s) => /* @__PURE__ */ React.createElement("button", { key: s, onClick: () => onPick(s) }, s))));
}
function Sources({ sources }) {
  if (!(sources == null ? void 0 : sources.length)) return null;
  return /* @__PURE__ */ React.createElement("div", { className: "sources" }, /* @__PURE__ */ React.createElement("span", null, "Found in"), sources.map((s, i) => /* @__PURE__ */ React.createElement("span", { className: "chip", key: i, title: s.source }, /* @__PURE__ */ React.createElement("span", null, fileName(s.source)), /* @__PURE__ */ React.createElement("span", { className: "pg" }, "p. ", pageLabel(s.page)))));
}
function BotMessage({ msg, onRetry }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(msg.text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch (e) {
    }
  };
  return /* @__PURE__ */ React.createElement("div", { className: "msg-bot" }, /* @__PURE__ */ React.createElement("div", { className: "logo" }, /* @__PURE__ */ React.createElement(Icon, { d: ICONS.book, size: 16 })), /* @__PURE__ */ React.createElement("div", { className: "msg-body" }, msg.error ? /* @__PURE__ */ React.createElement("div", { className: "error", role: "alert" }, msg.text, /* @__PURE__ */ React.createElement("div", null, /* @__PURE__ */ React.createElement("button", { className: "btn", onClick: onRetry }, "Try again"))) : /* @__PURE__ */ React.createElement(React.Fragment, null, /* @__PURE__ */ React.createElement("div", { className: "prose", dangerouslySetInnerHTML: { __html: renderMarkdown(msg.text) } }), /* @__PURE__ */ React.createElement(Sources, { sources: msg.sources }), /* @__PURE__ */ React.createElement("div", { className: "tools" }, /* @__PURE__ */ React.createElement("button", { className: "tool", onClick: copy }, copied ? "Copied" : "Copy answer")))));
}
function Typing() {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setSlow(true), 8e3);
    return () => clearTimeout(t);
  }, []);
  return /* @__PURE__ */ React.createElement("div", { className: "msg-bot", "aria-live": "polite" }, /* @__PURE__ */ React.createElement("div", { className: "logo" }, /* @__PURE__ */ React.createElement(Icon, { d: ICONS.book, size: 16 })), /* @__PURE__ */ React.createElement("div", { className: "msg-body" }, /* @__PURE__ */ React.createElement("div", { className: "typing", role: "status", "aria-label": "Finding an answer" }, /* @__PURE__ */ React.createElement("i", null), /* @__PURE__ */ React.createElement("i", null), /* @__PURE__ */ React.createElement("i", null)), slow && /* @__PURE__ */ React.createElement("p", { className: "hint" }, "Still working. The first question after a restart loads the search model and can take up to a minute.")));
}
function Composer({ onSend, busy }) {
  const [value, setValue] = useState("");
  const ref = useRef(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = Math.min(el.scrollHeight, 160) + "px";
  }, [value]);
  const submit = () => {
    const q = value.trim();
    if (!q || busy) return;
    onSend(q);
    setValue("");
  };
  return /* @__PURE__ */ React.createElement("div", { className: "composer" }, /* @__PURE__ */ React.createElement("div", { className: "composer-box" }, /* @__PURE__ */ React.createElement(
    "textarea",
    {
      ref,
      rows: 1,
      value,
      autoFocus: true,
      placeholder: "Ask about remedies, symptoms or materia medica",
      "aria-label": "Your question",
      onChange: (e) => setValue(e.target.value),
      onKeyDown: (e) => {
        if (e.key === "Enter" && !e.shiftKey) {
          e.preventDefault();
          submit();
        }
      }
    }
  ), /* @__PURE__ */ React.createElement("button", { className: "send", onClick: submit, disabled: busy || !value.trim(), "aria-label": "Send question" }, /* @__PURE__ */ React.createElement(Icon, { d: ICONS.send }))), /* @__PURE__ */ React.createElement("p", { className: "footnote" }, "Answers come from your indexed reference books. Always verify with the cited pages before prescribing."));
}
function App() {
  const [messages, setMessages] = useState([]);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("pending");
  const [theme, setTheme] = useState(() => {
    const saved = document.documentElement.dataset.theme;
    if (saved) return saved;
    return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  });
  const endRef = useRef(null);
  const lastQuestion = useRef("");
  const [docsOpen, setDocsOpen] = useState(false);
  const [docs, setDocs] = useState(null);
  const [upBusy, setUpBusy] = useState(false);
  const [notice, setNotice] = useState(null);
  const [maxMb, setMaxMb] = useState(null);
  const loadDocs = useCallback(async () => {
    try {
      const r = await fetch("/api/documents");
      const d = await r.json();
      setDocs(d.documents || []);
      if (d.max_mb) setMaxMb(d.max_mb);
    } catch (e) {
      setDocs([]);
    }
  }, []);
  useEffect(() => {
    loadDocs();
  }, [loadDocs]);
  const upload = async (files) => {
    const list = Array.from(files);
    setUpBusy(true);
    setNotice({ kind: "info", text: `Indexing ${list.length} file${list.length > 1 ? "s" : ""}. Large PDFs can take a minute.` });
    const fd = new FormData();
    list.forEach((f) => fd.append("files", f));
    try {
      const res = await authed("/api/upload", { method: "POST", body: fd });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error || `Upload failed (${res.status})`);
      setDocs(data.documents);
      const failed = data.results.filter((r) => !r.ok);
      const ok = data.results.length - failed.length;
      setNotice(failed.length ? { kind: "error", text: `${ok} added. ${failed.map((f) => `${f.name}: ${f.error}`).join(" ")}` } : { kind: "ok", text: `${ok} file${ok > 1 ? "s" : ""} added. You can ask about ${ok > 1 ? "them" : "it"} now.` });
    } catch (e) {
      setNotice({ kind: "error", text: e instanceof TypeError ? "Can't reach the server." : e.message });
    } finally {
      setUpBusy(false);
    }
  };
  const removeDoc = async (name) => {
    if (!window.confirm(`Remove ${name}? It will no longer be used to answer questions.`)) return;
    setUpBusy(true);
    try {
      const res = await authed(`/api/documents/${encodeURIComponent(name)}`, { method: "DELETE" });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error || `Remove failed (${res.status})`);
      setDocs(data.documents);
      setNotice({ kind: "ok", text: `${name} removed.` });
    } catch (e) {
      setNotice({ kind: "error", text: e.message });
    } finally {
      setUpBusy(false);
    }
  };
  useEffect(() => {
    fetch(HEALTH_URL).then((r) => setStatus(r.ok ? "ok" : "bad")).catch(() => setStatus("bad"));
  }, []);
  useEffect(() => {
    var _a;
    (_a = endRef.current) == null ? void 0 : _a.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, busy]);
  const toggleTheme = () => {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem("theme", next);
    } catch (e) {
    }
  };
  const ask = useCallback(async (question, { retry = false } = {}) => {
    lastQuestion.current = question;
    setBusy(true);
    setMessages((m) => {
      const base = retry ? m.filter((x, i) => !(i === m.length - 1 && x.error)) : [...m, { role: "user", text: question }];
      return base;
    });
    try {
      const res = await fetch(API_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question })
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || data.error) throw new Error(data.error || `Request failed (${res.status})`);
      setStatus("ok");
      setMessages((m) => [...m, { role: "bot", text: data.answer, sources: data.sources }]);
    } catch (err) {
      const offline = err instanceof TypeError;
      setMessages((m) => [...m, {
        role: "bot",
        error: true,
        text: offline ? "Can't reach the server. Check your connection and try again." : err.message
      }]);
    } finally {
      setBusy(false);
    }
  }, []);
  return /* @__PURE__ */ React.createElement("div", { className: "app" }, /* @__PURE__ */ React.createElement(
    Header,
    {
      status,
      theme,
      onToggleTheme: toggleTheme,
      onReset: () => setMessages([]),
      canReset: messages.length > 0 && !busy,
      onDocs: () => setDocsOpen(true),
      docCount: docs ? docs.length : null
    }
  ), /* @__PURE__ */ React.createElement(
    DocsPanel,
    {
      open: docsOpen,
      onClose: () => setDocsOpen(false),
      docs,
      busy: upBusy,
      notice,
      onUpload: upload,
      onRemove: removeDoc,
      maxMb
    }
  ), /* @__PURE__ */ React.createElement("main", { className: "thread" }, messages.length === 0 ? /* @__PURE__ */ React.createElement(EmptyState, { onPick: ask }) : /* @__PURE__ */ React.createElement("div", { className: "thread-inner" }, messages.map(
    (m, i) => m.role === "user" ? /* @__PURE__ */ React.createElement("div", { className: "msg-user", key: i }, /* @__PURE__ */ React.createElement("div", { className: "bubble" }, m.text)) : /* @__PURE__ */ React.createElement(BotMessage, { key: i, msg: m, onRetry: () => ask(lastQuestion.current, { retry: true }) })
  ), busy && /* @__PURE__ */ React.createElement(Typing, null), /* @__PURE__ */ React.createElement("div", { ref: endRef }))), /* @__PURE__ */ React.createElement(Composer, { onSend: ask, busy }));
}
ReactDOM.createRoot(document.getElementById("root")).render(/* @__PURE__ */ React.createElement(App, null));