/*
 * zzj小红点注释 前端
 * ---------------------------------------------------------------------------
 * 顶层 DOM 覆盖层上的画布注释：折叠时仅显示一个红点，点击展开便签框，双击编辑，
 * 设置面板可改颜色/圆点大小/字号，并支持吸附到节点。参考 Time-image 交互思路，
 * 按 zzj 规范独立重写（简化页面级缩放补偿，按画布缩放同步大小与位置）。
 */

import { app } from "../../scripts/app.js";

const ZZJ_NODE = "ZzjPinNote";
const ZZJ_DEFAULT_DOT = 22;
const ZZJ_MIN_DOT = 8;
const ZZJ_MAX_DOT = 48;
const ZZJ_MIN_FONT = 10;
const ZZJ_MAX_FONT = 48;
const ZZJ_DEFAULT_FONT = 14;
const ZZJ_FRAME_W = 280;
const ZZJ_FRAME_MAX_H = 420;
const ZZJ_EDGE = 8;
const ZZJ_LAYER_Z = 1690;

const ZZJ_COLORS = [
  { id: "red", zh: "绯红", light: "#ff9689", mid: "#e63b2e", dark: "#9e1a12", edge: "rgba(255,150,137,.45)", glow: "rgba(236,74,58,.32)", accent: "#a8443a", text: "#ffaba0" },
  { id: "orange", zh: "暖橙", light: "#ffc07a", mid: "#f58220", dark: "#b34e08", edge: "rgba(255,192,122,.45)", glow: "rgba(245,130,32,.32)", accent: "#b46324", text: "#ffcd96" },
  { id: "amber", zh: "琥珀", light: "#ffe487", mid: "#e8b923", dark: "#9f7708", edge: "rgba(255,228,135,.45)", glow: "rgba(232,185,35,.30)", accent: "#a88426", text: "#ffe79c" },
  { id: "green", zh: "青柠", light: "#9cf0a4", mid: "#39c45a", dark: "#147a36", edge: "rgba(156,240,164,.45)", glow: "rgba(57,196,90,.30)", accent: "#3f9a59", text: "#a9f2b1" },
  { id: "teal", zh: "薄荷", light: "#8cf0e2", mid: "#20bda9", dark: "#0b7469", edge: "rgba(140,240,226,.45)", glow: "rgba(32,189,169,.30)", accent: "#2b9487", text: "#9af3e7" },
  { id: "blue", zh: "晴空", light: "#93c9ff", mid: "#3b90f2", dark: "#154c9e", edge: "rgba(147,201,255,.45)", glow: "rgba(59,144,242,.30)", accent: "#3f7ec2", text: "#a6d0ff" },
  { id: "purple", zh: "星云", light: "#d2a8ff", mid: "#9152e8", dark: "#55219c", edge: "rgba(210,168,255,.45)", glow: "rgba(145,82,232,.32)", accent: "#8250bd", text: "#dab8ff" },
  { id: "pink", zh: "樱粉", light: "#ffb0d5", mid: "#ef62a6", dark: "#a52a68", edge: "rgba(255,176,213,.45)", glow: "rgba(239,98,166,.30)", accent: "#b44a80", text: "#ffbddb" },
  { id: "aurora", zh: "极光", light: "#9ef7e0", mid: "#5aa4f0", dark: "#7b4ad6", edge: "rgba(158,247,224,.45)", glow: "rgba(90,164,240,.32)", accent: "#5a7fc0", text: "#b4d8ff" },
];
const ZZJ_DEFAULT_COLOR = "red";

const items = new Map(); // node.id -> item
let zzjSyncStarted = false;
let zzjActiveDrag = null;
let zzjDrawPatched = false;

function isPin(node) {
  return !!node && (node.comfyClass === ZZJ_NODE || node.type === ZZJ_NODE);
}

function textWidget(node) {
  return node.widgets?.find((w) => w.name === "text");
}

function noteText(node) {
  return String(textWidget(node)?.value ?? "");
}

function setNoteText(node, value) {
  const w = textWidget(node);
  if (w) w.value = value;
}

function props(node) {
  node.properties ||= {};
  const p = node.properties;
  if (p.pinNoteColor === undefined) p.pinNoteColor = ZZJ_DEFAULT_COLOR;
  if (p.pinNoteDotSize === undefined) p.pinNoteDotSize = ZZJ_DEFAULT_DOT;
  if (p.pinNoteFontSize === undefined) p.pinNoteFontSize = ZZJ_DEFAULT_FONT;
  if (p.pinNoteExpanded === undefined) p.pinNoteExpanded = false;
  if (p.pinNoteSnap === undefined) p.pinNoteSnap = false;
  if (p.pinNoteHostId === undefined) p.pinNoteHostId = null;
  if (p.pinNoteRelX === undefined) p.pinNoteRelX = 0;
  if (p.pinNoteRelY === undefined) p.pinNoteRelY = 0;
  return p;
}

function colorOf(node) {
  return ZZJ_COLORS.find((c) => c.id === props(node).pinNoteColor) || ZZJ_COLORS[0];
}

function dotSize(node) {
  const n = Number(props(node).pinNoteDotSize);
  return Number.isFinite(n) ? Math.max(ZZJ_MIN_DOT, Math.min(ZZJ_MAX_DOT, Math.round(n))) : ZZJ_DEFAULT_DOT;
}

function fontSize(node) {
  const n = Number(props(node).pinNoteFontSize);
  return Number.isFinite(n) ? Math.max(ZZJ_MIN_FONT, Math.min(ZZJ_MAX_FONT, Math.round(n))) : ZZJ_DEFAULT_FONT;
}

function markDirty(node) {
  node.setDirtyCanvas?.(true, true);
  app.graph?.setDirtyCanvas?.(true, true);
}

function getZoom() {
  return Math.max(0.1, Number(app.canvas?.ds?.scale) || 1);
}

function canvasToViewport(x, y) {
  const canvas = app.canvas;
  const rect = canvas?.canvas?.getBoundingClientRect?.();
  let off;
  if (typeof canvas?.convertOffsetToCanvas === "function") {
    off = canvas.convertOffsetToCanvas([x, y]);
  } else {
    const ds = canvas?.ds;
    off = [(x + (ds?.offset?.[0] || 0)) * getZoom(), (y + (ds?.offset?.[1] || 0)) * getZoom()];
  }
  return [(rect?.left || 0) + off[0], (rect?.top || 0) + off[1]];
}

function clientToCanvas(clientX, clientY) {
  const canvas = app.canvas;
  if (typeof canvas?.convertEventToCanvasOffset === "function") {
    const p = canvas.convertEventToCanvasOffset({ clientX, clientY });
    if (p && Number.isFinite(p[0]) && Number.isFinite(p[1])) return [p[0], p[1]];
  }
  const rect = canvas?.canvas?.getBoundingClientRect?.();
  const ds = canvas?.ds;
  const scale = Number(ds?.scale) || 1;
  const offset = ds?.offset || [0, 0];
  return [(clientX - (rect?.left || 0)) / scale - offset[0], (clientY - (rect?.top || 0)) / scale - offset[1]];
}

function nodeBounds(node) {
  if (!node || node.flags?.removed) return null;
  const dom = document.querySelector(`[data-node-id="${node.id}"]`);
  if (dom?.getBoundingClientRect && dom.getClientRects?.().length) {
    const rect = dom.getBoundingClientRect();
    if (rect.width > 0 && rect.height > 0) {
      const [x1, y1] = clientToCanvas(rect.left, rect.top);
      const [x2, y2] = clientToCanvas(rect.right, rect.bottom);
      return { x: x1, y: y1, w: x2 - x1, h: y2 - y1 };
    }
  }
  const titleH = node.title_mode === globalThis.LiteGraph?.NO_TITLE ? 0 : 24;
  const w = Number(node.size?.[0]) || 0;
  const h = Number(node.size?.[1]) || 0;
  if (w <= 0 || h <= 0) return null;
  return { x: node.pos[0], y: node.pos[1] - titleH, w, h: h + titleH };
}

function rectCircleOverlap(b, cx, cy, r) {
  const nx = Math.max(b.x, Math.min(cx, b.x + b.w));
  const ny = Math.max(b.y, Math.min(cy, b.y + b.h));
  return (cx - nx) ** 2 + (cy - ny) ** 2 <= r * r;
}

function clampToBounds(point, b, margin) {
  const m = Math.min(margin, b.w / 2, b.h / 2);
  return [
    Math.max(b.x + m, Math.min(point[0], b.x + b.w - m)),
    Math.max(b.y + m, Math.min(point[1], b.y + b.h - m)),
  ];
}

function hostMargin(node) {
  return Math.max(ZZJ_EDGE, dotSize(node) / 2 + 2);
}

function findHost(node) {
  const id = props(node).pinNoteHostId;
  if (id == null) return null;
  const host = app.graph?._nodes?.find((n) => n && n.id === id && !n.flags?.removed);
  if (!host) props(node).pinNoteHostId = null;
  return host || null;
}

function findOverlappingHost(node, point) {
  const nodes = app.graph?._nodes ?? [];
  const r = dotSize(node) / 2;
  for (let i = nodes.length - 1; i >= 0; i -= 1) {
    const other = nodes[i];
    if (!other || other === node || other.flags?.removed) continue;
    const b = nodeBounds(other);
    if (!b) continue;
    if (rectCircleOverlap(b, point[0], point[1], r)) return other;
  }
  return null;
}

function attachTo(node, host, point) {
  const p = props(node);
  const b = nodeBounds(host);
  const pos = b ? clampToBounds(point, b, hostMargin(node)) : point;
  p.pinNoteHostId = host.id;
  p.pinNoteRelX = pos[0] - host.pos[0];
  p.pinNoteRelY = pos[1] - host.pos[1];
  node.pos[0] = pos[0];
  node.pos[1] = pos[1];
  markDirty(node);
}

function detach(node) {
  props(node).pinNoteHostId = null;
  markDirty(node);
}

function tryAttach(node) {
  if (!props(node).pinNoteSnap) return;
  if (findHost(node)) return;
  const hit = findOverlappingHost(node, [node.pos[0], node.pos[1]]);
  if (hit) attachTo(node, hit, [node.pos[0], node.pos[1]]);
}

function constrain(node, proposed) {
  if (!props(node).pinNoteSnap) return proposed;
  let host = findHost(node);
  if (!host) {
    host = findOverlappingHost(node, proposed);
    if (host) attachTo(node, host, proposed);
  }
  if (!host) return proposed;
  const b = nodeBounds(host);
  if (!b) return proposed;
  const clamped = clampToBounds(proposed, b, hostMargin(node));
  props(node).pinNoteRelX = clamped[0] - host.pos[0];
  props(node).pinNoteRelY = clamped[1] - host.pos[1];
  return clamped;
}

function applyHostFollow(node) {
  const p = props(node);
  if (!p.pinNoteSnap) return;
  const host = findHost(node);
  if (!host) return;
  const b = nodeBounds(host);
  if (!b) return;
  let target = [host.pos[0] + p.pinNoteRelX, host.pos[1] + p.pinNoteRelY];
  target = clampToBounds(target, b, hostMargin(node));
  p.pinNoteRelX = target[0] - host.pos[0];
  p.pinNoteRelY = target[1] - host.pos[1];
  if (Math.abs(node.pos[0] - target[0]) > 0.01 || Math.abs(node.pos[1] - target[1]) > 0.01) {
    node.pos[0] = target[0];
    node.pos[1] = target[1];
    markDirty(node);
  }
}

function el(tag, style, cls) {
  const e = document.createElement(tag);
  if (style) e.style.cssText = style;
  if (cls) e.className = cls;
  return e;
}

let zzjStyles = false;
function installStyles() {
  if (zzjStyles) return;
  const style = document.createElement("style");
  style.id = "zzj-pin-note-style";
  style.textContent = `
    #zzj-pin-note-layer .tpn-dot { transform: scale(var(--tpn-zoom,1)); transform-origin: center; animation: tpn-pulse 2.4s ease-in-out infinite; }
    #zzj-pin-note-layer .tpn-dot:hover { filter: brightness(1.1); }
    #zzj-pin-note-layer .tpn-dot.tpn-snapped { animation: none; box-shadow: 0 2px 8px rgba(0,0,0,.5), 0 0 0 5px var(--tpn-ring, rgba(236,74,58,.32)); }
    @keyframes tpn-pulse {
      0%,100% { box-shadow: 0 2px 8px rgba(0,0,0,.5), 0 0 0 3px var(--tpn-glow, rgba(236,74,58,.32)); }
      50% { box-shadow: 0 2px 10px rgba(0,0,0,.55), 0 0 0 8px var(--tpn-glow, rgba(236,74,58,.32)); }
    }
    #zzj-pin-note-layer .tpn-frame { transform: scale(var(--tpn-scale,1)) !important; transform-origin: bottom left; }
    #zzj-pin-note-layer .tpn-settings { transform: scale(var(--tpn-scale,1)) !important; transform-origin: top left; }
    #zzj-pin-note-layer input[type="range"], #zzj-pin-note-layer input[type="checkbox"] { accent-color: var(--tpn-accent,#ffaba0); }
    #zzj-pin-note-layer button:hover { filter: brightness(1.15); }
  `;
  document.head.appendChild(style);
  zzjStyles = true;
}

function getLayer() {
  installStyles();
  let layer = document.getElementById("zzj-pin-note-layer");
  if (!layer) {
    layer = el("div", `position:fixed;inset:0;pointer-events:none;z-index:${ZZJ_LAYER_Z};overflow:hidden;zoom:1;transform:none`);
    layer.id = "zzj-pin-note-layer";
    document.documentElement.appendChild(layer);
  }
  let z = ZZJ_LAYER_Z;
  try {
    const overlay = Number(getComputedStyle(document.documentElement).getPropertyValue("--z-index-overlay"));
    if (Number.isFinite(overlay) && overlay > 100) z = overlay - 10;
  } catch (_) { /* ignore */ }
  layer.style.zIndex = String(z);
  return layer;
}

function itemFor(node) {
  return items.get(node.id);
}

function applyColor(item) {
  if (!item) return;
  const s = colorOf(item.node);
  const root = item.root;
  root.style.setProperty("--tpn-accent", s.text);
  root.style.setProperty("--tpn-glow", s.glow);
  root.style.setProperty("--tpn-ring", s.glow);
  item.dot.style.background = `radial-gradient(circle at 34% 28%, ${s.light}, ${s.mid} 58%, ${s.dark})`;
  item.dot.style.border = `1px solid ${s.edge}`;
  item.frame.style.borderColor = s.accent;
  item.title.style.color = s.text;
}

function renderBody(item) {
  const text = noteText(item.node);
  item.body.textContent = text.trim() ? text : "双击编辑注释内容…";
  item.body.style.color = text.trim() ? "#eef0f3" : "#8d949e";
  item.body.style.fontSize = `${fontSize(item.node)}px`;
}

function closeSettings(item) {
  if (!item) return;
  item.settings?.remove();
  item.settings = null;
  item.gear?.classList.remove("tpn-active");
}

function updateStatus(item) {
  if (!item?.settings) return;
  const host = findHost(item.node);
  if (item.snapStatus) {
    item.snapStatus.textContent = host ? `已吸附 #${host.id}${host.title ? " · " + host.title : ""}` : "未吸附";
    item.snapStatus.style.color = host ? colorOf(item.node).text : "#8d949e";
  }
  if (item.detachBtn) item.detachBtn.style.display = host ? "inline-block" : "none";
}

function openSettings(item) {
  if (!item) return;
  if (item.settings) { closeSettings(item); return; }
  const node = item.node;
  const p = props(node);

  const panel = el("div", "position:fixed;width:236px;box-sizing:border-box;padding:12px;background:#23262c;border:1px solid #5c626e;border-radius:10px;box-shadow:0 12px 34px rgba(0,0,0,.55);color:#eceff3;font:12px/1.4 'Segoe UI',Arial,sans-serif;pointer-events:auto;z-index:4", "tpn-settings");
  panel.addEventListener("pointerdown", (e) => e.stopPropagation());
  panel.addEventListener("dblclick", (e) => e.stopPropagation());

  const head = el("div", "display:flex;align-items:center;justify-content:space-between;font-weight:600;font-size:13px;margin-bottom:10px");
  head.textContent = "设置";
  const headClose = el("button", "border:0;background:transparent;color:#aaa;cursor:pointer;font-size:16px;line-height:1");
  headClose.textContent = "×";
  headClose.addEventListener("click", () => closeSettings(item));
  head.append(headClose);
  panel.append(head);

  const colorRow = el("div", "margin-bottom:10px");
  const colorLabel = el("div", "color:#c8ced8;font-size:11px;margin-bottom:6px");
  colorLabel.textContent = "颜色风格";
  const swatches = el("div", "display:flex;flex-wrap:wrap;gap:7px");
  for (const s of ZZJ_COLORS) {
    const sw = el("button", `width:22px;height:22px;padding:0;border:2px solid transparent;border-radius:50%;background:radial-gradient(circle at 34% 28%, ${s.light}, ${s.mid} 58%, ${s.dark});cursor:pointer`, "tpn-swatch");
    sw.title = s.zh;
    sw.dataset.color = s.id;
    sw.addEventListener("click", (e) => {
      e.stopPropagation();
      p.pinNoteColor = s.id;
      applyColor(item);
      syncSwatch();
      markDirty(node);
    });
    swatches.append(sw);
  }
  const syncSwatch = () => {
    const id = colorOf(node).id;
    for (const b of swatches.querySelectorAll(".tpn-swatch")) {
      const active = b.dataset.color === id;
      b.style.borderColor = active ? "#fff" : "transparent";
      b.style.boxShadow = active ? "0 0 0 2px rgba(255,255,255,.18)" : "none";
    }
  };
  colorRow.append(colorLabel, swatches);
  panel.append(colorRow);
  syncSwatch();

  const makeSlider = (labelText, min, max, current, onChange) => {
    const row = el("label", "display:flex;align-items:center;gap:8px;margin-bottom:8px");
    const lab = el("span", "flex:0 0 64px");
    lab.textContent = labelText;
    const range = el("input", "flex:1;min-width:0", "tpn-range");
    range.type = "range";
    range.min = String(min);
    range.max = String(max);
    range.value = String(current);
    const val = el("span", "min-width:28px;text-align:right;color:var(--tpn-accent)");
    val.textContent = range.value;
    range.addEventListener("input", () => { val.textContent = range.value; onChange(Math.round(Number(range.value))); });
    row.append(lab, range, val);
    panel.append(row);
  };

  makeSlider("圆点大小", ZZJ_MIN_DOT, ZZJ_MAX_DOT, dotSize(node), (v) => {
    p.pinNoteDotSize = v;
    try { node.setSize?.([v, v]); } catch (_) { /* ignore */ }
    const host = findHost(node);
    const b = host ? nodeBounds(host) : null;
    if (b) {
      const c = clampToBounds([node.pos[0], node.pos[1]], b, hostMargin(node));
      node.pos[0] = c[0]; node.pos[1] = c[1];
      p.pinNoteRelX = c[0] - host.pos[0];
      p.pinNoteRelY = c[1] - host.pos[1];
    } else if (p.pinNoteSnap) tryAttach(node);
    syncItems(true);
    markDirty(node);
  });

  makeSlider("字体大小", ZZJ_MIN_FONT, ZZJ_MAX_FONT, fontSize(node), (v) => {
    p.pinNoteFontSize = v;
    renderBody(item);
    if (item.editor) item.editor.style.fontSize = `${fontSize(node)}px`;
    markDirty(node);
  });

  const snapRow = el("label", "display:flex;align-items:center;gap:8px;margin-bottom:4px;cursor:pointer");
  const snapCheck = el("input", "cursor:pointer", "tpn-snap");
  snapCheck.type = "checkbox";
  snapCheck.checked = !!p.pinNoteSnap;
  const snapLabel = el("span");
  snapLabel.textContent = "吸附到节点";
  snapRow.append(snapCheck, snapLabel);
  panel.append(snapRow);

  const snapTip = el("div", "color:#929aa6;font-size:11px;line-height:1.4;margin-bottom:6px");
  snapTip.textContent = "开启后，小红点与节点重合时会被吸附：只能在节点内移动，并跟随节点一起移动。";
  panel.append(snapTip);

  const status = el("div", "font-size:11px;margin-bottom:6px");
  panel.append(status);

  const detachBtn = el("button", "padding:4px 9px;margin:0 6px 8px 0;border:1px solid #6a4650;border-radius:6px;background:#3a2630;color:#ffb1a5;cursor:pointer;font-size:11px", "tpn-detach");
  detachBtn.textContent = "解除吸附";
  detachBtn.addEventListener("click", () => detach(node));
  panel.append(detachBtn);

  const foot = el("div", "display:flex;justify-content:space-between;gap:6px;border-top:1px solid #3a3f49;padding-top:9px");
  const collapseBtn = el("button", "padding:5px 9px;border:1px solid #555c69;border-radius:6px;background:#333842;color:#e6eaf0;cursor:pointer;font-size:11px");
  collapseBtn.textContent = "收起为红点";
  collapseBtn.addEventListener("click", () => setExpanded(node, false));
  const deleteBtn = el("button", "padding:5px 9px;border:1px solid #6a3a3a;border-radius:6px;background:#40272a;color:#ffb1a5;cursor:pointer;font-size:11px");
  deleteBtn.textContent = "删除注释";
  deleteBtn.addEventListener("click", () => {
    closeSettings(item);
    app.graph?.remove?.(node);
    markDirty(node);
  });
  foot.append(collapseBtn, deleteBtn);
  panel.append(foot);

  snapCheck.addEventListener("change", () => {
    p.pinNoteSnap = snapCheck.checked;
    if (p.pinNoteSnap) tryAttach(node);
    else p.pinNoteHostId = null;
    updateStatus(item);
    markDirty(node);
  });

  item.root.append(panel);
  item.settings = panel;
  item.snapStatus = status;
  item.detachBtn = detachBtn;
  updateStatus(item);
}

function positionSettings(item) {
  const panel = item.settings;
  if (!panel) return;
  const dot = item.dot.getBoundingClientRect();
  const scale = getZoom();
  const width = 236;
  const gap = 8 * scale;
  const frameHidden = item.frame.style.display === "none";
  const frameRect = frameHidden ? null : item.frame.getBoundingClientRect();
  let left = (frameHidden ? dot.right : frameRect.right) + gap;
  let top = dot.top - 60 * scale;
  if (left + width > window.innerWidth - gap) left = Math.max(gap, (frameHidden ? dot.left : frameRect.left) - width - gap);
  top = Math.max(gap, Math.min(top, window.innerHeight - 260 - gap));
  panel.style.left = `${Math.round(left)}px`;
  panel.style.top = `${Math.round(top)}px`;
}

function commitEdit(item, save) {
  if (!item?.editor) return;
  const node = item.node;
  const value = save ? item.editor.value : noteText(node);
  item.editor.remove();
  item.editor = null;
  if (save) setNoteText(node, value.replace(/\r\n/g, "\n").replace(/\r/g, "\n"));
  item.body.style.display = "";
  renderBody(item);
  markDirty(node);
}

function startEdit(item) {
  if (!item || item.editor) return;
  const node = item.node;
  closeSettings(item);
  const editor = el("textarea", `box-sizing:border-box;width:100%;min-height:110px;flex:1;resize:none;border:0;outline:0;background:transparent;color:#eef0f3;font:${fontSize(node)}px/1.5 'Segoe UI',Arial,sans-serif;white-space:pre-wrap;pointer-events:auto;z-index:3`, "tpn-editor");
  editor.value = noteText(node);
  editor.placeholder = "双击编辑注释内容…";
  editor.addEventListener("pointerdown", (e) => e.stopPropagation());
  editor.addEventListener("dblclick", (e) => e.stopPropagation());
  editor.addEventListener("keydown", (e) => {
    e.stopPropagation();
    if (e.key === "Escape") { e.preventDefault(); commitEdit(item, false); }
    else if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); commitEdit(item, true); }
  });
  editor.addEventListener("blur", () => commitEdit(item, true));
  item.body.style.display = "none";
  item.frameContent.append(editor);
  item.editor = editor;
  editor.focus();
  editor.setSelectionRange(editor.value.length, editor.value.length);
}

function setExpanded(node, expanded) {
  const p = props(node);
  p.pinNoteExpanded = !!expanded;
  if (!p.pinNoteExpanded) {
    const item = itemFor(node);
    if (item) { commitEdit(item, true); closeSettings(item); }
  }
  syncItems(true);
  markDirty(node);
}

function ensureItem(node) {
  let item = items.get(node.id);
  if (item && item.root.isConnected) return item;

  const layer = getLayer();
  const root = el("div", "position:fixed;inset:0;pointer-events:none");
  const frame = el("div", "position:fixed;box-sizing:border-box;display:none;flex-direction:column;width:280px;max-width:calc(100vw - 24px);min-height:104px;max-height:420px;background:rgba(30,33,38,.97);border:1px solid #a8443a;border-radius:10px 10px 10px 2px;box-shadow:0 10px 32px rgba(0,0,0,.55);color:#eef0f3;font:13px/1.4 'Segoe UI',Arial,sans-serif;pointer-events:auto;z-index:2", "tpn-frame");
  frame.addEventListener("pointerdown", (e) => e.stopPropagation());
  frame.addEventListener("contextmenu", (e) => e.stopPropagation());

  const head = el("div", "display:flex;align-items:center;justify-content:space-between;gap:6px;padding:6px 8px 5px 12px;border-bottom:1px solid rgba(255,255,255,.08)");
  const title = el("span", "font-size:12px;font-weight:600;color:#ffaba0;letter-spacing:.3px", "tpn-title");
  title.textContent = "注释";
  const gear = el("button", "width:24px;height:24px;display:grid;place-items:center;border:1px solid transparent;border-radius:6px;background:transparent;color:#c8ced8;cursor:pointer;font-size:15px;line-height:1", "tpn-gear");
  gear.textContent = "⚙";
  gear.title = "设置";
  head.append(title, gear);

  const frameContent = el("div", "display:flex;flex-direction:column;flex:1;min-height:0;overflow:hidden");
  const body = el("div", "flex:1;min-height:72px;overflow:auto;padding:10px 12px;white-space:pre-wrap;word-break:break-word;line-height:1.5;cursor:text;user-select:text", "tpn-body");
  const hint = el("div", "padding:4px 12px 7px;font-size:10px;color:#7f8793;border-top:1px solid rgba(255,255,255,.06)", "tpn-hint");
  hint.textContent = "双击编辑 · ⚙ 设置";
  frameContent.append(body, hint);
  frame.append(head, frameContent);

  const dot = el("div", `position:fixed;box-sizing:border-box;width:${ZZJ_DEFAULT_DOT}px;height:${ZZJ_DEFAULT_DOT}px;border-radius:50%;background:radial-gradient(circle at 34% 28%,#ff9689,#e63b2e 58%,#9e1a12);border:1px solid rgba(255,150,137,.45);box-shadow:0 2px 8px rgba(0,0,0,.5),0 0 0 3px rgba(236,74,58,.32);cursor:grab;pointer-events:auto;z-index:3;--tpn-zoom:1`, "tpn-dot");
  dot.title = "点击展开 / 拖动移动";

  item = { node, root, frame, title, gear, frameContent, body, hint, dot, editor: null, settings: null, snapStatus: null, detachBtn: null, colorId: null };
  items.set(node.id, item);
  applyColor(item);

  dot.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    e.stopPropagation();
    e.preventDefault();
    try { app.canvas?.selectNode?.(node); } catch (_) { /* ignore */ }
    zzjActiveDrag = {
      item,
      startClient: [e.clientX, e.clientY],
      startPos: [node.pos[0], node.pos[1]],
      moved: false,
    };
    dot.style.cursor = "grabbing";
  });
  dot.addEventListener("contextmenu", (e) => {
    e.preventDefault();
    e.stopPropagation();
    setExpanded(node, true);
    openSettings(item);
  });
  gear.addEventListener("click", (e) => {
    e.stopPropagation();
    e.preventDefault();
    setExpanded(node, true);
    openSettings(item);
  });
  frame.addEventListener("dblclick", (e) => {
    if (e.target.closest("button") || e.target.closest("textarea")) return;
    e.stopPropagation();
    e.preventDefault();
    startEdit(item);
  });

  root.append(frame, dot);
  layer.append(root);
  renderBody(item);
  return item;
}

function removeStaleItems() {
  const alive = new Set((app.graph?._nodes ?? []).filter(isPin).map((n) => n.id));
  for (const [id, item] of items) {
    if (!alive.has(id)) {
      item.settings?.remove();
      item.root.remove();
      items.delete(id);
    }
  }
}

function syncItems(force = false) {
  const graphNodes = app.graph?._nodes ?? [];
  const zoom = getZoom();
  getLayer().style.setProperty("--tpn-scale", String(zoom));
  const vueMode = !!globalThis.LiteGraph?.vueNodesMode;

  for (const node of graphNodes) {
    if (!isPin(node)) continue;
    applyHostFollow(node);
    const item = ensureItem(node);
    const p = props(node);
    const colorId = colorOf(node).id;
    if (item.colorId !== colorId) { item.colorId = colorId; applyColor(item); }

    const [sx, sy] = canvasToViewport(node.pos[0], node.pos[1]);
    const base = dotSize(node);
    const half = base / 2;
    item.dot.style.width = `${base}px`;
    item.dot.style.height = `${base}px`;
    item.dot.style.setProperty("--tpn-zoom", String(zoom));
    item.dot.style.left = `${Math.round(sx - half)}px`;
    item.dot.style.top = `${Math.round(sy - half)}px`;
    item.dot.classList.toggle("tpn-snapped", !!p.pinNoteSnap && !!findHost(node));

    const expanded = !!p.pinNoteExpanded;
    item.frame.style.display = expanded ? "flex" : "none";
    if (expanded) {
      item.frame.style.width = `${ZZJ_FRAME_W}px`;
      const h = Math.min(ZZJ_FRAME_MAX_H, item.frame.offsetHeight || 140);
      const anchor = Math.max(2, Math.round(base * 0.27 * zoom));
      item.frame.style.left = `${Math.round(sx - anchor)}px`;
      item.frame.style.top = `${Math.round(sy - h + anchor)}px`;
      if (force) renderBody(item);
      positionSettings(item);
    } else if (item.settings) {
      positionSettings(item);
    }
  }

  if (vueMode) {
    for (const node of graphNodes) {
      if (!isPin(node)) continue;
      for (const dom of document.querySelectorAll(`[data-node-id="${node.id}"]`)) {
        if (dom.style.display !== "none") dom.style.display = "none";
      }
    }
  }
  removeStaleItems();
}

function startSyncLoop() {
  if (zzjSyncStarted) return;
  zzjSyncStarted = true;
  const tick = () => {
    try { syncItems(); } catch (_) { /* ignore */ }
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}

function installPointerHandlers() {
  window.addEventListener("pointermove", (e) => {
    if (!zzjActiveDrag) return;
    const { item, startClient, startPos } = zzjActiveDrag;
    const node = item.node;
    if (!node?.graph || node.flags?.removed) { zzjActiveDrag = null; return; }
    const dx = e.clientX - startClient[0];
    const dy = e.clientY - startClient[1];
    if (!zzjActiveDrag.moved && Math.hypot(dx, dy) < 3) return;
    zzjActiveDrag.moved = true;
    const zoom = getZoom();
    const next = constrain(node, [startPos[0] + dx / zoom, startPos[1] + dy / zoom]);
    node.pos[0] = next[0];
    node.pos[1] = next[1];
    updateStatus(item);
    markDirty(node);
    e.preventDefault();
    e.stopPropagation();
  }, true);

  const finish = (e) => {
    if (!zzjActiveDrag) return;
    const { item, moved } = zzjActiveDrag;
    zzjActiveDrag = null;
    item.dot.style.cursor = "grab";
    if (!moved && e.type === "pointerup" && e.button === 0) {
      setExpanded(item.node, !props(item.node).pinNoteExpanded);
    }
  };
  window.addEventListener("pointerup", finish, true);
  window.addEventListener("pointercancel", finish, true);
  window.addEventListener("blur", finish, true);
}

function installOutsideClick() {
  window.addEventListener("pointerdown", (e) => {
    if (e.target?.closest?.(".tpn-dot, .tpn-frame, .tpn-settings")) return;
    for (const item of [...items.values()]) {
      const node = item.node;
      if (!node?.graph || node.flags?.removed) continue;
      if (props(node).pinNoteExpanded || item.settings) setExpanded(node, false);
    }
  }, true);
}

function hideTextWidget(widget) {
  if (!widget) return;
  widget.type = "hidden";
  widget.hidden = true;
  widget.options ||= {};
  widget.options.hidden = true;
  widget.computeSize = () => [0, 0];
  widget.draw = () => {};
  const el = widget.inputEl || widget.element;
  if (el) el.style.display = "none";
}

function prepare(node) {
  if (!isPin(node)) return;
  props(node);
  const safeSet = (target, key, value) => { try { target[key] = value; } catch (_) { /* ignore */ } };
  safeSet(node, "collapsable", false);
  safeSet(node, "resizable", false);
  safeSet(node, "color", "rgba(0,0,0,0)");
  safeSet(node, "bgcolor", "rgba(0,0,0,0)");
  if (!globalThis.LiteGraph?.vueNodesMode) {
    try { node.setSize?.([dotSize(node), dotSize(node)]); } catch (_) { /* ignore */ }
  }
  hideTextWidget(textWidget(node));
  ensureItem(node);
  syncItems();
  markDirty(node);
}

function patchDrawNode() {
  if (zzjDrawPatched) return;
  const Canvas = globalThis.LGraphCanvas;
  if (!Canvas?.prototype?.drawNode) return;
  const originalDrawNode = Canvas.prototype.drawNode;
  Canvas.prototype.drawNode = function (node) {
    if (isPin(node)) return true;
    return originalDrawNode.apply(this, arguments);
  };
  if (Canvas.prototype.draw) {
    const originalDraw = Canvas.prototype.draw;
    Canvas.prototype.draw = function () {
      const result = originalDraw.apply(this, arguments);
      try { syncItems(); } catch (_) { /* ignore */ }
      return result;
    };
  }
  zzjDrawPatched = true;
}

app.registerExtension({
  name: "zzj.PinNote",
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData.name !== ZZJ_NODE) return;
    patchDrawNode();
    installPointerHandlers();
    installOutsideClick();
    startSyncLoop();
    const LG = globalThis.LiteGraph;
    if (LG) nodeType.title_mode = LG.NO_TITLE;
    nodeType.collapsable = false;
    nodeType.resizable = false;
    const originalNodeCreated = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () {
      originalNodeCreated?.apply(this, arguments);
      prepare(this);
    };
    const originalConfigure = nodeType.prototype.onConfigure;
    nodeType.prototype.onConfigure = function () {
      const result = originalConfigure?.apply(this, arguments);
      prepare(this);
      return result;
    };
  },
  nodeCreated(node) { prepare(node); },
  loadedGraphNode(node) { prepare(node); },
  afterConfigureGraph() {
    for (const node of app.graph?._nodes ?? []) prepare(node);
    requestAnimationFrame(() => {
      for (const node of app.graph?._nodes ?? []) {
        if (isPin(node) && props(node).pinNoteSnap) tryAttach(node);
      }
      syncItems(true);
    });
  },
});
