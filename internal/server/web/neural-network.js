const NS="http://www.w3.org/2000/svg";

export function tokenGroups(tokens,start=0,count=7) {
  const last=tokens.length-1;
  const shown=new Set(Array.from({length:Math.min(count,tokens.length)},(_,i)=>Math.min(last,start+i)));
  shown.add(last);
  const hidden=tokens.map((_,i)=>i).filter(i=>!shown.has(i));
  const groups=[...shown].sort((a,b)=>a-b).map(i=>({label:tokens[i].label,positions:[i],current:i===last}));
  if (hidden.length) groups.unshift({label:"其余 "+hidden.length,positions:hidden,current:false});
  return groups;
}

export function groupAttention(weights,groups) {
  return groups.map(group=>group.positions.reduce((sum,i)=>sum+weights[i],0));
}

function svg(tag,attrs={},text) {
  const node=document.createElementNS(NS,tag);
  for (const [key,value] of Object.entries(attrs)) node.setAttribute(key,String(value));
  if (text!=null) node.textContent=text;
  return node;
}
function html(tag,cls,text) { const n=document.createElement(tag); if(cls)n.className=cls; if(text!=null)n.textContent=text; return n; }
let serial=0;

export function createNeuralNetwork(host,meta,result,onSeek,view={}) {
  const c=meta.config, D=c.dim, T=result.tokens.length;
  const controls=html("div","neural-controls");
  const windowLabel=html("label","","Token 窗口 ");
  const windowRange=html("input"); windowRange.type="range"; windowRange.min="0"; windowRange.max=String(Math.max(0,T-8)); windowRange.value=String(view.windowStart??windowRange.max); windowRange.setAttribute("aria-label","输入 token 窗口");
  windowLabel.append(windowRange);
  const zoomLabel=html("label","","缩放 "), zoom=html("input"); zoom.type="range";zoom.min="25";zoom.max="150";zoom.value=String(view.zoom??100);zoom.setAttribute("aria-label","网络图缩放");
  const zoomValue=html("span","","100%"); zoomLabel.append(zoom,zoomValue);
  const fit=html("button","small-button","适应宽度");fit.type="button";
  controls.append(windowLabel,zoomLabel,fit);
  const note=html("p","debug-caption","蓝线：最后输入位置对各 token 的真实注意力，越粗权重越大；紫线：该位置的 Q；橙色虚线：残差；灰线：结构连接。点阵仅显示前 8 个通道，完整维度见标注。其他 token 的内部计算折叠，输出点阵仍来自真实前向。可缩放、滚动或点击节点跳转。");
  const scroller=html("div","neural-scroll");scroller.tabIndex=0;scroller.setAttribute("aria-label","可缩放滚动的神经网络图");
  host.replaceChildren(controls,note,scroller);
  let drawing,groups,positions,map=new Map(),edges=[],heads=[],currentFrame=null,done=new Set();
  const height=610+c.layers*460;
  const arrow="neural-arrow-"+(++serial);
  function add(node) { drawing.append(node); return node; }
  function label(x,y,text,cls="neural-label") { return add(svg("text",{x,y,class:cls,"text-anchor":"middle"},text)); }
  function register(key,node) {
    if(!map.has(key))map.set(key,[]);
    map.get(key).push(node);node.classList.add("neural-stage");node.dataset.stage=key;
    node.setAttribute("tabindex","0");node.setAttribute("role","button");
    node.addEventListener("click",()=>onSeek(key));
    node.addEventListener("keydown",e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();onSeek(key)}});
    return node;
  }
  function path(d,cls="neural-edge",attrs={}) {
    const edge=svg("path",{d,class:cls,fill:"none","marker-end":`url(#${arrow})`,...attrs});
    if(attrs["stroke-width"]!=null)edge.style.strokeWidth=String(attrs["stroke-width"]);
    return add(edge);
  }
  function flow(edge,key){edge.dataset.flow=key;return edge;}
  function curve(x1,y1,x2,y2,cls="neural-edge",attrs={}) { return path(`M ${x1} ${y1} C ${x1} ${(y1+y2)/2}, ${x2} ${(y1+y2)/2}, ${x2} ${y2}`,cls,attrs); }
  function vector(x,y,values,key,title,dimension=D) {
    const g=svg("g",{class:"neural-vector","aria-label":title+"，"+dimension+"维"});
    const extent=Math.max(...values.map(Math.abs),1e-12);
    for(let i=0;i<Math.min(8,values.length);i++) {
      const dot=svg("circle",{cx:x,cy:y-18+i*5.2,r:3.2,fill:values[i]<0?"#c78054":"#3d87bc",opacity:.3+.7*Math.abs(values[i])/extent});
      dot.append(svg("title",{},`${title} · 通道 ${i} = ${values[i].toPrecision(8)}`));g.append(dot);
    }
    g.append(svg("text",{x:x+12,y:y+3,class:"neural-dimension"},String(dimension)));
    add(g);if(key)register(key,g);return g;
  }
  function box(x,y,text,key,subtitle="",cls="") {
    const g=svg("g",{class:"neural-operation "+cls,"aria-label":text+(subtitle?" "+subtitle:"")});
    g.append(svg("rect",{x:x-34,y:y-17,width:68,height:34,rx:9}),svg("text",{x,y:y+4,"text-anchor":"middle"},text));
    if(subtitle)g.append(svg("text",{x,y:y+31,class:"neural-dimension","text-anchor":"middle"},subtitle));
    add(g);if(key)register(key,g);return g;
  }
  function mean(group,select) {
    const output=Array(D).fill(0);
    for(const pos of group.positions)for(let j=0;j<D;j++)output[j]+=select(result.sequence[pos])[j]/group.positions.length;
    return output;
  }
  function build() {
    map=new Map();edges=[];heads=[];
    groups=tokenGroups(result.tokens,Number(windowRange.value));
    positions=groups.map((_,i)=>70+i*800/Math.max(1,groups.length-1));
    drawing=svg("svg",{viewBox:`0 0 950 ${height}`,class:"neural-svg",role:"group","aria-label":`真实 Transformer：${c.layers}层、${c.heads}头、${D}维`});
    const defs=svg("defs"),marker=svg("marker",{id:arrow,viewBox:"0 0 10 10",refX:8,refY:5,markerWidth:5,markerHeight:5,markerUnits:"userSpaceOnUse",orient:"auto-start-reverse"});
    marker.append(svg("path",{d:"M 0 0 L 10 5 L 0 10 z",fill:"context-stroke"}));defs.append(marker);drawing.append(defs);
    scroller.replaceChildren(drawing);
    label(475,25,`输入序列 T=${T} · 图中 ${groups.length} 个位置组 · 最后位置 ${T-1} 为当前 Query`,"neural-title");
    groups.forEach((group,i)=>{
      const x=positions[i];
      box(x,65,group.label,"input",group.positions.length>1?"向量显示均值":"ID "+result.tokens[group.positions[0]].id,group.current?"neural-query-token":"");
      register("tokens",add(svg("text",{x,y:115,"text-anchor":"middle",class:"neural-token-id"},group.positions.length>1?group.positions.length+" tokens":"#"+group.positions[0])));
      flow(curve(x,120,x,157),"embedding");
      vector(x,177,mean(group,p=>p.embedding),"embedding",group.label+" embedding");
    });
    label(475,222,`Embedding + ${c.alibi?"ALiBi 在注意力处加偏置":"可学习位置嵌入"} · 每个位置 ${D} 维`);
    let previousY=177;
    result.trace.blocks.forEach((block,layer)=>{
      const base=270+460*layer,p="b"+layer+"-",lastX=positions.at(-1);
      add(svg("rect",{x:20,y:base-25,width:910,height:440,rx:15,class:"neural-layer-boundary"}));
      label(120,base-5,"Transformer Block "+(layer+1),"neural-title");
      register(p+"ln1",label(475,base-3,`LN₁ → K/V 缓存（每位置 ${D} 维）`));
      groups.forEach((group,i)=>{
        const x=positions[i];flow(curve(x,previousY+21,x,base+32),p+"ln1 "+p+"qkv");
        box(x,base+50,"K / V",p+"qkv","",group.current?"neural-query-token":"");
      });
      // Each blue curve is the last query's true probability mass for a token group.
      const headY=base+145,headXs=Array.from({length:c.heads},(_,h)=>145+h*660/Math.max(1,c.heads-1));
      headXs.forEach((x,h)=>{
        const weights=groupAttention(block.attention[h],groups);
        weights.forEach((weight,i)=>{
          const edge=curve(positions[i],base+68,x,headY-18,"neural-edge neural-attention",{"stroke-width":.5+5*Math.sqrt(weight),opacity:.12+.7*Math.sqrt(weight)});
          edge.append(svg("title",{},`Block ${layer+1} Head ${h+1} ← ${groups[i].label} · 权重 ${(weight*100).toFixed(5)}%`));
          edges.push({edge,layer,head:h,weight});
        });
      });
      flow(curve(lastX,previousY+20,900,base+95,"neural-edge neural-query-edge"),p+"qkv");
      label(790,base+85,"LN₁ × WQ","neural-dimension");
      box(900,base+95,"LN₁ → Q",p+"qkv",`${D} → ${c.heads}×${meta.head_dim}`,"neural-q");
      headXs.forEach((x,h)=>{
        flow(curve(866,base+95,x,headY-18,"neural-edge neural-query-edge"),p+"heads");
        const head=box(x,headY,"Head "+(h+1),p+"head"+h,meta.head_dim+" 维","neural-head");
        head.dataset.head=h;heads.push({node:head,layer,head:h});
        flow(curve(x,headY+18,410,base+220),p+"concat");
      });
      box(410,base+238,"Concat",p+"concat",`${c.heads}×${meta.head_dim} = ${D}`);
      flow(path(`M 445 ${base+238} L 510 ${base+238}`),p+"project");
      box(545,base+238,"Wₒ",p+"concat",`${D} → ${D}`);
      flow(path(`M 580 ${base+238} L 665 ${base+238}`),p+"add1");
      box(700,base+238,"＋",p+"add1","U = X + Attn","neural-add");
      flow(path(`M ${lastX} ${previousY+20} C 947 ${previousY+20}, 947 ${base+238}, 735 ${base+238}`,"neural-edge neural-residual"),p+"add1");
      flow(curve(700,base+256,315,base+312),p+"ln2");
      box(280,base+330,"LN₂",p+"ln2");
      const columnX=[380,480,580,680],vectors=[block.ffn_norm,block.ffn_pre_activation,block.ffn_activated,block.ffn_projected],dims=[D,4*D,4*D,D],keys=[p+"ln2",p+"up",p+"activation",p+"down"];
      flow(path(`M 314 ${base+330} L 369 ${base+330}`),p+"ln2");
      for(let col=0;col<3;col++)for(let from=0;from<8;from++)for(let to=0;to<8;to++){
        if(col===1&&from!==to)continue; // activation is elementwise, not dense
        flow(path(`M ${columnX[col]+4} ${base+312+from*5.2} L ${columnX[col+1]-4} ${base+312+to*5.2}`,"neural-edge neural-dense"),keys[col+1]);
      }
      for(let col=0;col<4;col++){
        vector(columnX[col],base+330,vectors[col],keys[col],`Block ${layer+1} FFN ${col+1}`,dims[col]);
        label(columnX[col],base+372,["FFN 输入","升维结果",meta.activation,"FFN 输出"][col],"neural-dimension");
      }
      flow(path(`M 690 ${base+330} L 745 ${base+330}`),p+"add2");
      box(780,base+330,"＋",p+"add2","Y = U + FFN","neural-add");
      flow(path(`M 735 ${base+238} C 865 ${base+238}, 865 ${base+330}, 815 ${base+330}`,"neural-edge neural-residual"),p+"add2");
      flow(curve(780,base+348,lastX,base+384),p+"add2");
      groups.forEach((group,i)=>vector(positions[i],base+405,mean(group,p=>p.blocks[layer]),p+"add2",group.label+" Block "+(layer+1)+" output"));
      label(110,base+368,`FFN ${D} → ${4*D} → ${D}`,"neural-label");
      previousY=base+405;
    });
    const finalY=previousY+80;
    groups.forEach((group,i)=>{flow(curve(positions[i],previousY+21,positions[i],finalY-22),"final");vector(positions[i],finalY,mean(group,p=>p.final_norm),"final",group.label+" final LayerNorm");});
    label(475,finalY+45,"最终 LayerNorm（每位置维度保持不变）");
    flow(curve(positions.at(-1),finalY+22,475,finalY+84),"head");
    box(475,finalY+102,"LM Head","head",`${D} → ${c.vocab_size}`);
    box(475,finalY+162,"Softmax","softmax","词表原始概率");flow(curve(475,finalY+120,475,finalY+144),"softmax");
    const candidates=result.candidates.slice(0,8);
    if(!candidates.some(t=>t.id===result.next_token.id))candidates.splice(7,1,{...result.next_token,probability:result.probabilities[result.next_token.id]});
    candidates.forEach((candidate,i)=>{
      const x=70+i*800/Math.max(1,candidates.length-1);
      const edge=curve(475,finalY+180,x,finalY+220,"neural-edge neural-attention",{"stroke-width":.5+5*Math.sqrt(candidate.probability)});
      flow(edge,"next");
      edge.append(svg("title",{},"原始词表概率 "+(candidate.probability*100).toFixed(6)+"%"));
      box(x,finalY+238,candidate.label,candidate.id===result.next_token.id?"next":"softmax",(candidate.probability*100).toFixed(2)+"%",candidate.id===result.next_token.id?"neural-chosen":"");
    });
    label(475,finalY+292,"下一 token："+result.next_token.label+" · 完整生成时将它追加回输入，重复网络前向","neural-title");
    applyZoom();if(currentFrame)update(currentFrame,done);
  }
  function applyZoom(){if(drawing){drawing.style.width=950*Number(zoom.value)/100+"px";drawing.style.height=height*Number(zoom.value)/100+"px";}zoomValue.textContent=zoom.value+"%";}
  function update(frame,completed){
    currentFrame=frame;done=completed;
    for(const [key,nodes] of map)for(const n of nodes){n.classList.toggle("active",key===frame.nodeKey);n.classList.toggle("done",completed.has(key)&&key!==frame.nodeKey);}
    const layer=Number(frame.stage?.slice(6));
    for(const item of edges)item.edge.classList.toggle("active",item.layer===layer&&item.head===frame.head);
    for(const item of heads){const active=item.layer===layer&&item.head===frame.head;item.node.classList.toggle("focused-head",active);item.node.classList.toggle("active",active);}
    for(const edge of drawing.querySelectorAll("[data-flow]"))edge.classList.toggle("current-flow",edge.dataset.flow.split(" ").some(key=>key===frame.key||key===frame.nodeKey));
    return map.get(frame.nodeKey)?.at(-1);
  }
  zoom.addEventListener("input",applyZoom);
  fit.addEventListener("click",()=>{zoom.value=String(Math.max(25,Math.min(150,Math.floor(scroller.clientWidth/950*100))));applyZoom();});
  windowRange.addEventListener("input",build);
  build();
  return {update,getViewState:()=>({zoom:Number(zoom.value),windowStart:windowRange.value===windowRange.max?null:Number(windowRange.value)}),focusTarget:key=>key.endsWith("heads")?heads.find(item=>item.layer===Number(currentFrame?.stage.slice(6))&&item.head===currentFrame?.head)?.node:map.get(key)?.at(-1)};
}
