import re
from pathlib import Path

from app.core.errors import MediaValidationError

SUPPORTED_EXTENSIONS = {".mp4", ".mov", ".m4v", ".mkv", ".webm"}
SUPPORTED_MIME_TYPES = {
    "video/mp4",
    "video/quicktime",
    "video/x-m4v",
    "video/x-matroska",
    "video/webm",
    "application/octet-stream",
}


def sanitize_display_filename(filename: str) -> str:
    name = Path(filename or "video").name
    name = re.sub(r"[^A-Za-z0-9._ -]+", "_", name).strip(" .")
    return name[:120] or "video"


def validate_upload_metadata(filename: str, content_type: str | None) -> str:
    extension = Path(filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise MediaValidationError("UNSUPPORTED_EXTENSION", "Use MP4, MOV, M4V, MKV, or WebM.")
    if content_type and content_type not in SUPPORTED_MIME_TYPES:
        raise MediaValidationError("UNSUPPORTED_MEDIA_TYPE", "The uploaded MIME type is unsupported.")
    return extension


def validate_file_signature(path: Path, extension: str) -> None:
    header = path.read_bytes()[:16]
    is_iso_media = len(header) >= 12 and header[4:8] == b"ftyp"
    is_ebml = header.startswith(b"\x1a\x45\xdf\xa3")
    if extension in {".mp4", ".mov", ".m4v"} and not is_iso_media:
        raise MediaValidationError("INVALID_SIGNATURE", "The file does not match its video extension.")
    if extension in {".mkv", ".webm"} and not is_ebml:
        raise MediaValidationError("INVALID_SIGNATURE", "The file does not match its video extension.")


def is_unsupported_chat_request(question: str) -> bool:
    lowered = question.lower()
    url_pattern = re.compile(r"https?://|www\.")
    download_terms = (
        "download youtube",
        "download tiktok",
        "download bilibili",
        "download douyin",
        "remove watermark",
        "无水印",
        "下载油管",
        "下载视频链接",
    )
    return bool(url_pattern.search(lowered)) or any(term in lowered for term in download_terms)

