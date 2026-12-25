import {icon,portrait,settlement} from "./art.js";
import {renderMind} from "./mind.js";
import {relationshipGraph} from "./graph.js";

const $=id=>document.getElementById(id);
const sections={
 Town:{overview:"Overview",map:"Settlement",residents:"Residents",households:"Households",relations:"Relationships",abroad:"Other towns"},
 Government:{laws:"Current law",elections:"Elections",factions:"Factions",justice:"Justice"},
 Economy:{resources:"Resources",environment:"Environment",market:"Night market",contracts:"Contracts",institutions:"Institutions"},
 Archive:{timeline:"Timeline",statistics:"Statistics",search:"Search",saved:"Bookmarks"},
 Settings:{system:"System"}
};
const titles=Object.assign({},...Object.values(sections),{profile:"Resident"});
const phases=["Morning","Meeting","Work","Night","Diary"],goods=["food","timber","herbs","tools","coins"];
const state={section:"overview",day:null,viewer:"*",name:"",tab:"overview",events:[],limit:0};
let live,data,revision="",generation=0,playback,selectedProfile,graphLayer="ties",systemTimer,unread=0;
const pref=(k,f="")=>{try{return JSON.parse(localStorage.getItem("gov."+k)??"null")??f}catch{return f}};
const save=(k,v)=>{try{localStorage.setItem("gov."+k,JSON.stringify(v))}catch{}};
const storeKey=k=>live.file+"."+state.viewer+"."+k;
const listPref=k=>pref(storeKey(k),[]);
const toggle=(k,value)=>{const set=new Set(listPref(k));set.has(value)?set.delete(value):set.add(value);save(storeKey(k),[...set]);return set.has(value)};
function el(tag,cls,...kids){
 const node=document.createElement(tag);if(cls)node.className=cls;
 node.append(...kids.flat().filter(n=>n!=null&&n!==false));return node;
}
const div=(cls,...kids)=>el("div",cls,...kids),txt=(s,cls="sub")=>el("span",cls,s),h=(s)=>el("h2","",s),p=(s)=>el("p","",s);
function btn(label,fn,cls="",tip=""){
 const b=el("button",cls,label);b.type="button";b.onclick=fn;if(tip){b.title=tip;b.setAttribute("aria-label",tip)}return b;
}
const ib=(key,tip,fn)=>btn(icon(key),fn,"ib",tip);
const link=(s,fn)=>btn(s,fn,"link");
const cap=s=>s?String(s)[0].toUpperCase()+String(s).slice(1).replaceAll("_"," "):"—";
const age=(person,d=data.day)=>(person.start_age??25)+Math.floor((d-person.arrived)/10);
const person=n=>data.town.people.find(v=>v.name===n);
const fuel=q=>{const around=((data.town.fires||[]).find(f=>f.members.includes(q.name))?.members||[q.name]).map(person).filter(Boolean);return around.every(r=>r.items)?around.reduce((sum,r)=>sum+(r.items.timber||0),0):NaN};
const risk=q=>[q.health<=3&&"Critical health",q.health<8&&q.health>3&&"Injured",q.ill&&(q.ill==="plague"?"Plague":"Fever"),q.items?.food<2&&"Low food",fuel(q)<2&&"No fuel to cook",data.town.weather==="storm"&&!q.shelter&&"Exposed"].filter(Boolean);
const num=n=>n??"—";
const delta=n=>n?txt((n>0?"+":"")+n,n<0?"down":"up"):null;
function select(label,options,value,fn,id){
 const node=el("select");node.setAttribute("aria-label",label);
 for(const v of options){const [k,t]=Array.isArray(v)?v:[v,cap(v)];node.add(new Option(t,k))}
 node.value=String(value);if(node.selectedIndex<0)node.selectedIndex=0;
 node.onchange=()=>fn(node.value);if(id)node.id=id;return node;
}
function input(label,type="text",value=""){
 const n=el("input");n.type=type;n.value=value;n.placeholder=label;n.setAttribute("aria-label",label);return n;
}
const panel=(title,...kids)=>el("section","paper",div("line",h(title)),...kids);
const pairs=obj=>div("pairs",Object.entries(obj).map(([k,v])=>div("pair",txt(cap(k)),el("strong","",num(v)))));
function table(head,rows){
 return div("scroll",el("table","",el("thead","",el("tr","",head.map(a=>el("th","",a)))),el("tbody","",rows.map(row=>el("tr","",row.map(v=>el("td","",num(v))))))));
}
const empty=(s="Nothing recorded yet.")=>div("empty",s);
function more(label,...kids){return el("details","fold",el("summary","",label),...kids)}
function dialog(title,...kids){
 $("modal").classList.remove("quick");
 const d=$("modal");d.replaceChildren(div("line",h(title),ib("close","Close",()=>d.close())),...kids);if(!d.open)d.showModal();return d;
}
function toast(message){$("toast").hidden=false;$("toast").textContent=message;clearTimeout(systemTimer);systemTimer=setTimeout(()=>$("toast").hidden=true,3800)}
function fail(err){$("error").hidden=false;$("error").textContent=err.message}
window.addEventListener("unhandledrejection",e=>fail(e.reason));
async function api(path,body){
 const r=await fetch("/api/"+path,body?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)}:{});
 const value=await r.json();if(!r.ok)throw Error(value.error||"No record for that day.");return value;
}
function read(section,extra={}){
 const params=new URLSearchParams({section,viewer:state.viewer,...extra});
 if(state.day!==null)params.set("day",state.day);
 return api("view?"+params);
}
function url(section,extra={}){
 const params=new URLSearchParams();
 if(state.day!==null)params.set("day",state.day);
 if(state.viewer!=="*")params.set("viewer",state.viewer);
 for(const [k,v] of Object.entries(extra))v==null?params.delete(k):params.set(k,v);
 return "#"+section+(params.size?"?"+params:"");
}
function go(section,extra={}){
 const hash=url(section,extra);if(hash===location.hash)route();else location.hash=hash;
}
function jump(d){go("overview",{day:d})}
function profile(n,tab="overview"){go("profile",{name:n,tab})}
function navItem(key,label){
 const a=el("a","nav-item",icon(key==="overview"?"town":key),txt(label,"nav-label"));
 a.href=url(key);a.title=label;if(key===(state.section==="profile"?"residents":state.section))a.setAttribute("aria-current","page");return a;
}
function nav(){
 $("navigation").replaceChildren(...Object.entries(sections).map(([group,items])=>div("nav-group",txt(group,"kicker"),Object.entries(items).map(([k,v])=>navItem(k,v)))));
 $("mobile").replaceChildren(...["overview","residents","laws","timeline"].map((k,i)=>navItem(k,["Town","People","Law","History"][i])),btn([icon("menu"),"More"],menu));
 $("brand").href=url("overview");
}
function menu(){if(innerWidth<970)document.body.classList.toggle("show-nav");else save("collapsed",document.body.classList.toggle("collapsed"))}
function settings(){
 document.body.classList.toggle("reading",pref("reading",false));
 document.body.classList.toggle("dark",pref("dark",false));document.body.classList.toggle("compact",pref("compact",false));document.body.classList.toggle("collapsed",pref("collapsed",false));
}
function route(){
 const [key,query]=location.hash.slice(1).split("?");const q=new URLSearchParams(query);
 state.section=Object.hasOwn(titles,key)?key:"overview";state.params=q;
 state.viewer=q.get("viewer")??pref("viewer","*");state.day=q.has("day")?Math.max(0,Number(q.get("day"))||0):null;
 state.name=q.get("name");state.tab=q.get("tab")||"overview";
 generation++;revision="";unread=0;stopReplay();document.body.classList.remove("show-nav");$("modal").close();$("bio-drawer").close();
 $("page").replaceChildren();$("error").hidden=true;window.scrollTo(0,0);nav();refresh(true);
}
const dayLink=d=>link("Day "+d,()=>jump(d));
function dayChange(day){
 const extra=Object.fromEntries(state.params);extra.day=day;go(state.section,extra);
}
function heading(){
 const current=state.section==="overview",n=data.day;
 $("section").textContent=titles[state.section];
 $("title").textContent=current?"Day "+n+" · "+cap(data.town.weather):state.section==="profile"?state.name:titles[state.section];
 if(current)$("title").append(el("em",""," / "+cap(data.season)));
 document.title=$("title").textContent+" — Agent Government";
 const dates=$("dates"),dayBtn=btn(state.day===null?"Day "+n:"Viewing day "+n,chooseDay);
 const before=ib("prev","Previous day",()=>dayChange(n-1)),after=ib("next","Next day",()=>dayChange(n+1));
 before.disabled=n<=0;after.disabled=n>=live.last_day;
 dates.replaceChildren(before,dayBtn,after,btn(state.day===null?"Live":"Back to live",()=>dayChange(null),state.day===null?"active":"primary"));
 const stage=$("progression");stage.hidden=!current;
 if(current){
  const reached=data.done?4:Math.max(0,phases.indexOf(live.monitor.phase));
  stage.replaceChildren(...phases.map((label,i)=>{
   const b=btn([txt(String(i+1).padStart(2,"0"),"index"),label],()=>phaseJump(i),i===reached&&!data.done?"current":i<=reached?"done":"");
   b.disabled=i>reached;return b;
  }));
 }
}
function chooseDay(){
 const n=input("Day","number",data.day);n.min=0;n.max=live.last_day;
 const year=input("Year","number",Math.max(1,Math.ceil(data.day/10)));year.min=1;
 year.onchange=()=>n.value=Math.max(1,(Number(year.value)-1)*10+1);
 dialog("Go to a day",row("Simulated year",year),row("Day",n),btn("View day",()=>{if(n.reportValidity()){dayChange(Number(n.value));$("modal").close()}},"primary"));
}
function row(label,field){return el("label","pair",label,field)}
async function command(mode,extra={}){
 await api("control",{mode,...extra});$("modal").close();await refresh();
}
function controls(){
 const d=input("Day","number",live.finished_day+1);d.min=live.finished_day+1;
 const kind=select("Event",["death","birth","home","separation","theft","trial","law","election","alliance","project","built","late","pledge","shortage","injury","warning"],"death",()=>{});
 const who=select("Resident",[["","Anyone"],...data.town.people.map(q=>q.name)],"",()=>{});
 kind.onchange=()=>{who.disabled=["shortage","built"].includes(kind.value);if(who.disabled)who.value=""};
 dialog("Simulation controls",p("Pause at the next boundary or run until an event occurs. Controls always affect the live town."),
 div("tools",...["turn","phase","day"].map(k=>btn("Finish "+k,()=>command(k)))),
 div("tools",d,btn("Run through day",()=>d.reportValidity()&&command("until",{day:+d.value}))),
 div("tools",kind,who,btn("Run until event",()=>command("event",{name:who.value,kind:kind.value}))),
 btn(live.paused?"Resume":"Pause now",()=>command(live.paused?"resume":"pause"),"primary"));
}
function notice(){
 const area=el("textarea");area.maxLength=500;area.rows=5;area.placeholder="Write to the town…";area.value=pref(live.file+"draft","");
 const problem=txt("","down");problem.setAttribute("role","alert");
 const send=btn("Post announcement",async()=>{if(!area.value.trim())return;send.disabled=true;problem.textContent="";try{await api("announce",{text:area.value});save(live.file+"draft","");$("modal").close();toast("Queued for the next turn.")}catch(error){problem.textContent="Not posted. "+error.message}finally{send.disabled=false}},"primary");
 area.oninput=()=>save(live.file+"draft",area.value);area.onkeydown=e=>{if(e.key==="Enter"&&(e.ctrlKey||e.metaKey))send.click()};
 dialog("Notice board",p("The whole town can read this at the next turn. Your name stays private."),area,problem,send,...live.waiting.map(x=>p("Queued · "+x.text)),suddenEvents());
}
function suddenEvents(){
 const box=div("sudden"),{buttons}=live.sudden,waiting=new Set(live.sudden.waiting);let chosen="";
 const act=async(b,cancel)=>{try{await api("sudden",{event:b.name,cancel});cancel?waiting.delete(b.name):waiting.add(b.name);chosen="";toast(cancel?b.label+" called off.":b.label+" is on its way.");draw()}catch(error){draw(error.message)}};
 function draw(problem=""){
  const groups=[...new Set(buttons.map(b=>b.group))],picked=buttons.find(b=>b.name===chosen),alert=txt(problem,"down");alert.setAttribute("role","alert");
  box.replaceChildren(h("Sudden events"),p("The town only sees it happen. Nobody learns that you chose it."),
   ...groups.map(g=>div("sudden-group",txt(g,"sudden-name"),div("tools",buttons.filter(b=>b.group===g).map(b=>{
    const key=btn(b.label+(waiting.has(b.name)?" · on its way":""),()=>{chosen=chosen===b.name?"":b.name;draw()},chosen===b.name?"active":"");key.setAttribute("aria-pressed",String(chosen===b.name));return key})))),
   picked?div("inset sudden-pick",el("strong","",picked.label),p(picked.about),p(waiting.has(picked.name)?"It is on its way and will happen "+picked.when+".":"It will happen "+picked.when+"."),
    waiting.has(picked.name)?btn("Call it off",()=>act(picked,true)):btn("Make it happen",()=>act(picked,false),"primary")):null,alert);
 }
 draw();return box;
}
function palette(){
 const q=input("Find a page, day, resident or event","search"),results=div("results");
 function draw(){
  const term=q.value.trim().toLowerCase();results.replaceChildren();
  if(/^\d+$/.test(term)&&+term<=live.last_day)results.append(dayLink(+term));
  for(const resident of data.town.people)if(resident.name.toLowerCase().includes(term))results.append(link(resident.name,()=>profile(resident.name)));
  for(const [k,title] of Object.entries(titles))if(k!=="profile"&&title.toLowerCase().includes(term))results.append(link(title,()=>go(k)));
  if(term)results.append(link("Search records for “"+q.value+"”",()=>go("search",{q:q.value})));
 }
 q.oninput=draw;q.onkeydown=e=>{if(e.key==="Enter")results.querySelector("button")?.click()};
 dialog("Go to",q,results);draw();q.focus();
}
function status(){
 const m=live.monitor,a=m.until,paused=live.paused;
 const desc=paused?"Paused":live.status.state==="resting"?live.status.detail:cap(live.status.state);
 $("status").textContent=desc+(m.spend?" · $"+m.spend.spent.toFixed(2)+" of $"+m.spend.limit.toFixed(2):"")+(a.mode?" · until "+(a.kind||a.day||a.mode):"");$("status").dataset.running=!paused&&live.status.state==="running";
 $("pause").replaceChildren(icon(paused?"play":"pause"),txt(paused?"Resume":"Pause","pause-label"));
 $("pause").setAttribute("aria-label",paused?"Resume":"Pause");
 if($("turn"))$("turn").textContent=state.day!==null?"Historical record":m.current?m.current+" · "+m.seconds+"s":live.status.detail||desc;
}
let seq=0;
async function refresh(force=false){
 const request=++seq,stamp=generation;
 try{
  const info=await api("live");if(stamp!==generation||request!==seq)return;
  live=info;document.body.classList.toggle("view-only",live.view_only);status();
  if(!force&&state.section==="system"&&$("diagnostics"))$("diagnostics").replaceChildren(diagnostics());
  if(!force&&state.day!==null&&data&&revision&&state.day<live.finished_day)return;
  if(!force&&playback)return;
  const result=await read("overview",{compare:comparisonDay(state.day??live.last_day)});if(request!==seq||stamp!==generation)return;
  const key=JSON.stringify([result.day,result.done,result.events.at(-1)?.id,result.town,info.monitor.phase]);
  if(key===revision&&!force)return;
  $("error").hidden=true;
  if(revision&&state.day===null&&data) {
   const watched=listPref("watch"),alert=result.events.find(e=>e.id>(data.events.at(-1)?.id||0)&&important.has(e.kind)&&watched.some(n=>e.speaker===n||e.text.includes(n)));
   if(alert)toast(alert.speaker+" · "+alert.text.slice(0,140));
  }
  const fresh=!revision||data?.day!==result.day;
  revision=key;data=result;
  if(data.viewer!==state.viewer){state.viewer=data.viewer;nav()}
  if(speakerFilter&&!speakerFilter.includes(":")&&!person(speakerFilter))speakerFilter="";
  if(!state.viewer&&feedMode==="private")feedMode="all";
  const v=$("viewer");
  if(document.activeElement!==v||fresh){v.replaceChildren(new Option("Omniscient","*"),new Option("Public",""),...data.town.people.map(q=>new Option(q.name,q.name)));v.value=state.viewer}
  heading();status();
  if(state.day===null){
   const key=storeKey("seen"),prior=pref(key,live.finished_day);
   if(prior<live.finished_day&&!state.recap)state.recap=prior+1;
   save(key,live.finished_day);
  }
  if(fresh||force)await render(stamp);
  else if(state.section==="overview")updateOverview();
  else if(["map","resources","environment","households","residents","market"].includes(state.section)&&!$("page").contains(document.activeElement))await render(stamp);
  else if(data.done)toast("Day completed. Reopen this view to refresh the record.");
 }catch(e){if(stamp===generation){revision="";fail(e)}}
}
function comparisonDay(d){
 const mode=pref("compare","1");return mode==="custom"?Math.min(d,pref("customDay",0)):Math.max(0,d-(Number(mode)||1));
}

const important=new Set("warning illness death birth arrival law verdict trial theft election recall home built appeal pledge alliance ruling guests threat raid peace sudden".split(" "));
const labels={work:"Night report",agents_file:"Personal rule",food_count:"Food count",needs:"Urgent needs",day_off:"Day off",excused:"Order declined, to eat",thought:"Thought",thinking:"Thinking",truth:"Factual record",clerk:"Opening",vote:"Ballot",defiance:"Order declined",night_market:"Night market",supper:"Around the fire",evening:"Evening together",stall:"Stall",dice:"Game of dice",sudden:"Sudden event",deal:"Merchant",home:"Household",built:"Building finished",fire:"Cooking fire",tax:"Town tax",royal_pay:"The crown's pay",appeal:"Appeal to the town",guests:"Guests from another town",guest_talk:"A delegate speaks",threat:"Threat of war",raid:"Raid",peace:"Peace"};
function phaseRows(events){
 let phase=0,market=false;
 return events.map(e=>{
  if(e.kind==="night_market")market=true;
  const at=market;
  if(e.kind==="night_market"&&e.data?.open===false)market=false;
  if(["clerk","food_count","needs","day_off"].includes(e.kind))phase=Math.max(phase,1);
  if(["thought","deal","order","trade","refusal","theft","defiance","excused"].includes(e.kind))phase=Math.max(phase,2);
  if(["serving","work","night_market"].includes(e.kind))phase=Math.max(phase,3);
  if(["diary","chronicle","feeling","agents_file","evening","birth","home"].includes(e.kind))phase=4;
  if(Object.keys(data.phases).length)phase=Math.max(0,...phases.map((k,i)=>data.phases[k]<=e.id?i:0));
  return {...e,phase,market:at};
 });
}
function withThinking(events){
 // Each summary is saved just before what that person then did, so show the two together.
 const waiting=new Map(),used=new Set(),rows=events.map(e=>{
  if(e.kind==="thinking"){waiting.set(e.speaker,e);return e}
  const thought=waiting.get(e.speaker);if(!thought)return e;
  waiting.delete(e.speaker);used.add(thought.id);return {...e,thinking:thought.text,thinkingId:thought.id};
 });
 return rows.filter(e=>!used.has(e.id));
}
function eventText(e){
 if(e.kind!=="vote")return e.text;
 if(e.data&&typeof e.data==="object"&&!Array.isArray(e.data))return Object.entries(e.data).map(([k,v])=>cap(k)+" · "+v).join(", ")+" — "+e.text;
 return (Array.isArray(e.data)?e.data.map((v,i)=>"Plan "+(i+1)+" "+(v?"yes":"no")).join(", "):e.data)+" · "+e.text;
}
function workTable(e){
 // One line per person comes first, in the same order as the numbers. Then come the gifts to the store.
 const lines=e.text.split("\n"),gifts=lines.slice(e.data.length);
 const rows=e.data.map((r,i)=>{
  const rest=(lines[i]||"").slice(r.name.length+r.did.length+3).split(". Health ")[0];
  const [,work,got]=r.did.match(/^(?:chose to )?(.*?)(?: and got (.+))?$/);
  const gift=gifts.find(g=>g.startsWith(r.name+" gave "));
  return [el("strong","",r.name),div("",cap(work),got&&txt(" +"+got,"up"),gift&&div("sub",cap(gift.slice(r.name.length+1)).replace(" common store."," store"))),
   txt(cap(rest||r.ate+" food"),r.hunger_harm||r.weather_harm||r.sick_harm?"down":""),div("quantity",r.died?"Died":r.health+"/10",delta(r.change))];
 });
 const others=gifts.filter(g=>!e.data.some(r=>g.startsWith(r.name+" gave ")));
 return div("work-table",table(["Name","Work","Meal","Health"],rows),...others.map(g=>p(g)));
}
const eventBody=e=>e.kind==="work"&&Array.isArray(e.data)?workTable(e):p(eventText(e));
function related(e){
 const nearby=data.events.filter(v=>v.id!==e.id);
 const group=["law","count","result","proposal","vote","speech","clerk"];
 if(group.includes(e.kind))return nearby.filter(v=>group.includes(v.kind));
 if(["trial","accusation","verdict","theft","truth"].includes(e.kind))return nearby.filter(v=>["trial","accusation","verdict","theft","truth","vote"].includes(v.kind));
 return nearby.filter(v=>v.speaker===e.speaker||v.text.includes(e.speaker));
}
function inspect(e){
 const box=dialog(labels[e.kind]||cap(e.kind),txt("Day "+e.day+" · "+e.speaker+(e.private?" · Private":"")),eventBody(e));
 if(person(e.speaker))box.append(link("Open decisions",()=>profile(e.speaker,"choices")));
 if(e.day!==data.day){box.append(link("View this day",()=>jump(e.day)));return}
 const links=related(e);if(links.length)box.append(h("Related activity that day"),...links.map(a=>div("note",txt(a.speaker+" · "+cap(a.kind)),eventBody(a))));
}
function eventRow(e,archive=false,repeat=false){
 const resident=person(e.speaker),saved=listPref("saved").includes(e.id);
 const node=div("entry"+(repeat?" repeat":"")+(e.private?" private":""));node.dataset.id=e.id;
 const mark=ib("saved","Bookmark event",()=>{mark.classList.toggle("marked",toggle("saved",e.id));if(state.section==="saved")render(generation)});mark.classList.toggle("marked",saved);
 const open=btn(eventText(e),()=>inspect(e),"bodytext");
 const badge=txt((labels[e.kind]||cap(e.kind))+(e.private?" · Private":""),["warning","illness","death","theft","trial","threat","raid"].includes(e.kind)?"alert-tag":"sub");
 node.append(resident?portrait(resident,data.day):div("stamp",icon(e.kind==="law"?"laws":e.kind==="theft"?"justice":"town")),
 div("entry-copy",div("byline",resident?link(e.speaker,()=>quick(resident)):el("strong","",e.speaker),badge,txt("","push"),archive?dayLink(e.day):txt(e.at.slice(11,19),"time")),open),mark);
 if(e.kind==="work"&&Array.isArray(e.data)){
  open.textContent=e.data.length+" work reports · "+e.data.filter(r=>r.change<0).length+" residents lost health";
  node.children[1].append(workTable(e));
 }
 if(e.thinking)node.children[1].append(div("thinking",el("strong","","Thinking"),...e.thinking.split("\n\n").map(t=>p(t))));
 if(e.kind==="proposal"&&e.data)node.children[1].append(txt("Daily share · "+e.data.food_share+" food, "+e.data.timber_share+" timber · Tax "+(e.data.tax??0)+" of each wage"));
 return node;
}
function phaseJump(i){
 stopReplay();feedMode="all";speakerFilter="";drawFeed(true);
 const anchor=$("phase"+i);if(anchor)$("feed").scrollTop=anchor.offsetTop-$("feed").offsetTop;
 else toast("No visible entries in this phase.");
}
let feedMode=pref("feedMode","all"),speakerFilter="",replayIndex=null;
function stopReplay(){clearInterval(playback);playback=null;replayIndex=null}
function drawFeed(reset=false){
 const feed=$("feed");if(!feed)return;
 const old=feed.scrollTop,nearEnd=feed.scrollHeight-old-feed.clientHeight<48;
 const previous=Number(feed.dataset.last||0);
 const showThinking=feedMode==="thinking"||pref("thinking",true);
 const all=withThinking(phaseRows(data.events).slice(0,replayIndex??undefined)).map(e=>feedMode==="public"||!showThinking?{...e,thinking:""}:e).filter(e=>showThinking||e.kind!=="thinking");
 const controls=$("feedFilters");
 const filter=select("Activity filter",[["all","All activity"],["main","Important"],["talk","Conversations"],["choices","Decisions"],["thinking","Thinking"],["private","Private"],["public","Public"],["saved","Bookmarked"],["watch","Watchlist"]],feedMode,v=>{feedMode=v;save("feedMode",v);drawFeed(true)});
 const groups=Object.entries(data.community.movements||{}).map(([k])=>["group:"+k,k]);
 const voices=select("Resident or group",[["","Everyone"],...data.town.people.map(q=>[q.name,q.name]),...data.town.people.filter(q=>q.partner&&q.name<q.partner).map(q=>["home:"+q.name,q.name+" & "+q.partner]),...groups],speakerFilter,v=>{speakerFilter=v;drawFeed(true)});
 const thoughts=btn("Thinking",()=>{
  const reading=[...feed.querySelectorAll(".entry")].find(n=>n.getBoundingClientRect().bottom>feed.getBoundingClientRect().top+30),id=reading?.dataset.id;
  const place=reading?.getBoundingClientRect().top;
  save("thinking",!pref("thinking",true));drawFeed(true);
  const same=id&&feed.querySelector('.entry[data-id="'+id+'"]');      // keep the reader's place
  if(same?.offsetParent)feed.scrollTop+=same.getBoundingClientRect().top-place;
  $("thinkingSwitch").focus({preventScroll:true});
 },"switch","Thinking under each entry");
 thoughts.id="thinkingSwitch";thoughts.setAttribute("role","switch");thoughts.setAttribute("aria-checked",String(showThinking&&feedMode!=="public"));thoughts.disabled=feedMode==="thinking"||feedMode==="public";
 controls.replaceChildren(filter,voices,thoughts,ib(playback?"pause":"play",playback?"Stop replay":"Replay this day",()=>{
  if(playback){stopReplay();drawFeed(true);return}
  replayIndex=0;
  playback=setInterval(()=>{if(++replayIndex>=data.events.length)stopReplay();drawFeed(false)},pref("speed",1000));drawFeed(true);
 }));
 const mentions=(e,n)=>e.speaker===n||e.text.includes(n);
 const visible=all.filter(e=>{
  const f=speakerFilter;
  if(f.startsWith("home:")){const n=f.slice(5);if(!mentions(e,n)&&!mentions(e,person(n)?.partner))return false}
  else if(f.startsWith("group:")){if(!data.community.movements[f.slice(6)]?.some(n=>mentions(e,n)))return false}
  else if(f&&!mentions(e,f))return false;
  return feedMode==="all"||feedMode==="main"&&important.has(e.kind)||feedMode==="talk"&&["speech","guest_talk","whisper","clerk","proposal"].includes(e.kind)||feedMode==="choices"&&["thought","trade","vote","verdict","order","defiance","excused","proposal","pledge"].includes(e.kind)||feedMode==="thinking"&&(e.thinking||e.kind==="thinking")||feedMode==="private"&&(e.private||e.thinking)||feedMode==="public"&&!e.private||feedMode==="saved"&&listPref("saved").some(id=>id===e.id||id===e.thinkingId)||feedMode==="watch"&&listPref("watch").some(n=>mentions(e,n));
 });
 const nodes=[];let last;
 if(data.done&&data.headline&&replayIndex===null)nodes.push(div("headline",data.headline));
 const expanded=new Set([...feed.querySelectorAll("details[open]")].map(d=>d.dataset.group));
 for(let i=0;i<visible.length;i++){
  const e=visible[i];
  if(last?.phase!==e.phase||!!last?.market!==e.market){
   const sep=div("divider",e.market?"Night market":phases[e.phase]);
   if(last?.phase!==e.phase)sep.id="phase"+e.phase;
   nodes.push(sep);
  }
  if(["speech","vote","warning"].includes(e.kind)&&replayIndex===null){
   let end=i+1;
   while(visible[end]?.kind===e.kind&&visible[end].phase===e.phase&&visible[end].market===e.market)end++;
   if(end-i>=3){
    const label={speech:e.market?"Market talk":"Meeting discussion",vote:"Ballots",warning:"Warnings"}[e.kind];
    const group=more(label+" · "+(end-i),...visible.slice(i,end).map(v=>eventRow(v)));
    group.dataset.group=e.id;group.open=expanded.has(String(e.id));
    nodes.push(group);last=visible[end-1];i=end-1;continue;
   }
  }
  nodes.push(eventRow(e,false,last?.speaker===e.speaker&&last?.phase===e.phase));last=e;
 }
 feed.replaceChildren(...(nodes.length?nodes:[empty("No matching activity.")]));
 feed.dataset.last=all.at(-1)?.id??0;
 if(!reset&&!nearEnd&&!playback){feed.scrollTop=old;unread+=visible.filter(e=>e.id>previous).length}
 else{feed.scrollTop=reset&&!playback?0:feed.scrollHeight;unread=0}
 const jumpNew=$("new");
 jumpNew.hidden=!unread;jumpNew.textContent="↓ "+unread+" new events";
 feed.onscroll=()=>{if(feed.scrollTop+feed.clientHeight>=feed.scrollHeight-12){unread=0;jumpNew.hidden=true}};
}
function overview(){
 const grid=div("overview"),left=div("paper activity"),side=div("conditions");
 const feed=div("stream");feed.id="feed";feed.tabIndex=0;
 const filters=div("tools");filters.id="feedFilters";const turn=txt("","sub");turn.id="turn";
 const latest=btn("",()=>{feed.scrollTop=feed.scrollHeight;unread=0;latest.hidden=true},"primary");latest.id="new";latest.hidden=true;
 left.append(div("line",h("Town activity"),filters),feed,latest,div("foot",turn,link("Search archive",()=>go("search"))));
 side.id="conditions";grid.append(left,side);
 const ledger=div("");ledger.id="ledger";
 const drag=el("input","splitter");drag.type="range";drag.min=50;drag.max=72;drag.value=pref("split",63);drag.setAttribute("aria-label","Activity width");
 function resize(){grid.style.gridTemplateColumns="minmax(0,"+drag.value+"fr) minmax(290px,"+(100-drag.value)+"fr)"}
 drag.oninput=()=>{save("split",drag.value);resize()};resize();grid.append(drag);
 $("page").replaceChildren(grid,ledger);updateOverview();status();
}
function updateOverview(){
 const town=data.town,side=$("conditions");if(!side)return;
 const map=btn(settlement(data,()=>{},true),()=>go("map"),"mini-map","Open settlement");
 const foods=town.store.food??0;
 const rows=town.people.filter(q=>risk(q).length).map(q=>btn([q.name,txt(risk(q).join(" · "),"down")],()=>quick(q),"pair plain"));
 const law=town.law;
 side.replaceChildren(state.recap&&state.day===null?div("paper inset",link("Catch up since day "+state.recap,()=>{const start=state.recap;state.recap=null;go("timeline",{start})})):document.createDocumentFragment(),div("paper",map,div("figures",...[[town.people.length,"Adults"],[town.children.length,"Children"],[foods,"Store food"],[town.store.timber??0,"Timber"]].map(([v,l])=>div("",el("strong","",v),txt(l))))),
 div("paper inset",div("line",h("Conditions"),link("Resources",()=>go("resources"))),...(rows.length?rows:[p("No visible warnings.")]),
 div("rule",txt("GOVERNMENT","kicker"),link(law.title,()=>go("laws")),...(realmOf(town)?[txt("King · "+livingOf(town)(town.realm.king)),txt("Queen · "+livingOf(town)(town.realm.queen)),txt("Council · "+(town.realm.council.join(", ")||"empty"))]:[txt("Leader · "+livingOf(town)(law.leader)),txt("Election cycle · Day "+(data.day===0?1:(Math.floor(data.day/30)+1)*30))]))));
 drawFeed();$("ledger").replaceChildren(residentTable(true));
}
const namesOptions=()=>data.town.people.map(q=>[q.name,q.name]);
const realmOf=t=>t?.realm??null;
function rankOf(q){                      // what someone in power is called, or "" for everyone else
 const t=data?.town,r=realmOf(t);if(!q||!t)return "";
 return !r?(t.law?.leader===q.name?"Leader":""):r.king===q.name?"King":r.queen===q.name?"Queen":r.council.includes(q.name)?"Councillor":"";
}
const isLeader=q=>["Leader","King","Queen"].includes(rankOf(q));
const leaderTag=q=>rankOf(q)?txt(rankOf(q),isLeader(q)?"leader-tag":"leader-tag council-tag"):null;
const livingOf=t=>n=>n&&t.people.some(q=>q.name===n)?n:"nobody";
function court(t){
 const r=realmOf(t),alive=livingOf(t),held=Object.fromEntries(Object.values(t.law.posts??{}).map(([n,title])=>[cap(title),alive(n)]));
 return {King:alive(r.king),Queen:alive(r.queen),Council:r.council.join(", ")||"empty",...held,"Kingdom since":"Day "+r.since,"Who decides":"More than half of the council, unless the king or queen blocks it"};
}
function lawFields(t){                   // in a kingdom the leader and posts are shown as the court instead
 if(!realmOf(t))return t.law;
 const {leader,posts,...law}=t.law;
 return {...court(t),...law};
}
function quick(q){
 const d=dialog(q.name,div("person-intro",portrait(q,data.day),div("",leaderTag(q),h(cap(q.job)+", "+age(q)),p([q.mood,q.partner&&"Home with "+q.partner,...risk(q)].filter(Boolean).join(" · ")))),pairs({health:q.health+"/10",shelter:q.shelter?"Yes":"No",...q.items}),div("tools",btn("Full profile",()=>profile(q.name),"primary"),btn("Activity",()=>{d.close();speakerFilter=q.name;go("overview")})));d.classList.add("quick");
}
let sortKey="name",ascending=true,query="",viewCards=pref("cards",false);
function residentTable(brief=false){
 const t=data.town;
 const keys=["age",...pref("columns",["job","health","food","timber","coins","mood"]).filter(k=>k!=="age")];     // the age always shows
 const all=["job","health","food","timber","coins","herbs","tools","mood","shelter","faction"];
 const compare=select("Compare holdings",[["1","Yesterday"],["7","7 days ago"],["30","30 days ago"],["arrival","Arrival"],["custom","Custom day"]],pref("compare","1"),v=>{
  if(v==="custom"){
   const day=input("Comparison day","number",pref("customDay",0));day.max=data.day;day.min=0;
   dialog("Compare with day",day,btn("Apply",()=>{if(day.reportValidity()){save("customDay",+day.value);save("compare",v);$("modal").close();refresh(true)}}));return;
  }
  save("compare",v);refresh(true);
 });
 const change=btn("Columns",()=>{const choice=all.map(k=>{const c=input(k,"checkbox");c.checked=keys.includes(k);return row(cap(k),c)});
  dialog("Visible columns",...choice,btn("Apply",()=>{save("columns",all.filter((_,i)=>choice[i].querySelector("input").checked));$("modal").close();refresh(true)},"primary"))});
 const box=div("paper resident-ledger"),body=div("");
 const search=input("Filter residents","search",query);search.oninput=()=>{query=search.value;draw()};
 box.append(div("line",h("Residents"),div("tools",!brief&&search,txt("Compare"),compare,!brief&&change,!brief&&btn(viewCards?"Ledger":"Cards",()=>{viewCards=!viewCards;save("cards",viewCards);render(generation)}))),body);
 function value(q,k){return k==="age"?age(q):q.items?.[k]??q[k]}
 function draw(){
  const people=t.people.filter(q=>brief||[q.name,q.job,q.faction,q.mood,rankOf(q)].join(" ").toLowerCase().includes(query.toLowerCase())).sort((a,b)=>isLeader(b)-isLeader(a)||!!rankOf(b)-!!rankOf(a)||String(value(a,sortKey)).localeCompare(String(value(b,sortKey)),undefined,{numeric:true})*(ascending?1:-1));
  const rows=people.map(q=>{
   const base=pref("compare")==="arrival"?q.start_items:data.previous[q.name]?.items;
   const title=div("person-name-line",portrait(q,data.day),btn(q.name,()=>profile(q.name),"link"),leaderTag(q));
   return [title,...keys.map(k=>{
    const v=value(q,k);
    if(k==="health")return txt(q.health+"/10",q.health<7?"down":"");
    if(goods.includes(k))return div("quantity",num(v),base&&v!=null?delta(v-(base[k]??0)):null);
    return typeof v==="boolean"?v?"Yes":"No":cap(v);
   }),ib("watch","Quick view",()=>quick(q))];
  });
  const cards=!brief&&viewCards;
  body.replaceChildren(!people.length?empty("No matching residents."):cards?div("cards",people.map((q,i)=>div("inset",rows[i][0],pairs(Object.fromEntries(keys.map((k,j)=>[k,rows[i][j+1]]))),rows[i].at(-1)))):table([...["name",...keys].map(k=>btn(cap(k)+(sortKey===k?ascending?" ↑":" ↓":""),()=>{ascending=sortKey===k?!ascending:true;sortKey=k;draw()},"plain")),""],rows));
 }
 draw();return box;
}


function details(obj){
 if(obj==null)return txt("—");
 if(typeof obj!=="object")return String(obj);
 if(Array.isArray(obj)&&obj.every(v=>typeof v!=="object"))return obj.join(", ")||"—";
 const entries=Object.entries(obj);
 return entries.length?div("pairs",entries.map(([k,v])=>typeof v==="object"&&v!==null&&!Array.isArray(v)?more(cap(v.title||v.name||k),details(v)):div("pair",txt(cap(k)),div("",details(v))))):empty();
}
async function biography(){
 const n=state.name,tab=state.tab,b=await read("profile",{name:n,limit:500}),q=b.person;
 const watching=listPref("watch").includes(n);
 const watch=btn(watching?"Watching":"Watch",()=>{watch.textContent=toggle("watch",n)?"Watching":"Watch"});
 const intro=div("person-intro",portrait(q,b.last_seen),div("",b.alive&&leaderTag(q),h(cap(q.job)+" · "+age(q,b.last_seen)),p([b.alive?"Arrived day "+q.arrived:"Last known record",q.partner,q.faction,q.mood,...risk(q)].filter(Boolean).join(" · "))),watch);
 const tabs=div("tools tabs",...Object.entries({overview:"Overview",mind:"Mind",choices:"Choices",society:"Society",diary:"Diary",rules:"AGENTS.md",history:"Activity"}).map(([k,label])=>{
  const a=btn(label,()=>profile(n,k),tab===k?"active":"plain");a.dataset.tab=k;return a;
 }));
 const body=div("inset");body.id="bio-body";
 if(b.as_of!==data.day)body.append(txt("Inner life last recorded through day "+b.as_of));
 if(tab==="overview"){
  body.append(pairs({health:q.health+"/10",shelter:q.shelter?"Yes":"No",...q.items}));
  if(q.instructions)body.append(h("Personal rules"),...q.instructions.map(p));
  if(b.psychology)body.append(h("Goals"),...b.psychology.mind.goals.map(g=>p(g.title+" · "+g.progress+"%")));
  body.append(h("Recent activity"),...b.entries.slice(0,5).map(e=>eventRow(e,true)));
 }else if(["mind","choices","society"].includes(tab)){
  if(state.viewer!=="*"&&state.viewer!==n)body.append(empty("Private to "+n+"."));
  else renderMind(body,b,tab,profile,jump);
 }else{
  if(tab==="rules"&&q.instructions)body.append(h("Current instructions"),...q.instructions.map(p),h("Changes"));
  const entries=b.entries.filter(e=>tab==="history"||e.kind===(tab==="rules"?"agents_file":"diary"));
  body.append(...(entries.length?entries.map(e=>eventRow(e,true)):[empty("No visible entries.")]),link("Search the full archive",()=>go("search",{speaker:n,kind:tab==="history"?"":tab==="rules"?"agents_file":"diary"})));
 }
 return div("paper",intro,tabs,body);
}
function pastTownsfolk({people:past,total}){
 const list=div("inset",...past.map(q=>div("past-person",link(q.name,()=>profile(q.name)),txt(cap(q.job)+" · day "+q.arrived+" to "+q.day),p(q.fate==="banished"?"Banished"+(q.cause?". "+q.cause:""):"Died of "+q.cause),more("Last days",...q.last_days.map(d=>p("Day "+d.day+". "+d.text))))),!past.length&&empty("Nobody has died or been banished."),total>past.length&&p("Showing the latest "+past.length+"."));
 list.hidden=!pref("past",false);
 const label=()=>(list.hidden?"Show":"Hide")+" past townsfolk ("+total+")";
 const button=btn(label(),()=>{list.hidden=!list.hidden;save("past",!list.hidden);button.textContent=label();button.setAttribute("aria-expanded",String(!list.hidden))});
 button.id="past-toggle";button.setAttribute("aria-expanded",String(!list.hidden));
 return el("section","paper",button,list);
}
async function nightMarket(){
 const m=await read("market");
 const tonight=data.day>0&&data.day%3===0&&!data.done&&m.day!==data.day,next=tonight?data.day:(Math.floor(data.day/3)+1)*3;
 if(!m.day)return empty("No night market yet. They are held every 3rd evening, and the first is on day 3.");
 const public_=m.rows.filter(e=>!e.private),stalls=public_.filter(e=>e.kind==="stall");
 const sold=public_.filter(e=>["trade","pledge"].includes(e.kind)),talk=public_.filter(e=>["speech","refusal"].includes(e.kind)),games=public_.filter(e=>e.kind==="dice");
 const pick=select("Market night",m.days.map(d=>[d,"Day "+d]).reverse(),m.day,d=>go("market",{day:d}));
 const card=e=>div("inset stall",div("person-name-line",person(e.speaker)?portrait(person(e.speaker),data.day):null,person(e.speaker)?link(e.speaker,()=>profile(e.speaker)):el("strong","",e.speaker)),
  el("strong","stall-goods",cap(e.data.goods)),txt(e.data.price+" · "+(e.data.left===1?"one buyer":"up to "+e.data.left+" buyers")),p(e.data.speech));
 return div("",el("section","paper market-night",div("line",h(m.open?"Open now, day "+m.day:"Day "+m.day),pick),div("figures market-figures",...[[stalls.length,stalls.length===1?"Stall":"Stalls"],[sold.length,sold.length===1?"Sale":"Sales"],[tonight?"Tonight":"Day "+next,"Next market"]].map(([v,l])=>div("",el("strong","",v),txt(l)))),
   stalls.length?div("cards",stalls.map(card)):empty(m.open?"Nobody has put out a stall yet.":"Nobody put out a stall.")),
  panel("Sold",...(sold.length?sold.map(e=>eventRow(e)):[empty("Nothing was sold.")])),
  ...(games.length?[panel("Dice",...games.map(e=>eventRow(e)))]:[]),
  panel("Haggling and talk",...(talk.length?talk.map(e=>eventRow(e)):[empty("Nobody stopped to talk.")])));
}
async function homes(){
 const past=await read("households");
 const seen=new Set(),rows=[];
 for(const q of data.town.people){
  if(seen.has(q.name))continue;
  const family=[q,person(q.partner)].filter(Boolean);family.forEach(q=>seen.add(q.name));
  const kids=data.town.children.filter(c=>c.parents.some(n=>family.some(r=>r.name===n)));
  rows.push(div("inset",family.map(q=>div("person-name-line",portrait(q,data.day),link(q.name,()=>profile(q.name)),txt(cap(q.job)))),p(family.some(q=>q.shelter)?"Sheltered":"No shelter"),...kids.map(c=>p(c.name+" · child"))));
 }
 const shared=(data.town.fires||[]).map(f=>f.members.filter(n=>person(n))).filter(m=>m.length>1),given=n=>(data.town.fires||[]).find(f=>f.members.includes(n))?.given?.[n]||0;
 const cooks=shared.map(m=>div("inset",...m.map(n=>div("person-name-line",portrait(person(n),data.day),link(n,()=>profile(n)),txt(given(n)+" timber put in"))),p("One fire, 2 timber a night in all")));
 return div("",div("paper cards",rows),panel("Shared cooking fires",cooks.length?div("cards",cooks):empty("Everyone cooks alone. Up to four people may share one fire, which burns 2 timber a night in all.")),pastTownsfolk(past));
}
function relationships(){
 const t=data.town,names=namesOptions(),box=div("graph"),compare=div("inset"),positions=new Map();
 let mode="Graph",focus="",threshold=0,zoom=1,x=340,y=215;
 const labels={ties:["Trust","Grudges"],bonds:["Trust","Resentment"],close:["Affection","Loyalty"],groups:["Faction","Pact"]};
 const layer=select("Connection",Object.keys(labels),graphLayer,v=>{graphLayer=v;draw()},"graph-layer");
 function draw(){
  const names=t.people.map(q=>q.name);
  if(mode==="Matrix"){
   box.replaceChildren(table(["From / to",...names],t.people.map(q=>[q.name,...names.map(n=>q.name===n?"·":graphLayer==="ties"?q.ties?.[n]?.[0]:graphLayer==="groups"?[q.faction&&q.faction===person(n).faction?"Faction":"",t.alliances?.[[q.name,n].sort().join("|")]].filter(Boolean).join(" "):q.connections?.[n]&& (graphLayer==="close"?[q.connections[n][1],q.connections[n][3]]:[q.connections[n][0],q.connections[n][2]]).join(" / "))])));return;
  }
  const g=relationshipGraph(t,{layer:graphLayer,labels:labels[graphLayer],positions,focus,threshold,onSelectPerson:n=>profile(n,"society")});
  box.replaceChildren(g);const svg=g.querySelector("svg");if(!svg)return;
  function frame(){svg.setAttribute("viewBox",[x-340/zoom,y-215/zoom,680/zoom,430/zoom].join(" "))}
  frame();
  svg.onpointerdown=e=>{
   const n=e.target.closest("[data-person]")?.dataset.person,origin=svg.getScreenCTM().inverse(),point=e=>new DOMPoint(e.clientX,e.clientY).matrixTransform(origin),a=point(e),sx=x,sy=y;
   let moved=false;
   svg.onpointermove=f=>{
    if(!f.buttons)return;const b=point(f);if(!moved&&Math.hypot(b.x-a.x,b.y-a.y)<4)return;
    moved=true;svg.setPointerCapture(f.pointerId);
    if(n){positions.set(n,{x:b.x,y:b.y,angle:Math.atan2(b.y-215,b.x-340)});svg.querySelector('[data-person].dragging')?.classList.remove("dragging");e.target.closest("[data-person]").setAttribute("transform","translate("+(b.x-a.x)+" "+(b.y-a.y)+")")}
    else{x=sx+a.x-b.x;y=sy+a.y-b.y;frame()}
   };
   svg.onpointerup=svg.onpointercancel=()=>{svg.onpointermove=null;if(moved)draw()};
  };
 }
 const a=select("From",names,names[0]?.[0],pair),b=select("To",names,names[1]?.[0],pair);
 function pair(){
  const sides=[person(a.value),person(b.value)];compare.replaceChildren(...sides.map((q,i)=>{
   const n=sides[1-i]?.name;if(!n||!q)return empty();
   const v=q.connections?.[n];return div("",h(q.name+" → "+n),v?pairs(Object.fromEntries(["Trust","Affection","Resentment","Loyalty"].map((k,j)=>[k,v[j]]))):txt("No visible bond"),p(q.ties?.[n]?.[1]||""));
  }),link("Shared mentions today",()=>dialog("Shared activity",...data.events.filter(e=>sides.every(q=>q&&(q.name===e.speaker||e.text.includes(q.name)))).map(e=>eventRow(e,true)))));
 }
 draw();pair();
 return div("",panel("Connections",div("tools inset",layer,select("Display",["Graph","Matrix"],mode,v=>{mode=v;draw()}),select("Focus",[["","Everyone"],...names],"",v=>{focus=v;draw()}),select("Strength",[["0","All strengths"],["2","2+"],["4","4+"]],0,v=>{threshold=+v;draw()}),btn("−",()=>{zoom=Math.max(.6,zoom/1.25);draw()}),btn("+",()=>{zoom=Math.min(4,zoom*1.25);draw()}),btn("Reset",()=>{x=340;y=215;zoom=1;positions.clear();draw()})),box),panel("Compare residents",div("tools inset",a,b),compare));
}
function building(b){
 const helped=Object.entries(b.by).map(([n,[wood,help]])=>n+" ("+[wood&&wood+" timber",help&&help+" help"].filter(Boolean).join(", ")+")").join(", ");
 const now=b.days_left!=null?"Standing, "+b.days_left+" days left":b.timber!=null?"Being built: "+b.timber+" of "+b.timber_needed+" timber, "+b.help+" of "+b.help_needed+" help":"Not started";
 return div("inset",el("strong","",cap(b.name)),p(now),p(cap(b.why)+"."),helped?p("Helped by "+helped):null);
}
function otherTowns(a){
 const v=a?.visit,signed=n=>(n>0?"+":"")+n;
 const here=v&&panel("Guests from "+v.from,div("inset",p(v.guests.map(g=>g.name+" is "+g.manner).join(". ")+"."),p("They came "+(v.purpose.startsWith("to ")?"":"for this: ")+v.purpose+".")),
  pairs({"Here until":"Day "+v.until,"Gift they brought":Object.entries(v.gift).map(([k,n])=>n+" "+k).join(", ")||"none","Suppers given":v.fed+" of "+v.days+" days","Place at a fire":v.warmed+" of "+v.days+" days","Robbed":v.stolen?v.stolen+" times":"no"}));
 const cards=(a?.towns??[]).map(o=>div("inset",el("strong","",o.name),p("Sees this town as "+o.word+" ("+signed(o.standing)+", from -10 to +10)."),
  o.war?p("Threatens war. "+(o.war.raids?o.war.raids+" of 3 raids so far, the next":"The first raid can come")+" from day "+o.war.next+", unless it is paid "+o.war.tribute+" food, timber or coins."):null,
  o.history.length?more("What changed its mind",el("ul","",o.history.toReversed().map(c=>el("li","",dayLink(c.day),txt(" "+signed(c.before)+" to "+signed(c.after)+": "+c.why.join(", ")))))):null));
 return div("",here,panel("How other towns see this one",cards.length?div("cards",cards):empty("No other town has sent anyone yet. An announcement can bring delegates, for example: Two delegates from Highmere will visit tomorrow for two days.")));
}
function summary(k){
 const t=data.town,s=data.community;
 if(k==="abroad")return otherTowns(t.abroad);
 if(k==="laws")return panel(t.law.title,details(lawFields(t)),more("Compare with day "+comparisonDay(data.day),details(data.previous_realm?.realm?lawFields({law:data.previous_law,...data.previous_realm}):data.previous_law)));
 const fields={resources:{common_store:t.store,food_made:t.food_made,"Town coins":t.store.coins??0,"Tax from each day's wage":(t.law.tax??0)+" of 2 coins",...(t.law.tax==null?{}:{"Town coins pay for":s.spending||"town buildings"}),treasury:s.treasury},environment:{weather:t.weather,fields:t.fields,...t.environment,land:s.land},contracts:s.contracts?.map(({id,left,origin,pay,...c})=>({title:c.by+" → "+c.to,...c,...(pay?{pay:Object.entries(pay).map(([k,n])=>n+" "+k).join(", ")||"nothing"}:{left})})),institutions:{discoveries:s.discoveries,customs:s.customs},factions:{movements:s.movements,alliances:t.alliances},elections:realmOf(t)?{...court(t),Elections:"None while the kingdom lasts"}:{method:t.law.method??"majority",leader:t.law.leader,council:t.law.council,posts:t.law.posts}};
 if(k==="institutions"&&s.buildings)return div("",panel("Town buildings",div("cards",s.buildings.map(building))),panel("Day "+data.scope,details(fields[k])));
 if(fields[k])return panel("Day "+data.scope,details(fields[k]));
}
async function archive(k){
 const q=state.params,offset=+q.get("offset")||0,saved=k==="saved",params=Object.fromEntries(["q","speaker","kind","start","offset"].map(key=>[key,q.get(key)||""]));
 const ids=listPref("saved");if(saved&&!ids.length)return empty("Use the ribbon beside an event to save it here.");
 if(saved)params.ids=ids.join(",");
 const {rows}=await read(saved?"search":k,params);
 const change=extra=>go(k,{...params,offset:0,...extra});
 const term=input("Words or speaker","search",params.q),kind=input("Event type","text",params.kind),start=input("First day","number",params.start);start.min=0;start.max=data.day;
 const speaker=select("Speaker",[["","All speakers"],...namesOptions()],params.speaker,()=>{});
 const submit=()=>change({q:term.value,speaker:speaker.value,kind:kind.value,start:start.value});
 for(const i of [term,kind,start])i.onkeydown=e=>{if(e.key==="Enter")submit()};
 const filters=div("tools inset",term,speaker,kind,start,btn("Filter",submit,"primary"),btn("Clear",()=>go(k)));
 const body=panel(saved?"Saved events":"Records through day "+data.day,!saved&&filters);
 for(const e of rows.slice(0,100)){
  const item=eventRow(e,true);body.append(k==="justice"&&e.kind==="truth"?more("Reveal factual record · Day "+e.day,item):item);
 }
 if(!rows.length)body.append(empty("No matching records."));
 body.append(div("tools inset",offset>0&&btn("Newer",()=>change({offset:offset-100})),rows.length>100&&btn("Older",()=>change({offset:offset+100}))));
 return div("",summary(k),body);
}

async function statistics(){
 const start=Math.min(data.day,Math.max(0,+state.params.get("start")||0));
 const {series,markers}=await read("statistics",{start});
 const area=div("inset"),who=select("Subject",[["","Common store"],...namesOptions()],"",draw),metric=select("Measure",[...goods,"health","population",...Object.keys(data.town.environment||{})],"food",draw);
 const from=input("First day","number",start);from.min=0;from.max=data.day;
 function draw(){
  const k=metric.value,n=who.value;
  const pts=series.map(s=>[s.day,k==="population"?Object.keys(s.people).length:s.resources?.[k]??(n?s.people[n]:s.store)?.[k]]).filter(a=>Number.isFinite(a[1]));
  area.replaceChildren();if(!pts.length){area.append(empty("No visible values for this selection."));return}
  const max=Math.max(1,...pts.map(a=>a[1])),x=d=>50+700*(d-start)/Math.max(1,data.day-start),y=v=>215-v*190/max;
  const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");svg.setAttribute("viewBox","0 0 800 255");
  function add(tag,attrs,text=""){const node=document.createElementNS(svg.namespaceURI,tag);for(const [k,v] of Object.entries(attrs))node.setAttribute(k,v);node.textContent=text;svg.append(node);return node}
  for(const v of [0,max/2,max]){add("line",{x1:45,x2:760,y1:y(v),y2:y(v),stroke:"var(--border)"});add("text",{x:2,y:y(v)+4,fill:"currentColor"},v)}
  add("polyline",{points:pts.map(([d,v])=>[x(d),y(v)].join(",")).join(" "),fill:"none",stroke:"var(--accent)","stroke-width":2});
  const days=new Set(markers.map(e=>e.day));
  for(const [d,v] of pts){
   const dot=add("circle",{cx:x(d),cy:y(v),r:days.has(d)?4:2,fill:days.has(d)?"var(--warn)":"var(--accent)"});
   dot.onclick=()=>jump(d);const tip=document.createElementNS(svg.namespaceURI,"title");tip.textContent="Day "+d+" · "+v;dot.append(tip);
  }
  area.append(h(cap(k)+" · "+pts.at(-1)[1]),svg,div("line",dayLink(start),txt("Ochre marks days with timeline events"),dayLink(data.day)),more("Daily figures",table(["Day",cap(k),"Events"],pts.reverse().map(([d,v])=>[dayLink(d),v,markers.filter(e=>e.day===d).map(e=>cap(e.kind)).join(", ")]))));
 }
 draw();return panel("Daily records",div("tools inset",who,metric,from,btn("Apply",()=>from.reportValidity()&&go("statistics",{start:from.value}))),area);
}
function diagnostics(){
 const m=live.monitor;
 return pairs({model:live.model,database:live.file,size:(live.bytes/1048576).toFixed(2)+" MB",phase:m.phase,turns:m.turns,failures:m.failures,latency:m.latency+" s",tokens:m.tokens||"Unavailable",...(m.spend?{spent:"$"+m.spend.spent.toFixed(4)+" of $"+m.spend.limit.toFixed(2)+" · "+m.spend.calls+" questions"}:{}),...(m.thinking_problem?{thinking:"Cannot be shown: "+m.thinking_problem}:{}),backup:live.backup.error||live.backup.last||"None yet"});
}
function system(){
 const stats=div("",diagnostics());stats.id="diagnostics";
 const box=panel("Display",...["dark","compact","reading"].map((key,i)=>{
  const c=input(key,"checkbox");c.checked=pref(key,false);c.onchange=()=>{save(key,c.checked);settings()};return row(["Dark mode","Compact spacing","Reading mode"][i],c);
 }),row("Day replay",select("Replay speed",[[2000,"½×"],[1000,"1×"],[500,"2×"],[250,"4×"]],pref("speed",1000),v=>save("speed",+v))));
 const dump=btn("Export visible day",()=>{
  const a=el("a");a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));a.download="town-day-"+data.day+".json";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
 });
 const classic=el("a","","Classic interface");classic.href="/classic";
 const phone=live.phone==null?[]:[panel("On your phone",live.phone?div("inset",p("Open this on a phone on the same Wi-Fi. It can look, post announcements and set off sudden events, but not pause or change anything else."),txt(live.phone,"phone-link")):p("No home network found. Join Wi-Fi, or turn off the VPN."))];
 return div("",...phone,box,panel("Live simulation",stats,live.view_only?div("tools inset",dump):div("tools inset",dump,classic)),panel("Keyboard",pairs({search:"Ctrl / ⌘ K",previous_day:"[",next_day:"]",close:"Esc"})));
}
async function render(stamp){
 let page;const k=state.section;
 if(k==="overview"){overview();return}
 if(k==="residents")page=residentTable();
 else if(k==="profile"){
  try{page=await biography()}catch(e){
   if(e.message!=="Not found.")throw e;
   page=empty("No record for this resident on or before day "+data.day+".");
  }
 }
 else if(k==="households")page=await homes();
 else if(k==="market")page=await nightMarket();
 else if(k==="relations")page=relationships();
 else if(k==="map")page=div("paper",settlement(data,o=>o.p?dialog(o.name,...o.home.map(q=>link(q.name,()=>profile(q.name)))):go(o.name==="Common store"?"resources":"institutions")),div("inset",txt("Illustrated settlement · Buildings represent households and projects. Select a roof for details.")));
 else if(k==="statistics")page=await statistics();
 else if(k==="system")page=system();
 else if(["resources","environment"].includes(k))page=summary(k);
 else page=await archive(k);
 if(stamp===generation)$("page").replaceChildren(page);
}
for(const [id,key,fn] of [["menu","menu",menu],["palette","search",palette],["notice","edit",notice]]){
 $(id).replaceChildren(icon(key));$(id).onclick=()=>data&&fn();
}
$("pause").onclick=()=>live&&command(live.paused?"resume":"pause");
$("run").onclick=$("status").onclick=()=>data&&!live.view_only&&controls();
$("viewer").onchange=e=>{const viewer=e.target.value;save("viewer",viewer);go(state.section,{...Object.fromEntries(state.params),viewer})};
window.onhashchange=route;
window.addEventListener("keydown",e=>{
 if(!data||e.target.matches("input,select,textarea"))return;
 if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="k"){e.preventDefault();palette()}
 if($("modal").open)return;
 if(e.key==="Escape")document.body.classList.remove("show-nav");
 if(e.key==="["&&data.day>0)dayChange(data.day-1);
 if(e.key==="]"&&data.day<live.last_day)dayChange(data.day+1);
});
let touch;
$("heading").ontouchstart=e=>touch=e.touches[0];
$("heading").ontouchend=e=>{
 const t=e.changedTouches[0];if(!touch||!data||Math.abs(t.clientY-touch.clientY)>40)return;
 const dx=t.clientX-touch.clientX;if(Math.abs(dx)>70)dayChange(Math.max(0,Math.min(live.last_day,data.day-Math.sign(dx))));
};
settings();route();setInterval(()=>{if(!document.hidden)refresh()},2000);
