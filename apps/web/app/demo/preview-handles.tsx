import { useRef } from "react";

export function PreviewHandles() {
  const drag = useRef<{
    x: number;
    y: number;
    width: number;
    height: number;
  } | null>(null);
  return (
    <>
      {(["left", "right", "top", "bottom"] as const).map((edge) => {
        const horizontal = edge === "left" || edge === "right";
        const direction = edge === "left" || edge === "top" ? -1 : 1;
        function resize(panel: HTMLElement, size: number) {
          if (horizontal) {
            panel.style.width =
              Math.max(240, Math.min(panel.parentElement!.clientWidth, size)) +
              "px";
          } else {
            panel.style.flex =
              "0 1 " +
              Math.max(155, Math.min(panel.parentElement!.clientHeight, size)) +
              "px";
            panel.style.marginBlockEnd = edge === "bottom" ? "auto" : "";
          }
        }
        return (
          <button
            key={edge}
            className={"resize-edge " + edge}
            aria-label={"Resize preview from " + edge}
            title="Drag to resize · Double-click to reset"
            onPointerDown={(e) => {
              if (!e.isPrimary || e.button !== 0) return;
              const { width, height } =
                e.currentTarget.parentElement!.getBoundingClientRect();
              drag.current = { width, height, x: e.clientX, y: e.clientY };
              e.currentTarget.setPointerCapture(e.pointerId);
            }}
            onPointerMove={(e) => {
              const start = drag.current;
              if (!start || !e.currentTarget.hasPointerCapture(e.pointerId))
                return;
              resize(
                e.currentTarget.parentElement!,
                horizontal
                  ? start.width + 2 * direction * (e.clientX - start.x)
                  : start.height + direction * (e.clientY - start.y),
              );
            }}
            onLostPointerCapture={() => {
              drag.current = null;
            }}
            onDoubleClick={(e) => {
              const panel = e.currentTarget.parentElement!;
              panel.style.width = "";
              panel.style.flex = "";
              panel.style.marginBlockEnd = "";
            }}
            onKeyDown={(e) => {
              const [less, more] = horizontal
                ? ["ArrowLeft", "ArrowRight"]
                : ["ArrowUp", "ArrowDown"];
              if (e.key !== less && e.key !== more) return;
              e.preventDefault();
              const panel = e.currentTarget.parentElement!;
              resize(
                panel,
                (horizontal ? panel.offsetWidth : panel.offsetHeight) +
                  (e.key === less ? -20 : 20) * direction,
              );
            }}
          />
        );
      })}
    </>
  );
}
