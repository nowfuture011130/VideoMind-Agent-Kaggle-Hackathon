import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from app.config import Settings
from app.core.errors import DependencyUnavailableError, MediaValidationError


@dataclass
class MediaProbe:
    duration_seconds: float
    format_name: str
    has_audio: bool
    has_video: bool


class FFmpegService:
    def __init__(self, settings: Settings):
        self.settings = settings

    @property
    def available(self) -> bool:
        return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))

    def probe(self, source: Path) -> MediaProbe:
        if not self.available:
            raise DependencyUnavailableError("FFMPEG_UNAVAILABLE", "ffmpeg and ffprobe are required.")
        command = [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration,format_name:stream=codec_type",
            "-of",
            "json",
            str(source),
        ]
        try:
            result = subprocess.run(
                command,
                check=True,
                capture_output=True,
                text=True,
                timeout=60,
            )
        except (subprocess.SubprocessError, OSError) as exc:
            raise MediaValidationError("FFPROBE_FAILED", "The uploaded file is not valid media.") from exc
        payload = json.loads(result.stdout)
        streams = payload.get("streams", [])
        duration = float(payload.get("format", {}).get("duration") or 0)
        probe = MediaProbe(
            duration_seconds=duration,
            format_name=payload.get("format", {}).get("format_name", "unknown"),
            has_audio=any(stream.get("codec_type") == "audio" for stream in streams),
            has_video=any(stream.get("codec_type") == "video" for stream in streams),
        )
        if not probe.has_video:
            raise MediaValidationError("NO_VIDEO_STREAM", "The uploaded file has no video stream.")
        if not probe.has_audio:
            raise MediaValidationError("NO_AUDIO_STREAM", "The uploaded video has no audio track.")
        if duration <= 0 or duration > self.settings.max_video_duration_seconds:
            raise MediaValidationError(
                "INVALID_DURATION",
                f"Video duration must be between 1 and {self.settings.max_video_duration_seconds} seconds.",
            )
        return probe

    def extract_audio(self, source: Path, destination: Path) -> None:
        command = [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(source),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "pcm_s16le",
            str(destination),
        ]
        try:
            subprocess.run(
                command,
                check=True,
                capture_output=True,
                timeout=self.settings.ffmpeg_timeout_seconds,
            )
        except (subprocess.SubprocessError, OSError) as exc:
            raise MediaValidationError("AUDIO_EXTRACTION_FAILED", "Audio extraction failed.") from exc

