from datetime import datetime, timezone
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class JobStatus(StrEnum):
    UPLOADED = "UPLOADED"
    VALIDATING = "VALIDATING"
    EXTRACTING_AUDIO = "EXTRACTING_AUDIO"
    TRANSCRIBING = "TRANSCRIBING"
    NORMALIZING = "NORMALIZING"
    GENERATING_SUBTITLES = "GENERATING_SUBTITLES"
    INDEXING = "INDEXING"
    SUMMARIZING = "SUMMARIZING"
    READY = "READY"
    FAILED = "FAILED"
    INTERRUPTED = "INTERRUPTED"


class ResultAvailability(BaseModel):
    transcript: bool = False
    subtitles: bool = False
    summary: bool = False
    index: bool = False


class JobError(BaseModel):
    code: str
    message: str
    failed_stage: str


class JobManifest(BaseModel):
    id: str
    display_filename: str
    stored_filename: str
    media_type: str
    size_bytes: int
    duration_seconds: float | None = None
    language: str | None = None
    transcription_model: str | None = None
    status: JobStatus = JobStatus.UPLOADED
    stage: str = "Upload received"
    progress: int = Field(default=0, ge=0, le=100)
    authorized_use: bool = True
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    completed_at: datetime | None = None
    results: ResultAvailability = Field(default_factory=ResultAvailability)
    error: JobError | None = None


class JobCreated(BaseModel):
    job_id: str
    status: JobStatus


class TranscriptSegment(BaseModel):
    id: str
    start: float
    end: float
    text: str
    confidence: float | None = None


class TranscriptChunk(BaseModel):
    id: str
    start: float
    end: float
    segment_ids: list[str]
    text: str


class TranscriptDocument(BaseModel):
    language: str | None = None
    duration_seconds: float
    full_text: str
    segments: list[TranscriptSegment]


class TranslationLanguage(BaseModel):
    code: str
    label: str
    native_label: str
    is_original: bool = False
    is_same_as_original: bool = False
    available: bool = True
    requires_translation: bool = False
    cached: bool = False


class TranslationCatalog(BaseModel):
    source_language: str | None = None
    initial_language: str = "original"
    ai_available: bool = False
    reason_code: str | None = None
    reason_message: str | None = None
    languages: list[TranslationLanguage]


class TranslationResult(BaseModel):
    job_id: str
    source_language: str | None = None
    target_language: str
    is_original_passthrough: bool
    generation_mode: Literal["original", "gemini", "cached", "error"]
    translated_at: datetime | None = None
    transcript: TranscriptDocument
    subtitles_available: bool = True
    reason_code: str | None = None
    reason_message: str | None = None


class Chapter(BaseModel):
    title: str
    start: float
    end: float | None = None
    summary: str


class ImportantMoment(BaseModel):
    start: float
    end: float | None = None
    title: str
    reason: str


class SummaryResult(BaseModel):
    one_sentence_summary: str
    detailed_summary_markdown: str
    chapters: list[Chapter]
    key_takeaways: list[str]
    important_moments: list[ImportantMoment]
    generation_mode: str = "fallback"
    ai_available: bool = False
    reason_code: str | None = None
    reason_message: str | None = None


class ChatMessage(BaseModel):
    role: str
    content: str = Field(max_length=2000)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    history: list[ChatMessage] = Field(default_factory=list, max_length=6)


class ChatCitation(BaseModel):
    chunk_id: str
    start: float
    end: float
    excerpt: str
    timestamp_label: str | None = None
    reason: str | None = None
    relevance: str | None = None


class ChatAnswer(BaseModel):
    answer: str
    citations: list[ChatCitation]
    grounded: bool
    retrieval_mode: str
    response_mode: str
    ai_available: bool = False
    reason_code: str | None = None
    reason_message: str | None = None


class VideoType(StrEnum):
    COURSE_OR_TUTORIAL = "course_or_tutorial"
    MEETING = "meeting"
    INTERVIEW_OR_PODCAST = "interview_or_podcast"
    PRODUCT_DEMO_OR_HOW_TO = "product_demo_or_how_to"
    NEWS_OR_DOCUMENTARY = "news_or_documentary"
    VLOG_OR_NARRATIVE = "vlog_or_narrative"
    GENERAL = "general"
    NOT_SUITABLE = "not_suitable"


class LearningCard(BaseModel):
    id: str
    front: str = Field(min_length=3, max_length=240)
    back: str = Field(min_length=3, max_length=700)
    card_type: str = Field(min_length=2, max_length=40)
    video_type: VideoType
    timestamp_start: float = Field(ge=0)
    timestamp_end: float = Field(ge=0)
    timestamp_label: str
    evidence_excerpt: str = Field(min_length=3, max_length=320)
    confidence: Literal["high", "medium", "low"] = "medium"
    reason: str | None = Field(default=None, max_length=240)


class LearningCardsResult(BaseModel):
    suitable: bool
    video_type: VideoType
    generation_mode: Literal["gemini", "fallback", "error"]
    reason_code: str | None = None
    reason_message: str | None = None
    ai_available: bool = False
    generated_at: datetime = Field(default_factory=utc_now)
    can_regenerate: bool = False
    cache_status: Literal["fresh", "stale_fallback"] = "fresh"
    cards: list[LearningCard] = Field(default_factory=list, max_length=10)
