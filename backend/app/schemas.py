from typing import Optional
from pydantic import BaseModel, Field
class StartSessionRequest(BaseModel):
    mode: str = Field(default="simulation")
    language: str = Field(default="fr")
    difficulty: str = Field(default="debutant")
    interlocuteur_type: str = Field(default="medecin")
    product_id: Optional[str] = None
    specialite: Optional[str] = None
    delegate_id: Optional[str] = None
    hcp_id: Optional[str] = None
    save_crm: bool = False

class MessageRequest(BaseModel):
    message: str = Field(..., min_length=1)
class EndSessionRequest(BaseModel):
    save_crm: Optional[bool] = None