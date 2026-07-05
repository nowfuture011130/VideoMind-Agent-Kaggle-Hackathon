import shutil

from fastapi import APIRouter, Request

router = APIRouter(tags=["system"])


@router.get("/health")
def health(request: Request):
    ffmpeg = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
    return {
        "status": "ok" if ffmpeg else "degraded",
        "service": "VideoMind Agent",
        "ffmpeg": ffmpeg,
    }


@router.get("/capabilities")
def capabilities(request: Request):
    services = request.app.state.services
    ai_status = services.gemini.status()
    return {
        "ffmpeg_available": services.ffmpeg.available,
        "whisper_model": services.settings.whisper_model,
        "gemini_available": services.gemini.available,
        "embeddings_available": services.gemini.available,
        "ai_available": ai_status.available,
        "provider_status": "configured" if ai_status.available else "not_configured",
        "ai_reason_code": ai_status.reason_code,
        "ai_reason_message": ai_status.reason_message,
        "supported_formats": ["mp4", "mov", "m4v", "mkv", "webm"],
        "max_upload_mb": services.settings.max_upload_mb,
    }
