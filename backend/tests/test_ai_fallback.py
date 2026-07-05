from types import SimpleNamespace

from app.agents.chat import ChatAgent, is_meta_question
from app.agents.summary import fallback_summary
from app.config import Settings
from app.models import ChatCitation, ChatRequest, TranscriptChunk, TranscriptDocument, TranscriptSegment
from app.services.gemini import GeminiService, GeneratedSummaryPayload
from app.services.retrieval import RetrievalResult


def sample_state():
    segment = TranscriptSegment(
        id="seg-00000",
        start=0,
        end=12,
        text="VideoMind uses transcript evidence to answer questions.",
    )
    chunk = TranscriptChunk(
        id="chunk-0000",
        start=0,
        end=12,
        segment_ids=[segment.id],
        text=segment.text,
    )
    transcript = TranscriptDocument(
        language="en",
        duration_seconds=12,
        full_text=segment.text,
        segments=[segment],
    )
    return {"job_id": "job", "transcript": transcript, "chunks": [chunk]}


def test_missing_api_key_summary_metadata():
    gemini = GeminiService(Settings(gemini_api_key=""))
    result = fallback_summary(sample_state(), gemini.status())

    assert result.generation_mode == "fallback"
    assert result.ai_available is False
    assert result.reason_code == "missing_api_key"
    assert result.reason_message == "Gemini API key is not configured."


def test_invalid_model_error_is_safely_classified():
    status = GeminiService.safe_failure_status(Exception("404 model not found: secret details"))

    assert status.available is False
    assert status.reason_code == "invalid_model"
    assert "may be invalid" in status.reason_message
    assert "secret details" not in status.reason_message


class FakeRetrieval:
    def __init__(self, result):
        self.result = result

    def retrieve(self, job_id, question, chunks):
        return self.result


def test_missing_key_chat_returns_passages_and_metadata():
    citation = ChatCitation(
        chunk_id="chunk-0000",
        start=0,
        end=12,
        excerpt="VideoMind uses transcript evidence to answer questions.",
    )
    retrieval = FakeRetrieval(RetrievalResult([citation], "lexical", 1.0))
    gemini = GeminiService(Settings(gemini_api_key=""))
    agent = ChatAgent(gemini.settings, SimpleNamespace(), retrieval, gemini)

    result = agent.answer("job", ChatRequest(question="How does VideoMind answer?"), sample_state()["chunks"])

    assert result.response_mode == "extractive_fallback"
    assert result.ai_available is False
    assert result.reason_code == "missing_api_key"
    assert result.citations == [citation]
    assert "transcript retrieval found" in result.answer.lower()


def test_retrieval_no_evidence_is_distinct_from_ai_availability():
    retrieval = FakeRetrieval(RetrievalResult([], "lexical", 0.0))
    gemini = GeminiService(Settings(gemini_api_key=""))
    agent = ChatAgent(gemini.settings, SimpleNamespace(), retrieval, gemini)

    result = agent.answer("job", ChatRequest(question="What is absent?"), sample_state()["chunks"])

    assert result.reason_code == "retrieval_no_evidence"
    assert result.ai_available is False
    assert "transcript does not contain enough relevant information" in result.answer.lower()
    assert "api key is not configured" in result.answer.lower()


class FailingGemini:
    available = True

    def status(self):
        return SimpleNamespace(available=True, reason_code=None, reason_message=None)

    def answer(self, question, citations, history):
        raise RuntimeError("upstream timeout with private provider details")

    def safe_failure_status(self, error):
        return GeminiService.safe_failure_status(error)


def test_provider_failure_returns_safe_extracts_and_reason():
    citation = ChatCitation(
        chunk_id="chunk-0000",
        start=0,
        end=12,
        excerpt="VideoMind uses transcript evidence to answer questions.",
    )
    retrieval = FakeRetrieval(RetrievalResult([citation], "hybrid", 1.0))
    settings = Settings(gemini_api_key="configured")
    agent = ChatAgent(settings, SimpleNamespace(), retrieval, FailingGemini())

    result = agent.answer("job", ChatRequest(question="How does it answer?"), sample_state()["chunks"])

    assert result.ai_available is False
    assert result.reason_code == "provider_error"
    assert result.reason_message == (
        "The Gemini model call failed. Transcript-based fallback remains available."
    )
    assert "private provider details" not in result.answer
    assert result.citations == [citation]


def test_gemini_answer_removes_raw_citation_markers():
    from app.services.gemini import clean_answer_citations

    answer = "Use Copy and Edit [41.7–96.8], then run the notebook [Evidence 2]."

    assert clean_answer_citations(answer) == "Use Copy and Edit, then run the notebook."


def test_generated_summary_schema_excludes_runtime_status_metadata():
    fields = GeneratedSummaryPayload.model_fields

    assert "generation_mode" not in fields
    assert "ai_available" not in fields
    assert "reason_code" not in fields


def test_gemini_chat_returns_at_most_three_citations():
    citations = [
        ChatCitation(
            chunk_id=f"chunk-{index}",
            start=index * 10,
            end=index * 10 + 8,
            excerpt=f"Evidence {index}",
        )
        for index in range(5)
    ]
    retrieval = FakeRetrieval(RetrievalResult(citations, "hybrid", 1.0))

    class WorkingGemini:
        available = True

        def status(self):
            return SimpleNamespace(available=True, reason_code=None, reason_message=None)

        def answer(self, question, selected, history):
            assert len(selected) == 3
            return "A grounded answer."

    settings = Settings(gemini_api_key="configured")
    agent = ChatAgent(settings, SimpleNamespace(), retrieval, WorkingGemini())

    result = agent.answer("job", ChatRequest(question="Question"), sample_state()["chunks"])

    assert result.response_mode == "gemini"
    assert len(result.citations) == 3


def test_meta_question_returns_guidance_without_retrieval_refusal():
    retrieval = FakeRetrieval(RetrievalResult([], "lexical", 0.0))
    gemini = GeminiService(Settings(gemini_api_key=""))
    agent = ChatAgent(gemini.settings, SimpleNamespace(), retrieval, gemini)

    result = agent.answer(
        "job",
        ChatRequest(question="What type of questions can you answer?"),
        sample_state()["chunks"],
    )

    assert is_meta_question("How should I use this chat?")
    assert result.reason_code == "meta_guidance"
    assert result.retrieval_mode == "meta"
    assert "definitions" in result.answer
    assert "timestamped evidence" in result.answer
