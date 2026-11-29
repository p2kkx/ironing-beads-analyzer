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
    fetch("beads.py", { cache: "no-cache" }).then((r) => r.text()),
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

// Find the grid of an image: the prepared (cut, straightened) image as PNG plus the grid parameters.
async function doGrid({ id, name, bytes, pitch, hexagonal }) {
  try {
    ready = ready || init();
    const py = await ready;
    postMessage({ type: "status", text: `Looking for the grid of ${name}…` });
    const dir = `/work/${id}`;
    py.FS.mkdirTree(dir);
    py.FS.writeFile(`${dir}/${name}`, new Uint8Array(bytes));
    py.globals.set("args", py.toPy({ path: `${dir}/${name}`, png: `${dir}/prepared.png`, pitch, hexagonal }));
    const grid = py.runPython(`
import json
a = args.to_py() if hasattr(args, "to_py") else args
json.dumps(beads.grid_preview(a["path"], a["png"], a["pitch"], a["hexagonal"]))
`);
    postMessage({ type: "grid", id, name, grid: JSON.parse(grid), png: py.FS.readFile(`${dir}/prepared.png`) });
  } catch (err) {
    postMessage({ type: "error", id, name, message: String(err.message || err).split("\n").filter(Boolean).pop() });
  }
}

// True-size PDF of an .irb text (one bead = mm millimeters).
async function doPdf({ reqId, name, irb, board, mm }) {
  try {
    ready = ready || init();
    const py = await ready;
    py.FS.mkdirTree(`/work/${reqId}/in`);
    py.FS.mkdirTree(`/work/${reqId}/out`);
    const out = `/work/${reqId}/out/${name.replace(/\.irb$/, "")}_${mm === 5 ? "midi" : "mini"}.pdf`;
    py.FS.writeFile(`/work/${reqId}/in/${name}`, irb);
    py.globals.set("args", py.toPy({ path: `/work/${reqId}/in/${name}`, out, board, mm }));
    py.runPython(`
a = args.to_py() if hasattr(args, "to_py") else args
beads.export_pdf(a["path"], a["out"], a["mm"], a["board"])
`);
    postMessage({ type: "exported", reqId, files: { pdf: { name: out.split("/").pop(), bytes: py.FS.readFile(out) } } });
  } catch (err) {
    postMessage({ type: "export-error", reqId, message: String(err.message || err).split("\n").filter(Boolean).pop() });
  }
}

// Live preview: quick analysis of the prepared image with the current grid settings.
async function doPreview({ id, seq, grid, hexagonal, colors }) {
  try {
    ready = ready || init();
    const py = await ready;
    py.globals.set("args", py.toPy({ png: `/work/${id}/prepared.png`, grid, hexagonal, colors }));
    const out = py.runPython(`
import json
a = args.to_py() if hasattr(args, "to_py") else args
json.dumps(beads.preview_cells(a["png"], a["grid"], a["hexagonal"], a["colors"]))
`);
    postMessage({ type: "preview", id, seq, data: JSON.parse(out) });
  } catch (err) {
    postMessage({ type: "preview", id, seq, error: String(err.message || err).split("\n").filter(Boolean).pop() });
  }
}

onmessage = async (e) => {
  if (e.data.type === "export") return doExport(e.data);
  if (e.data.type === "preview") return doPreview(e.data);
  if (e.data.type === "pdf") return doPdf(e.data);
  if (e.data.type === "grid") return doGrid(e.data);
  const { id, name, bytes, pitch, colors, board, hexagonal, grid } = e.data;
  try {
    ready = ready || init();
    const py = await ready;
    postMessage({ type: "status", text: `Analyzing ${name}…` });
    const dir = `/work/${id}`;
    py.FS.mkdirTree(dir);
    py.FS.writeFile(`${dir}/${name}`, new Uint8Array(bytes));
    py.globals.set("args", py.toPy({ path: `${dir}/${name}`, out: dir, pitch, colors, board, hexagonal, grid }));
    const summary = py.runPython(`
a = args.to_py() if hasattr(args, "to_py") else args
summary, files = beads.process(a["path"], a["out"], a["pitch"], a["colors"], a["board"], a["hexagonal"], a["grid"])
"\\n".join(summary) + "\\n\\u0000" + "\\n".join(f"{k}={v}" for k, v in files.items())
`);
    const [text, fileList] = summary.split("\n\u0000");
    const files = collect(py, fileList);
    postMessage({ type: "result", id, name, summary: text, files, board });
  } catch (err) {
    postMessage({ type: "error", id, name, message: String(err.message || err).split("\n").filter(Boolean).pop() });
  }
};
