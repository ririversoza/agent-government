// Original pen-and-wash symbols. Only numeric coordinates and fixed palette values enter SVG markup.
const ns="http://www.w3.org/2000/svg";
function svg(box,markup) {
  const root=document.createElementNS(ns,"svg");
  root.setAttribute("viewBox",box);
  root.setAttribute("aria-hidden","true");
  root.innerHTML=markup;
  return root;
}
function seed(name){
  let n=91;
  for(const c of name) n=(Math.imul(n,31)+c.codePointAt(0))>>>0;
  return n;
}
const paths={
  town:"M3 10 12 3l9 7M5 9v11h14V9M10 20v-7h4v7",
  residents:"M16 20v-3a5 5 0 0 0-5-5H8a5 5 0 0 0-5 5v3M9 9a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7M16 4q6 3 0 6M18 13q4 1 3 7",
  map:"M2 6 9 3l6 3 7-3v15l-7 3-6-3-7 3zM9 3v15m6-12v15",
  relations:"M12 8v4m-7 4v-4h14v4M9 2h6v6H9zM2 16h6v6H2zM16 16h6v6h-6z",
  laws:"M2 8 12 2l10 6H2M5 11v7m5-7v7m4-7v7m5-7v7M2 21h20",
  justice:"M12 3v17m-5 1h10M3 7l9-2 9 2M5 7l-4 8q4 4 8 0zM19 7l-4 8q4 4 8 0z",
  elections:"M5 12H2v9h20v-9h-3M5 15h14M6 3h12v12H6zM9 8l2 2 4-4",
  resources:"M3 7l9-5 9 5v10l-9 5-9-5zM3 7l9 5 9-5m-9 5v10M7 5l9 5",
  timeline:"M3 4v6h6M3 10a9 9 0 1 1 1 7M12 7v5l4 2",
  statistics:"M3 3v18h18M7 16v-4m6 4V5m6 11V9",
  search:"M10 18a8 8 0 1 0 0-16 8 8 0 0 0 0 16M16 16l6 6",
  system:"M3 6h18M3 12h18M3 18h18M7 3v6m9 0v6m-8 0v6",
  saved:"M6 3h12v18l-6-5-6 5z",menu:"M3 6h18M3 12h18M3 18h18",
  edit:"M4 16 17 3l4 4L8 20l-5 1zM14 6l4 4",pause:"M8 5v14M16 5v14",
  play:"M6 4l14 8-14 8z",next:"m9 5 7 7-7 7",prev:"m15 5-7 7 7 7",close:"M5 5l14 14M19 5 5 19",
  market:"M3 9h18M4 9l2-5h12l2 5M5 9v12M19 9v12M5 15h14M9 9q0 3 3 3t3-3",
  contracts:"M5 3h14v18H5zM9 8h6m-6 4h6m-6 4h3",factions:"M5 22V3q4-3 9 0t7 0v11q-3 3-7 0t-9 0",
  abroad:"M4 21V3M4 4h13l-3 4 3 4H4M9 21v-4h11v4",
  institutions:"M2 21h20M4 21V8l8-5 8 5v13M9 21v-7h6v7M3 10h18",
  environment:"M2 20 10 5l4 7 3-5 6 13zM7 11l3 2 3-2",households:"M2 12 8 5l6 7M4 10v10h8V10M12 7l4-4 6 7m-2-2v12h-5",
  watch:"M2 12Q12-3 22 12 12 27 2 12ZM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0"
};
export function icon(k){
  const el=svg("0 0 24 24",'<path d="'+paths[k]+'"/>');
  el.setAttribute("class","ico");return el;
}
export function portrait(p,day){
  const n=seed(p.name),age=(p.start_age??25)+Math.floor((day-p.arrived)/10);
  const skin=["#ebc199","#b87d59","#d9a077","#935b42","#e5b18a"][n%5];
  const hair=age>60?"#a59d8b":["#433126","#6b4431","#262a27","#aa673c","#594338"][(n>>5&15)%5];
  const coat=({doctor:"#456560",builder:"#985036",farmer:"#6c6a3f",hunter:"#394c58"})[p.job]||"#505653";
  const long=n%3===1, beard=n%4===0, curl=n%2;
  const face=p.mood==="anger"||p.mood==="sadness"||p.health<6?41:46;
  const el=svg("0 0 64 66",`<rect width="64" height="66" fill="#dfd7c6"/>
    <g stroke="#473730" stroke-width="1.1" stroke-linejoin="round">
    <path fill="${hair}" d="M13 31Q8 4 32 4Q53 4 51 34L${long?'56 58H9':'48 43H17'}Z"/>
    <path fill="${skin}" d="M24 39v12L7 61v8h48v-8L40 50V39"/>
    <path fill="${coat}" d="M0 68q2-13 22-18l10 10 10-10q20 5 22 18"/>
    <path fill="#efe3c9" d="M18 52l5-4 9 11-8 5zM46 52l-5-4-9 11 8 5z"/>
    <path fill="${skin}" d="M16 25Q20 7 34 9Q51 11 48 26Q55 22 51 33L47 36Q43 49 33 50Q22 49 17 36Q11 35 12 27Q13 24 16 25"/>
    <path fill="${hair}" d="${curl?'M15 31Q6 18 16 12Q18 1 30 5Q39 0 45 8Q55 9 49 31L44 19Q35 23 30 15Q26 24 19 21Z':'M15 32Q10 3 32 4Q53 3 49 31L44 22Q33 20 25 13Q24 20 18 24Z'}"/>
    <path fill="none" d="M21 27l7-1m9 0 6 1M32 29l-2 7 4 1"/>
    <path fill="#412d25" d="M24 29v3m15-3v3" stroke-width="2.5"/>
    ${beard?'<path d="M17 33Q22 42 32 39Q42 41 47 33Q44 51 32 52Q19 50 17 33" fill="'+hair+'"/>':''}
    <path d="M27 42Q32 ${face} 37 42" fill="none"/>
    ${age>=45?'<path d="M21 34l4 1m14 0 4-1M27 38l-2 3" opacity=".4"/>':''}
    </g>`);
  el.setAttribute("class","portrait");return el;
}
function house(x,y,i,built,broken){
  const roof=broken?"#84735c":["#955332","#77654e","#66504a","#ad693e"][i%4];
  return `<g transform="translate(${x} ${y})" stroke="#514734" stroke-linejoin="round" stroke-width="1.5">
    <ellipse rx="49" ry="11" fill="#5c5b3a" opacity=".23" stroke="none"/>
    <path d="M-31-27l29-6v35l-29-5" fill="#f2dcb4"/>
    <path d="M-2-33l35-4V-6L-2 2" fill="#b39972"/>
    <path d="M-32-26l16-23 16 20v3l-32 3Z" fill="#e2c390"/>
    <path d="M-16-49l35-4 19 21-38 6z" fill="${roof}"/>
    <path d="M-37-23l21-26L2-24M7-46v-14l6-1v14" fill="${roof}"/>
    <path d="M-21-2v-15h8v16m22-22v8l6-1v-8zm14-2v8l5-1v-8z" fill="#504532"/>
    <path d="M-13-45l34-4m-30 9 34-4m-30 9 34-4m-30 9 34-4" stroke="#3e3328" stroke-width=".8" opacity=".5"/>
    ${built?'':'<path d="M-36-6L-22-26M-28-5l14-20M-33-14l13 2" stroke-width="2"/>'}
    ${broken?'<path d="M5-47l9 6-5 5 15 3" fill="none"/>':''}</g>`;
}
function nightMarket(stalls){
  // Strings of lanterns and one lit booth for each stall, on the open ground south of the crossroads.
  let out='<g pointer-events="none"><g stroke="#2e2219" stroke-width="2.5" fill="none"><path d="M476 446Q512 478 548 446T620 446M476 446v112M548 446v30M620 446v112"/></g>';
  for(let i=0;i<10;i++){
    const t=(i%5+.5)/5,x=(i<5?476:548)+t*72,y=446+(i<5?1:-1)*64*t*(1-t);
    out+=`<g transform="translate(${x} ${y})"><circle cy="7" r="17" fill="#ffc865" opacity=".25"/><ellipse cy="7" rx="5" ry="6.5" fill="${i%3?"#ffcf70":"#f08a4b"}" stroke="#8a4b1f"/></g>`;
  }
  for(let i=0;i<Math.min(stalls,8);i++){
    out+=`<g transform="translate(${484+i%4*34} ${i<4?496:538}) scale(.6)" stroke="#4a3524" stroke-width="1.5" stroke-linejoin="round"><ellipse cx="22" cy="18" rx="36" ry="24" fill="#ffc865" opacity=".28" stroke="none"/>
      <path d="M0 0v34M44 0v34"/><path d="M-2 18h48v14h-48z" fill="#a9743f"/><path d="M-6 2 4-16h36l10 18z" fill="${["#bb643a","#4f7a6a","#c79a3d","#7a5a78"][i%4]}"/><path d="M8 18v-5h8v5m6 0v-7h7v7" fill="#f3dca6"/></g>`;
  }
  return out+"</g>";
}
export function settlement(data,open,small=false){
  const t=data.town,s=data.community,r=t.environment||s.resources||{};
  const cold=t.weather==="frost"||data.season==="winter", dry=t.weather==="drought";
  const sky=cold?"#dfe6df":dry?"#e1c993":"#e4dec5", hill=cold?"#b7c8bf":"#a7ad7e", soil=cold?"#e5e6d9":dry?"#dfc285":"#c4c698";
  let body=`<rect width="960" height="570" fill="${sky}"/><circle cx="730" cy="76" r="38" fill="#f7edd1"/>
  <path d="M0 138L93 63 150 97 220 37 330 123 487 43 652 130 856 49 960 111V350H0" fill="${hill}" stroke="#788371"/>
  <path d="M196 61l24-24 37 29-25-8-7 9-9-12zm255 1 36-19 33 18-19-3-10 6-10-11z" fill="#f4eedb"/>
  <path d="M0 144Q140 85 280 135T565 128T960 138V570H0" fill="${soil}" stroke="#8c9275"/>
  <path d="M-50 278Q176 150 412 225T1000 167M-30 424Q140 352 415 397T990 356" fill="none" stroke="#95976c" stroke-width="2" opacity=".5"/>
  <path d="M750 117Q628 178 798 221T815 343T983 440" fill="none" stroke="#739e9d" stroke-width="${t.weather==="flood"?105:9+(r.water??65)*.37}"/>
  <g stroke="#eee0bd" stroke-width="18" fill="none"><path d="M-40 530Q310 434 453 301T909 165M91 153Q331 235 455 301T723 590"/></g>`;
  for(let i=0;i<175;i++){
    let x=i*583%950,y=150+i*811%420;
    body+=`<path d="M${x} ${y}l-3-6m4 6 3-5" stroke="#74784c" opacity=".4"/>`;
  }
  for(let i=0;i<Math.round((r.forest??70)*.85);i++){
    let x=(i*137)%938+10,y=115+(i*19)%66+(x<95||x>855?i*49%330:0);
    body+=`<g transform="translate(${x} ${y}) scale(${.65+(i%5)/9})"><path d="M0 0v-20" stroke="#625337" stroke-width="4"/><path d="M0-52l-12 27h5L-16-9Q0-3 16-9L7-25h5Z" stroke="#435943" fill="${i%2?'#687c56':'#506b53'}"/><path d="M0-50l-10 24L0-30Z" fill="${cold?'#e6e8df':'#96a073'}"/></g>`;
  }
  for(let i=0;i<=t.fields;i++){
    body+=`<g transform="translate(${75+i*44} ${335+i*9}) skewX(-26)"><rect width="42" height="72" fill="${(r.soil??95)<30?'#ad8d60':'#ceaa57'}" stroke="#866d3b"/>`;
    for(let j=1;j<6;j++)body+=`<path d="M${7*j} 1v70" stroke="#896c37" stroke-width="2"/>`;
    body+="</g>";
  }
  const spots=[],used=new Set();
  for(const p of t.people){
    if(used.has(p.name))continue;
    const home=t.people.filter(q=>q.name===p.name||q.name===p.partner);
    home.forEach(q=>used.add(q.name));
    spots.push({name:home.map(q=>q.name).join(" & "),p,home});
  }
  const projects=Object.keys(s.projects||{});
  spots.push({name:"Common store"},...projects.map(name=>({name})));
  const points=[[430,302],[578,251],[290,256],[588,393],[430,445],[714,306],[224,465],[688,480],[336,373],[166,219],[476,200],[810,410]];
  const labels=[];
  const lit=data.events.some(e=>e.kind==="night_market");
  if(lit)body+='<rect width="960" height="570" fill="#101c52" opacity=".5"/>';      // dusk, under the houses so that their names stay readable
  spots.forEach(({name,p,home},i)=>{
    const [x,y]=spots.length<=points.length?points[i]:[138+i%7*106,205+Math.floor(i/7)*100];
    const broken=data.events.some(e=>e.kind==="work"&&e.data?.some(a=>home?.some(q=>a.name===q.name)&&a.did.includes("broke their shelter")));
    body+=`<g data-site="${i}">${house(x,y,i,!p||home.some(q=>q.shelter),broken)}<text x="${x}" y="${y+24}" text-anchor="middle"></text></g>`;
    labels.push(name);
  });
  if(data.events.some(e=>e.kind==="merchant"))body+='<path d="M500 380v-38h54v38m-64-38 18-16h39l17 16z" stroke="#634430" fill="#bb643a" stroke-width="3"/>';
  if(lit)body+=nightMarket(data.events.filter(e=>e.kind==="stall").length);
  const root=svg("0 0 960 570",body);
  root.setAttribute("class",lit?"settlement lit":"settlement");
  root.setAttribute("aria-hidden",String(small));
  root.querySelectorAll("[data-site]").forEach((g,i)=>{
    const name=labels[i];g.querySelector("text").textContent=small?"":name;
    if(!small){g.setAttribute("role","button");g.setAttribute("tabindex","0");g.setAttribute("aria-label",name);
      g.onclick=()=>open(spots[i]);g.onkeydown=e=>{if(e.key==="Enter")g.onclick()};}
  });return root;
}
