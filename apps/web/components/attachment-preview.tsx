import {
  useEffect,
  useState,
  useRef,
  useLayoutEffect,
  useMemo,
  type ReactNode,
} from "react";
import {
  ChevronLeft,
  ChevronRight,
  Download,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import type { Chat } from "@/lib/client";
import { WordPreview } from "./word-preview";
import { PreviewWindow } from "./preview-handles";

import { rectangles, ranges, type Focus, type Word } from "@/lib/evidence";
type FileInfo = Pick<Chat["files"][number], "name" | "pages" | "digest"> & {
  publicUrl?: string;
  title?: string;
};
type Content = {
  word?: Blob;
  image?: string;
  words?: Word[];
  rows?: string[][];
  start?: number;
  text?: string;
  label?: string;
  error?: string;
};

async function readFile(
  id: string,
  digest: string,
  page: number,
  original: boolean,
  signal?: AbortSignal,
) {
  const response = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ op: "preview", id, digest, page, original }),
    cache: "no-store",
    signal,
  });
  if (!response.ok) {
    const result = await response.json().catch(() => null);
    throw Error(result?.error || "Could not load this attachment.");
  }
  return response;
}

// Only scroll the preview. Moving the chat would lose the clicked citation.
function reveal(container: HTMLElement | null) {
  const hit =
    container?.querySelector<HTMLElement>("[data-primary]") ??
    container?.querySelector<HTMLElement>("[data-hit]");
  if (!container || !hit) return;
  const frame = container.getBoundingClientRect(),
    target = hit.getBoundingClientRect();
  container.scrollTop += target.top - frame.top - frame.height * 0.25;
  container.scrollLeft += target.left - frame.left - frame.width * 0.25;
}

function HighlightedPage({
  data,
  focus,
  zoom,
  alt,
}: {
  data: Content;
  focus?: Focus;
  zoom: number;
  alt: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const boxes = useMemo(
    () => rectangles(data.words ?? [], focus),
    [data, focus],
  );
  useLayoutEffect(() => {
    const element = ref.current;
    if (!element || !boxes.length) return;
    const observer = new ResizeObserver(() => reveal(element));
    observer.observe(element);
    observer.observe(element.firstElementChild!);
    reveal(element);
    return () => observer.disconnect();
  }, [boxes, zoom]);
  return (
    <>
      {focus && !boxes.length && (
        <div className="source-note">
          Showing the cited page. No exact passage could be located.
        </div>
      )}
      <div className="page-image" ref={ref}>
        <div className="page-surface" style={{ width: zoom + "%" }}>
          <img alt={alt} src={data.image} onLoad={() => reveal(ref.current)} />
          {boxes.map(([x, y, w, h], i) => (
            <span
              aria-hidden
              data-hit
              key={i}
              style={{
                left: x + "%",
                top: y + "%",
                width: w + "%",
                height: h + "%",
              }}
            />
          ))}
        </div>
      </div>
    </>
  );
}

function HighlightedText({ text, focus }: { text: string; focus?: Focus }) {
  const ref = useRef<HTMLPreElement>(null);
  const spans = useMemo(() => ranges(text, focus), [text, focus]);
  useLayoutEffect(() => reveal(ref.current), [spans]);
  const parts: ReactNode[] = [];
  let offset = 0;
  for (const [a, b] of spans) {
    parts.push(
      text.slice(offset, a),
      <mark key={a} data-hit>
        {text.slice(a, b)}
      </mark>,
    );
    offset = b;
  }
  return (
    <>
      {focus && !spans.length && (
        <div className="source-note">No exact passage could be located.</div>
      )}
      <pre ref={ref} className="page-text">
        {parts}
        {text.slice(offset)}
      </pre>
    </>
  );
}

async function publicPage(
  url: string,
  page: number,
  signal: AbortSignal,
): Promise<Content> {
  if (url.endsWith(".pdf")) {
    const path = url.replace("/demo/", "/demo-pages/") + "/" + page;
    const res = await fetch(path + ".json", { signal });
    if (!res.ok) throw Error("Could not open this page.");
    return { image: path + ".jpg", words: await res.json() };
  }
  if (url.endsWith(".csv")) {
    const response = await fetch(url, { signal });
    if (!response.ok) throw Error("Could not open this spreadsheet.");
    // The bundled public CSV has no quoted fields.
    return {
      rows: (await response.text())
        .trim()
        .split(/\r?\n/)
        .map((line) => line.split(",")),
    };
  }
  return { image: url };
}

function Sheet({
  rows,
  label,
  start = 0,
  focus,
}: {
  rows: string[][];
  label?: string;
  start?: number;
  focus?: Focus;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const hits = useMemo(() => new Set(focus?.rows), [focus]);
  const norm = (s: string) => s.toLowerCase().replace(/[_/-]/g, " ").trim();
  const columns = new Set(focus?.columns?.map(norm));
  const first = focus?.rows?.find((n) => n > 0 && n < rows.length);
  const initial = first
    ? rows.length <= 300
      ? 0
      : Math.max(0, first - 15)
    : start;
  const initialLimit = first && rows.length <= 300 ? rows.length : 100;
  const primary = rows[0]?.findLastIndex((value) => columns.has(norm(value)));
  const [offset, setOffset] = useState(initial);
  useLayoutEffect(() => {
    setFilter("");
    setOffset(initial);
    setLimit(initialLimit);
  }, [focus, initial, initialLimit]);
  useLayoutEffect(() => reveal(ref.current), [focus, offset]);
  const [filter, setFilter] = useState("");
  const [limit, setLimit] = useState(initialLimit);
  const query = filter.trim().toLowerCase();
  const shown = [];
  for (let i = 1 + offset; i < rows.length && shown.length <= limit; i++) {
    if (!query || rows[i].join(" ").toLowerCase().includes(query))
      shown.push(i);
  }
  return (
    <>
      <input
        type="search"
        aria-label="Search rows"
        placeholder={label ? "Search " + label : "Search rows…"}
        value={filter}
        onChange={(e) => {
          setFilter(e.target.value);
          setOffset(0);
          setLimit(100);
        }}
      />
      {focus && !first && (
        <div className="source-note">No exact row could be located.</div>
      )}
      <div className="csv-wrap" ref={ref}>
        {offset > 0 && (
          <button className="save" onClick={() => setOffset(0)}>
            Show from first row
          </button>
        )}
        <table>
          <thead>
            <tr>
              <th>Row</th>
              {rows[0]?.map((v, j) => (
                <th key={j}>{v}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {shown.slice(0, limit).map((i) => (
              <tr key={i}>
                <th>{i}</th>
                {rows[i].map((v, j) => (
                  <td
                    key={j}
                    data-primary={
                      i === first && j === Math.max(0, primary)
                        ? true
                        : undefined
                    }
                    data-hit={
                      hits.has(i) &&
                      (!columns.size || columns.has(norm(rows[0]?.[j] ?? "")))
                        ? true
                        : undefined
                    }
                  >
                    {v}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        {shown.length > limit && (
          <button className="save" onClick={() => setLimit(limit + 100)}>
            Show more rows
          </button>
        )}
      </div>
    </>
  );
}

function PageContent({
  id,
  file,
  page,
  zoom,
  focus,
}: {
  id: string;
  file: FileInfo;
  page: number;
  zoom: number;
  focus?: Focus;
}) {
  const [data, setData] = useState<Content>();
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    let image: string | undefined;
    (async () => {
      if (/\.docx$/i.test(file.name)) {
        const response = file.publicUrl
          ? await fetch(file.publicUrl, { signal: controller.signal })
          : await readFile(id, file.digest, 1, true, controller.signal);
        if (!response.ok) throw Error("Could not open the Word document.");
        const word = await response.blob();
        if (!controller.signal.aborted) setData({ word });
        return;
      }
      if (file.publicUrl) {
        const content = await publicPage(
          file.publicUrl,
          page,
          controller.signal,
        );
        if (!controller.signal.aborted) setData(content);
        return;
      }
      const response = await readFile(
        id,
        file.digest,
        page,
        false,
        controller.signal,
      );
      if (response.headers.get("content-type")?.startsWith("image/")) {
        const blob = await response.blob();
        if (controller.signal.aborted) return;
        image = URL.createObjectURL(blob);
        setData({ image });
      } else {
        const content = await response.json();
        if (!controller.signal.aborted) setData(content);
      }
    })().catch((e) => {
      if (!controller.signal.aborted) setData({ error: e.message });
    });
    return () => {
      controller.abort();
      if (image) URL.revokeObjectURL(image);
    };
  }, [id, file.digest, file.name, page, file.publicUrl, retry]);
  if (!data)
    return (
      <div className="note" role="status">
        Opening preview…
      </div>
    );
  if (data.error)
    return (
      <div className="error" role="alert">
        {data.error}{" "}
        <button
          className="save"
          onClick={() => {
            setData(undefined);
            setRetry((n) => n + 1);
          }}
        >
          Retry preview
        </button>
      </div>
    );
  if (data.word)
    return <WordPreview file={data.word} focus={focus} zoom={zoom} />;
  if (data.rows)
    return (
      <Sheet
        focus={focus}
        rows={data.rows}
        label={data.label}
        start={data.start}
      />
    );
  if (data.image)
    return (
      <HighlightedPage
        data={data}
        focus={focus}
        zoom={zoom}
        alt={file.name + " · Page " + page}
      />
    );
  return (
    <HighlightedText
      focus={focus}
      text={
        data.text?.trim() ||
        "No readable text here. Download the original to see its layout."
      }
    />
  );
}

export function AttachmentPreview({
  id,
  file,
  page,
  go,
  focus,
  close,
}: {
  id: string;
  file: FileInfo;
  page: number;
  go: (page: number) => void;
  focus?: Focus;
  close: () => void;
}) {
  const [zoom, setZoom] = useState(100);
  const [error, setError] = useState("");
  const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
  const pages = ["pdf", "pptx", "xlsx", "tif", "tiff"].includes(ext)
    ? file.pages
    : 1;
  const label = ext === "pptx" ? "Slide" : ext === "xlsx" ? "Sheet" : "Page";
  const visual = [
    "docx",
    "pdf",
    "png",
    "jpg",
    "jpeg",
    "tiff",
    "tif",
    "bmp",
    "webp",
  ].includes(ext);
  async function download() {
    setError("");
    try {
      const response = await readFile(id, file.digest, 1, true);
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = file.name;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 30000);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Download failed.");
    }
  }
  return (
    <PreviewWindow
      title={file.title ?? file.name}
      close={close}
      link={
        file.publicUrl ? (
          <a
            href={file.publicUrl + (ext === "pdf" ? "#page=" + page : "")}
            target="_blank"
            rel="noopener noreferrer"
            aria-label="Open original"
          >
            <span>{ext === "csv" ? "Download CSV" : "Open original"}</span>
            <Download size={15} />
          </a>
        ) : (
          <button
            className="icon"
            aria-label="Download original"
            title="Download original"
            onClick={download}
          >
            <Download />
          </button>
        )
      }
    >
      {error && (
        <div className="error" role="alert">
          {error}
        </div>
      )}
      {(pages > 1 || visual) && (
        <div className="page-tools">
          {pages > 1 && (
            <>
              <button
                aria-label="Previous page"
                disabled={page <= 1}
                onClick={() => go(page - 1)}
              >
                <ChevronLeft size={16} />
              </button>
              <span>
                {label} {page} / {pages}
              </span>
              <button
                aria-label="Next page"
                disabled={page >= pages}
                onClick={() => go(page + 1)}
              >
                <ChevronRight size={16} />
              </button>
            </>
          )}
          {visual && (
            <>
              <button
                aria-label="Zoom out"
                disabled={zoom <= 25}
                onClick={() => setZoom(zoom - 25)}
              >
                <ZoomOut size={15} />
              </button>
              <button aria-label="Fit width" onClick={() => setZoom(100)}>
                {zoom}%
              </button>
              <button
                aria-label="Zoom in"
                disabled={zoom >= 300}
                onClick={() => setZoom(zoom + 25)}
              >
                <ZoomIn size={15} />
              </button>
            </>
          )}
        </div>
      )}
      <PageContent
        focus={ext === "csv" || focus?.page === page ? focus : undefined}
        key={page}
        id={id}
        file={file}
        page={page}
        zoom={zoom}
      />
    </PreviewWindow>
  );
}
