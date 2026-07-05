import {
  BrainCircuit,
  Captions,
  MessageSquareText,
  ShieldCheck,
} from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../api/client";
import { UploadCard } from "../components/upload/UploadCard";
import type { Capabilities, JobManifest } from "../types";
import { formatBytes } from "../utils/time";

interface Props {
  onCreated: (jobId: string) => void;
  onOpen: (jobId: string) => void;
}

export function HomePage({ onCreated, onOpen }: Props) {
  const [capabilities, setCapabilities] = useState<Capabilities | null>(null);
  const [jobs, setJobs] = useState<JobManifest[]>([]);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    void Promise.all([api.capabilities(), api.jobs()])
      .then(([nextCapabilities, nextJobs]) => {
        setCapabilities(nextCapabilities);
        setJobs(nextJobs);
      })
      .catch((reason) =>
        setError(
          reason instanceof Error ? reason.message : "Backend unavailable.",
        ),
      );
  }, []);

  const upload = async (file: File, authorized: boolean) => {
    setUploading(true);
    setError("");
    try {
      const result = await api.upload(file, authorized);
      onCreated(result.job_id);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  };

  return (
    <main>
      <section className="mx-auto max-w-5xl px-5 pb-12 pt-16 text-center sm:pt-24">
        <h1 className="text-theme-primary text-4xl font-semibold tracking-tight leading-[1.15] sm:text-6xl sm:leading-[1.12]">
          Turn your videos into
          <span className="gradient-text block">grounded knowledge.</span>
        </h1>
        <p className="text-theme-secondary mx-auto mt-4 max-w-2xl text-base leading-7 sm:text-lg">
          Upload an authorized local video. Specialized agents extract audio,
          transcribe it, create subtitles, build a retrieval index, summarize
          key moments, and answer with evidence.
        </p>
        <div className="mt-8 flex flex-wrap justify-center gap-3 text-xs">
          <span className="pill">
            <ShieldCheck size={15} /> Local transcription
          </span>
          <span className="pill">
            <Captions size={15} /> SRT · VTT · TXT
          </span>
          <span className="pill">
            <MessageSquareText size={15} /> Timestamp-grounded Q&A
          </span>
        </div>
      </section>
      <div className="px-5">
        <UploadCard
          capabilities={capabilities}
          uploading={uploading}
          onUpload={upload}
        />
        {error && (
          <p className="alert-error mx-auto mt-4 max-w-3xl rounded-xl p-3 text-sm">
            {error}
          </p>
        )}
      </div>
      {!!jobs.length && (
        <section className="mx-auto max-w-5xl px-5 py-16">
          <h2 className="section-title">Local analysis jobs</h2>
          <div className="mt-4 grid gap-3">
            {jobs.map((job) => (
              <button
                key={job.id}
                onClick={() => onOpen(job.id)}
                className="glass-card border-accent-hover flex items-center justify-between gap-4 p-4 text-left"
              >
                <div className="min-w-0">
                  <strong className="text-theme-primary block truncate">
                    {job.display_filename}
                  </strong>
                  <span className="text-theme-muted text-xs">
                    {formatBytes(job.size_bytes)} · {job.status}
                  </span>
                </div>
                <span className="text-theme-accent font-mono text-xs">
                  {job.progress}%
                </span>
              </button>
            ))}
          </div>
        </section>
      )}
    </main>
  );
}
