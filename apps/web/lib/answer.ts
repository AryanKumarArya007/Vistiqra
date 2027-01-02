export type Source = { file: string; page: string };

// Extract resolved citations before Markdown interprets their pipes as table cells.
// Leave code examples and link labels untouched.
const citation =
  /(```[\s\S]*?```|~~~[\s\S]*?~~~|`[^`\n]+`)|\[(?:((?:[^\[\]\n]|\[[^\[\]\n]*\])+?)\s*\\?\|\s*)?(Pages? \d+(?:[-–]\d+)?|Page unavailable)\](?!\()/g;

export function formatAnswer(text: string) {
  const sources: Source[] = [];
  const indexes = new Map<string, number>();
  const markdown = text.replace(citation, (match, code, name, page) => {
    if (code || (!name && page !== "Page unavailable")) return match;
    const file = name?.trim() || "";
    const key = file + "|" + page;
    if (!indexes.has(key)) indexes.set(key, sources.push({ file, page }));
    return `[${indexes.get(key)}](#vistiqra-ref-${indexes.get(key)})`;
  });
  if (!sources.length) return { markdown, sources };
  // Older answers sometimes appended their own bibliography.
  const body = markdown.replace(
    /(?:^|\n)[ \t]*\**Sources?:\**(?:\s*\[\d+\]\(#vistiqra-ref-\d+\)[,;.]?)+\s*$/i,
    "",
  );
  return {
    sources,
    markdown:
      sources.length === 1
        ? body
            .replace(/[ \t]*\[1\]\(#vistiqra-ref-1\)(?:[ \t]+(?=[.,!?]))?/g, "")
            .trim()
        : body,
  };
}
