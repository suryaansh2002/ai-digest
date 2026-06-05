"""Admin API + light dashboard (T5) — operator tooling, NOT user-facing.

Read-only JSON over the accounts/messages/usage/reports collections, plus a few actions
(grant / cancel / trigger a run) that replace the retired Telegram admin commands. Everything is
gated by an `X-Admin-Key` header (`settings.admin_key`, falling back to `api_key`). The dashboard
at `GET /admin/ui` is a single self-contained HTML page that prompts for the key (kept in the
browser) and calls this API — no separate stack. Keep it minimal (NEXT_STEPS §11).
"""
from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException, Query
from fastapi.responses import HTMLResponse

from app.config import settings

router = APIRouter(prefix="/admin", tags=["admin"])


def _auth(x_admin_key: str | None) -> None:
    key = settings.admin_key or settings.api_key
    if not key:
        raise HTTPException(status_code=503, detail="admin key not configured")
    if x_admin_key != key:
        raise HTTPException(status_code=401, detail="invalid admin key")


@router.get("/stats")
async def stats(x_admin_key: str | None = Header(default=None)):
    _auth(x_admin_key)
    from app.db import accounts
    async def c(q):
        return await accounts.count_documents(q)
    return {
        "accounts": await c({}),
        "active": await c({"status": "active"}),
        "onboarding": await c({"status": "onboarding"}),
        "paused": await c({"status": "paused"}),
        "canceled": await c({"status": "canceled"}),
        "paid": await c({"paid.active": True}),
        "editions": {"tech": await c({"editions": "tech"}),
                     "business": await c({"editions": "business"})},
        "billing_enabled": settings.billing_enabled,
    }


@router.get("/users")
async def list_users(x_admin_key: str | None = Header(default=None),
                     limit: int = Query(default=100, ge=1, le=500)):
    _auth(x_admin_key)
    from app.db import accounts
    cur = accounts.find(
        {}, {"email": 1, "status": 1, "editions": 1, "paid": 1,
             "telegram_username": 1, "created_at": 1},
    ).sort("created_at", -1).limit(limit)
    return [{"chat_id": d["_id"], **{k: v for k, v in d.items() if k != "_id"}} async for d in cur]


@router.get("/users/{chat_id}")
async def user_detail(chat_id: int, x_admin_key: str | None = Header(default=None)):
    _auth(x_admin_key)
    from app.db import accounts
    d = await accounts.find_one({"_id": chat_id})
    if not d:
        raise HTTPException(status_code=404, detail="no such account")
    d["chat_id"] = d.pop("_id")
    return d


@router.get("/users/{chat_id}/messages")
async def user_messages(chat_id: int, x_admin_key: str | None = Header(default=None),
                        limit: int = Query(default=200, ge=1, le=1000)):
    _auth(x_admin_key)
    from app.db import messages
    cur = messages.find({"chat_id": chat_id}, {"_id": 0}).sort("ts", 1).limit(limit)
    return [d async for d in cur]


@router.get("/usage")
async def usage(x_admin_key: str | None = Header(default=None),
                days: int = Query(default=7, ge=1, le=365)):
    _auth(x_admin_key)
    from app.pipeline import usage_summary
    return await usage_summary(days)


@router.get("/reports")
async def list_reports(x_admin_key: str | None = Header(default=None),
                       limit: int = Query(default=50, ge=1, le=200)):
    _auth(x_admin_key)
    from app.db import reports
    cur = reports.find({}, {"pdf": 0, "body": 0}).sort("week_end", -1).limit(limit)
    return [d async for d in cur]


@router.post("/reports/{report_id}/send")
async def send_report(report_id: str, x_admin_key: str | None = Header(default=None)):
    """Force-send a (e.g. QA-held) report's stored PDF to its recipient — Telegram + email."""
    _auth(x_admin_key)
    from app import telegram
    from app.db import reports
    from app.mailer import send_email
    from app.weekly import WeeklyReport, render_weekly_email_cover
    d = await reports.find_one({"_id": report_id})
    if not d:
        raise HTTPException(status_code=404, detail="no such report")
    pdf = d.get("pdf")
    if not pdf:
        raise HTTPException(status_code=400, detail="report has no rendered PDF")
    week_end = d.get("week_end", "")
    fn = f"ai-weekly-{week_end}.pdf"
    delivered: list[str] = []
    if d.get("recipient_chat_id"):
        if await telegram.send_document(bytes(pdf), fn, caption=f"Your weekly briefing — {week_end}",
                                        chat_id=d["recipient_chat_id"]):
            delivered.append("telegram")
    if d.get("recipient_email"):
        rep = WeeklyReport(profile_key=d.get("profile_key", "custom"), body=d.get("body", ""),
                           cited=d.get("cited", []), items=[], model=d.get("model", ""),
                           profile=d.get("profile", {}))
        if await send_email(d["recipient_email"], f"Your Week in AI — {week_end}",
                            render_weekly_email_cover(rep), attachments=[(fn, bytes(pdf), "pdf")]):
            delivered.append("email")
    await reports.update_one({"_id": report_id}, {"$set": {"delivered": True}})
    return {"ok": True, "report_id": report_id, "delivered": delivered}


@router.post("/users/{chat_id}/grant")
async def grant(chat_id: int, x_admin_key: str | None = Header(default=None)):
    _auth(x_admin_key)
    from app.accounts import set_paid
    acct = await set_paid(chat_id, True)
    if not acct:
        raise HTTPException(status_code=404, detail="no such account")
    acct["chat_id"] = acct.pop("_id")
    return acct


@router.post("/users/{chat_id}/cancel")
async def cancel(chat_id: int, x_admin_key: str | None = Header(default=None)):
    _auth(x_admin_key)
    from app.accounts import set_status
    acct = await set_status(chat_id, "canceled")
    if not acct:
        raise HTTPException(status_code=404, detail="no such account")
    acct["chat_id"] = acct.pop("_id")
    return acct


@router.post("/run")
async def run_now(x_admin_key: str | None = Header(default=None),
                  edition: str = Query(default="tech"),
                  preview: bool = Query(default=False)):
    """Trigger a run now (admin). edition: tech | business | weekly. preview=True is admin-only
    (no broadcast / no writes) — the safe way to test; preview=False BROADCASTS to subscribers."""
    _auth(x_admin_key)
    if edition == "business":
        from app.pipeline_business import run_pipeline
        return await run_pipeline(preview=preview)
    if edition == "weekly":
        from app.weekly_run import run_weekly_business
        return await run_weekly_business(preview=preview)
    from app.pipeline import run_pipeline
    return await run_pipeline(preview=preview)


_DASHBOARD_HTML = """<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI Digest — Admin</title><style>
body{font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif;margin:0;background:#0f1115;color:#e6e6ea}
header{background:#161922;padding:10px 18px;border-bottom:1px solid #262a36;display:flex;gap:10px;align-items:center;flex-wrap:wrap}
header h1{font-size:15px;margin:0 8px 0 0;color:#b3a9f7;letter-spacing:.5px}
.wrap{display:flex;height:calc(100vh - 92px)}
.left{width:44%;overflow:auto;border-right:1px solid #262a36}
.right{flex:1;overflow:auto;padding:14px 18px}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{text-align:left;padding:7px 10px;border-bottom:1px solid #1d212b;vertical-align:top}
th{color:#8b90a0;font-weight:600;position:sticky;top:0;background:#0f1115}
tr.u:hover{background:#161922;cursor:pointer}
#stats{padding:9px 14px;border-bottom:1px solid #1d212b}
.stat{display:inline-block;background:#161922;border:1px solid #262a36;border-radius:6px;padding:3px 8px;margin:0 5px 5px 0;font-size:12px}
.stat b{color:#b3a9f7}
button{background:#4f46e5;color:#fff;border:0;border-radius:5px;padding:5px 10px;font-size:12px;cursor:pointer;margin:0 6px 4px 0}
button.gray{background:#2a2f3c}button.red{background:#6f2a2a}
pre{white-space:pre-wrap;word-break:break-word;background:#161922;border:1px solid #262a36;border-radius:6px;padding:10px;font-size:12px}
.msg{padding:4px 0;border-bottom:1px solid #1d212b;font-size:12px}
.msg .in{color:#7fd1a6}.msg .out{color:#8b90a0}
.pill{font-size:11px;padding:1px 6px;border-radius:10px;background:#2a2f3c}
.pill.active,.pill.yes{background:#1f6f43}.pill.onboarding{background:#5a4a1f}
.pill.canceled,.pill.paused,.pill.no{background:#6f2a2a}
small{color:#8b90a0}
</style></head><body>
<header><h1>AI DIGEST · ADMIN</h1>
<button onclick="tab('users')">Users</button><button onclick="tab('usage')">Usage</button>
<button onclick="tab('reports')">Reports</button>
<button class="gray" onclick="runrun('weekly',true)">Preview weekly</button>
<button class="gray" onclick="runrun('tech',true)">Preview tech</button>
<button class="red" onclick="runrun('tech',false)">Run tech (broadcast)</button>
<button class="red" onclick="runrun('business',false)">Run business</button></header>
<div id="stats"></div>
<div class="wrap"><div class="left"><table><thead><tr><th>email</th><th>status</th><th>ed</th><th>paid</th></tr></thead>
<tbody id="rows"></tbody></table></div><div class="right" id="panel"><small>Select a user, or pick a tab above.</small></div></div>
<script>
let KEY=localStorage.getItem('adminKey')||'';
function hdr(){return {'X-Admin-Key':KEY}}
async function api(path,opts){const r=await fetch('/admin'+path,{...(opts||{}),headers:hdr()});
 if(r.status===401||r.status===503){KEY=prompt('Admin key:')||'';localStorage.setItem('adminKey',KEY);return api(path,opts)}
 return r.json()}
const esc=s=>(s||'').toString().replace(/</g,'&lt;');
const pill=s=>'<span class="pill '+s+'">'+s+'</span>';
const panel=document.getElementById('panel');
async function loadStats(){const s=await api('/stats');
 document.getElementById('stats').innerHTML=['accounts','active','onboarding','paused','canceled','paid']
  .map(k=>'<span class="stat">'+k+' <b>'+s[k]+'</b></span>').join('')
  +'<span class="stat">tech <b>'+s.editions.tech+'</b></span><span class="stat">business <b>'+s.editions.business+'</b></span>'
  +'<span class="stat">billing <b>'+s.billing_enabled+'</b></span>';}
async function loadUsers(){const us=await api('/users');
 document.getElementById('rows').innerHTML=us.map(u=>'<tr class="u" onclick="show('+u.chat_id+')"><td>'+esc(u.email||'—')
  +'</td><td>'+pill(u.status||'?')+'</td><td>'+(u.editions||[]).join(',')+'</td><td>'+pill(u.paid&&u.paid.active?'yes':'no')+'</td></tr>').join('');}
async function show(id){const u=await api('/users/'+id);const m=await api('/users/'+id+'/messages?limit=200');
 panel.innerHTML='<h3>'+esc(u.email||'—')+' <small>('+id+')</small></h3>'+pill(u.status)+' · editions: '+(u.editions||[]).join(',')
  +'<div style="margin:10px 0"><button onclick="act('+id+',\\'grant\\')">Grant paid</button>'
  +'<button class="gray" onclick="act('+id+',\\'cancel\\')">Cancel</button></div>'
  +'<b>Profile</b><pre>'+esc(JSON.stringify(u.profile||{},null,1))+'</pre>'
  +'<b>Transcript ('+m.length+')</b><div>'+m.map(x=>'<div class="msg"><span class="'+x.direction+'">['
  +x.direction+'/'+x.kind+']</span> '+esc((x.text||'').slice(0,500))+'</div>').join('')+'</div>';}
async function act(id,what){await api('/users/'+id+'/'+what,{method:'POST'});await loadStats();await loadUsers();await show(id)}
async function tab(t){
 if(t==='users'){panel.innerHTML='<small>Select a user from the left.</small>';return;}
 if(t==='usage'){const u=await api('/usage?days=30');
  panel.innerHTML='<h3>Usage (30d)</h3><div>'+u.total_calls+' calls · '+u.total_tokens.toLocaleString()
   +' tokens · est <b>$'+u.total_cost_usd.toFixed(4)+'</b></div><b>By task</b><pre>'
   +esc(u.by_task.map(d=>d._id+': '+d.calls+' · '+d.tokens.toLocaleString()+' tok · $'+d.cost.toFixed(4)).join('\\n'))
   +'</pre><b>By model</b><pre>'+esc(u.by_model.map(d=>d._id+': $'+d.cost.toFixed(4)).join('\\n'))+'</pre>';}
 if(t==='reports'){const rs=await api('/reports?limit=50');
  panel.innerHTML='<h3>Weekly reports</h3>'+(rs.length?'':'<small>None yet.</small>')+rs.map(r=>{
   const ok=r.qa&&r.qa.passed;const held=r.qa&&!r.qa.passed;
   return '<div class="msg"><b>'+esc(r.recipient)+'</b> · '+esc(r.week_end)+' · QA '+pill(ok?'yes':'no')
    +' · '+(r.delivered?pill('active'):pill('no'))+(held&&!r.delivered?
      ' <button onclick="sendrep(\\''+r._id+'\\')">Send anyway</button>':'')+'</div>';}).join('');}
}
async function sendrep(id){if(!confirm('Send this report to its recipient?'))return;
 const r=await api('/reports/'+encodeURIComponent(id)+'/send',{method:'POST'});alert('Sent: '+(r.delivered||[]).join(', ')||'nothing');tab('reports');}
async function runrun(ed,prev){
 if(!prev&&!confirm('This RUNS + BROADCASTS the '+ed+' digest to all subscribers. Continue?'))return;
 panel.innerHTML='<small>Running '+ed+(prev?' (preview)':' (broadcast)')+'…</small>';
 const r=await api('/run?edition='+ed+'&preview='+prev,{method:'POST'});
 panel.innerHTML='<h3>Run '+ed+'</h3><pre>'+esc(JSON.stringify(r,null,1))+'</pre>';loadStats();}
loadStats();loadUsers();
</script></body></html>"""


@router.get("/ui", response_class=HTMLResponse)
async def dashboard():
    """The admin dashboard shell (prompts for the key in-browser; data via the key-gated API)."""
    return HTMLResponse(_DASHBOARD_HTML)
