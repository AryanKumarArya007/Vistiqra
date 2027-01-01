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
  Bookmark,
  Upload,
  Layers,
  X,
} from "lucide-react";
import { focusFor, type Focus } from "@/lib/evidence";
import { Answer } from "@/components/answer";
import { AttachmentPreview } from "@/components/attachment-preview";
import { ProcessingStatus } from "@/components/processing-status";
import { Landscape, Brand } from "@/components/landscape";
import { Account, type Session } from "@/components/account";
import { action, attach, type Chat } from "@/lib/client";
import "./chat.css";

function fileKey(chat: Chat) {
  return chat.id + "/" + chat.files.map((file) => file.digest).join("/");
}

export default function Workspace() {
  const [session, setSession] = useState<Session>({
    user: null,
    configured: false,
    emailReady: false,
    google: false,
    recent: [],
    connecting: true,
  });
  const [chat, change] = useState<Chat | null>(null),
    [readyKey, setReadyKey] = useState(""),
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
  const files = chat?.files || [];
  const [preview, setPreview] = useState<{
    digest: string;
    page: number;
    focus?: Focus;
  } | null>(null);
  const previewFile = files.find((f) => f.digest === preview?.digest);
  function openSource(name: string, label: string, index: number) {
    const file = files.find((f) => f.name === name);
    if (!file || (file.fromMessage ?? 0) > index) {
      report("This source is no longer attached to the chat.");
      return;
    }
    const page = Number(label.match(/\d+/)?.[0] ?? 1);
    if (page < 1 || (page > file.pages && !/\.csv$/i.test(name))) {
      report("The cited page is unavailable in this file.");
      return;
    }
    setPreview({
      digest: file.digest,
      page,
      focus: focusFor(chat!.messages[index], name, label),
    });
  }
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
    const key = fileKey(c);
    if (job.current?.key === key) return job.current.done;
    const task = { key, done: Promise.resolve(false) };
    job.current = task;
    setProgress("Getting your documents ready. This may take a moment…");
    task.done = (async () => {
      try {
        while (job.current === task) {
          const result = await action("prepare", { id: c.id });
          if (job.current !== task) return false;
          if (result.ready) {
            setReadyKey(key);
            return true;
          }
          if (!result.pending) throw Error("Could not prepare documents.");
          setProgress(result.progress || "Getting your documents ready…");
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
    setPreview((prev) =>
      c?.id === chat?.id && c?.files.some((f) => f.digest === prev?.digest)
        ? prev
        : null,
    );
    if (job.current && (!c || job.current.key !== fileKey(c)))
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
      const params = new URLSearchParams(location.search);
      let s: Session;
      try {
        s = await refresh();
      } catch (failure) {
        const message =
          failure instanceof Error ? failure.message : "Connection failed.";
        setSession((current) => ({
          ...current,
          connecting: false,
          connectionError: message,
        }));
        if (params.has("login") || params.has("token")) show(true);
        throw failure;
      }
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
    status("Making room for your files…");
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
  function detach(file: Chat["files"][number]) {
    if (!chat || busy) return;
    status("Removing file…");
    run(async () => {
      const updated: Chat = await action("detach", {
        id: chat.id,
        name: file.name,
        digest: file.digest,
      });
      select(updated);
      setReadyKey("");
      if (updated.files.length) void prepare(updated);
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
          status("Answering");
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
            "thread " +
            (!chat?.messages.length && !pending && !previewFile ? "empty" : "")
          }
        >
          {chat && previewFile && preview && (
            <AttachmentPreview
              key={chat.id + previewFile.digest}
              id={chat.id}
              file={previewFile}
              page={preview.page}
              focus={preview.focus}
              go={(page) => setPreview({ ...preview, page })}
              close={() => setPreview(null)}
            />
          )}
          {!chat?.messages.length && !pending ? (
            !previewFile && (
              <div className="welcome">
                <Layers size={32} strokeWidth={1.3} />
                <h1>
                  {files.length
                    ? "What would you like to know?"
                    : "Ask your documents"}
                </h1>
                <p>
                  {files.length
                    ? progress
                      ? "You can ask now. We’ll answer as soon as your files are ready."
                      : chat && readyKey === fileKey(chat)
                        ? "All set! Your files are ready to search."
                        : "Ask a question across the files below."
                    : "Drop files here or add them below to start a conversation."}
                </p>
              </div>
            )
          ) : (
            <div className="messages">
              {chat?.messages.map((m, i) => (
                <article className={m.role} key={i}>
                  {m.role === "assistant" ? (
                    <Answer
                      text={m.text}
                      openSource={(file, page) => openSource(file, page, i)}
                    />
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
              <ProcessingStatus
                key={progress ? "preparing" : busy}
                stage={progress || busy}
              />
            )}
            <div className="composer">
              {files.length > 0 && (
                <div className="attachments">
                  {files.map((f) => (
                    <div key={f.name} title={f.name}>
                      <button
                        className="attachment-open"
                        aria-label={`Preview ${f.name}`}
                        onClick={() =>
                          setPreview({ digest: f.digest, page: 1 })
                        }
                      >
                        <FileText size={16} />
                        <span>{f.name}</span>
                      </button>
                      <button
                        className="remove-file"
                        title="Remove from chat"
                        aria-label={`Remove ${f.name} from chat`}
                        disabled={!!busy}
                        onClick={() => detach(f)}
                      >
                        <X size={15} />
                      </button>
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
                  disabled={!!busy}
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
                ? "Add documents, spreadsheets or images to begin."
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
