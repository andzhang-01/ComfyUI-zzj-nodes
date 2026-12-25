/*
 * zzj文字标签 前端
 * ---------------------------------------------------------------------------
 * 画布文字标签：透明节点，直接在画布上绘制文字。双击编辑，右键设置字体属性，
 * 拖拽右下角调整字号。参考 Time-image 交互思路，按 zzj 规范独立重写。
 */

import { app } from "../../scripts/app.js";

const ZZJ_NODE = "ZzjTextLabel";
const ZZJ_DEFAULT_SIZE = 24;
const ZZJ_DEFAULT_COLOR = "#3CB371";
const ZZJ_MIN_FONT = 12;
const ZZJ_MAX_FONT = 512;
const ZZJ_LINE_HEIGHT = 1.08;
const ZZJ_PAD_X = 4;
const ZZJ_PAD_Y = 3;
const ZZJ_FONT = "Arial, sans-serif";

let zzjDrawPatched = false;
let zzjDragState = null;

function zzjTextWidget(node) {
  return node.widgets?.find((w) => w.name === "text");
}

function zzjLines(node) {
  return String(zzjTextWidget(node)?.value ?? "双击编辑文字").replace(/\\n/g, "\n").split("\n");
}

function zzjMarkDirty(node) {
  node.setDirtyCanvas?.(true, true);
  app.graph?.setDirtyCanvas?.(true, true);
}

function zzjFontSize(node) {
  const n = Number(node?.properties?.fontSize);
  if (!Number.isFinite(n) || n <= 0) return ZZJ_DEFAULT_SIZE;
  return Math.max(ZZJ_MIN_FONT, Math.min(ZZJ_MAX_FONT, Math.round(n)));
}

function zzjPadX(fontSize) {
  return Math.max(ZZJ_PAD_X, Math.round(fontSize * 0.06));
}

function zzjPadY(fontSize) {
  return Math.max(ZZJ_PAD_Y, Math.round(fontSize * 0.05));
}

function zzjHideWidget(widget) {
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

function zzjSizeFor(node) {
  const fontSize = zzjFontSize(node);
  const canvas = document.createElement("canvas");
  const ctx = canvas.getContext("2d");
  ctx.font = `${fontSize}px ${ZZJ_FONT}`;
  const padX = zzjPadX(fontSize);
  const padY = zzjPadY(fontSize);
  let widest = 40;
  for (const line of zzjLines(node)) widest = Math.max(widest, ctx.measureText(line || " ").width);
  const width = Math.ceil(widest + padX * 2);
  const height = Math.ceil(zzjLines(node).length * fontSize * ZZJ_LINE_HEIGHT + padY * 2);
  return [Math.min(8192, Math.max(48, width)), Math.min(8192, Math.max(24, height))];
}

function zzjFit(node) {
  if (!node) return;
  try { node.setSize?.(zzjSizeFor(node)); } catch (_) { /* ignore */ }
  zzjMarkDirty(node);
}

function zzjDrawLabel(node, ctx) {
  const lines = zzjLines(node);
  const fontSize = zzjFontSize(node);
  const padX = zzjPadX(fontSize);
  const width = Number(node.size?.[0]) || 80;
  const height = Number(node.size?.[1]) || 40;
  const radius = Math.min(14, height / 2);

  ctx.save();
  if (node.is_selected) {
    ctx.beginPath();
    ctx.roundRect(0, 0, width, height, radius);
    ctx.lineWidth = 1.5;
    ctx.strokeStyle = "rgba(245,245,245,.88)";
    ctx.stroke();
  }
  ctx.font = `${fontSize}px ${ZZJ_FONT}`;
  ctx.textAlign = "left";
  ctx.textBaseline = "middle";
  ctx.fillStyle = node.properties?.fontColor || ZZJ_DEFAULT_COLOR;
  const lineH = fontSize * ZZJ_LINE_HEIGHT;
  const startY = (height - lines.length * lineH) / 2 + lineH / 2;
  lines.forEach((line, index) => ctx.fillText(line || " ", padX, startY + index * lineH));

  const active = node.is_selected || zzjDragState?.node === node;
  ctx.strokeStyle = active ? "rgba(245,245,245,.95)" : "rgba(245,245,245,.45)";
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(width - 16, height - 3); ctx.lineTo(width - 3, height - 16);
  ctx.moveTo(width - 10, height - 3); ctx.lineTo(width - 3, height - 10);
  ctx.moveTo(width - 4, height - 3); ctx.lineTo(width - 3, height - 4);
  ctx.stroke();
  ctx.restore();
}

function zzjEdit(node, withProperties) {
  const overlay = document.createElement("div");
  overlay.style.cssText = "position:fixed;inset:0;z-index:100000;display:grid;place-items:center;background:rgba(0,0,0,.55);font:14px sans-serif";
  const panel = document.createElement("div");
  panel.style.cssText = "box-sizing:border-box;width:min(460px,calc(100vw - 32px));padding:18px;border:1px solid #555;border-radius:10px;background:#292929;color:#eee;box-shadow:0 12px 42px #0008";

  const heading = document.createElement("div");
  heading.textContent = withProperties ? "文字属性" : "编辑文字";
  heading.style.cssText = "margin-bottom:12px;font-size:17px;font-weight:600";
  panel.append(heading);

  const textArea = document.createElement("textarea");
  textArea.value = zzjLines(node).join("\n");
  textArea.rows = 3;
  textArea.placeholder = "输入标签文字";
  textArea.style.cssText = "box-sizing:border-box;width:100%;resize:vertical;padding:9px;border:1px solid #555;border-radius:6px;background:#1d1d1d;color:#fff;font:14px sans-serif";
  panel.append(textArea);

  let sizeInput;
  let colorInput;
  if (withProperties) {
    const controls = document.createElement("div");
    controls.style.cssText = "display:flex;align-items:center;gap:16px;margin-top:14px";
    const sizeLabel = document.createElement("label");
    sizeLabel.textContent = "字号";
    sizeLabel.style.cssText = "display:flex;align-items:center;gap:8px;flex:1";
    sizeInput = document.createElement("input");
    sizeInput.type = "range";
    sizeInput.min = String(ZZJ_MIN_FONT);
    sizeInput.max = String(ZZJ_MAX_FONT);
    sizeInput.value = String(zzjFontSize(node));
    const sizeValue = document.createElement("span");
    sizeValue.textContent = sizeInput.value;
    sizeValue.style.cssText = "min-width:38px;text-align:right;color:#cfc";
    sizeInput.addEventListener("input", () => { sizeValue.textContent = sizeInput.value; });
    sizeLabel.append(sizeInput, sizeValue);

    const colorLabel = document.createElement("label");
    colorLabel.textContent = "文字颜色";
    colorLabel.style.cssText = "display:flex;align-items:center;gap:7px";
    colorInput = document.createElement("input");
    colorInput.type = "color";
    colorInput.value = /^#[0-9a-f]{6}$/i.test(node.properties?.fontColor || "") ? node.properties.fontColor : ZZJ_DEFAULT_COLOR;
    colorLabel.append(colorInput);

    controls.append(sizeLabel, colorLabel);
    panel.append(controls);
  }

  const actions = document.createElement("div");
  actions.style.cssText = "display:flex;justify-content:flex-end;gap:8px;margin-top:18px";
  const close = () => overlay.remove();
  const button = (label, primary, cb) => {
    const b = document.createElement("button");
    b.textContent = label;
    b.style.cssText = `padding:7px 14px;border:1px solid ${primary ? "#1689e8" : "#555"};border-radius:6px;color:#fff;background:${primary ? "#1689e8" : "#3a3a3a"};cursor:pointer`;
    b.addEventListener("click", cb);
    return b;
  };
  actions.append(
    button("取消", false, close),
    button("保存", true, () => {
      const w = zzjTextWidget(node);
      if (w) w.value = textArea.value || " ";
      node.properties ||= {};
      if (withProperties && sizeInput) node.properties.fontSize = Math.max(ZZJ_MIN_FONT, Math.min(ZZJ_MAX_FONT, Math.round(Number(sizeInput.value) || ZZJ_DEFAULT_SIZE)));
      if (withProperties && colorInput) node.properties.fontColor = colorInput.value;
      zzjFit(node);
      close();
    }),
  );
  panel.append(actions);
  overlay.append(panel);
  overlay.addEventListener("mousedown", (event) => { if (event.target === overlay) close(); });
  overlay.addEventListener("keydown", (event) => { if (event.key === "Escape") close(); });
  document.body.append(overlay);
  textArea.focus();
  textArea.setSelectionRange(textArea.value.length, textArea.value.length);
}

function zzjPrepare(node) {
  if (!node || (node.comfyClass !== ZZJ_NODE && node.type !== ZZJ_NODE)) return;
  node.properties ||= {};
  if (!Number.isFinite(Number(node.properties.fontSize)) || Number(node.properties.fontSize) <= 0) node.properties.fontSize = ZZJ_DEFAULT_SIZE;
  node.properties.fontColor ||= ZZJ_DEFAULT_COLOR;
  node.color = "rgba(0,0,0,0)";
  node.bgcolor = "rgba(0,0,0,0)";
  const LG = globalThis.LiteGraph;
  if (LG) node.shape = LG.ROUND_SHAPE;
  node.resizable = true;
  zzjHideWidget(zzjTextWidget(node));
  zzjFit(node);
  zzjMarkDirty(node);
}

function zzjPatchDrawNode() {
  if (zzjDrawPatched) return;
  const Canvas = globalThis.LGraphCanvas;
  if (!Canvas?.prototype?.drawNode) return;
  const original = Canvas.prototype.drawNode;
  Canvas.prototype.drawNode = function (node, ctx) {
    if (node?.comfyClass === ZZJ_NODE || node?.type === ZZJ_NODE) {
      if (globalThis.LiteGraph?.vueNodesMode) original.apply(this, arguments);
      zzjDrawLabel(node, ctx);
      return true;
    }
    return original.apply(this, arguments);
  };
  zzjDrawPatched = true;
}

function zzjCanvasPoint(event) {
  const canvas = app.canvas;
  const el = canvas?.canvas;
  if (!el || typeof el.getBoundingClientRect !== "function") return null;
  const rect = el.getBoundingClientRect();
  if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) return null;
  if (typeof canvas.convertEventToCanvasOffset !== "function") return null;
  const p = canvas.convertEventToCanvasOffset(event);
  return p && Number.isFinite(p[0]) && Number.isFinite(p[1]) ? p : null;
}

function zzjFindHandle(point) {
  const nodes = app.graph?._nodes ?? [];
  for (let i = nodes.length - 1; i >= 0; i -= 1) {
    const node = nodes[i];
    if (!node || (node.comfyClass !== ZZJ_NODE && node.type !== ZZJ_NODE)) continue;
    if (node.flags?.removed) continue;
    const w = Number(node.size?.[0]) || 0;
    const h = Number(node.size?.[1]) || 0;
    if (w < 40 || h < 32) continue;
    const lx = point[0] - (node.pos?.[0] || 0);
    const ly = point[1] - (node.pos?.[1] || 0);
    if (lx >= w - 30 && lx <= w + 6 && ly >= h - 30 && ly <= h + 6) return node;
  }
  return null;
}

if (typeof window !== "undefined") {
  window.addEventListener("pointerdown", (event) => {
    if (event.button !== 0 || zzjDragState) return;
    const point = zzjCanvasPoint(event);
    if (!point) return;
    const node = zzjFindHandle(point);
    if (!node) return;
    zzjDragState = {
      node,
      startClientX: event.clientX,
      startClientY: event.clientY,
      startFontSize: zzjFontSize(node),
      zoom: Math.max(0.1, Number(app.canvas?.zoom) || 1),
    };
    app.canvas?.selectNode?.(node);
    event.preventDefault();
    event.stopPropagation();
  }, true);

  window.addEventListener("pointermove", (event) => {
    if (!zzjDragState) return;
    const { node, startClientX, startClientY, startFontSize, zoom } = zzjDragState;
    if (!node?.graph || node.flags?.removed) { zzjDragState = null; return; }
    const dx = (event.clientX - startClientX) / zoom;
    const dy = (event.clientY - startClientY) / zoom;
    const next = Math.max(ZZJ_MIN_FONT, Math.min(ZZJ_MAX_FONT, Math.round(startFontSize + (dx + dy) * 0.3)));
    if (next !== zzjFontSize(node)) {
      node.properties ||= {};
      node.properties.fontSize = next;
      zzjFit(node);
    }
    event.preventDefault();
    event.stopPropagation();
  }, true);

  const finish = () => {
    if (!zzjDragState) return;
    const node = zzjDragState.node;
    zzjDragState = null;
    zzjMarkDirty(node);
  };
  window.addEventListener("pointerup", finish, true);
  window.addEventListener("pointercancel", finish, true);
  window.addEventListener("blur", finish, true);
}

app.registerExtension({
  name: "zzj.TextLabel",
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData.name !== ZZJ_NODE) return;
    zzjPatchDrawNode();
    const LG = globalThis.LiteGraph;
    if (LG) nodeType.title_mode = LG.NO_TITLE;
    nodeType.collapsable = false;
    nodeType["@fontSize"] = { type: "number", min: ZZJ_MIN_FONT, max: ZZJ_MAX_FONT };
    nodeType["@fontColor"] = { type: "string" };

    const originalNodeCreated = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () {
      originalNodeCreated?.apply(this, arguments);
      zzjPrepare(this);
      this.onDblClick = () => zzjEdit(this, false);
    };

    const originalConfigure = nodeType.prototype.onConfigure;
    nodeType.prototype.onConfigure = function () {
      const result = originalConfigure?.apply(this, arguments);
      zzjPrepare(this);
      return result;
    };

    const originalPropertyChanged = nodeType.prototype.onPropertyChanged;
    nodeType.prototype.onPropertyChanged = function (name, value) {
      const result = originalPropertyChanged?.apply(this, arguments);
      if (name === "fontSize") {
        this.properties ||= {};
        this.properties.fontSize = Math.max(ZZJ_MIN_FONT, Math.min(ZZJ_MAX_FONT, Math.round(Number(value) || ZZJ_DEFAULT_SIZE)));
        zzjFit(this);
      } else if (name === "fontColor") {
        zzjMarkDirty(this);
      }
      return result;
    };

    const originalMenuOptions = nodeType.prototype.getExtraMenuOptions;
    nodeType.prototype.getExtraMenuOptions = function (_canvas, options) {
      originalMenuOptions?.apply(this, arguments);
      options.push({ content: "文字属性…", callback: () => zzjEdit(this, true) });
    };
  },
  nodeCreated(node) { zzjPrepare(node); },
  loadedGraphNode(node) { zzjPrepare(node); },
  afterConfigureGraph() {
    for (const node of app.graph?._nodes ?? []) zzjPrepare(node);
  },
  getNodeMenuItems(node) {
    if (node?.comfyClass !== ZZJ_NODE && node?.type !== ZZJ_NODE) return [];
    return [{ content: "文字属性…", callback: () => zzjEdit(node, true) }];
  },
});
