import { useId } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { FileText } from "lucide-react";
import { formatAnswer } from "@/lib/answer";

export function Answer({
  text,
  openSource,
  sourceName = (file) => file,
}: {
  text: string;
  sourceName?: (file: string) => string;
  openSource?: (file: string, page: string) => void;
}) {
  const id = useId();
  const { markdown, sources } = formatAnswer(text);
  return (
    <>
      <strong>Vistiqra</strong>
      <div className="answer-body">
        <Markdown
          remarkPlugins={[remarkGfm]}
          components={{
            img: () => null,
            table: ({ children }) => (
              <div
                className="answer-table"
                tabIndex={0}
                role="region"
                aria-label="Answer table"
              >
                <table>{children}</table>
              </div>
            ),
            a: ({ href, children }) => {
              const n = Number(href?.match(/^#vistiqra-ref-(\d+)$/)?.[1]);
              const source = sources[n - 1];
              if (source) {
                const label = [sourceName(source.file), source.page]
                  .filter(Boolean)
                  .join(" · ");
                return (
                  <sup>
                    <a
                      className="answer-ref"
                      href={`#${id}-${n}`}
                      onClick={
                        openSource && source.file
                          ? (event) => {
                              event.preventDefault();
                              openSource(source.file, source.page);
                            }
                          : undefined
                      }
                      title={label}
                      aria-label={`Source ${n}, ${label}`}
                    >
                      {n}
                    </a>
                  </sup>
                );
              }
              return (
                <a target="_blank" rel="noopener noreferrer" href={href}>
                  {children}
                </a>
              );
            },
          }}
        >
          {markdown}
        </Markdown>
      </div>
      {sources.length > 0 && (
        <section aria-label="Sources" className="answer-sources">
          <span>{sources.length === 1 ? "Source:" : "Sources:"}</span>
          <div>
            {sources.map(({ file, page }, i) => (
              <div key={i} id={`${id}-${i + 1}`} className="answer-source">
                {sources.length > 1 ? (
                  <b>{i + 1}</b>
                ) : (
                  <FileText size={15} aria-hidden />
                )}
                {openSource && file ? (
                  <button
                    className="source-link"
                    onClick={() => openSource(file, page)}
                  >
                    {sourceName(file)}
                    {(/\.(pdf|pptx|xlsx|tiff?)$/i.test(file) ||
                      sourceName(file) === file) && (
                      <>
                        {" "}
                        · <em>{page}</em>
                      </>
                    )}
                  </button>
                ) : (
                  <span>
                    {file}
                    {file && " · "}
                    <em>{page}</em>
                  </span>
                )}
              </div>
            ))}
          </div>
        </section>
      )}
    </>
  );
}
