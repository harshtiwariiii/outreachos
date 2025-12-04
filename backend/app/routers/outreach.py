from fastapi import APIRouter
from ..agents.outreach_agent import run_outreach
from ..schemas.outreach import OutreachRequest, OutreachResponse

router = APIRouter()


@router.post("/", response_model=OutreachResponse)
def generate_outreach(req: OutreachRequest):
    ctx = {"name": req.name, "company": req.company, "pain": req.pain}
    result = run_outreach(ctx)
    return OutreachResponse(
        subject=result.get("subject", ""),
        body=result.get("body", ""),
        reasoning="Generated locally by Ollama model using provided context.",
    )
