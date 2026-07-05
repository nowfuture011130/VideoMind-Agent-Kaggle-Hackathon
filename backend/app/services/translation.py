import logging
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

from app.agents.subtitle import to_srt, to_txt, to_vtt
from app.models import (
    TranscriptDocument,
    TranscriptSegment,
    TranslationCatalog,
    TranslationLanguage,
    TranslationResult,
)
from app.services.gemini import (
    TranslationInputSegment,
    TranslationOutputTruncatedError,
    TranslationSchemaValidationError,
)

logger = logging.getLogger(__name__)

SUPPORTED_LANGUAGES = {
    "en": ("English", "English"),
    "zh": ("Chinese", "中文"),
    "ja": ("Japanese", "日本語"),
    "fr": ("French", "Français"),
    "ko": ("Korean", "한국어"),
}

LANGUAGE_ALIASES = {
    "en": "en",
    "eng": "en",
    "english": "en",
    "zh": "zh",
    "zho": "zh",
    "chi": "zh",
    "chinese": "zh",
    "mandarin": "zh",
    "ja": "ja",
    "jpn": "ja",
    "japanese": "ja",
    "fr": "fr",
    "fra": "fr",
    "fre": "fr",
    "french": "fr",
    "ko": "ko",
    "kor": "ko",
    "korean": "ko",
}


class TranslationUnavailableError(Exception):
    pass


class TranslationGenerationError(Exception):
    pass


class InvalidTranslationLanguageError(Exception):
    pass


class TranslationService:
    def __init__(self, storage, gemini):
        self.storage = storage
        self.gemini = gemini
        self._lock = Lock()

    def catalog(self, job_id: str, source_language: str | None) -> TranslationCatalog:
        source = normalize_language(source_language)
        ai_status = self.gemini.status()
        languages = [
            TranslationLanguage(
                code="original",
                label="Original",
                native_label="Original",
                is_original=True,
                is_same_as_original=False,
                available=True,
                requires_translation=False,
            )
        ]
        for code, (label, native_label) in SUPPORTED_LANGUAGES.items():
            same_as_original = code == source
            requires_translation = not same_as_original
            languages.append(
                TranslationLanguage(
                    code=code,
                    label=label,
                    native_label=native_label,
                    is_same_as_original=same_as_original,
                    available=same_as_original or ai_status.available,
                    requires_translation=requires_translation,
                    cached=self.translation_path(job_id, code).exists(),
                )
            )
        return TranslationCatalog(
            source_language=source,
            initial_language=source if source in SUPPORTED_LANGUAGES else "original",
            ai_available=ai_status.available,
            reason_code=ai_status.reason_code,
            reason_message=ai_status.reason_message,
            languages=languages,
        )

    def get_or_translate(
        self,
        job_id: str,
        target_language: str,
        original: TranscriptDocument,
    ) -> TranslationResult:
        target = validate_language_code(target_language)
        source = normalize_language(original.language)
        if target == "original" or target == source:
            return original_result(job_id, source, target, original)
        path = self.translation_path(job_id, target)
        if path.exists():
            return self.cached_result(job_id, source, target, path)
        if not self.gemini.available:
            raise TranslationUnavailableError(
                "Transcript translation requires Gemini API configuration."
            )
        with self._lock:
            if path.exists():
                return self.cached_result(job_id, source, target, path)
            return self._translate(job_id, source, target, original)

    def transcript_result(
        self,
        job_id: str,
        target_language: str,
        original: TranscriptDocument,
    ) -> TranslationResult:
        target = validate_language_code(target_language)
        source = normalize_language(original.language)
        if target == "original" or target == source:
            return original_result(job_id, source, target, original)
        path = self.translation_path(job_id, target)
        if not path.exists():
            raise FileNotFoundError(target)
        return self.cached_result(job_id, source, target, path)

    def subtitle_path(
        self,
        job_id: str,
        target_language: str,
        subtitle_format: str,
        source_language: str | None,
    ) -> Path:
        target = validate_language_code(target_language)
        source = normalize_language(source_language)
        if target == "original" or target == source:
            return self.storage.job_dir(job_id) / "subtitles" / f"transcript.{subtitle_format}"
        return self.storage.job_dir(job_id) / "translations" / target / f"transcript.{subtitle_format}"

    def translation_path(self, job_id: str, target_language: str) -> Path:
        return self.storage.job_dir(job_id) / "translations" / target_language / "transcript.json"

    def cached_result(
        self,
        job_id: str,
        source: str | None,
        target: str,
        path: Path,
    ) -> TranslationResult:
        transcript = TranscriptDocument.model_validate_json(path.read_text(encoding="utf-8"))
        directory = path.parent
        subtitle_outputs = {
            "srt": to_srt(transcript.segments),
            "vtt": to_vtt(transcript.segments),
            "txt": to_txt(transcript.segments),
        }
        for subtitle_format, content in subtitle_outputs.items():
            subtitle_path = directory / f"transcript.{subtitle_format}"
            if not subtitle_path.exists():
                self.storage.atomic_write_text(subtitle_path, content)
        translated_at = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
        return TranslationResult(
            job_id=job_id,
            source_language=source,
            target_language=target,
            is_original_passthrough=False,
            generation_mode="cached",
            translated_at=translated_at,
            transcript=transcript,
        )

    def _translate(
        self,
        job_id: str,
        source: str | None,
        target: str,
        original: TranscriptDocument,
    ) -> TranslationResult:
        inputs = [
            TranslationInputSegment(segment_id=segment.id, text=segment.text)
            for segment in original.segments
        ]
        try:
            translated = self.gemini.translate_segments(
                inputs, SUPPORTED_LANGUAGES[target][0]
            )
        except TranslationOutputTruncatedError as error:
            logger.warning(
                "translation_output_truncated job_id=%s target_language=%s",
                job_id,
                target,
            )
            raise TranslationGenerationError(
                "The translated response was incomplete. Please try again."
            ) from error
        except TranslationSchemaValidationError as error:
            logger.warning(
                "translation_output_invalid job_id=%s target_language=%s",
                job_id,
                target,
            )
            raise TranslationGenerationError(
                "Gemini returned an invalid translation format. Please try again."
            ) from error
        except Exception as error:
            logger.exception("Transcript translation provider call failed.")
            status = self.gemini.safe_failure_status(error)
            raise TranslationGenerationError(
                translation_failure_message(status.reason_code)
            ) from error
        translated_text = {
            segment.segment_id: segment.text.strip() for segment in translated
        }

        if set(translated_text) != {segment.id for segment in original.segments}:
            raise TranslationGenerationError(
                "The translated transcript was incomplete. No translation was saved."
            )
        segments = [
            TranscriptSegment(
                id=segment.id,
                start=segment.start,
                end=segment.end,
                text=translated_text[segment.id],
                confidence=segment.confidence,
            )
            for segment in original.segments
        ]
        document = TranscriptDocument(
            language=target,
            duration_seconds=original.duration_seconds,
            full_text=" ".join(segment.text for segment in segments),
            segments=segments,
        )
        directory = self.storage.job_dir(job_id) / "translations" / target
        self.storage.atomic_write_json(directory / "transcript.json", document)
        self.storage.atomic_write_text(directory / "transcript.srt", to_srt(segments))
        self.storage.atomic_write_text(directory / "transcript.vtt", to_vtt(segments))
        self.storage.atomic_write_text(directory / "transcript.txt", to_txt(segments))
        return TranslationResult(
            job_id=job_id,
            source_language=source,
            target_language=target,
            is_original_passthrough=False,
            generation_mode="gemini",
            translated_at=datetime.now(timezone.utc),
            transcript=document,
        )


def normalize_language(language: str | None) -> str | None:
    if not language:
        return None
    normalized = language.casefold().strip().replace("_", "-").split("-", 1)[0]
    return LANGUAGE_ALIASES.get(normalized)


def validate_language_code(language: str) -> str:
    code = language.casefold().strip()
    if code != "original" and code not in SUPPORTED_LANGUAGES:
        raise InvalidTranslationLanguageError("Unsupported translation language.")
    return code


def original_result(
    job_id: str,
    source: str | None,
    target: str,
    original: TranscriptDocument,
) -> TranslationResult:
    return TranslationResult(
        job_id=job_id,
        source_language=source,
        target_language=target,
        is_original_passthrough=True,
        generation_mode="original",
        transcript=original,
    )


def translation_failure_message(reason_code: str | None) -> str:
    if reason_code == "invalid_model":
        return "The configured Gemini model could not translate this transcript."
    return "Gemini could not translate this transcript. Please try again."
