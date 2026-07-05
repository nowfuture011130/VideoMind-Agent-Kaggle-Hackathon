import {
  ArrowLeft,
  FileText,
  Layers3,
  MessageSquareText,
  Sparkles,
  Trash2,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api, artifactUrl } from "../api/client";
import { ChatPanel } from "../components/chat/ChatPanel";
import type { ChatMessage } from "../components/chat/ChatPanel";
import { LearningCardsPanel } from "../components/cards/LearningCardsPanel";
import { ProcessingPanel } from "../components/processing/ProcessingPanel";
import { SummaryPanel } from "../components/summary/SummaryPanel";
import { TranscriptPanel } from "../components/transcript/TranscriptPanel";
import { useJobPolling } from "../hooks/useJobPolling";
import type {
  Capabilities,
  LearningCardsResult,
  SummaryResult,
  TranscriptDocument,
} from "../types";
import { formatBytes, formatTime } from "../utils/time";

const resultTabs = [
  { key: "summary", icon: Sparkles, label: "Summary" },
  { key: "transcript", icon: FileText, label: "Transcript" },
  { key: "chat", icon: MessageSquareText, label: "Grounded chat" },
  { key: "cards", icon: Layers3, label: "Learning Cards" },
] as const;

export type VideoSubtitleSelection = {
  code: string;
  label: string;
  useOriginal: boolean;
  ready: boolean;
};

export function JobPage({
  jobId,
  onBack,
}: {
  jobId: string;
  onBack: () => void;
}) {
  const { job, error } = useJobPolling(jobId);
  const [transcript, setTranscript] = useState<TranscriptDocument | null>(null);
  const [summary, setSummary] = useState<SummaryResult | null>(null);
  const [capabilities, setCapabilities] = useState<Capabilities | null>(null);
  const [cards, setCards] = useState<LearningCardsResult | null>(null);
  const [cardsLoading, setCardsLoading] = useState(false);
  const [cardsError, setCardsError] = useState<string | null>(null);
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
  const [chatAiStatus, setChatAiStatus] = useState<{
    ai_available: boolean;
    reason_code: string | null;
    reason_message: string | null;
  } | null>(null);
  const [tab, setTab] = useState<"summary" | "transcript" | "chat" | "cards">(
    "summary",
  );
  const [playbackTime, setPlaybackTime] = useState(0);
  const [subtitleSelection, setSubtitleSelection] =
    useState<VideoSubtitleSelection>({
      code: "original",
      label: "Original",
      useOriginal: true,
      ready: true,
    });
  const video = useRef<HTMLVideoElement>(null);
  const subtitleTrack = useRef<HTMLTrackElement>(null);
  const lastPlaybackUpdate = useRef(0);

  useEffect(() => {
    setChatMessages([]);
    setChatAiStatus(null);
    setCards(null);
    setCardsError(null);
    setSubtitleSelection({
      code: "original",
      label: "Original",
      useOriginal: true,
      ready: true,
    });
  }, [jobId]);

  const loadCards = (regenerate = false) => {
    if (cardsLoading) return;
    setCardsLoading(true);
    setCardsError(null);
    void (regenerate ? api.regenerateCards(jobId) : api.cards(jobId))
      .then(setCards)
      .catch((reason) =>
        setCardsError(
          reason instanceof Error
            ? reason.message
            : "Learning card generation failed.",
        ),
      )
      .finally(() => setCardsLoading(false));
  };

  useEffect(() => {
    if (tab === "cards" && job?.status === "READY" && !cards && !cardsError) {
      loadCards();
    }
  }, [tab, job?.status, jobId, cards, cardsError]);

  useEffect(() => {
    if (job?.status !== "READY") return;
    void Promise.all([
      api.transcript(jobId),
      api.summary(jobId),
      api.capabilities(),
    ]).then(([nextTranscript, nextSummary, nextCapabilities]) => {
      setTranscript(nextTranscript);
      setSummary(nextSummary);
      setCapabilities(nextCapabilities);
      setChatAiStatus({
        ai_available: nextCapabilities.ai_available,
        reason_code: nextCapabilities.ai_reason_code,
        reason_message: nextCapabilities.ai_reason_message,
      });
    });
  }, [job?.status, jobId]);

  const seek = (seconds: number) => {
    if (video.current) {
      video.current.currentTime = seconds;
      void video.current.play();
      video.current.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  };

  const updatePlaybackTime = (force = false) => {
    const element = video.current;
    if (!element) return;
    const now = performance.now();
    if (!force && now - lastPlaybackUpdate.current < 200) return;
    lastPlaybackUpdate.current = now;
    setPlaybackTime(element.currentTime);
  };

  const subtitleUrl =
    subtitleSelection.useOriginal || !subtitleSelection.ready
      ? artifactUrl.subtitle(jobId, "vtt")
      : artifactUrl.translatedSubtitle(jobId, subtitleSelection.code, "vtt");
  const subtitleTrackKey = `${subtitleSelection.code}-${subtitleSelection.ready ? "ready" : "pending"}`;

  const showSubtitleTrack = () => {
    const track = subtitleTrack.current?.track;
    if (track) {
      try {
        track.mode = "showing";
      } catch {
        // Some browsers retain control over native text-track activation.
      }
    }
  };

  if (!job) {
    return (
      <main className="text-theme-secondary mx-auto max-w-5xl px-5 py-20">
        {error || "Loading job…"}
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-7xl px-5 py-8">
      <div className="mb-6 flex items-center justify-between">
        <button
          onClick={onBack}
          className="text-theme-muted hover-text-primary inline-flex items-center gap-2 text-sm"
        >
          <ArrowLeft size={18} /> All jobs
        </button>
        {["READY", "FAILED", "INTERRUPTED"].includes(job.status) && (
          <button
            onClick={() => {
              if (
                window.confirm(
                  "Delete this video and every generated local artifact?",
                )
              ) {
                void api.deleteJob(jobId).then(onBack);
              }
            }}
            className="inline-flex items-center gap-2 text-sm text-[var(--danger)] hover:opacity-80"
          >
            <Trash2 size={17} /> Delete local data
          </button>
        )}
      </div>

      {!["READY", "FAILED", "INTERRUPTED"].includes(job.status) && (
        <ProcessingPanel job={job} />
      )}
      {job.status === "FAILED" && (
        <div className="glass-card alert-error p-6">
          <h2 className="text-xl font-semibold">Processing failed</h2>
          <p className="mt-2 text-sm">{job.error?.message ?? job.stage}</p>
        </div>
      )}
      {job.status === "INTERRUPTED" && (
        <div className="glass-card alert-warning p-6">
          This job was interrupted by a server restart. Delete it and upload
          again.
        </div>
      )}

      {job.status === "READY" && (
        <>
          <section className="grid gap-6 lg:grid-cols-[minmax(0,0.85fr)_minmax(0,1.15fr)]">
            <div>
              <video
                ref={video}
                controls
                preload="metadata"
                src={artifactUrl.media(jobId)}
                onTimeUpdate={() => updatePlaybackTime()}
                onSeeked={() => updatePlaybackTime(true)}
                onLoadedMetadata={() => updatePlaybackTime(true)}
                onPause={() => updatePlaybackTime(true)}
                onEnded={() => updatePlaybackTime(true)}
                className="aspect-video w-full rounded-3xl bg-black shadow-2xl"
              >
                <track
                  key={subtitleTrackKey}
                  ref={subtitleTrack}
                  kind="subtitles"
                  src={subtitleUrl}
                  srcLang={
                    subtitleSelection.code === "original"
                      ? transcript?.language ?? "und"
                      : subtitleSelection.code
                  }
                  label={subtitleSelection.label}
                  default
                  onLoad={showSubtitleTrack}
                />
              </video>
              <div className="glass-card mt-4 p-5">
                <h1 className="text-theme-primary truncate text-xl font-semibold">
                  {job.display_filename}
                </h1>
                <div className="text-theme-muted mt-3 flex flex-wrap gap-2 text-xs">
                  <span className="pill">{formatBytes(job.size_bytes)}</span>
                  <span className="pill">
                    {formatTime(job.duration_seconds ?? 0)}
                  </span>
                  <span className="pill">
                    {job.language ?? "language unknown"}
                  </span>
                  <span className="pill">
                    Whisper {job.transcription_model}
                  </span>
                </div>
              </div>
            </div>

            <div className="glass-card overflow-hidden">
              <nav className="result-tabs tab-border flex items-center justify-center gap-2 overflow-x-auto border-b px-4 sm:px-6">
                {resultTabs.map(({ key, icon: Icon, label }) => (
                  <button
                    key={key}
                    onClick={() => setTab(key)}
                    className={`result-tab flex shrink-0 items-center justify-center gap-2 whitespace-nowrap px-4 py-4 text-sm sm:px-5 ${
                      tab === key ? "tab-active border-b-2" : "tab-inactive"
                    }`}
                  >
                    <Icon size={17} /> {label}
                  </button>
                ))}
              </nav>
              <div className="p-5 sm:p-7">
                {tab === "summary" && summary && (
                  <SummaryPanel
                    summary={summary}
                    onSeek={seek}
                    capabilities={capabilities}
                  />
                )}
                {tab === "transcript" && transcript && (
                  <TranscriptPanel
                    jobId={jobId}
                    transcript={transcript}
                    onSeek={seek}
                    currentTime={playbackTime}
                    onSubtitleSelectionChange={setSubtitleSelection}
                  />
                )}
                {tab === "chat" && (
                  <ChatPanel
                    jobId={jobId}
                    onSeek={seek}
                    capabilities={capabilities}
                    messages={chatMessages}
                    onMessagesChange={setChatMessages}
                    aiStatus={chatAiStatus}
                    onAiStatusChange={setChatAiStatus}
                  />
                )}
                {tab === "cards" && (
                  <LearningCardsPanel
                    result={cards}
                    loading={cardsLoading}
                    error={cardsError}
                    onSeek={seek}
                    onRetry={() => loadCards(false)}
                    onRegenerate={() => loadCards(true)}
                    capabilities={capabilities}
                  />
                )}
              </div>
            </div>
          </section>
        </>
      )}
    </main>
  );
}
