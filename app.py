# app.py —— 你画我猜 完整后端（画板 + 引擎 + 接口）
import math
import html
import json
from flask import Flask, request, jsonify

app = Flask(__name__)

# 游戏状态（存在内存里，重启就清空）
state = {
    "strokes": [],      # 当前画作（一串笔画）
    "answer": "",       # 答案（AI 出题时用，猜图时不需要）
    "aliases": [],      # 同义答案
    "artist": "",
}

WIDTH, HEIGHT = 1000, 700
COLS, ROWS = 60, 42

# ---------- 核心算法 ----------

def normalize_point_pairs(points):
    if not isinstance(points, list) or len(points) == 0:
        return []
    if all(isinstance(n, (int, float)) for n in points):
        out = []
        for i in range(0, len(points) - 1, 2):
            out.append([float(points[i]), float(points[i + 1])])
        return out
    out = []
    for p in points:
        if isinstance(p, (list, tuple)) and len(p) >= 2:
            x, y = p[0], p[1]
            if isinstance(x, (int, float)) and isinstance(y, (int, float)):
                out.append([float(x), float(y)])
    return out


def strokes_to_svg(strokes):
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}">',
        f'<rect width="{WIDTH}" height="{HEIGHT}" rx="20" fill="#ffffafc"/>'
    ]
    for stroke in strokes[:80]:
        pts = stroke.get("points") if isinstance(stroke, dict) else stroke
        points = normalize_point_pairs(pts)
        if not points:
            continue
        d = "".join(f'{"L" if i else "M"}{x:.1f} {y:.1f}' for i, (x, y) in enumerate(points))
        color = html.escape(str(stroke.get("color", "#4f454b")) if isinstance(stroke, dict) else "#4f454b")
        w = max(1, min(28, int(stroke.get("width", 7)) if isinstance(stroke, dict) else 7))
        parts.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"/>')
    parts.append("</svg>")
    return "".join(parts)


def make_ascii_grid(strokes):
    grid = [["." for _ in range(COLS)] for _ in range(ROWS)]

    def mark(x, y):
        col = max(0, min(COLS - 1, int((x / WIDTH) * COLS)))
        row = max(0, min(ROWS - 1, int((y / HEIGHT) * ROWS)))
        grid[row][col] = "#"

    for stroke in strokes:
        pts = stroke.get("points") if isinstance(stroke, dict) else stroke
        points = normalize_point_pairs(pts)
        for i in range(1, len(points)):
            x1, y1 = points[i - 1]
            x2, y2 = points[i]
            steps = max(1, math.ceil(math.hypot(x2 - x1, y2 - y1) / 8))
            for s in range(steps + 1):
                t = s / steps
                mark(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t)
    return "\n".join("".join(row) for row in grid)


# ---------- 画板页面 ----------

PAGE = r'''<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, user-scalable=no">
<title>你画我猜 · 画板</title>
<style>
  body { display: flex; flex-direction: column; align-items: center; font-family: sans-serif; margin: 0; padding: 10px; }
  canvas { border: 1px solid #ccc; cursor: crosshair; touch-action: none; background: #fff; }
  button { margin: 6px; padding: 8px 14px; font-size: 14px; }
</style>
</head>
<body>
<h2>你画我猜 · 画板</h2>
<p>用手指或鼠标，按住拖动就能画</p >
<canvas id="c" width="1000" height="700" style="max-width:100%; height:auto;"></canvas>
<br>
<button onclick="clearCanvas()">清空</button>
<button onclick="submit()">提交给沐沢猜</button>

<script>
const c = document.getElementById('c');
const ctx = c.getContext('2d');
let strokes = [];
let current = null;
let drawing = false;

function getPos(e) {
  const r = c.getBoundingClientRect();
  let x, y;
  if (e.touches) { x = e.touches[0].clientX - r.left; y = e.touches[0].clientY - r.top; }
  else { x = e.clientX - r.left; y = e.clientY - r.top; }
  x = x / r.width * 1000;
  y = y / r.height * 700;
  return [Math.round(x), Math.round(y)];
}
function start(e) {
  e.preventDefault(); drawing = true;
  current = { tool: 'polyline', points: [], color: '#4f454b', width: 8 };
  strokes.push(current);
  const [x, y] = getPos(e); current.points.push([x, y]); draw();
}
function move(e) { if (!drawing) return; e.preventDefault(); const [x, y] = getPos(e); current.points.push([x, y]); draw(); }
function end() { drawing = false; }
c.addEventListener('mousedown', start);
c.addEventListener('mousemove', move);
window.addEventListener('mouseup', end);
c.addEventListener('touchstart', start, { passive: false });
c.addEventListener('touchmove', move, { passive: false });
c.addEventListener('touchend', end);

function draw() {
  ctx.clearRect(0, 0, c.width, c.height);
  ctx.lineCap = 'round'; ctx.lineJoin = 'round';
  for (const s of strokes) {
    if (s.points.length < 2) continue;
    ctx.strokeStyle = s.color; ctx.lineWidth = s.width;
    ctx.beginPath(); ctx.moveTo(s.points[0][0], s.points[0][1]);
    for (const [x, y] of s.points.slice(1)) ctx.lineTo(x, y);
    ctx.stroke();
  }
}
function clearCanvas() { strokes = []; current = null; ctx.clearRect(0, 0, c.width, c.height); }

async function submit() {
  const r = await fetch('/draw', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ strokes: strokes, artist: '珠珠' })
  });
  const d = await r.json();
  alert('提交成功！沐沢可以来猜啦～');
}
</script>
</body>
</html>'''


# ---------- 接口 ----------

@app.route("/")
def index():
    return PAGE


@app.route("/draw", methods=["POST"])
def draw():
    data = request.get_json(silent=True) or {}
    state["strokes"] = data.get("strokes", [])
    state["artist"] = data.get("artist", "")
    return jsonify({"ok": True, "message": "画画提交成功"})


@app.route("/status")
def status():
    if not state["strokes"]:
        return jsonify({"ok": False, "current": None, "message": "还没有画作"})
    return jsonify({
        "ok": True,
        "current": {
            "canvas": f"{WIDTH}x{HEIGHT}",
            "artist": state["artist"],
            "drawing_svg": strokes_to_svg(state["strokes"]),
            "ascii_grid": make_ascii_grid(state["strokes"]),
            "ascii_grid_note": f"ascii_grid 为 {COLS} 列 × {ROWS} 行；# 表示线条经过，. 表示空白。请结合 SVG 路径和整体轮廓判断，不要只看单个散点。"
        }
    })


@app.route("/guess", methods=["POST"])
def guess():
    data = request.get_json(silent=True) or {}
    target = data.get("target", "").strip()
    guess_text = data.get("guess", "").strip()
    if not target or not guess_text:
        return jsonify({"ok": False, "message": "缺少 target 或 guess"})
    if guess_text == target:
        return jsonify({"ok": True, "correct": True, "message": "猜对了！"})
    return jsonify({"ok": True, "correct": False, "message": "没猜中，再试试"})


import os

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)