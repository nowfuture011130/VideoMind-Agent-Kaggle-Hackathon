from app.agents.state import ProcessingState
from app.models import JobStatus, TranscriptSegment


def timestamp(seconds: float, separator: str) -> str:
    total_ms = max(0, round(seconds * 1000))
    hours, remainder = divmod(total_ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}{separator}{millis:03d}"


def to_srt(segments: list[TranscriptSegment]) -> str:
    return "\n".join(
        f"{index}\n{timestamp(segment.start, ',')} --> {timestamp(segment.end, ',')}\n{segment.text}\n"
        for index, segment in enumerate(segments, start=1)
    )


def to_vtt(segments: list[TranscriptSegment]) -> str:
    cues = "\n".join(
        f"{timestamp(segment.start, '.')} --> {timestamp(segment.end, '.')}\n{segment.text}\n"
        for segment in segments
    )
    return f"WEBVTT\n\n{cues}"


def to_txt(segments: list[TranscriptSegment]) -> str:
    return "\n".join(
        f"[{timestamp(segment.start, '.')[:-4]}] {segment.text}" for segment in segments
    )


def subtitle_node(storage):
    def run(state: ProcessingState):
        job_id = state["job_id"]
        storage.update_manifest(
            job_id,
            status=JobStatus.GENERATING_SUBTITLES,
            stage="Subtitle Agent is creating SRT, VTT, and TXT files.",
            progress=73,
        )
        directory = storage.job_dir(job_id) / "subtitles"
        segments = state["transcript"].segments
        (directory / "transcript.srt").write_text(to_srt(segments), encoding="utf-8")
        (directory / "transcript.vtt").write_text(to_vtt(segments), encoding="utf-8")
        (directory / "transcript.txt").write_text(to_txt(segments), encoding="utf-8")
        manifest = storage.load_manifest(job_id)
        storage.update_manifest(
            job_id,
            results=manifest.results.model_copy(update={"subtitles": True}),
        )
        return {}

    return run

