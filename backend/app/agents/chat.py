import re
from collections import Counter

from app.config import Settings
from app.core.validation import is_unsupported_chat_request
from app.models import ChatAnswer
from app.services.retrieval import tokenize


META_QUESTION_PATTERNS = (
    r"\bwhat can you (?:answer|help with|do)\b",
    r"\bwhat (?:type|kind)s? of questions\b",
    r"\bhow (?:should|do) i use (?:this )?chat\b",
    r"\bwhat should i ask\b",
    r"\bhelp me use (?:this )?chat\b",
)


def is_meta_question(question: str) -> bool:
    normalized = question.casefold()
    return any(re.search(pattern, normalized) for pattern in META_QUESTION_PATTERNS)


def fallback_meta_guidance(chunks) -> str:
    tokens = Counter(token for chunk in chunks for token in tokenize(chunk.text))
    topics = [token for token, _ in tokens.most_common(4)]
    topic_text = ", ".join(topics) if topics else "the main concepts and steps in this video"
    return (
        "I can help you understand this video’s explanations, definitions, steps, examples, "
        f"and important moments. The transcript appears to cover topics such as {topic_text}. "
        "Try asking: “Summarize the main steps,” “What does the video explain about "
        f"{topics[0] if topics else 'the main topic'}?”, “Where is a key example shown?”, or "
        "“What should I remember from this video?” When the transcript supports an answer, "
        "I’ll show clickable timestamped evidence."
    )


class ChatAgent:
    def __init__(self, settings: Settings, storage, retrieval, gemini):
        self.settings = settings
        self.storage = storage
        self.retrieval = retrieval
        self.gemini = gemini

    def answer(self, job_id: str, request, chunks):
        ai_status = self.gemini.status()
        if is_unsupported_chat_request(request.question):
            return ChatAnswer(
                answer=(
                    "VideoMind only analyzes authorized local uploads. It does not download "
                    "third-party videos or remove watermarks."
                ),
                citations=[],
                grounded=False,
                retrieval_mode="safety",
                response_mode="safety",
                ai_available=ai_status.available,
                reason_code="unsupported_request",
                reason_message="VideoMind only supports understanding authorized local uploads.",
            )
        if is_meta_question(request.question):
            if ai_status.available:
                try:
                    answer = self.gemini.answer_meta(request.question, chunks)
                    return ChatAnswer(
                        answer=answer,
                        citations=[],
                        grounded=False,
                        retrieval_mode="meta",
                        response_mode="gemini",
                        ai_available=True,
                        reason_code="meta_guidance",
                        reason_message="General chat guidance does not require transcript evidence.",
                    )
                except Exception as error:
                    ai_status = self.gemini.safe_failure_status(error)
            return ChatAnswer(
                answer=fallback_meta_guidance(chunks),
                citations=[],
                grounded=False,
                retrieval_mode="meta",
                response_mode="extractive_fallback",
                ai_available=ai_status.available,
                reason_code="meta_guidance",
                reason_message="General chat guidance does not require transcript evidence.",
            )
        result = self.retrieval.retrieve(job_id, request.question, chunks)
        if result.score < self.settings.retrieval_min_score or not result.citations:
            if ai_status.available:
                answer = (
                    "The transcript does not contain enough relevant information to answer this "
                    "question confidently. Try asking about a definition, step, example, or "
                    "specific topic mentioned in the video. You can also ask, “What can you answer?”"
                )
                reason_message = "The transcript does not contain enough relevant information."
            else:
                answer = (
                    "The transcript does not contain enough relevant information for this question. "
                    "Try asking about a definition, step, example, or timestamp from the video. "
                    f"Full AI reasoning is also unavailable because {ai_status.reason_message}"
                )
                reason_message = (
                    "No relevant transcript evidence was found. "
                    f"{ai_status.reason_message}"
                )
            return ChatAnswer(
                answer=answer,
                citations=[],
                grounded=False,
                retrieval_mode=result.mode,
                response_mode="extractive_fallback",
                ai_available=ai_status.available,
                reason_code="retrieval_no_evidence",
                reason_message=reason_message,
            )
        citations = result.citations[:3]
        if ai_status.available:
            try:
                answer = self.gemini.answer(
                    request.question,
                    citations,
                    [item.model_dump() for item in request.history],
                )
                return ChatAnswer(
                    answer=answer,
                    citations=citations,
                    grounded=True,
                    retrieval_mode=result.mode,
                    response_mode="gemini",
                    ai_available=True,
                )
            except Exception as error:
                ai_status = self.gemini.safe_failure_status(error)
        answer = (
            "AI answer generation is unavailable, but transcript retrieval found relevant "
            "evidence. Review the timestamped passages below."
        )
        return ChatAnswer(
            answer=answer,
            citations=citations,
            grounded=True,
            retrieval_mode=result.mode,
            response_mode="extractive_fallback",
            ai_available=False,
            reason_code=ai_status.reason_code,
            reason_message=ai_status.reason_message,
        )
