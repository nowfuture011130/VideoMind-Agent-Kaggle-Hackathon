from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.agents.cards import LearningCardsAgent, detect_video_type
from app.config import Settings
from app.models import LearningCard, LearningCardsResult, TranscriptChunk, VideoType
from app.services.gemini import (
    AiStatus,
    CardsJsonTruncatedError,
    CardsSchemaValidationError,
    GeneratedLearningCardPayload,
    GeneratedLearningCardsPayload,
    GeminiService,
)
from app.services.storage import LocalJobStorage


def chunks_from_texts(texts: list[str]) -> list[TranscriptChunk]:
    return [
        TranscriptChunk(
            id=f"chunk-{index}",
            start=index * 45,
            end=(index + 1) * 45,
            segment_ids=[f"segment-{index}"],
            text=text,
        )
        for index, text in enumerate(texts)
    ]


def fallback_agent() -> LearningCardsAgent:
    gemini = GeminiService(Settings(gemini_api_key=""))
    return LearningCardsAgent(storage=None, gemini=gemini)


def test_learning_card_schema_validation():
    card = LearningCard(
        id="card-1",
        front="What is a notebook?",
        back="A notebook combines executable code cells and explanatory markdown cells.",
        card_type="concept",
        video_type=VideoType.COURSE_OR_TUTORIAL,
        timestamp_start=12,
        timestamp_end=32,
        timestamp_label="0:12–0:32",
        evidence_excerpt="A notebook combines executable code cells and markdown cells.",
        confidence="high",
    )
    result = LearningCardsResult(
        suitable=True,
        video_type=VideoType.COURSE_OR_TUTORIAL,
        generation_mode="fallback",
        cards=[card],
    )

    assert result.cards[0].timestamp_label == "0:12–0:32"
    assert result.cards[0].evidence_excerpt


def test_too_short_transcript_is_not_suitable():
    result = fallback_agent().generate(
        chunks_from_texts(["Hello and welcome to this short clip."])
    )

    assert result.suitable is False
    assert result.reason_code == "too_short"
    assert result.cards == []


def test_course_transcript_generates_adaptive_fallback_cards():
    chunks = chunks_from_texts(
        [
            "This tutorial explains that a notebook is an interactive document containing code cells and markdown cells for explanations.",
            "First click Copy and Edit to create your own notebook, then choose the runtime before executing the code.",
            "The next lesson shows how variables store values and why descriptive variable names make code easier to understand.",
            "For practice, change the input value, run the code cell again, and compare the resulting output carefully.",
            "Remember that markdown cells document the reasoning while code cells perform the computation and display results.",
        ]
    )
    result = fallback_agent().generate(chunks)

    assert result.suitable is True
    assert result.generation_mode == "fallback"
    assert result.video_type == VideoType.COURSE_OR_TUTORIAL
    assert {card.card_type for card in result.cards} & {"concept", "step", "quiz"}
    assert all(card.timestamp_label and card.evidence_excerpt for card in result.cards)


def test_meeting_transcript_generates_decision_and_action_cards():
    chunks = chunks_from_texts(
        [
            "The team meeting reviewed the launch agenda and agreed that the beta release will move to Thursday after final testing.",
            "We decided to keep the current onboarding flow because customer feedback shows that the shorter setup is clearer.",
            "Maya will update the release notes and send the final draft to the team before the Wednesday deadline.",
            "The main risk is delayed analytics validation, so Jordan needs to follow up with the data team tomorrow.",
            "The meeting closed with an action item to verify the rollout checklist and confirm every owner before launch.",
        ]
    )
    result = fallback_agent().generate(chunks)

    assert detect_video_type(chunks) == VideoType.MEETING
    assert result.suitable is True
    assert result.video_type == VideoType.MEETING
    assert "decision" in {card.card_type for card in result.cards}
    assert "action_item" in {card.card_type for card in result.cards}


def test_missing_api_key_uses_fallback_metadata():
    chunks = chunks_from_texts(
        [
            "This lesson explains a useful concept with enough detail to support careful review and later recall.",
            "The instructor demonstrates the first step and explains why each part of the workflow is necessary.",
            "A second example compares the expected result with a common mistake and shows how to correct it.",
            "The final section reviews the main principle and gives learners a practical exercise to complete.",
        ]
    )
    result = fallback_agent().generate(chunks)

    assert result.suitable is True
    assert result.generation_mode == "fallback"
    assert result.reason_code == "missing_api_key"
    assert "API key is not configured" in (result.reason_message or "")


class WorkingCardsGemini:
    available = True

    def status(self):
        return AiStatus(available=True)

    def generate_learning_cards(self, chunks):
        return GeneratedLearningCardsPayload(
            suitable=True,
            video_type=VideoType.COURSE_OR_TUTORIAL,
            cards=[
                GeneratedLearningCardPayload(
                    front="How do code and markdown cells differ?",
                    back="Code cells execute computation while markdown cells explain it.",
                    card_type="concept",
                    source_chunk_id=chunks[0].id,
                    confidence="high",
                )
            ],
        )


def test_gemini_available_without_cache_generates_gemini_cards(tmp_path):
    settings = Settings(data_dir=tmp_path)
    storage = LocalJobStorage(settings)
    job_id = str(uuid4())
    storage.create_job_dirs(job_id)
    chunks = chunks_from_texts(
        [
            "This tutorial explains that code cells execute computation while markdown cells document the reasoning for readers.",
            "The lesson then demonstrates how to run a cell and inspect the resulting output before continuing.",
            "A practical example shows how changing an input value affects the computation and displayed result.",
        ]
    )
    agent = LearningCardsAgent(storage, WorkingCardsGemini())

    result = agent.get_or_generate(job_id, chunks)

    assert result.generation_mode == "gemini"
    assert result.ai_available is True
    assert result.cards[0].timestamp_label == "0:00–0:45"


def test_cached_missing_key_fallback_is_marked_stale_when_gemini_is_available(tmp_path):
    settings = Settings(data_dir=tmp_path)
    storage = LocalJobStorage(settings)
    job_id = str(uuid4())
    storage.create_job_dirs(job_id)
    cached = LearningCardsResult(
        suitable=True,
        video_type=VideoType.GENERAL,
        generation_mode="fallback",
        reason_code="missing_api_key",
        reason_message="Gemini API key is not configured.",
        cards=[
            LearningCard(
                id="card-1",
                front="What is the key point?",
                back="The transcript contains a grounded point.",
                card_type="key_point",
                video_type=VideoType.GENERAL,
                timestamp_start=0,
                timestamp_end=10,
                timestamp_label="0:00–0:10",
                evidence_excerpt="The transcript contains a grounded point.",
            )
        ],
    )
    storage.atomic_write_json(storage.job_dir(job_id) / "cards" / "cards.json", cached)
    agent = LearningCardsAgent(storage, WorkingCardsGemini())

    result = agent.get_or_generate(job_id, chunks_from_texts(["unused transcript"] * 4))

    assert result.generation_mode == "fallback"
    assert result.reason_code == "stale_fallback_cache"
    assert result.cache_status == "stale_fallback"
    assert result.can_regenerate is True


class SchemaFailingGemini:
    available = True

    def status(self):
        return AiStatus(available=True)

    def generate_learning_cards(self, chunks):
        raise CardsSchemaValidationError()

    def safe_failure_status(self, error):
        return SimpleNamespace(
            available=False,
            reason_code="provider_error",
            reason_message="generic provider error",
        )


def test_cards_schema_failure_returns_safe_specific_reason():
    chunks = chunks_from_texts(
        [
            "This tutorial introduces a clear concept and explains why it matters for the rest of the workflow.",
            "The instructor gives a detailed example and demonstrates the first repeatable step for learners.",
            "Another section compares two approaches and explains how to recognize the correct result.",
            "The conclusion reviews the important lesson and suggests a practical exercise for further study.",
        ]
    )

    result = LearningCardsAgent(None, SchemaFailingGemini()).generate(chunks)

    assert result.generation_mode == "fallback"
    assert result.reason_code == "schema_validation_failed"
    assert result.ai_available is True
    assert "structured format" in (result.reason_message or "")
    assert "traceback" not in (result.reason_message or "").casefold()


class SequencedModels:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(text=next(self.responses))


def valid_cards_json():
    return """
{
  "suitable": true,
  "video_type": "course_or_tutorial",
  "reason_code": null,
  "reason_message": null,
  "cards": [
    {
      "front": "What is a notebook?",
      "back": "It combines executable code and explanatory text.",
      "card_type": "concept",
      "source_chunk_id": "chunk-0",
      "confidence": "high",
      "reason": "Core concept"
    }
  ]
}
"""


def test_truncated_cards_json_retries_with_smaller_request():
    service = GeminiService(Settings(gemini_api_key="configured"))
    models = SequencedModels(
        [
            '{"suitable": true, "video_type": "course_or_tutorial", "cards": [{"front": "Cut',
            valid_cards_json(),
        ]
    )
    service._client = SimpleNamespace(models=models)

    result = service.generate_learning_cards(
        chunks_from_texts(["A notebook contains executable code and explanatory text."])
    )

    assert result.cards[0].source_chunk_id == "chunk-0"
    assert len(models.calls) == 2
    assert "no more than 6" in models.calls[0]["contents"]
    assert "no more than 3" in models.calls[1]["contents"]
    assert models.calls[0]["config"].max_output_tokens == 6000
    assert models.calls[1]["config"].max_output_tokens == 3500


def test_repeated_truncated_cards_json_uses_extractive_fallback():
    service = GeminiService(Settings(gemini_api_key="configured"))
    models = SequencedModels(
        [
            '{"suitable": true, "cards": [{"front": "Cut',
            '{"suitable": true, "cards": [{"front": "Still cut',
        ]
    )
    service._client = SimpleNamespace(models=models)
    chunks = chunks_from_texts(
        [
            "This tutorial explains a notebook concept with enough detail for learners to review later.",
            "The instructor demonstrates the first step and shows how to execute a code cell correctly.",
            "A practical example compares the expected output with a common mistake and its correction.",
            "The final lesson summarizes the principle and provides an exercise for additional practice.",
        ]
    )

    result = LearningCardsAgent(None, service).generate(chunks)

    assert result.generation_mode == "fallback"
    assert result.reason_code == "schema_validation_failed"
    assert result.cards
    assert len(models.calls) == 2


def test_repeated_truncation_raises_specific_internal_error():
    service = GeminiService(Settings(gemini_api_key="configured"))
    service._client = SimpleNamespace(
        models=SequencedModels(['{"cards": [', '{"cards": [{"front": "'])
    )

    with pytest.raises(CardsJsonTruncatedError):
        service.generate_learning_cards(
            chunks_from_texts(["A detailed tutorial transcript supports several useful cards."])
        )
