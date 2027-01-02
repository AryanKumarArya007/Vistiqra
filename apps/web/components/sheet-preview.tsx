import {
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
} from "react";
import type { Focus } from "@/lib/evidence";

export type Workbook = {
  widths: number[];
  heights: Record<number, number>;
  styles: Record<number, CSSProperties>;
  ids: Record<string, number>;
  merges: [number, number, number, number][];
  pictures: {
    row: number;
    col: number;
    width: number;
    height: number;
    src: string;
  }[];
};
function column(index: number) {
  let label = "";
  for (let n = index + 1; n > 0; n = Math.floor((n - 1) / 26))
    label = String.fromCharCode(65 + ((n - 1) % 26)) + label;
  return label;
}

export function SheetPreview({
  rows,
  book,
  label,
  zoom,
  focus,
}: {
  rows: string[][];
  book: Workbook;
  label?: string;
  zoom: number;
  focus?: Focus;
}) {
  const panel = useRef<HTMLDivElement>(null);
  const [offset, setOffset] = useState(0);
  const size = Math.max(
    25,
    Math.min(400, Math.floor(24000 / book.widths.length)),
  );
  const hits = new Set(focus?.rows);
  const primary = focus?.rows?.[0];
  const spans = useMemo(() => {
    const result = new Map<string, [number, number] | null>();
    for (const [r, c, h, w] of book.merges) {
      for (let i = r; i < r + h; i++)
        for (let j = c; j < c + w; j++) result.set(i + "," + j, null);
      result.set(r + "," + c, [h, w]);
    }
    return result;
  }, [book]);
  useLayoutEffect(() => {
    setOffset(primary === undefined ? 0 : Math.floor(primary / size) * size);
  }, [primary, size, focus]);
  useLayoutEffect(() => {
    const element = panel.current;
    if (!element) return;
    const target = element.querySelector<HTMLElement>("[data-sheet-hit]");
    element.scrollTop = target
      ? target.offsetTop - element.clientHeight / 4
      : 0;
  }, [focus, offset, zoom]);
  return (
    <>
      <div className="page-tools">
        <strong>{label}</strong>
        {rows.length > size && (
          <>
            <button disabled={!offset} onClick={() => setOffset(offset - size)}>
              Previous rows
            </button>
            {offset + 1}–{Math.min(rows.length, offset + size)} / {rows.length}
            <button
              disabled={offset + size >= rows.length}
              onClick={() => setOffset(offset + size)}
            >
              Next rows
            </button>
          </>
        )}
      </div>
      <div className="sheet-preview" ref={panel}>
        <div
          style={{
            zoom: zoom / 100,
            position: "relative",
            width: "max-content",
          }}
        >
          <table style={{ width: 42 + book.widths.reduce((a, b) => a + b, 0) }}>
            <colgroup>
              <col style={{ width: 42 }} />
              {book.widths.map((w, j) => (
                <col
                  key={j}
                  style={{ width: w, visibility: w ? "visible" : "collapse" }}
                />
              ))}
            </colgroup>
            <thead>
              <tr>
                <th />
                {book.widths.map((_, j) => (
                  <th key={j}>{column(j)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.slice(offset, offset + size).map((row, k) => {
                const i = offset + k;
                return (
                  <tr
                    key={i}
                    hidden={book.heights[i] === 0}
                    style={{ height: book.heights[i] ?? 22 }}
                    data-sheet-hit={hits.has(i) || undefined}
                  >
                    <th>{i + 1}</th>
                    {row.map((v, j) => {
                      const key = i + "," + j;
                      let span = spans.get(key);
                      let anchor = i;
                      if (span === null && k === 0) {
                        const region = book.merges.find(
                          ([r, c, h]) => c === j && r < i && r + h > i,
                        );
                        if (region) {
                          anchor = region[0];
                          span = [region[0] + region[2] - i, region[3]];
                        }
                      }
                      if (span === null) return null;
                      const value = anchor === i ? v : rows[anchor][j];
                      return (
                        <td
                          key={j}
                          title={value}
                          colSpan={span?.[1]}
                          rowSpan={span?.[0]}
                          style={book.styles[book.ids[anchor + "," + j]]}
                        >
                          {value}
                        </td>
                      );
                    })}
                  </tr>
                );
              })}
            </tbody>
          </table>
          {book.pictures
            .filter((p) => p.row >= offset && p.row < offset + size)
            .map((p, i) => (
              <img
                key={i}
                alt="Worksheet illustration"
                src={p.src}
                style={{
                  position: "absolute",
                  width: p.width,
                  height: p.height,
                  left:
                    42 + book.widths.slice(0, p.col).reduce((a, b) => a + b, 0),
                  top:
                    22 +
                    rows
                      .slice(offset, p.row)
                      .reduce(
                        (a, _, j) => a + (book.heights[offset + j] ?? 22),
                        0,
                      ),
                }}
              />
            ))}
        </div>
      </div>
    </>
  );
}
