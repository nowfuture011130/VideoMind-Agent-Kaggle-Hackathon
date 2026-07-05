from app.agents.state import ProcessingState
from app.models import JobStatus


def processing_node(storage, ffmpeg, transcription, settings):
    def run(state: ProcessingState):
        job_id = state["job_id"]
        manifest = storage.load_manifest(job_id)
        source = storage.job_dir(job_id) / "source" / manifest.stored_filename
        probe = ffmpeg.probe(source)
        storage.update_manifest(
            job_id,
            duration_seconds=probe.duration_seconds,
            status=JobStatus.EXTRACTING_AUDIO,
            stage="Processing Agent is extracting a private local audio track.",
            progress=25,
        )
        audio = storage.job_dir(job_id) / "audio" / "audio.wav"
        ffmpeg.extract_audio(source, audio)
        storage.update_manifest(
            job_id,
            status=JobStatus.TRANSCRIBING,
            stage="Processing Agent is transcribing audio locally with faster-whisper.",
            progress=40,
            transcription_model=settings.whisper_model,
        )
        transcript = transcription.transcribe(audio)
        if not transcript.segments:
            raise ValueError("No speech could be transcribed from this video.")
        storage.update_manifest(job_id, language=transcript.language, progress=58)
        return {"transcript": transcript}

    return run
