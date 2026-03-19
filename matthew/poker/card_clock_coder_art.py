from __future__ import annotations

from datetime import datetime
import argparse
import os
import platform
import subprocess
import sys
import time
import webbrowser

try:
    import tkinter as tk  # type: ignore
except Exception:  # tkinter may be missing (_tkinter) or unusable
    tk = None  # type: ignore


BG = "#0b1020"
GRID_ON = "#22c55e"  # default "CRT" green
GRID_OFF = "#142046"
BORDER = "#6d7cff"
RED = "#ff3355"
BLACK = "#e5e7eb"
ACCENT = "#9ae6b4"


class CardCoderClock:
    # Local digit layout (in grid cells)
    DIGIT_W = 7
    DIGIT_H = 11
    DIGIT_SPACING = 1
    COLON_W = 3

    # 7-segment indices: A, B, C, D, E, F, G
    # A top, B upper-right, C lower-right, D bottom,
    # E lower-left, F upper-left, G middle
    SEGMENTS_BY_DIGIT = {
        "0": (1, 1, 1, 1, 1, 1, 0),
        "1": (0, 1, 1, 0, 0, 0, 0),
        "2": (1, 1, 0, 1, 1, 0, 1),
        "3": (1, 1, 1, 1, 0, 0, 1),
        "4": (0, 1, 1, 0, 0, 1, 1),
        "5": (1, 0, 1, 1, 0, 1, 1),
        "6": (1, 0, 1, 1, 1, 1, 1),
        "7": (1, 1, 1, 0, 0, 0, 0),
        "8": (1, 1, 1, 1, 1, 1, 1),
        "9": (1, 1, 1, 1, 0, 1, 1),
    }

    # Segment cell coordinates (local)
    SEGMENT_CELLS = {
        "A": [(x, 0) for x in range(1, 6)],
        "G": [(x, 5) for x in range(1, 6)],
        "D": [(x, 10) for x in range(1, 6)],
        "F": [(0, y) for y in range(1, 5)],
        "B": [(6, y) for y in range(1, 5)],
        "E": [(0, y) for y in range(6, 10)],
        "C": [(6, y) for y in range(6, 10)],
    }

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Card Coder Clock")
        self.root.configure(bg=BG)

        # Grid/canvas sizing
        self.cell = 10
        self.grid_w = 90
        self.grid_h = 32
        self.canvas = tk.Canvas(
            root,
            width=self.grid_w * self.cell,
            height=self.grid_h * self.cell,
            bg=BG,
            highlightthickness=0,
        )
        self.canvas.pack()

        # Pre-compute "all the math" for positioning
        self.elements = ["d", "d", "c", "d", "d", "c", "d", "d"]
        self.element_widths = {"d": self.DIGIT_W, "c": self.COLON_W}
        self.spacing = 2

        total_width = sum(self.element_widths[e] for e in self.elements) + (
            len(self.elements) - 1
        ) * self.spacing
        self.x0 = (self.grid_w - total_width) // 2
        self.y0 = (self.grid_h - self.DIGIT_H) // 2

        self.running = True
        self.update_clock()

        # Allow ESC to close
        self.root.bind("<Escape>", lambda _ev: self.root.destroy())

    def _suit_for_second(self, sec: int) -> tuple[str, str]:
        # Alternate between red hearts and black spades
        if sec % 2 == 0:
            return "♥", RED
        return "♠", BLACK

    def _crt_color(self, x: int, y: int, on_color: str, seed: int) -> str:
        # Slight checker pattern for "coder" CRT vibe.
        if (x + y + seed) % 2 == 0:
            return on_color
        return ACCENT if on_color == RED else GRID_ON

    def _draw_pixel_cell(self, x: int, y: int, color: str):
        px1 = x * self.cell
        py1 = y * self.cell
        px2 = px1 + self.cell - 1
        py2 = py1 + self.cell - 1
        self.canvas.create_rectangle(px1, py1, px2, py2, outline="", fill=color)

    def draw_card_frame(self, suit_symbol: str, suit_color: str):
        # Outer frame
        pad = 1
        x1 = (self.x0 - 4) * self.cell
        y1 = (self.y0 - 3) * self.cell
        x2 = (self.x0 + 8 * self.DIGIT_W + 14) * self.cell
        y2 = (self.y0 + self.DIGIT_H + 6) * self.cell

        self.canvas.create_rectangle(
            x1,
            y1,
            x2,
            y2,
            outline=BORDER,
            width=3,
        )

        # Corner pips
        for (cx, cy, scale) in [
            (x1 + 22, y1 + 22, 1),
            (x2 - 22, y1 + 22, 1),
            (x1 + 22, y2 - 22, 1),
            (x2 - 22, y2 - 22, 1),
        ]:
            self.canvas.create_text(
                cx,
                cy,
                text=suit_symbol,
                fill=suit_color,
                font=("Courier New", 18, "bold"),
            )

    def draw_colon(self, gx: int, gy: int, suit_symbol: str, suit_color: str):
        # Two "card pips"
        dot1 = (gx + 1, gy + 3)
        dot2 = (gx + 1, gy + 7)
        self._draw_pixel_cell(dot1[0], dot1[1], suit_color)
        self._draw_pixel_cell(dot1[0], dot1[1] + 1, suit_color)
        self._draw_pixel_cell(dot2[0], dot2[1], suit_color)
        self._draw_pixel_cell(dot2[0], dot2[1] + 1, suit_color)

        self.canvas.create_text(
            (dot1[0] + 0.5) * self.cell,
            (dot1[1] + 0.5) * self.cell,
            text=suit_symbol,
            fill=suit_color,
            font=("Courier New", 12, "bold"),
        )
        self.canvas.create_text(
            (dot2[0] + 0.5) * self.cell,
            (dot2[1] + 0.5) * self.cell,
            text=suit_symbol,
            fill=suit_color,
            font=("Courier New", 12, "bold"),
        )

    def draw_digit(self, digit: str, gx: int, gy: int, suit_symbol: str, suit_color: str):
        segs = self.SEGMENTS_BY_DIGIT.get(digit, self.SEGMENTS_BY_DIGIT["0"])

        on_color = RED if suit_color == RED else "#e5e7eb"
        seed = (hash(digit) ^ (gx * 31) ^ (gy * 17)) & 0xFFFF

        # Fill the digit box with a subtle checker so it looks "pixelated"
        for y in range(self.DIGIT_H):
            for x in range(self.DIGIT_W):
                if (x == 0 or x == self.DIGIT_W - 1) and y in (0, self.DIGIT_H - 1):
                    color = GRID_OFF
                else:
                    color = GRID_OFF if (x + y + seed) % 3 else GRID_OFF
                self._draw_pixel_cell(gx + x, gy + y, color)

        # Map segments: indices A,B,C,D,E,F,G correspond to local segment cells
        segment_order = ["A", "B", "C", "D", "E", "F", "G"]
        for idx, name in enumerate(segment_order):
            if segs[idx] == 1:
                for (lx, ly) in self.SEGMENT_CELLS[name]:
                    self._draw_pixel_cell(
                        gx + lx, gy + ly, self._crt_color(gx + lx, gy + ly, on_color, seed)
                    )

        # Suit pip in the center (gives the "playing card" vibe)
        center_x = gx + (self.DIGIT_W // 2)
        center_y = gy + (self.DIGIT_H // 2)
        for dy in range(-1, 2):
            for dx in range(-1, 2):
                self._draw_pixel_cell(center_x + dx, center_y + dy, suit_color)

        self.canvas.create_text(
            (center_x + 0.5) * self.cell,
            (center_y + 0.5) * self.cell,
            text=suit_symbol,
            fill=BG,
            font=("Courier New", 12, "bold"),
        )

    def update_clock(self):
        if not self.running:
            return

        now = datetime.now()
        hh = now.strftime("%H")
        mm = now.strftime("%M")
        ss = now.strftime("%S")

        suit_symbol, suit_color = self._suit_for_second(now.second)

        # Clear and redraw
        self.canvas.delete("all")

        self.draw_card_frame(suit_symbol, suit_color)

        # Draw the time
        time_chars = [hh[0], hh[1], ":", mm[0], mm[1], ":", ss[0], ss[1]]

        x_cursor = self.x0
        for i, el in enumerate(self.elements):
            if el == "d":
                self.draw_digit(
                    time_chars[i],
                    gx=x_cursor,
                    gy=self.y0,
                    suit_symbol=suit_symbol,
                    suit_color=suit_color,
                )
            else:
                self.draw_colon(
                    gx=x_cursor,
                    gy=self.y0,
                    suit_symbol=suit_symbol,
                    suit_color=suit_color,
                )
            x_cursor += self.element_widths[el] + self.spacing

        # Schedule next refresh ~every 250ms (updates instantly on second change)
        self.root.after(250, self.update_clock)


def _format_time_chars(now: datetime) -> list[str]:
    hh = now.strftime("%H")
    mm = now.strftime("%M")
    ss = now.strftime("%S")
    return [hh[0], hh[1], ":", mm[0], mm[1], ":", ss[0], ss[1]]


def _segments_for_digit(d: str) -> tuple[int, int, int, int, int, int, int]:
    return CardCoderClock.SEGMENTS_BY_DIGIT.get(d, CardCoderClock.SEGMENTS_BY_DIGIT["0"])


def _render_digit_ascii(digit: str) -> list[str]:
    w = CardCoderClock.DIGIT_W
    h = CardCoderClock.DIGIT_H
    grid = [[" " for _ in range(w)] for _ in range(h)]

    segs = _segments_for_digit(digit)
    segment_order = ["A", "B", "C", "D", "E", "F", "G"]
    for idx, name in enumerate(segment_order):
        if segs[idx] == 1:
            for (lx, ly) in CardCoderClock.SEGMENT_CELLS[name]:
                if 0 <= lx < w and 0 <= ly < h:
                    grid[ly][lx] = "█"

    return ["".join(row) for row in grid]


def _render_colon_ascii() -> list[str]:
    h = CardCoderClock.DIGIT_H
    w = CardCoderClock.COLON_W
    grid = [[" " for _ in range(w)] for _ in range(h)]
    for (x, y) in [(1, 3), (1, 4), (1, 7), (1, 8)]:
        if 0 <= x < w and 0 <= y < h:
            grid[y][x] = "█"
    return ["".join(row) for row in grid]


def run_cli_clock(refresh_s: float = 0.25) -> None:
    try:
        while True:
            now = datetime.now()
            chars = _format_time_chars(now)
            blocks: list[list[str]] = []
            for ch in chars:
                if ch == ":":
                    blocks.append(_render_colon_ascii())
                else:
                    blocks.append(_render_digit_ascii(ch))

            lines: list[str] = []
            for row in range(CardCoderClock.DIGIT_H):
                lines.append("  ".join(block[row] for block in blocks))

            # Clear screen and print (ANSI). Fall back gracefully if TERM is unset.
            if os.environ.get("TERM"):
                sys.stdout.write("\x1b[H\x1b[2J")
            sys.stdout.write("\n".join(lines) + "\n")
            sys.stdout.flush()
            time.sleep(refresh_s)
    except KeyboardInterrupt:
        return


def _normalize_suit_choice(s: str | None) -> str:
    if not s:
        return "auto"
    s = s.strip().lower()
    aliases = {
        "auto": "auto",
        "a": "auto",
        "hearts": "hearts",
        "heart": "hearts",
        "h": "hearts",
        "spades": "spades",
        "spade": "spades",
        "s": "spades",
        "diamonds": "diamonds",
        "diamond": "diamonds",
        "d": "diamonds",
        "clubs": "clubs",
        "club": "clubs",
        "c": "clubs",
        "mixed": "mixed",
        "m": "mixed",
    }
    return aliases.get(s, "auto")


def run_web_clock(out_path: str = "card_clock_coder_art.html", suit: str = "auto") -> None:
    suit = _normalize_suit_choice(suit)
    html = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Card Coder Clock</title>
  <style>
    :root{
      --bg:#0b1020;
      --grid-off:#142046;
      --border:#6d7cff;
      --red:#ff3355;
      --white:#e5e7eb;
      --accent:#9ae6b4;
    }
    html,body{height:100%;margin:0;background:var(--bg);font-family:ui-monospace, Menlo, Monaco, Consolas, "Courier New", monospace;}
    .wrap{height:100%;display:flex;align-items:center;justify-content:center;}
    canvas{background:var(--bg);border-radius:16px;box-shadow:0 10px 30px rgba(0,0,0,.35);}
    .hint{position:fixed;left:12px;bottom:10px;color:rgba(229,231,235,.75);font-size:12px}
    .controls{
      position:fixed;
      right:12px;
      bottom:10px;
      display:flex;
      gap:10px;
      align-items:center;
      background:rgba(11,16,32,.55);
      border:1px solid rgba(109,124,255,.35);
      padding:8px 10px;
      border-radius:12px;
      backdrop-filter: blur(8px);
    }
    .controls label{color:rgba(229,231,235,.85);font-size:12px}
    .controls select{
      background:rgba(20,32,70,.85);
      color:rgba(229,231,235,.95);
      border:1px solid rgba(109,124,255,.45);
      border-radius:10px;
      padding:6px 10px;
      font: 600 12px ui-monospace, Menlo, Monaco, Consolas, "Courier New", monospace;
      outline:none;
    }
    .btn{
      background:rgba(20,32,70,.85);
      color:rgba(229,231,235,.95);
      border:1px solid rgba(109,124,255,.45);
      border-radius:10px;
      padding:6px 10px;
      font: 700 12px ui-monospace, Menlo, Monaco, Consolas, "Courier New", monospace;
      cursor:pointer;
      user-select:none;
    }
    .btn:active{transform: translateY(1px);}
    .tzpanel{
      position:fixed;
      left:12px;
      bottom:42px;
      display:none;
      gap:10px;
      align-items:center;
      background:rgba(11,16,32,.70);
      border:1px solid rgba(109,124,255,.35);
      padding:10px 10px;
      border-radius:12px;
      backdrop-filter: blur(8px);
    }
    .tzpanel label{color:rgba(229,231,235,.85);font-size:12px}
  </style>
</head>
<body>
  <div class="wrap"><canvas id="c" width="900" height="320"></canvas></div>
  <div class="hint">Press Esc to close tab.</div>
  <button class="btn" id="tzBtn" style="position:fixed;left:12px;bottom:10px">Timezone</button>
  <div class="tzpanel" id="tzPanel">
    <label for="tz">TZ</label>
    <select id="tz">
      <option value="local">Local</option>
      <option value="UTC">UTC</option>
      <option value="America/New_York">America/New_York</option>
      <option value="America/Chicago">America/Chicago</option>
      <option value="America/Denver">America/Denver</option>
      <option value="America/Los_Angeles">America/Los_Angeles</option>
      <option value="Europe/London">Europe/London</option>
      <option value="Europe/Paris">Europe/Paris</option>
      <option value="Asia/Tokyo">Asia/Tokyo</option>
      <option value="Australia/Sydney">Australia/Sydney</option>
    </select>
    <button class="btn" id="tzClose">Close</button>
  </div>
  <div class="controls">
    <label for="suit">Suit</label>
    <select id="suit">
      <option value="auto">Auto</option>
      <option value="hearts">Hearts (♥)</option>
      <option value="spades">Spades (♠)</option>
      <option value="diamonds">Diamonds (♦)</option>
      <option value="clubs">Clubs (♣)</option>
      <option value="mixed">Mixed (random per digit)</option>
    </select>
    <select id="mixedAction" style="display:none">
      <option value="keep">Keep</option>
      <option value="randomize">Randomize</option>
    </select>
  </div>
<script>
const BG = "#0b1020";
const GRID_OFF = "#142046";
const BORDER = "#6d7cff";
const RED = "#ff3355";
const WHITE = "#e5e7eb";
const GREEN = "#22c55e";
const YELLOW = "#facc15";
const ACCENT = "#9ae6b4";

const canvas = document.getElementById("c");
const ctx = canvas.getContext("2d");
let scale = 1;

// Each clock digit is a card.
const layout = ["d","d",":","d","d",":","d","d"];

const SUITS = {
  hearts:   {sym:"♥", color: RED},
  spades:   {sym:"♠", color: WHITE},
  diamonds: {sym:"♦", color: YELLOW},
  clubs:    {sym:"♣", color: GREEN},
};
const suitSelect = document.getElementById("suit");
const mixedAction = document.getElementById("mixedAction");
const DEFAULT_SUIT = "__DEFAULT_SUIT__";
const DIGIT_POS = [0,1,3,4,6,7]; // indexes in chars/layout that are digits
const tzBtn = document.getElementById("tzBtn");
const tzPanel = document.getElementById("tzPanel");
const tzSelect = document.getElementById("tz");
const tzClose = document.getElementById("tzClose");
const DEFAULT_TZ = "__DEFAULT_TZ__";

function safeGetStoredSuit(){
  try { return localStorage.getItem("cardClock.suit"); } catch { return null; }
}
function safeSetStoredSuit(v){
  try { localStorage.setItem("cardClock.suit", v); } catch {}
}
function safeGetStoredMixed(){
  try { return localStorage.getItem("cardClock.mixedSuits"); } catch { return null; }
}
function safeSetStoredMixed(v){
  try { localStorage.setItem("cardClock.mixedSuits", v); } catch {}
}
function safeGetStoredTZ(){
  try { return localStorage.getItem("cardClock.tz"); } catch { return null; }
}
function safeSetStoredTZ(v){
  try { localStorage.setItem("cardClock.tz", v); } catch {}
}

function getSuitChoice(){
  const v = (suitSelect && suitSelect.value) ? suitSelect.value : "auto";
  return (v in SUITS || v === "auto" || v === "mixed") ? v : "auto";
}

function getTZChoice(){
  const v = (tzSelect && tzSelect.value) ? tzSelect.value : "local";
  return v || "local";
}

function randomSuitKey(){
  const keys = Object.keys(SUITS);
  return keys[(Math.random()*keys.length)|0];
}

function loadOrCreateMixedMap(forceRandomize){
  let map = null;
  if (!forceRandomize){
    const raw = safeGetStoredMixed();
    if (raw){
      try { map = JSON.parse(raw); } catch { map = null; }
    }
  }
  if (!map || typeof map !== "object"){
    map = {};
    for (const pos of DIGIT_POS) map[pos] = randomSuitKey();
    safeSetStoredMixed(JSON.stringify(map));
  }
  // Ensure all digit positions exist
  let changed = false;
  for (const pos of DIGIT_POS){
    if (!map[pos] || !(map[pos] in SUITS)){
      map[pos] = randomSuitKey();
      changed = true;
    }
  }
  if (changed) safeSetStoredMixed(JSON.stringify(map));
  return map;
}

function suitForSecond(sec){
  const choice = getSuitChoice();
  if (choice !== "auto"){
    if (choice === "mixed"){
      // For mixed we don't use a single suit; caller will choose per digit.
      return ["", WHITE];
    }
    const s = SUITS[choice];
    return [s.sym, s.color];
  }
  // Auto: alternate red hearts and black spades.
  return (sec % 2 === 0) ? [SUITS.hearts.sym, SUITS.hearts.color] : [SUITS.spades.sym, SUITS.spades.color];
}

function digitToRank(d){
  // Make the digit feel like a card rank.
  // 0 -> "10", 1 -> "A", 2-9 -> "2"-"9"
  if (d === "0") return "10";
  if (d === "1") return "A";
  return d;
}

function roundRect(x,y,w,h,r){
  const rr = Math.min(r, w/2, h/2);
  ctx.beginPath();
  ctx.moveTo(x+rr, y);
  ctx.arcTo(x+w, y, x+w, y+h, rr);
  ctx.arcTo(x+w, y+h, x, y+h, rr);
  ctx.arcTo(x, y+h, x, y, rr);
  ctx.arcTo(x, y, x+w, y, rr);
  ctx.closePath();
}

function drawMiniCard(x,y,w,h,rank,suitSymbol,suitColor){
  // Card body
  roundRect(x, y, w, h, 14*scale);
  ctx.fillStyle = GRID_OFF;
  ctx.fill();
  ctx.lineWidth = 3*scale;
  ctx.strokeStyle = BORDER;
  ctx.stroke();

  // Subtle scanline-ish texture
  ctx.save();
  ctx.globalAlpha = 0.18;
  ctx.strokeStyle = (suitColor === RED) ? ACCENT : "#22c55e";
  ctx.lineWidth = 1*scale;
  for (let yy = y + 10*scale; yy < y + h; yy += 10*scale){
    ctx.beginPath();
    ctx.moveTo(x + 10*scale, yy);
    ctx.lineTo(x + w - 10*scale, yy);
    ctx.stroke();
  }
  ctx.restore();

  // Corner rank+suit
  ctx.fillStyle = suitColor;
  ctx.font = `bold ${18*scale}px Courier New, monospace`;
  ctx.textAlign = "left";
  ctx.textBaseline = "top";
  ctx.fillText(rank, x + 12*scale, y + 10*scale);
  ctx.font = `bold ${18*scale}px Courier New, monospace`;
  ctx.fillText(suitSymbol, x + 12*scale, y + 30*scale);

  ctx.save();
  ctx.translate(x + w, y + h);
  ctx.rotate(Math.PI);
  ctx.fillStyle = suitColor;
  ctx.font = `bold ${18*scale}px Courier New, monospace`;
  ctx.textAlign = "left";
  ctx.textBaseline = "top";
  ctx.fillText(rank, 12*scale, 10*scale);
  ctx.fillText(suitSymbol, 12*scale, 30*scale);
  ctx.restore();

  // Center rank
  ctx.fillStyle = suitColor;
  ctx.font = `900 ${64*scale}px Courier New, monospace`;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(rank, x + w/2, y + h/2 - 6*scale);

  // Center suit overlay
  ctx.globalAlpha = 0.85;
  ctx.fillStyle = suitColor;
  ctx.font = `900 ${44*scale}px Courier New, monospace`;
  ctx.fillText(suitSymbol, x + w/2, y + h/2 + 44*scale);
  ctx.globalAlpha = 1;
}

function drawColon(x,y,w,h,suitSymbol,suitColor){
  // Two small pips between cards
  const cx = x + w/2;
  ctx.fillStyle = suitColor;
  ctx.font = `900 ${28*scale}px Courier New, monospace`;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(suitSymbol, cx, y + h*0.38);
  ctx.fillText(suitSymbol, cx, y + h*0.62);
}

function resize(){
  const w = Math.min(window.innerWidth, 1200);
  const h = Math.min(window.innerHeight, 520);
  canvas.width = w;
  canvas.height = h;
  // Basic scale knob so the card sizes stay sane across windows.
  scale = Math.max(0.8, Math.min(1.6, Math.min(w/900, h/320)));
}
window.addEventListener("resize", resize);
resize();

// Init suit selector (default -> stored -> fallback)
if (suitSelect){
  const stored = safeGetStoredSuit();
  const valid = (v)=> (v in SUITS || v === "auto" || v === "mixed");
  const initial = (stored && valid(stored)) ? stored : DEFAULT_SUIT;
  suitSelect.value = valid(initial) ? initial : "auto";
  suitSelect.addEventListener("change", () => safeSetStoredSuit(getSuitChoice()));
}
if (mixedAction){
  mixedAction.addEventListener("change", () => {
    if (getSuitChoice() === "mixed" && mixedAction.value === "randomize"){
      loadOrCreateMixedMap(true);
      mixedAction.value = "keep";
    }
  });
}

function syncMixedUI(){
  if (!mixedAction) return;
  const isMixed = (getSuitChoice() === "mixed");
  mixedAction.style.display = isMixed ? "inline-block" : "none";
}
if (suitSelect){
  suitSelect.addEventListener("change", syncMixedUI);
}
syncMixedUI();

// Init timezone picker + button
if (tzSelect){
  const storedTZ = safeGetStoredTZ();
  const initialTZ = storedTZ ? storedTZ : DEFAULT_TZ;
  // If initial isn't in list, keep it but still allow custom input via prompt.
  const optionValues = Array.from(tzSelect.options).map(o => o.value);
  if (optionValues.includes(initialTZ)){
    tzSelect.value = initialTZ;
  } else if (initialTZ){
    const opt = document.createElement("option");
    opt.value = initialTZ;
    opt.textContent = initialTZ;
    tzSelect.appendChild(opt);
    tzSelect.value = initialTZ;
  }
  tzSelect.addEventListener("change", () => safeSetStoredTZ(getTZChoice()));
}

function setTZPanelOpen(open){
  if (!tzPanel) return;
  tzPanel.style.display = open ? "flex" : "none";
}
if (tzBtn){
  tzBtn.addEventListener("click", () => {
    const open = tzPanel && tzPanel.style.display !== "flex";
    setTZPanelOpen(open);
  });
  tzBtn.addEventListener("contextmenu", (e) => {
    // Right-click lets you type any IANA timezone string.
    e.preventDefault();
    const current = getTZChoice();
    const next = prompt("Enter IANA timezone (e.g. UTC, America/New_York, Asia/Tokyo):", current);
    if (next && tzSelect){
      const val = next.trim();
      if (val){
        const optionValues = Array.from(tzSelect.options).map(o => o.value);
        if (!optionValues.includes(val)){
          const opt = document.createElement("option");
          opt.value = val;
          opt.textContent = val;
          tzSelect.appendChild(opt);
        }
        tzSelect.value = val;
        safeSetStoredTZ(val);
      }
    }
  });
}
if (tzClose){
  tzClose.addEventListener("click", () => setTZPanelOpen(false));
}

// Time formatter cache
const dtfCache = new Map();
function getTimePartsInTZ(date, tz){
  if (!tz || tz === "local"){
    const hh = String(date.getHours()).padStart(2,"0");
    const mm = String(date.getMinutes()).padStart(2,"0");
    const ss = String(date.getSeconds()).padStart(2,"0");
    return [hh, mm, ss];
  }
  let fmt = dtfCache.get(tz);
  if (!fmt){
    fmt = new Intl.DateTimeFormat("en-US", {
      timeZone: tz,
      hour12: false,
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
    dtfCache.set(tz, fmt);
  }
  const parts = fmt.formatToParts(date);
  const get = (type)=> (parts.find(p=>p.type===type)?.value ?? "00");
  return [get("hour"), get("minute"), get("second")];
}

function tick(){
  const now = new Date();
  const [hh, mm, ss] = getTimePartsInTZ(now, getTZChoice());
  const chars = [hh[0],hh[1],":",mm[0],mm[1],":",ss[0],ss[1]];

  const suitChoice = getSuitChoice();
  const [suitSymbol, suitColor] = suitForSecond(now.getSeconds());
  const mixedMap = (suitChoice === "mixed") ? loadOrCreateMixedMap(false) : null;

  ctx.fillStyle = BG;
  ctx.fillRect(0,0,canvas.width,canvas.height);

  // Card sizes / layout
  const cardW = 92 * scale;
  const cardH = 152 * scale;
  const gap = 16 * scale;
  const colonW = 26 * scale;
  const outerPad = 26 * scale;
  const totalW = (cardW*6) + (gap*7) + (colonW*2);

  const startX = (canvas.width - totalW)/2;
  const startY = (canvas.height - cardH)/2;

  // Outer frame (like the original)
  roundRect(startX - outerPad, startY - outerPad, totalW + outerPad*2, cardH + outerPad*2, 18*scale);
  ctx.strokeStyle = BORDER;
  ctx.lineWidth = 3*scale;
  ctx.stroke();
  ctx.fillStyle = (suitChoice === "mixed") ? BORDER : suitColor;
  ctx.font = `900 ${22*scale}px Courier New, monospace`;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  if (suitChoice !== "mixed"){
    ctx.fillText(suitSymbol, startX - outerPad/2, startY - outerPad/2);
    ctx.fillText(suitSymbol, startX + totalW + outerPad/2, startY - outerPad/2);
    ctx.fillText(suitSymbol, startX - outerPad/2, startY + cardH + outerPad/2);
    ctx.fillText(suitSymbol, startX + totalW + outerPad/2, startY + cardH + outerPad/2);
  } else {
    ctx.fillText("♣♦♥♠", startX - outerPad/2, startY - outerPad/2);
    ctx.fillText("♣♦♥♠", startX + totalW + outerPad/2, startY - outerPad/2);
    ctx.fillText("♣♦♥♠", startX - outerPad/2, startY + cardH + outerPad/2);
    ctx.fillText("♣♦♥♠", startX + totalW + outerPad/2, startY + cardH + outerPad/2);
  }

  let x = startX;
  for (let i=0;i<layout.length;i++){
    const ch = chars[i];
    if (layout[i] === "d"){
      const rank = digitToRank(ch);
      if (suitChoice === "mixed"){
        const key = mixedMap && mixedMap[i] && (mixedMap[i] in SUITS) ? mixedMap[i] : "spades";
        const s = SUITS[key];
        drawMiniCard(x, startY, cardW, cardH, rank, s.sym, s.color);
      } else {
        drawMiniCard(x, startY, cardW, cardH, rank, suitSymbol, suitColor);
      }
      x += cardW + gap;
    } else {
      if (suitChoice === "mixed"){
        // For mixed mode, pick colon pips based on the next digit's suit.
        const nextDigitPos = (i === 2) ? 3 : 6;
        const key = mixedMap && mixedMap[nextDigitPos] && (mixedMap[nextDigitPos] in SUITS) ? mixedMap[nextDigitPos] : "spades";
        const s = SUITS[key];
        drawColon(x, startY, colonW, cardH, s.sym, s.color);
      } else {
        drawColon(x, startY, colonW, cardH, suitSymbol, suitColor);
      }
      x += colonW + gap;
    }
  }

  requestAnimationFrame(tick);
}
tick();

window.addEventListener("keydown", (e)=>{ if (e.key === "Escape") window.close(); });
</script>
</body>
</html>
"""
    html = html.replace("__DEFAULT_SUIT__", suit)
    html = html.replace("__DEFAULT_TZ__", "local")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)
    abs_path = os.path.abspath(out_path)
    file_url = "file://" + abs_path

    # Try the stdlib opener first; if it can't (or we're in a restricted
    # environment), fall back to the platform opener.
    opened = False
    try:
        opened = webbrowser.open(file_url)
    except Exception:
        opened = False

    if not opened and sys.platform == "darwin":
        try:
            subprocess.run(["open", abs_path], check=False)
            opened = True
        except Exception:
            opened = False

    if not opened:
        print(f"Wrote {abs_path}")
        print(f"Open it in a browser: {file_url}")


def _should_avoid_tk() -> bool:
    """
    Some macOS Python/Tk combinations hard-abort on Tk() with a version check
    (exit code 134). We can't catch SIGABRT in-process reliably, so avoid Tk
    in "auto" mode for known-bad combinations and fall back to CLI.
    """
    if tk is None:
        return True
    if sys.platform != "darwin":
        return False

    # Most conservative: Apple/system Python's Tk can hard-abort on some macOS builds.
    # If the user explicitly wants Tk, they can pass --mode tk.
    exe = sys.executable or ""
    base = sys.base_prefix or ""
    if (
        exe.startswith("/usr/bin/python3")
        or "/System/Library/Frameworks/Python.framework" in exe
        or "/Library/Developer/CommandLineTools/Library/Frameworks/Python3.framework" in exe
    ):
        return True
    if "/System/Library/Frameworks/Python.framework" in base:
        return True
    if "/Library/Developer/CommandLineTools/Library/Frameworks/Python3.framework" in base:
        return True

    # If we can parse a version, we can make a conservative call on macOS 15+.
    mac_ver = platform.mac_ver()[0]  # e.g. "15.7.4"
    try:
        major = int(mac_ver.split(".")[0])
    except Exception:
        major = None

    # Conservative: system python + macOS 15+ has been observed to abort on Tk().
    if major is not None and major >= 15 and sys.executable.startswith("/usr/bin/python3"):
        return True

    return False


def main():
    parser = argparse.ArgumentParser(description="Card Coder Clock (Tk GUI or CLI fallback)")
    parser.add_argument(
        "--mode",
        choices=["auto", "tk", "cli", "web"],
        default="auto",
        help="Run mode. 'auto' uses Tk when safe, otherwise CLI. 'web' opens a browser window.",
    )
    parser.add_argument(
        "--suit",
        default="auto",
        help="For --mode web: choose suit (auto/hearts/spades/diamonds/clubs/mixed).",
    )
    parser.add_argument("--refresh", type=float, default=0.25, help="Refresh interval (seconds).")
    args = parser.parse_args()

    if args.mode == "cli":
        run_cli_clock(refresh_s=args.refresh)
        return
    if args.mode == "web":
        run_web_clock(suit=args.suit)
        return

    if args.mode == "auto" and _should_avoid_tk():
        run_cli_clock(refresh_s=args.refresh)
        return

    if tk is None:
        raise SystemExit(
            "Tkinter is not available in this Python (missing _tkinter). "
            "Try: /usr/bin/python3 card_clock_coder_art.py --mode cli"
        )

    try:
        root = tk.Tk()
    except Exception as e:
        raise SystemExit(
            "Tkinter could not start in this environment. "
            "Try: python3 card_clock_coder_art.py --mode cli"
        ) from e

    # Slightly reduce flicker
    try:
        root.wm_attributes("-transparentcolor", BG)
    except tk.TclError:
        pass

    CardCoderClock(root)
    root.mainloop()


if __name__ == "__main__":
    main()

