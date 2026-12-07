// Animation replays one real trace. It never simulates model activations.
import { createNeuralNetwork } from "./neural-network.js";
export function makeForwardSteps(meta, result) {
  const c = meta.config, T = result.tokens.length, D = c.dim, W = meta.head_dim;
  const steps = [];
  function add(key, title, description, stage, values, tensor, extras = {}) {
    steps.push({ key, nodeKey:key, title, description, stage, values, tensor, ...extras });
  }
  add("input", "模型收到完整输入", `角色前缀、所选历史与当前问题一起进入模型。本次共 ${T} 个 token。`, "embedding");
  add("tokens", "文字转换成 token ID", `BOS 与字符/字节 token 构成长度 ${T} 的序列；当前观察最后一个输入位置。`, "embedding", result.tokens.map(t=>t.id));
  add("embedding", "词嵌入与位置信息", `查找词向量${c.alibi ? "；ALiBi 位置偏置稍后加入注意力分数" : "并叠加位置向量"}，得到 ${D} 维表示。`, "embedding", result.trace.embedding);
  result.trace.blocks.forEach((b, i) => {
    const prefix = "b" + i + "-", stage = "block-" + i, layer = "第 " + (i + 1) + " 层 · ";
    add(prefix+"ln1", layer+"注意力前归一化", `X [1, ${D}] → LayerNorm → [1, ${D}]。残差分支保留原始 X。`, stage, b.normalized, "normalized");
    add(prefix+"qkv", layer+"生成 Q、K、V", `同一隐藏向量分别投影为 Q/K/V，再按 ${c.heads} 个头各 ${W} 维拆分。下方预览 Q。`, stage, b.q, "q");
    for (let h=0; h<c.heads; h++) add(prefix+"head"+h, layer+"注意力 Head "+(h+1),
      `展示并行计算中的第 ${h+1} 个头：Q [1, ${W}] 与过去 ${T} 个 K 匹配，经 softmax 得到权重，再加权所有 V。头之间并行，此处依次聚焦。`, stage, b.attention[h], "combined", {nodeKey:prefix+"heads",head:h,duration:650});
    add(prefix+"concat", layer+"拼接注意力头", `${c.heads} × ${W} 维拼成 ${D} 维；随后通过输出投影 Wₒ。`, stage, b.combined, "combined");
    add(prefix+"project", layer+"注意力输出投影", `[1, ${D}] × Wₒ [${D}, ${D}] → [1, ${D}]。`, stage, b.attention_projected, "attention_projected", {nodeKey:prefix+"concat"});
    add(prefix+"add1", layer+"第一次残差相加", "U = X + Attention(LayerNorm(X))。输入与注意力结果逐维相加。", stage, b.after_attention, "after_attention");
    add(prefix+"ln2", layer+"FFN 前归一化", `U [1, ${D}] → LayerNorm → [1, ${D}]，保留 U 供第二次残差使用。`, stage, b.ffn_norm, "ffn_norm");
    add(prefix+"up", layer+"FFN 升维", `线性投影 [1, ${D}] × [${D}, ${4*D}] → [1, ${4*D}]。`, stage, b.ffn_pre_activation, "ffn_pre_activation");
    add(prefix+"activation", layer+meta.activation+" 激活", `${meta.activation} 对 ${4*D} 个通道逐元素变换，形状保持 [1, ${4*D}]。`, stage, b.ffn_activated, "ffn_activated");
    add(prefix+"down", layer+"FFN 降维", `线性投影 [1, ${4*D}] × [${4*D}, ${D}] → [1, ${D}]。`, stage, b.ffn_projected, "ffn_projected");
    add(prefix+"add2", layer+"第二次残差相加", `Y = U + FFN(LayerNorm(U))。维度回到 ${D}，送入下一层。`, stage, b.output, "output");
  });
  add("final", "最终 LayerNorm", `最后一层输出归一化，得到语言模型输出头的 ${D} 维输入。`, "final", result.trace.final_norm);
  add("head", "语言模型输出头", `[1, ${D}] × [${D}, ${c.vocab_size}] → ${c.vocab_size} 个 logits，每项对应一个词表 token。`, "head", result.logits);
  add("softmax", "词表分数变为概率", `展示完整词表、温度 1 的原始 softmax；聊天还会应用 BOS、UTF-8 与停止约束。`, "head", result.probabilities);
  add("next", "选出下一个 token："+result.next_token.label, result.next_token.stops ?
    "真实贪心解码器选择了停止 token，本轮回答结束。" : "真实贪心解码器选择此 token；完整生成时再把它送回模型，重复这一流程。", "head");
  return steps;
}

export function createTimeline({onFrame, onState=()=>{}, onComplete=()=>{}, schedule=setTimeout, cancel=clearTimeout}) {
  let steps=[], index=-1, playing=false, speed=1, timer=null, version=0;
  const state = () => ({index, total:steps.length, playing, speed});
  function clear() { version++; if (timer != null) cancel(timer); timer=null; }
  function notify() { onState(state()); }
  function emit() { if (index>=0 && steps[index]) onFrame(steps[index],state()); }
  function plan() {
    if (!playing || !steps.length) { playing=false; notify(); return; }
    const generation=version;
    timer=schedule(()=>{
      if (generation!==version || !playing) return;
      timer=null;
      if(index>=steps.length-1){playing=false;notify();onComplete();return;}
      index++; emit(); plan();
    },(steps[index]?.duration || 900)/speed);
    notify();
  }
  function pause() { clear(); playing=false; notify(); }
  function play() {
    if (!steps.length || playing) return;
    clear(); playing=true;
    if (index>=steps.length-1) index=-1;
    if (index<0) { index=0; emit(); }
    plan();
  }
  return {
    load(next) { pause(); steps=next; index=-1; notify(); },
    play, pause,
    step() { pause(); if (index<steps.length-1) { index++; emit(); } notify(); },
    seek(position) { pause(); if (steps.length) { index=Math.max(0,Math.min(steps.length-1,position)); emit(); } notify(); },
    replay() { pause(); index=-1; play(); },
    setSpeed(value) { if (!Number.isFinite(value) || value<=0) return; clear(); speed=value; plan(); },
    destroy() { pause(); steps=[]; index=-1; notify(); },
  };
}

function el(tag, cls, text) {
  const value=document.createElement(tag);
  if (cls) value.className=cls;
  if (text!=null) value.textContent=text;
  return value;
}

export function createForwardAnimation(host, onFrame, onComplete=()=>{}) {
  let steps=[], playing=false;
  let network=null;
  const reduced=matchMedia("(prefers-reduced-motion: reduce)");
  const header=el("div","forward-title-row");
  header.append(el("h3","","前向传播 · 动画回放"),el("span","forward-trace-badge","真实计算快照"));
  const note=el("p","debug-caption","先完成真实计算，再按阶段回放最后一个输入位置；注意力头并行计算，动画依次聚焦。完整张量可在下方检查器查看。");
  const controls=el("div","forward-controls");
  const play=el("button","forward-play","播放"), next=el("button","small-button","下一步"), replay=el("button","small-button","重播");
  for (const button of [play,next,replay]) button.type="button";
  const speedLabel=el("label","forward-speed","速度 ");
  const speed=el("select"); speed.setAttribute("aria-label","动画速度");
  for (const value of [.5,1,2,4]) speed.append(new Option(value+"×",String(value)));
  speed.value="1"; speedLabel.append(speed);
  const progress=el("input","forward-progress"); progress.type="range"; progress.min="0"; progress.value="0"; progress.setAttribute("aria-label","动画阶段");
  const counter=el("span","forward-counter","等待前向结果");
  const followLabel=el("label","forward-follow");
  const follow=el("input"); follow.type="checkbox"; follow.checked=true;
  followLabel.append(follow,document.createTextNode("跟随动画"));
  const currentLabel=el("span","forward-current-label");
  controls.append(play,next,replay,speedLabel,progress,counter,followLabel,currentLabel);
  const graph=el("div","forward-graph"); graph.setAttribute("aria-label","Transformer 动画流程图");
  const readout=el("div","forward-readout");
  const title=el("h4",""), description=el("p","debug-caption"), valuesLabel=el("p","forward-values-label"), bars=el("div","forward-bars");
  readout.append(title,description,valuesLabel,bars);
  host.append(header,note,controls,graph,readout);

  const player=createTimeline({
    onComplete,
    onState(state) {
      playing=state.playing;
      play.textContent=playing ? "暂停" : state.index>=state.total-1 && state.total ? "再次播放" : "播放";
      play.disabled=!state.total;
      next.disabled=!state.total || state.index>=state.total-1;
      progress.max=String(Math.max(0,state.total-1)); progress.value=String(Math.max(0,state.index));
      counter.textContent=state.total ? `${Math.max(0,state.index+1)} / ${state.total}` : "等待前向结果";
      host.classList.toggle("forward-playing",playing);
    },
    onFrame(frame,state) {
      const done=new Set(steps.slice(0,state.index).map(s=>s.nodeKey));
      network?.update(frame,done);
      title.textContent=frame.title; description.textContent=frame.description;
      currentLabel.textContent=frame.title;
      bars.replaceChildren(); valuesLabel.textContent="";
      if (frame.values?.length) {
        const values=frame.values.slice(0,48), scale=Math.max(...values.map(Math.abs),1e-12);
        valuesLabel.textContent=`本阶段真实数值预览 · 前 ${values.length} / ${frame.values.length} 项 · 悬停看精确值`;
        for (const [i,value] of values.entries()) {
          const bar=el("span",value<0 ? "negative" : "");
          bar.style.height=(Math.abs(value)/scale*40+2)+"px";
          bar.title=`索引 ${i} = ${value.toPrecision(8)}`;
          bars.append(bar);
        }
      }
      onFrame(frame,state);
      const active=network?.focusTarget(frame.nodeKey), container=host.closest(".debug-panel");
      if (follow.checked && active && container) {
        const bounds=active.getBoundingClientRect(), viewport=container.getBoundingClientRect();
        if (bounds.top<viewport.top+105 || bounds.bottom>viewport.bottom-12) {
          active.scrollIntoView({block:"center",behavior:reduced.matches ? "instant" : "smooth"});
        }
      }
    },
  });

  function build(meta,result) {
    const view=network?.getViewState();
    network=createNeuralNetwork(graph,meta,result,key=>{
      let index=steps.findIndex(s=>s.key===key);
      if(index<0)index=steps.findIndex(s=>s.nodeKey===key);
      if(index>=0)player.seek(index);
    },view);
  }
  play.addEventListener("click",()=>playing ? player.pause() : player.play());
  next.addEventListener("click",()=>player.step());
  replay.addEventListener("click",()=>player.replay());
  speed.addEventListener("change",()=>player.setSpeed(Number(speed.value)));
  progress.addEventListener("input",()=>player.seek(Number(progress.value)));
  reduced.addEventListener("change",()=>{ if (reduced.matches) player.pause(); });
  return {
    load(meta,result) {
      host.hidden=false;
      player.destroy(); steps=makeForwardSteps(meta,result); build(meta,result); player.load(steps);
      if (reduced.matches) { player.step(); valuesLabel.textContent="已启用减少动态效果，可用“下一步”逐阶段查看。"; }
      else player.play();
    },
    pause:()=>player.pause(),
    cancel() { player.destroy(); host.hidden=true; },
  };
}
