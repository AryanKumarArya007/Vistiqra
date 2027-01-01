import {
  useEffect,
  useRef,
  useState,
  type ReactNode,
  type KeyboardEvent,
  type PointerEvent,
} from "react";
import "./preview.css";
import { GripVertical, Maximize2, Minimize2, RotateCcw, X } from "lucide-react";
import { adjustBox, edges, type Box, type Handle } from "./preview-geometry";

function adjust(box: Box, handle: Handle, dx: number, dy: number) {
  return adjustBox(box, handle, dx, dy, window.innerWidth, window.innerHeight);
}

export function PreviewWindow({
  title,
  link,
  close,
  children,
}: {
  title: string;
  link: ReactNode;
  close: () => void;
  children: ReactNode;
}) {
  const panel = useRef<HTMLElement>(null);
  const drag = useRef<{ x: number; y: number; start: Box; id: number } | null>(
    null,
  );
  const [box, setBox] = useState<Box | null>(null);
  const [maximized, maximize] = useState(false);

  useEffect(() => {
    const fit = () => setBox((b) => b && adjust(b, "move", 0, 0));
    window.addEventListener("resize", fit);
    return () => window.removeEventListener("resize", fit);
  }, []);

  function reset() {
    maximize(false);
    setBox(null);
  }

  function controls(handle: Handle) {
    return {
      onPointerDown(e: PointerEvent<HTMLButtonElement>) {
        if (maximized || !e.isPrimary || e.button !== 0) return;
        drag.current = {
          x: e.clientX,
          y: e.clientY,
          id: e.pointerId,
          start: panel.current!.getBoundingClientRect(),
        };
        e.currentTarget.setPointerCapture(e.pointerId);
      },
      onPointerMove(e: PointerEvent<HTMLButtonElement>) {
        const d = drag.current;
        if (
          !d ||
          d.id !== e.pointerId ||
          !e.currentTarget.hasPointerCapture(d.id)
        )
          return;
        setBox(adjust(d.start, handle, e.clientX - d.x, e.clientY - d.y));
      },
      onLostPointerCapture() {
        drag.current = null;
      },
      onKeyDown(e: KeyboardEvent<HTMLButtonElement>) {
        if (maximized || !e.key.startsWith("Arrow")) return;
        const step = e.shiftKey ? 40 : 10;
        const dx =
          e.key === "ArrowRight" ? step : e.key === "ArrowLeft" ? -step : 0;
        const dy =
          e.key === "ArrowDown" ? step : e.key === "ArrowUp" ? -step : 0;
        e.preventDefault();
        setBox(adjust(panel.current!.getBoundingClientRect(), handle, dx, dy));
      },
    };
  }

  const toggle = () => maximize((v) => !v);
  const expandLabel = maximized ? "Restore preview" : "Maximize preview";
  return (
    <section
      ref={panel}
      className={
        "preview" + (maximized ? " maximized" : box ? " floating" : "")
      }
      style={maximized ? undefined : (box ?? undefined)}
      aria-label={title}
    >
      {!maximized &&
        edges.map((edge) => (
          <button
            key={edge}
            className={"resize-edge " + edge}
            aria-label={"Resize preview from " + edge}
            title="Drag to resize · Double-click to reset"
            onDoubleClick={reset}
            {...controls(edge)}
          />
        ))}
      <div className="row">
        <button
          className="move-preview"
          aria-label={"Move preview " + title}
          title="Drag to move · Double-click to maximize or restore"
          onDoubleClick={toggle}
          onClick={(e) => {
            if (e.detail === 0) toggle();
          }}
          {...controls("move")}
        >
          <GripVertical size={16} />
          <strong>{title}</strong>
        </button>
        {link}
        {(box || maximized) && (
          <button
            className="icon"
            title="Reset preview position"
            aria-label="Reset preview position"
            onClick={reset}
          >
            <RotateCcw />
          </button>
        )}
        <button
          className="icon"
          title={expandLabel}
          aria-label={expandLabel}
          onClick={toggle}
        >
          {maximized ? <Minimize2 /> : <Maximize2 />}
        </button>
        <button className="icon" aria-label="Close preview" onClick={close}>
          <X />
        </button>
      </div>
      {children}
    </section>
  );
}
