"use strict";
const $ = id => document.getElementById(id);
const state = {students:[],sessions:[],current:null,result:null,view:"dashboard",stream:null,
  socket:null,timer:null,samples:[],enrollment:null,interval:1000,refreshing:false,capturing:false,cameraEpoch:0};
const esc = value => String(value ?? "").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const date = value => value ? new Date(value).toLocaleString([], {dateStyle:"medium",timeStyle:"short"}) : "—";
const empty = (title,text) => `<div class="empty"><strong>${esc(title)}</strong>${esc(text)}</div>`;
function notice(message){const el=$("workspace").hidden?$("login-error"):$("notice");el.textContent=message;el.hidden=!message;}
function cameraMessage(message){$("recognition-status").textContent=message;}
async function api(path, options={}) {
  const response=await fetch(path,{...options,headers:{"Content-Type":"application/json",...options.headers}});
  if(response.status===401 && path!=="/api/login"){lock();throw new Error("Workspace locked. Enter your operator PIN.");}
  if(!response.ok){let message="Request failed.";try{message=(await response.json()).detail || message;}catch{}throw new Error(message);}
  return response.json();
}
function post(path,body){return api(path,{method:"POST",body:JSON.stringify(body||{})});}
function stat(label,value,note="",color=""){return `<div class="stat"><div class="stat-label">${esc(label)}</div><div class="stat-value ${color}">${value}</div><div class="stat-note">${esc(note)}</div></div>`;}
function navigate(view){
  if(state.view!==view){stopCamera();cancelEnrollment();}
  state.view=view;
  document.querySelectorAll(".view").forEach(el=>el.hidden=el.id!=="view-"+view);
  document.querySelectorAll("[data-nav]").forEach(el=>el.classList.toggle("active",el.dataset.nav===view));
  notice("");render();
}
function lock(){stopCamera();cancelEnrollment();$("workspace").hidden=true;$("login-screen").hidden=false;$("pin").value="";}
async function refresh(){
  if(state.refreshing || $("workspace").hidden)return;
  state.refreshing=true;
  try{
    const data=await api("/api/status");
    $("storage-notice").hidden=!data.ephemeral_storage;
    state.students=data.students;state.sessions=data.sessions;state.interval=data.frame_interval_ms;
    state.current=state.sessions.find(s=>s.status==="open")||null;
    $("model-status").textContent={ready:"Model ready",loading:"Model loading",error:"Model unavailable"}[data.model]||"Model unavailable";
    $("model-status").className="badge "+(data.model==="ready"?"present":data.model==="loading"?"review":"error");
    if(state.result){state.result=await api("/api/sessions/"+state.result.id);}
    if(state.current && (!state.result || state.result.status==="open"))state.result=await api("/api/sessions/"+state.current.id);
    if(state.stream && !state.enrollment && !state.current)stopCamera();
    render();
  }catch(error){stopCamera();notice(error.message.includes("fetch")?"Server offline. Check the server, then retry.":error.message);}
  finally{state.refreshing=false;}
}
function sessionItems(items){
  if(!items.length)return empty("No sessions yet","Your class records will appear here.");
  return items.map(s=>`<div class="session-item"><div><strong>${esc(s.title)}</strong><span class="muted">${date(s.started_at)} · ${s.present} / ${s.expected} present</span></div><div class="actions"><span class="badge ${s.status==="open"?"present":""}">${s.status==="open"?"Open":"Finalized"}</span><button class="secondary" data-session="${s.id}">View →</button></div></div>`).join("");
}
function render(){
  const today=new Date().toLocaleDateString();
  const recent=state.sessions.filter(s=>new Date(s.started_at).toLocaleDateString()===today);
  $("dashboard-stats").innerHTML=stat("Total students",state.students.length,"Active roster")+stat("Enrolled",state.students.filter(s=>s.samples>=3).length,"Face templates saved")+stat("Sessions today",recent.length,"Separate class records")+stat("Current check-ins",state.current?.present??0,state.current?"Session in progress":"No open session","green");
  $("current-session").innerHTML=state.current?`<h2>${esc(state.current.title)}</h2><p class="muted">Started ${date(state.current.started_at)}</p><div class="button-row"><span class="badge present">${state.current.present} present</span><button class="secondary" data-session="${state.current.id}">Continue session →</button></div>`:empty("Ready for your next class","Start a session to freeze the roster and begin attendance.");
  $("recent-sessions").innerHTML=sessionItems(recent.slice(0,5));
  $("session-list").innerHTML=sessionItems(state.sessions);
  $("report-list").innerHTML=sessionItems(state.sessions.filter(s=>s.status==="closed"));
  $("roster-count").textContent=state.students.length+" students";
  $("start-session").disabled=!!state.current;
  const viewingCurrent=state.current && (!state.result || state.result.id===state.current.id);
  $("active-session-panel").hidden=!viewingCurrent;
  if(state.current){$("active-title").textContent=state.current.title;$("active-started").textContent="Started "+date(state.current.started_at);}
  if(!state.enrollment && viewingCurrent){$("camera-home").append($("camera-block"));$("camera-block").hidden=false;}
  else if(!state.enrollment){$("camera-block").hidden=true;}
  renderStudents();renderResults();
}
function renderStudents(){
  const query=$("student-search").value.toLowerCase();
  const students=state.students.filter(s=>(s.display_name+" "+s.student_code).toLowerCase().includes(query));
  $("student-list").innerHTML=students.length?`<div class="table-wrap"><table><thead><tr><th>Student</th><th>Enrollment</th><th>Actions</th></tr></thead><tbody>${students.map(s=>`<tr><td class="identity"><strong>${esc(s.display_name)}</strong><small>${esc(s.student_code)}</small></td><td><span class="badge ${s.samples>=3?"present":""}">${s.samples>=3?"Enrolled · "+s.samples+" samples":"Manual attendance"}</span></td><td><div class="actions"><button class="secondary" data-enroll="${s.id}">${s.samples?"Re-enroll":"Enroll"}</button>${s.samples?`<button class="quiet" data-withdraw="${s.id}">Withdraw biometrics</button>`:""}<button class="quiet" data-remove="${s.id}">Remove</button></div></td></tr>`).join("")}</tbody></table></div>`:empty("No students found","Add a student or try a different search.");
}
function renderResults(){
  const result=state.result;
  $("session-result-panel").hidden=!result;
  if(!result)return;
  $("result-title").textContent=result.status==="open"?"Attendance review":result.title+" · Final result";
  $("export-button").hidden=result.status!=="closed";
  $("result-stats").innerHTML=stat("Expected",result.expected,"Frozen session roster")+stat("Present",result.present,"Confirmed attendance","green")+stat(result.status==="open"?"Not checked in":"Absent",result.absent,"From the frozen roster",result.status==="closed"?"red":"")+stat("Corrected",result.corrected,"Students manually reviewed");
  $("result-times").textContent="Started "+date(result.started_at)+(result.ended_at?" · Ended "+date(result.ended_at):" · Open for review");
  const query=$("result-search").value.toLowerCase(),filter=$("result-filter").value;
  const rows=result.students.filter(s=>(s.display_name+" "+s.student_code).toLowerCase().includes(query)&&(filter==="all"||s.status===filter));
  $("result-list").innerHTML=rows.length?`<div class="table-wrap"><table><thead><tr><th>Student</th><th>Status</th><th>First seen / source</th>${result.status==="open"?"<th>Review</th>":""}</tr></thead><tbody>${rows.map(s=>`<tr><td class="identity"><strong>${esc(s.display_name)}</strong><small>${esc(s.student_code)}</small></td><td><span class="badge ${s.status==="present"?"present":result.status==="closed"?"absent":"review"}">${s.status==="present"?"Present":result.status==="closed"?"Absent":"Pending"}</span></td><td class="small">${date(s.first_seen_at)}<br><span class="muted">${s.source==="ai"?"AI":s.source==="manual"||s.manual_override?"Manual correction":"—"}</span></td>${result.status==="open"?`<td><button class="secondary" data-correct="${s.student_id}" data-present="${s.status!=="present"}">${s.status==="present"?"Undo mark":"Mark present"}</button></td>`:""}</tr>`).join("")}</tbody></table></div>`:empty("No matching students","This session may have an empty roster, or the filter has no matches.");
  $("audit-list").innerHTML=result.events.map(e=>{const student=result.students.find(s=>s.student_id===e.student_id);return `<div class="audit-row"><div>${esc(e.event_type.replaceAll("_"," "))}${student?" · "+esc(student.display_name):""}${e.note?"<small>"+esc(e.note)+"</small>":""}</div><span class="muted">${date(e.created_at)}</span></div>`;}).join("");
}
function stopCamera(){
  state.cameraEpoch++;
  clearTimeout(state.timer);state.timer=null;
  if(state.socket){const ws=state.socket;state.socket=null;ws.onclose=null;ws.onerror=null;ws.onmessage=null;ws.close();}
  if(state.stream){state.stream.getTracks().forEach(track=>track.stop());state.stream=null;}
  $("video").srcObject=null;$("camera-placeholder").hidden=false;$("camera-indicator").hidden=true;
  $("camera-start").disabled=false;$("camera-stop").disabled=true;$("capture-button").disabled=true;
  cameraMessage("Camera stopped. Manual attendance remains available.");
}
async function enableCamera(){
  stopCamera();notice("");
  const epoch=state.cameraEpoch;
  if(!window.isSecureContext || !navigator.mediaDevices?.getUserMedia)throw new Error("Camera requires localhost on the PC or trusted HTTPS on the phone.");
  if(state.enrollment && !$("enrollment-consent").checked)throw new Error("Confirm informed permission before enabling enrollment capture.");
  if(!state.enrollment && !state.current)throw new Error("Start a session first.");
  $("camera-start").disabled=true;
  try{
    const id=$("camera-select").value;
    const stream=await navigator.mediaDevices.getUserMedia({video:id?{deviceId:{exact:id},width:{ideal:640},height:{ideal:480}}:{facingMode:{ideal:"environment"},width:{ideal:640},height:{ideal:480}},audio:false});
    if(epoch!==state.cameraEpoch){stream.getTracks().forEach(track=>track.stop());return;}
    state.stream=stream;$("video").srcObject=stream;await $("video").play();
    stream.getVideoTracks().forEach(track=>track.addEventListener("ended",()=>stopCamera()));
    $("camera-placeholder").hidden=true;$("camera-indicator").hidden=false;$("camera-stop").disabled=false;
    $("camera-indicator").textContent=state.enrollment?"● Camera active · enrollment":"● Camera active · session processing";
    const devices=await navigator.mediaDevices.enumerateDevices();
    const selected=stream.getVideoTracks()[0].getSettings().deviceId;
    $("camera-select").innerHTML='<option value="">Automatic / rear camera</option>'+devices.filter(d=>d.kind==="videoinput").map((d,i)=>`<option value="${esc(d.deviceId)}">${esc(d.label||"Camera "+(i+1))}</option>`).join("");
    $("camera-select").value=selected||"";
    if(state.enrollment){$("capture-button").disabled=state.samples.length>=3;cameraMessage("Ready. Capture 3 clear samples.");}
    else await connectCamera();
  }catch(error){stopCamera();const messages={NotAllowedError:"Camera permission denied. Allow camera access in your browser’s site settings.",NotFoundError:"No camera found. Connect a webcam or use manual attendance.",NotReadableError:"Camera is in use by another app. Close it and retry."};throw new Error(messages[error.name]||error.message);}
}
function frameBlob(){
  return new Promise((resolve,reject)=>{
    const video=$("video");if(!state.stream||!video.videoWidth)return reject(new Error("Camera is not ready."));
    const canvas=document.createElement("canvas");
    const scale=Math.min(640/video.videoWidth,480/video.videoHeight,1);
    canvas.width=Math.round(video.videoWidth*scale);canvas.height=Math.round(video.videoHeight*scale);
    canvas.getContext("2d").drawImage(video,0,0,canvas.width,canvas.height);
    canvas.toBlob(blob=>blob?resolve(blob):reject(new Error("Could not capture image.")),"image/jpeg",.8);
  });
}
async function connectCamera(){
  const epoch=state.cameraEpoch,sessionId=state.current.id;
  const connection=await post("/api/sessions/"+sessionId+"/camera-connection");
  if(epoch!==state.cameraEpoch||!state.stream||state.current?.id!==sessionId)return;
  const socket=new WebSocket(connection.url,["rollcall",connection.ticket]);
  state.socket=socket;
  async function send(){
    if(state.socket!==socket||socket.readyState!==WebSocket.OPEN||!state.stream)return;
    try{const blob=await frameBlob();if(state.socket===socket&&socket.readyState===WebSocket.OPEN){socket.send(blob);state.timer=setTimeout(()=>{stopCamera();notice("Recognition timed out. Re-enable the camera to reconnect, or use manual attendance.");},30000);}}
    catch(error){stopCamera();notice(error.message);}
  }
  socket.onopen=()=>{cameraMessage("Connected. Students can check in one at a time.");send();};
  socket.onmessage=event=>{
    clearTimeout(state.timer);
    try{const result=JSON.parse(event.data);cameraMessage(result.message);if(result.status==="present")refresh();}
    catch{cameraMessage("Unexpected server response. Use manual attendance.");}
    if(state.socket===socket)state.timer=setTimeout(send,state.interval);
  };
  socket.onclose=()=>{if(state.socket===socket){stopCamera();notice("Camera connection closed. Review attendance or re-enable the camera.");}};
  socket.onerror=()=>{if(state.socket===socket){stopCamera();notice("Camera connection failed. Check the server and retry.");}};
}
function cancelEnrollment(){
  if(!state.enrollment)return;
  stopCamera();state.enrollment=null;state.samples=[];$("enrollment-panel").hidden=true;
  $("enrollment-consent").checked=false;$("camera-home").append($("camera-block"));updateCapture();
}
function updateCapture(){
  $("capture-progress").textContent=state.samples.length+" / 3 samples";
  $("save-enrollment").disabled=state.samples.length!==3 || !$("enrollment-consent").checked || state.capturing;
  $("capture-button").disabled=!state.stream||state.samples.length>=3||state.capturing||!$("enrollment-consent").checked;
}
async function capture(){
  if(state.capturing||!state.enrollment||!$("enrollment-consent").checked)return;
  const enrollmentId=state.enrollment.id;
  state.capturing=true;updateCapture();
  try{
    const blob=await frameBlob();
    const encoded=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(",")[1]);reader.onerror=reject;reader.readAsDataURL(blob);});
    await post("/api/enrollment/sample",{image:encoded});
    if(state.enrollment?.id===enrollmentId && $("enrollment-consent").checked)state.samples.push(encoded);
    cameraMessage("Sample accepted. "+state.samples.length+" of 3 captured.");
  }finally{state.capturing=false;updateCapture();}
}
async function handleAction(event){
  const el=event.target.closest("button,a.brand");if(!el||el.disabled)return;
  if(el.matches("a.brand")){event.preventDefault();navigate("dashboard");return;}
  if(el.dataset.nav){navigate(el.dataset.nav);return;}
  if(el.dataset.session){
    stopCamera();cancelEnrollment();state.result=await api("/api/sessions/"+el.dataset.session);navigate("sessions");return;
  }
  if(el.dataset.action==="new-session"){navigate("sessions");$("session-title").focus();return;}
  if(el.dataset.action==="cancel-enrollment"){cancelEnrollment();render();return;}
  if(el.dataset.enroll){
    stopCamera();cancelEnrollment();state.enrollment=state.students.find(s=>s.id===Number(el.dataset.enroll));state.samples=[];
    $("enrollment-title").textContent="Enroll "+state.enrollment.display_name;
    $("enrollment-panel").hidden=false;$("enroll-camera").append($("camera-block"));$("camera-block").hidden=false;
    updateCapture();$("enrollment-panel").scrollIntoView({behavior:"auto",block:"start"});return;
  }
  if(el.dataset.withdraw){
    if(!confirm("Delete this student’s face templates and withdraw biometric consent? Manual attendance and historical reports remain available."))return;
    await api("/api/students/"+el.dataset.withdraw+"/templates",{method:"DELETE"});await refresh();return;
  }
  if(el.dataset.remove){
    if(!confirm("Remove this student from future rosters and delete face templates? Existing session snapshots retain their original records."))return;
    await api("/api/students/"+el.dataset.remove,{method:"DELETE"});await refresh();return;
  }
  if(el.dataset.correct){
    state.result=await api("/api/sessions/"+state.result.id+"/students/"+el.dataset.correct,{method:el.dataset.present==="true"?"POST":"DELETE"});
    await refresh();return;
  }
}
function guard(fn){return async(...args)=>{try{await fn(...args);}catch(error){notice(error.message||"Something went wrong.");}};}
document.addEventListener("click",guard(handleAction));
$("login-form").addEventListener("submit",guard(async event=>{
  event.preventDefault();await post("/api/login",{pin:$("pin").value});$("pin").value="";
  $("login-screen").hidden=true;$("workspace").hidden=false;await refresh();
}));
$("topbar-lock").addEventListener("click",guard(async()=>{stopCamera();await post("/api/logout");lock();}));
$("logout-button").addEventListener("click",guard(async()=>{stopCamera();await post("/api/logout");lock();}));
$("student-form").addEventListener("submit",guard(async event=>{
  event.preventDefault();await post("/api/students",{student_code:$("student-code").value,display_name:$("student-name").value});event.target.reset();await refresh();
}));
$("session-form").addEventListener("submit",guard(async event=>{
  event.preventDefault();stopCamera();state.result=await post("/api/sessions",{title:$("session-title").value});event.target.reset();await refresh();
}));
$("camera-start").addEventListener("click",guard(enableCamera));
$("camera-stop").addEventListener("click",stopCamera);
$("camera-select").addEventListener("change",guard(async()=>{if(state.stream)await enableCamera();}));
$("capture-button").addEventListener("click",guard(capture));
$("retake-button").addEventListener("click",()=>{state.samples=[];updateCapture();});
$("save-enrollment").addEventListener("click",guard(async()=>{
  const id=state.enrollment.id;const samples=[...state.samples];$("save-enrollment").disabled=true;
  try{await post("/api/students/"+id+"/enroll",{consent:$("enrollment-consent").checked,samples});cancelEnrollment();await refresh();notice("Enrollment saved. Captured images have been cleared from this page.");}
  finally{updateCapture();}
}));
$("enrollment-consent").addEventListener("change",()=>{if(!$("enrollment-consent").checked){stopCamera();state.samples=[];}updateCapture();});
$("review-button").addEventListener("click",()=>{stopCamera();$("session-result-panel").scrollIntoView({behavior:"auto"});});
$("finalize-button").addEventListener("click",guard(async()=>{
  if(!state.current||!confirm("Finalize this session? Review all attendance first. The result will be locked and the camera will stop."))return;
  stopCamera();state.result=await post("/api/sessions/"+state.current.id+"/close");await refresh();
}));
$("export-button").addEventListener("click",guard(async()=>{
  const response=await fetch("/api/sessions/"+state.result.id+"/export");
  if(!response.ok)throw new Error("Could not export. Check that the session is finalized and you are logged in.");
  const url=URL.createObjectURL(await response.blob()),link=document.createElement("a");link.href=url;link.download="session-"+state.result.id+".csv";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}));
$("delete-data").addEventListener("click",guard(async()=>{
  const confirmation=prompt("This permanently clears all app records. Download reports first. Type DELETE ALL DATA to continue.");
  if(confirmation!=="DELETE ALL DATA")return;
  stopCamera();cancelEnrollment();await post("/api/data/reset",{confirmation});state.result=null;await refresh();notice("All app records deleted. Delete any downloaded exports separately.");
}));
$("student-search").addEventListener("input",renderStudents);
$("result-search").addEventListener("input",renderResults);
$("result-filter").addEventListener("change",renderResults);
window.addEventListener("pagehide",()=>{stopCamera();state.samples=[];});
document.addEventListener("visibilitychange",()=>{if(document.hidden){stopCamera();state.samples=[];updateCapture();}});
window.addEventListener("offline",()=>{stopCamera();notice("Connection offline. Reconnect to the host PC.");});
window.addEventListener("online",guard(refresh));
$("today").textContent=new Date().toLocaleDateString([], {weekday:"long",month:"long",day:"numeric",year:"numeric"});
setInterval(()=>{if(!document.hidden)refresh();},5000);
(async()=>{try{await api("/api/status");$("login-screen").hidden=true;$("workspace").hidden=false;await refresh();}catch{lock();}})();
