export type Box = { left: number; top: number; width: number; height: number };
export const edges = [
  "left",
  "right",
  "top",
  "bottom",
  "top-left",
  "top-right",
  "bottom-left",
  "bottom-right",
] as const;
export type Handle = (typeof edges)[number] | "move";

const clamp = (value: number, min: number, max: number) =>
  Math.min(max, Math.max(min, value));

export function adjustBox(
  box: Box,
  handle: Handle,
  dx: number,
  dy: number,
  vw: number,
  vh: number,
): Box {
  const minWidth = Math.min(260, vw);
  const minHeight = Math.min(160, vh);
  const width = clamp(box.width, minWidth, vw);
  const height = clamp(box.height, minHeight, vh);
  let left = clamp(box.left, 0, vw - width);
  let top = clamp(box.top, 0, vh - height);
  if (handle === "move") {
    return {
      left: clamp(left + dx, 0, vw - width),
      top: clamp(top + dy, 0, vh - height),
      width,
      height,
    };
  }
  let right = left + width;
  let bottom = top + height;
  if (handle.includes("left")) left = clamp(left + dx, 0, right - minWidth);
  if (handle.includes("right")) right = clamp(right + dx, left + minWidth, vw);
  if (handle.includes("top")) top = clamp(top + dy, 0, bottom - minHeight);
  if (handle.includes("bottom"))
    bottom = clamp(bottom + dy, top + minHeight, vh);
  return { left, top, width: right - left, height: bottom - top };
}
