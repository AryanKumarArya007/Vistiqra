"use client";
import { useState, useRef, useEffect } from "react";
import {
  PanelLeft,
  SquarePen,
  Plus,
  ArrowUp,
  FileText,
  MessageSquare,
  Trash2,
  Pencil,
  UserRound,
  LoaderCircle,
  Bookmark,
  Upload,
  Layers,
} from "lucide-react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Landscape, Brand } from "@/components/landscape";
import { Account, type Session } from "@/components/account";
import { action, attach, type Chat } from "@/lib/client";
import "./chat.css";

export default function Workspace() {
  const [session, setSession] = useState<Session>({
    user: null,
    configured: false,
    emailReady: false,
    google: false,
    recent: [],
    limits: { files: 3, bytes: 10000000, pages: 50 },
  });
  const [chat, change] = useState<Chat | null>(null),
    [query, write] = useState(""),
    [busy, status] = useState("Connecting…"),
    [error, report] = useState(""),
    [progress, setProgress] = useState(""),
    [pending, asking] = useState("");
  const [side, toggle] = useState(true),
    [modal, show] = useState(false),
    [save, setSave] = useState(false),
    [reset, setReset] = useState(""),
    [drag, highlight] = useState(false);
  const end = useRef<HTMLDivElement>(null),
    input = useRef<HTMLInputElement>(null),
    once = useRef(false);
  const files = chat?.files || [],
    limits = session.limits;
  const job = useRef<{ key: string; done: Promise<boolean> } | null>(null);
  function cancelPreparation() {
    job.current = null;
    setProgress("");
  }
  useEffect(
    () => () => {
      job.current = null;
    },
    [],
  );
  function prepare(c: Chat) {
    const key = c.id + "/" + c.files.length;
    if (job.current?.key === key) return job.current.done;
    const task = { key, done: Promise.resolve(false) };
    job.current = task;
    setProgress("Preparing documents…");
    task.done = (async () => {
      const start = Date.now();
      try {
        while (job.current === task) {
          const result = await action("prepare", { id: c.id });
          if (job.current !== task) return false;
          if (result.ready) return true;
          if (!result.pending) throw Error("Could not prepare documents.");
          const elapsed = Math.floor((Date.now() - start) / 1000);
          setProgress(
            (result.progress || "Processing documents") +
              " · " +
              Math.floor(elapsed / 60) +
              ":" +
              String(elapsed % 60).padStart(2, "0"),
          );
          await new Promise((resolve) => setTimeout(resolve, 3500));
        }
      } catch (e) {
        if (job.current === task)
          report(e instanceof Error ? e.message : "Try again.");
      } finally {
        if (job.current === task) cancelPreparation();
      }
      return false;
    })();
    return task.done;
  }
  function select(c: Chat | null) {
    if (job.current && job.current.key !== c?.id + "/" + c?.files.length)
      cancelPreparation();
    change(c);
    if (c) sessionStorage.setItem("current", c.id);
    else sessionStorage.removeItem("current");
  }
  async function refresh() {
    const s = await action("init");
    setSession(s);
    return s;
  }
  async function run(task: () => Promise<void>) {
    report("");
    try {
      await task();
    } catch (e) {
      report(e instanceof Error ? e.message : "Try again.");
    } finally {
      status("");
      asking("");
    }
  }
  useEffect(() => {
    if (once.current) return;
    once.current = true;
    if (innerWidth < 780) toggle(false);
    run(async () => {
      const s = await refresh(),
        params = new URLSearchParams(location.search);
      const token = params.get("token") || "";
      const id = params.get("save") || sessionStorage.getItem("current");
      history.replaceState(null, "", "/chat");
      if (token || params.has("login")) {
        setReset(token);
        show(true);
      }
      if (params.has("error"))
        report("Sign-in link expired or invalid. Please try again.");
      if (id) {
        try {
          select(
            await action(s.user && params.has("save") ? "save" : "open", {
              id,
            }),
          );
          await refresh();
        } catch (e) {
          sessionStorage.removeItem("current");
          throw e;
        }
      }
    });
  }, []);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [chat, pending]);
  useEffect(() => {
    if (!chat?.expires) return;
    const handle = setTimeout(
      () => {
        select(null);
        report("Temporary chat expired after one hour without activity.");
      },
      Math.max(0, Date.parse(chat.expires) - Date.now()),
    );
    return () => clearTimeout(handle);
  }, [chat]);
  function account(saving = false) {
    setReset("");
    setSave(saving);
    show(true);
  }
  function open(id?: string) {
    if (busy) return;
    if (innerWidth < 780) toggle(false);
    write("");
    report("");
    if (!id) {
      select(null);
      return;
    }
    status("Opening chat…");
    run(async () => select(await action("open", { id })));
  }
  async function upload(list: FileList | null) {
    if (busy || !list?.length) return;
    const incoming = Array.from(list);
    if (input.current) input.current.value = "";
    if (
      incoming.length + files.length > limits.files ||
      [...files, ...incoming].reduce((n, f) => n + f.size, 0) > limits.bytes
    ) {
      report("This selection exceeds the upload limits.");
      return;
    }
    status("Preparing chat…");
    await run(async () => {
      let c = chat || (await action("new"));
      select(c);
      const errors = [];
      for (const f of incoming) {
        status("Uploading " + f.name + "…");
        try {
          c = await attach(f, c.id);
          select(c);
        } catch (e) {
          errors.push(f.name + " — " + (e as Error).message);
        }
      }
      report(errors.join(" • "));
      if (c.files.length > files.length) void prepare(c);
      await refresh();
    });
  }
  function ask() {
    if (busy || !query.trim()) return;
    if (!chat || !files.length) {
      input.current?.click();
      return;
    }
    const text = query.trim();
    asking(text);
    write("");
    status("Preparing documents and searching…");
    run(async () => {
      try {
        while (await prepare(chat)) {
          status("Searching documents and writing the answer…");
          const result = await action("ask", { query: text, id: chat.id });
          if (!result.pending) {
            select(result);
            await refresh();
            return;
          }
        }
        write(text);
      } catch (e) {
        write(text);
        throw e;
      }
    });
  }
  function edit(op: string) {
    if (!chat || busy) return;
    if (op === "save" && !session.user) {
      account(true);
      return;
    }
    const name = op === "rename" ? prompt("Chat title", chat.title) : undefined;
    if (op === "rename" && !name?.trim()) return;
    if (op === "delete" && !confirm("Delete this chat and its documents?"))
      return;
    status("Updating…");
    run(async () => {
      const result = await action(op, { id: chat.id, name });
      select(op === "delete" ? null : result);
      await refresh();
    });
  }
  return (
    <main
      className={
        "workspace " + (side ? "expanded " : "") + (drag ? "drag" : "")
      }
      onDragOver={(e) => {
        e.preventDefault();
        highlight(true);
      }}
      onDragLeave={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node))
          highlight(false);
      }}
      onDrop={(e) => {
        e.preventDefault();
        highlight(false);
        upload(e.dataTransfer.files);
      }}
    >
      <Landscape />
      {side && (
        <>
          <button
            className="shade"
            aria-label="Close sidebar"
            onClick={() => toggle(false)}
          />
          <aside>
            <div className="row">
              <Brand />
              <button
                title="Collapse sidebar"
                className="icon"
                onClick={() => toggle(false)}
              >
                <PanelLeft />
              </button>
            </div>
            <button className="new" onClick={() => open()}>
              <SquarePen /> New chat
            </button>
            <small>Recent chats</small>
            <div className="recents">
              {session.recent.map((r) => (
                <button
                  key={r.id}
                  className={r.id === chat?.id ? "active" : ""}
                  onClick={() => open(r.id)}
                >
                  <MessageSquare />
                  <span>{r.title}</span>
                </button>
              ))}
              {!session.recent.length && (
                <p>
                  {session.user
                    ? "Saved chats will appear here."
                    : "Sign in to keep your documents and pick up where you left off."}
                </p>
              )}
            </div>
            <button className="profile" onClick={() => account()}>
              <UserRound />
              <span>{session.user?.name || "Sign in"}</span>
            </button>
          </aside>
        </>
      )}
      <section className="conversation">
        <header className="bar">
          <div className="flex items-center gap-2 min-w-0">
            {!side && (
              <>
                <button
                  title="Open sidebar"
                  className="icon"
                  onClick={() => toggle(true)}
                >
                  <PanelLeft />
                </button>
                <button
                  title="New chat"
                  className="icon"
                  onClick={() => open()}
                >
                  <SquarePen />
                </button>
              </>
            )}
            <span className="truncate">{chat?.title || "New chat"}</span>
          </div>
          <div className="flex items-center gap-1 shrink-0">
            {chat && (
              <>
                <button
                  title="Rename chat"
                  className="icon"
                  onClick={() => edit("rename")}
                >
                  <Pencil />
                </button>
                <button
                  title="Delete chat"
                  className="icon"
                  onClick={() => edit("delete")}
                >
                  <Trash2 />
                </button>
              </>
            )}
            {chat?.guest ? (
              <button className="save" onClick={() => edit("save")}>
                <Bookmark />
                Save chat
              </button>
            ) : (
              !session.user && (
                <button className="save" onClick={() => account()}>
                  Sign in
                </button>
              )
            )}
          </div>
        </header>
        <div
          className={
            "thread " + (!chat?.messages.length && !pending ? "empty" : "")
          }
        >
          {!chat?.messages.length && !pending ? (
            <div className="welcome">
              <Layers size={32} strokeWidth={1.3} />
              <h1>
                {files.length
                  ? "What would you like to know?"
                  : "Ask your documents"}
              </h1>
              <p>
                {files.length
                  ? "Ask a question across the files below."
                  : "Drop files here or add them below to start a conversation."}
              </p>
            </div>
          ) : (
            <div className="messages">
              {chat?.messages.map((m, i) => (
                <article className={m.role} key={i}>
                  {m.role === "assistant" ? (
                    <>
                      <strong>Vistiqra</strong>
                      <Markdown
                        remarkPlugins={[remarkGfm]}
                        components={{
                          img: () => null,
                          a: ({ href, children }) => (
                            <a
                              target="_blank"
                              rel="noopener noreferrer"
                              href={href}
                            >
                              {children}
                            </a>
                          ),
                        }}
                      >
                        {m.text}
                      </Markdown>
                    </>
                  ) : (
                    m.text
                  )}
                </article>
              ))}
              {pending && <article className="user">{pending}</article>}
              <div ref={end} />
            </div>
          )}
          <div className="dock">
            {error && (
              <div className="error" role="alert">
                {error}
              </div>
            )}
            {(busy || progress) && (
              <p className="progress" role="status">
                <LoaderCircle size={16} className="animate-spin" />
                {progress || busy}
              </p>
            )}
            <div className="composer">
              {files.length > 0 && (
                <div className="attachments">
                  {files.map((f) => (
                    <div key={f.name} title={f.name}>
                      <FileText size={16} />
                      <span>{f.name}</span>
                    </div>
                  ))}
                </div>
              )}
              <textarea
                rows={2}
                aria-label="Question"
                maxLength={3000}
                placeholder="Ask anything about your files…"
                value={query}
                onChange={(e) => write(e.target.value)}
                onKeyDown={(e) => {
                  if (
                    e.key === "Enter" &&
                    !e.shiftKey &&
                    !e.nativeEvent.isComposing
                  ) {
                    e.preventDefault();
                    ask();
                  }
                }}
              />
              <div className="row">
                <input
                  type="file"
                  hidden
                  multiple
                  ref={input}
                  accept=".txt,.pdf,.docx,.xlsx,.pptx,.csv,.json,.html,.xml,.png,.jpg,.jpeg,.webp,.bmp,.tif,.tiff"
                  onChange={(e) => upload(e.target.files)}
                />
                <button
                  className="upload"
                  disabled={!!busy || files.length >= limits.files}
                  onClick={() => input.current?.click()}
                >
                  <Plus size={18} />
                  Add files
                </button>
                <button
                  className="send"
                  disabled={!!busy || !query.trim()}
                  title="Send question"
                  onClick={ask}
                >
                  <ArrowUp size={22} />
                </button>
              </div>
            </div>
            <p className="note">
              {!files.length
                ? limits.files +
                  " files · " +
                  limits.bytes / 1000000 +
                  " MB · " +
                  limits.pages +
                  " pages per chat"
                : chat?.guest
                  ? "Temporary chat · Save before one hour of inactivity"
                  : "AI can make mistakes. Check the cited pages."}
            </p>
            {!files.length && (
              <p className="note">
                Relevant text and images go to the AI provider. Avoid sensitive
                files.
              </p>
            )}
          </div>
        </div>
      </section>
      {drag && (
        <div className="drop">
          <Upload /> Drop files here
        </div>
      )}
      {modal && (
        <Account
          close={() => show(false)}
          session={session}
          reset={reset}
          returnURL={save && chat ? "/chat?save=" + chat.id : "/chat"}
        />
      )}
    </main>
  );
}
