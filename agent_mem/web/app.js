"use strict";
const el = id => document.getElementById(id);
const tokenKey = "agentmem-token";
let token = location.hash.slice(1) || sessionStorage.getItem(tokenKey);
history.replaceState(null, "", location.pathname);
let jobs = false, active, scope, offset, request = 0;
const tiers = {working:"工作记忆", short_term:"短期记忆", long_term:"长期记忆", archived:"已归档", core:"核心记忆"};
const kinds = {semantic:"事实与偏好", working:"工作", episodic:"事件", procedural:"操作方法", experience:"经验"};
const date = seconds => new Date(seconds*1000).toLocaleString("zh-CN",{hour12:false});
function node(tag, text, cls) {
  const n = document.createElement(tag);
  n.textContent = text;
  if(cls) n.className = cls;
  return n;
}
async function api(path, method="GET", body) {
  const response = await fetch("/api/"+path,{method,headers:{"Authorization":"Bearer "+token,"Content-Type":"application/json"},body:JSON.stringify(body)});
  if(response.status===401) disconnect();
  const result = await response.json();
  if(!response.ok) throw Error(typeof result.detail==="string"?result.detail:"操作失败，请检查输入后重试。");
  return result;
}
function disconnect() {
  request++;
  sessionStorage.removeItem(tokenKey);
  token = "";
  el("list").replaceChildren();
  el("workspace").hidden = el("logout").hidden = true;
  el("login").hidden = false;
  el("editor").close();
  el("connection").textContent = "未连接";
}
function renderRow(row) {
  const article = node("article","");
  const kind = jobs?row.result:row.tier;
  const label = jobs?(kind==="success"?"成功":"失败"):tiers[kind];
  article.append(node("span",label,"tag "+kind));
  const copy = node("div","","copy");
  copy.append(node("p",jobs?row.task+(row.detail?"\n"+row.detail:""):row.text));
  const meta = node("div","","metadata");
  const fields = jobs?[row.intent,row.agent,row.channel,date(row.finished),row.duration.toFixed(1)+" 秒"]:
    [kinds[row.kind],row.owner,row.source,date(row.occurred),"重要度 "+row.importance,"v"+row.revision];
  for(const field of fields) meta.append(node("span",field));
  copy.append(meta);
  article.append(copy);
  if(!jobs && row.owner===scope.agent) {
    const btn = node("button","编辑","quiet");
    btn.onclick = () => edit(row);
    article.append(btn);
  }
  el("list").append(article);
}
async function load(more=false) {
  const id=++request;
  el("notice").textContent="";
  const start=more?offset:0;
  try {
    const params=new URLSearchParams({q:el("q").value,archive:el("archive").checked,offset:start,limit:30});
    const [s,rows]=await Promise.all([api("status"),api(jobs?"jobs":"memories?"+params)]);
    if(id!==request) return;
    sessionStorage.setItem(tokenKey,token);
    el("login").hidden=true;
    el("logout").hidden=el("workspace").hidden=false;
    scope=s.scope;
    el("scope").textContent=[scope.user,scope.project,scope.agent].join(" / ");
    el("connection").textContent="本地已连接";
    el("title").textContent=jobs?"调度记录":"记忆库";
    el("new").hidden=el("tools").hidden=jobs;
    el("library").setAttribute("aria-pressed",!jobs);
    el("jobs").setAttribute("aria-pressed",jobs);
    const stats=jobs?{"完成任务":s.jobs.total,"成功率":s.jobs.rate,"接收方":Object.keys(s.jobs.agents).length}:
      {"全部记忆":s.total_facts,"核心记忆":s.tiers.core,"近 24h 普通":s.tiers.working+s.tiers.short_term,"已归档":s.tiers.archived};
    el("summary").replaceChildren();
    for(const [key,value] of Object.entries(stats)){
      const n=node("div",key);
      n.append(node("b",value));
      el("summary").append(n);
    }
    if(!more) el("list").replaceChildren();
    rows.forEach(renderRow);
    offset=start+rows.length;
    el("more").hidden=jobs||rows.length<30;
    if(!offset) el("list").append(node("p",jobs?"还没有已完成的调度。":el("q").value?"没有找到匹配的记忆。":"暂无记忆，点击「新增记忆」写入第一条。","empty"));
  } catch(error) { el("notice").textContent=error.message; }
}
async function edit(row) {
  active=row;
  el("edit").reset();
  el("action").textContent=row?"编辑记忆":"新增记忆";
  el("fields").hidden=!!row;
  el("remove").hidden=el("history").hidden=!row;
  el("warning").textContent="";
  el("history").open=false;
  el("versions").replaceChildren();
  el("body").value=row?.text||"";
  el("editor").showModal();
  el("body").focus();
  if(row) try {
    const versions=await api("memories/"+row.id+"/history");
    if(active===row) for(const v of versions.reverse()) el("versions").append(node("p","v"+v.revision+" · "+date(v.valid_from)+"\n"+v.text));
  } catch(error) { el("warning").textContent=error.message; }
}
el("edit").onsubmit=async event=>{
  event.preventDefault();
  el("save").disabled=true;
  try {
    const text=el("body").value;
    if(active) await api("memories/"+active.id,"PATCH",{text,revision:active.revision});
    else await api("memories","POST",{text,channel:"console",importance:+el("importance").value,kind:el("kind").value});
    el("editor").close();
    el("q").value="";
    await load();
  } catch(error) {el("warning").textContent=error.message;}
  finally {el("save").disabled=false;}
};
el("remove").onclick=async()=>{
  if(!confirm("确定删除这条记忆及其全部历史版本？此操作无法撤销。")) return;
  try {
    await api("memories/"+active.id+"?revision="+active.revision,"DELETE");
    el("editor").close();
    await load();
  } catch(error) {el("warning").textContent=error.message;}
};
el("login").onsubmit=e=>{e.preventDefault(); token=el("token").value.trim();el("token").value="";load();};
el("logout").onclick=disconnect;
el("close").onclick=()=>el("editor").close();
el("library").onclick=()=>{jobs=false;load();};
el("jobs").onclick=()=>{jobs=true;load();};
el("more").onclick=()=>load(true);
el("find").onsubmit=e=>{e.preventDefault();load();};
el("q").onsearch=el("refresh").onclick=el("archive").onchange=()=>load();
if(token) load(); else disconnect();
el("new").onclick=()=>edit(null);
