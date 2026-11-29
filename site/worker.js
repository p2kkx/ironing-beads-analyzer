// Runs beads.py (unchanged) in Python/WebAssembly (Pyodide), off the main thread.
importScripts("https://cdn.jsdelivr.net/pyodide/v0.26.4/full/pyodide.js");

let ready;
async function init() {
  const status = (m) => postMessage({ type: "status", text: m });
  status("Loading Python runtime…");
  const py = await loadPyodide();
  status("Loading NumPy and Pillow…");
  await py.loadPackage(["numpy", "pillow"]);
  status("Loading analyzer…");
  const [code, regular, bold] = await Promise.all([
    fetch("beads.py").then((r) => r.text()),
    fetch("fonts/DejaVuSans.ttf").then((r) => r.arrayBuffer()),
    fetch("fonts/DejaVuSans-Bold.ttf").then((r) => r.arrayBuffer()),
  ]);
  py.FS.mkdirTree("/usr/share/fonts/truetype/dejavu");
  py.FS.writeFile("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", new Uint8Array(regular));
  py.FS.writeFile("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", new Uint8Array(bold));
  py.FS.writeFile("/home/pyodide/beads.py", code);
  py.runPython("import sys; sys.path.insert(0, '/home/pyodide'); import beads");
  return py;
}

function collect(py, listing) {
  const files = {};
  for (const line of listing.split("\n")) {
    const [k, path] = line.split("=");
    files[k] = { name: path.split("/").pop(), bytes: py.FS.readFile(path) };
  }
  return files;
}

// Re-create PNG / CSV / .irb from an edited .irb text.
async function doExport({ reqId, name, irb, board }) {
  try {
    ready = ready || init();
    const py = await ready;
    py.FS.mkdirTree(`/work/${reqId}/in`);
    py.FS.mkdirTree(`/work/${reqId}/out`);
    py.FS.writeFile(`/work/${reqId}/in/${name}`, irb);
    py.globals.set("args", py.toPy({ path: `/work/${reqId}/in/${name}`, out: `/work/${reqId}/out`, board }));
    const listing = py.runPython(`
a = args.to_py() if hasattr(args, "to_py") else args
files = beads.export_irb(a["path"], a["out"], a["board"])
"\\n".join(f"{k}={v}" for k, v in files.items())
`);
    postMessage({ type: "exported", reqId, files: collect(py, listing) });
  } catch (err) {
    postMessage({ type: "export-error", reqId, message: String(err.message || err).split("\n").filter(Boolean).pop() });
  }
}

onmessage = async (e) => {
  if (e.data.type === "export") return doExport(e.data);
  const { id, name, bytes, pitch, colors, board, hexagonal } = e.data;
  try {
    ready = ready || init();
    const py = await ready;
    postMessage({ type: "status", text: `Analyzing ${name}…` });
    const dir = `/work/${id}`;
    py.FS.mkdirTree(dir);
    py.FS.writeFile(`${dir}/${name}`, new Uint8Array(bytes));
    py.globals.set("args", py.toPy({ path: `${dir}/${name}`, out: dir, pitch, colors, board, hexagonal }));
    const summary = py.runPython(`
a = args.to_py() if hasattr(args, "to_py") else args
summary, files = beads.process(a["path"], a["out"], a["pitch"], a["colors"], a["board"], a["hexagonal"])
"\\n".join(summary) + "\\n\\u0000" + "\\n".join(f"{k}={v}" for k, v in files.items())
`);
    const [text, fileList] = summary.split("\n\u0000");
    const files = collect(py, fileList);
    postMessage({ type: "result", id, name, summary: text, files, board });
  } catch (err) {
    postMessage({ type: "error", id, name, message: String(err.message || err).split("\n").filter(Boolean).pop() });
  }
};
