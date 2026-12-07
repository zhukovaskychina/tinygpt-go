// Values in this inspector come from the server's loaded model, never mock data.
import { createForwardAnimation } from "./forward-animation.js";
function node(tag, className, text) {
  const result = document.createElement(tag);
  if (className) result.className = className;
  if (text != null) result.textContent = text;
  return result;
}

const number = (value) => Number(value).toLocaleString("zh-CN");
const decimal = (value) => Number(value).toFixed(4);

export function initDebugger(getContext) {
  const byId = (id) => document.getElementById("debug-" + id);
  const panel = document.getElementById("debug-panel");
  const toggle = document.getElementById("toggle-debug");
  const main = document.getElementById("main");
  const prompt = byId("prompt");
  const status = byId("status");
  let controller = null;
  let metadata = null;
  let result = null;
  let context = null;
  let stage = "block-0";
  let head = 0;
  let tensor = "output";
  let traceInput = null;
  const animation = createForwardAnimation(byId("animation"), (frame) => {
    stage = frame.stage;
    head = frame.head ?? 0;
    tensor = frame.tensor || "output";
    byId("tokens").classList.toggle("forward-tokenizing", frame.key === "tokens");
    byId("readout-heading").closest("section").classList.toggle("forward-output-active", frame.key === "next");
    renderFlow();
    renderStage();
  }, () => {
    if(panel.hidden || !result || !traceInput || !byId("auto-tokens").checked)return;
    if(result.output_index+1<result.generation.length)void showStep(result.output_index+1);
    else message("已回放全部 " + result.generation.length + " 个输出 token。" + (result.finish_reason==="length"?"生成达到上限，输出已截断。":"已到达停止 token。"));
  });

  function message(text, error = false) {
    status.textContent = text;
    status.classList.toggle("error", error);
  }

  async function request(path, init, signal) {
    const response = await fetch("/v1/debug/" + path, { ...init, signal, cache: "no-store", redirect: "error" });
    const body = await response.json();
    if (!response.ok) throw new Error(body?.error?.message || "调试请求失败（" + response.status + "）");
    return body;
  }

  function close() {
    traceInput = null;
    animation.cancel();
    controller?.abort();
    controller = null;
    panel.hidden = true;
    main.classList.remove("debug-open");
    toggle.setAttribute("aria-expanded", "false");
    toggle.focus();
  }

  async function open() {
    if (!panel.hidden) { close(); return; }
    context = getContext();
    panel.hidden = false;
    main.classList.add("debug-open");
    toggle.setAttribute("aria-expanded", "true");
    prompt.value = context.messages.at(-1)?.content || "你是谁？";
    metadata = null;
    result = null;
    traceInput = null;
    byId("output").hidden = true;
    byId("results").hidden = true;
    byId("metrics").replaceChildren();
    byId("context").textContent = "角色前缀始终与聊天一致；最多检查 256 个输入 token。取消勾选可只分析当前输入。";
    if (!context.model) { message("模型尚未连接，请返回聊天后重新连接。", true); return; }
    controller?.abort();
    const job = new AbortController();
    controller = job;
    message("正在读取模型结构…");
    try {
      const data = await request("model?model=" + encodeURIComponent(context.model), {}, job.signal);
      if (controller !== job) return;
      metadata = data;
      renderMetrics();
      message("模型已加载，点击“运行一次前向”查看真实数值。");
      if (context.busy) message("聊天正在生成，等待完成后点击“运行一次前向”。");
    } catch (error) {
      if (controller === job && !job.signal.aborted) message(error.message || "无法读取模型结构。", true);
    }
  }

  function renderMetrics() {
    const c = metadata.config;
    const entries = [["Transformer 层", c.layers], ["隐藏维度 D", c.dim], ["注意力头 H", c.heads],
      ["每头维度 D/H", metadata.head_dim], ["词表 V", c.vocab_size], ["参数", metadata.parameter_count]];
    byId("metrics").replaceChildren(...entries.map(([label, value]) => {
      const card = node("div", "debug-metric");
      card.append(node("span", "", label), node("strong", "", number(value)));
      return card;
    }));
  }

  async function run() {
    const latest = getContext();
    if (latest.model !== context?.model || latest.conversationId !== context?.conversationId) { close(); return; }
    if (!metadata || !prompt.value.trim()) { message("请输入要检查的文字。", true); return; }
    const history = byId("history").checked ? context.messages.slice(0, -1) : [];
    const messages = [...history, { role: "user", content: prompt.value }];
    traceInput = {model:context.model,messages};
    byId("output").hidden=true;
    await showStep(0);
  }

  async function showStep(index) {
    if(!traceInput || panel.hidden)return;
    animation.cancel();
    controller?.abort();
    const job=new AbortController();
    controller=job;
    const input=traceInput;
    byId("results").hidden = true;
    byId("run").textContent = "重新运行";
    message("正在计算完整输出，并采集第 " + (index+1) + " 个输出 token 的真实前向…");
    try {
      const data = await request("trace", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...input, step:index }) }, job.signal);
      if (controller !== job || traceInput!==input) return;
      result = data;
      stage = "block-0";
      head = 0;
      tensor = "output";
      renderTokens();
      renderFlow();
      renderStage();
      renderReadout();
      renderOutput();
      byId("results").hidden = false;
      animation.load(metadata, result);
      message("正在回放第 " + (result.output_index+1) + " / " + result.generation.length + " 个输出 token：" + result.next_token.label +
        " · 当前前缀 " + result.tokens.length + " token · 前面 " + result.output_index + " 个输出已追加到输入。");
    } catch (error) {
      if (controller === job && !job.signal.aborted) message(error.message || "前向计算失败，请确认服务已启动。", true);
    } finally {
      if (controller === job) byId("run").textContent = "运行一次前向";
    }
  }

  function renderOutput() {
    byId("output").hidden=false;
    byId("output-text").textContent=result.generated_text || "（没有生成正文）";
    byId("output-finish").textContent=result.finish_reason==="stop"?"已到达停止 token":"达到 "+result.sampling_budget+" token 上限，输出已截断";
    byId("output-tokens").replaceChildren(...result.generation.map((token,index)=>{
      const button=node("button","debug-output-token"+(index===result.output_index?" active":"")+(token.stops?" stop":""));
      button.type="button";button.setAttribute("aria-pressed",String(index===result.output_index));
      button.setAttribute("aria-label","查看第 "+(index+1)+" 个输出 token "+token.label);
      button.title="输出位置 "+(index+1)+" · ID "+token.id+(token.stops?" · 停止":"");
      button.append(node("span","",token.label),node("small","",String(index+1)));
      button.addEventListener("click",()=>void showStep(index));
      return button;
    }));
    byId("readout-heading").textContent="03 · 第 "+(result.output_index+1)+" 个输出 token";
  }

  function renderTokens() {
    byId("token-count").textContent = "T = " + result.tokens.length + " / 上下文 " + metadata.config.context;
    byId("tokens").replaceChildren(...result.tokens.map((token, pos) => {
      const chip = node("span", "debug-token" + (pos === result.trace.position ? " current" : ""));
      chip.title = "位置 " + pos + " · token ID " + token.id;
      chip.append(node("span", "", token.label), node("small", "", String(token.id)));
      return chip;
    }));
    byId("prefix").textContent = "[BOS]\n" + result.prefix_text;
  }

  function renderFlow() {
    const c = metadata.config;
    const T = result.tokens.length;
    const entries = [["embedding", "词嵌入 + 位置信息", `[${T}, ${c.dim}]`]];
    for (let i = 0; i < c.layers; i++) entries.push(["block-" + i, "Transformer Block " + (i + 1), `${c.heads} 头 × ${metadata.head_dim} 维 · FFN ${c.dim} → ${4 * c.dim} → ${c.dim}`]);
    entries.push(["final", "最终 LayerNorm", `[${T}, ${c.dim}]`], ["head", "语言模型输出头", `[${c.dim}, ${c.vocab_size}] → logits [${c.vocab_size}]`]);
    byId("flow").replaceChildren(...entries.map(([id, label, shape]) => {
      const button = node("button", "debug-stage" + (stage === id ? " active" : ""));
      button.type = "button";
      button.setAttribute("aria-pressed", String(stage === id));
      button.append(node("strong", "", label), node("span", "", shape));
      if (id.startsWith("block")) button.append(node("small", "", "LayerNorm → Q/K/V → 多头注意力 → 残差 → LayerNorm → FFN → 残差"));
      button.addEventListener("click", () => { animation.pause(); stage = id; renderFlow(); renderStage(); });
      return button;
    }));
  }

  function vector(label, values) {
    const box = node("div", "debug-vector");
    const rms = Math.sqrt(values.reduce((sum, value) => sum + value * value, 0) / values.length);
    box.append(node("h4", "", label), node("p", "debug-caption", `${values.length} 维 · min ${decimal(Math.min(...values))} · max ${decimal(Math.max(...values))} · RMS ${decimal(rms)}`));
    const grid = node("div", "debug-vector-grid");
    const extent = Math.max(...values.map(Math.abs), 1e-12);
    grid.replaceChildren(...values.map((value, index) => {
      const cell = node("span", "debug-vector-cell", value.toFixed(2));
      cell.style.backgroundColor = value >= 0 ? `rgba(36, 114, 175, ${.04 + .28 * value / extent})` : `rgba(198, 105, 54, ${.04 + .28 * Math.abs(value) / extent})`;
      cell.title = `维度 ${index} = ${value.toPrecision(10)}`;
      return cell;
    }));
    box.append(grid);
    return box;
  }

  function renderStage() {
    const c = metadata.config;
    const target = byId("stage-body");
    target.replaceChildren();
    if (stage === "embedding") {
      byId("stage-heading").textContent = "词嵌入与位置信息";
      byId("stage-description").textContent = metadata.position_encoding === "ALiBi" ?
        `token ID 查表得到 ${c.dim} 维向量。此模型用 ALiBi 在注意力分数中加入距离偏置，不叠加位置嵌入。` :
        `token ID 查表得到 ${c.dim} 维向量，再加上当前位置的 ${c.dim} 维可学习位置嵌入。`;
      target.append(vector("最后一个 token 的嵌入输出", result.trace.embedding));
      return;
    }
    if (stage === "final") {
      byId("stage-heading").textContent = "最终 LayerNorm";
      byId("stage-description").textContent = `最后一层输出经过归一化，维度仍为 ${c.dim}；接着送入语言模型输出头。`;
      target.append(vector("输入：最后一层输出", result.trace.blocks.at(-1).output), vector("输出：归一化后的隐藏状态", result.trace.final_norm));
      return;
    }
    if (stage === "head") {
      byId("stage-heading").textContent = "语言模型输出头（LM Head）";
      byId("stage-description").textContent = `隐藏向量 [1, ${c.dim}] × 权重 [${c.dim}, ${c.vocab_size}] = logits [1, ${c.vocab_size}]。注意力头处理信息，输出头把信息映射到词表；这里没有目标检测头。`;
      target.append(vector("输入：最终隐藏向量", result.trace.final_norm), vector("输出：完整词表 logits", result.logits));
      return;
    }
    const index = Number(stage.slice(6));
    const block = result.trace.blocks[index];
    byId("stage-heading").textContent = "Transformer Block " + (index + 1);
    byId("stage-description").textContent = `每个 token 以 ${c.dim} 维进入并以 ${c.dim} 维输出。${c.heads} 个头并行处理各 ${metadata.head_dim} 维，拼接回 ${c.dim} 维。下面只显示最后输入位置的数值。`;
    const residual = node("div", "debug-equations");
    residual.append(node("p", "", "U = X + Attention(LayerNorm(X))"), node("p", "", "Y = U + FFN(LayerNorm(U))"));
    target.append(residual);
    const headBar = node("div", "debug-heads");
    headBar.setAttribute("aria-label", "选择注意力头");
    for (let h = 0; h < c.heads; h++) {
      const button = node("button", "debug-head" + (head === h ? " active" : ""), "Head " + (h + 1));
      button.type = "button";
      button.setAttribute("aria-pressed", String(head === h));
      button.addEventListener("click", () => { animation.pause(); head = h; renderStage(); });
      headBar.append(button);
    }
    target.append(node("h4", "debug-subheading", "多头注意力"), headBar,
      node("p", "debug-caption", `Head ${head + 1} 使用通道 ${head * metadata.head_dim}–${(head + 1) * metadata.head_dim - 1}；softmax(QKᵀ / √${metadata.head_dim}${c.alibi ? " + ALiBi 偏置" : ""}) × V。因果掩码只允许看当前与过去位置。`));
    const heatmap = node("div", "debug-attention");
    block.attention[head].forEach((weight, pos) => {
      const cell = node("span", "debug-attention-cell");
      cell.style.backgroundColor = `rgba(36, 114, 175, ${.04 + .78 * weight})`;
      cell.title = `位置 ${pos} · ${result.tokens[pos].label} · 权重 ${weight.toPrecision(8)}`;
      cell.append(node("span", "", result.tokens[pos].label), node("small", "", (weight * 100).toFixed(1) + "%"));
      heatmap.append(cell);
    });
    target.append(heatmap, node("p", "debug-caption", "颜色越深权重越大，悬停查看位置和精确值。注意力权重不等于因果解释或推理过程。"));
    const headVectors = node("details", "debug-head-vectors");
    headVectors.append(node("summary", "", "查看这个头的 Q / K / V 与拼接前输出"));
    for (const [key, label] of [["q", "Q：当前查询"], ["k", "K：当前位置的键"], ["v", "V：当前位置的值"], ["combined", "此头的加权输出"]]) {
      headVectors.append(vector(label, block[key].slice(head * metadata.head_dim, (head + 1) * metadata.head_dim)));
    }
    headVectors.append(node("p", "debug-caption", "注意力计算使用所有过去位置缓存的 K/V；这里的 K/V 向量仅展示当前位置。"));
    target.append(headVectors);
    const label = node("label", "debug-tensor-select", "查看张量 ");
    const select = node("select");
    select.setAttribute("aria-label", "选择层内张量");
    const tensors = [["input", "输入 X"], ["normalized", "注意力前 LayerNorm"], ["q", "Q 投影"], ["k", "K 投影"], ["v", "V 投影"], ["combined", "各头拼接"], ["attention_projected", "注意力输出投影"], ["after_attention", "第一次残差 U"], ["ffn_norm", "FFN 前 LayerNorm"], ["ffn_pre_activation", `FFN 升维 ${c.dim} → ${4 * c.dim}`], ["ffn_activated", metadata.activation + " 激活"], ["ffn_projected", `FFN 降维 ${4 * c.dim} → ${c.dim}`], ["output", "第二次残差 / 输出 Y"]];
    for (const [key, text] of tensors) select.append(new Option(text, key));
    select.value = tensor;
    const values = node("div");
    const update = () => { tensor = select.value; values.replaceChildren(vector(select.selectedOptions[0].textContent, block[tensor])); };
    select.addEventListener("change", () => { animation.pause(); update(); });
    label.append(select);
    target.append(label, values);
    update();
  }

  function renderReadout() {
    const next = result.next_token;
    byId("next").textContent = "实际选择：" + next.label + (next.stops ? "（结束回答）" : "");
    byId("candidates").replaceChildren(...result.candidates.map((candidate) => {
      const row = node("tr", candidate.id === next.id ? "selected" : "");
      for (const text of [candidate.label, String(candidate.id), decimal(candidate.logit), (candidate.probability * 100).toFixed(3) + "%"]) row.append(node("td", "", text));
      return row;
    }));
  }

  toggle.addEventListener("click", () => void open());
  window.addEventListener("tinygpt:context-changed", () => { if (!panel.hidden) close(); });
  document.getElementById("close-debug").addEventListener("click", close);
  byId("form").addEventListener("submit", (event) => { event.preventDefault(); void run(); });
  document.addEventListener("keydown", (event) => { if (event.key === "Escape" && !panel.hidden) close(); });
  window.addEventListener("pagehide", () => { controller?.abort(); animation.cancel(); });
}
