from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas import AskRequest, AskResponse
from ..services.qa import answer_question

router = APIRouter(prefix="/api", tags=["asistente"])


@router.post("/ask", response_model=AskResponse)
def ask(payload: AskRequest, db: Session = Depends(get_db)):
    return answer_question(
        db,
        question=payload.question.strip(),
        top_k=payload.top_k,
        document_ids=payload.document_ids,
    )
