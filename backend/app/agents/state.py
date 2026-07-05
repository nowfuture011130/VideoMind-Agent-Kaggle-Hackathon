from typing import TypedDict

from app.models import TranscriptChunk, TranscriptDocument


class ProcessingState(TypedDict, total=False):
    job_id: str
    transcript: TranscriptDocument
    chunks: list[TranscriptChunk]
    retrieval_mode: str

