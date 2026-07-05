from fastapi import APIRouter, HTTPException, Request

from app.models import ChatAnswer, ChatRequest, JobStatus, TranscriptChunk

router = APIRouter(prefix="/jobs", tags=["chat"])


@router.post("/{job_id}/chat", response_model=ChatAnswer)
def chat(job_id: str, payload: ChatRequest, request: Request):
    services = request.app.state.services
    try:
        manifest = services.storage.load_manifest(job_id)
        chunks_payload = services.storage.read_json(
            services.storage.job_dir(job_id) / "transcript" / "chunks.json"
        )
    except (FileNotFoundError, OSError):
        raise HTTPException(status_code=404, detail="Job not found.")
    if manifest.status != JobStatus.READY:
        raise HTTPException(status_code=409, detail="Chat is available when processing is complete.")
    chunks = [TranscriptChunk.model_validate(item) for item in chunks_payload]
    return services.chat_agent.answer(job_id, payload, chunks)

