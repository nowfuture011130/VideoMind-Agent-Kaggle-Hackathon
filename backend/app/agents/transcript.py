from app.agents.state import ProcessingState
from app.models import JobStatus, TranscriptChunk, TranscriptDocument, TranscriptSegment


def normalize_segments(segments: list[TranscriptSegment]) -> list[TranscriptSegment]:
    cleaned = []
    for segment in segments:
        text = " ".join(segment.text.split())
        if not text:
            continue
        current = segment.model_copy(update={"text": text})
        if (
            cleaned
            and len(cleaned[-1].text) < 55
            and current.start - cleaned[-1].end <= 1.2
            and len(cleaned[-1].text) + len(current.text) <= 180
        ):
            previous = cleaned[-1]
            cleaned[-1] = previous.model_copy(
                update={"end": current.end, "text": f"{previous.text} {current.text}"}
            )
        else:
            cleaned.append(current)
    return [
        segment.model_copy(update={"id": f"seg-{index:05d}"})
        for index, segment in enumerate(cleaned)
    ]


def build_chunks(
    segments: list[TranscriptSegment],
    max_seconds: float = 90,
    max_chars: int = 900,
) -> list[TranscriptChunk]:
    chunks = []
    start_index = 0
    while start_index < len(segments):
        selected = []
        chars = 0
        cursor = start_index
        while cursor < len(segments):
            candidate = segments[cursor]
            duration = candidate.end - segments[start_index].start
            if selected and (duration > max_seconds or chars + len(candidate.text) > max_chars):
                break
            selected.append(candidate)
            chars += len(candidate.text) + 1
            cursor += 1
        chunks.append(
            TranscriptChunk(
                id=f"chunk-{len(chunks):04d}",
                start=selected[0].start,
                end=selected[-1].end,
                segment_ids=[segment.id for segment in selected],
                text=" ".join(segment.text for segment in selected),
            )
        )
        if cursor >= len(segments):
            break
        start_index = max(start_index + 1, cursor - 1)
    return chunks


def transcript_node(storage):
    def run(state: ProcessingState):
        job_id = state["job_id"]
        storage.update_manifest(
            job_id,
            status=JobStatus.NORMALIZING,
            stage="Transcript Agent is cleaning segments and preserving timestamps.",
            progress=65,
        )
        original = state["transcript"]
        segments = normalize_segments(original.segments)
        transcript = TranscriptDocument(
            language=original.language,
            duration_seconds=original.duration_seconds,
            full_text=" ".join(segment.text for segment in segments),
            segments=segments,
        )
        chunks = build_chunks(segments)
        root = storage.job_dir(job_id) / "transcript"
        storage.atomic_write_json(root / "transcript.json", transcript)
        storage.atomic_write_json(root / "chunks.json", [chunk.model_dump() for chunk in chunks])
        manifest = storage.load_manifest(job_id)
        storage.update_manifest(
            job_id,
            results=manifest.results.model_copy(update={"transcript": True}),
        )
        return {"transcript": transcript, "chunks": chunks}

    return run

