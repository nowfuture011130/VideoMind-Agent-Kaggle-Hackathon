import json
import shutil
from pathlib import Path
from uuid import uuid4

from pydantic import BaseModel

from app.config import Settings
from app.models import JobManifest, JobStatus


class LocalJobStorage:
    def __init__(self, settings: Settings):
        self.root = settings.data_dir.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def create_job_dirs(self, job_id: str) -> Path:
        root = self.job_dir(job_id)
        for child in (
            "source",
            "audio",
            "transcript",
            "subtitles",
            "summary",
            "index",
            "cards",
            "translations",
        ):
            (root / child).mkdir(parents=True, exist_ok=True)
        return root

    def job_dir(self, job_id: str) -> Path:
        if not job_id or any(char not in "0123456789abcdef-" for char in job_id.lower()):
            raise FileNotFoundError(job_id)
        path = (self.root / job_id).resolve()
        if self.root not in path.parents:
            raise FileNotFoundError(job_id)
        return path

    def manifest_path(self, job_id: str) -> Path:
        return self.job_dir(job_id) / "manifest.json"

    def load_manifest(self, job_id: str) -> JobManifest:
        path = self.manifest_path(job_id)
        if not path.exists():
            raise FileNotFoundError(job_id)
        return JobManifest.model_validate_json(path.read_text(encoding="utf-8"))

    def save_manifest(self, manifest: JobManifest) -> None:
        self.atomic_write_json(self.manifest_path(manifest.id), manifest)

    def update_manifest(self, job_id: str, **changes) -> JobManifest:
        manifest = self.load_manifest(job_id)
        updated = manifest.model_copy(update=changes)
        from datetime import datetime, timezone

        updated.updated_at = datetime.now(timezone.utc)
        self.save_manifest(updated)
        return updated

    def list_manifests(self) -> list[JobManifest]:
        manifests = []
        for path in self.root.glob("*/manifest.json"):
            try:
                manifests.append(JobManifest.model_validate_json(path.read_text(encoding="utf-8")))
            except (ValueError, OSError):
                continue
        return sorted(manifests, key=lambda item: item.created_at, reverse=True)

    def mark_interrupted_jobs(self) -> None:
        terminal = {JobStatus.READY, JobStatus.FAILED, JobStatus.INTERRUPTED}
        for manifest in self.list_manifests():
            if manifest.status not in terminal:
                self.update_manifest(
                    manifest.id,
                    status=JobStatus.INTERRUPTED,
                    stage="Processing was interrupted by a server restart.",
                )

    def delete_job(self, job_id: str) -> None:
        root = self.job_dir(job_id)
        if not root.exists():
            raise FileNotFoundError(job_id)
        shutil.rmtree(root)

    def atomic_write_json(self, path: Path, value: BaseModel | dict | list) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
        if isinstance(value, BaseModel):
            payload = value.model_dump(mode="json")
        else:
            payload = value
        temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(path)

    def atomic_write_text(self, path: Path, value: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
        temp.write_text(value, encoding="utf-8")
        temp.replace(path)

    def read_json(self, path: Path):
        return json.loads(path.read_text(encoding="utf-8"))
