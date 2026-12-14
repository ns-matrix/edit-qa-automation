/* Single-bundle dashboard; zero CDNs, remote fonts or browser analytics. */
(function () {
  "use strict";
  var PAGE_NAMES = [
    ["overview","Overview Dashboard"],["applications","Application Registry"],
    ["register","Register Application"],["discovery","Application Discovery"],
    ["map","Application Map"],["configuration","Testing Configuration"],
    ["generation","Test Case Generation"],["cases","Test Case Repository"],
    ["case-detail","Test Case Details"],["execution","Live Test Execution"],
    ["results","Execution Results"],["coverage","Coverage Analysis"],
    ["comparison","Regression Comparison"],["visual","Visual Comparison"],
    ["defects","Defect Management"],["defect-detail","Defect Details"],
    ["history","Execution History"],["report","Unified QA Report"],
    ["schedules","Scheduled Testing"],["test-data","Test Data Management"],
    ["environments","Environment Management"],["ai","AI & Worker Configuration"],
    ["audit","Audit Logs"],["settings","System Settings"]
  ];
  var S = {user:null, apps:[], appId:"", page:"overview", runId:"", caseId:"", defectId:"", discoveryId:""};
  var $ = function (selector) { return document.querySelector(selector); };
  var esc = function (value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (x) {
      return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[x];
    });
  };
  var attr = esc;
  function badge(s) { return '<span class="badge ' + esc(s) + '">' + esc(s) + "</span>"; }
  function short(s,n) { s=String(s || ""); return s.length > (n||50) ? s.slice(0,n||50)+"…" : s; }
  function when(s) { return s ? esc(s.replace("T"," ").slice(0,19)) : "—"; }
  function empty(message) { return '<div class="empty"><h3>Nothing to display yet</h3><p>' + esc(message) + '</p></div>'; }
  function button(label, action, id, style) {
    return '<button type="button" class="btn ' + (style||"tiny") +
      '" data-action="' + attr(action) + '" data-id="' + attr(id||"") + '">' + esc(label) + '</button>';
  }
  function table(headers, rows) {
    if (!rows.length) return empty("No records yet. Create or run a workflow to populate this view.");
    return '<div class="table-scroll"><table class="table"><thead><tr>' +
      headers.map(function(h){return "<th>"+esc(h)+"</th>";}).join("") +
      "</tr></thead><tbody>" + rows.map(function(r){
        return "<tr>" + r.map(function(c){return "<td>"+c+"</td>";}).join("") + "</tr>";
      }).join("")+"</tbody></table></div>";
  }
  function stat(label,value,sub) {
    return '<div class="card stat"><span class="label">'+esc(label)+'</span><strong class="value">'+esc(value)+'</strong><span class="delta">'+esc(sub||"")+'</span></div>';
  }
  function heading(title,subtitle,action) {
    return '<div class="page-heading"><div><div class="kicker">QA CONTROL CENTER</div><h1>'+
      esc(title)+'</h1><p>'+esc(subtitle||"")+'</p></div><div class="toolbar">'+(action||"")+'</div></div>';
  }
  function section(title,content) {
    return '<div class="section-head"><h2>'+esc(title)+'</h2></div>'+content;
  }
  function textarea(name, value, rows) {
    return '<textarea name="'+attr(name)+'" rows="'+(rows||6)+'">'+esc(value||"")+'</textarea>';
  }
  function appPick() {
    return S.apps.map(function(a){return '<option value="'+attr(a.id)+'"'+(a.id===S.appId?" selected":"")+'>'+esc(a.name)+'</option>';}).join("");
  }
  function pick(items, selected, caption) {
    return '<option value="">'+esc(caption||"Select")+'</option>'+items.map(function(x){
      return '<option value="'+attr(x.id)+'"'+(x.id===selected?" selected":"")+'>'+esc(x.name||x.title||x.build_label||x.id)+'</option>';
    }).join("");
  }
  function buildForm(name,content,buttonText) {
    return '<form data-form="'+attr(name)+'" class="card">'+content+
      '<div class="spacer"></div><button class="btn primary" type="submit">'+esc(buttonText||"Save")+'</button></form>';
  }
  async function api(path,method,data) {
    var opt={method:method||"GET",credentials:"same-origin",headers:{"Accept":"application/json"}};
    if(data!==undefined){opt.headers["Content-Type"]="application/json";opt.body=JSON.stringify(data);}
    var response=await fetch("/api"+path,opt);
    var payload=null;
    try{payload=await response.json();}catch(e){payload={};}
    if(!response.ok){throw new Error(typeof payload.detail==="string" ? payload.detail : "Request failed: "+response.status);}
    return payload;
  }
  function toast(message,bad) {
    var div=document.createElement("div");div.className="toast"+(bad?" bad":"");
    div.textContent=message;$("#toast-wrap").appendChild(div);
    setTimeout(function(){div.remove();},5500);
  }
  function showLogin(on) { $("#auth-overlay").classList.toggle("hidden",!on); }
  function navigate(page) {
    S.page=PAGE_NAMES.some(function(p){return p[0]===page;})?page:"overview";
    window.location.hash=S.page;
    render();
  }
  function navPaint(){
    $("#navigation").innerHTML=PAGE_NAMES.map(function(p,i){
      return '<button class="navitem'+(S.page===p[0]?" active":"")+'" data-page="'+attr(p[0])+
        '"><span class="num">'+String(i+1).padStart(2,"0")+'</span>'+esc(p[1])+'</button>';
    }).join("");
    var p=PAGE_NAMES.find(function(x){return x[0]===S.page;});
    $("#top-title").textContent=p?p[1]:"Overview";
    $("#global-app").innerHTML=S.apps.length?appPick():'<option value="">No application</option>';
    $("#user-pill").textContent=S.user?S.user.username+" · "+S.user.role:"Not signed in";
  }
  async function reloadApps() {
    S.apps=await api("/applications");
    if(!S.apps.some(function(x){return x.id===S.appId;})){
      S.appId=S.apps.length?S.apps[0].id:"";
    }
    navPaint();
  }
  function needApp() {
    return !S.appId ? empty("Register an application URL to start discovery and testing.")+
      '<div class="spacer"></div>'+button("Register application","open-register") : "";
  }
  function statusRun(r) {
    return '<span class="code">'+esc(short(r.build_label,50))+'</span> '+badge(r.status);
  }
  function runPicker(runs) {
    if(!S.runId && runs.length) S.runId=runs[0].id;
    if(!runs.some(function(r){return r.id===S.runId;}) && runs.length) S.runId=runs[0].id;
    return '<label>Execution build<select id="run-picker">'+pick(runs,S.runId,"Select a run")+'</select></label>';
  }
  function latestRun(runs) {return runs.find(function(r){return r.id===S.runId;})||runs[0];}
  async function viewOverview() {
    var o=await api("/overview");
    return heading("Quality at a glance","Monitor your application landscape, execution health and defect trends without external infrastructure.",
      button("Register application","open-register","", "primary"))+
      '<div class="grid">'+stat("Registered applications",o.counts.applications,"Configured targets")+
      stat("Discovered scopes",o.counts.discoveries,"Recorded scans")+
      stat("Test cases",o.counts.test_cases,"Draft and approved")+
      stat("Recorded runs",o.counts.runs,"Immutable execution history")+"</div>"+
      '<div class="spacer"></div><div class="grid three">'+
      stat("Tracked defects",o.counts.defects,"Open, fixed and reopened")+
      stat("Failed case results",o.counts.failed_cases,"Historical failures")+
      stat("Schedules",o.counts.schedules,"Local worker service")+"</div>"+
      section("Recent executions",table(["Application","Build","Started","Status","Actions"],
      o.recent_runs.map(function(r){return [esc(r.application_name),esc(r.build_label),
        when(r.started_at),badge(r.status),button("Inspect","view-run",r.id)];})));
  }
  async function viewApplications() {
    var apps=await api("/applications");
    return heading("Application registry","Targets are isolated to their configured origin. No credentials or tokens are embedded in URLs.",
      button("Add application","open-register","","primary"))+
      table(["Application","Base URL","Description","Registered","Actions"],
        apps.map(function(a){return [esc(a.name),'<span class="code">'+esc(a.base_url)+'</span>',
          esc(a.description),when(a.created_at),button("Select","select-app",a.id)+" "+
          button("Discover","scan-app",a.id)];}));
  }
  function viewRegister() {
    return heading("Register application","Provide an application hostname that your Playwright worker can access.")+
      buildForm("register",'<div class="form-grid"><div><label>Application name</label><input name="name" required maxlength="120" placeholder="Customer Portal"></div>'+
      '<div><label>Start URL</label><input name="base_url" required placeholder="https://internal.example.test"></div>'+
      '<div class="full"><label>Description</label>'+textarea("description","Business-critical pages and workflows")+'</div></div>'+
      '<div class="note">Discovery stays on this URL\'s scheme, hostname and port. Redirects and outbound links must be reviewed before authorizing a test environment.</div>',"Register target");
  }
  async function viewDiscovery() {
    if(!S.appId)return needApp();
    var records=await api("/discoveries?application_id="+encodeURIComponent(S.appId));
    records.sort(function(a,b){return b.started_at.localeCompare(a.started_at);});
    return heading("Application discovery","Crawl reachable pages, headings, links, form controls and instrumented values without submitting destructive actions.")+
      '<div class="workflow"><span class="step">Register target</span><span class="arrow">→</span><span class="step">Discover</span><span class="arrow">→</span><span class="step">Review map</span><span class="arrow">→</span><span class="step">Generate tests</span></div>'+
      buildForm("discovery",'<div class="form-grid"><div><label>Role (saved browser state name)</label>'+
      '<input name="role" value="anonymous" placeholder="anonymous"></div><div><label>Application</label><select disabled>'+appPick()+'</select></div></div>'+
      '<p class="help">For role-aware scanning place a Playwright storage-state JSON under data/states/&lt;role&gt;.json. Never commit those files.</p>',
      "Start discovery")+
      section("Discovery history",table(["Started","State","Pages","Error","Actions"],records.map(function(r){
        var pages=JSON.parse(r.pages_json||"[]");
        return [when(r.started_at),badge(r.status),esc(pages.length),esc(short(r.error,140)),
          button("View map","view-discovery",r.id)+" "+(r.status==="completed"?button("Generate","generate",r.id):"")];
      })));
  }
  async function lastDiscovery() {
    var rows=await api("/discoveries?application_id="+encodeURIComponent(S.appId));
    rows.sort(function(a,b){return b.started_at.localeCompare(a.started_at);});
    return rows.find(function(r){return r.id===S.discoveryId;})||rows.find(function(r){return r.status==="completed";})||rows[0];
  }
  async function viewMap() {
    if(!S.appId)return needApp();
    var discovery=await lastDiscovery();
    if(!discovery)return heading("Application map","Pages and navigation relationships identified by discovery.")+empty("Start a discovery to create a route map.");
    var pages=JSON.parse(discovery.pages_json||"[]");
    var list=pages.map(function(p){
      return [esc(p.title||"Untitled page"),'<span class="code">'+esc(p.url)+'</span>',
        esc(p.role||"anonymous"),esc((p.links||[]).length),esc((p.controls||[]).length),
        p.discovery_error?badge("failed"):badge("completed")];
    });
    return heading("Application map","Discovery "+short(discovery.id,8)+" mapped "+pages.length+
      " pages. Unreachable pages are retained as evidence of coverage gaps.")+
      '<div class="grid three">'+stat("Pages",pages.length)+stat("Total internal links",
      pages.reduce(function(n,p){return n+(p.links||[]).length;},0))+
      stat("Form controls",pages.reduce(function(n,p){return n+(p.controls||[]).length;},0))+"</div>"+
      section("Page inventory",table(["Title","URL","Role","Links","Controls","Discovery"],list))+
      '<div class="note">The map covers reachable navigation links; scripted menus, gated workflows and inaccessible roles may require explicit test cases.</div>';
  }
  async function viewConfiguration(){
    var cfg=await api("/settings");
    return heading("Testing configuration","Policy controls for safe, deterministic test execution.")+
      '<div class="grid two"><div class="card"><h2>Discovery policy</h2><ul class="list">'+
      '<li>Maximum pages: <strong>'+esc(cfg.max_pages)+'</strong></li><li>Maximum crawl depth: <strong>'+esc(cfg.max_depth)+'</strong></li>'+
      '<li>Navigation: same origin only</li><li>Automatic form submissions: disabled</li></ul></div>'+
      '<div class="card"><h2>Execution policy</h2><ul class="list"><li>Only approved tests are runnable</li>'+
      '<li>Action DSL is allowlisted (no AI code execution)</li>'+
      '<li>Browser trace, screenshot and result captured per case</li><li>Test results persist per build and date</li></ul></div></div>'+
      '<div class="note">Set QA_MAX_PAGES, QA_MAX_DEPTH, QA_BROWSER_HEADLESS in the server environment. Restart the service for changes to apply.</div>';
  }
  async function viewGeneration(){
    if(!S.appId)return needApp();
    var rows=await api("/discoveries?application_id="+encodeURIComponent(S.appId));
    var completed=rows.filter(function(r){return r.status==="completed";});
    completed.sort(function(a,b){return b.started_at.localeCompare(a.started_at);});
    if(!completed.length)return heading("Generate test cases","Select a discovered scope and build deterministic scenarios.")+
      empty("Complete an application discovery first.");
    if(!completed.some(function(r){return r.id===S.discoveryId;}))S.discoveryId=completed[0].id;
    var selected=completed.find(function(r){return r.id===S.discoveryId;});
    var pages=JSON.parse(selected.pages_json||"[]").filter(function(p){return !p.discovery_error;});
    var options=completed.map(function(r){return {id:r.id,name:when(r.started_at)+" · "+JSON.parse(r.pages_json||"[]").length+" pages"};});
    var pageChoices=pages.map(function(p){
      return '<li><label><input type="checkbox" name="page" checked value="'+attr(p.url)+'"> '+
        esc(p.title||"Page")+' <span class="code">'+esc(short(p.url,75))+'</span></label></li>';
    }).join("");
    var features=["Navigation and availability","Content verification","Form accessibility"];
    return heading("Generate test cases","Choose the complete application or specific discovered pages and features before drafting cases.")+
      buildForm("generation",'<label>Completed discovery</label><select id="generation-discovery-picker" name="discovery_id" required>'+
      pick(options,S.discoveryId,"Select discovery")+'</select>'+
      '<label>Scope mode</label><select name="mode"><option value="all">Complete discovered application</option>'+
      '<option value="selected">Selected pages and features</option></select>'+
      '<div class="form-grid"><div><h3>Pages</h3><ul class="list">'+pageChoices+'</ul></div>'+
      '<div><h3>Test features</h3><ul class="list">'+features.map(function(f){
        return '<li><label><input type="checkbox" name="feature" value="'+attr(f)+'" checked> '+esc(f)+'</label></li>';
      }).join("")+'</ul></div></div>'+
      '<div class="note">Draft-only generation. Every step is a reviewed, deterministic assertion; no form submissions are generated automatically.</div>',
      "Generate selected cases")+
      section("Generated scenario classes",'<div class="grid three"><div class="card"><h3>Navigation</h3><p>HTTP response verification at discovered routes.</p></div>'+
      '<div class="card"><h3>Content</h3><p>Discovered heading visibility checks.</p></div>'+
      '<div class="card"><h3>Components</h3><p>Form input visibility with stable selectors.</p></div></div>');
  }
  async function viewCases(){
    if(!S.appId)return needApp();
    var cases=await api("/cases?application_id="+encodeURIComponent(S.appId));
    return heading("Test case repository","Review generated scenarios, approve executable assertions and inspect reproducible steps.",
      button("Create custom case","create-case-page","","primary"))+
      '<div class="grid three">'+stat("All cases",cases.length)+stat("Approved",cases.filter(function(c){return c.status==="approved";}).length)+
      stat("Awaiting approval",cases.filter(function(c){return c.status==="draft";}).length)+"</div>"+
      section("Scenarios",table(["Test case","Feature","Route","State","Action"],
      cases.map(function(c){return [esc(c.title),esc(c.feature),
        '<span class="code">'+esc(short(c.page_url,65))+'</span>',badge(c.status),
        button("Inspect","view-case",c.id)+" "+(c.status!=="approved"?button("Approve","approve-case",c.id):button("Unapprove","draft-case",c.id))];})));
  }
  async function viewCaseDetail(){
    if(!S.appId)return needApp();
    var cases=await api("/cases?application_id="+encodeURIComponent(S.appId));
    if(!S.caseId && cases.length)S.caseId=cases[0].id;
    var c=cases.find(function(x){return x.id===S.caseId;});
    var start=heading("Test case details","Inspect and modify allowlisted actions. Editing resets approval.");
    if(!c){
      return start+buildForm("create-case",
        '<label>Case title</label><input name="title" required placeholder="Invoice page can be opened">'+
        '<label>Page URL</label><input name="page_url" value="'+attr((S.apps.find(function(x){return x.id===S.appId;})||{}).base_url||"")+'" required>'+
        '<label>Feature</label><input name="feature" value="Custom">'+
        '<label>Expected result</label><input name="expected" value="All assertions pass">'+
        '<label>Steps (JSON list)</label>'+textarea("steps",JSON.stringify([{action:"navigate",url:(S.apps.find(function(x){return x.id===S.appId;})||{}).base_url||""},{action:"assert_http_status",max:399}],null,2),8),
        "Create draft");
    }
    return start+'<div class="toolbar">'+button("Create another","create-case-page")+
      button("Approve","approve-case",c.id,"primary")+"</div><div class='spacer'></div>"+
      '<div class="grid two"><div class="card"><h2>'+esc(c.title)+'</h2><p>'+esc(c.expected)+'</p>'+
      '<p>Feature: '+esc(c.feature)+'</p><p>'+badge(c.status)+'</p>'+
      '<p class="code">'+esc(c.page_url)+'</p></div>'+
      buildForm("edit-case",'<label>Validated action steps (JSON)</label>'+textarea("steps",JSON.stringify(c.steps,null,2),12)+
      '<p class="help">Supported: navigate, assert_http_status, assert_text, assert_title_contains, assert_url_contains, assert_locator_visible, assert_value, assert_attribute, assert_metric_numeric, fill, click.</p>',
      "Save changes")+'</div>';
  }
  async function viewExecution(){
    if(!S.appId)return needApp();
    var cases=await api("/cases?application_id="+encodeURIComponent(S.appId));
    var approved=cases.filter(function(c){return c.status==="approved";});
    var runs=await api("/runs?application_id="+encodeURIComponent(S.appId));
    var list=approved.map(function(c){return '<li><label><input type="checkbox" name="case" value="'+attr(c.id)+'" checked> '+esc(c.title)+'</label></li>';}).join("");
    return heading("Live test execution","Choose approved scenarios or execute the entire approved test suite, then inspect step-level evidence.")+
      '<div class="grid two">'+buildForm("execution",'<label>Build or version label</label><input name="build_label" required value="build-'+new Date().toISOString().slice(0,10)+'">'+
      '<label>Execution scope</label><select name="mode"><option value="selected">Selected checkboxes</option><option value="all">All approved cases</option></select>'+
      '<p class="help">Execution is queued in a local Playwright worker. All runs retain immutable evidence.</p>'+
      '<ul class="list">'+(list||"<li>No approved cases</li>")+'</ul>',"Queue execution")+
      '<div class="card"><h2>Worker and approval gate</h2><p>Approved cases available: <strong>'+approved.length+'</strong></p>'+
      '<p>Workers run sequentially per build in isolated browser contexts. Screenshot and trace archives are captured per case.</p>'+
      '<div class="note">This platform never uses LLM-generated executable Python or JavaScript.</div></div></div>'+
      section("Recent execution status",table(["Build","Created","Status","Actions"],runs.slice(0,10).map(function(r){
        return [esc(r.build_label),when(r.started_at),badge(r.status),button("Inspect","view-run",r.id)];
      })));
  }
  async function viewResults(){
    if(!S.appId)return needApp();
    var runs=await api("/runs?application_id="+encodeURIComponent(S.appId));
    if(!runs.length)return heading("Execution results","Detailed step-level outcomes, metrics and supporting evidence.")+empty("Run approved test cases first.");
    var selected=latestRun(runs);
    if(!selected){selected=runs[0];S.runId=selected.id;}
    var results=await api("/runs/"+encodeURIComponent(selected.id)+"/results");
    var summary=selected.summary||{};
    return heading("Execution results","Inspect pass/fail outcomes and open screenshots or Playwright trace archives.",
      button("Refresh","refresh","","primary"))+
      '<div class="card">'+runPicker(runs)+'<p>'+statusRun(selected)+' · '+when(selected.started_at)+'</p></div><div class="spacer"></div>'+
      '<div class="grid three">'+stat("Executed",summary.total||0)+stat("Passed",summary.passed||0)+
      stat("Failed",summary.failed||0)+"</div>"+
      section("Case results",table(["Case","Outcome","Duration","Actual","Evidence"],results.map(function(r){
        var error=r.actual.error||"Assertions satisfied";
        var evidence=r.evidence||{};
        var links=(evidence.screenshot?'<a target="_blank" rel="noopener" href="/api/evidence/'+attr(r.run_id)+'/'+attr(evidence.screenshot)+'">Screenshot</a> ':"")+
          (evidence.trace?'<a href="/api/evidence/'+attr(r.run_id)+'/'+attr(evidence.trace)+'">Trace</a>':"");
        return [esc(r.title),badge(r.status),esc(r.duration_ms)+" ms",
          '<span class="code">'+esc(short(error,180))+'</span>',links];
      })))+(selected.error?'<div class="note warning">'+esc(selected.error)+'</div>':"");
  }
  async function viewCoverage(){
    if(!S.appId)return needApp();
    var data=await api("/coverage?application_id="+encodeURIComponent(S.appId));
    return heading("Coverage analysis","Discovered pages, approved scenarios and untested gaps remain explicit.")+
      '<div class="grid three">'+stat("Discovered pages",data.discovered_pages)+
      stat("Defined test cases",data.cases)+stat("Approved coverage",data.approved)+"</div>"+
      section("Page-level coverage",table(["Page","URL","Cases","Approved","Gap"],data.pages.map(function(p){
        return [esc(p.title),'<span class="code">'+esc(p.url)+'</span>',esc(p.cases),
          esc(p.approved),p.blocked?badge("failed"):(p.gap?badge("draft"):badge("approved"))];
      })))+'<div class="note">Reachability is not the same as full behavioral coverage. Add custom workflow cases where navigation cannot discover permissions, data mutations or business rules.</div>';
  }
  async function viewComparison(){
    if(!S.appId)return needApp();
    var runs=await api("/runs?application_id="+encodeURIComponent(S.appId));
    if(!runs.length)return heading("Regression comparison","Compare current results to the previous recorded build.")+empty("At least one execution is required.");
    var run=latestRun(runs);if(!run){run=runs[0];S.runId=run.id;}
    var c=(run.summary||{}).comparison||{};
    var transitions=c.cases||[],changed=c.changed_metrics||[];
    var baseline=(run.summary||{}).approved_baseline_comparison||{};
    return heading("Regression comparison","Separate new failures, fixes, approved baseline drift, visual differences and numerical changes.")+
      '<div class="card">'+runPicker(runs)+'<p class="help">Previous run: '+esc(c.previous_run_id||"None")+
      ' · Approved baseline: '+esc(baseline.previous_run_id||"None")+'</p></div>'+
      section("Assertion transitions",table(["Case ID","Previous","Current","Classification"],transitions.map(function(t){
        return ['<span class="code">'+esc(short(t.case_id,15))+'</span>',badge(t.from),badge(t.to),badge(t.change)];
      })))+section("Recorded value changes",table(["Metric","Previous","Current","Review"],changed.map(function(x){
        return [esc(x.metric),esc(x.previous),esc(x.current),badge("investigating")];
      })))+section("Performance differences",table(["Case ID","Previous","Current","Delta"],(c.duration_changes||[]).map(function(x){
        return [esc(short(x.case_id,15)),esc(x.previous_ms)+" ms",esc(x.current_ms)+" ms",esc(x.delta_pct)+"% · "+esc(x.classification)];
      })))+section("Visual changes requiring review",table(["Case ID","Pixel change","Classification"],(c.visual_changes||[]).map(function(x){
        return [esc(short(x.case_id,15)),esc((x.changed_fraction*100).toFixed(2))+"%",badge("investigating")];
      })))+'<div class="note">Value, timing and image differences are informational until approved assertions or policies classify them as defects.</div>';
  }
  async function viewVisual(){
    if(!S.appId)return needApp();
    var runs=await api("/runs?application_id="+encodeURIComponent(S.appId));
    if(!runs.length)return heading("Visual comparison","Compare captured screenshots with the preceding run.")+empty("Run a test to capture visual evidence.");
    var run=latestRun(runs);if(!run){run=runs[0];S.runId=run.id;}
    var results=await api("/runs/"+encodeURIComponent(run.id)+"/results");
    var comp=(run.summary||{}).comparison||{};
    var oldResults=comp.previous_run_id?await api("/runs/"+encodeURIComponent(comp.previous_run_id)+"/results"):[];
    var oldByCase={};oldResults.forEach(function(r){oldByCase[r.case_id]=r;});
    var diffByCase={};(comp.visual_changes||[]).forEach(function(d){diffByCase[d.case_id]=d;});
    var cards=results.filter(function(r){return r.evidence.screenshot;}).slice(0,40).map(function(r){
      var url="/api/evidence/"+encodeURIComponent(run.id)+"/"+encodeURIComponent(r.evidence.screenshot);
      var old=oldByCase[r.case_id];
      var oldUrl=old&&old.evidence.screenshot?
        "/api/evidence/"+encodeURIComponent(comp.previous_run_id)+"/"+encodeURIComponent(old.evidence.screenshot):null;
      var diff=diffByCase[r.case_id];
      var label=diff?("<strong>"+esc((diff.changed_fraction*100).toFixed(2))+
          "% pixels changed</strong> · review"):("No material visual difference recorded");
      return '<div class="card"><h3>'+esc(r.title)+'</h3>'+
        '<div class="grid two"><div><p>Current build</p><a target="_blank" rel="noopener" href="'+url+
        '"><img loading="lazy" style="width:100%;border:1px solid #3b5067;border-radius:7px" src="'+url+
        '" alt="Current screenshot"></a></div>'+
        (oldUrl?'<div><p>Previous build</p><a target="_blank" rel="noopener" href="'+oldUrl+
        '"><img loading="lazy" style="width:100%;border:1px solid #3b5067;border-radius:7px" src="'+oldUrl+
        '" alt="Previous screenshot"></a></div>':'<div><p>No matching previous screenshot</p></div>')+
        '</div><p>'+label+'</p></div>';
    });
    return heading("Visual comparison","Side-by-side screenshots with basic pixel-change detection. Differences are review items, not automatic failures.")+
      '<div class="card">'+runPicker(runs)+'</div><div class="spacer"></div>'+
      (cards.length?'<div style="display:grid;gap:16px">'+cards.join("")+'</div>':empty("No screenshots saved for this build."))+
      '<div class="note warning">Changes above 1% are flagged for review. Dynamic text, animations, rendering differences or layout shifts may be legitimate. Approved image masks and configurable thresholds are not implemented.</div>';
  }
  async function viewDefects(){
    if(!S.appId)return needApp();
    var rows=await api("/defects?application_id="+encodeURIComponent(S.appId));
    return heading("Defect management","Track newly introduced, recurring, reopened and fixed failures with linked execution evidence.")+
      '<div class="grid three">'+stat("Tracked defects",rows.length)+
      stat("Open / reopened",rows.filter(function(x){return x.state==="open"||x.state==="reopened";}).length)+
      stat("Fixed",rows.filter(function(x){return x.state==="fixed";}).length)+"</div>"+
      section("Defect register",table(["Defect","Severity","State","Last seen","Actions"],rows.map(function(d){
        return [esc(d.title),badge(d.severity),badge(d.state),when(d.last_seen),button("Inspect","view-defect",d.id)];
      })));
  }
  async function viewDefectDetail(){
    if(!S.appId)return needApp();
    var rows=await api("/defects?application_id="+encodeURIComponent(S.appId));
    var d=rows.find(function(x){return x.id===S.defectId;})||rows[0];
    if(!d)return heading("Defect details","Diagnosis and lifecycle information.")+empty("No defect is recorded.");
    S.defectId=d.id;
    return heading("Defect details","A failed test confirms that an assertion failed. Root-cause analysis still requires engineering review.")+
      '<div class="grid two"><div class="card"><h2>'+esc(d.title)+'</h2>'+
      '<p>'+badge(d.state)+' '+badge(d.severity)+'</p><p>First seen: '+when(d.first_seen)+'</p>'+
      '<p>Last seen: '+when(d.last_seen)+'</p><p>Latest run: <span class="code">'+esc(d.run_id)+'</span></p>'+
      '<h3>Observed details</h3><div class="mono-box">'+esc(JSON.stringify(d.details,null,2))+'</div></div>'+
      buildForm("defect-status",'<label>Lifecycle state</label><select name="state">'+
      ["open","investigating","fixed","reopened","accepted"].map(function(s){
        return '<option value="'+s+'"'+(s===d.state?" selected":"")+'>'+s+'</option>';
      }).join("")+'</select><p class="help">Automatic regression results may subsequently reopen previously fixed defects.</p>',"Update defect")+'</div>';
  }
  async function viewHistory(){
    if(!S.appId)return needApp();
    var runs=await api("/runs?application_id="+encodeURIComponent(S.appId));
    return heading("Execution history","Every build execution and recorded result is retained for longitudinal regression analysis.")+
      table(["Build","Time","Scope","Status","Passed / Failed","Actions"],runs.map(function(r){
        var summary=r.summary||{};
        return [esc(r.build_label),when(r.started_at),esc(r.scope),badge(r.status),
          esc((summary.passed||0)+ " / "+(summary.failed||0)),button("Results","view-run",r.id)+" "+
          button("Report","view-report",r.id)];
      }));
  }
  async function viewReport(){
    if(!S.appId)return needApp();
    var runs=await api("/runs?application_id="+encodeURIComponent(S.appId));
    if(!runs.length)return heading("Unified QA report","A single narrative combining coverage, results, changed values, evidence and recommendations.")+empty("Run a test to generate a report.");
    var run=latestRun(runs);if(!run){run=runs[0];S.runId=run.id;}
    var data=await api("/reports/"+encodeURIComponent(run.id));
    var summary=data.run.summary||{};
    var results=data.results||[];
    var links=["html","pdf","xlsx"].map(function(f){
      return '<a class="btn" href="/api/reports/'+attr(run.id)+'/export/'+f+'">Export '+f.toUpperCase()+'</a>';
    }).join(" ");
    return heading("Unified QA report","This combined report covers outcomes, changes, evidence, possible impact and retest guidance.",
      links)+
      '<div class="card">'+runPicker(runs)+'<p>'+statusRun(run)+' · '+when(run.started_at)+'</p>'+
      button("Approve baseline","approve-baseline",run.id)+" "+button("Retest all","retest",run.id)+" "+button("Retest failures","retest-failed",run.id)+" "+button("Generate AI report","ai-report",run.id)+'</div><div class="spacer"></div>'+
      '<div class="grid three">'+stat("Passed",summary.passed||0)+stat("Failed",summary.failed||0)+
      stat("Coverage: approved",data.coverage.approved_cases)+"</div>"+
      section("Evidence and recommended next actions",table(["Scenario","Expected","Actual","Suggested investigation"],results.map(function(r){
        var actual=r.actual||{},error=actual.error||"Assertion satisfied";
        var fix=actual.error?"Inspect the screenshot and trace, validate selectors, server logs, role and application behavior.":"No repair required";
        return [esc(r.title),esc(r.expected),'<span class="code">'+esc(short(error,140))+'</span>',esc(fix)];
      })))+
      (data.ai_analysis?section("AI analysis — review required",'<div class="mono-box">'+esc(data.ai_analysis.text)+'</div>'):"")+section("Historical comparison",'<div class="mono-box">'+esc(JSON.stringify(summary.comparison||{},null,2))+'</div>')+
      '<div class="note">Possible business impact and root-cause hypotheses must be reviewed with the application owner. The report does not present inferences as confirmed defects.</div>';
  }
  async function viewSchedules(){
    if(!S.appId)return needApp();
    var rows=await api("/schedules?application_id="+encodeURIComponent(S.appId));
    return heading("Scheduled testing","Local scheduler creates approved-suite runs at a defined interval; no external cron SaaS needed.")+
      buildForm("schedule",'<div class="form-grid"><div><label>Schedule name</label><input name="name" value="Daily regression" required></div>'+
      '<div><label>Interval (minutes)</label><input name="interval_minutes" type="number" min="5" value="1440" required></div>'+
      '<div class="full"><label>Build prefix</label><input name="build_prefix" value="daily" required></div></div>',"Create schedule")+
      section("Schedules",table(["Name","Frequency","Next execution","Enabled","Actions"],rows.map(function(r){
        return [esc(r.name),esc(r.interval_minutes)+" min",when(r.next_at),r.enabled?badge("approved"):badge("draft"),
          button(r.enabled?"Pause":"Resume","toggle-schedule",r.id)];
      })));
  }
  async function viewTestData(){
    if(!S.appId)return needApp();
    var rows=await api("/test-data?application_id="+encodeURIComponent(S.appId));
    return heading("Test data management","Persist named, non-sensitive JSON fixtures for designing reproducible test scenarios.")+
      buildForm("test-data",'<label>Fixture name</label><input name="name" required placeholder="Sample invoice">'+
      '<label>JSON data (never store passwords here)</label>'+textarea("content",'{"invoice_id":"INV-001","expected_total":"150.00"}',8),
      "Save fixture")+
      section("Saved fixtures",table(["Name","Data","Identifier"],rows.map(function(r){
        return [esc(r.name),'<div class="mono-box">'+esc(JSON.stringify(r.content,null,2))+'</div>',
          '<span class="code">'+esc(short(r.id,14))+'</span>'];
      })));
  }
  async function viewEnvironments(){
    if(!S.appId)return needApp();
    var rows=await api("/environments?application_id="+encodeURIComponent(S.appId));
    return heading("Environment management","Record the environments available for QA investigation and controlled testing.")+
      buildForm("environment",'<div class="form-grid"><div><label>Environment name</label>'+
      '<input name="name" value="Staging" required></div><div><label>Base URL</label>'+
      '<input name="base_url" type="url" placeholder="https://staging.internal" required></div></div>',"Add environment")+
      section("Configured environments",table(["Environment","URL"],rows.map(function(r){
        return [esc(r.name),'<span class="code">'+esc(r.base_url)+'</span>'];
      })))+'<div class="note">Environment registrations are descriptive. Application target changes must be deliberate and are not silently applied to existing test definitions.</div>';
  }
  async function viewAI(){
    var cfg=await api("/settings");
    var discovery=null;
    if(S.appId){
      var scans=await api("/discoveries?application_id="+encodeURIComponent(S.appId));
      scans.sort(function(a,b){return b.started_at.localeCompare(a.started_at);});
      discovery=scans.find(function(r){return r.status==="completed";});
    }
    return heading("AI & worker configuration","Private local-model analysis and reviewed draft generation. Only validated deterministic actions are executable.")+
      '<div class="grid two"><div class="card"><h2>Local inference status</h2><p>'+
      badge(cfg.local_ai_configured?"approved":"draft")+" "+button("Test connection","ai-connect")+'</p><p>Model: '+esc(cfg.local_ai_model||"Not configured")+'</p>'+
      '<p>Endpoint is configured exclusively with server environment variables and must be loopback HTTP.</p></div>'+
      '<div class="card"><h2>Playwright workers</h2><p>Two local worker threads; every case uses a separate browser context.</p>'+
      '<p>Chromium and native dependencies must be provisioned during offline installation.</p></div></div><div class="spacer"></div>'+
      (S.appId?'<div class="grid two">'+
       buildForm("ai",'<label>Coverage analysis prompt</label>'+textarea("context",
        "Identify additional accessibility, field validation and authorization scenarios.",6)+
        '<p class="help">Plain-language proposals; never executed automatically.</p>',"Request local suggestions")+
       (discovery?buildForm("ai-generate",'<label>Focus for proposed test cases</label>'+
        textarea("focus","Analyze regression risk and generate additional assert-only cases.",6)+
        '<p class="help">Uses the latest completed discovery. Candidates are validated against known page URLs and the assertion-only DSL. All accepted cases remain Draft.</p>',
        "Generate AI draft cases"):empty("Complete discovery to enable local AI draft generation."))+
       '</div>':empty("Register an application before requesting local analysis."))+
      '<div class="spacer"></div><div class="card" id="ai-result"><h2>Suggestions</h2><p>Set QA_LOCAL_LLM_URL and QA_LOCAL_LLM_MODEL on your offline server.</p></div>';
  }
  async function viewAudit(){
    var rows;
    try{rows=await api("/audit");}catch(e){return heading("Audit logs","Permission-controlled access to changes and operational actions.")+
      '<div class="note warning">'+esc(e.message)+'</div>';}
    return heading("Audit logs","Track sign-ins, approvals, scans, executions, baseline actions and administrative changes.")+
      table(["Timestamp","Actor","Action","Details"],rows.map(function(r){
        return [when(r.at),esc(r.actor),esc(r.action),'<span class="code">'+esc(short(r.details_json,160))+'</span>'];
      }));
  }
  async function viewSettings(){
    var cfg=await api("/settings");
    var users=[];
    try{users=await api("/users");}catch(e){}
    return heading("System settings","Local settings, RBAC and air-gapped operating controls.")+
      '<div class="grid two"><div class="card"><h2>Deployment configuration</h2>'+
      '<ul class="list"><li>Air-gapped mode: '+badge("approved")+'</li>'+
      '<li>External telemetry: disabled</li><li>Data directory: <span class="code">'+esc(cfg.data_dir)+'</span></li>'+
      '<li>Evidence directory: <span class="code">'+esc(cfg.evidence_dir)+'</span></li></ul></div>'+
      '<div class="card"><h2>Security model</h2><p>Role-based access: viewer, analyst, operator and admin.</p>'+
      '<p>Passwords use PBKDF2-SHA256 and sessions are stored by hash, not raw token.</p>'+
      '<p>Bind to 127.0.0.1 by default. Configure TLS at a trusted reverse proxy for remote use.</p></div></div>'+
      section("Local users",table(["Username","Role","Created"],users.map(function(u){
        return [esc(u.username),badge(u.role),when(u.created_at)];
      })))+(S.user.role==="admin"?'<div class="spacer"></div>'+
      buildForm("user",'<div class="form-grid"><div><label>New username</label><input name="username" minlength="3" required></div>'+
      '<div><label>Role</label><select name="role"><option>viewer</option><option>analyst</option><option>operator</option><option>admin</option></select></div>'+
      '<div class="full"><label>Initial password (12+ characters)</label><input type="password" minlength="12" name="password" required></div></div>',
      "Create user"):"");
  }
  var VIEWS={
    overview:viewOverview,applications:viewApplications,register:viewRegister,
    discovery:viewDiscovery,map:viewMap,configuration:viewConfiguration,
    generation:viewGeneration,cases:viewCases,"case-detail":viewCaseDetail,
    execution:viewExecution,results:viewResults,coverage:viewCoverage,comparison:viewComparison,
    visual:viewVisual,defects:viewDefects,"defect-detail":viewDefectDetail,
    history:viewHistory,report:viewReport,schedules:viewSchedules,
    "test-data":viewTestData,environments:viewEnvironments,ai:viewAI,audit:viewAudit,settings:viewSettings
  };
  async function render(){
    if(!S.user){showLogin(true);return;}
    showLogin(false);navPaint();
    $("#content").innerHTML='<div class="loading">Loading '+esc(S.page.replace(/-/g," "))+'…</div>';
    try{var html=await VIEWS[S.page]();$("#content").innerHTML=html;}
    catch(error){$("#content").innerHTML=heading("Unable to load page","The server returned an error.")+
      '<div class="note warning">'+esc(error.message)+'</div>'+button("Retry","refresh");}
  }
  async function handleAction(action,id){
    if(action==="retest"||action==="retest-failed"){var run=await api("/runs/"+id+"/retest?failed_only="+(action==="retest-failed"),"POST");S.runId=run.id;toast("Retest queued");return navigate("results");}
    if(action==="ai-report"){toast("Generating local AI analysis");await api("/reports/"+id+"/ai","POST");return render();}
    if(action==="ai-connect"){await api("/ai/connection","POST");toast("Local model connected");return;}
    if(action==="refresh"){return render();}
    if(action==="open-register"){return navigate("register");}
    if(action==="create-case-page"){S.caseId="";return navigate("case-detail");}
    if(action==="select-app"||action==="scan-app"){
      S.appId=id;navPaint();
      if(action==="scan-app"){var scan=await api("/discoveries","POST",{application_id:id,role:"anonymous"});
        S.discoveryId=scan.id;toast("Discovery queued");return navigate("discovery");}
      return render();
    }
    if(action==="view-discovery"){S.discoveryId=id;return navigate("map");}
    if(action==="generate"){var result=await api("/discoveries/"+id+"/generate","POST");toast(result.created_count+" draft cases created");return navigate("cases");}
    if(action==="view-case"){S.caseId=id;return navigate("case-detail");}
    if(action==="approve-case"||action==="draft-case"){
      await api("/cases/"+id,"PATCH",{status:action==="approve-case"?"approved":"draft"});
      toast("Approval updated");return render();
    }
    if(action==="view-run"){S.runId=id;return navigate("results");}
    if(action==="view-report"){S.runId=id;return navigate("report");}
    if(action==="view-defect"){S.defectId=id;return navigate("defect-detail");}
    if(action==="toggle-schedule"){await api("/schedules/"+id+"/toggle","PATCH");toast("Schedule updated");return render();}
    if(action==="approve-baseline"){await api("/runs/"+id+"/baseline","POST");toast("Approved baseline recorded");return render();}
  }
  async function handleForm(form){
    var type=form.dataset.form;
    var fd=new FormData(form);
    var obj=Object.fromEntries(fd.entries());
    if(type==="register"){
      var app=await api("/applications","POST",obj);S.appId=app.id;await reloadApps();toast("Application registered");
      return navigate("discovery");
    }
    if(type==="discovery"){
      var discovery=await api("/discoveries","POST",{application_id:S.appId,role:obj.role||"anonymous"});
      S.discoveryId=discovery.id;toast("Discovery queued");return render();
    }
    if(type==="generation"){
      var selectedPages=Array.from(form.querySelectorAll('input[name="page"]:checked')).map(function(x){return x.value;});
      var selectedFeatures=Array.from(form.querySelectorAll('input[name="feature"]:checked')).map(function(x){return x.value;});
      var filter=obj.mode==="selected"?{page_urls:selectedPages,features:selectedFeatures}:{};
      var generated=await api("/discoveries/"+obj.discovery_id+"/generate","POST",filter);
      toast(generated.created_count+" new draft cases");return navigate("cases");
    }
    if(type==="create-case"){
      var steps=JSON.parse(obj.steps);
      var created=await api("/cases","POST",{application_id:S.appId,title:obj.title,
        page_url:obj.page_url,feature:obj.feature,expected:obj.expected,steps:steps});
      S.caseId=created.id;toast("Draft created");return render();
    }
    if(type==="edit-case"){
      await api("/cases/"+S.caseId,"PATCH",{steps:JSON.parse(obj.steps)});
      toast("Steps updated; approval reset to draft");return render();
    }
    if(type==="execution"){
      var mode=obj.mode;
      var selected=Array.from(form.querySelectorAll('input[name="case"]:checked')).map(function(x){return x.value;});
      var run=await api("/runs","POST",{application_id:S.appId,build_label:obj.build_label,
        case_ids:mode==="all"?null:selected});
      S.runId=run.id;toast("Test execution queued");return navigate("results");
    }
    if(type==="defect-status"){
      await api("/defects/"+S.defectId,"PATCH",{state:obj.state});toast("Defect state updated");return render();
    }
    if(type==="schedule"){
      await api("/schedules","POST",{application_id:S.appId,name:obj.name,
        interval_minutes:Number(obj.interval_minutes),build_prefix:obj.build_prefix});
      toast("Local schedule created");return render();
    }
    if(type==="test-data"){
      await api("/test-data","POST",{application_id:S.appId,name:obj.name,content:JSON.parse(obj.content)});
      toast("Fixture saved");return render();
    }
    if(type==="environment"){
      await api("/environments","POST",{application_id:S.appId,name:obj.name,base_url:obj.base_url});
      toast("Environment saved");return render();
    }
    if(type==="user"){
      await api("/users","POST",obj);toast("Local user created");return render();
    }
    if(type==="ai-generate"){
      var scans=await api("/discoveries?application_id="+encodeURIComponent(S.appId));
      scans.sort(function(a,b){return b.started_at.localeCompare(a.started_at);});
      var completed=scans.find(function(r){return r.status==="completed";});
      if(!completed)throw new Error("A completed discovery is required");
      var proposals=await api("/ai/generate","POST",{application_id:S.appId,discovery_id:completed.id,focus:obj.focus});
      toast(proposals.created_count+" AI draft cases created; "+proposals.rejected_count+" rejected");
      return navigate("cases");
    }
    if(type==="ai"){
      var suggestion=await api("/ai/suggest","POST",{application_id:S.appId,context:obj.context});
      $("#ai-result").innerHTML="<h2>Local AI suggestions (review only)</h2><div class='mono-box'>"+
        esc(suggestion.suggestion)+"</div>";
      return;
    }
  }
  document.addEventListener("click",async function(event){
    var target=event.target.closest("[data-page],[data-action]");
    if(!target)return;
    try{if(target.dataset.page){navigate(target.dataset.page);}
      else if(target.dataset.action){await handleAction(target.dataset.action,target.dataset.id);}}
    catch(error){toast(error.message,true);}
  });
  document.addEventListener("submit",async function(event){
    if(event.target.id==="login-form"){
      event.preventDefault();$("#login-error").textContent="";
      var fields=new FormData(event.target);
      try{S.user=await api("/login","POST",{username:fields.get("username"),password:fields.get("password")});
        await reloadApps();navigate("overview");}catch(error){$("#login-error").textContent=error.message;}
      return;
    }
    if(event.target.dataset.form){
      event.preventDefault();var submit=event.target.querySelector('button[type="submit"]');
      if(submit)submit.disabled=true;
      try{await handleForm(event.target);}
      catch(error){toast(error.message,true);}
      finally{if(submit)submit.disabled=false;}
    }
  });
  $("#global-app").addEventListener("change",function(event){S.appId=event.target.value;S.runId="";S.caseId="";render();});
  $("#logout").addEventListener("click",async function(){
    try{await api("/logout","POST");}catch(e){}
    S.user=null;showLogin(true);
  });
  document.addEventListener("change",function(event){
    if(event.target.id==="run-picker"){S.runId=event.target.value;render();}
    if(event.target.id==="generation-discovery-picker"){S.discoveryId=event.target.value;render();}
  });
  async function initialize(){
    S.page=(window.location.hash||"#overview").slice(1);
    if(!VIEWS[S.page])S.page="overview";
    try{S.user=await api("/session");await reloadApps();render();}
    catch(error){showLogin(true);$("#content").innerHTML=heading("Secure local workspace","Sign in to access QA capabilities.");}
  }
  window.addEventListener("hashchange",function(){var page=window.location.hash.slice(1);
    if(page!==S.page&&VIEWS[page])navigate(page);});
  initialize();
})();
