from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from app.models import JobStatus, TranscriptDocument, TranslationCatalog, TranslationResult
from app.services.translation import (
    InvalidTranslationLanguageError,
    TranslationGenerationError,
    TranslationUnavailableError,
)

router = APIRouter(prefix="/jobs", tags=["translations"])


@router.get("/{job_id}/translations", response_model=TranslationCatalog)
def translation_catalog(job_id: str, request: Request):
    services, manifest, _ = ready_translation_context(job_id, request)
    return services.translation.catalog(job_id, manifest.language)


@router.post("/{job_id}/translations/{language_code}", response_model=TranslationResult)
def create_translation(job_id: str, language_code: str, request: Request):
    services, _, original = ready_translation_context(job_id, request)
    try:
        return services.translation.get_or_translate(job_id, language_code, original)
    except InvalidTranslationLanguageError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except TranslationUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except TranslationGenerationError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@router.get(
    "/{job_id}/translations/{language_code}/transcript",
    response_model=TranslationResult,
)
def get_translation(job_id: str, language_code: str, request: Request):
    services, _, original = ready_translation_context(job_id, request)
    try:
        return services.translation.transcript_result(job_id, language_code, original)
    except InvalidTranslationLanguageError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except FileNotFoundError as error:
        raise HTTPException(
            status_code=409,
            detail="This translation has not been generated yet.",
        ) from error


@router.get("/{job_id}/translations/{language_code}/subtitles/{subtitle_format}")
def get_translated_subtitles(
    job_id: str,
    language_code: str,
    subtitle_format: str,
    request: Request,
):
    if subtitle_format not in {"srt", "vtt", "txt"}:
        raise HTTPException(status_code=404, detail="Subtitle format not found.")
    services, manifest, _ = ready_translation_context(job_id, request)
    try:
        path = services.translation.subtitle_path(
            job_id,
            language_code,
            subtitle_format,
            manifest.language,
        )
    except InvalidTranslationLanguageError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    if not path.exists():
        raise HTTPException(
            status_code=409,
            detail="Generate this translation before downloading its subtitles.",
        )
    suffix = "original" if language_code == "original" else language_code
    return FileResponse(
        path,
        filename=f"videomind-transcript-{suffix}.{subtitle_format}",
    )


def ready_translation_context(job_id: str, request: Request):
    services = request.app.state.services
    try:
        manifest = services.storage.load_manifest(job_id)
        transcript_path = services.storage.job_dir(job_id) / "transcript" / "transcript.json"
        original = TranscriptDocument.model_validate_json(
            transcript_path.read_text(encoding="utf-8")
        )
    except (FileNotFoundError, OSError, ValueError) as error:
        raise HTTPException(status_code=404, detail="Job not found.") from error
    if manifest.status != JobStatus.READY:
        raise HTTPException(
            status_code=409,
            detail="Transcript translation is available when processing is complete.",
        )
    return services, manifest, original
