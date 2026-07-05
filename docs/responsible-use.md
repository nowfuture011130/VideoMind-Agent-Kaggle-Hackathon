# Responsible use

VideoMind Agent accepts only local file uploads. Use it only for videos you own, created, or
have explicit permission to process.

## Supported use

- Personal lecture and meeting review where recording and analysis are authorized
- Summarizing a video you created
- Creating accessible subtitles for authorized material
- Searching and asking grounded questions about an uploaded transcript

## Unsupported use

- Downloading media from YouTube, TikTok, Bilibili, Douyin, or other platforms
- Removing watermarks or bypassing access controls
- Processing stolen, private, or unlawfully obtained recordings
- Using transcripts to impersonate, harass, surveil, or expose private individuals
- Treating generated summaries as authoritative legal, medical, or financial advice

## Privacy

Transcription runs locally. If Gemini is enabled, transcript chunks are sent to the configured
Gemini API for summaries, embeddings, and answers. Users must have the right to send that
content to the provider. Leave `GEMINI_API_KEY` empty for the local/extractive path.

Jobs remain under `data/jobs/` until deleted through the interface or filesystem. The MVP has
no accounts or tenant isolation and should not be deployed as an anonymous public service.

## AI limitations

The MVP reasons from speech transcripts, not video frames. Transcription errors propagate to
summaries and answers. Timestamp citations improve inspectability but do not guarantee
correctness. Verify important claims against the source video.

