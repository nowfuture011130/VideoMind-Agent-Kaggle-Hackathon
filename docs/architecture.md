# Architecture

## System overview

```mermaid
flowchart LR
    UI["React upload UI"] --> API["FastAPI"]
    API --> STORE["Local job storage"]
    API --> GRAPH["LangGraph coordinator"]
    GRAPH --> SAFE["Safety Agent"]
    SAFE --> PROCESS["Processing Agent"]
    PROCESS --> TRANSCRIPT["Transcript Agent"]
    TRANSCRIPT --> SUBS["Subtitle Agent"]
    SUBS --> INDEX["Retrieval Index"]
    INDEX --> SUMMARY["Summary Agent"]
    UI --> CHAT["Chat endpoint"]
    CHAT --> RETRIEVE["BM25 + optional Gemini embeddings"]
    RETRIEVE --> ANSWER["Chat Agent"]
```

The processing graph is sequential because every downstream artifact depends on a validated,
timestamped transcript. Each node updates the durable job manifest before work begins, making
the current agent visible to the UI.

## Agent state

LangGraph carries only the job ID and in-process transcript/chunk objects. Durable outputs are
written to `data/jobs/{job_id}`. This keeps restart behavior explicit: unfinished jobs become
`INTERRUPTED`, while completed jobs remain readable.

## Grounded retrieval

Transcript segments are normalized and grouped into overlapping 60–90 second chunks. BM25 is
always available. If Gemini credentials exist, 768-dimensional embeddings are stored as a
NumPy array and combined with lexical scores at 55/45 weighting. The top evidence chunks retain
exact time ranges and become citations.

## Failure boundaries

- Media or transcription failures mark the job failed.
- Gemini or embedding failures degrade to deterministic extractive behavior.
- A failed summary does not invalidate transcript and subtitle artifacts.
- Chat refuses unsupported URL/downloading requests before retrieval.

## Deployment

The MVP is optimized for one local operator and one processing worker. Docker Compose provides
reproducibility. Cloud Run is possible for demonstration, but persistent hosted operation
requires replacing `LocalJobStorage` with Cloud Storage and the executor with a durable task
queue.

