"use strict";
const room = document.querySelector("#room");
const current = () => room.querySelector("#position").dataset;
const notice = document.querySelector("#notice");
let epoch = 0, pending = null, changing = false, playing = false, timer = null;
let tour = false, returnPos = null, noticeTimer;
let activeAnswer = null, pane = "brief";
function showPane(value, focus=false) {
  pane=value;
  room.querySelector("#position").dataset.pane=value;
  room.querySelectorAll("[data-pane-choice]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.paneChoice===value)));
  if(focus) room.querySelector('[data-pane-choice="'+value+'"]').focus();
}
function say(text) {
  clearTimeout(noticeTimer);
  notice.textContent = text;
  noticeTimer = setTimeout(() => { notice.textContent = ""; }, 3600);
}
function make(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}
function scrollToItem(node) {
  node?.scrollIntoView({block: "start", behavior: "instant"});
}
function updateChat() {
  const log = room.querySelector(".chat-log");
  log.scrollTop = log.scrollHeight;
}
function setPlay(on) {
  clearTimeout(timer);
  playing = on && !room.querySelector("[data-action=next]").disabled;
  const btn = room.querySelector("[data-play]");
  btn.setAttribute("aria-label", playing ? "Pause replay" : "Play replay");
  btn.querySelector("span").textContent=playing ? "Pause" : "Play";
  btn.querySelector("use").setAttribute("href", playing ? "#i-pause" : "#i-play");
  if (playing) timer = setTimeout(async () => {
    if (await change("next", {}, true)) setPlay(true);
  }, 2800);
}
const isMessage = source => /^[mu]\d/.test(source.id);
function sourceList(sources) {
  const disclosure=make("details",""); disclosure.append(make("summary","Based on · "+sources.length+(sources.length===1?" source":" sources")));
  const list=make("ol","");
  for (const source of sources) {
    const li=make("li","");
    if (source.url) {const a=make("a",source.title+" · rule");a.href=source.url;a.target="_blank";a.rel="noopener";li.append(a);}
    else if (source.pos) {const b=make("button",source.title+" · "+source.location);b.dataset.inspect=source.pos;li.append(b);}
    else li.append(make("b",source.title));
    li.append(make("div",source.text));list.append(li);
  }
  disclosure.append(list);return disclosure;
}
function traceList(data) {
  const disclosure=make("details",""); disclosure.className="trace";
  const m=data.meta;
  disclosure.append(make("summary","How the agent got this · "+m.calls+(m.calls===1?" model call":" model calls")+" · "+m.tools+(m.tools===1?" tool":" tools")+" · "+m.seconds+" s"));
  const list=make("ol","");
  for (const step of data.trace) {
    const li=make("li","");li.append(make("code",step.step),make("span"," "+step.detail));list.append(li);
  }
  disclosure.append(list);return disclosure;
}
async function summarise(button) {
  const target=room.querySelector("#digest-ai");
  const ctx={...current()};
  button.disabled=true; target.hidden=false;
  target.replaceChildren(make("p","Reading the group up to your screen…"));
  try {
    const data=await post("/answer",{version:Number(ctx.version),task:"digest"});
    if (!target.isConnected || data.version!==Number(current().version)) return;
    target.replaceChildren(make("p",data.text));
    for (const source of data.sources) target.append(make("blockquote",source.title+" · “"+source.text+"”"));
    if (data.open_question) {
      const ask=make("button","Answer "+data.open_question.name+"’s question: "+data.open_question.text);
      ask.className="text-btn";ask.dataset.question=data.open_question.id;ask.dataset.text=data.open_question.text;
      target.append(ask);
    }
    target.append(make("small",data.written ? data.label : "From the match record · offline"));
    if (data.trace) target.append(traceList(data));
  } catch(err) { if (target.isConnected) { target.replaceChildren(make("p",err.message)); button.disabled=false; } }
}
async function post(url, data, signal) {
  const response = await fetch(url, {method:"POST", credentials:"same-origin", cache:"no-store",
    headers:{"Content-Type":"application/json"}, body:JSON.stringify(data), signal});
  if (!response.ok) throw new Error(response.status === 409
    ? "The room moved in another tab. Refresh to rejoin your screen."
    : "Couldn’t update the room. Try again.");
  return response.json();
}
function guide() {
  const bar = document.querySelector("#tour-status");
  bar.hidden = !tour && returnPos === null;
  bar.replaceChildren();
  if (bar.hidden) return;
  const row = make("div",""); row.className = "tour-nav";
  const copy = make("div","");
  const status = current().status;
  const guides = {
    chasing:["1 of 4 · Join the chase","Tap Catch me up, then read the group’s two viewpoints."],
    rain:["2 of 4 · Play pauses","Read the update before advancing."],
    inspection:["2 of 4 · The inspection","Check what the officials know. Switch to New Fan for the plain-language version."],
    revised:["3 of 4 · The announcement","Open the group’s question, then expand Based on to inspect its sources."],
    result:["4 of 4 · The finish","Open the match story and revisit a reaction at its original moment."]
  };
  const content = returnPos !== null ? ["Supporting moment","You’re viewing the room as it stood here."] : (guides[status] || ["Explore the first innings","Advance to the next guided stop or end the demo to explore."]);
  copy.append(make("strong",content[0]),make("span",content[1]));
  row.append(copy);
  const next = make("button",returnPos!==null ? "Return to match" : status==="result" ? "Open story" : status==="rain" ? "Advance to inspection" : "Next stop");
  next.dataset.guide = "next"; row.append(next);
  if (tour) { const end = make("button","End demo"); end.className="end"; end.dataset.guide="end"; row.append(end); }
  bar.append(row);
}
async function change(action, extra={}, auto=false) {
  if (changing) return false;
  if (!auto) setPlay(false);
  changing = true; epoch++;
  document.querySelector("#answer-announcement").textContent="";
  activeAnswer=null;
  pending?.abort(); pending=null;
  const version=Number(current().version);
  const box=room.querySelector("#answer-box");
  box.hidden=true; box.replaceChildren();
  const active=document.activeElement;
  const focusKey = active?.id || "";
  const focusAttr = ["data-mode","data-action","data-play","aria-label"].find(k=>active?.hasAttribute(k));
  room.setAttribute("aria-busy","true");
  try {
    const data=await post("/room",{version,action,...extra});
    room.innerHTML=data.html;
    showPane(pane); updateChat(); guide();
    const nextFocus=focusKey ? document.getElementById(focusKey) : focusAttr && Array.from(room.querySelectorAll("button,input,summary")).find(el=>el.getAttribute(focusAttr)===active.getAttribute(focusAttr));
    nextFocus?.focus({preventScroll:true});
    if (action==="message") say("Posted at your screen position.");
    return true;
  } catch(err) { say(err.message); return false; }
  finally { changing=false; room.removeAttribute("aria-busy"); }
}
async function ask(task, question="") {
  if (changing) return;
  showPane("brief"); setPlay(false); pending?.abort();
  const controller=new AbortController(); pending=controller;
  const requestEpoch=++epoch;
  const ctx={...current()};
  const box=room.querySelector("#answer-box");
  box.hidden=false; box.replaceChildren(make("p","The agent is checking the evidence at your screen…"));
  activeAnswer={task,question};
  box.setAttribute("aria-busy","true"); box.focus({preventScroll:true}); scrollToItem(box);
  try {
    const data=await post("/answer",{version:Number(ctx.version),task,question},controller.signal);
    if (epoch!==requestEpoch || data.version!==Number(current().version) ||
        data.pos!==Number(current().pos) || data.mode!==current().mode || data.match_id!==current().match) return;
    box.replaceChildren(make("strong",task==="catch" ? "Your match catch-up" : question),
      make("p",data.text),make("small",data.written ? data.label+" · checked against your screen"
        : "From the match record · offline"));
    if(!data.written && task==="ask" && data.sources.length>1){
      const passage=box.querySelector("p");
      const claims=make("div",""); claims.className="answer-claims";
      data.sources.forEach((source,i)=>{
        const claim=make("p",isMessage(source) ? source.title+" · “"+source.text+"”" : source.text);
        const ref=make("button","["+(i+1)+"]");ref.className="claim-ref";
        ref.dataset.claim=i;ref.setAttribute("aria-label","Inspect source "+(i+1));
        claim.append(ref);claims.append(claim);
      });
      passage.replaceWith(claims);
    }
    document.querySelector("#answer-announcement").textContent="Answer ready. "+data.text;
    if (data.sources.length) box.append(sourceList(data.sources));
    if (data.trace) box.append(traceList(data));
    if(tour && returnPos===null && current().status!=="result"){const next=make("button","Continue guided demo");next.dataset.guide="next";next.className="text-btn";box.append(next);}
    const close=make("button","Back to match");close.dataset.dismiss="";close.className="text-btn";box.append(close);
    scrollToItem(box); // after everything is in, so the answer opens at its first line
  } catch(err) { if (epoch===requestEpoch && err.name!=="AbortError") box.replaceChildren(make("p",err.message)); }
  finally { if(epoch===requestEpoch)box.removeAttribute("aria-busy"); }
}
document.addEventListener("click",async ev=>{
  const btn=ev.target.closest("button");if(!btn)return;
  if(btn.hasAttribute("data-about")){document.querySelector("#about").showModal();return;}
  if(btn.hasAttribute("data-close")){document.querySelector("#about").close();return;}
  if(btn.hasAttribute("data-dismiss")){if(returnPos!==null){const pos=returnPos;returnPos=null;await change("seek",{pos});}activeAnswer=null;room.querySelector("#answer-box").hidden=true; room.querySelector("[data-catch]").focus();return;}
  if(btn.hasAttribute("data-claim")){
    const sources=room.querySelector("#answer-box details:not(.trace)");sources.open=true;
    const link=sources.querySelectorAll("li a, li button")[Number(btn.dataset.claim)];
    link?.focus();return;
  }
  if(btn.dataset.paneChoice){showPane(btn.dataset.paneChoice,true);updateChat();scrollToItem(room.querySelector(btn.dataset.paneChoice==="group"?".group":".scorecard"));return;}
  if(btn.hasAttribute("data-open-group")){showPane("group",true);updateChat();scrollToItem(room.querySelector(".group"));return;}
  if(btn.dataset.example){await ask("ask",btn.dataset.example);return;}
  if(btn.hasAttribute("data-play")){setPlay(!playing);return;}
  if(btn.hasAttribute("data-catch")){await ask("catch");return;}
  if(btn.hasAttribute("data-digest")){await summarise(btn);return;}
  if(btn.hasAttribute("data-mode")){
    const previous=activeAnswer;
    if(btn.dataset.mode!==current().mode && await change("mode",{mode:btn.dataset.mode}) && previous)
      await ask(previous.task,previous.question);
    return;
  }
  if(btn.hasAttribute("data-older")){
    const rows=[...room.querySelectorAll(".older")];const show=rows[0].hidden;
    rows.forEach(row=>{row.hidden=!show;});btn.textContent=show?"Hide earlier moments":"Show earlier moments";return;
  }
  if(btn.dataset.guide==="end"){tour=false;returnPos=null;guide();return;}
  if(btn.dataset.guide==="next"){
    if(returnPos!==null){const pos=returnPos;returnPos=null;await change("seek",{pos});}
    else if(current().status==="result"){showPane("brief");const story=room.querySelector("#story");story.open=true;scrollToItem(story);}
    else {showPane("brief");await change("demo-next");scrollToItem(room.querySelector(".rain")||room.querySelector(".scorecard"));}
    return;
  }
  if(btn.hasAttribute("data-inspect") || btn.hasAttribute("data-seek")){
    returnPos=Number(current().pos);
    await change("seek",{pos:Number(btn.dataset.inspect||btn.dataset.seek)});
    scrollToItem(document.querySelector("#tour-status"));return;
  }
  if(btn.dataset.question){
    const original=Number(current().pos);
    if(await change("question",{id:btn.dataset.question})){if(original!==Number(current().pos)){returnPos=original;guide();}
      await ask("ask",btn.dataset.text);}
    return;
  }
  if(btn.dataset.action){
    if(btn.dataset.action==="demo-start"){tour=true;returnPos=null;showPane("brief");}
    await change(btn.dataset.action);
    if(btn.dataset.action==="demo-start") scrollToItem(document.querySelector("#tour-status"));
  }
});
room.addEventListener("change", async ev=>{
  if(ev.target.id==="scrubber") await change("scrub",{pos:Number(ev.target.value)});
  if(ev.target.id==="match-select"){
    tour=false;returnPos=null;pane="brief";
    if(await change("select-match",{match:ev.target.value}))say("Switched match. Later play is hidden.");
  }
});
room.addEventListener("submit",async ev=>{
  ev.preventDefault(); const form=ev.target;
  if(form.id==="ask-form") await ask("ask",form.elements.question.value.trim());
  if(form.id==="react-form" && form.elements.text.value.trim()) await change("message",{text:form.elements.text.value.trim()});
});
document.addEventListener("keydown", ev=>{
  if(ev.repeat||ev.ctrlKey||ev.metaKey||ev.altKey||document.querySelector("dialog[open]")||
    ev.target.closest("input,textarea,select,button,a,summary,[contenteditable]"))return;
  if(ev.key==="ArrowRight"||ev.key==="ArrowLeft"){ev.preventDefault();change(ev.key==="ArrowRight"?"next":"back");}
  if(ev.code==="Space"){ev.preventDefault();setPlay(!playing);}
});
// Keep the score in view once the scorecard has scrolled away.
window.addEventListener("scroll",()=>{
  document.body.classList.toggle("scrolled",room.querySelector(".scorecard").getBoundingClientRect().bottom<64);
},{passive:true});
window.addEventListener("pageshow",ev=>{if(ev.persisted)location.reload();});
updateChat();
