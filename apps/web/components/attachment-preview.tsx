import { useEffect, useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  Download,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import type { Chat } from "@/lib/client";
import { PreviewWindow } from "./preview-handles";

type FileInfo = Chat["files"][number];
type Content = {
  image?: string;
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

function Sheet({
  rows,
  label,
  start = 0,
}: {
  rows: string[][];
  label?: string;
  start?: number;
}) {
  const [offset, setOffset] = useState(start);
  const [filter, setFilter] = useState("");
  const [limit, setLimit] = useState(100);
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
      <div className="csv-wrap">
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
                  <td key={j}>{v}</td>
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
}: {
  id: string;
  file: FileInfo;
  page: number;
  zoom: number;
}) {
  const [data, setData] = useState<Content>();
  useEffect(() => {
    const controller = new AbortController();
    let image: string | undefined;
    (async () => {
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
  }, [id, file.digest, page]);
  if (!data)
    return (
      <div className="note" role="status">
        Opening preview…
      </div>
    );
  if (data.error)
    return (
      <div className="error" role="alert">
        {data.error}
      </div>
    );
  if (data.rows)
    return <Sheet rows={data.rows} label={data.label} start={data.start} />;
  if (data.image)
    return (
      <div className="page-image">
        <img
          alt={file.name + " · Page " + page}
          src={data.image}
          style={{ width: zoom + "%" }}
        />
      </div>
    );
  return (
    <pre className="page-text">
      {data.text?.trim() ||
        "No readable text here. Download the original to see its layout."}
    </pre>
  );
}

export function AttachmentPreview({
  id,
  file,
  page,
  go,
  close,
}: {
  id: string;
  file: FileInfo;
  page: number;
  go: (page: number) => void;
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
      title={file.name}
      close={close}
      link={
        <button
          className="icon"
          aria-label="Download original"
          title="Download original"
          onClick={download}
        >
          <Download />
        </button>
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
      <PageContent key={page} id={id} file={file} page={page} zoom={zoom} />
    </PreviewWindow>
  );
}
