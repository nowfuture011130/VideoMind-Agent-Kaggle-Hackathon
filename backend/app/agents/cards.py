import re
import logging
from collections import Counter
from threading import Lock
from uuid import uuid4

from app.models import LearningCard, LearningCardsResult, TranscriptChunk, VideoType
from app.services.gemini import (
    AiStatus,
    CardsJsonTruncatedError,
    CardsSchemaValidationError,
    GeneratedLearningCardsPayload,
)

logger = logging.getLogger(__name__)


VIDEO_TYPE_TERMS = {
    VideoType.COURSE_OR_TUTORIAL: {
        "lesson", "learn", "course", "tutorial", "concept", "example", "exercise",
        "notebook", "code", "step",
    },
    VideoType.MEETING: {
        "meeting", "agenda", "decision", "decided", "action", "deadline", "owner",
        "follow", "risk", "team",
    },
    VideoType.INTERVIEW_OR_PODCAST: {
        "interview", "podcast", "guest", "host", "conversation", "believe", "perspective",
        "experience",
    },
    VideoType.PRODUCT_DEMO_OR_HOW_TO: {
        "demo", "feature", "button", "click", "select", "open", "install", "configure",
        "workflow",
    },
    VideoType.NEWS_OR_DOCUMENTARY: {
        "reported", "according", "history", "event", "year", "government", "research",
        "because", "result",
    },
    VideoType.VLOG_OR_NARRATIVE: {
        "today", "visited", "went", "arrived", "then", "later", "trip", "journey", "story",
    },
}

CARD_TYPES = {
    VideoType.COURSE_OR_TUTORIAL: ("concept", "step", "quiz"),
    VideoType.MEETING: ("decision", "action_item", "owner_followup"),
    VideoType.INTERVIEW_OR_PODCAST: ("insight", "quote", "viewpoint"),
    VideoType.PRODUCT_DEMO_OR_HOW_TO: ("feature", "workflow", "faq"),
    VideoType.NEWS_OR_DOCUMENTARY: ("fact", "timeline", "cause_effect"),
    VideoType.VLOG_OR_NARRATIVE: ("moment", "event", "people_place"),
    VideoType.GENERAL: ("key_point", "moment", "faq"),
}

FRONT_TEMPLATES = {
    "concept": "What concept is explained about {topic}?",
    "step": "What step does the video recommend for {topic}?",
    "quiz": "What should you remember about {topic}?",
    "decision": "What decision is recorded about {topic}?",
    "action_item": "What action item is associated with {topic}?",
    "owner_followup": "What follow-up responsibility concerns {topic}?",
    "insight": "What is the main insight about {topic}?",
    "quote": "What memorable point is made about {topic}?",
    "viewpoint": "What perspective is expressed about {topic}?",
    "feature": "What feature is demonstrated for {topic}?",
    "workflow": "How does the workflow for {topic} work?",
    "faq": "What practical question about {topic} does this answer?",
    "fact": "What important fact is presented about {topic}?",
    "timeline": "What happens to {topic} at this point in the timeline?",
    "cause_effect": "What cause-and-effect relationship involves {topic}?",
    "moment": "What memorable moment involving {topic} happens here?",
    "event": "What event involving {topic} is described?",
    "people_place": "Who or what place matters to {topic}?",
    "key_point": "What is the key point about {topic}?",
}

TOPIC_STOPWORDS = {
    "about", "after", "again", "also", "and", "because", "before", "each", "from",
    "into", "that", "the", "their", "then", "this", "through", "video", "what", "when",
    "where", "which", "while", "with", "your",
}


class LearningCardsAgent:
    def __init__(self, storage, gemini):
        self.storage = storage
        self.gemini = gemini
        self._generation_lock = Lock()

    def get_or_generate(
        self, job_id: str, chunks: list[TranscriptChunk]
    ) -> LearningCardsResult:
        path = self.storage.job_dir(job_id) / "cards" / "cards.json"
        if path.exists():
            cached = LearningCardsResult.model_validate_json(path.read_text(encoding="utf-8"))
            return describe_cached_result(cached, self.gemini.available)
        return self.regenerate(job_id, chunks)

    def regenerate(
        self, job_id: str, chunks: list[TranscriptChunk]
    ) -> LearningCardsResult:
        path = self.storage.job_dir(job_id) / "cards" / "cards.json"
        with self._generation_lock:
            result = self.generate(chunks)
            self.storage.atomic_write_json(path, result)
        return result

    def generate(self, chunks: list[TranscriptChunk]) -> LearningCardsResult:
        unsuitable = assess_suitability(chunks)
        if unsuitable:
            return unsuitable.model_copy(update={"ai_available": self.gemini.available})

        ai_status = self.gemini.status()
        if ai_status.available:
            try:
                generated = self.gemini.generate_learning_cards(chunks)
                return ground_generated_cards(generated, chunks)
            except CardsJsonTruncatedError:
                logger.exception("cards_json_truncated")
                ai_status = AiStatus(
                    available=True,
                    reason_code="schema_validation_failed",
                    reason_message=(
                        "Gemini is configured, but its Learning Cards response could not be "
                        "completed in the required structured format."
                    ),
                )
            except CardsSchemaValidationError:
                logger.exception("cards_schema_validation_failed")
                ai_status = AiStatus(
                    available=True,
                    reason_code="schema_validation_failed",
                    reason_message=(
                        "Gemini is configured, but its Learning Cards response did not match "
                        "the required structured format."
                    ),
                )
            except Exception as error:
                logger.exception("Learning Cards Gemini generation failed.")
                ai_status = self.gemini.safe_failure_status(error)
                if ai_status.reason_code == "provider_error":
                    ai_status = AiStatus(
                        available=True,
                        reason_code="provider_unavailable",
                        reason_message=(
                            "Gemini is configured, but Learning Cards generation was temporarily "
                            "unavailable. Transcript fallback cards are shown instead."
                        ),
                    )
        return fallback_cards(chunks, ai_status, self.gemini.available)


def describe_cached_result(
    cached: LearningCardsResult, gemini_available: bool
) -> LearningCardsResult:
    if cached.generation_mode != "fallback":
        return cached.model_copy(
            update={"ai_available": gemini_available, "can_regenerate": False}
        )
    if gemini_available and cached.reason_code == "missing_api_key":
        return cached.model_copy(
            update={
                "ai_available": True,
                "can_regenerate": True,
                "cache_status": "stale_fallback",
                "reason_code": "stale_fallback_cache",
                "reason_message": (
                    "These cards were generated earlier in fallback mode. Gemini is now "
                    "available. Regenerate cards to create AI-powered learning cards."
                ),
            }
        )
    if gemini_available and cached.reason_code == "provider_error":
        return cached.model_copy(
            update={
                "ai_available": True,
                "can_regenerate": True,
                "reason_code": "provider_unavailable",
                "reason_message": (
                    "Gemini is configured, but the earlier Learning Cards request failed "
                    "independently. Regenerate cards to try again."
                ),
            }
        )
    return cached.model_copy(
        update={
            "ai_available": gemini_available,
            "can_regenerate": gemini_available,
        }
    )


def assess_suitability(chunks: list[TranscriptChunk]) -> LearningCardsResult | None:
    text = " ".join(chunk.text.strip() for chunk in chunks if chunk.text.strip())
    words = re.findall(r"[A-Za-z0-9][A-Za-z0-9'-]*|[\u4e00-\u9fff]", text)
    if len(words) < 35 or len(text) < 180:
        return not_suitable(
            "too_short",
            "This video is too short to generate useful learning cards.",
        )
    nonempty = [chunk for chunk in chunks if chunk.text.strip()]
    average_words = len(words) / max(len(nonempty), 1)
    if len(nonempty) >= 4 and average_words < 6:
        return not_suitable(
            "too_fragmented",
            "The transcript is too fragmented to support reliable learning cards.",
        )
    unique_ratio = len({word.casefold() for word in words}) / len(words)
    if len(words) >= 50 and unique_ratio < 0.12:
        return not_suitable(
            "too_noisy",
            "The transcript is too repetitive or noisy to generate useful learning cards.",
        )
    return None


def detect_video_type(chunks: list[TranscriptChunk]) -> VideoType:
    words = re.findall(
        r"[A-Za-z][A-Za-z'-]+",
        " ".join(chunk.text for chunk in chunks).casefold(),
    )
    counts = Counter(words)
    scores = {
        video_type: sum(counts[term] for term in terms)
        for video_type, terms in VIDEO_TYPE_TERMS.items()
    }
    best_type, best_score = max(scores.items(), key=lambda item: item[1])
    return best_type if best_score >= 2 else VideoType.GENERAL


def fallback_cards(
    chunks: list[TranscriptChunk], ai_status: AiStatus, gemini_configured: bool = False
) -> LearningCardsResult:
    video_type = detect_video_type(chunks)
    candidates = extract_candidates(chunks)
    if len(candidates) < 3:
        return not_suitable(
            "not_enough_factual_content",
            (
                "This video does not contain enough clear educational, factual, instructional, "
                "or memorable content to generate useful learning cards."
            ),
            generation_mode="fallback",
        )

    cards = []
    seen = set()
    card_types = CARD_TYPES[video_type]
    for index, (chunk, sentence) in enumerate(candidates):
        normalized = re.sub(r"\W+", " ", sentence.casefold()).strip()
        if normalized in seen:
            continue
        seen.add(normalized)
        card_type = choose_card_type(video_type, sentence, index)
        cards.append(
            LearningCard(
                id=f"card-{uuid4().hex[:10]}",
                front=fallback_front(card_type, sentence),
                back=sentence,
                card_type=card_type,
                video_type=video_type,
                timestamp_start=chunk.start,
                timestamp_end=chunk.end,
                timestamp_label=format_range(chunk.start, chunk.end),
                evidence_excerpt=trim_text(sentence, 280),
                confidence="medium",
                reason=card_reason(card_type),
            )
        )
        if len(cards) >= min(8, max(5, len(card_types))):
            break

    if len(cards) < 3:
        return not_suitable(
            "not_enough_factual_content",
            "The transcript did not contain enough distinct evidence for useful learning cards.",
            generation_mode="fallback",
        )
    return LearningCardsResult(
        suitable=True,
        video_type=video_type,
        generation_mode="fallback",
        reason_code=ai_status.reason_code or "extractive_fallback",
        reason_message=(
            f"{ai_status.reason_message or 'AI generation is unavailable.'} "
            "These cards were created from extractive transcript evidence."
        ),
        ai_available=gemini_configured,
        can_regenerate=gemini_configured,
        cards=cards,
    )


def ground_generated_cards(
    generated: GeneratedLearningCardsPayload,
    chunks: list[TranscriptChunk],
) -> LearningCardsResult:
    if not generated.suitable or generated.video_type == VideoType.NOT_SUITABLE:
        return not_suitable(
            generated.reason_code or "not_enough_factual_content",
            generated.reason_message
            or "This transcript is not suitable for meaningful learning cards.",
            generation_mode="gemini",
            ai_available=True,
        )
    by_id = {chunk.id: chunk for chunk in chunks}
    allowed_types = set(CARD_TYPES.get(generated.video_type, CARD_TYPES[VideoType.GENERAL]))
    cards = []
    seen = set()
    for candidate in generated.cards:
        chunk = by_id.get(candidate.source_chunk_id)
        normalized_front = re.sub(r"\W+", " ", candidate.front.casefold()).strip()
        if not chunk or not normalized_front or normalized_front in seen:
            continue
        seen.add(normalized_front)
        card_type = (
            candidate.card_type
            if candidate.card_type in allowed_types
            else CARD_TYPES.get(generated.video_type, CARD_TYPES[VideoType.GENERAL])[0]
        )
        cards.append(
            LearningCard(
                id=f"card-{uuid4().hex[:10]}",
                front=candidate.front.strip(),
                back=candidate.back.strip(),
                card_type=card_type,
                video_type=generated.video_type,
                timestamp_start=chunk.start,
                timestamp_end=chunk.end,
                timestamp_label=format_range(chunk.start, chunk.end),
                evidence_excerpt=best_evidence_excerpt(
                    chunk.text, f"{candidate.front} {candidate.back}"
                ),
                confidence=candidate.confidence,
                reason=candidate.reason,
            )
        )
        if len(cards) >= 10:
            break
    if not cards:
        return not_suitable(
            "not_enough_factual_content",
            "The generated cards could not be matched to reliable transcript evidence.",
            generation_mode="error",
        )
    return LearningCardsResult(
        suitable=True,
        video_type=generated.video_type,
        generation_mode="gemini",
        ai_available=True,
        cards=cards,
    )


def extract_candidates(
    chunks: list[TranscriptChunk],
) -> list[tuple[TranscriptChunk, str]]:
    candidates = []
    for chunk in chunks:
        sentences = re.split(r"(?<=[.!?。！？])\s+", chunk.text)
        for sentence in sentences:
            sentence = sentence.strip()
            word_count = len(re.findall(r"\w+", sentence))
            if 8 <= word_count <= 90:
                candidates.append((chunk, trim_text(sentence, 520)))
    return candidates


def choose_card_type(video_type: VideoType, sentence: str, index: int) -> str:
    text = sentence.casefold()
    if video_type == VideoType.MEETING:
        if any(term in text for term in ("decided", "decision", "agreed")):
            return "decision"
        if any(term in text for term in ("will", "action", "need to", "by friday", "deadline")):
            return "action_item"
        if any(term in text for term in ("owner", "follow up", "responsible")):
            return "owner_followup"
    if video_type == VideoType.COURSE_OR_TUTORIAL:
        if any(term in text for term in ("click", "first", "next", "then", "step")):
            return "step"
        if any(term in text for term in (" is ", "means", "refers to", "consists")):
            return "concept"
    return CARD_TYPES[video_type][index % len(CARD_TYPES[video_type])]


def best_evidence_excerpt(text: str, card_text: str) -> str:
    terms = {
        term
        for term in re.findall(r"[A-Za-z0-9][A-Za-z0-9'-]*", card_text.casefold())
        if len(term) > 3
    }
    sentences = [
        sentence.strip()
        for sentence in re.split(r"(?<=[.!?。！？])\s+", text)
        if sentence.strip()
    ] or [text.strip()]
    best = max(
        sentences,
        key=lambda sentence: sum(term in sentence.casefold() for term in terms),
    )
    return trim_text(best, 280)


def card_reason(card_type: str) -> str:
    labels = {
        "concept": "Captures a core concept worth reviewing.",
        "step": "Preserves an actionable step from the video.",
        "quiz": "Supports quick recall of an important point.",
        "decision": "Records a decision made during the discussion.",
        "action_item": "Turns a stated next step into a reviewable card.",
        "owner_followup": "Highlights responsibility or follow-up.",
    }
    return labels.get(card_type, "Captures a useful transcript-grounded point.")


def fallback_front(card_type: str, sentence: str) -> str:
    topic_words = [
        word
        for word in re.findall(r"[A-Za-z0-9][A-Za-z0-9'-]*", sentence.casefold())
        if len(word) > 3 and word not in TOPIC_STOPWORDS
    ]
    topic = " ".join(dict.fromkeys(topic_words[:4])) or "this section"
    return FRONT_TEMPLATES[card_type].format(topic=topic)


def not_suitable(
    reason_code: str,
    reason_message: str,
    generation_mode: str = "fallback",
    ai_available: bool = False,
) -> LearningCardsResult:
    return LearningCardsResult(
        suitable=False,
        video_type=VideoType.NOT_SUITABLE,
        generation_mode=generation_mode,
        reason_code=reason_code,
        reason_message=reason_message,
        ai_available=ai_available,
        can_regenerate=False,
        cards=[],
    )


def trim_text(text: str, limit: int) -> str:
    compact = re.sub(r"\s+", " ", text).strip()
    return compact if len(compact) <= limit else compact[: limit - 1].rstrip() + "…"


def format_range(start: float, end: float) -> str:
    return f"{format_time(start)}–{format_time(end)}"


def format_time(seconds: float) -> str:
    minutes, secs = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"
