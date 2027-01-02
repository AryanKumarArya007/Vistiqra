import { useEffect, useLayoutEffect, useState } from "react";
import { ranges, type Focus } from "@/lib/evidence";

// Keep Word styles separate from chat and block active or remote content.
const shell = `<!doctype html><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:; base-uri 'none'; form-action 'none'">
<style>
html { overscroll-behavior: contain; }
body { margin: 0; }
.docx-wrapper { background: transparent !important; padding: 0 !important; width: max-content; margin: auto; }
.docx-wrapper > section.docx { margin-bottom: 12px !important; box-shadow: none !important; }
tr[data-row-hit] > td { box-shadow: inset 0 0 0 2px #ca8115; background-color:#ffedbc!important; }
mark { background: #ffe383; color: #241907; }
</style><body></body>`;

// Match across formatting runs, preserving the original paragraphs and cells.
function highlight(root: HTMLElement, focus?: Focus) {
  const doc = root.ownerDocument;
  for (const mark of root.querySelectorAll("mark[data-hit]"))
    mark.replaceWith(...mark.childNodes);
  for (const row of root.querySelectorAll("[data-row-hit]"))
    row.removeAttribute("data-row-hit");
  if (!focus) return;
  if (focus.table && focus.rows?.length) {
    const table =
      root.querySelectorAll<HTMLTableElement>("article table")[focus.table - 1];
    if (table) {
      for (const index of focus.rows)
        table.rows[index]?.setAttribute("data-row-hit", "");
      const first = table.querySelector<HTMLElement>("[data-row-hit]");
      if (first) return first;
    }
  }
  root.normalize();
  const walker = doc.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const nodes: [Text, number][] = [];
  let text = "";
  let last: Element | null = null;
  for (
    let node = walker.nextNode() as Text | null;
    node;
    node = walker.nextNode() as Text | null
  ) {
    if (node.parentElement?.closest("style")) continue;
    const paragraph = node.parentElement?.closest("p,td") ?? null;
    if (paragraph !== last) text += "\n";
    last = paragraph;
    nodes.push([node, text.length]);
    text += node.data;
  }
  const hits = ranges(text, focus);
  let index = 0;
  for (const [node, offset] of nodes) {
    const end = offset + node.length;
    while (index < hits.length && hits[index][1] <= offset) index++;
    const pieces: Node[] = [];
    let previous = 0;
    for (let j = index; j < hits.length && hits[j][0] < end; j++) {
      const start = Math.max(0, hits[j][0] - offset);
      const stop = Math.min(node.length, hits[j][1] - offset);
      if (stop <= start) continue;
      const mark = doc.createElement("mark");
      mark.dataset.hit = "";
      mark.textContent = node.data.slice(start, stop);
      pieces.push(doc.createTextNode(node.data.slice(previous, start)), mark);
      previous = stop;
    }
    if (pieces.length)
      node.replaceWith(
        ...pieces,
        doc.createTextNode(node.data.slice(previous)),
      );
  }
  return root.querySelector<HTMLElement>("mark[data-hit]");
}

export function WordPreview({
  file,
  focus,
  zoom,
}: {
  file: Blob;
  focus?: Focus;
  zoom: number;
}) {
  const [doc, setDoc] = useState<Document>();
  const [root, setRoot] = useState<HTMLElement>();
  const [error, setError] = useState(false);
  const [miss, setMiss] = useState(false);

  useEffect(() => {
    if (!doc) return;
    let active = true;
    const container = doc.createElement("div");
    setRoot(undefined);
    setError(false);
    (async () => {
      const { renderAsync } = await import("docx-preview");
      if (!active) return;
      await renderAsync(file, container, undefined, {
        renderAltChunks: false,
        useBase64URL: true,
        ignoreLastRenderedPageBreak: false,
      });
      if (!active) return;
      for (const link of container.querySelectorAll("a"))
        link.removeAttribute("href");
      doc.body.replaceChildren(container);
      setRoot(container);
    })().catch(() => {
      if (active) setError(true);
    });
    return () => {
      active = false;
      container.remove();
    };
  }, [doc, file]);

  useLayoutEffect(() => {
    if (!root) return;
    const width = root.querySelector<HTMLElement>(".docx-wrapper")?.offsetWidth;
    const viewport = root.ownerDocument.documentElement;
    if (!width) return;
    const resize = () => {
      root.style.zoom = String(((viewport.clientWidth / width) * zoom) / 100);
    };
    resize();
    const observer = new ResizeObserver(resize);
    observer.observe(viewport);
    return () => observer.disconnect();
  }, [root, zoom]);

  useLayoutEffect(() => {
    if (!root) return;
    const mark = highlight(root, focus);
    setMiss(Boolean(focus && !mark));
    if (!mark) return;
    const view = root.ownerDocument.defaultView!;
    const reveal = () => {
      const box = mark.getBoundingClientRect();
      view.scrollBy(
        box.left - view.innerWidth / 4,
        box.top - view.innerHeight / 4,
      );
    };
    reveal();
    const observer = new ResizeObserver(reveal);
    observer.observe(root);
    return () => observer.disconnect();
  }, [root, focus]);

  if (error)
    return (
      <div role="alert" className="error">
        Unable to render this Word file. Download the original to open it in
        Word.
      </div>
    );
  return (
    <>
      {!root && (
        <div role="status" className="note">
          Opening Word document…
        </div>
      )}
      {miss && (
        <div className="source-note">No exact passage could be located.</div>
      )}
      <iframe
        title="Word document"
        sandbox="allow-same-origin"
        srcDoc={shell}
        style={{ border: 0, visibility: root ? "visible" : "hidden" }}
        onLoad={(e) => setDoc(e.currentTarget.contentDocument ?? undefined)}
      />
    </>
  );
}
