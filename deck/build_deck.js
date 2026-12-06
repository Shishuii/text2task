// Submission deck for the Innodata AI Hackathon, in the organiser's template frame. Ten slides:
// problem, solution, how it works (flow diagram), architecture (diagram), use case, verification,
// results, impact. Plain corporate style: white slides, template blue as the one accent (template
// orange only for wrong answers and human approvals), Lucide icons in blue circles, large images.
//   deck/rebuild.sh   (prep.py, diagrams, this script, validation, previews)
// Every number comes from deck/data.json, which prep.py builds from the datasets and result files.
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const lu = require("react-icons/lu");
const { applyTheme } = require(process.env.PPTX_SKILL + "/scripts/apply_theme.js");

const A = (f) => path.join(__dirname, "assets", f);
const D = JSON.parse(fs.readFileSync(path.join(__dirname, "data.json")));

const THEME = {
  name: "VTF Innodata",
  headFontFace: "Arial",
  bodyFontFace: "Arial",
  colors: {
    dk1: "000000", lt1: "FFFFFF", dk2: "1F2A44", lt2: "F4F6F9",
    accent1: "1B6EB5", accent2: "D9822B", accent3: "6B7280", accent4: "9DB9DA",
    accent5: "D5DDE8", accent6: "374151", hlink: "1B6EB5", folHlink: "1B6EB5",
  },
};
const H = THEME.colors;
const NAVY = H.dk2, BLUE = H.accent1, ORANGE = H.accent2, GREY = H.accent3, LINE = H.accent5, BODY = H.accent6, PANEL = H.lt2;

const pct = (x) => `${Math.round(x * 100)}%`;
const num = (x) => Math.round(x).toLocaleString("en-US");
const TOTAL_TASKS = D.tasks + (D.photo_tasks || 0);
const PHOTO_KEPT = Object.values(D.photo).reduce((a, r) => a + r.kept, 0);
const PHOTO_MADE = Object.values(D.photo).reduce((a, r) => a + r.requested, 0);
const RUN = D.agent_run;

async function icon(name, color = "FFFFFF", size = 256) {
  let svg = ReactDOMServer.renderToStaticMarkup(React.createElement(lu[name], { size: String(size), strokeWidth: 2 }));
  svg = svg.replace(/currentColor/g, "#" + color);
  return "image/png;base64," + (await sharp(Buffer.from(svg)).png().toBuffer()).toString("base64");
}

(async () => {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_16x9"; // 10 x 5.625 in
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  pres.title = "Text 2 Task";
  const C = pres.SchemeColor;

  pres.defineSlideMaster({
    title: "CONTENT",
    background: { color: "FFFFFF" },
    objects: [
      { image: { path: A("header.png"), x: 0, y: 0, w: 10, h: 0.62 } },
      { image: { path: A("footer.png"), x: 0, y: 5.47, w: 10, h: 0.155 } },
      { placeholder: { options: { name: "title", type: "title", x: 0.5, y: 0.78, w: 9, h: 0.45,
        fontSize: 22, bold: true, color: C.text2, align: "left", valign: "top", margin: 0 }, text: "" } },
    ],
    slideNumber: { x: 9.3, y: 5.17, w: 0.45, h: 0.2, fontSize: 9, color: GREY, align: "right" },
  });
  pres.defineSlideMaster({ title: "TITLE", background: { path: A("title_full.png") }, objects: [] });
  pres.defineSlideMaster({ title: "THANKS", background: { path: A("thanks_full.png") }, objects: [] });

  const I = {};
  for (const n of ["LuClock", "LuTriangleAlert", "LuRepeat", "LuBot", "LuFileText", "LuImage", "LuCalculator", "LuShieldCheck",
    "LuGlobe", "LuLock", "LuSlidersHorizontal", "LuCode", "LuPackage", "LuLayoutDashboard", "LuBookOpen", "LuCircleCheck",
    "LuDatabase", "LuCpu", "LuClipboardCheck"]) I[n] = await icon(n);
  const CHEV = await icon("LuChevronRight", H.accent4);

  // helpers ---------------------------------------------------------------
  const text = (s, t, o) => s.addText(t, { margin: 0, isTextBox: true, color: BODY, valign: "top", ...o });
  function picture(s, file, x, y, w, h, name, contain = false) {
    s.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: { color: "FFFFFF" }, line: { color: LINE, width: 0.75 }, objectName: name + " frame" });
    const pad = contain ? 0.05 : 0;
    s.addImage({ path: file, x: x + pad, y: y + pad, w: w - 2 * pad, h: h - 2 * pad, altText: name, objectName: name,
      sizing: { type: contain ? "contain" : "cover", w: w - 2 * pad, h: h - 2 * pad } });
  }
  function disc(s, img, x, y, d, name, color = BLUE) {
    s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color }, line: { color, width: 0 }, objectName: name + " circle" });
    s.addImage({ data: img, x: x + d * 0.25, y: y + d * 0.25, w: d * 0.5, h: d * 0.5, altText: name, objectName: name + " icon" });
  }
  const rule = (s, x, y, w, name) => s.addShape(pres.shapes.LINE, { x, y, w, h: 0, line: { color: LINE, width: 0.75 }, objectName: name });
  const slide = (section, title) => {
    const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
    s.addText(title, { placeholder: "title" });
    return s;
  };
  const stat = (s, x, y, w, big, small, name, size = 26, color = BLUE) => {
    text(s, big, { x, y, w, h: size / 60, fontSize: size, bold: true, color, objectName: name });
    text(s, small, { x, y: y + size / 60 + 0.04, w, h: 0.4, fontSize: 10.5, color: GREY, objectName: name + " label" });
  };

  // 1 title -----------------------------------------------------------------
  pres.addSection({ title: "Opening" });
  {
    const s = pres.addSlide({ masterName: "TITLE", sectionTitle: "Opening" });
    s.addShape(pres.shapes.RECTANGLE, { x: 0, y: 2.99, w: 10, h: 2.45, fill: { color: "FFFFFF" }, line: { color: "FFFFFF", width: 0 }, objectName: "cover template labels" });
    text(s, "Text 2 Task", { x: 0.5, y: 3.25, w: 9, h: 0.6, fontSize: 32, bold: true, color: NAVY, objectName: "project name" });
    text(s, "Generating synthetic VQA data from text: every answer computed, never typed.", { x: 0.5, y: 3.85, w: 9, h: 0.4, fontSize: 15, color: BLUE, objectName: "tagline" });
    text(s, [
      { text: "Team name: ", options: { bold: true } }, { text: "txt2task", options: { breakLine: true } },
      { text: "Team leader name: ", options: { bold: true } }, { text: process.env.TEAM_LEADER || "[team leader]", options: { breakLine: true } },
      { text: "Problem statement: ", options: { bold: true } }, { text: "Synthetic visual tasks with verifiable reference answers" },
    ], { x: 0.5, y: 4.45, w: 9, h: 0.85, fontSize: 12, paraSpaceAfter: 3, objectName: "team details" });
    s.addNotes("Text 2 Task turns a plain-language description of a visual task into a generator that produces images, questions and answers that are computed by code and checked against the image. Our first use case is reading meters and charts.");
  }

  // 2 problem ---------------------------------------------------------------
  pres.addSection({ title: "Problem" });
  {
    const s = slide("Problem", "Visual AI needs data you can trust, and it is scarce");
    const rows = [["LuClock", "Slow and costly", "Every answer is typed and checked by hand."],
      ["LuTriangleAlert", "Noisy labels", "Annotators disagree and make mistakes."],
      ["LuRepeat", "Leaks and saturates", "Public test sets end up in training data."],
      ["LuBot", "Model answers", "An answer key written by a model repeats its errors."]];
    rows.forEach(([ic, h, sub], i) => {
      const y = 1.5 + i * 0.88;
      disc(s, I[ic], 0.5, y, 0.56, h);
      text(s, h, { x: 1.25, y: y + 0.02, w: 3.6, h: 0.27, fontSize: 13, bold: true, color: NAVY, objectName: `${h} title` });
      text(s, sub, { x: 1.25, y: y + 0.3, w: 3.6, h: 0.25, fontSize: 11, color: GREY, objectName: `${h} text` });
    });
    const f = (D.fails || []).find((x) => x.gen === "dial_meter");
    picture(s, A("fail_dial_meter.jpg"), 5.2, 1.5, 4.3, 2.35, "electricity meter that a model misread", true);
    if (f) {
      s.addShape(pres.shapes.RECTANGLE, { x: 5.2, y: 3.95, w: 4.3, h: 0.95, fill: { color: PANEL }, line: { color: PANEL, width: 0 }, objectName: "failure caption panel" });
      text(s, [{ text: "Correct: ", options: { color: GREY } }, { text: f.truth, options: { bold: true, color: NAVY } },
        { text: "      Qwen3-VL 30B said: ", options: { color: GREY } }, { text: f.said, options: { bold: true, color: ORANGE } }],
      { x: 5.35, y: 4.05, w: 4.0, h: 0.3, fontSize: 12, objectName: "failure answers" });
      text(s, "Even strong models misread simple instruments, and measuring that needs answers we can prove.",
        { x: 5.35, y: 4.38, w: 4.0, h: 0.45, fontSize: 10, color: GREY, objectName: "failure takeaway" });
    }
    s.addNotes("Every field that uses visual AI, from industrial inspection to finance dashboards to medical devices, needs evaluation and training data. Hand labelling is slow and expensive, labels are noisy, public test sets leak into training data and saturate, and asking a model to write the answer key copies the model's own mistakes. The example on the right is a real answer from Qwen3-VL 30B on our server: it read 724 kWh on a meter that shows 9,825.");
  }

  // 3 solution --------------------------------------------------------------
  pres.addSection({ title: "Solution" });
  {
    const s = slide("Solution", "Our solution: Text 2 Task");
    text(s, "Describe a visual task in plain words; the factory writes the generator. Code draws every image, computes its answer and checks the image again.",
      { x: 0.5, y: 1.3, w: 9, h: 0.45, fontSize: 12, color: BODY, objectName: "solution sentence" });
    const uw = 8.7, uh = uw * 836 / 2480;
    s.addImage({ path: A("diagram_ui.png"), x: (10 - uw) / 2, y: 1.8, w: uw, h: uh, altText: "dashboard Inspect page: a chart photo, its questions with computed answers, and its verification receipt", objectName: "dashboard screenshot" });
    const steps = [["LuFileText", "Specify"], ["LuImage", "Render"], ["LuCalculator", "Compute answer"], ["LuShieldCheck", "Verify"]];
    const sx = [0.5, 1.85, 3.2, 5.1], lw = [0.62, 0.62, 1.18, 0.6], sy = 4.84;
    steps.forEach(([ic, t], i) => {
      disc(s, I[ic], sx[i], sy, 0.3, t);
      text(s, t, { x: sx[i] + 0.36, y: sy, w: lw[i], h: 0.3, fontSize: 10.5, bold: true, color: NAVY, valign: "middle", objectName: `${t} label` });
      if (i < 3) s.addShape(pres.shapes.LINE, { x: sx[i + 1] - 0.33, y: sy + 0.15, w: 0.25, h: 0, line: { color: LINE, width: 1.25, endArrowType: "triangle" }, objectName: `step arrow ${i + 1}` });
    });
    disc(s, I.LuGlobe, 6.45, sy, 0.3, "any domain");
    text(s, "Works for any image you can render.",
      { x: 6.81, y: sy, w: 2.7, h: 0.3, fontSize: 10.5, color: GREY, valign: "middle", objectName: "any domain text" });
    s.addNotes("This is the dashboard's Inspect page for the chart-reading project. The photo is a real factory output: the bar chart was drawn by code from a specification, placed on a page photographed by an image model, and checked against its specification. Each question shows the answer computed from the specification and its tolerance, which comes from the axis spacing; no person or model wrote them. On the right is the same page further down: the verification receipt lists every check this image passed, with the measured value and the limit. The same four steps (specify, render, compute the answer, verify) apply to any domain where an image can be generated from parameters.");
  }

  // 4 how it works -------------------------------------------------------------
  {
    const s = slide("Solution", "How it works: one sentence in, a verified benchmark out");
    s.addImage({ path: A("diagram_flow.png"), x: 0.5, y: 1.5, w: 9, h: 9 * 810 / 2480, altText: "use case flow from request to benchmark", objectName: "flow diagram" });
    text(s, "Three checkpoints are yours; every other step runs on its own and is checked by code.",
      { x: 0.5, y: 4.55, w: 9, h: 0.28, fontSize: 11, color: GREY, align: "center", objectName: "flow caption" });
    s.addNotes(`You type one sentence. Claude agents write the brief, research prior work with cited sources, design the task and have a critic attack it. You approve the brief and the design. A builder agent writes the generator, and code, not a model, decides whether it passes the contract tests and a 200-scene pilot, which you approve. Then plain code on the GPU server builds thousands of scenes, the gates drop any image that does not match its specification (${num(D.scenes_kept)} of ${num(D.scenes_req)} kept), optionally turns charts into photos, scores models and can produce training data. You get a dashboard and a dataset.`);
  }

  // 5 architecture -------------------------------------------------------------
  {
    const s = slide("Solution", "Architecture: agents write code, the GPU does the work");
    s.addImage({ path: A("diagram_architecture.png"), x: (10 - 3.5 * 2480 / 1000) / 2, y: 1.28, w: 3.5 * 2480 / 1000, h: 3.5, altText: "system architecture", objectName: "architecture diagram" });
    text(s, `Agents: intake, designer and builder on Claude Opus; scout on Haiku; readers and critic on Sonnet. A new task family cost about $${Math.round(RUN.cost)} of Claude.`,
      { x: 0.5, y: 4.83, w: 9, h: 0.25, fontSize: 10, color: GREY, align: "center", objectName: "architecture caption" });
    s.addNotes("Workstation: you send one request and approve checkpoints. The orchestrator (src/vtf/agents/orchestrator.py) runs one Claude agent per stage with only the tools it needs: arxiv_search, s2_search, hf_dataset_search and fetch_source for research, run_contract_tests for building. New generators join the generator library with their tests. GPU cluster on OpenShift: the worker pod (Python and Blender 4.2) builds datasets, runs every gate and scores models through the vLLM server running Qwen3-VL 30B. Qwen-Image-Edit runs as a separate job on the same H100, so the two take turns. Results land on shared storage and come back as task packages and scores for the dashboard.");
  }

  // 6 use case -----------------------------------------------------------------
  pres.addSection({ title: "Use case" });
  {
    const s = slide("Use case", "Use case: reading meters and charts");
    const tiles = [["g_gauge3d_a.jpg", "3D pressure gauge", false], ["g_bar_photo.jpg", "Bar chart photo", false],
      ["g_line_photo.jpg", "Line chart photo", false], ["s_gauge_panel.jpg", "Instrument panel", false],
      ["s_analog_clock.jpg", "Analog clock", true], ["g_scatter_photo.jpg", "Scatter plot photo", false],
      ["s_dial_meter.jpg", "Electricity meter", true], ["g_gauge3d_b.jpg", "3D gauge, dark bezel", false]];
    const tw = 1.48, th = 1.32, gx = 0.12;
    tiles.forEach(([f, cap, contain], i) => {
      const x = 0.5 + (i % 4) * (tw + gx), y = 1.4 + Math.floor(i / 4) * 1.82;
      picture(s, A(f), x, y, tw, th, cap, contain);
      text(s, cap, { x, y: y + th + 0.06, w: tw, h: 0.22, fontSize: 9.5, color: BODY, objectName: `${cap} caption` });
    });
    const stats = [[String(D.generators), "task generators"], [num(TOTAL_TASKS), "verified tasks"], [num(PHOTO_KEPT), "photoreal chart photos"]];
    stats.forEach(([big, small], i) => {
      const y = 1.45 + i * 1.2;
      if (i) rule(s, 7.15, y - 0.15, 2.35, `stat rule ${i}`);
      stat(s, 7.15, y, 2.35, big, small, `use case stat ${i + 1}`, 30);
    });
    s.addNotes("Our first use case is reading instruments and charts, a known weakness of vision models. The generators cover analog gauges (flat, panels and photoreal 3D renders in Blender), clocks, electricity meters, thermometers, measuring cylinders, log-scale bar charts and linear bar, line and scatter charts, with photoreal versions of the charts. Grouped bar, stacked bar and pie charts are being added. Each generator has three difficulty levels and passed a contract test before registration.");
  }

  // 7 verification -------------------------------------------------------------
  {
    const s = slide("Use case", "Verification: every image is measured again");
    const chain = [["chain_ref.jpg", "Real photo sets the style"], ["chain_scene.jpg", "Model shoots a blank page"],
      ["chain_chart.jpg", "Code draws the exact chart"], ["chain_photo.jpg", "Placed, then checked"]];
    const w = 2.1, gap = 0.2;
    chain.forEach(([f, cap], i) => {
      const x = 0.5 + i * (w + gap);
      picture(s, A(f), x, 1.35, w, 1.58, cap, f === "chain_chart.jpg");
      text(s, `${i + 1}. ${cap}`, { x, y: 3.0, w, h: 0.22, fontSize: 10, color: BODY, objectName: `chain caption ${i + 1}` });
      if (i < 3) s.addShape(pres.shapes.LINE, { x: x + w + 0.03, y: 2.14, w: gap - 0.06, h: 0, line: { color: GREY, width: 1.25, endArrowType: "triangle" }, objectName: `chain arrow ${i + 1}` });
    });
    rule(s, 0.5, 3.4, 9, "divider");
    text(s, "Rejected by the gates", { x: 0.5, y: 3.52, w: 3.4, h: 0.22, fontSize: 10.5, bold: true, color: NAVY, objectName: "rejected heading" });
    [["rej_photo_text.jpg", "Text added"], ["rej_photo_frame.jpg", "Cut off"]].forEach(([f, cap], i) => {
      const x = 0.5 + i * 1.75;
      picture(s, A(f), x, 3.8, 1.6, 1.0, cap);
      text(s, cap, { x, y: 4.85, w: 1.6, h: 0.2, fontSize: 9.5, bold: true, color: ORANGE, objectName: `rejected ${i + 1} reason` });
    });
    stat(s, 4.4, 3.65, 2.5, `${num(D.scenes_kept)} of ${num(D.scenes_req)}`, "drawn scenes passed every check", "drawn stat", 22);
    stat(s, 7.0, 3.65, 2.5, `${num(PHOTO_KEPT)} of ${num(PHOTO_MADE)}`, "photos kept; the rest dropped", "photo stat", 22);
    s.addShape(pres.shapes.RECTANGLE, { x: 4.4, y: 4.42, w: 5.1, h: 0.6, fill: { color: PANEL }, line: { color: PANEL, width: 0 }, objectName: "checks panel" });
    disc(s, I.LuShieldCheck, 4.52, 4.5, 0.44, "checks icon");
    text(s, "Each photo is checked against its spec: same text, marks in place, colours intact, nothing added.",
      { x: 5.08, y: 4.45, w: 4.35, h: 0.54, fontSize: 10, color: BODY, valign: "middle", objectName: "checks text" });
    s.addNotes(`Asked to photograph a chart directly, the image model changed its content in 20 of 20 pilot images. So it only photographs a blank page, code places the exact chart on it, and every photo is registered back to the clean chart: text unchanged, marks within half the tolerance, nothing added, colours intact. Drawn scenes pass their own gates: marks where the specification says, ticks and labels correct, no printed values that give the answer away, and safe margins between answers. A failed gate drops the image; gates are never loosened to keep more.`);
  }

  // 8 results: fine-tune ------------------------------------------------------------------
  pres.addSection({ title: "Results" });
  {
    const FT = D.finetune;
    const s = slide("Results", "Results: our data lifts a 2B model past a 30B model");
    // process strip: data, training, test ------------------------------------------------
    const steps = [
      ["LuDatabase", "Our dataset", `${num(FT.train_images)} images, ${num(FT.train_tasks)} questions`, `${FT.train_generators} generators, answers computed`],
      ["LuCpu", "Fine-tune", `${FT.model}, full fine-tune`, `1 epoch, ${FT.train_minutes} minutes on one H100`],
      ["LuClipboardCheck", "Test", `${FT.test_sets} test sets, ${num(FT.test_questions)} questions`, "New seeds; 3D gauges held out"],
    ];
    steps.forEach(([ic, h, l1, l2], i) => {
      const x = 0.5 + i * 3.08;
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.32, w: 2.82, h: 0.78, rectRadius: 0.08, fill: { color: PANEL }, line: { color: PANEL, width: 0 }, objectName: `${h} card` });
      disc(s, I[ic], x + 0.12, 1.45, 0.52, h, i === 1 ? NAVY : BLUE);
      text(s, h, { x: x + 0.76, y: 1.4, w: 2.0, h: 0.2, fontSize: 11, bold: true, color: NAVY, objectName: `${h} title` });
      text(s, l1, { x: x + 0.76, y: 1.62, w: 2.02, h: 0.2, fontSize: 9, color: BODY, objectName: `${h} line 1` });
      text(s, l2, { x: x + 0.76, y: 1.81, w: 2.02, h: 0.2, fontSize: 8.5, color: GREY, objectName: `${h} line 2` });
      if (i < 2) s.addImage({ data: CHEV, x: x + 2.86, y: 1.6, w: 0.2, h: 0.2, altText: "then", objectName: `arrow ${i + 1}` });
    });
    // comparison chart -------------------------------------------------------------------
    const cats = FT.groups.map((g) => g.label.replace("3D gauges (not in training)", "3D gauges (unseen)")).concat([`All ${FT.test_sets} sets`]);
    const ser = (k) => FT.groups.map((g) => Math.round(g[k] * 100)).concat([Math.round(FT[k] * 100)]);
    s.addChart(pres.charts.BAR, [
      { name: `${FT.model} before`, labels: cats, values: ser("before") },
      { name: `${FT.model} fine-tuned`, labels: cats, values: ser("after") },
      { name: FT.big_model, labels: cats, values: ser("big") },
    ], {
      x: 0.4, y: 2.25, w: 6.1, h: 2.95, barDir: "col", barGrouping: "clustered", chartColors: ["B8C2CE", BLUE, ORANGE],
      showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: '0"%"', dataLabelColor: BODY, dataLabelFontSize: 8, dataLabelFontFace: "+mn-lt",
      catAxisLabelColor: BODY, catAxisLabelFontSize: 9, catAxisLabelFontFace: "+mn-lt", catAxisLineShow: true, catAxisLineColor: LINE,
      valAxisHidden: true, valAxisMaxVal: 110, valAxisMinVal: 0, valGridLine: { style: "none" }, catGridLine: { style: "none" },
      barGapWidthPct: 60, barOverlapPct: -8, showLegend: true, legendPos: "t", legendFontSize: 9, legendFontFace: "+mn-lt", legendColor: BODY,
      showTitle: false, objectName: "fine-tune comparison chart" });
    // key numbers -------------------------------------------------------------------------
    const g3d = FT.groups.find((g) => g.label.startsWith("3D gauges"));
    const lead = Math.round((FT.after - FT.big) * 100);
    const keys = [
      [`${pct(FT.before)} to ${pct(FT.after)}`, `${FT.model} accuracy, before and after one epoch on our data`, BLUE],
      [`${lead} points above 30B`, `Fine-tuned 2B ${pct(FT.after)} vs ${FT.big_model} ${pct(FT.big)}, ahead on every group`, NAVY],
      [`${pct(g3d.before)} to ${pct(g3d.after)}`, "Photoreal 3D gauges, never in training: the skill transfers", BLUE],
    ];
    keys.forEach(([big, small, col], i) => {
      const y = 2.38 + i * 0.92;
      if (i) rule(s, 6.85, y - 0.12, 2.65, `key rule ${i}`);
      text(s, big, { x: 6.85, y, w: 2.65, h: 0.34, fontSize: 19, bold: true, color: col, objectName: `key number ${i + 1}` });
      text(s, small, { x: 6.85, y: y + 0.36, w: 2.65, h: 0.36, fontSize: 9, color: GREY, objectName: `key number ${i + 1} label` });
    });
    const P = D.photo_pair;
    s.addNotes(`${FT.summary} Groups: meters are six instrument generators, charts are four chart generators, chart photos are the photographed charts, 3D gauges are Blender renders that were left out of training. The same questions were put to all three models and scored by the same code, with tolerances from each task. Most of the gain is on generators the model trained on, with new random seeds; the 3D gauges show that what it learned from flat dials carries over to photoreal renders. The benchmark itself stays hard for large models: Qwen3-VL 30B drops from ${P ? pct(P.clean) : "n/a"} on clean charts to ${P ? pct(P.photo) : "n/a"} on photos of the same charts, and Claude Opus 5.5 reaches 97% on hard instrument panels, so the tasks separate models.`);
  }

  // 9 impact and deliverables -------------------------------------------------------
  pres.addSection({ title: "Impact" });
  {
    const s = slide("Impact", "Impact: trusted visual data for any domain");
    const cols = [["LuShieldCheck", "Trusted answers", "Computed, then verified"], ["LuLock", "No leakage", "New seeds, fresh test sets"],
      ["LuSlidersHorizontal", "Tunable difficulty", "Three calibrated levels"], ["LuGlobe", "Any domain", "Anything that can be rendered"]];
    cols.forEach(([ic, h, sub], i) => {
      const x = 0.5 + i * 2.3;
      disc(s, I[ic], x, 1.4, 0.62, h);
      text(s, h, { x, y: 2.15, w: 2.1, h: 0.27, fontSize: 13, bold: true, color: NAVY, objectName: `${h} title` });
      text(s, sub, { x, y: 2.45, w: 2.1, h: 0.25, fontSize: 11, color: GREY, objectName: `${h} text` });
    });
    rule(s, 0.5, 3.0, 9, "divider");
    text(s, "What we deliver", { x: 0.5, y: 3.15, w: 5, h: 0.25, fontSize: 12, bold: true, color: NAVY, objectName: "deliver heading" });
    const items = [["LuCode", "Source code and agents"], ["LuPackage", `${num(TOTAL_TASKS)} verified tasks`],
      ["LuLayoutDashboard", "Dashboard and command line"], ["LuBookOpen", "Docs and validation logs"]];
    items.forEach(([ic, t], i) => {
      const x = 0.5 + (i % 2) * 2.85, y = 3.55 + Math.floor(i / 2) * 0.68;
      disc(s, I[ic], x, y, 0.44, t);
      text(s, t, { x: x + 0.56, y, w: 2.2, h: 0.44, fontSize: 11, color: BODY, valign: "middle", objectName: `deliver ${i + 1}` });
    });
    s.addShape(pres.shapes.RECTANGLE, { x: 6.1, y: 3.15, w: 3.4, h: 1.85, fill: { color: PANEL }, line: { color: PANEL, width: 0 }, objectName: "cost panel" });
    stat(s, 6.35, 3.3, 3.0, `About $${Math.round(RUN.cost)}`, "of Claude usage per new task family", "cost stat", 22);
    stat(s, 6.35, 4.18, 3.0, "No annotators", "every answer comes from code", "annotator stat", 22);
    s.addNotes("Because every answer is computed and every image is checked, teams get evaluation data they can trust, fresh test sets on demand, and difficulty they can tune. The same generators produce training data. Claude is used only where judgement is needed: research, design and code; everything repeatable runs as plain code on our own GPU.");
  }

  // 10 thanks -------------------------------------------------------------------
  pres.addSection({ title: "Close" });
  {
    const s = pres.addSlide({ masterName: "THANKS", sectionTitle: "Close" });
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 5.35, y: 0.55, w: 4.25, h: 4.5, rectRadius: 0.1, fill: { color: NAVY, transparency: 12 },
      line: { color: "FFFFFF", width: 0.5, transparency: 70 }, objectName: "next steps panel" });
    text(s, "Next steps", { x: 5.65, y: 0.8, w: 3.7, h: 0.4, fontSize: 18, bold: true, color: "FFFFFF", objectName: "next steps title" });
    const steps = [
      ["More render backends", "Kubric, Omniverse Replicator and Unity next to Blender."],
      ["Video and multi-view tasks", "Motion, change over time and 3D spatial questions."],
      ["Tasks for social good", "Medicine dosing, home test strips, flood gauges."],
      ["Documents in 3D", "Invoices, receipts and forms, now being built."],
      ["Train at scale", "Bigger fine-tunes, harder levels, held-out generators."],
      ["Human review loop", "Spot checks in the dashboard with agreement scores."],
    ];
    steps.forEach(([h, sub], i) => {
      const y = 1.35 + i * 0.6;
      s.addShape(pres.shapes.OVAL, { x: 5.68, y: y + 0.06, w: 0.13, h: 0.13, fill: { color: ORANGE }, line: { color: ORANGE, width: 0 }, objectName: `next step ${i + 1} dot` });
      text(s, h, { x: 5.95, y, w: 3.45, h: 0.24, fontSize: 11.5, bold: true, color: "FFFFFF", objectName: `next step ${i + 1}` });
      text(s, sub, { x: 5.95, y: y + 0.24, w: 3.45, h: 0.24, fontSize: 9.5, color: "D5DDE8", objectName: `next step ${i + 1} detail` });
    });
    s.addNotes("Next steps. More render backends: Blender is the first 3D backend; Kubric, NVIDIA Omniverse Replicator and Unity would add physics, large scenes and new materials, each behind the same spec, answer and gate contract. Video and multi-view tasks extend the same idea to motion and 3D reasoning. Tasks for social good: medicine dosing is being built now, with home test strips and river flood gauges next. Documents in 3D are in the build stage. Training at scale: larger fine-tunes and held-out generators to measure transfer. Human review: reviewers spot-check samples in the dashboard and we report their agreement with the computed answers.");
  }

  const out = path.join(__dirname, "Text_2_Task_submission.pptx");
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log("wrote", out);
})();
