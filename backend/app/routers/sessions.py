from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Request
from pydantic import BaseModel
from typing import Optional
from uuid import UUID

from app.auth.dependencies import get_current_user
from app.core.alia_service import (
    start_session,
    send_message,
    end_session,
    get_session,
    delete_session,
    analyze_stress,
)

router = APIRouter(prefix="/sessions", tags=["Sessions"])


class StartSessionRequest(BaseModel):
    mode: str = "simulation"
    language: str = "fr"
    difficulty: str = "debutant"
    interlocuteur_type: str = "medecin"
    product_id: Optional[str] = None
    specialite: Optional[str] = None
    hcp_id: Optional[str] = None
    save_crm: bool = False


class MessageRequest(BaseModel):
    message: str


class EndSessionRequest(BaseModel):
    save_crm: bool = False


@router.post("/start")
def start(req: StartSessionRequest, user=Depends(get_current_user)):
    try:
        mode = (req.mode or "simulation").strip().lower()

        if mode == "expert" and not req.product_id:
            raise HTTPException(
                status_code=400,
                detail="product_id est obligatoire en mode expert",
            )

        return start_session(
            mode=req.mode,
            language=req.language,
            difficulty=req.difficulty,
            interlocuteur_type=req.interlocuteur_type,
            product_id=req.product_id,
            specialite=req.specialite,
            delegate_id=user["id"],
            delegate_current_level=user.get("current_level", "debutant"),
            hcp_id=req.hcp_id,
            save_crm=req.save_crm,
        )

    except HTTPException:
        raise

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{session_id}/message")
async def message(
    session_id: str,
    request: Request,
    message: Optional[str] = Form(None),
    audio: Optional[UploadFile] = File(None),
    image: Optional[UploadFile] = File(None),
    user=Depends(get_current_user),
):
    try:
        audio_bytes = await audio.read() if audio else None
        image_bytes = await image.read() if image else None

        final_message = message

        # Cas 1 : le front envoie du JSON à /message
        # Exemple: { "message": "oui vas-y..." }
        if final_message is None:
            content_type = request.headers.get("content-type", "")

            if "application/json" in content_type:
                try:
                    body = await request.json()
                    final_message = body.get("message")
                except Exception:
                    final_message = None

        # Cas 2 : nettoyage texte
        if final_message is not None:
            final_message = final_message.strip()

        # Important :
        # Ne jamais inventer "[audio]" si aucun audio n'existe.
        # Sinon le LLM croit que l'utilisateur a envoyé un vocal.
        if not final_message and not audio_bytes and not image_bytes:
            raise HTTPException(
                status_code=400,
                detail="Aucun message texte, audio ou image reçu."
            )

        # Si un vrai audio/image existe sans texte, on autorise message vide.
        final_message = final_message or ""

        return send_message(
            session_id=session_id,
            message=final_message,
            audio_bytes=audio_bytes,
            image_bytes=image_bytes,
        )

    except HTTPException:
        raise

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{session_id}/message-json")
def message_json(
    session_id: str,
    req: MessageRequest,
    user=Depends(get_current_user),
):
    try:
        final_message = (req.message or "").strip()

        if not final_message:
            raise HTTPException(
                status_code=400,
                detail="Message vide."
            )

        return send_message(session_id, final_message)

    except HTTPException:
        raise

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{session_id}/end")
def end(session_id: str, req: EndSessionRequest, user=Depends(get_current_user)):
    try:
        return end_session(session_id, req.save_crm)

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{session_id}")
def get(session_id: UUID, user=Depends(get_current_user)):
    try:
        return get_session(str(session_id))

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.delete("/{session_id}")
def delete(session_id: str, user=Depends(get_current_user)):
    return delete_session(session_id)


@router.post("/{session_id}/analyze-stress")
async def analyze_stress_endpoint(
    session_id: str,
    user=Depends(get_current_user),
):
    try:
        result = await analyze_stress(session_id)
        return result

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))