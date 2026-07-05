from app.agents.state import ProcessingState
from app.models import JobStatus


def safety_node(storage):
    def run(state: ProcessingState):
        manifest = storage.load_manifest(state["job_id"])
        if not manifest.authorized_use:
            raise ValueError("Authorized-use consent is required.")
        storage.update_manifest(
            manifest.id,
            status=JobStatus.VALIDATING,
            stage="Safety Agent is validating the authorized local upload.",
            progress=10,
        )
        return {}

    return run

