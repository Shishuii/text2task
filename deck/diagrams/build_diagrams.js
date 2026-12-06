// Writes deck/diagrams/{architecture,flow,ui}.html: designed figures with inline Lucide icons.
// deck/diagrams/render.py screenshots them to deck/assets/diagram_*.png at 2x (run by deck/rebuild.sh).
// Canvases are 1240 px wide and placed 9 in wide on the slide, so 20 px text is about 10 pt.
const fs = require("fs");
const path = require("path");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const lu = require("react-icons/lu");

const D = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "data.json")));
const BLUE = "#1B6EB5", NAVY = "#1F2A44", ORANGE = "#D9822B", SLATE = "#64748B", GREY = "#5F6B7A", LINE = "#94A3B8";
const svg = (name, size = 20, color = "#fff", sw = 2.1) =>
  ReactDOMServer.renderToStaticMarkup(React.createElement(lu[name], { size: String(size), color, strokeWidth: sw }));

const CSS = `
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: Arial, Helvetica, sans-serif; background: #fff; color: ${NAVY}; }
#canvas { position: relative; background: #fff; overflow: hidden; }
.abs { position: absolute; }
svg.wires { position: absolute; left: 0; top: 0; }
.lab { font-size: 15px; fill: ${SLATE}; }
`;
const page = (W, H, body, wires = "", extra = "") => `<!DOCTYPE html><html><head><meta charset="utf-8"><style>${CSS}${extra}</style></head><body>
<div id="canvas" style="width:${W}px;height:${H}px">${body}<svg class="wires" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">
<defs><marker id="a" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,1 L9,5 L0,9 z" fill="${LINE}"/></marker></defs>
${wires}</svg></div></body></html>`;
const out = (name, html) => fs.writeFileSync(path.join(__dirname, `${name}.html`), html);

// ============ architecture: two zones, strict grid, orthogonal connectors ============
{
  const W = 1240, H = 500, cw = 230, ch = 90;
  const C = [120, 390, 700, 970];               // card x by column
  const Rw = [110, 250, 390];                     // card y by row
  const mid = (c) => C[c] + cw / 2, ymid = (r) => Rw[r] + ch / 2;
  const card = (c, r, icon, t, s, col = BLUE, w = cw, inner = "", o = {}) => `
  <div class="abs" style="left:${C[c]}px;top:${Rw[r]}px;width:${w}px;height:${ch}px;background:#fff;border:1px solid #DCE3EC;border-radius:12px;box-shadow:0 1px 3px rgba(31,42,68,.08);padding:0 14px;display:flex;flex-direction:column;justify-content:center;${o.style || ""}">
    <div style="display:flex;align-items:center;gap:11px">
      <div style="flex:none;width:40px;height:40px;border-radius:10px;background:${col};display:flex;align-items:center;justify-content:center">${svg(icon, 21)}</div>
      <div><div style="font-size:17px;font-weight:700;white-space:nowrap">${t}</div>${s ? `<div style="font-size:14.5px;color:${GREY};margin-top:3px">${s}</div>` : ""}</div>
    </div>${inner}</div>`;
  const agents = [["LuClipboardList", "Intake"], ["LuSearch", "Scout"], ["LuBookOpen", "Readers"],
    ["LuPencilRuler", "Designer"], ["LuScale", "Critic"], ["LuHammer", "Builder"]];
  const chips = `<div style="display:flex;gap:5px;margin-top:14px">${agents.map(([ic, n]) =>
    `<div style="display:flex;align-items:center;gap:5px;background:#EEF4FB;border-radius:14px;padding:3px 7px 3px 3px">
      <div style="width:19px;height:19px;border-radius:50%;background:${BLUE};display:flex;align-items:center;justify-content:center">${svg(ic, 11)}</div>
      <span style="font-size:12.5px;color:${NAVY}">${n}</span></div>`).join("")}</div>`;
  const zone = (x, w, title, icon) => `<div class="abs" style="left:${x}px;top:10px;width:${w}px;height:${H - 20}px;background:#F4F7FB;border-radius:16px;border:1px solid #E3E9F1">
    <div style="position:absolute;left:20px;top:16px;display:flex;align-items:center;gap:8px;font-size:15px;font-weight:700;letter-spacing:.6px;color:${SLATE};text-transform:uppercase">${svg(icon, 17, SLATE)}${title}</div></div>`;
  const body = `
  ${zone(100, 540, "Your workstation", "LuLaptop")}
  ${zone(680, 540, "GPU cluster (OpenShift)", "LuCloud")}
  <div class="abs" style="left:6px;top:${ymid(0) - 52}px;width:84px;text-align:center">
    <div style="width:56px;height:56px;margin:0 auto;border-radius:50%;background:${ORANGE};display:flex;align-items:center;justify-content:center">${svg("LuUser", 28)}</div>
    <div style="font-size:18px;font-weight:700;margin-top:6px">You</div><div style="font-size:14px;color:${GREY}">ask, approve</div></div>
  ${card(0, 0, "LuWorkflow", "Orchestrator", "6 Claude agents, one per stage", BLUE, C[1] + cw - C[0], chips, { style: `top:58px;height:${Rw[0] + ch - 58}px` })}
  ${card(0, 1, "LuWrench", "Agent tools", "search, fetch, test")}
  ${card(1, 1, "LuBoxes", "Generator library", `${D.generators} generators`)}
  ${card(0, 2, "LuLayoutDashboard", "Dashboard", "inspect, scores")}
  ${card(1, 2, "LuPackage", "Task packages", "images, answers")}
  <div class="abs" style="left:${C[2]}px;top:58px;width:${C[3] + cw - C[2]}px;height:34px;border-radius:8px;background:${NAVY};color:#fff;display:flex;align-items:center;justify-content:center;gap:9px;font-size:15.5px;font-weight:700">${svg("LuCpu", 18)}One H100 GPU, shared by turns</div>
  ${card(2, 0, "LuBrain", "Model server", "Qwen3-VL 30B", NAVY)}
  ${card(3, 0, "LuCamera", "Image model", "Qwen-Image-Edit", NAVY)}
  ${card(2, 1, "LuServer", "Worker", "build, verify, score", NAVY)}
  ${card(3, 1, "LuDatabase", "Shared storage", "datasets, logs", NAVY)}`;
  const L = (d, o = {}) => `<path d="${d}" fill="none" stroke="${LINE}" stroke-width="2" ${o.both ? 'marker-start="url(#a)"' : ""} marker-end="url(#a)"/>`;
  const T = (x, y, s, a = "start") => `<text class="lab" x="${x}" y="${y}" text-anchor="${a}">${s}</text>`;
  const yb = (r) => Rw[r] + ch, yt = (r) => Rw[r];
  const wires = [
    L(`M90,${ymid(0)} H${C[0] - 3}`),
    L(`M${mid(0)},${yb(0) + 2} V${yt(1) - 3}`), T(mid(0) + 9, (yb(0) + yt(1)) / 2 + 5, "tool calls"),
    L(`M${mid(1)},${yb(0) + 2} V${yt(1) - 3}`), T(mid(1) + 9, (yb(0) + yt(1)) / 2 + 5, "new generator"),
    L(`M${C[1] + cw + 2},${ymid(1)} H${C[2] - 3}`), T((C[1] + cw + C[2]) / 2, ymid(1) - 9, "code", "middle"),
    L(`M${mid(2)},${yb(0) + 3} V${yt(1) - 3}`, { both: true }), T(mid(2) + 9, (yb(0) + yt(1)) / 2 + 5, "questions"),
    L(`M${mid(3)},${yb(0) + 2} V${yt(1) - 3}`), T(mid(3) + 9, (yb(0) + yt(1)) / 2 + 5, "page photos"),
    L(`M${C[2] + cw + 2},${ymid(1)} H${C[3] - 3}`),
    L(`M${mid(3)},${yb(1) + 2} V${ymid(2)} H${C[1] + cw + 3}`), T(C[2] + 10, ymid(2) - 9, "results"),
    L(`M${C[1] - 2},${ymid(2)} H${C[0] + cw + 3}`),
  ].join("\n");
  out("architecture", page(W, H, body, wires));
}

// ============ use-case flow: one journey line with six milestones ============
{
  const W = 1240, H = 405, LY = 190, R = 40;          // line y, milestone radius
  const who = { you: [ORANGE, "You"], agent: [BLUE, "Claude agent"], code: [SLATE, "Code"], gpu: [NAVY, "GPU server"] };
  const X = [300, 440, 580, 720, 860, 1000];
  const ms = [
    ["you", "LuMessageSquare", "Ask", "one sentence", [["agent", "Intake"]]],
    ["agent", "LuSearch", "Research", "cited sources", [["agent", "Scout"], ["agent", "Readers"]]],
    ["agent", "LuPencilRuler", "Design", "task and checks", [["agent", "Designer"], ["agent", "Critic"]]],
    ["agent", "LuHammer", "Build", "generator, tests", [["agent", "Builder"]]],
    ["code", "LuShieldCheck", "Verify", "tests, pilot", [["code", "Contract tests"], ["code", "Gates"]]],
    ["gpu", "LuServer", "Deliver", "build at scale", [["gpu", "Render"], ["gpu", "Score"]]],
  ];
  const flags = [[(X[0] + X[1]) / 2, "brief"], [(X[2] + X[3]) / 2, "design"], [(X[4] + X[5]) / 2, "pilot"]];
  const req = (D.request || "").split(" and grow")[0];
  let body = `<div class="abs" style="left:0;top:${LY - 70}px;width:${W}px;height:140px;background:linear-gradient(90deg,#FFF6EE 0%,#F2F7FC 22%,#F2F7FC 78%,#EEF1F6 100%)"></div>`;
  // start: the request as a speech bubble
  body += `<div class="abs" style="left:18px;top:${LY - 62}px;width:208px;background:#fff;border:1.5px solid ${ORANGE};border-radius:14px;padding:12px 14px;box-shadow:0 2px 6px rgba(31,42,68,.08)">
    <div style="display:flex;align-items:center;gap:7px;font-size:13px;font-weight:700;color:${ORANGE};letter-spacing:.5px;text-transform:uppercase">${svg("LuUser", 15, ORANGE)}Your request</div>
    <div style="font-size:15px;line-height:1.3;font-style:italic;margin-top:6px">"${req}."</div></div>`;
  ms.forEach(([w, ic, t, s, ch], i) => {
    const [col] = who[w], x = X[i];
    body += `<div class="abs" style="left:${x - R}px;top:${LY - R}px;width:${2 * R}px;height:${2 * R}px;border-radius:50%;background:#fff;border:5px solid ${col};display:flex;align-items:center;justify-content:center;box-shadow:0 3px 8px rgba(31,42,68,.12)">${svg(ic, 32, col, 2)}</div>
    <div class="abs" style="left:${x - 68}px;top:${LY + R + 14}px;width:136px;text-align:center">
      <div style="font-size:20px;font-weight:700">${t}</div><div style="font-size:15px;color:${GREY};margin-top:3px">${s}</div>
      <div style="display:flex;flex-direction:column;align-items:center;gap:5px;margin-top:10px">${ch.map(([cw, n]) =>
        `<div style="font-size:13.5px;color:${who[cw][0]};background:#fff;border:1px solid ${who[cw][0]}55;border-radius:12px;padding:3px 10px">${n}</div>`).join("")}</div></div>`;
  });
  flags.forEach(([x, what]) => {
    body += `<div class="abs" style="left:${x - 60}px;top:22px;width:120px;text-align:center">
      <div style="display:inline-flex;align-items:center;gap:5px;background:${ORANGE};color:#fff;border-radius:12px;padding:4px 10px;font-size:13.5px;font-weight:700">${svg("LuCheck", 14)}You approve</div>
      <div style="font-size:14px;color:${GREY};margin-top:4px">the ${what}</div></div>`;
  });
  // end: what you get
  const outs = [["LuDatabase", "Dataset"], ["LuLayoutDashboard", "Dashboard"], ["LuChartColumn", "Scores"]];
  body += `<div class="abs" style="left:1082px;top:${LY - 78}px;width:146px;display:flex;flex-direction:column;gap:9px">${outs.map(([ic, n]) =>
    `<div style="display:flex;align-items:center;gap:10px;background:#fff;border-radius:12px;padding:7px 10px;box-shadow:0 2px 6px rgba(31,42,68,.10)">
      <div style="width:32px;height:32px;border-radius:50%;background:${NAVY};display:flex;align-items:center;justify-content:center">${svg(ic, 17)}</div>
      <span style="font-size:16px;font-weight:700">${n}</span></div>`).join("")}</div>`;
  // legend
  body += `<div class="abs" style="left:300px;top:${H - 34}px;display:flex;gap:30px;font-size:15px;color:${NAVY}">
    <span style="color:${GREY}">Ring colour: who acts</span>${Object.values(who).map(([c, n]) =>
    `<span style="display:flex;align-items:center;gap:7px"><span style="width:14px;height:14px;border-radius:50%;border:3.5px solid ${c}"></span>${n}</span>`).join("")}</div>`;
  let wires = `<path d="M226,${LY} H${X[0] - R - 4}" stroke="${LINE}" stroke-width="3" fill="none"/>`;
  for (let i = 0; i < 5; i++) wires += `<path d="M${X[i] + R + 4},${LY} H${X[i + 1] - R - 6}" stroke="${LINE}" stroke-width="3" fill="none" marker-end="url(#a)"/>`;
  wires += `<path d="M${X[5] + R + 4},${LY} H1078" stroke="${LINE}" stroke-width="3" fill="none" marker-end="url(#a)"/>`;
  flags.forEach(([x]) => { wires += `<path d="M${x},74 V${LY - 8}" stroke="${ORANGE}" stroke-width="2" stroke-dasharray="4 4"/><circle cx="${x}" cy="${LY}" r="7" fill="${ORANGE}" stroke="#fff" stroke-width="2.5"/>`; });
  out("flow", page(W, H, body, wires));
}

// ============ slide 3: dashboard screenshots in a browser frame ============
{
  const W = 1240, H = 418, A = (f) => path.join(__dirname, "..", "assets", f);
  const dots = ["#FF5F57", "#FEBC2E", "#28C840"].map((c) => `<span style="width:11px;height:11px;border-radius:50%;background:${c}"></span>`).join("");
  const bar = (label) => `<div style="height:32px;background:#F3F5F8;border-bottom:1px solid #E2E8F0;display:flex;align-items:center;gap:7px;padding:0 13px">${dots}
    <div style="margin-left:14px;flex:1;max-width:520px;height:20px;border-radius:6px;background:#fff;border:1px solid #E2E8F0;font-size:12px;color:${GREY};display:flex;align-items:center;padding-left:10px">${label}</div></div>`;
  const frame = (x, y, w, label, img, fade) => `<div class="abs" style="left:${x}px;top:${y}px;width:${w}px;border:1px solid #D5DDE8;border-radius:12px;overflow:hidden;background:#fff;box-shadow:0 10px 28px rgba(31,42,68,.16)">
    ${bar(label)}<div style="position:relative;${fade ? `height:${fade}px;overflow:hidden;padding:8px 0 0 14px;` : ""}"><img src="file://${img}" style="display:block;width:100%">
    ${fade ? `<div style="position:absolute;left:0;right:0;bottom:0;height:60px;background:linear-gradient(rgba(255,255,255,0),#fff)"></div>` : ""}</div></div>`;
  const body = frame(14, 14, 866, "Text 2 Task / Projects / Chart reading / Inspect", A("ui_inspect.png"), 0) +
    frame(904, 14, 322, "Inspect, further down the page", A("ui_receipt.png"), 355);
  out("ui", page(W, H, body));
}
console.log("diagrams written");
