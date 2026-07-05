from fastapi import APIRouter, HTTPException, Request

from app.models import JobStatus, LearningCardsResult, TranscriptChunk

router = APIRouter(prefix="/jobs", tags=["learning-cards"])


@router.get("/{job_id}/cards", response_model=LearningCardsResult)
def get_learning_cards(job_id: str, request: Request):
    services, chunks = ready_cards_context(job_id, request)
    return services.cards_agent.get_or_generate(job_id, chunks)


@router.post("/{job_id}/cards/regenerate", response_model=LearningCardsResult)
def regenerate_learning_cards(job_id: str, request: Request):
    services, chunks = ready_cards_context(job_id, request)
    return services.cards_agent.regenerate(job_id, chunks)


def ready_cards_context(job_id: str, request: Request):
    services = request.app.state.services
    try:
        manifest = services.storage.load_manifest(job_id)
        chunks_payload = services.storage.read_json(
            services.storage.job_dir(job_id) / "transcript" / "chunks.json"
        )
    except (FileNotFoundError, OSError):
        raise HTTPException(status_code=404, detail="Job not found.")
    if manifest.status != JobStatus.READY:
        raise HTTPException(
            status_code=409,
            detail="Learning cards are available when processing is complete.",
        )
    chunks = [TranscriptChunk.model_validate(item) for item in chunks_payload]
    return services, chunks
