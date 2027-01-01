"use client";
import { useEffect, useRef, useState } from "react";
import {
  ArrowUp,
  ArrowUpRight,
  ChevronDown,
  FileText,
  ImageIcon,
  Table2,
  Layers,
  RefreshCcw,
  X,
  Files,
  Lightbulb,
} from "lucide-react";
import { PreviewHandles } from "./preview-handles";
import { Answer } from "@/components/answer";
import { ProcessingStatus } from "@/components/processing-status";
import { Brand, Landscape } from "@/components/landscape";
import { examples, fileURL } from "./examples";
import "../chat/chat.css";
import "./demo.css";

type Message = { role: "user" | "assistant"; text: string };
type Source = (typeof examples)[number];

async function request(body: object, signal: AbortSignal) {
  const response = await fetch("/api/demo", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    cache: "no-store",
    signal,
  });
  const data = await response.json();
  if (!response.ok) throw Error(data.error || "Try another question.");
  return data;
}

function Preview({
  source,
  page,
  close,
}: {
  source: Source;
  page: number;
  close: () => void;
}) {
  const [rows, setRows] = useState<string[][]>([]);
  const [filter, setFilter] = useState("");
  const [opening, setOpening] = useState(true);
  const url = fileURL(source.file);
  const csv = source.file.endsWith(".csv");
  useEffect(() => {
    if (!csv) return;
    const controller = new AbortController();
    // The bundled sample contains only unquoted, comma-separated fields.
    fetch(url, { signal: controller.signal })
      .then((r) => {
        if (!r.ok) throw Error();
        return r.text();
      })
      .then((t) =>
        setRows(
          t
            .trim()
            .split(/\r?\n/)
            .map((row) => row.split(",")),
        ),
      )
      .catch(() => {
        if (!controller.signal.aborted) setRows([[]]);
      });
    return () => controller.abort();
  }, [url, csv]);
  return (
    <section className="preview" aria-label={source.title}>
      <PreviewHandles />
      <div className="row">
        <strong>{source.title}</strong>
        <a
          href={source.file.endsWith(".pdf") ? url + "#page=" + page : url}
          target="_blank"
          rel="noopener noreferrer"
        >
          {csv ? "Download CSV" : "Open original"} <ArrowUpRight size={15} />
        </a>
        <button className="icon" aria-label="Close preview" onClick={close}>
          <X />
        </button>
      </div>
      {!csv && opening && (
        <div role="status" className="note">
          Opening the preview. You can already ask a question below.
        </div>
      )}
      {csv ? (
        <>
          <input
            type="search"
            placeholder="Find a player, team or match…"
            aria-label="Search rows"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          />
          <div className="csv-wrap">
            {!rows.length ? (
              "Getting the spreadsheet ready…"
            ) : !rows[0].length ? (
              "Could not preview this file."
            ) : (
              <table>
                <thead>
                  <tr>
                    <th>Row</th>
                    {rows[0].map((col) => (
                      <th key={col}>{col.replaceAll("_", " ")}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.slice(1).map(
                    (row, i) =>
                      row
                        .join(" ")
                        .toLowerCase()
                        .includes(filter.trim().toLowerCase()) && (
                        <tr key={i}>
                          <th>{i + 1}</th>
                          {row.map((value, j) => (
                            <td key={j}>{value}</td>
                          ))}
                        </tr>
                      ),
                  )}
                </tbody>
              </table>
            )}
          </div>
        </>
      ) : source.file.endsWith(".pdf") ? (
        <iframe
          title={source.title}
          src={url + "#page=" + page}
          onLoad={() => setOpening(false)}
        />
      ) : (
        <img
          src={url}
          alt={source.title}
          onLoad={() => setOpening(false)}
          onError={() => setOpening(false)}
        />
      )}
    </section>
  );
}

export default function Demo() {
  const [messages, setMessages] = useState<Message[]>([]),
    [showingExample, setShowingExample] = useState(false),
    [draft, setDraft] = useState(""),
    [pending, setPending] = useState(""),
    [warming, setWarming] = useState(false),
    [error, setError] = useState(""),
    [suggest, setSuggest] = useState(false),
    [expandedFile, setExpandedFile] = useState<string | null>(null),
    [library, setLibrary] = useState(false);
  const [preview, setPreview] = useState<{
    source: Source;
    page: number;
  } | null>(null);
  const current = useRef<AbortController | null>(null),
    bottom = useRef<HTMLDivElement>(null);
  function reset() {
    current.current?.abort();
    setShowingExample(false);
    setMessages([]);
    setExpandedFile(null);
    setPending("");
    setDraft("");
    setError("");
    setSuggest(false);
    setLibrary(false);
  }
  useEffect(() => {
    const controller = new AbortController();
    void request({ warm: true }, controller.signal).catch(() => {});
    window.addEventListener("pagehide", reset);
    return () => {
      controller.abort();
      current.current?.abort();
      window.removeEventListener("pagehide", reset);
    };
  }, []);
  useEffect(() => {
    bottom.current?.scrollIntoView({ block: "end", behavior: "instant" });
  }, [messages, pending, preview]);
  function openSource(file: string, label: string) {
    const source = examples.find((s) => s.file === file);
    if (source)
      setPreview({ source, page: Number(label.match(/\d+/)?.[0]) || 1 });
  }
  async function ask(
    value: string,
    example?: Source["questions"][number] & { file: string },
  ) {
    const query = value.trim();
    if (!query || pending) return;
    setSuggest(false);
    setError("");
    const question: Message = { role: "user", text: query };
    const controller = new AbortController();
    current.current = controller;
    setPending(query);
    if (example) {
      setShowingExample(true);
      await new Promise((resolve) => setTimeout(resolve, 500));
      if (controller.signal.aborted) return;
      setShowingExample(false);
      setPending("");
      setMessages([
        ...messages,
        question,
        {
          role: "assistant",
          text:
            example.answer +
            " [" +
            example.file +
            " | Page " +
            example.page +
            "]",
        },
      ]);
      return;
    }
    setDraft("");
    setWarming(false);
    try {
      const history = messages
        .slice(-10)
        .map(({ role, text }) => ({ role, text: text.slice(0, 3000) }));
      const start = Date.now();
      while (!controller.signal.aborted) {
        const result = await request({ query, history }, controller.signal);
        if (result.text) {
          setMessages([
            ...messages,
            question,
            { role: "assistant", text: result.text },
          ]);
          return;
        }
        if (!result.pending || Date.now() - start > 120000)
          throw Error("The demo is busy. Try a suggested question.");
        if (!controller.signal.aborted) setWarming(true);
        await new Promise((resolve) => setTimeout(resolve, 1200));
      }
    } catch (e) {
      if (!controller.signal.aborted) {
        setDraft(query);
        setError(e instanceof Error ? e.message : "Please retry.");
      }
    } finally {
      if (!controller.signal.aborted) setPending("");
    }
  }
  const empty = !messages.length && !pending;
  return (
    <main className="workspace demo">
      <Landscape />
      {library && (
        <button
          className="shade"
          aria-label="Close library"
          onClick={() => setLibrary(false)}
        />
      )}
      <aside className={library ? "visible" : ""}>
        <div className="row">
          <Brand />
          <button
            className="icon phone-only"
            aria-label="Hide files"
            onClick={() => setLibrary(false)}
          >
            <X />
          </button>
        </div>
        <small>Demo library · 5 files</small>
        <div className="recents">
          {examples.map((s) => {
            const Icon = s.file.endsWith(".csv")
              ? Table2
              : s.file.endsWith(".png")
                ? ImageIcon
                : FileText;
            return (
              <button
                key={s.file}
                title={s.file}
                className={preview?.source === s ? "active" : ""}
                onClick={() => {
                  setLibrary(false);
                  setExpandedFile(s.file);
                  setPreview({ source: s, page: 1 });
                }}
              >
                <Icon />
                <span>
                  {s.title}
                  <em>{s.detail}</em>
                </span>
              </button>
            );
          })}
        </div>
        <div className="identity">
          <b>DU</b>
          <span>
            Demo user<em>Temporary profile</em>
          </span>
        </div>
      </aside>
      <section className="conversation">
        <header className="bar">
          <button className="save phone-only" onClick={() => setLibrary(true)}>
            <Files />5 files
          </button>
          <span className="desktop-only">Demo chat</span>
          <div className="flex items-center gap-2">
            <button
              className="icon"
              title="Reset demo"
              aria-label="Reset demo"
              onClick={reset}
            >
              <RefreshCcw />
            </button>
            <a className="save" href="/chat">
              Try your files <ArrowUpRight />
            </a>
          </div>
        </header>
        <div className="thread">
          {preview && (
            <Preview
              key={preview.source.file}
              {...preview}
              close={() => setPreview(null)}
            />
          )}
          <div className={"messages" + (empty ? " intro" : "")}>
            {empty ? (
              <div className="welcome">
                <Layers size={27} />
                <h1>Explore the demo</h1>
                <p>Choose a file or try a suggested question.</p>
              </div>
            ) : (
              <>
                {messages.map((m, i) => (
                  <article className={m.role} key={i}>
                    {m.role === "user" ? (
                      m.text
                    ) : (
                      <Answer
                        text={m.text}
                        openSource={openSource}
                        sourceName={(file) =>
                          examples.find((s) => s.file === file)?.title ?? file
                        }
                      />
                    )}
                  </article>
                ))}
                {pending && <article className="user">{pending}</article>}
                <div ref={bottom} />
              </>
            )}
          </div>
          <div className="dock">
            {error && (
              <div className="error" role="alert">
                {error}
              </div>
            )}
            {pending && !showingExample && (
              <ProcessingStatus
                stage={warming ? "Opening demo" : "Searching demo"}
              />
            )}
            <div className="composer">
              <textarea
                aria-label="Question"
                rows={1}
                placeholder="Ask about the five demo files…"
                value={draft}
                maxLength={3000}
                onChange={(e) => setDraft(e.target.value)}
                onKeyDown={(e) => {
                  if (
                    e.key === "Enter" &&
                    !e.shiftKey &&
                    !e.nativeEvent.isComposing
                  ) {
                    e.preventDefault();
                    void ask(draft);
                  }
                }}
              />
              <div className="row">
                <button
                  className="save question-toggle"
                  aria-expanded={suggest}
                  aria-controls="questions"
                  onClick={() => setSuggest(true)}
                >
                  <Lightbulb />
                  Suggested questions
                </button>
                <button
                  className="send"
                  title="Send question"
                  disabled={!!pending || !draft.trim()}
                  onClick={() => ask(draft)}
                >
                  <ArrowUp size={20} />
                </button>
              </div>
            </div>
            <p className="note">
              Demo chats aren’t saved. Live questions and excerpts go to the AI
              provider.
            </p>
          </div>
        </div>
      </section>
      {suggest && (
        <button
          className="question-shade"
          aria-label="Dismiss questions"
          onClick={() => setSuggest(false)}
        />
      )}
      <section
        className={"questions" + (suggest ? " visible" : "")}
        id="questions"
        aria-label="Suggested questions"
        onKeyDown={(e) => {
          if (e.key === "Escape") setSuggest(false);
        }}
      >
        <header className="row">
          <h2>
            <Lightbulb size={17} />
            Suggested questions
          </h2>
          <button
            className="icon question-toggle"
            onClick={() => setSuggest(false)}
            aria-label="Close questions"
          >
            <X />
          </button>
        </header>
        <div className="choices">
          {examples.map(({ title, file, questions }, i) => {
            const expanded = expandedFile === file;
            return (
              <div key={file}>
                <h3>
                  <button
                    aria-expanded={expanded}
                    aria-controls={`suggestions-${i}`}
                    onClick={() => setExpandedFile(expanded ? null : file)}
                  >
                    {title}
                    <ChevronDown size={16} aria-hidden />
                  </button>
                </h3>
                <div
                  id={`suggestions-${i}`}
                  className="suggestion-list"
                  inert={!expanded}
                >
                  <div>
                    {questions.map((x) => (
                      <button
                        key={x.question}
                        disabled={!!pending}
                        onClick={() => ask(x.question, { ...x, file })}
                      >
                        {x.question}
                        <ArrowUpRight size={15} />
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </section>
    </main>
  );
}
