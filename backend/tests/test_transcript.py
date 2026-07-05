from app.agents.transcript import build_chunks, normalize_segments
from app.models import TranscriptSegment


def test_normalize_merges_short_adjacent_segments():
    segments = [
        TranscriptSegment(id="a", start=0, end=1, text="Hello"),
        TranscriptSegment(id="b", start=1.2, end=2, text="world."),
    ]
    result = normalize_segments(segments)
    assert len(result) == 1
    assert result[0].text == "Hello world."
    assert result[0].end == 2


def test_chunks_overlap_by_one_segment():
    segments = [
        TranscriptSegment(id=f"s{index}", start=index * 40, end=index * 40 + 30, text="x" * 400)
        for index in range(4)
    ]
    chunks = build_chunks(segments, max_seconds=70, max_chars=850)
    assert len(chunks) >= 2
    assert set(chunks[0].segment_ids) & set(chunks[1].segment_ids)

