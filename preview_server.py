"""Unified live preview server for render_knob_scale.py and render_scale.py.

Run this script, then open http://127.0.0.1:8765 in Antigravity's Simple Browser
(Ctrl+Shift+P -> "Simple Browser: Show"). Saving either Python extension script
auto-refreshes the rendered SVG within ~400 ms.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

SCRIPT_DIR = Path(__file__).resolve().parent
KNOB_SCRIPT = SCRIPT_DIR / "render_knob_scale.py"
SCALE_SCRIPT = SCRIPT_DIR / "render_scale.py"
HOST = "127.0.0.1"
PORT = int(os.environ.get("KNOB_PREVIEW_PORT", "8765"))


def find_inkscape_python() -> tuple[str, dict[str, str]]:
    """Locate Inkscape's bundled Python + extensions path, or fall back to sys.executable."""
    env = os.environ.copy()
    candidates = [
        (
            Path(r"C:\Program Files\Inkscape\bin\python.exe"),
            Path(r"C:\Program Files\Inkscape\share\inkscape\extensions"),
        ),
        (
            Path(r"C:\Program Files (x86)\Inkscape\bin\python.exe"),
            Path(r"C:\Program Files (x86)\Inkscape\share\inkscape\extensions"),
        ),
    ]
    for py_exe, ext_dir in candidates:
        if py_exe.exists() and ext_dir.exists():
            existing = env.get("PYTHONPATH", "")
            env["PYTHONPATH"] = f"{ext_dir}{os.pathsep}{existing}" if existing else str(ext_dir)
            return str(py_exe), env
    return sys.executable, env


PYTHON_EXE, SUBPROCESS_ENV = find_inkscape_python()

KNOB_PARAM_SPECS = [
    ("radius", float, 100.0),
    ("linewidth", float, 1.5),
    ("angle", float, 260.0),
    ("units", str, "px"),
    ("draw_arc", bool, True),
    ("draw_centering_circle", bool, False),
    ("n_ticks", int, 11),
    ("ticksize", float, 12.0),
    ("n_subticks", int, 4),
    ("subticksize", float, 6.0),
    ("style", str, "marks_outwards"),
    ("logarithmic_ticks", bool, False),
    ("logarithmic_subticks", bool, False),
    ("labels_enabled", bool, True),
    ("rounding_level", int, 0),
    ("text_size", float, 14.0),
    ("text_offset", float, 18.0),
    ("start_value", float, 0.0),
    ("stop_value", float, 10.0),
]

SCALE_PARAM_SPECS = [
    ("unit", str, "mm"),
    ("stype", str, "circular"),
    ("insidetf", bool, False),
    ("external_length", float, 100.0),
    ("orientation", str, "H"),
    ("radius", float, 50.0),
    ("originmark", bool, True),
    ("scaleradbegin", float, -130.0),
    ("scaleradcount", float, 260.0),
    ("drawalllabels", bool, True),
    ("scalefrom", int, 0),
    ("scaleto", int, 100),
    ("mathexpression", str, ""),
    ("reverse", bool, False),
    ("fontsize", float, 10.0),
    ("suffix", str, ""),
    ("ishorizontal", bool, False),
    ("fliplabel", bool, False),
    ("labeloffseth", float, 0.0),
    ("labeloffsetv", float, 0.0),
    ("labeloffsetr", float, 0.0),
    ("perpline", bool, True),
    ("perplinestrokewidth", float, 0.4),
    ("perplineoffset", float, 0.0),
    ("labellinelength", float, 8.0),
    ("labellinestrokewidth", float, 0.6),
    ("mark0", int, 10),
    ("mark1wid", float, 70.0),
    ("longlinestrokewidth", float, 0.4),
    ("mark1", int, 5),
    ("mark2wid", float, 45.0),
    ("shortlinestrokewidth", float, 0.25),
    ("mark2", int, 1),
]

UNIT_TO_PX = {
    "px": 1.0,
    "pt": 96.0 / 72.0,
    "pc": 16.0,
    "mm": 96.0 / 25.4,
    "cm": 96.0 / 2.54,
    "in": 96.0,
}


def build_blank_svg(width_val: float, height_val: float, unit: str = "px") -> bytes:
    w = f"{width_val:.2f}"
    h = f"{height_val:.2f}"
    u = unit if unit in UNIT_TO_PX else "px"
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<svg xmlns="http://www.w3.org/2000/svg"\n'
        '     xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape"\n'
        '     xmlns:sodipodi="http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd"\n'
        f'     width="{w}{u}" height="{h}{u}" viewBox="0 0 {w} {h}">\n'
        '  <g inkscape:groupmode="layer" inkscape:label="Layer 1"/>\n'
        "</svg>\n"
    ).encode("utf-8")


def parse_params(query: dict[str, list[str]], specs: list[tuple[str, type, object]]) -> dict[str, object]:
    params: dict[str, object] = {}
    for name, typ, default in specs:
        raw = query.get(name, [None])[0]
        if raw is None or (raw == "" and typ is not str):
            params[name] = default
        elif typ is bool:
            params[name] = raw.lower() in ("1", "true", "yes", "on")
        elif typ is str:
            params[name] = raw
        else:
            try:
                params[name] = typ(raw)
            except ValueError:
                params[name] = default
    return params


def run_extension(script: Path, cli_args: list[str], blank_svg: bytes) -> tuple[int, str, bytes]:
    try:
        proc = subprocess.run(
            [PYTHON_EXE, str(script), *cli_args],
            input=blank_svg,
            capture_output=True,
            env=SUBPROCESS_ENV,
            timeout=10,
        )
    except Exception as exc:
        return 500, "text/plain; charset=utf-8", f"Failed to execute extension: {exc}".encode("utf-8")

    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace") or proc.stdout.decode("utf-8", errors="replace")
        return 500, "text/plain; charset=utf-8", err.encode("utf-8")

    return 200, "image/svg+xml; charset=utf-8", proc.stdout


def render_knob(query: dict[str, list[str]]) -> tuple[int, str, bytes]:
    params = parse_params(query, KNOB_PARAM_SPECS)
    unit = str(params["units"])
    scale = UNIT_TO_PX.get(unit, 1.0)
    outer_extent = (
        float(params["radius"])
        + float(params["ticksize"])
        + float(params["text_offset"])
        + float(params["text_size"]) * 2.0
    ) * scale
    canvas_px = max(220.0, outer_extent * 2.3)
    canvas_u = canvas_px / scale
    center_in_units = canvas_u / 2.0

    cli_args = [f"--x={center_in_units}", f"--y={center_in_units}"]
    for name, typ, _ in KNOB_PARAM_SPECS:
        val = params[name]
        cli_args.append(f"--{name}={'true' if val else 'false'}" if typ is bool else f"--{name}={val}")

    return run_extension(KNOB_SCRIPT, cli_args, build_blank_svg(canvas_u, canvas_u, unit))


def render_scale(query: dict[str, list[str]]) -> tuple[int, str, bytes]:
    params = parse_params(query, SCALE_PARAM_SPECS)
    unit = str(params["unit"])
    scale = UNIT_TO_PX.get(unit, 1.0)
    font_px = float(params["fontsize"]) * UNIT_TO_PX["pt"]
    tick_px = float(params["labellinelength"]) * scale
    offset_r_px = abs(float(params["labeloffsetr"])) * scale

    if params["stype"] == "straight":
        length_px = float(params["external_length"]) * scale
        pad_px = max(80.0, tick_px * 2.5 + font_px * 4.0)
        if params["orientation"] == "V":
            w_px = max(240.0, pad_px * 2.4)
            h_px = max(240.0, length_px + pad_px * 1.5)
        else:
            w_px = max(240.0, length_px + pad_px * 1.5)
            h_px = max(240.0, pad_px * 2.4)
    else:
        radius_px = float(params["radius"]) * scale
        outer_extent = radius_px + tick_px + font_px * 2.5 + offset_r_px
        w_px = h_px = max(240.0, outer_extent * 2.35)

    cli_args = []
    for name, typ, _ in SCALE_PARAM_SPECS:
        val = params[name]
        cli_args.append(f"--{name}={'true' if val else 'false'}" if typ is bool else f"--{name}={val}")

    return run_extension(SCALE_SCRIPT, cli_args, build_blank_svg(w_px / scale, h_px / scale, unit))


HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Dial &amp; Scale Live Preview</title>
<style>
  :root {
    --bg: #1e1e1e;
    --panel: #252526;
    --border: #3c3c3c;
    --text: #d4d4d4;
    --muted: #9da0a6;
    --accent: #3794ff;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    height: 100vh;
    display: grid;
    grid-template-columns: 285px 1fr;
    background: var(--bg);
    color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    font-size: 12px;
    overflow: hidden;
  }
  aside {
    background: var(--panel);
    border-right: 1px solid var(--border);
    padding: 12px;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  h1 {
    font-size: 13px;
    margin: 0;
    font-weight: 600;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }
  .badge {
    font-size: 10px;
    padding: 2px 6px;
    border-radius: 999px;
    background: #1f4d2e;
    color: #7ee787;
    font-weight: 500;
  }
  .badge.error { background: #5a1d1d; color: #f48771; }
  .mode-tabs {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 4px;
    background: #1b1b1c;
    padding: 3px;
    border-radius: 6px;
    border: 1px solid var(--border);
  }
  .mode-tabs button {
    border: none;
    background: transparent;
    color: var(--muted);
    padding: 6px 4px;
    border-radius: 4px;
    font-weight: 500;
    cursor: pointer;
  }
  .mode-tabs button.active {
    background: var(--accent);
    color: #ffffff;
  }
  .mode-panel { display: none; flex-direction: column; gap: 10px; }
  .mode-panel.active { display: flex; }
  .hidden { display: none !important; }
  fieldset {
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 8px 10px;
    margin: 0;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  legend {
    font-size: 11px;
    color: var(--muted);
    padding: 0 4px;
  }
  label.row {
    display: grid;
    grid-template-columns: 1fr 82px;
    align-items: center;
    gap: 6px;
  }
  label.check {
    display: flex;
    align-items: center;
    gap: 6px;
    cursor: pointer;
  }
  input[type="number"], input[type="text"], select {
    width: 100%;
    background: #1e1e1e;
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 4px;
    padding: 3px 6px;
    font-size: 12px;
  }
  input[type="range"] { width: 100%; accent-color: var(--accent); }
  .range-group { display: flex; flex-direction: column; gap: 2px; }
  .range-head { display: flex; justify-content: space-between; color: var(--text); }
  .range-head span { color: var(--muted); font-variant-numeric: tabular-nums; }
  .actions { display: flex; gap: 6px; margin-top: 4px; }
  .actions button {
    flex: 1;
    background: #2d2d30;
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 4px;
    padding: 6px 8px;
    cursor: pointer;
    font-size: 12px;
  }
  .actions button:hover { border-color: var(--accent); }
  main {
    display: flex;
    flex-direction: column;
    height: 100vh;
    overflow: hidden;
  }
  .toolbar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 6px 12px;
    background: var(--panel);
    border-bottom: 1px solid var(--border);
    font-size: 11px;
    color: var(--muted);
  }
  .stage {
    flex: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    overflow: auto;
    padding: 16px;
    background-color: #ffffff;
    background-image:
      linear-gradient(45deg, #f0f0f0 25%, transparent 25%),
      linear-gradient(-45deg, #f0f0f0 25%, transparent 25%),
      linear-gradient(45deg, transparent 75%, #f0f0f0 75%),
      linear-gradient(-45deg, transparent 75%, #f0f0f0 75%);
    background-size: 20px 20px;
    background-position: 0 0, 0 10px, 10px -10px, -10px 0;
  }
  .stage.solid { background-image: none; background-color: #ffffff; }
  #svg-host {
    display: flex;
    align-items: center;
    justify-content: center;
    width: 100%;
    height: 100%;
  }
  #svg-host svg {
    width: 100%;
    height: 100%;
    max-width: 100%;
    max-height: 100%;
  }
  #error-box {
    display: none;
    background: #3a1616;
    color: #f9b4ab;
    border-bottom: 1px solid #8c2d2d;
    padding: 10px 12px;
    font-family: Consolas, monospace;
    font-size: 11px;
    white-space: pre-wrap;
    max-height: 180px;
    overflow: auto;
  }
</style>
</head>
<body>
  <aside>
    <h1>Scale Preview <span id="status" class="badge">Live</span></h1>

    <div class="mode-tabs">
      <button type="button" data-mode="knob" class="active">Knob Scale</button>
      <button type="button" data-mode="scale">Instrument Scale</button>
    </div>

    <!-- KNOB SCALE CONTROLS -->
    <div id="panel-knob" class="mode-panel active">
      <fieldset>
        <legend>General</legend>
        <div class="range-group">
          <div class="range-head"><label for="k-radius">Radius</label><span data-val-for="k-radius">100</span></div>
          <input id="k-radius" name="radius" type="range" min="10" max="250" step="1" value="100">
        </div>
        <div class="range-group">
          <div class="range-head"><label for="k-angle">Sweep Angle (°)</label><span data-val-for="k-angle">260</span></div>
          <input id="k-angle" name="angle" type="range" min="10" max="360" step="1" value="260">
        </div>
        <label class="row">Line Width <input name="linewidth" type="number" step="0.25" min="0.1" value="1.5"></label>
        <label class="row">Units
          <select name="units">
            <option value="px" selected>px</option>
            <option value="mm">mm</option>
            <option value="cm">cm</option>
            <option value="in">in</option>
            <option value="pt">pt</option>
          </select>
        </label>
        <label class="check"><input name="draw_arc" type="checkbox" checked> Draw Arc</label>
        <label class="check"><input name="draw_centering_circle" type="checkbox"> Centering Circle</label>
      </fieldset>

      <fieldset>
        <legend>Ticks</legend>
        <label class="row">Style
          <select name="style">
            <option value="marks_outwards" selected>Outwards</option>
            <option value="marks_inwards">Inwards</option>
            <option value="marks_circles">Circles</option>
          </select>
        </label>
        <label class="row">Main Ticks <input name="n_ticks" type="number" min="0" max="100" value="11"></label>
        <label class="row">Tick Size <input name="ticksize" type="number" step="0.5" min="0" value="12"></label>
        <label class="row">Subticks <input name="n_subticks" type="number" min="0" max="50" value="4"></label>
        <label class="row">Subtick Size <input name="subticksize" type="number" step="0.5" min="0" value="6"></label>
        <label class="check"><input name="logarithmic_ticks" type="checkbox"> Logarithmic Ticks</label>
        <label class="check"><input name="logarithmic_subticks" type="checkbox"> Logarithmic Subticks</label>
      </fieldset>

      <fieldset>
        <legend>Labels</legend>
        <label class="check"><input name="labels_enabled" type="checkbox" checked> Show Labels</label>
        <label class="row">Start Value <input name="start_value" type="number" step="any" value="0"></label>
        <label class="row">Stop Value <input name="stop_value" type="number" step="any" value="10"></label>
        <label class="row">Decimals <input name="rounding_level" type="number" min="0" max="6" value="0"></label>
        <label class="row">Text Size <input name="text_size" type="number" step="1" min="1" value="14"></label>
        <label class="row">Text Offset <input name="text_offset" type="number" step="1" value="18"></label>
      </fieldset>
    </div>

    <!-- INSTRUMENT SCALE CONTROLS -->
    <div id="panel-scale" class="mode-panel">
      <fieldset>
        <legend>Shape</legend>
        <label class="row">Scale Type
          <select id="s-stype" name="stype">
            <option value="circular" selected>Circular</option>
            <option value="straight">Straight</option>
          </select>
        </label>
        <label class="row">Units
          <select name="unit">
            <option value="mm" selected>mm</option>
            <option value="px">px</option>
            <option value="cm">cm</option>
            <option value="in">in</option>
            <option value="pt">pt</option>
          </select>
        </label>
        <label class="row straight-only hidden">Orientation
          <select name="orientation">
            <option value="H" selected>Horizontal</option>
            <option value="V">Vertical</option>
          </select>
        </label>
        <label class="row straight-only hidden">Length <input name="external_length" type="number" step="5" min="5" value="100"></label>
        <div class="range-group circular-only">
          <div class="range-head"><label for="s-radius">Radius</label><span data-val-for="s-radius">50</span></div>
          <input id="s-radius" name="radius" type="range" min="10" max="150" step="1" value="50">
        </div>
        <div class="range-group circular-only">
          <div class="range-head"><label for="s-begin">Start Angle (°)</label><span data-val-for="s-begin">-130</span></div>
          <input id="s-begin" name="scaleradbegin" type="range" min="-180" max="180" step="5" value="-130">
        </div>
        <div class="range-group circular-only">
          <div class="range-head"><label for="s-sweep">Sweep Angle (°)</label><span data-val-for="s-sweep">260</span></div>
          <input id="s-sweep" name="scaleradcount" type="range" min="10" max="360" step="5" value="260">
        </div>
        <label class="check"><input name="insidetf" type="checkbox"> Invert Tick Direction</label>
        <label class="check circular-only"><input name="originmark" type="checkbox" checked> Origin Crosshair</label>
      </fieldset>

      <fieldset>
        <legend>Lines &amp; Ticks</legend>
        <label class="check"><input name="perpline" type="checkbox" checked> Baseline / Arc</label>
        <label class="row">Base Width <input name="perplinestrokewidth" type="number" step="0.1" min="0.05" value="0.4"></label>
        <label class="row">Base Offset <input name="perplineoffset" type="number" step="0.5" value="0"></label>
        <label class="row">Major Every <input name="mark0" type="number" min="0" value="10"></label>
        <label class="row">Major Len <input name="labellinelength" type="number" step="0.5" min="0.5" value="8"></label>
        <label class="row">Major Width <input name="labellinestrokewidth" type="number" step="0.1" min="0.05" value="0.6"></label>
        <label class="row">Long Every <input name="mark1" type="number" min="0" value="5"></label>
        <label class="row">Long Len (%) <input name="mark1wid" type="number" step="5" min="0" max="150" value="70"></label>
        <label class="row">Long Width <input name="longlinestrokewidth" type="number" step="0.1" min="0.05" value="0.4"></label>
        <label class="row">Short Every <input name="mark2" type="number" min="0" value="1"></label>
        <label class="row">Short Len (%) <input name="mark2wid" type="number" step="5" min="0" max="150" value="45"></label>
        <label class="row">Short Width <input name="shortlinestrokewidth" type="number" step="0.05" min="0.05" value="0.25"></label>
      </fieldset>

      <fieldset>
        <legend>Labels</legend>
        <label class="check"><input name="drawalllabels" type="checkbox" checked> Draw Labels</label>
        <label class="row">From <input name="scalefrom" type="number" step="1" value="0"></label>
        <label class="row">To <input name="scaleto" type="number" step="1" value="100"></label>
        <label class="row">Expr (n) <input name="mathexpression" type="text" placeholder="e.g. n/10" value=""></label>
        <label class="row">Suffix <input name="suffix" type="text" placeholder="e.g. ° or %" value=""></label>
        <label class="row">Font (pt) <input name="fontsize" type="number" step="1" min="1" value="10"></label>
        <label class="row">Offset X <input name="labeloffseth" type="number" step="0.5" value="0"></label>
        <label class="row">Offset Y <input name="labeloffsetv" type="number" step="0.5" value="0"></label>
        <label class="row circular-only">Radial Off <input name="labeloffsetr" type="number" step="0.5" value="0"></label>
        <label class="check"><input name="reverse" type="checkbox"> Reverse Order</label>
        <label class="check circular-only"><input name="ishorizontal" type="checkbox"> Horizontal Labels</label>
        <label class="check"><input name="fliplabel" type="checkbox"> Flip Labels 180°</label>
      </fieldset>
    </div>

    <div class="actions">
      <button id="toggle-bg" type="button">Toggle Grid</button>
      <button id="download-svg" type="button">Save SVG</button>
    </div>
  </aside>

  <main>
    <div class="toolbar">
      <span>Watching <strong id="watching-file">render_knob_scale.py</strong> — edits auto-refresh</span>
      <span id="render-time">—</span>
    </div>
    <div id="error-box"></div>
    <div id="stage" class="stage">
      <div id="svg-host"></div>
    </div>
  </main>

<script>
  let currentMode = 'knob';
  const svgHost = document.getElementById('svg-host');
  const errorBox = document.getElementById('error-box');
  const statusEl = document.getElementById('status');
  const renderTimeEl = document.getElementById('render-time');
  const watchingFileEl = document.getElementById('watching-file');
  const stypeSelect = document.getElementById('s-stype');
  let lastSvgText = '';
  let lastMtimes = null;
  let timer = null;

  function syncScaleVisibility() {
    const isStraight = stypeSelect.value === 'straight';
    document.querySelectorAll('.straight-only').forEach(el => el.classList.toggle('hidden', !isStraight));
    document.querySelectorAll('.circular-only').forEach(el => el.classList.toggle('hidden', isStraight));
  }

  function updateRangeBadges() {
    document.querySelectorAll('span[data-val-for]').forEach(span => {
      const input = document.getElementById(span.dataset.valFor);
      if (input) span.textContent = input.value;
    });
  }

  function buildQuery() {
    const panel = document.getElementById('panel-' + currentMode);
    const qs = new URLSearchParams();
    qs.set('mode', currentMode);
    panel.querySelectorAll('input, select').forEach(el => {
      if (!el.name) return;
      qs.set(el.name, el.type === 'checkbox' ? String(el.checked) : el.value);
    });
    return qs.toString();
  }

  async function refresh() {
    const t0 = performance.now();
    try {
      const res = await fetch('/render?' + buildQuery(), { cache: 'no-store' });
      const text = await res.text();
      if (!res.ok) {
        errorBox.style.display = 'block';
        errorBox.textContent = text;
        statusEl.textContent = 'Error';
        statusEl.classList.add('error');
        return;
      }
      errorBox.style.display = 'none';
      statusEl.textContent = 'Live';
      statusEl.classList.remove('error');
      lastSvgText = text;
      svgHost.innerHTML = text;
      renderTimeEl.textContent = `Rendered in ${Math.round(performance.now() - t0)} ms`;
    } catch (err) {
      errorBox.style.display = 'block';
      errorBox.textContent = String(err);
      statusEl.textContent = 'Offline';
      statusEl.classList.add('error');
    }
  }

  function scheduleRefresh() {
    updateRangeBadges();
    syncScaleVisibility();
    clearTimeout(timer);
    timer = setTimeout(refresh, 60);
  }

  document.querySelectorAll('.mode-tabs button').forEach(btn => {
    btn.addEventListener('click', () => {
      currentMode = btn.dataset.mode;
      document.querySelectorAll('.mode-tabs button').forEach(b => b.classList.toggle('active', b === btn));
      document.querySelectorAll('.mode-panel').forEach(p => p.classList.toggle('active', p.id === 'panel-' + currentMode));
      watchingFileEl.textContent = currentMode === 'knob' ? 'render_knob_scale.py' : 'render_scale.py';
      refresh();
    });
  });

  document.querySelectorAll('aside input, aside select').forEach(el => {
    el.addEventListener('input', scheduleRefresh);
    el.addEventListener('change', scheduleRefresh);
  });

  document.getElementById('toggle-bg').addEventListener('click', () => {
    document.getElementById('stage').classList.toggle('solid');
  });

  document.getElementById('download-svg').addEventListener('click', () => {
    if (!lastSvgText) return;
    const blob = new Blob([lastSvgText], { type: 'image/svg+xml' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = currentMode === 'knob' ? 'knob_scale.svg' : 'instrument_scale.svg';
    a.click();
    URL.revokeObjectURL(a.href);
  });

  async function pollFiles() {
    try {
      const res = await fetch('/mtime', { cache: 'no-store' });
      const data = await res.json();
      if (lastMtimes !== null) {
        const changed = (currentMode === 'knob' && data.knob !== lastMtimes.knob)
                     || (currentMode === 'scale' && data.scale !== lastMtimes.scale);
        if (changed) refresh();
      }
      lastMtimes = data;
    } catch (_) {}
  }

  syncScaleVisibility();
  updateRangeBadges();
  refresh();
  setInterval(pollFiles, 400);
</script>
</body>
</html>
"""


class PreviewHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/":
            body = HTML_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif parsed.path == "/mtime":
            data = {
                "knob": KNOB_SCRIPT.stat().st_mtime if KNOB_SCRIPT.exists() else 0,
                "scale": SCALE_SCRIPT.stat().st_mtime if SCALE_SCRIPT.exists() else 0,
            }
            body = json.dumps(data).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif parsed.path == "/render":
            query = parse_qs(parsed.query)
            mode = query.get("mode", ["knob"])[0]
            if mode == "scale":
                code, ctype, body = render_scale(query)
            else:
                code, ctype, body = render_knob(query)
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_error(404)


def main():
    server = ThreadingHTTPServer((HOST, PORT), PreviewHandler)
    print(f"Dial & Scale Live Preview running at http://{HOST}:{PORT}")
    print(f"Using Python: {PYTHON_EXE}")
    print("Open in Antigravity IDE: Ctrl+Shift+P -> 'Simple Browser: Show'")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
