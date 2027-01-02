"use client";
import { useState, useRef, useEffect, useEffectEvent } from "react";
import {
  PanelLeft,
  SquarePen,
  Plus,
  ArrowUp,
  FileText,
  MessageSquare,
  LoaderCircle,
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
import {
  action,
  attach,
  applyStatus,
  pastedFiles,
  clearUnread,
  recentIndicator,
  hasUnreadElsewhere,
  type RecentChat,
  type Chat,
} from "@/lib/client";
import "./chat.css";

function RecentIndicator({
  state,
}: {
  state: ReturnType<typeof recentIndicator>;
}) {
  if (!state) return null;
  const label = state === "processing" ? "Processing" : "Answer ready";
  return (
    <span
      className="recent-indicator"
      role="img"
      aria-label={label}
      title={label}
    >
      {state === "processing" ? (
        <LoaderCircle className="motion-safe:animate-spin" aria-hidden />
      ) : (
        <span className="answer-dot" />
      )}
    </span>
  );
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
    [query, write] = useState(""),
    [busy, status] = useState("Connecting…"),
    [error, report] = useState(""),
    [sending, asking] = useState("");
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
  const batch = useRef<{ question: string } | null>(null);
  const progress = chat?.job?.progress ?? "";
  const pending = chat?.job?.query || sending;
  const waiting =
    !!pending &&
    (uploading || (!!chat?.job?.query && progress !== "Answering"));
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
  // Never restore a deleted conversation from a late open or upload response.
  const deleting = useRef(new Set<string>());
  // Guests have no saved recents. Keep only return links for unfinished
  // temporary work in this tab, never filenames, messages or questions.
  const [temporary, setTemporary] = useState<Record<string, number>>({});
  function rememberTemporary(id?: string, expires?: string) {
    const links: Record<string, number> = JSON.parse(
      sessionStorage.getItem("temporaryWork") || "{}",
    );
    if (id) {
      if (expires) links[id] = Date.parse(expires);
      else delete links[id];
    }
    for (const key in links) if (links[key] <= Date.now()) delete links[key];
    sessionStorage.setItem("temporaryWork", JSON.stringify(links));
    setTemporary(links);
  }
  function select(c: Chat | null) {
    if (c && deleting.current.has(c.id)) return;
    setPreview((prev) =>
      c?.id === chat?.id && c?.files.some((f) => f.digest === prev?.digest)
        ? prev
        : null,
    );
    change(c);
    if (c && temporary[c.id]) rememberTemporary(c.id);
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
        asking("");
      }
    }
  }
  useEffect(() => {
    if (once.current) return;
    once.current = true;
    rememberTemporary();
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
  const unread = hasUnreadElsewhere(session.recent, chat);
  const backgroundWork = session.recent.some(
    (r) => r.processing && r.id !== chat?.id,
  );
  // One lightweight list request for all background chats, without transcripts.
  useEffect(() => {
    if (!session.user) return;
    let stopped = false,
      running = false;
    let timer: ReturnType<typeof setTimeout>;
    async function sync() {
      clearTimeout(timer);
      if (stopped || running || document.hidden) return;
      running = true;
      const request = sessionRequest.current;
      let delay = 5000;
      try {
        const recent: RecentChat[] = await action("recent");
        if (stopped || request !== sessionRequest.current) return;
        setSession((s) => ({ ...s, recent }));
        delay = backgroundWork ? 2500 : 30000;
      } catch {
        // Keep the last good list while offline.
      } finally {
        running = false;
        if (!stopped && !document.hidden) timer = setTimeout(sync, delay);
      }
    }
    void sync();
    document.addEventListener("visibilitychange", sync);
    return () => {
      stopped = true;
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", sync);
    };
  }, [session.user?.email, chat?.id, chat?.job?.id, backgroundWork]);

  // A hidden tab or a late response from an abandoned open must not count as read.
  useEffect(() => {
    const id = chat?.id,
      jobId = chat?.unreadAnswer;
    if (!id || !jobId) return;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    function seen() {
      clearTimeout(timer);
      if (document.hidden || stopped) return;
      action("seen", { id, jobId })
        .then(() => {
          setSession((s) => ({
            ...s,
            recent: clearUnread(s.recent, id!, jobId!),
          }));
          change((c) =>
            c && c.id === id && c.unreadAnswer === jobId
              ? { ...c, unreadAnswer: undefined }
              : c,
          );
        })
        .catch(() => {
          if (!stopped) timer = setTimeout(seen, 5000);
        });
    }
    seen();
    document.addEventListener("visibilitychange", seen);
    return () => {
      stopped = true;
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", seen);
    };
  }, [chat?.id, chat?.unreadAnswer]);

  // Polling only observes MongoDB. Stopping it never stops the work.
  useEffect(() => {
    const id = chat?.id,
      job = chat?.job?.id;
    if (!id || !job || busy) return;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    async function observe() {
      try {
        const next: Chat | { progress: string } = await action("status", {
          id,
          jobId: job,
        });
        if (stopped) return;
        if ("progress" in next) {
          change((c) =>
            c &&
            c.id === id &&
            c.job &&
            c.job.id === job &&
            c.job.progress !== next.progress
              ? { ...c, job: { ...c.job, progress: next.progress } }
              : c,
          );
          timer = setTimeout(
            observe,
            next.progress === "Answering" ? 650 : 1800,
          );
          return;
        }
        change((c) => applyStatus(c, id!, job!, next));
        if (!next.job) return;
      } catch {
        // A transient network outage does not invalidate a server job.
      }
      if (!stopped) timer = setTimeout(observe, 2000);
    }
    timer = setTimeout(observe, 750);
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [chat?.id, chat?.job?.id, busy]);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [chat?.id, chat?.messages.length, pending]);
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
    if (chat?.guest && (chat.job || sending || uploading))
      rememberTemporary(chat.id, chat.expires);
    batch.current = null;
    setPreview(null);
    write("");
    asking("");
    status(id ? "Opening chat…" : "");
    run(async (current) => {
      const next = id ? await action("open", { id }) : null;
      if (current()) {
        select(next);
      }
    });
  }
  const paste = useEffectEvent((event: ClipboardEvent) => {
    if (event.defaultPrevented || modal) return;
    const target = event.target;
    if (
      target instanceof HTMLElement &&
      (target.isContentEditable ||
        target.closest(
          'input, [role="dialog"], textarea:not(.composer textarea)',
        ))
    )
      return;
    const incoming = pastedFiles(event.clipboardData, files);
    if (!incoming.length) return;
    event.preventDefault();
    if (busy || pending) {
      report(
        "Please paste your files again when the current request finishes.",
      );
      return;
    }
    void upload(incoming);
  });
  useEffect(() => {
    document.addEventListener("paste", paste);
    return () => document.removeEventListener("paste", paste);
  }, []);

  async function upload(list: FileList | File[] | null) {
    if (busy || pending || !list?.length) return;
    const incomingBatch = { question: "" };
    batch.current = incomingBatch;
    const incoming = Array.from(list);
    if (input.current) input.current.value = "";
    status("Making room for your files…");
    await run(async (current) => {
      let c = chat || (await action("new"));
      if (current()) select(c);
      else if (c.guest) rememberTemporary(c.id, c.expires);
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
      // Keep the batch bound to its original chat across sidebar navigation.
      if (batch.current === incomingBatch) batch.current = null;
      if (incomingBatch.question) {
        try {
          if (!errors.length) {
            if (current()) status("Saving question…");
            const next = await enqueue(c, incomingBatch.question);
            if (current()) select(next);
          } else if (current()) write(incomingBatch.question);
        } catch (e) {
          if (current()) write(incomingBatch.question);
          throw e;
        }
      }
      if (current()) status("Updating…");
      await refresh();
    });
  }
  function detach(file: Chat["files"][number]) {
    if (!chat || busy) return;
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
      if (updated.cleanupPending)
        report(
          "File removed from chat. Storage cleanup will retry when the document service is available.",
        );
      await refresh();
    });
  }
  function ask() {
    const text = query.trim();
    if (!canSend || !text) return;
    if (uploading && batch.current) {
      batch.current.question = text;
      asking(text);
      write("");
      return;
    }
    if (!chat || !files.length) {
      input.current?.click();
      return;
    }
    asking(text);
    write("");
    status("Saving question…");
    run(async (current) => {
      try {
        const next = await enqueue(chat, text);
        if (current()) select(next);
        else await refresh();
      } catch (e) {
        if (current()) write(text);
        throw e;
      }
    });
  }
  function enqueue(target: Chat, text: string) {
    return action("ask", {
      query: text,
      id: target.id,
      digests: target.files.map((f) => f.digest),
    });
  }
  function cancelQuestion() {
    if (!waiting) return;
    if (uploading && batch.current) {
      batch.current.question = "";
      write(pending);
      asking("");
    } else if (chat?.job && !busy) {
      status("Cancelling…");
      run(async (current) => {
        const next = await action("cancel", {
          id: chat.id,
          jobId: chat.job!.id,
        });
        if (current()) {
          select(next);
          write(pending);
        }
      });
    }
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
    if (id === chat?.id) {
      if (batch.current) batch.current.question = "";
      ++operation.current;
      asking("");
      status("Deleting chat…");
    }
    const request = operation.current;
    try {
      const result = await action("delete", { id });
      rememberTemporary(id);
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
            {Object.entries(temporary)
              .filter(
                ([id, expires]) => id !== chat?.id && expires > Date.now(),
              )
              .map(([id], i) => (
                <button key={id} onClick={() => open(id)}>
                  <MessageSquare /> Return to temporary chat {i + 1}
                </button>
              ))}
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
                    <RecentIndicator state={recentIndicator(r, chat)} />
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
                  title={
                    unread ? "Open sidebar · Unread answer" : "Open sidebar"
                  }
                  aria-label={
                    unread
                      ? "Open sidebar, unread answer in another chat"
                      : "Open sidebar"
                  }
                  className="icon sidebar-toggle"
                  onClick={() => toggle(true)}
                >
                  <PanelLeft />
                  {unread && <span className="answer-dot" aria-hidden="true" />}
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
                      : chat?.indexed
                        ? "All set! Your files are ready to search."
                        : "Ask a question across the files below."
                    : "Drop files here, paste them, or use Add files to get started."}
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
            {chat?.failure && !busy && (
              <div className="queued-question" role="alert">
                <span>
                  {chat.failure.query && (
                    <strong>{chat.failure.query} · </strong>
                  )}
                  {chat.failure.message}
                </span>
                <button type="button" onClick={() => edit("retry")}>
                  Retry
                </button>
              </div>
            )}
            {(busy || progress || waiting) && (
              <div className="processing-row">
                {(busy || progress) && (
                  <ProcessingStatus
                    key={busy || progress}
                    stage={busy || progress}
                  />
                )}
                {waiting && (
                  <button type="button" onClick={cancelQuestion}>
                    Cancel
                  </button>
                )}
              </div>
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
                        disabled={!!busy || !!pending}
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
                  title="Choose files or paste with Ctrl+V or ⌘V"
                  disabled={!!busy || !!pending}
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
