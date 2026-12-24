// The page side of the browser build: the terminal, line editing, saves in IndexedDB,
// links that open a run, on-screen keys, replays, and the worker that runs the game.
"use strict";
(() => {
  const COLS = 80, ROWS = 30, MAX_LINE = 4096;
  const MAX_SAVE = 50 * 1024 * 1024, MAX_RUN = 5 * 1024 * 1024;
  const UPLOAD_DIR = "/home/pyodide/upload/";
  // Where an uploaded file goes in the game's file system: its own name, made safe.
  function uploadPath(name) {
    return UPLOAD_DIR + ((name || "").replace(/[^\w.-]/g, "_").replace(/^\.+/, "").slice(-80) || "run.json");
  }
  const $ = (id) => document.getElementById(id);
  const statusBox = $("status"), statusText = $("status-text"), notice = $("notice");
  const encoder = new TextEncoder();

  function setStatus(text, state) {
    statusText.textContent = text;
    statusBox.dataset.state = state || "loading";
  }
  function showNotice(text) { notice.textContent = text; notice.hidden = !text; }

  // ---- Cross-origin isolation (needed for SharedArrayBuffer) ------------------------------
  // sw.js adds the headers, and also keeps a copy of everything so the page works offline.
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
  navigator.serviceWorker.register("sw.js").catch(() => {});   // picks up updates to the worker

  // ---- Links that open a run: ?seed=46, ?daily, ?daily=2026-12-01, ?weekly, ?training -----
  function linkStart(params) {
    const seed = params.get("seed"), daily = params.get("daily");
    if (seed !== null) return /^[1-9]\d{0,8}$/.test(seed) ? ["g " + seed, "gauntlet seed " + seed] : null;
    if (daily !== null) {
      if (daily === "") return ["d", "today's daily"];
      return /^\d{4}-\d{2}-\d{2}$/.test(daily) ? ["d " + daily, "the daily from " + daily] : null;
    }
    if (params.has("weekly")) return ["w", "this week's gauntlet"];
    if (params.has("training")) return ["t", "the training range"];
    return null;
  }
  const params = new URLSearchParams(location.search);
  const link = linkStart(params);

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
  const srBox = $("sr");
  srBox.checked = params.has("sr") || localStorage.getItem("ch-sr") === "1";
  const term = new Terminal({
    cols: COLS, rows: ROWS, convertEol: true, cursorBlink: !reduced, scrollback: 2000,
    screenReaderMode: srBox.checked,
    fontFamily: getComputedStyle(document.body).getPropertyValue("--mono"),
    theme: { background: "#061208", foreground: "#d6f5dc", cursor: "#39e27a", selectionBackground: "#1d5a2e" },
  });
  term.open($("terminal"));

  // Fit 80 columns into the available width by choosing the font size.
  const probe = document.createElement("canvas").getContext("2d");
  function fit() {
    probe.font = "100px " + term.options.fontFamily;
    const ratio = probe.measureText("M").width / 100 || 0.6;
    const width = document.querySelector(".screen").clientWidth - 24;
    const size = Math.max(7, Math.min(17, Math.floor(width / (COLS * ratio) * 10) / 10));
    if (term.options.fontSize !== size) term.options.fontSize = size;
    if (size < 10 && notice.hidden) showNotice("This screen is narrow, so the text is small. The on-screen keys below help on a phone.");
  }
  addEventListener("resize", fit);
  fit();

  // Shown at once, while Python downloads, so the page is never a blank box.
  function splash() {
    term.write("\x1b[1;32m  >_ CYBERHEIST\x1b[0m\r\n");
    term.write("\x1b[2m  The terminal break-in. Booting the deck...\x1b[0m\r\n\r\n");
  }
  function splashLine(text) { if (!running) term.write("\x1b[32m  > \x1b[0m" + text + "\r\n"); }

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

  // args: extra command-line arguments; extra: files to put in the worker, {absolute path: bytes}.
  async function start(args, extra) {
    if (worker) worker.terminate();
    term.reset();
    term.options.screenReaderMode = srBox.checked;
    ended = false; waiting = false; running = false; line = ""; queue.length = 0;
    control = new Int32Array(new SharedArrayBuffer(8));
    data = new Uint8Array(new SharedArrayBuffer(MAX_LINE));
    interrupt = new Uint8Array(new SharedArrayBuffer(1));
    splash();
    const loading = "Loading Python (about 12 MB the first time, cached after that)";
    setStatus(loading);
    splashLine(loading);
    worker = new Worker("worker.js", { type: "module" });
    worker.onmessage = (event) => {
      const msg = event.data;
      if (msg.type === "status") { setStatus(msg.text); splashLine(msg.text); }
      else if (msg.type === "ready") {
        term.reset(); running = true;
        setStatus("Running. Click the terminal to type.", "ready");
        if (!keysShown()) term.focus();
      }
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
    const all = (args || []).concat(srBox.checked ? ["--screen-reader"] : []);
    worker.postMessage({ type: "start", control: control.buffer, data: data.buffer, interrupt: interrupt.buffer,
                         files, extra: extra || {}, args: all });
  }

  // One handler for typed keys, pasted text and the on-screen keys.
  function handleInput(input) {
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
  }
  term.onData(handleInput);

  // Share cards: the game asks for a copy with OSC 52 ("ESC ] 52 ; c ; base64 ST"). Copy the
  // text with the browser's clipboard. If the browser refuses, the card stays on screen to select.
  term.parser.registerOscHandler(52, (data) => {
    const b64 = data.slice(data.indexOf(";") + 1);
    try {
      const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
      const text = new TextDecoder().decode(bytes);
      const done = () => showNotice("Copied. Paste it anywhere.");
      const refused = () => showNotice("The browser didn't allow copying. Select the card and copy it yourself.");
      // Older copy command: some browsers allow it right after a key press when writeText is refused.
      const fallback = () => {
        const box = document.createElement("textarea");
        box.value = text;
        box.setAttribute("readonly", "");
        box.style.position = "fixed";
        box.style.opacity = "0";
        document.body.appendChild(box);
        box.select();
        let ok = false;
        try { ok = document.execCommand("copy"); } catch (_) { ok = false; }
        box.remove();
        term.focus();
        if (ok) done(); else refused();
      };
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, fallback);
      else fallback();
    } catch (e) { showNotice("Couldn't copy that. Select the card and copy it yourself."); }
    return true;
  });

  // The game rings the terminal bell on alarms when Sound is on in its SETTINGS. Browsers have
  // no bell, so play a short, quiet two-tone blip. Audio starts only after a key press or tap.
  let audio = null;
  term.onBell(() => {
    try {
      audio = audio || new AudioContext();
      if (audio.state === "suspended") audio.resume();
      const now = audio.currentTime, gain = audio.createGain(), osc = audio.createOscillator();
      osc.type = "square";
      osc.frequency.setValueAtTime(880, now);
      osc.frequency.setValueAtTime(660, now + 0.07);
      gain.gain.setValueAtTime(0.0001, now);
      gain.gain.exponentialRampToValueAtTime(0.06, now + 0.01);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.16);
      osc.connect(gain).connect(audio.destination);
      osc.start(now);
      osc.stop(now + 0.17);
    } catch (e) { /* no audio here: stay silent */ }
  });

  // ---- On-screen keys (shown by default on touch screens) ---------------------------------
  const keys = $("keys"), toggleKeys = $("toggle-keys");
  function keysShown() { return !keys.hidden; }
  function showKeys(on) {
    keys.hidden = !on;
    toggleKeys.setAttribute("aria-pressed", String(on));
    localStorage.setItem("ch-keys", on ? "1" : "0");
  }
  const savedKeys = localStorage.getItem("ch-keys");
  showKeys(savedKeys === null ? matchMedia("(pointer: coarse)").matches : savedKeys === "1");
  toggleKeys.addEventListener("click", () => showKeys(!keysShown()));
  keys.addEventListener("mousedown", (event) => event.preventDefault());   // keep focus where it is
  keys.addEventListener("click", (event) => {
    const button = event.target.closest("button");
    if (!button) return;
    if (button.dataset.key === "type") { term.focus(); return; }
    const send = button.dataset.send;
    handleInput(send === "hint" ? "hint\r" : send);
  });

  // ---- Buttons ----------------------------------------------------------------------------
  $("restart").addEventListener("click", () => start());
  srBox.addEventListener("change", () => {
    localStorage.setItem("ch-sr", srBox.checked ? "1" : "0");
    showNotice(srBox.checked ? "Screen reader mode is on: plain text, no frames or animation. The game restarted to apply it; your progress is kept."
                             : "Screen reader mode is off. The game restarted to apply it; your progress is kept.");
    start();
  });
  $("download").addEventListener("click", async () => {
    const files = await loadFiles().catch(() => ({}));
    if (!files["save.db"]) { showNotice("There's no save yet. Play for a moment first."); return; }
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([files["save.db"]], { type: "application/vnd.sqlite3" }));
    a.download = "cyberheist-save.db";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  });

  // Load a save.db from the terminal version (or one downloaded here earlier).
  const saveInput = $("save-file");
  $("load").addEventListener("click", () => saveInput.click());
  saveInput.addEventListener("change", async () => {
    const file = saveInput.files[0];
    saveInput.value = "";
    if (!file) return;
    if (file.size > MAX_SAVE) { showNotice("That file is too big to be a CYBERHEIST save."); return; }
    const bytes = new Uint8Array(await file.arrayBuffer());
    if (new TextDecoder().decode(bytes.slice(0, 16)) !== "SQLite format 3\0") {
      showNotice("That isn't a save file. Look for save.db in the .cyberheist folder in your home folder.");
      return;
    }
    const files = await loadFiles().catch(() => ({}));
    if (files["save.db"] && !confirm("Replace the progress saved in this browser with " + file.name + "? This can't be undone.")) return;
    if (worker) worker.terminate();
    await store("readwrite", (s) => { s.put(bytes, "save.db"); s.delete("save.db-journal"); });
    showNotice("Loaded " + file.name + ". The game checks it as it starts.");
    start();
  });

  // Watch a recorded run: the last one from this browser, or a file.
  $("watch-last").addEventListener("click", async () => {
    const files = await loadFiles().catch(() => ({}));
    if (!Object.keys(files).some((name) => name.startsWith("replays/"))) {
      showNotice("No recorded runs in this browser yet. Play a mission, daily or gauntlet run first.");
      return;
    }
    showNotice("Playing back your last run. Restart returns to the game.");
    start(["--replay", "last"]);
  });
  // Read a recorded run the player chose; null (with a notice) if it isn't one.
  async function readRun(file) {
    if (!file) return null;
    if (file.size > MAX_RUN) { showNotice("That file is too big to be a recorded run."); return null; }
    const text = await file.text();
    let run = null;
    try { run = JSON.parse(text); } catch (_) { /* reported below */ }
    if (!run || !Array.isArray(run.inputs) || !run.kind) {
      showNotice("That isn't a CYBERHEIST recording. Recorded runs are the .json files in ~/.cyberheist/replays.");
      return null;
    }
    return { run, bytes: encoder.encode(text) };
  }
  async function watchFile(file) {
    const got = await readRun(file);
    if (!got) return;
    showNotice("Playing back " + file.name + ". Restart returns to the game.");
    const path = uploadPath(file.name);
    start(["--replay", path], { [path]: got.bytes });
  }
  async function raceFile(file) {
    const got = await readRun(file);
    if (!got) return;
    if (got.run.kind !== "daily") { showNotice("Only daily runs can be raced. That one is a " + got.run.kind + " run."); return; }
    showNotice("Racing " + file.name + ". The game explains if it can't be raced.");
    const path = uploadPath(file.name);
    start(["--ghost", path], { [path]: got.bytes });
  }
  // A mission file (.toml, see docs/mission-format.md): played on its own, with nothing saved.
  const MAX_MISSION = 256 * 1024;
  async function playMission(file) {
    if (!file) return;
    if (!/\.toml$/i.test(file.name)) { showNotice("Mission files end in .toml. See the mission format guide."); return; }
    if (file.size > MAX_MISSION) { showNotice("That file is too big to be a mission."); return; }
    showNotice("Playtesting " + file.name + ". Nothing is saved. Restart returns to the game.");
    const path = uploadPath(file.name);
    start(["--play-mission", path], { [path]: new Uint8Array(await file.arrayBuffer()) });
  }
  const missionInput = $("mission-input");
  $("mission-file").addEventListener("click", () => missionInput.click());
  missionInput.addEventListener("change", () => { const f = missionInput.files[0]; missionInput.value = ""; playMission(f); });
  const ghostInput = $("ghost-file");
  $("race-file").addEventListener("click", () => ghostInput.click());
  ghostInput.addEventListener("change", () => { const f = ghostInput.files[0]; ghostInput.value = ""; raceFile(f); });
  const runInput = $("run-file");
  $("watch-file").addEventListener("click", () => runInput.click());
  runInput.addEventListener("change", () => { const f = runInput.files[0]; runInput.value = ""; watchFile(f); });
  const screen = document.querySelector(".screen");
  screen.addEventListener("dragover", (event) => {
    if (![...event.dataTransfer.types].includes("Files")) return;
    event.preventDefault();
    screen.classList.add("dropping");
  });
  screen.addEventListener("dragleave", () => screen.classList.remove("dropping"));
  screen.addEventListener("drop", (event) => {
    event.preventDefault();
    screen.classList.remove("dropping");
    const file = event.dataTransfer.files[0];
    if (file && /\.toml$/i.test(file.name)) playMission(file); else watchFile(file);
  });

  $("wipe").addEventListener("click", async () => {
    if (!confirm("Delete your CYBERHEIST progress saved in this browser? This can't be undone.")) return;
    if (worker) worker.terminate();
    await store("readwrite", (s) => s.clear());
    showNotice("Browser save deleted.");
    start();
  });

  // ---- Go ---------------------------------------------------------------------------------
  if (link) {
    showNotice("This link opens " + link[1] + ". Register or log in as usual and it starts straight away.");
    start(["--start", link[0]]);
  } else {
    if (params.has("seed") || params.has("daily")) showNotice("That link's seed or date doesn't look right, so the game opened normally.");
    start();
  }
})();
