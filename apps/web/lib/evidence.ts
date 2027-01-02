export type Evidence = {
  file: string;
  page: number;
  quotes?: string[];
  rows?: number[];
  table?: number;
  columns?: string[];
  boxes?: number[][];
};
export type Focus = Evidence & { claim: string };
export type Word = [string, number, number, number, number];

export function focusFor(
  message: { text: string; evidence?: Evidence[] },
  file: string,
  label: string,
): Focus {
  const page = Number(label.match(/\d+/)?.[0]) || 1;
  const matches =
    message.evidence?.filter((e) => e.file === file && e.page === page) ?? [];
  const marker = "[" + file + " | " + label + "]";
  const index = message.text.indexOf(marker);
  const claim =
    index < 0
      ? ""
      : message.text
          .slice(0, index)
          .split(/\[[^\]]+\| Pages? [^\]]+\]/)
          .pop()!
          .slice(-1400);
  return {
    file,
    page,
    claim,
    ...(matches.length === 1 && matches[0].table
      ? { table: matches[0].table }
      : {}),
    quotes: matches.flatMap((m) => m.quotes ?? []),
    rows: matches.flatMap((m) => m.rows ?? []),
    columns: matches.flatMap((m) => m.columns ?? []),
    boxes: matches.flatMap((m) => m.boxes ?? []),
  };
}

function tokens(text: string) {
  return Array.from(text.matchAll(/[\p{L}\p{N}]+/gu), (m) => ({
    value: m[0].normalize("NFKC").toLowerCase(),
    start: m.index,
    end: m.index + m[0].length,
  }));
}

// Return source offsets, never offsets into normalized or reformatted text.
export function ranges(text: string, focus?: Focus): [number, number][] {
  if (!focus) return [];
  const source = tokens(text);
  const positions = new Map<string, number[]>();
  source.forEach(({ value }, i) => {
    if (!positions.has(value)) positions.set(value, []);
    positions.get(value)!.push(i);
  });
  const hits: [number, number][] = [];
  function match(phrase: string, exact: boolean) {
    const target = tokens(phrase);
    let best = 0,
      offset = -1,
      tied = false;
    for (let i = 0; i < target.length; i++) {
      if (exact && i > 0) break;
      const possible = positions.get(target[i].value) ?? [];
      if (possible.length > 500) continue;
      for (const j of possible) {
        let n = 0;
        while (
          i + n < target.length &&
          target[i + n].value === source[j + n]?.value
        )
          n++;
        if (exact && n !== target.length) continue;
        if (n > best) {
          best = n;
          offset = j;
          tied = false;
        } else if (n === best && j !== offset) tied = true;
      }
    }
    if (tied || offset < 0) return;
    const start = source[offset].start,
      end = source[offset + best - 1].end;
    if (exact ? end - start >= 4 : best >= 4 && end - start >= 18)
      hits.push([start, end]);
  }
  for (const quote of focus.quotes ?? []) match(quote, true);
  if (!hits.length) match(focus.claim, false);
  hits.sort((a, b) => a[0] - b[0]);
  const merged: [number, number][] = [];
  for (const hit of hits) {
    const last = merged.at(-1);
    if (last && hit[0] <= last[1]) last[1] = Math.max(last[1], hit[1]);
    else merged.push(hit);
  }
  return merged;
}

export function rectangles(words: Word[], focus?: Focus) {
  if (focus?.boxes?.length) return focus.boxes;
  if (!words.length || !focus) return [];
  const spans = ranges(words.map((w) => w[0]).join(" "), focus);
  let pos = 0;
  const boxes: number[][] = [];
  for (const [text, x, y, w, h] of words) {
    const start = pos;
    pos += text.length + 1;
    if (!spans.some(([a, b]) => a < pos - 1 && b > start)) continue;
    const last = boxes.at(-1);
    if (
      last &&
      Math.abs(last[1] - y) < h * 0.28 &&
      x >= last[0] &&
      x - last[0] - last[2] < h
    ) {
      last[2] = Math.max(last[2], x + w - last[0]);
      last[3] = Math.max(last[3], h);
    } else boxes.push([x, y, w, h]);
  }
  return boxes;
}
