/*
 * zzj展示任意（Big Display）前端
 * ---------------------------------------------------------------------------
 * 简洁稳健版：保留节点标题与 A/B 两个输入端口，另加一个文本显示区，
 * 把后端返回的 ui.text 放大显示；点击显示区在 A / B / 自动 之间切换。
 * （旧版依赖大字画布/历史记录/发送文本框等复杂逻辑，在新内核下易失效，
 *   已精简为仅做输入重命名 + 文本展示。）
 */

import { app } from "../../scripts/app.js";

const ZZJ_NODE = "ZzjBigDisplay";

function relabel(node) {
  const a = (node.inputs || []).find((i) => i && i.name === "input");
  const b = (node.inputs || []).find((i) => i && i.name === "input_b");
  if (a) { a.label = "A"; if ("localized_name" in a) a.localized_name = "A"; }
  if (b) { b.label = "B"; if ("localized_name" in b) b.localized_name = "B"; }
}

function render(node) {
  const el = node?.__zzjBigEl;
  if (!el) return;
  const msg = node.__zzjBigMsg;
  const chan = node.__zzjBigChan || "auto";
  let txt;
  if (chan === "A") txt = (msg?.text_a || []).join("\n");
  else if (chan === "B") txt = (msg?.text_b || []).join("\n");
  else txt = (msg?.text || []).join("\n");
  el.textContent = txt ? txt : (msg ? "（空）" : "未运行 · 连接 A/B 后运行即可显示");
}

function installDisplay(node) {
  if (!node || typeof node.addDOMWidget !== "function" || node.__zzjBigEl) return;
  const el = document.createElement("div");
  el.title = "点击切换显示：自动 / A / B";
  el.style.cssText =
    "width:100%;box-sizing:border-box;padding:6px 10px;margin:0;" +
    "font:15px/1.5 'Consolas','Courier New',monospace;color:#e8edf7;" +
    "background:#151a20;border:1px solid #2a3550;border-radius:6px;" +
    "white-space:pre-wrap;word-break:break-all;min-height:36px;" +
    "max-height:220px;overflow:auto;cursor:pointer;user-select:text;";
  el.textContent = "未运行 · 连接 A/B 后运行即可显示";
  el.addEventListener("click", () => {
    const cur = node.__zzjBigChan || "auto";
    node.__zzjBigChan = cur === "auto" ? "A" : cur === "A" ? "B" : "auto";
    render(node);
  });
  node.addDOMWidget("zzj_big_display_text", "zzj_big_display_text", el, {
    serializeValue: () => "",
    getMinHeight: () => 36,
    getMaxHeight: () => 240,
    getHeight: () => 36,
  });
  node.__zzjBigEl = el;
}

app.registerExtension({
  name: "zzj.BigDisplay",
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData?.name !== ZZJ_NODE) return;

    const onNodeCreated = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () {
      const r = onNodeCreated?.apply(this, arguments);
      relabel(this);
      installDisplay(this);
      return r;
    };

    const onConfigure = nodeType.prototype.onConfigure;
    nodeType.prototype.onConfigure = function () {
      const r = onConfigure?.apply(this, arguments);
      relabel(this);
      installDisplay(this);
      return r;
    };

    const onExecuted = nodeType.prototype.onExecuted;
    nodeType.prototype.onExecuted = function (message) {
      const r = onExecuted?.apply(this, arguments);
      this.__zzjBigMsg = message;
      render(this);
      this.setDirtyCanvas?.(true, true);
      return r;
    };
  },
  nodeCreated(node) {
    if (node?.comfyClass === ZZJ_NODE) { relabel(node); installDisplay(node); }
  },
  loadedGraphNode(node) {
    if (node?.comfyClass === ZZJ_NODE) { relabel(node); installDisplay(node); }
  },
});
