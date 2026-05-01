from fastapi import FastAPI, HTTPException

from app.schemas import StartSessionRequest, MessageRequest, EndSessionRequest
from app.core.alia_service import (
    start_session,
    send_message,
    end_session,
    get_session,
    delete_session,
)

app = FastAPI(
    title="ALIA API",
    version="1.0.0",
)


@app.get("/")
def health():
    return {"status": "ok"}


@app.post("/sessions/start")
def start(req: StartSessionRequest):
    try:
        return start_session(
            mode=req.mode,
            language=req.language,
            difficulty=req.difficulty,
            interlocuteur_type=req.interlocuteur_type,
            product_id=req.product_id,
            specialite=req.specialite,
            delegate_id=req.delegate_id,
            hcp_id=req.hcp_id,
            save_crm=req.save_crm,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/sessions/{session_id}/message")
def message(session_id: str, req: MessageRequest):
    try:
        return send_message(session_id, req.message)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/sessions/{session_id}/end")
def end(session_id: str, req: EndSessionRequest):
    try:
        return end_session(session_id, req.save_crm)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/sessions/{session_id}")
def get(session_id: str):
    try:
        return get_session(session_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.delete("/sessions/{session_id}")
def delete(session_id: str):
    return delete_session(session_id)