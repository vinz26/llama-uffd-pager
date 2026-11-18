// Build the 15-minute deck: results/presentation/deck_v3/llama_pager_15min.pptx
//
//   python3 scripts/deck_v3/prep_data.py      # numbers from plotted_data.csv -> data.json
//   python3 scripts/deck_v3/make_charts.py    # chart PNGs from data.json
//   NODE_PATH=<dir with pptxgenjs>/node_modules node scripts/deck_v3/build_deck.js
// (scripts/deck_v3/build.sh runs all three.)
//
// Charts are images made by make_charts.py (Keynote 13 shows pptxgenjs bar and line charts blank);
// diagrams and all text are native, editable shapes.
// Slide 2 quotes the E13 trace's median eviction gap (prep_data.py: e13_layer0). Slide 20 shows E13's
// reads with and without MADV_SEQUENTIAL, and slide 21 shows E14 (results/e14_hints/runs). The deck has
// no backup slides (Smruthi removed them on 2026-11-18).
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");

const ROOT = path.resolve(__dirname, "..", "..");
const OUT = path.join(ROOT, "results", "presentation", "deck_v3");
const D = JSON.parse(fs.readFileSync(path.join(OUT, "data.json"), "utf8"));
const SKILL_THEME = process.env.APPLY_THEME_JS; // path to the pptx skill's apply_theme.js (optional)

const THEME = {
  name: "Layer pager",
  headFontFace: "Calibri",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "172B3A", lt1: "FFFFFF", dk2: "566574", lt2: "EEF2F6",
    accent1: "2475C5", // pager, kept layers
    accent2: "C85B28", // unmodified llama.cpp, problems
    accent3: "15856B", // swap; loading ahead
    accent4: "8763AD", // huge pages, 8B, read ratio
    accent5: "A7B4C0", // neutral grey
    accent6: "D99A1E", // tripwire
    hlink: "2475C5", folHlink: "8763AD",
  },
};
const HEX = {
  ink: "172B3A", muted: "566574", grid: "DFE5EA", pale: "EEF2F6",
  blue: "2475C5", orange: "C85B28", green: "15856B", purple: "8763AD", grey: "A7B4C0", amber: "D99A1E",
  lightBlue: "79B9F5", darkLine: "3A4F63",
};

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5 in
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "A layer-aware pager for llama.cpp";
pres.author = "Smruthi Bangalore Thandava Murthy and Vineeta Vishwas Bhujle";
const C = pres.SchemeColor;
const W = 13.333, MX = 0.6, RIGHT = W - MX, CW = RIGHT - MX;

// ---------- layouts ----------
// NC State banner across the top of every layout: a red bar (the university red, sampled from the
// banner image Smruthi supplied) with the wordmark cut from that image, centered.
const BANNER_H = 0.5, WM_H = 0.247, WM_W = WM_H * 373 / 43;
const banner = () => [
  { rect: { x: 0, y: 0, w: W, h: BANNER_H, fill: { color: "BB271A" } } },
  { image: { x: (W - WM_W) / 2, y: (BANNER_H - WM_H) / 2, w: WM_W, h: WM_H,
    path: path.join(OUT, "assets", "ncstate_wordmark.png"), altText: "NC State University" } },
];
pres.defineSlideMaster({
  title: "TITLE_DARK",
  background: { color: HEX.ink },
  objects: banner().concat([{ placeholder: { options: { name: "title", type: "title", x: 0.8, y: 1.75, w: 11.7, h: 1.1,
    fontSize: 48, bold: true, color: C.background1, valign: "middle", align: "left", margin: 0 }, text: "" } }]),
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: "FFFFFF" },
  objects: banner().concat([{ placeholder: { options: { name: "title", type: "title", x: MX, y: 0.6, w: CW, h: 0.72,
    fontSize: 34, bold: true, color: C.text1, valign: "middle", align: "left", margin: 0 }, text: "" } }]),
  slideNumber: { x: 12.23, y: 6.98, w: 0.5, h: 0.3, fontSize: 11, color: HEX.muted, align: "right" },
});
pres.defineSlideMaster({
  title: "CLOSING_DARK",
  background: { color: HEX.ink },
  objects: banner().concat([{ placeholder: { options: { name: "title", type: "title", x: 0.8, y: 0.65, w: 11.7, h: 0.85,
    fontSize: 36, bold: true, color: C.background1, valign: "middle", align: "left", margin: 0 }, text: "" } }]),
  slideNumber: { x: 12.23, y: 6.98, w: 0.5, h: 0.3, fontSize: 11, color: HEX.grey, align: "right" },
});

// ---------- helpers ----------
const S1 = "Part 1 · Problem and design (Smruthi)";
const S2 = "Part 2 · Evaluation (Vineeta)";
pres.addSection({ title: S1 });
pres.addSection({ title: S2 });
let nameCounter = 0;
const nm = (p) => `${p}_${++nameCounter}`;

function content(title, section) {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  s.addText(title, { placeholder: "title" });
  return s;
}
function txt(s, text, o) {
  s.addText(text, Object.assign({ isTextBox: true, margin: 0, fontSize: 16, color: C.text1, valign: "top",
    objectName: nm("text") }, o));
}
// Smruthi asked for no bottom line on any slide (2026-11-18). caption() no longer draws anything.
// It keeps the text, and the end of the script adds it to that slide's speaker notes as
// "Details, if asked", after the slide's own notes.
const DETAILS = [];
function caption(s, text) {
  DETAILS.push([s, text]);
}
function rect(s, x, y, w, h, fill, o = {}) {
  s.addShape(o.rounded ? pres.shapes.ROUNDED_RECTANGLE : pres.shapes.RECTANGLE, Object.assign({
    x, y, w, h, fill: fill, line: o.line || { type: "none" }, objectName: nm("shape"),
  }, o.rounded ? { rectRadius: 0.08 } : {}));
}
// A box with a bold heading and an optional second line.
function box(s, x, y, w, h, head, sub, o = {}) {
  const runs = [{ text: head, options: { bold: true, fontSize: o.size || 18, color: o.color || C.text1,
    breakLine: !!sub } }];
  if (sub) runs.push({ text: sub, options: { fontSize: o.subSize || 14, color: o.subColor || C.text2 } });
  s.addText(runs, { shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.08, x, y, w, h,
    fill: o.fill || { color: C.background2 }, line: o.line || { type: "none" },
    align: o.align || "left", valign: "middle", margin: [6, 12, 6, 12], paraSpaceAfter: 2,
    objectName: nm("box") });
}
function arrow(s, x1, y1, x2, y2, o = {}) {
  // Only horizontal or vertical arrows are used; the head goes at (x2, y2).
  const left = x2 < x1, up = y2 < y1;
  s.addShape(pres.shapes.LINE, {
    x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1),
    line: { color: o.color || HEX.muted, width: o.width || 2, dashType: o.dash || "solid",
      endArrowType: (left || up) ? undefined : (o.noHead ? undefined : "triangle"),
      beginArrowType: (left || up) ? (o.noHead ? undefined : "triangle") : undefined },
    objectName: nm("arrow"),
  });
}
// Big number with a label underneath.
function stat(s, x, y, w, big, label, color, o = {}) {
  txt(s, big, { x, y, w, h: o.bigH || 0.85, fontSize: o.bigSize || 48, bold: true, color: color || C.accent1,
    valign: "bottom" });
  txt(s, label, { x, y: y + (o.bigH || 0.85) + 0.05, w, h: o.labelH || 0.7, fontSize: o.labelSize || 15,
    color: C.text2 });
}
// Colored legend row drawn as text, shared by several charts on a slide.
function legend(s, x, y, items) {
  const runs = [];
  items.forEach(([label, color, mark], i) => {
    runs.push({ text: (mark || "■") + " ", options: { color, fontSize: 16, bold: !!mark } });
    runs.push({ text: label + (i < items.length - 1 ? "      " : ""), options: { color: HEX.ink, fontSize: 15 } });
  });
  txt(s, runs, { x, y, w: 9, h: 0.35, valign: "middle" });
}

// Charts are PNGs drawn at their slide size by make_charts.py (same data as presentation_graphs.pdf).
function img(s, name, x, y, w, h, alt) {
  s.addImage({ path: path.join(OUT, "assets", `${name}.png`), x, y, w, h, altText: alt, objectName: name });
}
const r0 = (x) => Math.round(x).toLocaleString("en-US");
const r2 = (x) => x.toFixed(2);

// ---------- 1. Title ----------
{
  const s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: S1 });
  s.addText("A layer-aware pager for llama.cpp", { placeholder: "title" });
  txt(s, "Streaming model layers with userfaultfd so llama.cpp runs fast in limited memory",
    { x: 0.8, y: 2.95, w: 11.7, h: 0.55, fontSize: 22, color: "CADCF0", valign: "middle" });
  // Motif: the 3B model's 28 layers at a 50% budget (kept = light blue, window = outlined).
  const kept = [1, 5, 8, 12, 15, 19, 22, 26];
  for (let i = 0; i < 28; i++) {
    const x = 0.8 + i * 0.415;
    const isKept = kept.includes(i), isWin = i === 10 || i === 11;
    rect(s, x, 4.2, 0.34, 0.34, { color: isKept ? HEX.lightBlue : HEX.ink },
      { line: { color: isKept ? HEX.lightBlue : isWin ? HEX.lightBlue : HEX.darkLine, width: isWin ? 2 : 1 } });
  }
  const person = (name, id, last) => [
    { text: name, options: { color: C.background1 } },
    { text: `  (${id})`, options: { color: HEX.grey, breakLine: !last } },
  ];
  txt(s, person("Smruthi Bangalore Thandava Murthy", "sbangal6").concat(
    person("Vineeta Vishwas Bhujle", "vbhujle", true)),
    { x: 0.8, y: 5.3, w: 11.7, h: 1.0, fontSize: 20, valign: "top", paraSpaceAfter: 6 });
  s.addNotes([
    "[0:00–0:15] Smruthi.",
    "We're Smruthi and Vineeta. Our project changes how llama.cpp gets its model weights into memory: a userfaultfd pager decides which layers stay in memory and streams the rest in just before they're needed, so the model runs fast under a tight memory limit and still writes the same text.",
    "The squares under the title are the 3B model's 28 layers: the filled ones stay in memory, the outlined pair is the streaming window. You'll see this picture again.",
  ].join("\n\n"));
}

// ---------- 2. The problem: numbers, why (LRU on a loop), and the trace that confirms it ----------
{
  const s = content("A memory limit made llama.cpp 16× slower", S1);
  txt(s, "3B model, no memory limit", { x: 0.6, y: 1.55, w: 4.2, h: 0.35, fontSize: 16, color: C.text2 });
  txt(s, [{ text: "15.19", options: { fontSize: 54, bold: true, color: C.text1 } },
    { text: "  tokens/s", options: { fontSize: 18, color: C.text2 } }], { x: 0.6, y: 1.9, w: 4.2, h: 0.95, valign: "bottom" });
  txt(s, "3B model, 1.2 GB memory limit", { x: 0.6, y: 3.05, w: 4.2, h: 0.35, fontSize: 16, color: C.text2 });
  txt(s, [{ text: "0.96", options: { fontSize: 54, bold: true, color: HEX.orange } },
    { text: "  tokens/s", options: { fontSize: 18, color: C.text2 } }], { x: 0.6, y: 3.4, w: 4.2, h: 0.95, valign: "bottom" });
  txt(s, [{ text: "For every token, it read about 2 GB from disk. ", options: { bold: true, color: HEX.orange } },
    { text: "That's the whole model." }],
    { x: 0.6, y: 4.6, w: 4.0, h: 0.9, fontSize: 18 });

  // Right: why. Linux evicts the least recently used page, and decoding loops over the layers.
  const X0 = 5.0, SW = 7.73;
  txt(s, "Why it happens", { x: X0, y: 1.5, w: SW, h: 0.45, fontSize: 20, bold: true });
  txt(s, "llama.cpp maps the model file, so Linux decides which pages stay in RAM. When RAM fills up, Linux evicts the least recently used pages. But decoding goes through layers 0 to 27 in a loop.",
    { x: X0, y: 1.98, w: SW, h: 0.95, fontSize: 16 });
  const labels = ["L0", "L1", "L2", "L3", "…", "L24", "L25", "L26", "L27"];
  const by = 3.5, sw = 0.74, gap = 0.12;
  labels.forEach((l, i) => {
    const x = X0 + i * (sw + gap);
    const first = i === 0, last = i === labels.length - 1;
    s.addText(l, { shape: pres.shapes.RECTANGLE, x, y: by, w: sw, h: 0.62, fontSize: 15, bold: true, align: "center",
      valign: "middle", margin: 0, color: first ? HEX.orange : C.text1,
      fill: { color: first ? "FBE9E0" : last ? "DCEAF8" : C.background2 },
      line: first ? { color: HEX.orange, width: 1.5 } : last ? { color: HEX.blue, width: 1.5 } : { type: "none" },
      objectName: nm("layer") });
  });
  const x0 = X0 + sw / 2, x27 = X0 + 8 * (sw + gap) + sw / 2;
  txt(s, "Evicted first (least recently used)", { x: X0, y: by - 0.45, w: 4.2, h: 0.35, fontSize: 14, color: HEX.orange, bold: true });
  txt(s, "Being computed now", { x: x27 - 2.0, y: by - 0.45, w: 2.4, h: 0.35, fontSize: 14, color: HEX.blue, bold: true, align: "right" });
  // Loop back from L27 to L0.
  arrow(s, x27, by + 0.66, x27, by + 1.0, { noHead: true, color: HEX.ink });
  arrow(s, x27, by + 1.0, x0, by + 1.0, { noHead: true, color: HEX.ink });
  arrow(s, x0, by + 1.0, x0, by + 0.68, { color: HEX.ink });
  txt(s, "The next token starts over at L0, which Linux just evicted", { x: (x0 + x27) / 2 - 3.15, y: by + 1.07, w: 6.3,
    h: 0.35, fontSize: 14, color: C.text1, align: "center" });
  const gapS = (Math.round(D.e13_layer0.gap_median_s * 10) / 10).toString();
  box(s, X0, 5.25, SW, 1.2, "A kernel trace confirms it",
    `Linux evicts each layer, oldest first, about ${gapS} s before the next token needs it.`,
    { fill: { color: "FBE9E0" }, color: HEX.orange, size: 18, subSize: 16, subColor: C.text1 });
  caption(s, "Left: an early test of unmodified llama.cpp. The kernel trace ran unmodified llama.cpp with half of the 3B weights allowed in memory.");
  s.addNotes([
    "[0:15–1:05]",
    "This is what started the project. On the 3B model with no memory limit we got 15 tokens per second. With a 1.2 GB limit we got under one token per second, which is 16 times slower. For every token it read about 2 GB from disk, which is the whole model.",
    "Why? llama.cpp maps the model file, so Linux decides which pages stay in RAM, and when RAM is full it throws out the page used longest ago. Decoding is a loop. Every token runs layer 0 to layer 27, then starts again. If the model doesn't fit, the page used longest ago is layer 0, and that's the very next one the loop needs.",
    "A kernel trace confirmed it. Linux evicts each layer about half a second before the next token needs it again, and over the whole run it read 17.9 times the model's size. So the disk isn't the problem. The problem is that Linux throws out the very layer it needs next.",
  ].join("\n\n"));
}

// ---------- 3. Approach ----------
{
  const s = content("Our pager decides what stays in memory, not Linux", S1);
  // The model file and the compute threads are drawn once, with today's path above and ours below.
  const ends = 2.0, lb = [3.15, 6.94], lw = 3.24, top = 1.9, bh = 1.1, y1 = top, y2 = 3.6;
  box(s, 0.6, top, ends, y2 + bh - top, "Model file", "The same file on disk", { align: "center" });
  box(s, 10.73, top, ends, y2 + bh - top, "Compute threads", "Unchanged, and they see the same bytes",
    { align: "center" });
  txt(s, "Today", { x: lb[0], y: y1 - 0.36, w: 4, h: 0.32, fontSize: 15, bold: true, color: C.text2 });
  box(s, lb[0], y1, lw, bh, "mmap()", "llama.cpp maps the file into memory");
  box(s, lb[1], y1, lw, bh, "Linux page cache", "Linux decides what stays in RAM", { fill: { color: "FBE9E0" } });
  txt(s, "With our pager", { x: lb[0], y: y2 - 0.36, w: 4, h: 0.32, fontSize: 15, bold: true, color: HEX.blue });
  box(s, lb[0], y2, lw, bh, "Our pager", "Reads the weights from disk", { fill: { color: "DCEAF8" } });
  box(s, lb[1], y2, lw, bh, "userfaultfd region", "Our pager decides what stays in RAM", { fill: { color: "DCEAF8" } });
  [[y1 + bh / 2, HEX.muted], [y2 + bh / 2, HEX.blue]].forEach(([y, color]) => {
    arrow(s, 0.6 + ends + 0.04, y, lb[0] - 0.04, y, { color });
    arrow(s, lb[0] + lw + 0.04, y, lb[1] - 0.04, y, { color });
    arrow(s, lb[1] + lw + 0.04, y, 10.73 - 0.04, y, { color });
  });
  box(s, 0.6, 5.2, 12.13, 1.3, "What userfaultfd does",
    "When a thread touches a page that isn't filled yet, Linux pauses it and tells our pager. The pager copies in the right bytes, and the thread carries on.",
    { size: 18, subSize: 16, subColor: C.text1 });
  s.addNotes([
    "[1:05–2:10]",
    "The top path is what llama.cpp does today. It doesn't read the model into its own buffers. It calls mmap, so the file looks like memory. Linux brings pages in from disk the first time a thread touches them, and Linux decides what stays.",
    "Our idea is to take that decision away from Linux. In the bottom path, llama.cpp gets an empty memory region instead of mapping the file, and our pager fills it.",
    "userfaultfd is the Linux feature that makes this possible. When a thread touches a page in that region that isn't filled yet, Linux pauses the thread and tells our pager. The pager copies in the bytes from the file, and the thread carries on.",
    "Two things worth saying. The change to llama.cpp is one mmap call, and the compute code doesn't change. And because every page is filled with the file's real bytes, the output can't change either. A bad eviction only costs time.",
  ].join("\n\n"));
}

// ---------- 4. Policy ----------
{
  const s = content("Keep some layers, stream the rest", S1);
  const kept = [1, 5, 8, 12, 15, 19, 22, 26];
  const n = 28, sq = 0.37, g = 0.054, x0 = (W - (n * sq + (n - 1) * g)) / 2, y0 = 2.2;
  for (let i = 0; i < n; i++) {
    const x = x0 + i * (sq + g), isKept = kept.includes(i), isWin = i === 10 || i === 11;
    s.addText(String(i), { shape: pres.shapes.RECTANGLE, x, y: y0, w: sq, h: 0.6, fontSize: 12, bold: isKept || isWin,
      align: "center", valign: "middle", margin: 0,
      color: isKept ? C.background1 : isWin ? HEX.blue : HEX.grey,
      fill: { color: isKept ? HEX.blue : isWin ? "DCEAF8" : "FFFFFF" },
      line: { color: isKept || isWin ? HEX.blue : "C9D2DA", width: isWin ? 2 : 1 }, objectName: nm("layer") });
  }
  const wx = x0 + 10 * (sq + g);
  arrow(s, wx, 2.0, wx + 2 * sq + g, 2.0, { noHead: true, color: HEX.blue, width: 2 });
  txt(s, "window: computing 10, loading 11", { x: wx - 1.2, y: 1.55, w: 3.4, h: 0.35, fontSize: 14, bold: true,
    color: HEX.blue, align: "center" });
  // Legend
  const lg = [["FFFFFF", "C9D2DA", "Not in memory: read when the window reaches it"],
    ["DCEAF8", HEX.blue, "Streaming window: 2 layers"], [HEX.blue, HEX.blue, "Kept (pinned): read once, never again"]];
  lg.forEach(([f, l, t], i) => {
    const x = [0.6, 5.35, 8.95][i];
    rect(s, x, 3.42, 0.28, 0.28, { color: f }, { line: { color: l, width: 1.5 } });
    txt(s, t, { x: x + 0.4, y: 3.38, w: [4.5, 3.4, 4.0][i], h: 0.36, fontSize: 15, valign: "middle" });
  });
  const cards = [
    ["1", "Kept layers are spread evenly", "8 of 28 at this budget: 1, 5, 8, 12, 15, 19, 22, 26. In a simulation, spreading was never worse than bunching."],
    ["2", "The window holds two layers", "One being computed, the next one loading. Its size is 2 × the largest layer."],
    ["3", "Old streamed layers are dropped", "When compute moves on, the pager frees them with MADV_DONTNEED. They're read again next token."],
  ];
  cards.forEach(([num, h, b], i) => {
    const x = 0.6 + i * 4.1;
    rect(s, x, 4.15, 3.93, 2.5, { color: C.background2 }, { rounded: true });
    s.addText(num, { shape: pres.shapes.OVAL, x: x + 0.25, y: 4.35, w: 0.5, h: 0.5, fill: { color: HEX.blue },
      color: C.background1, fontSize: 18, bold: true, align: "center", valign: "middle", margin: 0, objectName: nm("num") });
    txt(s, h, { x: x + 0.9, y: 4.35, w: 2.9, h: 0.5, fontSize: 18, bold: true, valign: "middle" });
    txt(s, b, { x: x + 0.25, y: 5.0, w: 3.45, h: 1.55, fontSize: 15 });
  });
  s.addNotes([
    "[2:10–3:00]",
    "The policy has two parts. Some layers are kept in memory for the whole run, so they're read once and never again. Here, at a 50% budget on 3B, that's 8 of the 28 layers, spread evenly.",
    "Every other layer passes through a two-layer window: one layer being computed while the next one loads. When compute moves on, the old streamed layer is dropped, and it'll be read again on the next token.",
  ].join("\n\n"));
}

// ---------- 5. Budget ----------
{
  const s = content("Planning the memory budget", S1);
  const total = 1128, run = 166, bud = 962, x0 = 0.6, w = CW;
  const wr = w * run / total, wb = w * bud / total;
  txt(s, "3B at a 50% weight budget: the memory limit is 1,128 MB", { x: 0.6, y: 1.45, w: 10, h: 0.4, fontSize: 18, bold: true });
  s.addText("Runtime 166", { shape: pres.shapes.RECTANGLE, x: x0, y: 1.95, w: wr, h: 0.7, fill: { color: "D5DCE3" },
    fontSize: 15, bold: true, align: "center", valign: "middle", margin: 0, color: C.text1, objectName: nm("seg") });
  s.addText("Weight budget 962 MB", { shape: pres.shapes.RECTANGLE, x: x0 + wr, y: 1.95, w: wb, h: 0.7,
    fill: { color: HEX.blue }, fontSize: 17, bold: true, align: "center", valign: "middle", margin: 0, color: C.background1,
    objectName: nm("seg") });
  const bx = x0 + wr;
  arrow(s, bx, 2.68, bx, 3.22, { noHead: true, dash: "dash", color: HEX.grey, width: 1.25 });
  arrow(s, RIGHT, 2.68, RIGHT, 3.22, { noHead: true, dash: "dash", color: HEX.grey, width: 1.25 });
  txt(s, "How the pager splits the weight budget", { x: bx + 0.1, y: 2.75, w: 6, h: 0.4, fontSize: 15, color: C.text2 });
  const parts = [[308.2, "308", "D5DCE3", C.text1, "Non-layer tensors", "always kept"],
    [453.1, "453", HEX.blue, C.background1, "8 kept layers", "read once"],
    [122, "122", "DCEAF8", C.text1, "Window", "2 × 61 MB"],
    [78.7, "79", "FFFFFF", C.text1, "Spare", ""]];
  let x = bx;
  parts.forEach(([v, lab, fill, col, name, sub]) => {
    const pw = wb * v / bud;
    s.addText(lab, { shape: pres.shapes.RECTANGLE, x, y: 3.25, w: pw, h: 0.7, fill: { color: fill },
      line: { color: fill === "FFFFFF" ? HEX.grey : "FFFFFF", width: 1.25, dashType: fill === "FFFFFF" ? "dash" : "solid" },
      fontSize: 16, bold: true, align: "center", valign: "middle", margin: 0, color: col, objectName: nm("seg") });
    txt(s, [{ text: name, options: { bold: true, breakLine: !!sub } }].concat(sub ? [{ text: sub, options: { color: C.text2 } }] : []),
      { x, y: 4.02, w: Math.max(pw, 0.85), h: 0.65, fontSize: 14 });
    x += pw;
  });
  const steps = ["Measure runtime memory separately (KV cache, buffers)", "Always keep non-layer tensors: read every token",
    "Reserve the window: 2 × the largest layer", "Keep as many layers as fit, spread evenly"];
  steps.forEach((t, i) => {
    const sx = 0.6 + i * 3.1;
    box(s, sx, 5.0, 2.75, 1.25, String(i + 1), t, { size: 18, subSize: 15, subColor: C.text1, color: C.accent1 });
    if (i < 3) arrow(s, sx + 2.78, 5.62, sx + 3.07, 5.62);
  });
  txt(s, "8B at 50%: 2,346 MB budget → 693 non-layer, 2 × 132.5 window, 10 of 32 layers kept.",
    { x: 0.6, y: 6.42, w: 12, h: 0.35, fontSize: 15, color: C.text1 });
  caption(s, "All sizes are in MB, taken from the pager's logs. The weight budget is a setting you choose when you start llama.cpp.");
  s.addNotes([
    "[3:00–3:45]",
    "How much does each part get? Here's 3B at a 50% budget. The memory limit is 1,128 MB: 166 for llama.cpp's own runtime memory, and 962 for weights.",
    "The pager fills that in a fixed order. First the non-layer tensors, because they're read every token. Then the two-layer window. Then as many layers as fit, spread evenly. That's 8 layers here, with 79 MB to spare. On 8B the same rule keeps 10 of 32 layers.",
  ].join("\n\n"));
}

// ---------- 6. Fault sequence ----------
{
  const s = content("Serving one page fault", S1);
  const lanes = [["Compute thread", 1.7], ["Kernel", 5.0], ["Pager worker (1 of 3)", 8.3], ["Model file (disk)", 11.45]];
  lanes.forEach(([l, cx], i) => {
    s.addText(l, { shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.08, x: cx - 1.2, y: 1.45, w: 2.4, h: 0.6,
      fill: { color: i === 2 ? HEX.blue : C.background2 }, color: i === 2 ? C.background1 : C.text1,
      fontSize: 16, bold: true, align: "center", valign: "middle", margin: 0, objectName: nm("lane") });
    arrow(s, cx, 2.08, cx, 6.75, { noHead: true, dash: "dash", color: "C9D2DA", width: 1.25 });
  });
  const L = Object.fromEntries(lanes.map(([l, cx]) => [l.split(" ")[0], cx]));
  const msgs = [
    [L.Compute, L.Kernel, 2.75, "1  touches a missing page and blocks"],
    [L.Kernel, L.Pager, 3.5, "2  fault message on the userfaultfd"],
    [L.Pager, L.Model, 4.25, "3  read 8 MB around the page, O_DIRECT"],
    [L.Model, L.Pager, 4.95, "bytes"],
    [L.Pager, L.Kernel, 5.65, "4  UFFDIO_COPY installs the bytes"],
    [L.Kernel, L.Compute, 6.4, "5  the thread wakes and continues"],
  ];
  msgs.forEach(([a, b, y, label]) => {
    const isReturn = label === "bytes";
    arrow(s, a + (b > a ? 0.06 : -0.06), y, b + (b > a ? -0.06 : 0.06), y,
      { color: isReturn ? HEX.grey : HEX.ink, dash: isReturn ? "dash" : "solid", width: isReturn ? 1.5 : 2 });
    txt(s, label, { x: Math.min(a, b) + 0.1, y: y - 0.4, w: Math.abs(b - a) - 0.2, h: 0.34, fontSize: 15,
      bold: !isReturn, color: isReturn ? C.text2 : C.text1, align: "center", valign: "bottom" });
  });
  caption(s, "The 3 workers share one userfaultfd. They handle faults first, then load-ahead jobs, and otherwise wait in poll(). A read never crosses the edge of a layer's piece.");
  s.addNotes([
    "[3:45–4:25]",
    "Here's one fault, step by step. A compute thread touches a page that isn't there and blocks. The kernel sends a message on the userfaultfd. One of our three worker threads picks it up, finds which layer piece the page belongs to, and reads 8 MB around it straight from the file with O_DIRECT, which skips the kernel's page cache.",
    "Then it installs those bytes with the UFFDIO_COPY ioctl, and that wakes the compute thread. The next two slides show why 8 MB and why three workers.",
  ].join("\n\n"));
}

// ---------- 7. Read size (fig 09) ----------
{
  const s = content("8 MB reads were the fastest", S1);
  const f = D.fig09, keys = ["normal", "dio4096", "dio8192", "dio16384"];
  img(s, "c09_read_size", 0.6, 1.45, 8.1, 5.3, `Bar chart, ms per token: unmodified ${r0(f.normal.mean)}, ` +
    `4 MB reads ${r0(f.dio4096.mean)}, 8 MB ${r0(f.dio8192.mean)}, 16 MB ${r0(f.dio16384.mean)}.`);
  stat(s, 9.2, 1.6, 3.5, "1.48×", "faster than unmodified with 8 MB reads (733 vs 1,088 ms per token)", HEX.blue);
  txt(s, [
    { text: "One fault brings in 8\u00A0MB instead of 4\u00A0KB: thousands fewer trips to user space.", options: { breakLine: true } },
    { text: " ", options: { breakLine: true, fontSize: 8 } },
    { text: "16 MB used more buffer memory and wasn't faster." },
  ], { x: 9.2, y: 3.45, w: 3.5, h: 2.6, fontSize: 16 });
  caption(s, "3B model, 50% budget, 4 compute threads, measured before loading ahead was added. Average of 3 runs.");
  s.addNotes([
    "[4:25–4:50]",
    "Why 8 MB? We tried 4, 8 and 16 MB reads, all with O_DIRECT, before loading ahead existed. 8 MB had the lowest time, 1.48 times faster than unmodified. 16 MB used more buffer memory without being faster, so 8 is the default.",
    "If asked about the first bar: unmodified llama.cpp has no pager, so Linux reads up to 256 KB around each missing page. We worked that out from the VM's readahead setting (128 KB, doubled because llama.cpp asks for sequential reads). We didn't measure it.",
  ].join("\n\n"));
}

// ---------- 8. Worker count (fig 10) ----------
{
  const s = content("Three worker threads were enough", S1);
  const f = D.fig10, keys = ["normal", "w1", "w2", "w3", "w4"];
  img(s, "c10_workers", 0.6, 1.45, 8.1, 5.3, `Bar chart, ms per token: unmodified ${r0(f.normal.mean)}, ` +
    keys.slice(1).map((k, i) => `${i + 1} worker${i ? "s" : ""} ${r0(f[k].mean)}`).join(", ") + ".");
  stat(s, 9.2, 1.6, 3.5, "807 → 715", "ms per token, going from 1 to 3 workers", HEX.blue);
  txt(s, [
    { text: "A 4th worker didn't help (729 ms), and the differences from 2 to 4 are small.", options: { breakLine: true } },
    { text: " ", options: { breakLine: true, fontSize: 8 } },
    { text: "Extra workers pay off once loading ahead gives them work to do." },
  ], { x: 9.2, y: 3.45, w: 3.5, h: 2.6, fontSize: 16 });
  caption(s, "3B model, 50% budget, 8 MB direct reads, 4 compute threads, measured before loading ahead was added. Average of 3 runs.");
  s.addNotes([
    "[4:50–5:15]",
    "And why three workers? Going from one to three workers took us from 807 to 715 milliseconds per token. A fourth didn't help. On their own, extra workers only matter a little. They pay off once there's work to do in the background, which is the next idea.",
    "The first bar is unmodified llama.cpp. It has no workers, so the thread that touched the page waits while Linux reads it.",
  ].join("\n\n"));
}

// ---------- 9. Loading ahead ----------
{
  const s = content("Loading ahead hides the disk wait", S1);
  const x0 = 3.3, u = 0.95; // inches per time unit
  const LOAD = 2, COMP = 2.4;
  const blk = (label, x, y, w, kind) => s.addText(label, { shape: pres.shapes.RECTANGLE, x, y, w, h: 0.62,
    fill: { color: kind === "load" ? "FBE9E0" : kind === "ahead" ? "DFF1EB" : "DCEAF8" },
    line: { color: "FFFFFF", width: 1.5 }, fontSize: 15, bold: true, align: "center", valign: "middle", margin: 0,
    color: C.text1, objectName: nm("blk") });
  txt(s, "Without loading ahead", { x: 0.6, y: 1.65, w: 2.6, h: 0.62, fontSize: 17, bold: true, valign: "middle" });
  let x = x0;
  [["Load L10", LOAD, "load"], ["Compute L10", COMP, "comp"], ["Load L11", LOAD, "load"], ["Compute L11", COMP, "comp"]]
    .forEach(([l, t, k]) => { blk(l, x, 1.65, t * u, k); x += t * u; });
  const endA = x;
  txt(s, "Compute waits for every load", { x: x0, y: 2.33, w: 5, h: 0.35, fontSize: 14, color: HEX.orange });

  txt(s, "With loading ahead", { x: 0.6, y: 3.15, w: 2.6, h: 0.4, fontSize: 17, bold: true, color: C.accent1 });
  txt(s, "Compute thread", { x: 0.6, y: 3.6, w: 2.6, h: 0.62, fontSize: 15, color: C.text2, valign: "middle" });
  txt(s, "Pager workers", { x: 0.6, y: 4.32, w: 2.6, h: 0.62, fontSize: 15, color: C.text2, valign: "middle" });
  x = x0;
  [["Load L10", LOAD, "load"], ["Compute L10", COMP, "comp"], ["Compute L11", COMP, "comp"]]
    .forEach(([l, t, k]) => { blk(l, x, 3.6, t * u, k); x += t * u; });
  const endB = x;
  blk("Load L11 ahead", x0 + LOAD * u, 4.32, LOAD * u, "ahead");
  // Saved time bracket.
  rect(s, endB, 3.6, endA - endB, 0.62, { color: "FFFFFF" }, { line: { color: HEX.green, width: 1.5, dashType: "dash" } });
  txt(s, "time saved", { x: endB, y: 4.32, w: endA - endB, h: 0.62, fontSize: 15, bold: true, color: HEX.green,
    align: "center", valign: "middle" });
  box(s, 0.6, 5.3, 12.13, 1.35, "When loading ahead doesn't help",
    "The workers need a CPU core of their own. And if the disk is too slow to load the next layer in time, compute still has to wait.",
    { size: 18, subSize: 16, subColor: C.text1 });
  caption(s, "Illustration: block widths are not measured times.");
  s.addNotes([
    "[5:15–5:45]",
    "Even with fast reads, compute still stopped at every streamed layer to wait for its load. Loading ahead fixes that: while layer 10 computes, the workers already load layer 11, so when compute gets there it's mostly in memory.",
    "It doesn't always help. The workers need a CPU core of their own, and the disk has to be fast enough to load the next layer in time. Vineeta will show what happens on a slow disk.",
    "If asked: a page fault that a compute thread is waiting on always goes before any load-ahead work.",
  ].join("\n\n"));
}

// ---------- 10. Tripwire ----------
{
  const s = content("A missing page tells us where compute is", S1);
  txt(s, "Layer N, streamed", { x: 0.6, y: 1.75, w: 2.4, h: 0.8, fontSize: 17, bold: true, valign: "middle" });
  rect(s, 3.1, 1.75, 0.75, 0.8, { color: "FFFFFF" }, { line: { color: HEX.amber, width: 2.5, dashType: "dash" } });
  s.addText("rest of layer N: loaded ahead", { shape: pres.shapes.RECTANGLE, x: 3.95, y: 1.75, w: 8.78, h: 0.8,
    fill: { color: "DFF1EB" }, fontSize: 17, bold: true, color: HEX.green, align: "center", valign: "middle", margin: 0,
    objectName: nm("blk") });
  txt(s, "first 4 KB page left out on purpose: the tripwire", { x: 3.1, y: 2.62, w: 6, h: 0.35, fontSize: 15,
    bold: true, color: HEX.amber });
  const steps = [["Compute reaches layer N", "touches the first page → page fault"],
    ["The pager learns", "\"layer N has started\""],
    ["It drops the old layer", "and queues the next streamed layer"],
    ["It fills the one page", "compute continues"]];
  steps.forEach(([h, b], i) => {
    const x = 0.6 + i * 3.1;
    box(s, x, 3.45, 2.78, 1.4, h, b, { size: 17, subSize: 15, fill: { color: i === 0 ? "FBF1DC" : C.background2 } });
    if (i < 3) arrow(s, x + 2.81, 4.15, x + 3.07, 4.15);
  });
  box(s, 0.6, 5.2, 12.13, 1.35, "Why we need it",
    "llama.cpp never says which layer it is computing. Leaving one page out makes the kernel tell us, for the price of one 4 KB fault per layer. Eviction puts the tripwire back.",
    { fill: { color: "FBF1DC" }, size: 17, subSize: 16, subColor: C.text1 });
  s.addNotes([
    "[5:45–6:25]",
    "There's a catch with loading ahead: llama.cpp never tells us which layer it's computing, so how do we know when to start the next load?",
    "Our trick: when we load a streamed layer ahead, we leave its first page out on purpose. When compute reaches that layer, it faults on that page. That fault is our signal: layer N has started. The pager drops the old streamed layer, queues the next one, and fills that single page. It costs one small fault per layer.",
  ].join("\n\n"));
}

// ---------- 11. Ablation (fig 03) ----------
{
  const s = content("What each idea gained", S1);
  const f = D.fig03, keys = ["unmodified", "first", "direct_8mb", "workers_3", "ahead"];
  const base = f.unmodified.mean;
  const names = ["Unmodified llama.cpp", "First pager (page cache, 256 KB)", "+ O_DIRECT, 8 MB reads", "+ 3 workers",
    "+ Loading ahead (tripwires)"];
  img(s, "c13_ablation", 0.6, 1.45, 8.9, 5.3, "Horizontal bar chart, ms per token: " +
    names.map((n, i) => `${n} ${r0(f[keys[i]].mean)} (${r2(base / f[keys[i]].mean)}×)`).join(", ") + ".");
  stat(s, 9.9, 1.6, 2.85, "2.63×", "faster than unmodified with all three ideas", HEX.green);
  // Workers alone: 1,112 vs 1,075 ms, runs overlap (E2), so the slide says "didn't help", not "slower".
  txt(s, [
    { text: "A plain user-space pager was slower than Linux (0.77×).", options: { breakLine: true } },
    { text: "Big direct reads were the first win.", options: { breakLine: true } },
    { text: `3 workers alone didn't help (${r0(f.workers_3.mean)} vs ${r0(f.direct_8mb.mean)} ms, within noise).`,
      options: { breakLine: true } },
    { text: "Loading ahead puts them to work and was the second win.", options: {} },
  ], { x: 9.9, y: 3.3, w: 2.85, h: 3.4, fontSize: 15, paraSpaceAfter: 9 });
  caption(s, "3B model, 50% budget. Ideas are added one at a time, from top to bottom. Average of 3 runs.");
  s.addNotes([
    "[6:25–7:20]",
    "Here's what each idea bought, measured in one session on 3B at a 50% budget. A first, plain user-space pager was actually slower than Linux: 0.77 times. Big O_DIRECT reads made it 1.7 times faster than unmodified. Adding 3 workers alone did nothing yet. It even looks a little slower, 1,112 versus 1,075 milliseconds, but the runs overlap, so that's noise. The workers are there so that loading ahead can read the next layer while compute runs. Loading ahead with tripwires brought it to 2.63 times.",
    "Handover: \"So that's how it works. Vineeta will show how it performs.\"",
  ].join("\n\n"));
}

// ================= Part 2 =================
// ---------- 12. How we measured ----------
{
  const s = content("How we measured", S2);
  // Five cards: three across the top, then "Three systems" twice as wide (it names the colors every
  // later chart uses, so each system gets a sentence) and "Correctness". Every card is full sentences
  // (Smruthi asked for no phrases). The top row is taller to fit them. Q4_K_M, b11744, greedy
  // decoding and the 8B limit arithmetic are in the notes, not on the slide.
  const W = 3.93, gap = 0.17, y1 = 1.45, H1 = 2.75, y2 = 4.38, H2 = 2.27;
  const card = (x, y, w, h, head, body) => {
    rect(s, x, y, w, h, { color: C.background2 }, { rounded: true });
    txt(s, head, { x: x + 0.25, y: y + 0.18, w: w - 0.4, h: 0.45, fontSize: 19, bold: true, color: C.accent1 });
    if (body) txt(s, body, { x: x + 0.25, y: y + 0.7, w: w - 0.48, h: h - 0.8, fontSize: 17 });
  };
  [
    ["Models and machines", "We tested Llama 3.2 3B (1.9\u00A0GB) and Llama 3.1 8B (4.6\u00A0GB). Most of their weights are stored in 4\u00A0bits instead of 16. We used NCSU VCL virtual machines with 4\u00A0CPUs, 7.8\u00A0GB of RAM and no GPU."],
    ["Memory limit", "Each run gets a memory limit. It covers llama.cpp's own memory plus a weight budget of 25%, 50%, 75% or 100% of the model. We also ran with no limit."],
    ["Each run", "We clear the page cache, so the model starts on disk. Then we generate 64 tokens and record the time per token, the disk reads and the peak memory."],
  ].forEach(([h, b], i) => card(0.6 + i * (W + gap), y1, W, H1, h, b));
  const wide = 2 * W + gap;
  card(0.6, y2, wide, H2, "Three systems", null);
  [["Unmodified llama.cpp", " lets Linux decide what stays in memory.", HEX.orange],
   ["Swap", " loads the model into RAM. Linux moves what doesn't fit to disk.", HEX.green],
   ["Our pager", " keeps some layers in memory and streams the rest from disk.", HEX.blue]]
    .forEach(([name, what, c], j) => {
      const ry = y2 + 0.74 + j * 0.47;
      s.addShape(pres.shapes.OVAL, { x: 0.87, y: ry + 0.09, w: 0.22, h: 0.22, fill: { color: c },
        line: { type: "none" }, objectName: nm("dot") });
      txt(s, [{ text: name, options: { bold: true } }, { text: what, options: {} }],
        { x: 1.22, y: ry, w: wide - 0.75, h: 0.4, fontSize: 16, valign: "middle" });
    });
  card(0.6 + 2 * (W + gap), y2, W, H2, "Correctness", "The output text must match unmodified llama.cpp with no limit, byte for byte.");
  caption(s, "Each setting ran 3–5 times. Times differ between machines, so each chart only compares runs from one experiment. Error bars show ±1 standard deviation. A GB here is 1,024 MB.");
  s.addNotes([
    "[7:30–8:10] Vineeta.",
    "We tested two Llama models, quantized to 4 bits (llama.cpp's Q4_K_M format: most weights in 4 bits, a few parts in 6, about 5 bits per weight on average), on 4-CPU virtual machines from NCSU's VCL, with llama.cpp version b11744. Each run gets a memory limit, set with a cgroup. It is llama.cpp's own runtime memory plus a weight budget of 25, 50, 75 or 100 percent of the model, the same split as on slide 5. For example, 8B at a 50% budget gets 179 plus 2,346, so 2,525 MB.",
    "We compared three systems. Unmodified llama.cpp maps the model file, and Linux decides what stays in memory. Swap is llama.cpp told to copy the model into ordinary memory instead of mapping it. The part that doesn't fit under the limit, about half the model at a 50% budget, goes to swap space on disk, and every token has to read it back. And our pager. These colors stay the same on every chart.",
    "Before every run we cleared the page cache, so nobody starts with the model in memory. Generation is greedy, always the most likely next token, so the output is repeatable. We compared the generated text byte for byte against unmodified llama.cpp with no limit. Over 30 experiments, each setting ran 3 to 5 times. If asked about correctness: all 128 outputs we checked matched byte for byte (108 in the main experiment, 8 with longer prompts processed in batches, 12 with new prompts). The pager also stayed under the memory limit in every run. Its highest peak was 99.7% of the limit, on 3B at a 100% budget. If asked about units: every GB, MB and KB in the talk is binary, so 1 GB is 1,024 MB (strictly GiB, MiB and KiB). That keeps the numbers the same as in our logs.",
  ].join("\n\n"));
}

// ---------- 13. Main result (fig 01) ----------
{
  const s = content("At a 50% budget, 8B decodes 2.68× faster", S2);
  legend(s, 0.6, 1.38, [["Unmodified", HEX.orange], ["Swap", HEX.green], ["Pager", HEX.blue]]);
  const alt = ["3b", "8b"].map((m) => `${m.toUpperCase()}: ` + ["normal", "swap", "pager"].map((k) =>
    `${{ normal: "unmodified", swap: "swap", pager: "pager" }[k]} ${D.fig01[m][k].map((v) => (v ? r0(v.mean) : "n/a")).join(" / ")}`).join(", ")).join(". ");
  img(s, "c16_time_budgets", 0.5, 1.75, 9.5, 5.0, "Line charts, ms per token (log scale) at 25, 50, 75, 100% and no limit. " + alt + ".");
  const sp8 = D.fig01["8b"].speedup50;
  stat(s, 10.2, 1.55, 2.55, r2(sp8) + "×", "faster than unmodified on 8B at a 50% budget, both with 4\u00A0threads.", HEX.blue, { bigSize: 44, bigH: 0.75, labelH: 0.85 });
  stat(s, 10.2, 3.25, 2.55, "2.56×", "faster when we repeated it with 5 runs each.", HEX.blue, { bigSize: 44, bigH: 0.75, labelH: 0.6 });
  // Swap gets a sentence, not a big number: a big green "3.24×" under two speedups read as a win
  // (Smruthi asked why unmodified was slower than swap).
  const swapSlow = D.fig01["8b"].swap[1].mean / D.fig01["8b"].normal[1].mean;
  txt(s, [{ text: "Swap is the slowest. ", options: { bold: true, color: HEX.green } },
    { text: `On 8B at 50%, it takes ${r2(swapSlow)}× as long as unmodified.`, options: {} }],
    { x: 10.2, y: 4.8, w: 2.55, h: 1.05, fontSize: 15, color: C.text2 });
  txt(s, "At 100% the model fits, and the pager doesn't help.", { x: 10.2, y: 5.95, w: 2.55, h: 0.8, fontSize: 14, color: C.text2 });
  caption(s, "108 runs with 4 compute threads. Each point is the average of 3 runs (6 at 100% and no limit). Swap wasn't tested without a limit.");
  s.addNotes([
    "[8:10–9:45]",
    "This is the main result. Left is 3B, right is 8B. The x-axis is how much of the model fits in memory, and the y-axis is time per token on a log scale, so lower is better. Orange is unmodified, green is swap, blue is the pager.",
    "Below 100%, the pager is faster at every budget. At 50% on 8B it's 2.68 times faster, with the same 4 threads, and 2.56 times over 5 alternating runs in a separate experiment. Swap is the worst everywhere, more than 3 times slower than unmodified.",
    "Notice that unmodified llama.cpp barely improves from 25 to 75%: more memory doesn't help it. Once the model fits, at 100%, everything is fast and the pager has nothing to add.",
    "If asked why 50%: 50% was the test point from our proposal. It isn't an optimal setting. The budget stands for how much memory the machine has free, and this chart shows every budget. The pager is faster at all of them below 100%, and the gain is actually largest at 75%: 3.64 times on 3B and 2.97 times on 8B.",
  ].join("\n\n"));
}

// ---------- 14. Threads (fig 04) ----------
{
  const s = content("Tuned threads lift the 8B speedup to 3.15×", S2);
  legend(s, 0.6, 1.38, [["Unmodified", HEX.orange], ["Pager", HEX.blue]]);
  img(s, "c17_threads", 0.5, 1.75, 12.2, 4.1, "Bar charts, ms per token at 3 and 4 compute threads. " +
    ["3b", "8b"].map((m) => { const f = D.fig04[m]; return `${m.toUpperCase()}: unmodified ${r0(f.normal_t3.mean)} / ` +
      `${r0(f.normal_t4.mean)}, pager ${r0(f.pager_t3.mean)} / ${r0(f.pager_t4.mean)}`; }).join(". ") + ".");
  // The two bright bars are each system's best (make_charts.py fades the others).
  const f4 = D.fig04, bb = (m) => r2(f4[m].normal_t4.mean / f4[m].pager_t3.mean);
  box(s, 0.6, 5.9, 12.13, 1.0, `At their best (the bright bars), the pager is ${bb("3b")}× faster on 3B and ${bb("8b")}× faster on 8B.`,
    "Unmodified is fastest with 4 threads. The pager is fastest with 3, which leaves a CPU for its workers.",
    { size: 17, subSize: 16, subColor: C.text1 });
  caption(s, "50% budget on a 4-CPU virtual machine. The pager also runs 3 I/O workers. Averages of 3 runs (3B) and 5 runs (8B).");
  s.addNotes([
    "[9:45–10:25]",
    "The grid used 4 compute threads for everything, but the pager also has 3 worker threads that need CPU. In one session we tried 3 and 4 compute threads for both systems.",
    "Unmodified is fastest with 4 threads. The pager is fastest with 3, because that leaves a CPU free for its workers. Comparing each at its best, the pager is 3.26 times faster on 3B and 3.15 times on 8B. So the grid's 2.68 is, if anything, an underestimate. The faded bars are the setting each system is slower with.",
    "If asked why only 3 and 4: the machines have 4 CPUs. 4 threads use all of them, and 3 leave one free for the pager's workers. We didn't try 2 threads. Our guess is that computing each layer would then take longer and cancel the gain, but we didn't measure it.",
  ].join("\n\n"));
}

// ---------- 15. Reads at 50% (fig 02) ----------
{
  const s = content("At a 50% budget, the pager reads 35–40% less", S2);
  const f = D.fig02;
  img(s, "c18_reads_50", 0.6, 1.45, 7.6, 5.3, `Bar chart, GB read per run at a 50% budget: 3B unmodified ` +
    `${f["3b"].normal.mean.toFixed(1)} vs pager ${f["3b"].pager.mean.toFixed(1)}. 8B ${f["8b"].normal.mean.toFixed(1)} vs ${f["8b"].pager.mean.toFixed(1)}.`);
  const p3 = 1 - f["3b"].pager.mean / f["3b"].normal.mean, p8 = 1 - f["8b"].pager.mean / f["8b"].normal.mean;
  stat(s, 8.7, 1.6, 2.0, `−${Math.round(p3 * 100)}%`, "3B", HEX.blue, { labelH: 0.4 });
  stat(s, 10.75, 1.6, 2.0, `−${Math.round(p8 * 100)}%`, "8B", HEX.blue, { labelH: 0.4 });
  txt(s, "Kept layers are read once and never again. Unmodified llama.cpp rereads nearly the whole model every token.",
    { x: 8.7, y: 3.2, w: 4.0, h: 1.5, fontSize: 16 });
  txt(s, "Reading less explains part of the speedup, not all of it: big direct reads and loading ahead do the rest.",
    { x: 8.7, y: 4.75, w: 4.0, h: 1.5, fontSize: 16, color: C.text2 });
  caption(s, "50% budget. Unmodified llama.cpp uses 4 threads and the pager 3, each its fastest. Reads cover the whole run, including loading and the prompt. Averages of 3 runs (3B) and 5 runs (8B).");
  s.addNotes([
    "[10:25–11:00]",
    "Why is it faster? First, it reads less. At a 50% budget the pager reads 40% less from disk on 3B and 35% less on 8B. Kept layers are read once, but unmodified llama.cpp rereads nearly the whole model every token.",
    "But 35–40% less reading doesn't explain a 3x speedup alone. The rest comes from reading better: big direct reads and loading ahead.",
  ].join("\n\n"));
}

// ---------- 16. Reads across budgets (fig 11) ----------
{
  const s = content("More memory cuts the pager's reads, not Linux's", S2);
  legend(s, 0.6, 1.38, [["Unmodified", HEX.orange], ["Swap", HEX.green], ["Pager", HEX.blue]]);
  img(s, "c19_reads_budgets", 0.5, 1.75, 9.5, 5.0, "Line charts, GB read per run at 25, 50, 75, 100% and no limit. " +
    ["3b", "8b"].map((m) => `${m.toUpperCase()}: ` + ["normal", "swap", "pager"].map((k) =>
      `${{ normal: "unmodified", swap: "swap", pager: "pager" }[k]} ${D.fig11[m][k].map((v) => (v ? Math.round(v.mean) : "n/a")).join(" / ")}`).join(", ")).join(". ") + ".");
  const p = D.fig11["3b"].pager.map((v) => v && Math.round(v.mean));
  const n = D.fig11["3b"].normal.map((v) => v && Math.round(v.mean));
  txt(s, [
    { text: "Unmodified: ", options: { bold: true, color: HEX.orange } },
    { text: `about the same from 25% to 75% (3B: ${n[0]} → ${n[2]} GB). More memory doesn't stop the loop eviction.`, options: { breakLine: true } },
    { text: " ", options: { breakLine: true, fontSize: 10 } },
    { text: "Pager: ", options: { bold: true, color: HEX.blue } },
    { text: `${p[0]} → ${p[1]} → ${p[2]} GB (3B). More memory = more kept layers.` },
  ], { x: 10.2, y: 1.75, w: 2.55, h: 4.9, fontSize: 15 });
  caption(s, "64 tokens per run. Reads cover the whole run, including loading and the prompt. Averages of 3 runs (6 at 100% and no limit).");
  s.addNotes([
    "[11:00–11:35]",
    "This shows the same thing across all budgets. Unmodified llama.cpp reads about the same amount at 25, 50 and 75 percent: the extra memory doesn't stop the kernel from evicting what's needed next. The pager's reads fall steadily, because every extra megabyte lets it keep another layer. At 100% everything fits and nobody rereads.",
  ].join("\n\n"));
}

// ---------- 17. Slow disk (fig 05) ----------
{
  const s = content("On a slow disk, the speedup falls to 1.4–1.6×", S2);
  legend(s, 0.6, 1.38, [["Decode speedup (pager vs unmodified)", HEX.blue], ["Read ratio (unmodified ÷ pager bytes)", HEX.purple]]);
  img(s, "c20_slow_disk", 0.5, 1.75, 9.5, 5.0, "Line charts of speedup and read ratio by disk cap. " +
    ["3b", "8b"].map((m) => `${m.toUpperCase()}: ` + D.fig05[m].map((r) =>
      `${r.cap === "none" ? "uncapped" : r.cap + " MB/s"} speedup ${r2(r.speedup)}×, read ratio ${r2(r.read_ratio)}×`).join(". ")).join(". ") + ".");
  const r3 = D.fig05["3b"][2], r8 = D.fig05["8b"][2];
  txt(s, [
    { text: "Uncapped, this VM's disk is very fast, so loading ahead hides much of the I/O.", options: { breakLine: true } },
    { text: " ", options: { breakLine: true, fontSize: 10 } },
    { text: "At 500 MB/s both systems wait on the disk, and the speedup equals the read saving: ", options: {} },
    { text: `${r2(r3.speedup)}× (3B), ${r2(r8.speedup)}× (8B).`, options: { bold: true } },
  ], { x: 10.2, y: 1.75, w: 2.55, h: 4.9, fontSize: 15 });
  caption(s, "50% budget. We capped the disk read speed with a cgroup I/O limit. Each point compares averages of 3 rounds, and the bars show the range.");
  s.addNotes([
    "[11:35–12:20]",
    "Our VMs have a very fast virtual disk, so we also capped the read bandwidth. The blue line is the speedup, and the purple dashed line is how many times fewer bytes the pager reads.",
    "Uncapped, the speedup is well above the read ratio, because loading ahead hides I/O behind compute. As the disk gets slower, both systems end up waiting on the disk, and at 500 MB/s the speedup equals the read saving: 1.63 times on 3B and 1.42 times on 8B. So on a slow disk, the gain is exactly the bytes we don't read.",
  ].join("\n\n"));
}

// ---------- 18. No limit (fig 07) ----------
{
  const s = content("When the model fits, overhead is lost in noise", S2);
  legend(s, 0.6, 1.38, [["Unmodified", HEX.orange], ["Anonymous load", HEX.purple], ["Pager", HEX.blue], ["Median", HEX.ink, "—"]]);
  img(s, "c21_no_limit", 0.5, 1.75, 12.2, 4.4, "Strip charts of every run with no memory limit, ms per token. " +
    ["3b", "8b"].map((m) => `${m.toUpperCase()}: ` + [["normal", "unmodified"], ["anon", "anonymous load"], ["pager", "pager"]]
      .map(([k, n]) => `${n} ${D.fig07[m][k].values.map((v) => Math.round(v)).join(", ")} (median ${r0(D.fig07[m][k].median)})`)
      .join(". ")).join(". ") + ".");
  box(s, 0.6, 6.25, 12.13, 0.6, "With 4 threads on 4 vCPUs, one busy CPU makes the others spin: the same setting varies up to 4×. Leave the pager off when the model fits (the default).",
    null, { size: 15 });
  caption(s, "No memory limit, 4 compute threads. All 5 runs per system are shown. \"Anonymous load\" copies the weights into ordinary memory instead of mapping the file.");
  s.addNotes([
    "[12:20–12:55]",
    "What does the pager cost when there's enough memory? We ran with no limit, five times each, and show every run. The runs vary a lot, up to 4 times for the same setting, because with 4 compute threads on 4 virtual CPUs, any other work makes the threads wait for each other.",
    "By median, the pager is a bit slower on 3B, 140 versus 112 milliseconds, and in between on 8B. It's too noisy to give one exact overhead number. Our advice: use the pager only when memory is tight. It's off by default.",
  ].join("\n\n"));
}

// ---------- 19. Huge pages (fig 06) ----------
{
  const s = content("The professor's question: huge pages", S2);
  const sw = D.fig06.sweep, inf = D.fig06.inference;
  img(s, "c22_huge_pages", 0.6, 1.45, 12.15, 4.3, `Left: memory sweep at 1 thread, ${r2(sw["4k_seq"].median)} GB/s with 4 KB pages vs ` +
    `${r2(sw["2m_thp"].median)} with 2 MB huge pages. Right: inference at a 50% budget, ms per token, pager vs pager with huge pages: ` +
    `3B ${r0(inf["3b"].pager.mean)} vs ${r0(inf["3b"].huge.mean)}, 8B ${r0(inf["8b"].pager.mean)} vs ${r0(inf["8b"].huge.mean)}.`);
  box(s, 0.6, 5.9, 12.13, 0.92, "Huge pages took effect and sped up a 1-thread sweep by 11%, but inference didn't get faster.",
    "The streamed layers, where most time goes, are dropped every token and can't stay huge pages.",
    { size: 16, subSize: 15, subColor: C.text1 });
  caption(s, "Left: one thread reading 2 GB of memory, median of 5 rounds, bars show the range. Right: 3 compute threads, average of 5 runs. Tested on virtual machines only.");
  s.addNotes([
    "[12:55–13:40]",
    "The professor asked whether laying the weights out better in memory would help. We tried 2 MB huge pages, which need far fewer TLB entries. They work with userfaultfd, and they took effect: on 3B, 958 of 962 2 MB blocks became huge pages.",
    "In a one-thread memory sweep they were 11% faster. But in real inference at a 50% budget: no gain on 3B, and 5% slower on 8B, within noise. The reason: most of the time goes to the streamed layers, which are dropped every token and can't stay huge pages. On bare metal the answer might differ, but we couldn't test that.",
  ].join("\n\n"));
}

// ---------- 20. Linux hints (E13) ----------
{
  const s = content("Linux's own hints also cut rereads", S2);
  const e = D.e13;
  // The chart shows the share of the model read per token (total read / 18 passes), not "model size read
  // in 18 passes": Smruthi found the old axis unclear (2026-11-18).
  const pct = (m, k) => Math.round(100 * e[m][k] / 18);
  img(s, "c23_hints", 0.6, 1.45, 6.4, 5.3, `Bar chart, share of the model read from disk per token, averaged over 18 passes: ` +
    `3B ${pct("3b", "default")}% with no hint vs ${pct("3b", "sequential")}% with the sequential hint. ` +
    `8B ${pct("8b", "default")}% vs ${pct("8b", "sequential")}%.`);
  const h = D.e14;
  const pts = [
    ["What a hint is", "A program can give Linux advice about its memory with one call, madvise(). Linux decides whether to follow it."],
    ["The sequential hint keeps half", "With it, Linux keeps about half of the model in memory for good and rereads only the rest."],
    ["One line, about 2× faster", `The hint makes unmodified llama.cpp ${r2(h["8b"].sequential_t4.speedup)}× faster on 8B and ` +
      `${r2(h["3b"].sequential_t4.speedup)}× faster on 3B, with the same output.`],
  ];
  pts.forEach(([hd, b], i) => box(s, 7.4, 1.5 + i * 1.75, 5.33, 1.55, hd, b,
    { size: 17, subSize: 15, subColor: C.text1 }));
  caption(s, "Unmodified llama.cpp at a 50% budget, one traced run per model. Each bar is everything read during the run divided by its 18 passes over the model (16 tokens, plus the warm-up and the prompt).");
  s.addNotes([
    "[13:40–14:05]",
    "One newer finding we want to be upfront about. A program can give Linux advice about its memory with madvise. One such hint is MADV_SEQUENTIAL on llama.cpp's mapping. Without it, Linux reads almost the whole model from disk for every token. With it, Linux keeps one fixed block of the file (on 3B, layers 3 to 9 and 20 to 27) and reads only about half the model per token.",
    "In full runs that one line makes unmodified llama.cpp about twice as fast, with the same output. So the fair question is how much of our gain is left against Linux plus its best hint. That's the next slide.",
  ].join("\n\n"));
}

// ---------- 21. Pager vs Linux's best hints (E14) ----------
{
  const h = D.e14;
  const lo = Math.min(h["8b"].pager_vs_best_hint, h["3b"].pager_vs_best_hint);
  const hi = Math.max(h["8b"].pager_vs_best_hint, h["3b"].pager_vs_best_hint);
  const s = content(`The pager stays ${r2(lo)}–${r2(hi)}× ahead of the best hints`, S2);
  const nameOf = { normal_t4: "unmodified", sequential_t4: "sequential hint", stream_t3: "full hints", pager_t3: "pager" };
  img(s, "c24_hints_speed", 0.5, 1.6, 9.5, 5.0, "Bar charts, ms per token at a 50% budget. " + ["3b", "8b"].map((m) =>
    `${m.toUpperCase()}: ` + Object.keys(nameOf).map((k) => `${nameOf[k]} ${r0(h[m][k].ms.mean)} ms per token`).join(", ")).join(". ") + ".");
  stat(s, 10.2, 1.55, 2.55, r2(h["8b"].pager_vs_best_hint) + "×", "faster than the best hints on\u00A08B.", HEX.blue, { bigSize: 44, bigH: 0.75, labelH: 0.45 });
  stat(s, 10.2, 2.85, 2.55, r2(h["3b"].pager_vs_best_hint) + "×", "faster than the best hints on\u00A03B.", HEX.blue, { bigSize: 44, bigH: 0.75, labelH: 0.45 });
  txt(s, [
    { text: "Full hints ", options: { bold: true } },
    { text: "follow the plan from our proposal. They lock the layers the pager keeps, ask Linux to load the next layer early and drop finished layers.", options: { breakLine: true } },
    { text: " ", options: { breakLine: true, fontSize: 8 } },
    { text: "Both hints read no more than the pager. The pager reads faster.", options: { color: C.text2 } },
  ], { x: 10.2, y: 4.2, w: 2.55, h: 2.6, fontSize: 14 });
  caption(s, "50% budget. Each system runs at its fastest thread count (3 for the pager and full hints, 4 for the others). Averages of 3 runs. All outputs matched.");
  s.addNotes([
    "[14:05–14:35]",
    `This is the comparison our proposal promised. In one session we ran unmodified llama.cpp, Linux with the sequential hint, the full hints baseline from our proposal, where we lock the same layers the pager keeps and tell Linux to read the next layer and drop the old one, and the pager.`,
    `Both kinds of hints help: about twice as fast as unmodified. The pager is ${r2(h["8b"].pager_vs_best_hint)} times faster than the best hints on 8B and ${r2(h["3b"].pager_vs_best_hint)} on 3B. The hints read about as much as the pager, or less, so against Linux with good hints, our gain is in how we read: big direct reads by our own workers and loading ahead, not how much we read.`,
  ].join("\n\n"));
}

// ---------- 22. Conclusion ----------
{
  const s = pres.addSlide({ masterName: "CLOSING_DARK", sectionTitle: S2 });
  s.addText("Layer-aware paging pays off when memory is tight", { placeholder: "title" });
  txt(s, "What we showed", { x: 0.8, y: 1.65, w: 6.5, h: 0.45, fontSize: 20, bold: true, color: HEX.lightBlue });
  const hb = D.e14;
  const hlo = r2(Math.min(hb["8b"].pager_vs_best_hint, hb["3b"].pager_vs_best_hint));
  const hhi = r2(Math.max(hb["8b"].pager_vs_best_hint, hb["3b"].pager_vs_best_hint));
  const res = [
    ["2.68× faster", "on 8B at a 50% budget (3.15× with tuned threads), with the same output in every run"],
    ["Why", "it reads 35–40% less and loads the next layer while the current one computes"],
    ["Against Linux's best hints", `still ${hlo}–${hhi}× faster: hints fix how much Linux rereads, not how it reads`],
  ];
  res.forEach(([h, b], i) => {
    s.addText(String(i + 1), { shape: pres.shapes.OVAL, x: 0.8, y: 2.3 + i * 1.15, w: 0.5, h: 0.5, fill: { color: HEX.lightBlue },
      color: HEX.ink, fontSize: 18, bold: true, align: "center", valign: "middle", margin: 0, objectName: nm("num") });
    txt(s, [{ text: h + ": ", options: { bold: true } }, { text: b }], { x: 1.5, y: 2.22 + i * 1.15, w: 5.9, h: 1.0,
      fontSize: 17, color: C.background1 });
  });
  rect(s, 7.9, 1.65, 4.83, 3.75, { color: "22394B" }, { rounded: true });
  txt(s, "Limits", { x: 8.15, y: 1.85, w: 4.3, h: 0.45, fontSize: 20, bold: true, color: HEX.lightBlue });
  txt(s, [
    { text: "VMs only, with a fast virtual disk", options: { bullet: true, breakLine: true } },
    { text: "2 models, short prompts, CPU only", options: { bullet: true, breakLine: true } },
    { text: "Gains shrink on a slow disk (1.4–1.6×) and vanish when the model fits", options: { bullet: true } },
  ], { x: 8.15, y: 2.4, w: 4.35, h: 1.9, fontSize: 16, color: C.background1, paraSpaceAfter: 8 });
  txt(s, "Next: test on a physical SSD, more models.", { x: 8.15, y: 4.45, w: 4.35, h: 0.8,
    fontSize: 15, color: "CADCF0" });
  txt(s, "Thank you. Questions?", { x: 0.8, y: 5.75, w: 7, h: 0.6, fontSize: 28, bold: true, color: C.background1 });
  const kept = [1, 5, 8, 12, 15, 19, 22, 26];
  for (let i = 0; i < 28; i++) {
    const isKept = kept.includes(i), isWin = i === 10 || i === 11;
    rect(s, 0.8 + i * 0.415, 6.6, 0.34, 0.34, { color: isKept ? HEX.lightBlue : HEX.ink },
      { line: { color: isKept || isWin ? HEX.lightBlue : HEX.darkLine, width: isWin ? 2 : 1 } });
  }
  s.addNotes([
    "[14:35–15:00]",
    `To sum up. Our pager makes llama.cpp 2.68 times faster on 8B at a 50% budget, 3.15 with tuned threads, and it never changed the output. It works because it reads 35 to 40 percent less and loads the next layer while the current one computes. Against Linux with its best hints it is still ${hlo} to ${hhi} times faster.`,
    "Our evidence comes from VMs with a fast virtual disk, two models and short prompts. On a slow disk the gain falls to the read saving, and when the model fits there's nothing to gain. Thank you. We're happy to take questions.",
  ].join("\n\n"));
}

(async () => {
  DETAILS.forEach(([s, text]) => s.addNotes("\n\nDetails, if asked: " + text));
  const file = path.join(OUT, "llama_pager_15min.pptx");
  await pres.writeFile({ fileName: file });
  if (SKILL_THEME) {
    const { applyTheme } = require(SKILL_THEME);
    await applyTheme(file, THEME);
  }
  // The Markdown file is the authoritative, detailed presenter script.
  require("child_process").execFileSync(process.env.PYTHON || "python3",
    [path.join(__dirname, "apply_presenter_notes.py")], { stdio: "inherit" });
  console.log("wrote", file);
})();
