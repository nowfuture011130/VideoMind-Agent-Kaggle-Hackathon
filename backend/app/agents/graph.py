from datetime import datetime, timezone

from langgraph.graph import END, START, StateGraph

from app.agents.processing import processing_node
from app.agents.safety import safety_node
from app.agents.state import ProcessingState
from app.agents.subtitle import subtitle_node
from app.agents.summary import index_node, summary_node
from app.agents.transcript import transcript_node
from app.core.errors import VideoMindError
from app.models import JobError, JobStatus


class ProcessingGraph:
    def __init__(self, settings, storage, ffmpeg, transcription, retrieval, gemini):
        graph = StateGraph(ProcessingState)
        graph.add_node("safety_agent", safety_node(storage))
        graph.add_node(
            "processing_agent",
            processing_node(storage, ffmpeg, transcription, settings),
        )
        graph.add_node("transcript_agent", transcript_node(storage))
        graph.add_node("subtitle_agent", subtitle_node(storage))
        graph.add_node("retrieval_index", index_node(storage, retrieval))
        graph.add_node("summary_agent", summary_node(storage, gemini))
        graph.add_edge(START, "safety_agent")
        graph.add_edge("safety_agent", "processing_agent")
        graph.add_edge("processing_agent", "transcript_agent")
        graph.add_edge("transcript_agent", "subtitle_agent")
        graph.add_edge("subtitle_agent", "retrieval_index")
        graph.add_edge("retrieval_index", "summary_agent")
        graph.add_edge("summary_agent", END)
        self.graph = graph.compile()
        self.storage = storage

    def run(self, job_id: str) -> None:
        try:
            self.graph.invoke({"job_id": job_id})
            self.storage.update_manifest(
                job_id,
                status=JobStatus.READY,
                stage="All agents completed successfully.",
                progress=100,
                completed_at=datetime.now(timezone.utc),
            )
        except Exception as exc:
            manifest = self.storage.load_manifest(job_id)
            code = exc.code if isinstance(exc, VideoMindError) else "PROCESSING_FAILED"
            message = exc.message if isinstance(exc, VideoMindError) else str(exc)
            self.storage.update_manifest(
                job_id,
                status=JobStatus.FAILED,
                stage="Processing failed.",
                error=JobError(code=code, message=message[:300], failed_stage=manifest.status.value),
            )

