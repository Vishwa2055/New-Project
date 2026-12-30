"use strict";
const $=id=>document.getElementById(id);
const key=location.hash.slice(1)||sessionStorage.getItem("framepick-session")||"";
if(location.hash){sessionStorage.setItem("framepick-session",key);history.replaceState(null,"","/")}

let state={}, current=null, category="All photos", list=[], page=0, pair=null, timer, mode, serial=0;
const buckets=["All photos","Recommended","Review","Weaker","Unreadable","Picks","Passed","Undecided"];
const icons=["▧","✧","▷","↓","⚠","⚐","✓","?"];
const labels=["Sharp detail","Balanced exposure","Low noise","Learn from decisions"];
const esc=s=>String(s).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;");
async function api(cmd,args={},image=false){
 const res=await fetch("/",{method:"POST",headers:{"X-Session":key},body:JSON.stringify({cmd,version:state.version,...args})});
 if(res.status===403) throw Error("Reopen the link printed by the running app.");
 if(!res.ok) throw Error((await res.json()).error);
 return image?res.blob():res.json();
}
// Reuse in-flight thumbnail requests across grid refreshes and comparisons.
const thumbs=new Map();
function thumbnail(id){
 const k=state.version+"-"+id;
 if(!thumbs.has(k)){
  thumbs.set(k,api("thumb",{id},true).catch(e=>{thumbs.delete(k);throw e}));
  if(thumbs.size>180)thumbs.delete(thumbs.keys().next().value);
 }
 return thumbs.get(k);
}
function photo(id,big=false){
 const img=document.createElement("img");
 img.alt=state.rows[id].name;
 (big?api("preview",{id},true):thumbnail(id)).then(b=>{
  const url=URL.createObjectURL(b);
  img.onload=img.onerror=()=>URL.revokeObjectURL(url);
  img.src=url;
 }).catch(()=>img.alt="Preview unavailable");
 return img;
}
function tile(r,mini=false){
 const el=document.createElement("button");
 el.className="tile"+(current===r.id?" selected":"");
 el.title=r.name+" · "+r.bucket;
 el.setAttribute("aria-label",el.title+" · "+r.decision);
 el.setAttribute("aria-pressed",String(current===r.id));
 const flag=r.decision==="Picks"?"⚐ Pick":r.decision==="Passed"?"✓ Pass":r.bucket==="Recommended"?"✧":r.bucket==="Weaker"?"↓":"";
 el.append(r.cues?photo(r.id):document.createElement("em"));
 if(flag){const mark=document.createElement("span");mark.textContent=flag;el.append(mark)}
 el.append(mini?(r.favorite?"★ ":"")+r.name:r.name);
 el.onclick=()=>{if(mini && r.id!==current){pair=r.id;detail()}else{current=r.id;pair=null;render()}};
 return el;
}
// Keep comparison and preview separate from the paged grid.
function detail(){
 const r=state.rows[current], ok=!!r?.cues, stage=$("stage");
 const peers=ok?state.rows.filter(t=>t.group===r.group).sort((a,b)=>b.score-a.score):[];
 const others=peers.filter(t=>t!==r);
 if(!others.some(t=>t.id===pair))pair=null;
 for(const id of ["pick","pass","zoom"])$(id).disabled=!ok;
 $("compare").disabled=!others.length;
 $("compare").classList.toggle("active",pair!==null);
 $("pick").classList.toggle("active",r?.decision==="Picks");
 $("pass").classList.toggle("active",r?.decision==="Passed");
 $("filename").textContent=r?.name||"";
 $("filename").title=r?.name||"";
 $("size").textContent=pair!==null?"Right · "+state.rows[pair].name:r?.size||"";
 $("pos").textContent=r?(list.indexOf(r)+1)+" of "+list.length:"";
 $("prev").disabled=$("next").disabled=list.length<2;
 const signature=state.version+"-"+current+"-"+pair;
 if(!ok){
  stage.dataset.key="";
  stage.innerHTML='<div><h2>'+esc(r?"Preview unavailable":state.busy?"Analyzing photos…":state.rows.length?"No matches":state.status==="No supported photos"?state.status:"Open a shoot")+'</h2><p>'+esc(r?r.error:state.rows.length?"Try another filter.":"Nikon NEF, JPEG, PNG, TIFF and more · Processed on this device")+'</p>'+(state.busy||r?"":'<button class="primary">Choose folder</button>')+'</div>';
  if(stage.querySelector("button"))stage.querySelector("button").onclick=()=>state.rows.length?clearFilters():$("open").click();
  if(state.rows.length && !r && stage.querySelector("button"))stage.querySelector("button").textContent="Clear filters";
 }else if(stage.dataset.key!==signature){
  stage.dataset.key=signature;
  stage.replaceChildren(photo(current,true));
  if(pair!==null)stage.append(photo(pair,true));
 }
 let a=$("analysis");
 a.innerHTML="<p>Select a photo to inspect technical cues and similar shots.</p>";
 $("similar").replaceChildren();
 if(!ok)return;
 const [d,e,n]=r.cues;
 const why=[d<45?"Few strong edges. Check for blur or a smooth subject.":"Distinct edges suggest detail.",
 e<55?"Very dark or bright tones. Check lost detail.":"Brightness looks usable.",
 n<55?"Fine grain may be noise or texture.":"Little grain detected in flatter areas."];
 a.innerHTML='<h3>'+r.bucket+' · '+r.score+' pts</h3><p>Technical '+r.tech+' · Your examples '+(r.delta>=0?"+":"")+r.delta+'<br>Estimates only. Check focus and timing yourself.</p>'+
 r.cues.map((v,i)=>'<div class="meter"><b>'+["Detail","Exposure","Low noise"][i]+'</b><meter max="100" value="'+v+'"></meter>'+v+'</div>').join("")+
 '<p>'+why.join(" ")+' Near black or white: '+r.clipped+'%.</p>'+
 (r.delta?'<p>Resembles your '+(r.delta>0?"picks":"passes")+' more. Scene similarity can miss the moment.</p>':"");
 if(others.length){
  $("similar").innerHTML="<h3>Similar shots ("+peers.length+")</h3><p>★ Highest estimate in this group. Select another frame to compare.</p><div></div>";
  for(const t of peers.slice(0,30))$("similar").lastChild.append(tile(t,true));
  if(pair!==null){
   const t=state.rows[pair];
   a.innerHTML+="<p>Right · "+esc(t.name)+" · "+t.score+" pts<br>Detail / exposure / low noise · "+t.cues.join(" / ")+"</p>";
   const swap=document.createElement("button");swap.textContent="Review right photo";
   swap.onclick=()=>{current=t.id;pair=null;clearFilters()};a.append(swap);
  }
 }
}
function clearFilters(){category=buckets[0];$("filter").selectedIndex=0;render()}
function render(){
 const focused=document.activeElement;
 const restoreGrid=$("grid").contains(focused);
 const restoreNav=$("nav").contains(focused);
 const rows=state.rows;
 $("progress").textContent=[state.folder,state.status, state.total?rows.length+" / "+state.total:""].filter(Boolean).join("  ·  ");
 $("device").textContent="Local only · "+state.device;
 $("open").disabled=state.busy;$("stop").hidden=!state.busy;
 $("export").disabled=!rows.some(r=>r.decision==="Picks")||state.busy;
 const matches=(r,c)=>c===buckets[0]||r.bucket===c||r.decision===c;
 $("nav").innerHTML=buckets.map((c,i)=>(i===0?"<h4>Library</h4>":i===5?"<hr><h4>Decisions</h4>":"")+
 '<button class="'+(category===c?"selected":"")+'">'+icons[i]+"　"+c+"<span>"+rows.filter(r=>matches(r,c)).length+"</span></button>").join("");
 $("nav").querySelectorAll("button").forEach((b,i)=>b.onclick=()=>{category=buckets[i];current=null;render()});
 const groups=new Map();
 for(const r of rows)if(r.cues)groups.set(r.group,(groups.get(r.group)||0)+1);
 list=rows.filter(r=>matches(r,category)&&[true,/\.(nef|nrw)$/i.test(r.name),!/\.(nef|nrw)$/i.test(r.name),groups.get(r.group)>1][$("filter").selectedIndex]);
 list.sort([(a,b)=>b.score-a.score,(a,b)=>a.id-b.id,(a,b)=>a.score-b.score,(a,b)=>(b.cues?.[0]||0)-(a.cues?.[0]||0)][$("sort").selectedIndex]);
 if(!list.includes(rows[current]))current=list[0]?.id;
 page=Math.max(0,Math.floor(list.indexOf(rows[current])/60));
 $("count").textContent=list.length+" photos";
 $("grid").replaceChildren(...list.slice(page*60,page*60+60).map(r=>tile(r)));
 $("page").textContent=(page+1)+" / "+Math.max(1,Math.ceil(list.length/60));
 $("back").disabled=!page;$("more").disabled=(page+1)*60>=list.length;
 $("grid").querySelector(".selected")?.scrollIntoView({block:"nearest"});
 if(restoreGrid)$("grid").querySelector(".selected")?.focus({preventScroll:true});
 if(restoreNav)$("nav").querySelector(".selected")?.focus({preventScroll:true});
 detail();
}
// Ignore a stale polling response after a newer decision.
async function update(cmd="state",data={}){
 clearTimeout(timer);
 const ticket=++serial;
 try{
  const result=await api(cmd,data);
  if(ticket!==serial)return;
  if(state.busy && !result.busy && !state.rows[current]?.decision?.match(/^(Picks|Passed)$/))current=null;
  state=result;
  if(cmd==="open"){thumbs.clear();current=null;pair=null;category=buckets[0];$("filter").selectedIndex=0;$("dialog").close()}
  if(cmd!=="state"||!$("weights").children.length)sliders();
  render();
 }catch(e){if($("dialog").open)$("error").textContent=e.message;else alert(e.message);if(state.weights)sliders()}
 finally{if(ticket===serial && state.busy)timer=setTimeout(()=>update(),1600)}
}
function sliders(){
 $("weights").replaceChildren();
 labels.forEach((label,i)=>{
  const el=document.createElement("label");
  el.innerHTML=label+'<output>'+state.weights[i]+'</output><input type="range" value="'+state.weights[i]+'">';
  const s=el.lastChild;
  s.oninput=()=>el.querySelector("output").value=s.value;
  s.onchange=()=>update("weights",{weights:Array.from($("weights").querySelectorAll("input"),x=>+x.value)});
  $("weights").append(el);
 });
}
function navigate(step){if(!list.length)return;current=list[(list.indexOf(state.rows[current])+step+list.length)%list.length].id;pair=null;render()}
$("prev").onclick=()=>navigate(-1);$("next").onclick=()=>navigate(1);
for(const [id,step] of [["back",-1],["more",1]])$(id).onclick=()=>{current=list[(page+step)*60].id;render()};
$("sort").onchange=$("filter").onchange=()=>{current=null;render()};
$("reset").onclick=()=>update("weights",{weights:[50,50,50,50]});
$("stop").onclick=()=>update("stop");
for(const [id,v] of [["pick","Picks"],["pass","Passed"]])$(id).onclick=()=>update("vote",{id:current,vote:state.rows[current].decision===v?"Undecided":v});
$("compare").onclick=()=>{pair=pair!==null?null:state.rows.filter(r=>r.group===state.rows[current].group&&r.id!==current).sort((a,b)=>b.score-a.score)[0]?.id??null;detail()};
$("zoom").onclick=()=>$("stage").classList.toggle("large");
$("stage").onclick=()=>$("stage").classList.remove("large");
document.onkeydown=e=>{
 if($("dialog").open||["INPUT","SELECT"].includes(e.target.tagName)||e.ctrlKey||e.altKey||e.metaKey)return;
 if(e.key==="Escape")$("stage").classList.remove("large");
 const id={arrowleft:"prev",arrowright:"next",p:"pick",x:"pass",c:"compare"}[e.key.toLowerCase()];
 if(id&&!e.repeat)$(id).click();
};
for(const cmd of ["open","export"])$(cmd).onclick=()=>{
 mode=cmd;$("title").textContent=cmd==="open"?"Open folder":"Export picks";
 $("hint").textContent=cmd==="open"?"Choose one folder. Opening it replaces the current review and learning. Subfolders are skipped.":"Choose a separate existing folder. Only your picks will be copied. Existing names are skipped.";
 $("submit").textContent=cmd==="open"?"Open":"Copy picks";
 $("path").value=$("error").textContent="";$("dialog").showModal();
};
$("browse").onclick=async()=>{try{$("browse").disabled=true;const r=await api("browse");if(r.path)$("path").value=r.path}catch{$("error").textContent="Paste your folder path instead."}finally{$("browse").disabled=false}};
$("cancel").onclick=()=>$("dialog").close();
$("submit").onclick=async()=>{
 $("submit").disabled=true;
 try{
  const path=$("path").value;
  if(mode==="open")await update(mode,{path});
  else{const r=await api(mode,{path});$("dialog").close();alert(r.message)}
 }catch(e){$("error").textContent=e.message}finally{$("submit").disabled=false}
};
$("path").onkeydown=e=>{if(e.key==="Enter")$("submit").click()};
update();
