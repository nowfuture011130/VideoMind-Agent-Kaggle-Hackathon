# VideoMind Agent

VideoMind Agent is a local-first, multi-agent assistant for understanding authorized
user-uploaded videos. It extracts audio, transcribes speech locally, creates timestamped
subtitles, builds a transcript retrieval index, generates structured summaries, and answers
questions with timestamp evidence.

It deliberately does **not** download third-party videos, bypass platform controls, remove
watermarks, sell subscriptions, or require user accounts.

![VideoMind Screenshot](docs/screenshot.png)
Youtube Link: https://youtu.be/DEvewnlbOxY

## Why this is an agent system

The backend uses a typed LangGraph pipeline with specialized nodes:

1. **Safety Agent** validates consent and the local-only workflow.
2. **Processing Agent** inspects media, extracts audio, and runs faster-whisper.
3. **Transcript Agent** cleans segments and creates overlapping retrieval chunks.
4. **Subtitle Agent** creates SRT, WebVTT, and timestamped TXT.
5. **Summary Agent** creates structured insights with Gemini or a deterministic fallback.
6. **Chat Agent** retrieves evidence and answers only from transcript chunks.

The system demonstrates multi-agent orchestration, security controls, grounded RAG, graceful
degradation, and containerized deployment.

## MVP features

- React + TypeScript upload and results interface
- FastAPI API with typed Pydantic contracts
- MP4, MOV, M4V, MKV, and WebM validation
- Bounded background processing with one worker by default
- ffmpeg audio extraction
- local faster-whisper transcription
- timestamped transcript and subtitle export
- structured summary, chapters, takeaways, and key moments
- BM25 retrieval with optional Gemini embeddings
- timestamp-grounded Q&A and explicit insufficient-evidence behavior
- backend-only API keys
- local job history and explicit deletion
- Docker Compose and Cloud Run guidance

## Requirements

- Python 3.11+
- Node.js 20 or 22 LTS
- [uv](https://docs.astral.sh/uv/)
- ffmpeg and ffprobe
- optional Gemini API key

macOS:

```bash
brew install ffmpeg
```

Ubuntu/Debian:

```bash
sudo apt-get update
sudo apt-get install ffmpeg
```

## Local setup

```bash
cp .env.example .env

cd backend
uv sync
uv run uvicorn app.main:app --reload --port 8000
```

In another terminal:

```bash
cd frontend
npm install
npm run dev
```

Open [http://localhost:5173](http://localhost:5173). API documentation is available at
[http://localhost:8000/docs](http://localhost:8000/docs).

The first transcription downloads the configured faster-whisper model. The `small` model is
the default; use `base` or `tiny` on constrained hardware.

Transcript translation uses a compact one-line-per-segment response format. Its output budget
can be adjusted with `GEMINI_TRANSLATION_MAX_OUTPUT_TOKENS` in `.env` (default: `8192`).

## No-key fallback

If `GEMINI_API_KEY` is empty:

- transcription and subtitle generation remain fully available;
- the summary uses extractive transcript sections and recurring terms;
- chat returns the most relevant transcript passages with timestamp citations;
- the UI labels the result as fallback mode.

## Docker

```bash
cp .env.example .env
docker compose up --build
```

Local artifacts are mounted at `data/jobs/`.

## Tests

```bash
cd backend
uv run pytest
uv run ruff check app tests

cd ../frontend
npm run build
```

Tests cover subtitle timing, transcript normalization/chunk overlap, retrieval helpers,
filename sanitization, and unsupported uploads. LLM wording is intentionally not asserted in
unit tests; groundedness and refusal behavior belong in agent evaluation scenarios.

## Security and privacy

- Uploads require explicit confirmation that the user owns or may analyze the video.
- User filenames never become storage paths; each job receives a UUID directory.
- File size is enforced while streaming.
- Extension, MIME type, file signature, and ffprobe output are validated.
- ffmpeg runs without a shell and with a timeout.
- Transcript content is treated as untrusted quoted data in prompts.
- Gemini keys stay on the backend.
- Raw transcript text and secrets are not logged.
- Local data remains until the user deletes the job.

See [Responsible use](docs/responsible-use.md) for the full policy and limitations.

## Cloud Run note

The container can run on Cloud Run, but the MVP filesystem is local and ephemeral. A serious
hosted deployment must add Cloud Storage, task isolation, IAM or authentication, quotas, and
multi-user authorization. Do not expose this single-user MVP anonymously with sensitive media.

## Project boundaries

VideoMind Agent is independently designed for uploaded-video understanding. The neighboring
`free-video-downloader-master/` repository was used only as a conceptual reference for
timestamped subtitles and frontend/backend separation. No platform downloader, yt-dlp,
payment, account, VIP, watermark, or SaveAny feature is included.

## Documentation

- [Architecture](docs/architecture.md)
- [Responsible use](docs/responsible-use.md)
