from app.agents.subtitle import timestamp, to_srt, to_vtt
from app.models import TranscriptSegment


def test_timestamp_formats():
    assert timestamp(65.25, ",") == "00:01:05,250"
    assert timestamp(65.25, ".") == "00:01:05.250"


def test_subtitle_outputs():
    segments = [TranscriptSegment(id="s1", start=0, end=1.5, text="Hello")]
    assert "1\n00:00:00,000 --> 00:00:01,500" in to_srt(segments)
    assert to_vtt(segments).startswith("WEBVTT")

