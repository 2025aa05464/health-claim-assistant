"""HTTP API (FastAPI) + a minimal web chat page.

Owner: Member 4 (interface).

Run:
    uvicorn claim_assistant.api:app --reload --port 8000
Then open http://localhost:8000 (chat page) or http://localhost:8000/docs (Swagger UI).
In Codespaces, open the "Ports" tab and click the globe icon next to port 8000.

Endpoints:
    GET    /health                    liveness check
    POST   /chat                      {"session_id": "...", "message": "..."} -> reply + state summary
    GET    /sessions/{session_id}     current dialogue state (for debugging / the demo)
    DELETE /sessions/{session_id}     reset a conversation
    GET    /claims/{claim_id}         look up a registered mock claim
"""
from __future__ import annotations

from datetime import date

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from claim_assistant.dialogue import DialogueManager
from claim_assistant.services import ClaimService, PolicyService, RecordNotFoundError, ServiceUnavailableError
from claim_assistant.state import SessionStore


class ChatRequest(BaseModel):
    session_id: str = Field(default="web", max_length=64)
    message: str = Field(max_length=1000)


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    goal: str | None
    expected: str | None
    awaiting_confirmation: bool
    claim_id: str | None
    slots: dict


def create_app(dm: DialogueManager | None = None, store: SessionStore | None = None,
               today: date | None = None) -> FastAPI:
    dm = dm or DialogueManager(PolicyService(), ClaimService(), today=today)
    store = store or SessionStore()
    app = FastAPI(title="Health Insurance Claim Assistant (Group 154)", version="1.0.0")

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.post("/chat", response_model=ChatResponse)
    def chat(req: ChatRequest):
        state = store.load(req.session_id)
        reply = dm.handle(state, req.message)
        store.save(state)
        return ChatResponse(
            session_id=state.session_id, reply=reply, goal=state.goal, expected=state.expected,
            awaiting_confirmation=state.awaiting_confirmation, claim_id=state.claim_id,
            slots={k: str(v) for k, v in state.slots.items()},
        )

    @app.get("/sessions/{session_id}")
    def get_session(session_id: str):
        return store.load(session_id).to_dict()

    @app.delete("/sessions/{session_id}")
    def reset_session(session_id: str):
        store.delete(session_id)
        return {"session_id": session_id, "reset": True}

    @app.get("/claims/{claim_id}")
    def get_claim(claim_id: str):
        try:
            return dm.claims.get_claim(claim_id)
        except RecordNotFoundError as e:
            raise HTTPException(status_code=404, detail=str(e))
        except ServiceUnavailableError as e:
            raise HTTPException(status_code=503, detail=str(e))

    @app.get("/", response_class=HTMLResponse)
    def page():
        return CHAT_PAGE

    return app


CHAT_PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>Claim Assistant</title>
<style>
 body{font-family:system-ui,sans-serif;max-width:760px;margin:24px auto;padding:0 12px;background:#f6f7f9}
 h1{font-size:20px} #log{background:#fff;border:1px solid #ddd;border-radius:8px;padding:12px;height:60vh;overflow-y:auto}
 .u,.b{margin:8px 0;padding:8px 10px;border-radius:8px;white-space:pre-wrap}
 .u{background:#dbeafe;margin-left:20%} .b{background:#f1f5f9;margin-right:10%;font-family:ui-monospace,monospace;font-size:13px}
 form{display:flex;gap:8px;margin-top:10px} input{flex:1;padding:10px;font-size:15px} button{padding:10px 16px}
 small{color:#666}
</style></head><body>
<h1>Health Insurance Claim Assistant <small>(Group 154, synthetic data)</small></h1>
<div id="log"></div>
<form id="f"><input id="m" autocomplete="off" placeholder="e.g. I want to file a claim for my appendix surgery, policy HIP-2024-100001">
<button>Send</button><button type="button" id="r">Reset</button></form>
<script>
const sid = "web-" + Math.random().toString(36).slice(2, 8);
const log = document.getElementById("log");
function add(cls, text){const d=document.createElement("div");d.className=cls;d.textContent=text;log.appendChild(d);log.scrollTop=log.scrollHeight;}
document.getElementById("f").onsubmit = async (e) => {
  e.preventDefault(); const m = document.getElementById("m"); const text = m.value.trim(); if(!text) return;
  add("u", text); m.value = "";
  const r = await fetch("/chat", {method:"POST", headers:{"Content-Type":"application/json"},
                                   body: JSON.stringify({session_id: sid, message: text})});
  const j = await r.json(); add("b", j.reply || JSON.stringify(j));
};
document.getElementById("r").onclick = async () => { await fetch("/sessions/" + sid, {method:"DELETE"}); log.innerHTML=""; };
add("b", "Hello! I can file a health insurance claim, check coverage (with policy clauses), list documents and look up a claim.");
</script></body></html>"""

app = create_app()
