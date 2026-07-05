from pathlib import Path
from uuid import uuid4

import pytest

from app.config import Settings
from app.models import TranscriptDocument, TranscriptSegment
from app.services.gemini import AiStatus, GeminiService, TranslatedSegmentPayload
from app.services.gemini import (
    TranslationInputSegment,
    TranslationOutputTruncatedError,
    TranslationSchemaValidationError,
    parse_compact_translation,
)
from app.services.storage import LocalJobStorage
from app.services.translation import (
    InvalidTranslationLanguageError,
    TranslationGenerationError,
    TranslationService,
    TranslationUnavailableError,
)


def sample_transcript(language: str | None = "en") -> TranscriptDocument:
    segments = [
        TranscriptSegment(
            id="segment-1",
            start=0,
            end=4.5,
            text="A notebook contains code cells and markdown cells.",
            confidence=0.95,
        ),
        TranscriptSegment(
            id="segment-2",
            start=4.5,
            end=9,
            text="Click Copy and Edit to create your own editable notebook.",
            confidence=0.93,
        ),
        TranscriptSegment(
            id="segment-3",
            start=9,
            end=14,
            text="Run each code cell and inspect the displayed result.",
            confidence=0.91,
        ),
    ]
    return TranscriptDocument(
        language=language,
        duration_seconds=14,
        full_text=" ".join(segment.text for segment in segments),
        segments=segments,
    )


class FakeTranslationGemini:
    available = True

    def __init__(self):
        self.calls = 0

    def status(self):
        return AiStatus(available=True)

    def translate_segments(self, segments, target_language_label):
        self.calls += 1
        return [
            TranslatedSegmentPayload(
                segment_id=segment.segment_id,
                text=f"{target_language_label}: {segment.text}",
            )
            for segment in segments
        ]

    def safe_failure_status(self, error):
        return AiStatus(available=False, reason_code="provider_error")


def service_with_storage(tmp_path: Path, gemini=None):
    settings = Settings(data_dir=tmp_path, gemini_api_key="")
    storage = LocalJobStorage(settings)
    job_id = str(uuid4())
    storage.create_job_dirs(job_id)
    return TranslationService(storage, gemini or FakeTranslationGemini()), storage, job_id


def compact_inputs():
    return [
        TranslationInputSegment(segment_id="seg-00000", text="Hello"),
        TranslationInputSegment(segment_id="seg-00001", text="World"),
        TranslationInputSegment(segment_id="seg-00002", text=""),
    ]


def test_compact_translation_parser_preserves_order_and_empty_text():
    result = parse_compact_translation(
        "seg-00000|||你好\nseg-00001|||世界\nseg-00002|||",
        compact_inputs(),
    )

    assert [segment.segment_id for segment in result] == [
        "seg-00000",
        "seg-00001",
        "seg-00002",
    ]
    assert result[2].text == ""


def test_compact_translation_parser_safely_reorders_complete_ids():
    result = parse_compact_translation(
        "seg-00002|||\nseg-00000|||你好\nseg-00001|||世界",
        compact_inputs(),
    )

    assert [segment.segment_id for segment in result] == [
        "seg-00000",
        "seg-00001",
        "seg-00002",
    ]


def test_compact_translation_missing_segment_fails_validation():
    with pytest.raises(TranslationOutputTruncatedError):
        parse_compact_translation(
            "seg-00000|||你好\nseg-00001|||世界",
            compact_inputs(),
        )


def test_compact_translation_duplicate_segment_fails_validation():
    with pytest.raises(TranslationSchemaValidationError):
        parse_compact_translation(
            "seg-00000|||你好\nseg-00000|||重复\nseg-00002|||",
            compact_inputs(),
        )


def test_compact_translation_malformed_line_fails_validation():
    with pytest.raises(TranslationSchemaValidationError):
        parse_compact_translation(
            "seg-00000|||你好\nmalformed\nseg-00002|||",
            compact_inputs(),
        )


def test_translation_preserves_segment_ids_and_timestamps(tmp_path):
    gemini = FakeTranslationGemini()
    service, _, job_id = service_with_storage(tmp_path, gemini)
    original = sample_transcript()

    result = service.get_or_translate(job_id, "zh", original)

    assert result.generation_mode == "gemini"
    assert [segment.id for segment in result.transcript.segments] == [
        segment.id for segment in original.segments
    ]
    assert [
        (segment.start, segment.end) for segment in result.transcript.segments
    ] == [(segment.start, segment.end) for segment in original.segments]
    assert gemini.calls == 1


def test_cached_translation_is_reused_without_gemini_call(tmp_path):
    gemini = FakeTranslationGemini()
    service, _, job_id = service_with_storage(tmp_path, gemini)
    original = sample_transcript()

    first = service.get_or_translate(job_id, "fr", original)
    calls_after_first = gemini.calls
    second = service.get_or_translate(job_id, "fr", original)

    assert first.generation_mode == "gemini"
    assert second.generation_mode == "cached"
    assert gemini.calls == calls_after_first


def test_cached_translation_rebuilds_missing_subtitle(tmp_path):
    service, storage, job_id = service_with_storage(tmp_path)
    original = sample_transcript()
    service.get_or_translate(job_id, "fr", original)
    subtitle = storage.job_dir(job_id) / "translations" / "fr" / "transcript.txt"
    subtitle.unlink()

    service.get_or_translate(job_id, "fr", original)

    assert subtitle.exists()
    assert "French:" in subtitle.read_text(encoding="utf-8")


def test_translated_subtitle_exports_use_translated_text(tmp_path):
    service, _, job_id = service_with_storage(tmp_path)
    original = sample_transcript()

    service.get_or_translate(job_id, "ja", original)
    subtitle = service.subtitle_path(job_id, "ja", "srt", original.language)

    assert subtitle.exists()
    content = subtitle.read_text(encoding="utf-8")
    assert "Japanese:" in content
    assert "00:00:00,000 --> 00:00:04,500" in content


def test_missing_api_key_fails_only_when_translation_is_required(tmp_path):
    settings = Settings(data_dir=tmp_path, gemini_api_key="")
    storage = LocalJobStorage(settings)
    job_id = str(uuid4())
    storage.create_job_dirs(job_id)
    service = TranslationService(storage, GeminiService(settings))
    original = sample_transcript("en")

    same_language = service.get_or_translate(job_id, "en", original)

    assert same_language.is_original_passthrough is True
    assert same_language.generation_mode == "original"
    with pytest.raises(TranslationUnavailableError, match="requires Gemini"):
        service.get_or_translate(job_id, "zh", original)


def test_invalid_language_code_is_rejected_safely(tmp_path):
    service, _, job_id = service_with_storage(tmp_path)

    with pytest.raises(InvalidTranslationLanguageError, match="Unsupported"):
        service.get_or_translate(job_id, "../../secret", sample_transcript())


def test_translation_does_not_overwrite_original_transcript(tmp_path):
    service, storage, job_id = service_with_storage(tmp_path)
    original = sample_transcript()
    original_path = storage.job_dir(job_id) / "transcript" / "transcript.json"
    storage.atomic_write_json(original_path, original)
    before = original_path.read_text(encoding="utf-8")

    service.get_or_translate(job_id, "ko", original)

    assert original_path.read_text(encoding="utf-8") == before
    assert service.translation_path(job_id, "ko").exists()


def test_catalog_initial_language_uses_supported_source(tmp_path):
    service, _, job_id = service_with_storage(tmp_path)

    catalog = service.catalog(job_id, "English")

    assert catalog.source_language == "en"
    assert catalog.initial_language == "en"
    english = next(language for language in catalog.languages if language.code == "en")
    assert english.is_same_as_original is True
    assert english.requires_translation is False


def test_catalog_unknown_source_initializes_to_original(tmp_path):
    service, _, job_id = service_with_storage(tmp_path)

    catalog = service.catalog(job_id, "xx")

    assert catalog.source_language is None
    assert catalog.initial_language == "original"


def test_original_and_same_language_subtitles_use_original_files(tmp_path):
    service, storage, job_id = service_with_storage(tmp_path)
    original_subtitle = storage.job_dir(job_id) / "subtitles" / "transcript.vtt"
    original_subtitle.write_text("WEBVTT", encoding="utf-8")

    original_path = service.subtitle_path(job_id, "original", "vtt", "en")
    english_path = service.subtitle_path(job_id, "en", "vtt", "English")

    assert original_path == original_subtitle
    assert english_path == original_subtitle
    assert not service.translation_path(job_id, "en").exists()


class TruncatedTranslationGemini(FakeTranslationGemini):
    def translate_segments(self, segments, target_language_label):
        self.calls += 1
        raise TranslationOutputTruncatedError


def test_truncated_translation_fails_cleanly_and_is_not_cached(tmp_path):
    gemini = TruncatedTranslationGemini()
    service, _, job_id = service_with_storage(tmp_path, gemini)

    with pytest.raises(TranslationGenerationError, match="incomplete"):
        service.get_or_translate(job_id, "zh", sample_transcript())

    assert gemini.calls == 1
    assert not service.translation_path(job_id, "zh").exists()
