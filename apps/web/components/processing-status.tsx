import { useEffect, useState } from "react";
import { LoaderCircle } from "lucide-react";

const labels: Record<string, string> = {
  "Loading models": "Warming up the AI models. This can take a moment…",
  "Reading documents": "Getting your files ready to read…",
  "Opening chat index": "Opening your searchable documents…",
  "Waiting for the document worker":
    "Your files are in the queue. We’ll start automatically.",
  "Waiting for vision capacity":
    "Waiting for the vision service. We’ll resume automatically.",
  "Building search index":
    "Organizing passages so you can find answers quickly…",
  Chunking: "Chunking your files into searchable passages…",
  Embedding: "Creating embeddings to match questions with relevant passages…",
  "Opening demo":
    "Getting live answers ready. Your demo files are already indexed.",
  "Searching demo": "Looking through the demo files for evidence…",
  Answering: "Finding relevant passages and preparing your answer…",
};

export function ProcessingStatus({
  stage,
  elapsed,
}: {
  stage: string;
  elapsed?: number;
}) {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    if (elapsed !== undefined) return;
    const start = Date.now();
    const timer = setInterval(
      () => setSeconds(Math.floor((Date.now() - start) / 1000)),
      1000,
    );
    return () => clearInterval(timer);
  }, [elapsed]);
  const duration = elapsed ?? seconds;
  const answering = ["Searching demo", "Opening demo", "Answering"].includes(
    stage,
  );
  const description = stage.startsWith("Processed ")
    ? "Reading pages and checking visual details…"
    : stage.startsWith("Reading file ")
      ? "Getting your files ready…"
      : null;
  const label =
    answering && seconds >= 9
      ? seconds >= 25
        ? "Still working on your answer. You can keep reading while you wait."
        : "Getting your answer ready. This may take a moment…"
      : description || labels[stage] || stage;
  return (
    <div className="progress">
      <LoaderCircle className="animate-spin shrink-0" size={16} />
      <span role="status">
        {label}
        {description && <span className="block text-xs mt-1">{stage}</span>}
      </span>
      {duration > 0 && (
        <time aria-hidden="true">
          {Math.floor(duration / 60)}:{String(duration % 60).padStart(2, "0")}
        </time>
      )}
    </div>
  );
}
