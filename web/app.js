// The page side of the browser build: the terminal, line editing, saves in IndexedDB,
// and the worker that runs the game.
"use strict";
(() => {
  const COLS = 80, ROWS = 30, MAX_LINE = 4096;
  const statusBox = document.getElementById("status");
  const statusText = document.getElementById("status-text");
  const notice = document.getElementById("notice");
  const encoder = new TextEncoder();

  function setStatus(text, state) {
    statusText.textContent = text;
    statusBox.dataset.state = state || "loading";
  }
  function showNotice(text) { notice.textContent = text; notice.hidden = !text; }

  // ---- Cross-origin isolation (needed for SharedArrayBuffer) ------------------------------
  if (!self.crossOriginIsolated) {
    if ("serviceWorker" in navigator && !sessionStorage.getItem("ch-reloaded")) {
      setStatus("Preparing the page (one-time setup)");
      navigator.serviceWorker.register("sw.js").then(() => navigator.serviceWorker.ready).then(() => {
        sessionStorage.setItem("ch-reloaded", "1");
        location.reload();
      }, (err) => setStatus("This browser blocked the setup the game needs: " + err.message, "error"));
    } else {
      setStatus("This browser can't run the game here (it needs SharedArrayBuffer). Try a current Chrome, Edge, Firefox or Safari, or install it with pipx.", "error");
    }
    return;
  }
  sessionStorage.removeItem("ch-reloaded");

  // ---- Saves: files kept in IndexedDB, keyed by their path under ~/.cyberheist -----------
  const dbReady = new Promise((resolve, reject) => {
    const req = indexedDB.open("cyberheist", 1);
    req.onupgradeneeded = () => req.result.createObjectStore("files");
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
  async function store(mode, fn) {
    const db = await dbReady;
    return new Promise((resolve, reject) => {
      const tx = db.transaction("files", mode);
      const result = fn(tx.objectStore("files"));
      tx.oncomplete = () => resolve(result && result.result);
      tx.onerror = () => reject(tx.error);
    });
  }
  async function loadFiles() {
    const db = await dbReady;
    return new Promise((resolve, reject) => {
      const files = {};
      const req = db.transaction("files").objectStore("files").openCursor();
      req.onsuccess = () => {
        const cursor = req.result;
        if (!cursor) return resolve(files);
        files[cursor.key] = cursor.value;
        cursor.continue();
      };
      req.onerror = () => reject(req.error);
    });
  }
  function saveFiles(changed, removed) {
    return store("readwrite", (s) => {
      for (const [name, bytes] of Object.entries(changed)) s.put(bytes, name);
      for (const name of removed) s.delete(name);
    }).catch((err) => showNotice("Couldn't save progress in this browser: " + err.message));
  }

  // ---- Terminal ---------------------------------------------------------------------------
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const term = new Terminal({
    cols: COLS, rows: ROWS, convertEol: true, cursorBlink: !reduced, scrollback: 2000,
    fontFamily: getComputedStyle(document.body).getPropertyValue("--mono"),
    theme: { background: "#061208", foreground: "#d6f5dc", cursor: "#39e27a", selectionBackground: "#1d5a2e" },
  });
  term.open(document.getElementById("terminal"));

  // Fit 80 columns into the available width by choosing the font size.
  const probe = document.createElement("canvas").getContext("2d");
  function fit() {
    probe.font = "100px " + term.options.fontFamily;
    const ratio = probe.measureText("M").width / 100 || 0.6;
    const width = document.querySelector(".screen").clientWidth - 24;
    const size = Math.max(7, Math.min(17, Math.floor(width / (COLS * ratio) * 10) / 10));
    if (term.options.fontSize !== size) term.options.fontSize = size;
    showNotice(size < 10 ? "This screen is narrow, so the text is small. The game is easiest with a keyboard and a wider screen." : "");
  }
  addEventListener("resize", fit);
  fit();

  // ---- The worker and the line it is waiting for ------------------------------------------
  let worker = null, control, data, interrupt, waiting = false, running = false, ended = false;
  let line = "";
  const queue = [];

  function deliver(text) {
    const bytes = encoder.encode(text).slice(0, MAX_LINE);
    data.set(bytes);
    Atomics.store(control, 1, bytes.length);
    Atomics.store(control, 0, 1);
    Atomics.notify(control, 0);
    waiting = false;
  }

  async function start() {
    if (worker) worker.terminate();
    term.reset();
    ended = false; waiting = false; running = false; line = ""; queue.length = 0;
    control = new Int32Array(new SharedArrayBuffer(8));
    data = new Uint8Array(new SharedArrayBuffer(MAX_LINE));
    interrupt = new Uint8Array(new SharedArrayBuffer(1));
    setStatus("Loading Python (about 12 MB the first time, cached after that)");
    worker = new Worker("worker.js", { type: "module" });
    worker.onmessage = (event) => {
      const msg = event.data;
      if (msg.type === "status") setStatus(msg.text);
      else if (msg.type === "ready") { running = true; setStatus("Running. Click the terminal to type.", "ready"); term.focus(); }
      else if (msg.type === "out") term.write(msg.bytes);
      else if (msg.type === "save") saveFiles(msg.changed, msg.removed);
      else if (msg.type === "waiting") {
        waiting = true;
        if (queue.length) deliver(queue.shift());
      } else if (msg.type === "exit") {
        running = false; ended = true;
        setStatus("The game has closed. Press Enter in the terminal or Restart to play again.", "ready");
        term.write("\r\n\x1b[2m[ session ended: press Enter to start again ]\x1b[0m\r\n");
      } else if (msg.type === "error") {
        running = false; ended = true;
        setStatus("Something went wrong: " + msg.text, "error");
      }
    };
    worker.onerror = (event) => setStatus("Something went wrong: " + event.message, "error");
    let files = {};
    try { files = await loadFiles(); } catch (err) { showNotice("Saves are unavailable in this browser, so progress won't be kept."); }
    worker.postMessage({ type: "start", control: control.buffer, data: data.buffer, interrupt: interrupt.buffer, files });
  }

  term.onData((input) => {
    if (ended) { if (/[\r\n]/.test(input)) start(); return; }
    if (!running) return;
    for (let i = 0; i < input.length; i++) {
      const ch = input[i];
      if (ch === "\x1b") {                           // arrow keys and other escape sequences
        const rest = input.slice(i).match(/^\x1b(\[[0-9;]*[A-Za-z~]|O.)?/);
        i += rest ? rest[0].length - 1 : 0;
      } else if (ch === "\r" || ch === "\n") {     // Enter, or a line break in pasted text
        if (ch === "\n" && input[i - 1] === "\r") continue;
        term.write("\r\n");
        if (waiting) deliver(line); else queue.push(line);
        line = "";
      } else if (ch === "\x7f" || ch === "\b") {
        if (line) { line = [...line].slice(0, -1).join(""); term.write("\b \b"); }
      } else if (ch === "\x03") {                    // Ctrl+C: interrupt, like a real terminal
        term.write("^C\r\n"); line = "";
        Atomics.store(interrupt, 0, 2);
        if (waiting) deliver("");
      } else if (ch >= " ") {
        line += ch; term.write(ch);
      }
    }
  });

  document.getElementById("restart").addEventListener("click", () => start());
  document.getElementById("download").addEventListener("click", async () => {
    const files = await loadFiles().catch(() => ({}));
    if (!files["save.db"]) { showNotice("There's no save yet. Play for a moment first."); return; }
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([files["save.db"]], { type: "application/vnd.sqlite3" }));
    link.download = "cyberheist-save.db";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  });
  document.getElementById("wipe").addEventListener("click", async () => {
    if (!confirm("Delete your CYBERHEIST progress saved in this browser? This can't be undone.")) return;
    if (worker) worker.terminate();
    await store("readwrite", (s) => s.clear());
    showNotice("Browser save deleted.");
    start();
  });

  start();
})();
