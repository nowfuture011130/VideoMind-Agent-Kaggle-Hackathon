import re
import math
from dataclasses import dataclass

import numpy as np
from rank_bm25 import BM25Okapi

from app.config import Settings
from app.models import ChatCitation, TranscriptChunk
from app.services.gemini import GeminiService
from app.services.storage import LocalJobStorage


STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "can", "could", "do", "does", "for",
    "from", "how", "i", "in", "is", "it", "me", "my", "of", "on", "or", "should",
    "that", "the", "this", "to", "was", "were", "what", "when", "where", "which", "who",
    "why", "with", "would", "you", "your",
}


def normalize_query(text: str) -> str:
    normalized = text.casefold().replace("’", "'")
    normalized = re.sub(r"https?://\S+", " ", normalized)
    normalized = re.sub(r"[^\w\s'-]", " ", normalized, flags=re.UNICODE)
    return re.sub(r"\s+", " ", normalized).strip()


def normalize_token(token: str) -> str:
    token = token.strip("_'-")
    if len(token) > 4 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 4 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def tokenize(text: str) -> list[str]:
    tokens = re.findall(r"\w+", normalize_query(text), flags=re.UNICODE)
    return [
        normalized
        for token in tokens
        if len(normalized := normalize_token(token)) > 1 and normalized not in STOPWORDS
    ]


def normalize(values: np.ndarray) -> np.ndarray:
    if values.size == 0:
        return values
    low, high = float(values.min()), float(values.max())
    if high <= low:
        return np.ones_like(values) if high > 0 else np.zeros_like(values)
    return (values - low) / (high - low)


@dataclass
class RetrievalResult:
    citations: list[ChatCitation]
    mode: str
    score: float
    evidence_strength: str = "none"


class RetrievalService:
    def __init__(self, settings: Settings, storage: LocalJobStorage, gemini: GeminiService):
        self.settings = settings
        self.storage = storage
        self.gemini = gemini

    def build_index(self, job_id: str, chunks: list[TranscriptChunk]) -> str:
        index_dir = self.storage.job_dir(job_id) / "index"
        self.storage.atomic_write_json(
            index_dir / "metadata.json",
            {"chunk_ids": [chunk.id for chunk in chunks], "embedding_model": None},
        )
        if not self.gemini.available or not chunks:
            return "lexical"
        try:
            vectors = np.asarray(
                self.gemini.embed_texts([chunk.text for chunk in chunks], document=True),
                dtype=np.float32,
            )
            np.save(index_dir / "embeddings.npy", vectors, allow_pickle=False)
            self.storage.atomic_write_json(
                index_dir / "metadata.json",
                {
                    "chunk_ids": [chunk.id for chunk in chunks],
                    "embedding_model": self.settings.gemini_embedding_model,
                },
            )
            return "hybrid"
        except Exception:
            return "lexical"

    def retrieve(self, job_id: str, question: str, chunks: list[TranscriptChunk]) -> RetrievalResult:
        if not chunks:
            return RetrievalResult([], "lexical", 0.0)
        query_tokens = tokenize(question)
        if not query_tokens:
            return RetrievalResult([], "lexical", 0.0)
        documents = [tokenize(chunk.text) for chunk in chunks]
        bm25 = BM25Okapi(documents)
        bm25_raw = np.asarray(bm25.get_scores(query_tokens), dtype=np.float32)
        bm25_positive = np.maximum(bm25_raw, 0)
        bm25_scores = (
            bm25_positive / float(bm25_positive.max())
            if bm25_positive.size and float(bm25_positive.max()) > 0
            else np.zeros_like(bm25_positive)
        )
        term_scores = np.asarray(
            [meaningful_term_score(query_tokens, document, documents) for document in documents],
            dtype=np.float32,
        )
        phrase_scores = np.asarray(
            [intent_phrase_score(question, chunk.text) for chunk in chunks],
            dtype=np.float32,
        )
        proximity_scores = np.asarray(
            [ordered_proximity_score(query_tokens, document) for document in documents],
            dtype=np.float32,
        )
        lexical = (
            0.3 * bm25_scores
            + 0.3 * term_scores
            + 0.2 * phrase_scores
            + 0.2 * proximity_scores
        )
        combined = lexical
        mode = "lexical"
        embeddings_path = self.storage.job_dir(job_id) / "index" / "embeddings.npy"
        if self.gemini.available and embeddings_path.exists():
            try:
                documents = np.load(embeddings_path, allow_pickle=False)
                query = np.asarray(self.gemini.embed_texts([question], document=False)[0])
                document_norms = np.linalg.norm(documents, axis=1)
                query_norm = np.linalg.norm(query)
                semantic = (documents @ query) / np.maximum(document_norms * query_norm, 1e-8)
                semantic = np.clip(semantic, 0, 1)
                combined = 0.55 * semantic + 0.45 * lexical
                mode = "hybrid"
            except Exception:
                mode = "lexical"
        order = np.argsort(combined)[::-1]
        best = float(combined[order[0]]) if len(order) else 0.0
        candidate_threshold = max(
            0.05,
            self.settings.retrieval_min_score * 0.65,
            best * 0.78,
        )
        citations = []
        for index in order:
            score = float(combined[index])
            if score < candidate_threshold:
                continue
            chunk = chunks[int(index)]
            if any(chunks_overlap(existing, chunk) for existing in citations):
                continue
            excerpt = relevant_excerpt(chunk.text, query_tokens)
            citations.append(
                ChatCitation(
                    chunk_id=chunk.id,
                    start=chunk.start,
                    end=chunk.end,
                    timestamp_label=f"{format_time(chunk.start)}–{format_time(chunk.end)}",
                    excerpt=excerpt,
                    reason=evidence_reason(excerpt, query_tokens),
                    relevance=evidence_strength(score),
                )
            )
            result_limit = 1 if len(set(query_tokens)) == 1 else min(3, self.settings.retrieval_top_k)
            if len(citations) >= result_limit:
                break
        return RetrievalResult(citations, mode, best, evidence_strength(best))


def meaningful_term_score(
    query_tokens: list[str],
    document_tokens: list[str],
    all_documents: list[list[str]],
) -> float:
    document_set = set(document_tokens)
    weights = []
    matched = 0.0
    for token in set(query_tokens):
        document_frequency = sum(token in set(document) for document in all_documents)
        weight = math.log((len(all_documents) + 1) / (document_frequency + 0.5)) + 0.5
        weights.append(weight)
        if token in document_set:
            matched += weight
    return matched / sum(weights) if weights else 0.0


def intent_phrase_score(question: str, text: str) -> float:
    query = normalize_query(question)
    content = normalize_query(text)
    score = 0.0
    content_phrases = ("copy and edit", "click", "made of", "consists of", "refers to", "is an")
    if any(term in query for term in ("add", "create", "copy", "edit", "how")):
        if "add" in query and "notebook" in query:
            if "add a notebook" in content or "copy and edit" in content:
                score += 1.0
            elif "add" in content:
                score += 0.25
        elif any(term in content for term in ("copy and edit", "click", "create", "add")):
            score += 0.7
    if any(term in query for term in ("what is", "define", "meaning", "explain")):
        if any(term in content for term in (" is ", "made of", "consists of", "refers to")):
            score += 0.7
    if any(phrase in query and phrase in content for phrase in content_phrases):
        score += 0.3
    return min(score, 1.0)


def ordered_proximity_score(query_tokens: list[str], document_tokens: list[str]) -> float:
    unique_query = list(dict.fromkeys(query_tokens))
    if len(unique_query) < 2:
        return 0.0
    positions = {
        token: [index for index, value in enumerate(document_tokens) if value == token]
        for token in unique_query
    }
    matched_pairs = 0.0
    for left, right in zip(unique_query, unique_query[1:]):
        distances = [
            right_index - left_index
            for left_index in positions.get(left, [])
            for right_index in positions.get(right, [])
            if right_index > left_index
        ]
        if not distances:
            continue
        distance = min(distances)
        matched_pairs += 1.0 if distance <= 2 else 0.5 if distance <= 6 else 0.0
    return matched_pairs / (len(unique_query) - 1)


def relevant_excerpt(text: str, query_tokens: list[str], max_chars: int = 260) -> str:
    sentences = [
        sentence.strip()
        for sentence in re.split(r"(?<=[.!?。！？])\s+", text)
        if sentence.strip()
    ] or [text.strip()]
    scored = sorted(
        enumerate(sentences),
        key=lambda item: (
            sum(token in set(tokenize(item[1])) for token in set(query_tokens)),
            -item[0],
        ),
        reverse=True,
    )
    best_index = scored[0][0]
    excerpt = sentences[best_index]
    if len(excerpt) < 120 and best_index + 1 < len(sentences):
        excerpt = f"{excerpt} {sentences[best_index + 1]}"
    if len(excerpt) > max_chars:
        excerpt = excerpt[: max_chars - 1].rstrip() + "…"
    return excerpt


def evidence_reason(excerpt: str, query_tokens: list[str]) -> str:
    matched = [token for token in dict.fromkeys(query_tokens) if token in set(tokenize(excerpt))]
    if matched:
        return f"This passage directly discusses {', '.join(matched[:4])}."
    return "Semantically related to the question."


def chunks_overlap(existing: ChatCitation, candidate: TranscriptChunk) -> bool:
    overlap = max(0.0, min(existing.end, candidate.end) - max(existing.start, candidate.start))
    shortest = min(existing.end - existing.start, candidate.end - candidate.start)
    return shortest > 0 and overlap / shortest >= 0.6


def evidence_strength(score: float) -> str:
    if score >= 0.55:
        return "strong"
    if score >= 0.2:
        return "moderate"
    if score > 0:
        return "limited"
    return "none"


def format_time(seconds: float) -> str:
    minutes, secs = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"
