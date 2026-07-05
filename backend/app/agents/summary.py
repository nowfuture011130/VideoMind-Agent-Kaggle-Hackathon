import re
from collections import Counter

from app.agents.state import ProcessingState
from app.models import Chapter, ImportantMoment, JobStatus, SummaryResult
from app.services.gemini import AiStatus


def fallback_summary(state: ProcessingState, ai_status: AiStatus | None = None) -> SummaryResult:
    ai_status = ai_status or AiStatus(
        available=False,
        reason_code="fallback",
        reason_message="AI generation is unavailable. Showing an extractive transcript summary.",
    )
    chunks = state["chunks"]
    transcript = state["transcript"]
    first = chunks[0].text if chunks else transcript.full_text
    sentence = re.split(r"(?<=[.!?。！？])\s+", first)[0][:300] or "Transcript generated."
    chapters = [
        Chapter(
            title=f"Section {index + 1}",
            start=chunk.start,
            end=chunk.end,
            summary=chunk.text[:240],
        )
        for index, chunk in enumerate(chunks[:6])
    ]
    words = re.findall(r"[A-Za-z]{4,}|[\u4e00-\u9fff]{2,}", transcript.full_text.lower())
    common = [word for word, _ in Counter(words).most_common(8)]
    takeaways = [f"Recurring topic: {word}" for word in common[:5]]
    moments = [
        ImportantMoment(
            start=chunk.start,
            end=chunk.end,
            title=f"Key section {index + 1}",
            reason=chunk.text[:180],
        )
        for index, chunk in enumerate(chunks[:3])
    ]
    return SummaryResult(
        one_sentence_summary=sentence,
        detailed_summary_markdown="\n\n".join(
            f"## {chapter.title}\n\n{chapter.summary}" for chapter in chapters
        ),
        chapters=chapters,
        key_takeaways=takeaways or ["Review the timestamped transcript for the main points."],
        important_moments=moments,
        generation_mode="fallback",
        ai_available=ai_status.available,
        reason_code=ai_status.reason_code,
        reason_message=ai_status.reason_message,
    )


def index_node(storage, retrieval):
    def run(state: ProcessingState):
        job_id = state["job_id"]
        storage.update_manifest(
            job_id,
            status=JobStatus.INDEXING,
            stage="Transcript Agent is building the grounded retrieval index.",
            progress=81,
        )
        mode = retrieval.build_index(job_id, state["chunks"])
        manifest = storage.load_manifest(job_id)
        storage.update_manifest(
            job_id,
            results=manifest.results.model_copy(update={"index": True}),
        )
        return {"retrieval_mode": mode}

    return run


def summary_node(storage, gemini):
    def run(state: ProcessingState):
        job_id = state["job_id"]
        storage.update_manifest(
            job_id,
            status=JobStatus.SUMMARIZING,
            stage="Summary Agent is generating grounded structured insights.",
            progress=90,
        )
        ai_status = gemini.status()
        summary = fallback_summary(state, ai_status)
        if ai_status.available:
            try:
                summary = gemini.generate_summary(state["chunks"])
            except Exception as error:
                summary = fallback_summary(state, gemini.safe_failure_status(error))
        storage.atomic_write_json(storage.job_dir(job_id) / "summary" / "summary.json", summary)
        manifest = storage.load_manifest(job_id)
        storage.update_manifest(
            job_id,
            results=manifest.results.model_copy(update={"summary": True}),
        )
        return {}

    return run
