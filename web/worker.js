// A module worker that runs CYBERHEIST inside Pyodide. The page sends typed lines through shared memory, so the
// game's ordinary blocking input() works; output and save files are posted back to the page.
import { loadPyodide } from "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/pyodide.mjs";

const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
const HOME = "/home/pyodide";
const SAVE_DIR = HOME + "/.cyberheist";
const decoder = new TextDecoder();
let control, data, py, lastSaved = new Map();

function post(type, extra) { postMessage(Object.assign({ type }, extra)); }

// Every file under the save folder, as {path: Uint8Array}.
function readTree(dir, out) {
  for (const name of py.FS.readdir(dir)) {
    if (name === "." || name === "..") continue;
    const path = dir + "/" + name;
    const st = py.FS.stat(path);
    if (py.FS.isDir(st.mode)) readTree(path, out);
    else out[path] = { stat: st.mtime.valueOf() + ":" + st.size, path };
  }
  return out;
}

// Called whenever the game waits for input, so the save is consistent: send changed files.
function syncSaves() {
  const now = readTree(SAVE_DIR, {});
  const changed = {}, removed = [];
  for (const [path, info] of Object.entries(now)) {
    if (lastSaved.get(path) !== info.stat) changed[path.slice(SAVE_DIR.length + 1)] = py.FS.readFile(path);
  }
  for (const path of lastSaved.keys()) if (!(path in now)) removed.push(path.slice(SAVE_DIR.length + 1));
  lastSaved = new Map(Object.entries(now).map(([p, i]) => [p, i.stat]));
  if (Object.keys(changed).length || removed.length) post("save", { changed, removed });
}

function readLine() {
  syncSaves();
  Atomics.store(control, 0, 0);              // reset before telling the page, so no reply is lost
  post("waiting");
  Atomics.wait(control, 0, 0);               // the page stores 1 here once a line is ready
  const length = Atomics.load(control, 1);
  if (length < 0) return undefined;          // end of input
  return decoder.decode(data.slice(0, length)) + "\n";
}

self.onmessage = async (event) => {
  const msg = event.data;
  if (msg.type !== "start") return;
  control = new Int32Array(msg.control);
  data = new Uint8Array(msg.data);
  try {
    post("status", { text: "Starting Python" });
    py = await loadPyodide({ indexURL: PYODIDE, env: { HOME, COLUMNS: "80", LINES: "30" } });
    post("status", { text: "Unpacking the game" });
    const game = await (await fetch("cyberheist.zip")).arrayBuffer();
    py.unpackArchive(game, "zip", { extractDir: HOME + "/game" });
    py.FS.mkdirTree(SAVE_DIR);
    for (const [name, bytes] of Object.entries(msg.files || {})) {
      const path = SAVE_DIR + "/" + name;
      py.FS.mkdirTree(path.slice(0, path.lastIndexOf("/")));
      py.FS.writeFile(path, bytes);
    }
    for (const [path, bytes] of Object.entries(msg.extra || {})) {   // e.g. a recorded run to watch
      if (!path.startsWith(HOME + "/upload/")) continue;
      py.FS.mkdirTree(path.slice(0, path.lastIndexOf("/")));
      py.FS.writeFile(path, bytes);
    }
    lastSaved = new Map(Object.entries(readTree(SAVE_DIR, {})).map(([p, i]) => [p, i.stat]));
    py.setStdout({ write: (buf) => { post("out", { bytes: buf.slice() }); return buf.length; }, isatty: true });
    py.setStderr({ write: (buf) => { post("out", { bytes: buf.slice() }); return buf.length; }, isatty: true });
    py.setStdin({ stdin: readLine, isatty: true });
    py.setInterruptBuffer(new Uint8Array(msg.interrupt));
    post("ready");
    const code = py.runPython(`
import sys
sys.path.insert(0, "${HOME}/game")
from cyberheist.main import main
try:
    code = main(${JSON.stringify(msg.args || [])})
except KeyboardInterrupt:
    code = 130
except SystemExit as exc:
    code = exc.code if isinstance(exc.code, int) else 0
code`);
    syncSaves();
    post("exit", { code });
  } catch (err) {
    try { syncSaves(); } catch (_) { /* nothing more to save */ }
    post("error", { text: String(err && err.message || err) });
  }
};
