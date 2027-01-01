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
import { action, attach, answerWhenReady, type Chat } from "@/lib/client";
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
  const uploading =
    busy.startsWith("Uploading ") || busy.startsWith("Making room");
  const queued = useRef("");
  const drafts = useRef(new Map<string, string>());
  const waiting = !!pending && (uploading || busy === "Waiting for documents");
  const canSend = !pending && (!busy || uploading);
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
          const delay =
            result.progress === "Waiting for vision capacity" ? 3500 : 1500;
          await new Promise((resolve) => setTimeout(resolve, delay));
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
  // Never restore a deleted conversation from a late open or upload response.
  const deleting = useRef(new Set<string>());
  function select(c: Chat | null) {
    if (c && deleting.current.has(c.id)) return;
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
  // Only the latest foreground request may update the active conversation.
  const operation = useRef(0);
  const sessionRequest = useRef(0);
  async function refresh() {
    const request = ++sessionRequest.current;
    const s = await action("init");
    if (request === sessionRequest.current) setSession(s);
    return s;
  }
  async function run(task: (current: () => boolean) => Promise<void>) {
    const key = ++operation.current;
    const current = () => key === operation.current;
    report("");
    try {
      await task(current);
    } catch (e) {
      if (current()) report(e instanceof Error ? e.message : "Try again.");
    } finally {
      if (current()) {
        status("");
        if (!queued.current) asking("");
      }
    }
  }
  useEffect(() => {
    if (once.current) return;
    once.current = true;
    if (innerWidth < 780) toggle(false);
    run(async (current) => {
      const params = new URLSearchParams(location.search);
      let s: Session;
      try {
        s = await refresh();
        if (!current()) return;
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
          const initial = await action(
            s.user && params.has("save") ? "save" : "open",
            { id },
          );
          if (!current()) return;
          select(initial);
          if (params.has("save")) await refresh();
        } catch (e) {
          if (current()) sessionStorage.removeItem("current");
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
        if (sessionStorage.getItem("current") !== chat.id) return;
        ++operation.current;
        status("");
        asking("");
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
    if (id && deleting.current.has(id)) return;
    if (innerWidth < 780) toggle(false);
    if (chat && waiting) drafts.current.set(chat.id, pending);
    queued.current = "";
    cancelPreparation();
    setPreview(null);
    write("");
    asking("");
    status(id ? "Opening chat…" : "");
    run(async (current) => {
      const next = id ? await action("open", { id }) : null;
      if (current()) {
        select(next);
        if (id) {
          write(drafts.current.get(id) ?? "");
          drafts.current.delete(id);
        }
      }
    });
  }
  async function upload(list: FileList | null) {
    if (busy || !list?.length) return;
    const incoming = Array.from(list);
    if (input.current) input.current.value = "";
    status("Making room for your files…");
    await run(async (current) => {
      let c = chat || (await action("new"));
      if (current()) select(c);
      const errors = [];
      for (const f of incoming) {
        if (current()) status("Uploading " + f.name + "…");
        try {
          c = await attach(f, c.id);
          if (current()) select(c);
        } catch (e) {
          errors.push(f.name + " — " + (e as Error).message);
        }
      }
      if (current()) report(errors.join(" • "));
      if (current() && c.files.length > files.length) void prepare(c);
      if (current() && errors.length && queued.current) {
        write(queued.current);
        queued.current = "";
        asking("");
      }
      await refresh();
    });
  }
  // A send during upload belongs to this batch. Wait for every receipt.
  useEffect(() => {
    if (busy || !queued.current) return;
    const text = queued.current;
    queued.current = "";
    if (error || !chat?.files.length) {
      write(text);
      asking("");
    } else sendQuestion(chat, text);
  }, [busy, chat, error]);
  function detach(file: Chat["files"][number]) {
    if (!chat || busy) return;
    cancelPreparation();
    status("Removing file…");
    run(async (current) => {
      const updated: Chat = await action("detach", {
        id: chat.id,
        name: file.name,
        digest: file.digest,
      });
      if (!current()) {
        await refresh();
        return;
      }
      select(updated);
      setReadyKey("");
      if (updated.cleanupPending)
        report(
          "File removed from chat. Storage cleanup will retry when the document service is available.",
        );
      else if (updated.files.length) void prepare(updated);
      await refresh();
    });
  }
  function ask() {
    const text = query.trim();
    if (!canSend || !text || queued.current) return;
    if (uploading) {
      queued.current = text;
      asking(text);
      write("");
      return;
    }
    if (!chat || !files.length) {
      input.current?.click();
      return;
    }
    sendQuestion(chat, text);
  }
  function cancelQuestion() {
    if (!waiting) return;
    queued.current = "";
    if (!uploading) {
      ++operation.current;
      status("");
    }
    write(pending);
    asking("");
  }
  function sendQuestion(target: Chat, text: string) {
    asking(text);
    write("");
    run(async (current) => {
      let result: Chat | undefined;
      try {
        result = await answerWhenReady(
          current,
          () => {
            status("Waiting for documents");
            return prepare(target);
          },
          () => {
            status("Answering");
            return action("ask", {
              query: text,
              id: target.id,
              digests: target.files.map((f) => f.digest),
            });
          },
        );
      } finally {
        if (current() && !result) write(text);
      }
      if (result && current()) {
        select(result);
        await refresh();
      }
    });
  }
  async function deleteChat(id: string, title: string) {
    if (deleting.current.has(id)) return;
    if (
      !confirm(
        `Delete “${title}” and all its messages and files? This cannot be undone.`,
      )
    )
      return;
    deleting.current.add(id);
    drafts.current.delete(id);
    if (id === chat?.id) {
      queued.current = "";
      ++operation.current;
      cancelPreparation();
      asking("");
      status("Deleting chat…");
    }
    const request = operation.current;
    try {
      const result = await action("delete", { id });
      if (sessionStorage.getItem("current") === id) {
        select(null);
        write("");
      }
      ++sessionRequest.current;
      setSession((s) => ({
        ...s,
        recent: s.recent.filter((r) => r.id !== id),
      }));
      if (result.cleanupPending)
        report("Chat removed. Document cleanup is pending.");
    } catch (e) {
      deleting.current.delete(id);
      report(e instanceof Error ? e.message : "Could not delete chat.");
    } finally {
      if (id === chat?.id && request === operation.current) status("");
    }
  }
  function edit(op: string) {
    if (!chat || busy) return;
    if (op === "save" && !session.user) {
      account(true);
      return;
    }
    const name = op === "rename" ? prompt("Chat title", chat.title) : undefined;
    if (op === "rename" && !name?.trim()) return;
    status("Updating…");
    run(async (current) => {
      const result = await action(op, { id: chat.id, name });
      if (current()) select(result);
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
                <div className="recent-chat" key={r.id}>
                  <button
                    className={r.id === chat?.id ? "active" : ""}
                    onClick={() => open(r.id)}
                  >
                    <MessageSquare />
                    <span>{r.title}</span>
                  </button>
                  <button
                    className="icon delete-chat"
                    title="Delete chat"
                    aria-label={`Delete chat ${r.title}`}
                    onClick={() => deleteChat(r.id, r.title)}
                  >
                    <Trash2 />
                  </button>
                </div>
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
                  aria-label="Delete current chat"
                  onClick={() => deleteChat(chat.id, chat.title)}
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
            {waiting && (
              <div className="queued-question" role="status">
                <span>
                  Question queued. We’ll answer when your files are ready.
                </span>
                <button type="button" onClick={cancelQuestion}>
                  Cancel
                </button>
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
                readOnly={!!pending}
                placeholder={
                  waiting
                    ? "Waiting for your documents…"
                    : pending
                      ? "Preparing your answer…"
                      : "Ask anything about your files…"
                }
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
                  disabled={!canSend || !query.trim()}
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
