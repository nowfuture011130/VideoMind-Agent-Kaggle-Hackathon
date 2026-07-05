from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse

from app.core.errors import MediaValidationError
from app.core.validation import (
    sanitize_display_filename,
    validate_file_signature,
    validate_upload_metadata,
)
from app.models import JobCreated, JobManifest, JobStatus, SummaryResult, TranscriptDocument

router = APIRouter(prefix="/jobs", tags=["jobs"])


def not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="Job not found.")


@router.post("", status_code=status.HTTP_202_ACCEPTED, response_model=JobCreated)
async def create_job(
    request: Request,
    file: UploadFile = File(...),
    authorized_use: bool = Form(...),
):
    if not authorized_use:
        raise HTTPException(status_code=422, detail="Authorized-use consent is required.")
    services = request.app.state.services
    try:
        extension = validate_upload_metadata(file.filename or "", file.content_type)
    except MediaValidationError as exc:
        raise HTTPException(status_code=415, detail=exc.message) from exc
    job_id = str(uuid4())
    services.storage.create_job_dirs(job_id)
    stored_filename = f"video{extension}"
    destination = services.storage.job_dir(job_id) / "source" / stored_filename
    size = 0
    try:
        with destination.open("wb") as output:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > services.settings.max_upload_bytes:
                    raise HTTPException(status_code=413, detail="The uploaded file is too large.")
                output.write(chunk)
        validate_file_signature(destination, extension)
        manifest = JobManifest(
            id=job_id,
            display_filename=sanitize_display_filename(file.filename or "video"),
            stored_filename=stored_filename,
            media_type=file.content_type or "application/octet-stream",
            size_bytes=size,
            authorized_use=True,
        )
        services.storage.save_manifest(manifest)
        services.executor.submit(services.graph.run, job_id)
        return JobCreated(job_id=job_id, status=manifest.status)
    except HTTPException:
        services.storage.delete_job(job_id)
        raise
    except MediaValidationError as exc:
        services.storage.delete_job(job_id)
        raise HTTPException(status_code=415, detail=exc.message) from exc
    except Exception as exc:
        services.storage.delete_job(job_id)
        raise HTTPException(status_code=500, detail="Upload failed.") from exc
    finally:
        await file.close()


@router.get("", response_model=list[JobManifest])
def list_jobs(request: Request):
    return request.app.state.services.storage.list_manifests()


@router.get("/{job_id}", response_model=JobManifest)
def get_job(job_id: str, request: Request):
    try:
        return request.app.state.services.storage.load_manifest(job_id)
    except FileNotFoundError as exc:
        raise not_found() from exc


def require_ready_artifact(job_id: str, request: Request, relative_path: str) -> Path:
    services = request.app.state.services
    try:
        manifest = services.storage.load_manifest(job_id)
        path = services.storage.job_dir(job_id) / relative_path
    except FileNotFoundError as exc:
        raise not_found() from exc
    if manifest.status not in {JobStatus.READY, JobStatus.FAILED} or not path.exists():
        raise HTTPException(status_code=409, detail="This result is not ready.")
    return path


@router.get("/{job_id}/transcript", response_model=TranscriptDocument)
def get_transcript(job_id: str, request: Request):
    path = require_ready_artifact(job_id, request, "transcript/transcript.json")
    return TranscriptDocument.model_validate_json(path.read_text(encoding="utf-8"))


@router.get("/{job_id}/summary", response_model=SummaryResult)
def get_summary(job_id: str, request: Request):
    path = require_ready_artifact(job_id, request, "summary/summary.json")
    return SummaryResult.model_validate_json(path.read_text(encoding="utf-8"))


@router.get("/{job_id}/subtitles/{subtitle_format}")
def get_subtitles(job_id: str, subtitle_format: str, request: Request):
    if subtitle_format not in {"srt", "vtt", "txt"}:
        raise HTTPException(status_code=404, detail="Subtitle format not found.")
    path = require_ready_artifact(
        job_id, request, f"subtitles/transcript.{subtitle_format}"
    )
    return FileResponse(path, filename=f"videomind-transcript.{subtitle_format}")


@router.get("/{job_id}/media")
def get_media(job_id: str, request: Request):
    services = request.app.state.services
    try:
        manifest = services.storage.load_manifest(job_id)
        path = services.storage.job_dir(job_id) / "source" / manifest.stored_filename
    except FileNotFoundError as exc:
        raise not_found() from exc
    return FileResponse(path, media_type=manifest.media_type)


@router.delete("/{job_id}", status_code=204)
def delete_job(job_id: str, request: Request):
    try:
        storage = request.app.state.services.storage
        manifest = storage.load_manifest(job_id)
        if manifest.status not in {JobStatus.READY, JobStatus.FAILED, JobStatus.INTERRUPTED}:
            raise HTTPException(status_code=409, detail="Wait for processing to finish before deletion.")
        storage.delete_job(job_id)
    except FileNotFoundError as exc:
        raise not_found() from exc
