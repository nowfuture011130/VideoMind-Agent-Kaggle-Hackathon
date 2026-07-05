import pytest

from app.core.errors import MediaValidationError
from app.core.validation import sanitize_display_filename, validate_upload_metadata


def test_filename_is_sanitized():
    assert sanitize_display_filename("../../unsafe?.mp4") == "unsafe_.mp4"


def test_external_or_unsupported_file_type_is_rejected():
    with pytest.raises(MediaValidationError):
        validate_upload_metadata("video.exe", "application/octet-stream")

