import { useEffect, useState } from "react";
import { LoaderCircle } from "lucide-react";

const labels: Record<string, string> = {
  "Loading models": "Warming up the AI models. This can take a moment…",
  "Waiting for documents": "Checking your documents…",
  "Reading scanned text": "Reading scanned text and checking its accuracy…",
  "Analyzing visual details": "Reading labels, connections and visual details…",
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
  "Opening demo": "Getting live answers ready…",
  "Searching demo": "Looking through the demo files for evidence…",
  Answering: "Finding relevant passages and preparing your answer…",
};

export function ProcessingStatus({ stage }: { stage: string }) {
  const [delay, setDelay] = useState("");
  const answering = ["Searching demo", "Opening demo", "Answering"].includes(
    stage,
  );
  useEffect(() => {
    if (!answering) return;
    const first = setTimeout(
      () => setDelay("Getting your answer ready. This may take a moment…"),
      9000,
    );
    const second = setTimeout(
      () =>
        setDelay(
          "Still working on your answer. You can keep reading while you wait.",
        ),
      25000,
    );
    return () => {
      clearTimeout(first);
      clearTimeout(second);
    };
  }, [answering]);
  const description = stage.startsWith("Processed ")
    ? "Reading pages and checking visual details…"
    : stage.startsWith("Reading file ")
      ? "Getting your files ready…"
      : null;
  const label = (answering && delay) || description || labels[stage] || stage;
  return (
    <div className="progress">
      <LoaderCircle className="animate-spin shrink-0" size={16} />
      <span role="status">
        {label}
        {!answering && stage !== "Opening chat index" && (
          <span className="block text-xs mt-1">
            Preparing new files can take a little longer the first time.
            Follow-up questions are usually much quicker.
          </span>
        )}
        {description && <span className="block text-xs mt-1">{stage}</span>}
      </span>
    </div>
  );
}
