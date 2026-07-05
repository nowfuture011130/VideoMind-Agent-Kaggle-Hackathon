from pathlib import Path

from app.config import Settings
from app.models import TranscriptChunk
from app.services.gemini import GeminiService
from app.services.retrieval import RetrievalService, normalize, tokenize
from app.services.storage import LocalJobStorage


def test_tokenization_and_normalization():
    assert tokenize("What is a Grounded Video Q&A?") == ["grounded", "video"]
    assert normalize(__import__("numpy").array([1.0, 2.0])).tolist() == [0.0, 1.0]


def notebook_chunks():
    return [
        TranscriptChunk(
            id="copy",
            start=41.7,
            end=96.8,
            segment_ids=["s1"],
            text=(
                "To add a notebook, click Copy and Edit. "
                "This creates your own copy that you can run and modify."
            ),
        ),
        TranscriptChunk(
            id="cells",
            start=137,
            end=190,
            segment_ids=["s2"],
            text=(
                "A notebook is an interactive document made of markdown cells for explanations "
                "and code cells that can be executed."
            ),
        ),
        TranscriptChunk(
            id="dataset",
            start=236,
            end=257,
            segment_ids=["s3"],
            text="Use the data panel to attach a dataset and browse input files.",
        ),
    ]


def retrieval_service(tmp_path: Path):
    settings = Settings(
        data_dir=tmp_path,
        gemini_api_key="",
        retrieval_top_k=5,
        retrieval_min_score=0.08,
    )
    storage = LocalJobStorage(settings)
    storage.create_job_dirs("abc")
    return RetrievalService(settings, storage, GeminiService(settings))


def test_different_questions_retrieve_different_best_chunks(tmp_path):
    service = retrieval_service(tmp_path)

    copy_result = service.retrieve("abc", "how to add a notebook", notebook_chunks())
    definition_result = service.retrieve("abc", "what is a notebook", notebook_chunks())

    assert copy_result.citations[0].chunk_id == "copy"
    assert definition_result.citations[0].chunk_id == "cells"
    assert copy_result.citations[0].chunk_id != definition_result.citations[0].chunk_id


def test_copy_notebook_query_returns_copy_and_edit_excerpt(tmp_path):
    result = retrieval_service(tmp_path).retrieve(
        "abc", "how do I copy a notebook?", notebook_chunks()
    )

    assert result.citations[0].chunk_id == "copy"
    assert "Copy and Edit" in result.citations[0].excerpt
    assert result.citations[0].timestamp_label == "0:41–1:36"
    assert len(result.citations[0].excerpt) <= 260
    assert all(citation.chunk_id != "dataset" for citation in result.citations)


def test_notebook_definition_query_returns_cells_explanation(tmp_path):
    result = retrieval_service(tmp_path).retrieve(
        "abc", "what is a notebook?", notebook_chunks()
    )

    assert result.citations[0].chunk_id == "cells"
    assert "markdown cells" in result.citations[0].excerpt
    assert result.citations[0].reason
    assert len(result.citations) == 1
