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
                  edition: str = Query(default="tech")):
    """Trigger a run now (admin). edition: tech | business | weekly."""
    _auth(x_admin_key)
    if edition == "business":
        from app.pipeline_business import run_pipeline
        return await run_pipeline()
    if edition == "weekly":
        from app.weekly_run import run_weekly_business
        return await run_weekly_business()
    from app.pipeline import run_pipeline
    return await run_pipeline()


_DASHBOARD_HTML = """<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI Digest — Admin</title><style>
body{font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif;margin:0;background:#0f1115;color:#e6e6ea}
header{background:#161922;padding:12px 18px;border-bottom:1px solid #262a36;display:flex;gap:12px;align-items:center}
header h1{font-size:15px;margin:0;color:#b3a9f7;letter-spacing:.5px}
.wrap{display:flex;height:calc(100vh - 49px)}
.left{width:46%;overflow:auto;border-right:1px solid #262a36}
.right{flex:1;overflow:auto;padding:14px 18px}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{text-align:left;padding:7px 10px;border-bottom:1px solid #1d212b}
th{color:#8b90a0;font-weight:600;position:sticky;top:0;background:#0f1115}
tr.u:hover{background:#161922;cursor:pointer}
.stat{display:inline-block;background:#161922;border:1px solid #262a36;border-radius:6px;padding:4px 9px;margin:0 6px 6px 0;font-size:12px}
.stat b{color:#b3a9f7}
button{background:#4f46e5;color:#fff;border:0;border-radius:5px;padding:5px 10px;font-size:12px;cursor:pointer;margin-right:6px}
button.gray{background:#2a2f3c}
input{background:#161922;border:1px solid #262a36;color:#e6e6ea;border-radius:5px;padding:6px 9px}
pre{white-space:pre-wrap;word-break:break-word;background:#161922;border:1px solid #262a36;border-radius:6px;padding:10px;font-size:12px}
.msg{padding:4px 0;border-bottom:1px solid #1d212b;font-size:12px}
.msg .in{color:#7fd1a6}.msg .out{color:#8b90a0}
.pill{font-size:11px;padding:1px 6px;border-radius:10px;background:#2a2f3c}
.pill.active{background:#1f6f43}.pill.onboarding{background:#5a4a1f}.pill.canceled,.pill.paused{background:#6f2a2a}
small{color:#8b90a0}
</style></head><body>
<header><h1>AI DIGEST · ADMIN</h1><span id="bar"></span></header>
<div class="wrap"><div class="left"><div id="stats" style="padding:12px 14px"></div>
<table><thead><tr><th>email</th><th>status</th><th>editions</th><th>paid</th></tr></thead>
<tbody id="rows"></tbody></table></div><div class="right" id="detail"><small>Select a user.</small></div></div>
<script>
let KEY=localStorage.getItem('adminKey')||'';
function hdr(){return {'X-Admin-Key':KEY}}
async function api(path,opts){const r=await fetch('/admin'+path,{...(opts||{}),headers:hdr()});
 if(r.status===401||r.status===503){KEY=prompt('Admin key:')||'';localStorage.setItem('adminKey',KEY);return api(path,opts)}
 return r.json()}
function pill(s){return '<span class="pill '+s+'">'+s+'</span>'}
async function load(){
 const s=await api('/stats');
 document.getElementById('stats').innerHTML=
  ['accounts','active','onboarding','paused','canceled','paid'].map(k=>'<span class="stat">'+k+' <b>'+s[k]+'</b></span>').join('')
  +'<span class="stat">tech <b>'+s.editions.tech+'</b></span><span class="stat">business <b>'+s.editions.business+'</b></span>'
  +'<span class="stat">billing <b>'+s.billing_enabled+'</b></span>';
 const us=await api('/users');
 document.getElementById('rows').innerHTML=us.map(u=>'<tr class="u" onclick="show('+u.chat_id+')"><td>'+(u.email||'—')
  +'</td><td>'+pill(u.status||'?')+'</td><td>'+(u.editions||[]).join(',')+'</td><td>'+(u.paid&&u.paid.active?'yes':'no')+'</td></tr>').join('');
}
async function show(id){
 const u=await api('/users/'+id);const m=await api('/users/'+id+'/messages?limit=200');
 document.getElementById('detail').innerHTML=
  '<h3>'+(u.email||'—')+' <small>('+id+')</small></h3>'+pill(u.status)+' editions: '+(u.editions||[]).join(',')
  +'<div style="margin:10px 0"><button onclick="act('+id+',\\'grant\\')">Grant paid</button>'
  +'<button class="gray" onclick="act('+id+',\\'cancel\\')">Cancel</button></div>'
  +'<b>Profile</b><pre>'+JSON.stringify(u.profile||{},null,1)+'</pre>'
  +'<b>Transcript ('+m.length+')</b><div>'+m.map(x=>'<div class="msg"><span class="'+x.direction+'">'
  +'['+x.direction+'/'+x.kind+']</span> '+(x.text||'').slice(0,400).replace(/</g,'&lt;')+'</div>').join('')+'</div>';
}
async function act(id,what){await api('/users/'+id+'/'+what,{method:'POST'});await load();await show(id)}
load();
</script></body></html>"""


@router.get("/ui", response_class=HTMLResponse)
async def dashboard():
    """The admin dashboard shell (prompts for the key in-browser; data via the key-gated API)."""
    return HTMLResponse(_DASHBOARD_HTML)
