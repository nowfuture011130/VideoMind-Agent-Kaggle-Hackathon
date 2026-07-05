from pathlib import Path

from app.config import Settings
from app.models import TranscriptDocument, TranscriptSegment


class TranscriptionService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._model = None

    def _get_model(self):
        if self._model is None:
            from faster_whisper import WhisperModel

            self._model = WhisperModel(
                self.settings.whisper_model,
                device=self.settings.whisper_device,
                compute_type=self.settings.whisper_compute_type,
            )
        return self._model

    def transcribe(self, audio_path: Path) -> TranscriptDocument:
        model = self._get_model()
        raw_segments, info = model.transcribe(
            str(audio_path),
            beam_size=5,
            vad_filter=True,
            word_timestamps=True,
        )
        segments = []
        for index, segment in enumerate(raw_segments):
            text = " ".join(segment.text.split())
            if text:
                confidence = None
                if getattr(segment, "avg_logprob", None) is not None:
                    confidence = max(0.0, min(1.0, 1.0 + float(segment.avg_logprob)))
                segments.append(
                    TranscriptSegment(
                        id=f"seg-{index:05d}",
                        start=round(float(segment.start), 3),
                        end=round(float(segment.end), 3),
                        text=text,
                        confidence=confidence,
                    )
                )
        duration = float(getattr(info, "duration", 0) or (segments[-1].end if segments else 0))
        return TranscriptDocument(
            language=getattr(info, "language", None),
            duration_seconds=duration,
            full_text=" ".join(segment.text for segment in segments),
            segments=segments,
        )

