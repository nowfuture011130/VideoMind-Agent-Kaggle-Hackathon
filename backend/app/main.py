from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import dataclass

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.agents.cards import LearningCardsAgent
from app.agents.chat import ChatAgent
from app.agents.graph import ProcessingGraph
from app.api import cards, chat, health, jobs, translations
from app.config import Settings, get_settings
from app.services.ffmpeg import FFmpegService
from app.services.gemini import GeminiService
from app.services.retrieval import RetrievalService
from app.services.storage import LocalJobStorage
from app.services.transcription import TranscriptionService
from app.services.translation import TranslationService


@dataclass
class Services:
    settings: Settings
    storage: LocalJobStorage
    ffmpeg: FFmpegService
    transcription: TranscriptionService
    gemini: GeminiService
    retrieval: RetrievalService
    graph: ProcessingGraph
    chat_agent: ChatAgent
    cards_agent: LearningCardsAgent
    translation: TranslationService
    executor: ThreadPoolExecutor


def build_services(settings: Settings) -> Services:
    storage = LocalJobStorage(settings)
    ffmpeg = FFmpegService(settings)
    transcription = TranscriptionService(settings)
    gemini = GeminiService(settings)
    retrieval = RetrievalService(settings, storage, gemini)
    graph = ProcessingGraph(settings, storage, ffmpeg, transcription, retrieval, gemini)
    chat_agent = ChatAgent(settings, storage, retrieval, gemini)
    cards_agent = LearningCardsAgent(storage, gemini)
    translation = TranslationService(storage, gemini)
    return Services(
        settings=settings,
        storage=storage,
        ffmpeg=ffmpeg,
        transcription=transcription,
        gemini=gemini,
        retrieval=retrieval,
        graph=graph,
        chat_agent=chat_agent,
        cards_agent=cards_agent,
        translation=translation,
        executor=ThreadPoolExecutor(
            max_workers=settings.processing_workers,
            thread_name_prefix="videomind-processing",
        ),
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    services = build_services(get_settings())
    services.storage.mark_interrupted_jobs()
    app.state.services = services
    yield
    services.executor.shutdown(wait=False, cancel_futures=True)


app = FastAPI(
    title="VideoMind Agent API",
    version="0.1.0",
    description="Multi-agent understanding for authorized local video uploads.",
    lifespan=lifespan,
)
settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type"],
)
app.include_router(health.router, prefix="/api")
app.include_router(jobs.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
app.include_router(cards.router, prefix="/api")
app.include_router(translations.router, prefix="/api")
