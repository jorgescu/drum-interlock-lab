"use strict";
const experiments=JSON.parse(document.getElementById("data").textContent);
const el=id=>document.getElementById(id);
const sec=ms=>(ms/1000).toFixed(2)+" s";
const title=s=>s.toLowerCase().replaceAll("_"," ").replace(/^./,a=>a.toUpperCase());
const nsvg=(name,attrs,text)=>{const a=document.createElementNS("http://www.w3.org/2000/svg",name);for(const [k,v] of Object.entries(attrs))a.setAttribute(k,v);if(text!==undefined)a.textContent=text;return a;};
let selected,clock=12000,playing=null,stream=null,liveRows=[],liveMeta=null;
const live=()=>el("mode").value==="live";
const key=()=>el("scenario").value+(el("level").value==="standard"?"":"-"+el("level").value);
function drawChart(rows,at){
  const metric=el("metric").value, isLag=metric==="lag", temp=metric==="tempDc";
  const plot=el("plot");plot.replaceChildren();
  const axis=isLag?"ms":temp?"°C":"rpm";const fmt=v=>v==null?"—":(temp?v.toFixed(1):String(v))+" "+axis;
  const desc=isLag?"Sensor-to-receiver delay for each delivery attempt.":"Plant truth and last available received sample at each receiver time.";
  el("chartTitle").textContent=isLag?"Arrival delay":temp?"Temperature":"Drum speed";
  el("chartUnit").textContent=axis;plot.append(nsvg("desc",{id:"plotDesc"},desc));
  const truthVal=r=>isLag||!r.truth?null:temp?r.truth.tempDc/10:r.truth.rpm;
  const recvVal=r=>isLag?(r.verdict==="clock"?null:r.delay):(!r.sample||r.stale||r.sample.quality!=="ok"?null:temp?r.sample.tempDc/10:r.sample.rpm);
  const end=live()?Math.max(32000,at):32000,start=live()?Math.max(0,end-32000):0;
  const shown=rows.filter(r=>r.at>=start);const vals=shown.flatMap(r=>[truthVal(r),recvVal(r)]).filter(v=>v!=null);
  const top=Math.max(temp?40:isLag?500:100,Math.ceil(Math.max(0,...vals)/(temp?5:isLag?500:50))*(temp?5:isLag?500:50));
  const x=t=>43+(t-start)/(end-start)*620,y=v=>174-v/top*137;
  [0,1,2,3,4].forEach(i=>{
    const v=i*top/4,px=x(start+(end-start)*i/4);
    plot.append(nsvg("path",{d:"M43 "+y(v)+" H663",stroke:"#dce5df",fill:"none"}),nsvg("text",{x:36,y:y(v)+4,"text-anchor":"end",fill:"#50635d","font-size":12},Number(v.toFixed(1))),
      nsvg("text",{x:px,y:196,"text-anchor":"middle",fill:"#50635d","font-size":12},((start+(end-start)*i/4)/1000).toFixed(0)+"s"));
  });
  function line(fn,color,dash){
    let d="",pen=false;
    for(const r of shown){
      const v=fn(r);
      if(v==null){pen=false;continue;}
      d+=(pen?" L":" M")+x(r.at).toFixed(2)+" "+y(v).toFixed(2);pen=true;
    }
    plot.append(nsvg("path",{d,fill:"none",stroke:color,"stroke-width":3,"stroke-dasharray":dash}));
  }
  if(isLag){for(const r of shown){const v=recvVal(r);if(v!==null)plot.append(nsvg("circle",{cx:x(r.at),cy:y(v),r:3,fill:"#a74721"}));}}
  else {line(truthVal,"#086956","none");line(recvVal,"#a74721","6 4");}
  plot.append(nsvg("line",{x1:x(at),x2:x(at),y1:25,y2:175,stroke:"#233c31","stroke-dasharray":"3 3"}));
  const r=rows.at(-1);el("readout").textContent=isLag?"Latest delivery attempt: "+fmt(r?.delay):"Plant "+fmt(r?truthVal(r):null)+"   /   Receiver "+fmt(r?recvVal(r):null);
  el("plot").setAttribute("aria-label",desc+" "+el("readout").textContent);
  el("plot").parentNode.querySelector(".legend span").style.visibility=isLag?"hidden":"visible";
}
function paint(){
  const all=live()?liveRows:selected.rows;
  const t=live()?(all.at(-1)?.at??0):clock;
  const shown=all.filter(r=>r.at<=t),r=shown.at(-1);
  el("clock").textContent=sec(t);el("cursor").value=t;
  el("seed").textContent="Seed "+(live()?(liveMeta?.seed??"…"):selected.seed);
  el("plant").textContent=r?.truth?.state??"Unavailable";el("est").textContent=r?.estimate??"Awaiting sample";
  el("est").className=r?.stale||r?.stuck?"warn":"";
  el("sensed").textContent=r?.sample?sec(r.sample.sensedAt):"—";
  el("received").textContent=r?.sample?sec(r.sample.receivedAt):"—";
  el("water").textContent=r&&r.watermark>=0?sec(r.watermark):"Before session";
  el("reason").textContent=!r?"Waiting for a gateway update.":r.stale?"The receiver has no recent observation. The simulated plant can keep moving.":r.stuck?"Packets keep arriving, but the temperature probe is repeating an old sample.":r.sample?"Estimate uses the latest committed measurements and reported request bits.":"Waiting for the reorder window to close.";
  drawChart(shown,t);
  const notes=shown.flatMap(row=>row.incidents).reverse();el("icount").textContent=notes.length+" recorded";const list=el("incidents");list.replaceChildren();
  for(const n of notes){const li=document.createElement("li"),time=document.createElement("time"),desc=document.createElement("div"),small=document.createElement("small");
    time.textContent=sec(n.at);desc.textContent=title(n.code);small.textContent=n.detail+(n.seq==null?"":" · seq "+n.seq);desc.append(small);li.append(time,desc);list.append(li);}
  if(!notes.length){const p=document.createElement("p");p.textContent="No incidents in the visible journal.";list.append(p);}
  const fields={accepted:"Accepted",applied:"Applied",duplicate:"Duplicates",late:"Late",reordered:"Reordered",overflow:"Buffer drops"};
  el("stats").replaceChildren(...Object.entries(fields).map(([k,name])=>{const box=document.createElement("div"),dt=document.createElement("dt"),dd=document.createElement("dd");dt.textContent=name;dd.textContent=r?.counts[k]??0;box.append(dt,dd);return box;}));
  el("rows").replaceChildren(...shown.slice(-8).reverse().map(v=>{const tr=document.createElement("tr");for(const value of [sec(v.at),v.verdict,v.truth?.state??"—",v.estimate]){let td=document.createElement("td");td.textContent=value;tr.append(td);}return tr;}));
}
function pause(){clearInterval(playing);playing=null;el("play").textContent="▶ Play";el("play").setAttribute("aria-label","Play replay");}
function select(){pause();if(el("scenario").value==="nominal")el("level").value="standard";
  el("level").disabled=live()||el("scenario").value==="nominal";selected=experiments[key()];paint();}
el("scenario").onchange=el("level").onchange=select;
el("metric").onchange=paint;
el("cursor").oninput=()=>{pause();clock=Number(el("cursor").value);paint();};
el("play").onclick=()=>{if(playing)return pause();if(clock>=32000)clock=0;let previous=performance.now();
  el("play").textContent="Ⅱ Pause";el("play").setAttribute("aria-label","Pause replay");playing=setInterval(()=>{const now=performance.now();clock=Math.min(32000,clock+(now-previous)*Number(el("speed").value));previous=now;paint();if(clock===32000)pause();},100);};
function download(data,name){const blob=new Blob([JSON.stringify(data,null,2)],{type:"application/json"}),u=URL.createObjectURL(blob),a=document.createElement("a");a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),5000);}
el("export").onclick=async()=>{if(live()){try{const resp=await fetch("/api/export");if(!resp.ok)throw Error();download(await resp.json(),"live-journal.json");}catch{el("sourceNote").textContent="Gateway export unavailable.";}}else download(selected,key()+"-seed-"+selected.seed+".json");};
if(HAS_GATEWAY){el("mode").add(new Option("Live gateway","live"));}
else{el("mode").disabled=true;}
el("sourceNote").textContent=HAS_GATEWAY?"Local HTTP and replay":"Live mode available in the local gateway";
el("mode").onchange=async()=>{
  pause();if(stream){stream.close();stream=null;}
  const on=live();for(const id of ["scenario","level","cursor","play","speed"])el(id).disabled=on;
  if(!on){el("sourceNote").textContent="Local HTTP and replay";select();return;}
  liveRows=[];paint();
  try{const response=await fetch("/api/meta");if(!response.ok)throw Error();liveMeta=await response.json();if(!live())return;
    if(liveMeta.case in experiments)el("scenario").value=liveMeta.case;el("level").value="standard";
    el("sourceNote").textContent=liveMeta.case+" · "+liveMeta.speed+"× clock";stream=new EventSource("/api/stream");
    const merge=(e,reset)=>{if(reset)liveRows=[];const rows=JSON.parse(e.data),last=liveRows.at(-1)?.id??0;liveRows.push(...rows.filter(r=>r.id>last));liveRows=liveRows.slice(-128);paint();};
    stream.addEventListener("frames",e=>merge(e,false));stream.addEventListener("reset",e=>merge(e,true));
  }catch{el("sourceNote").textContent="Gateway unavailable."; }
};
select();
