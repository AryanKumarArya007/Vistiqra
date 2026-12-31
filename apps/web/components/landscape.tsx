// A fixed seed keeps the silhouette identical on the server and in the browser.
function ridge(points: number[], seed: number) {
  let state = seed;
  function noise() {
    state = (state * 16807) % 2147483647;
    return state / 2147483647 - 0.5;
  }
  function segment(x: number, y: number, w: number, end: number): string {
    if (w <= 3) return "L" + (x + w).toFixed(1) + " " + end.toFixed(1);
    const middle = (y + end) / 2 + noise() * w * 0.38;
    return (
      segment(x, y, w / 2, middle) + segment(x + w / 2, middle, w / 2, end)
    );
  }
  const width = 1600 / (points.length - 1);
  return (
    "M0 " +
    points[0] +
    points
      .slice(1)
      .map((end, i) => segment(i * width, points[i], width, end))
      .join("") +
    "V1000H0Z"
  );
}
const layers = [
  [
    568, 504, 454, 495, 430, 476, 515, 411, 492, 452, 521, 465, 504, 458, 499,
    435, 480,
  ],
  [
    614, 526, 560, 536, 507, 560, 486, 542, 513, 521, 560, 501, 536, 496, 567,
    488, 457,
  ],
  [
    584, 509, 571, 628, 594, 563, 606, 534, 495, 535, 504, 612, 579, 560, 607,
    610, 539,
  ],
  [
    766, 660, 590, 558, 623, 655, 633, 698, 637, 651, 553, 637, 690, 697, 658,
    708, 721,
  ],
  [
    855, 745, 687, 773, 792, 691, 642, 658, 720, 815, 752, 725, 800, 727, 811,
    864, 839,
  ],
  [
    1020, 931, 812, 850, 950, 790, 702, 731, 810, 756, 830, 860, 921, 954, 863,
    929, 958,
  ],
];
export function Landscape({ moving = false }: { moving?: boolean }) {
  return (
    <div className="landscape" aria-hidden="true">
      <svg viewBox="0 0 1600 1000" preserveAspectRatio="none">
        <defs>
          {[
            "#292421",
            "#302923",
            "#47392b",
            "#504031",
            "#392b20",
            "#281f18",
          ].map((color, i) => (
            <linearGradient key={i} id={"hill" + i} x2=".16" y2=".72">
              <stop stopColor={color} />
              <stop offset="1" stopColor="#0b0908" />
            </linearGradient>
          ))}
          <filter id="grain">
            <feTurbulence
              baseFrequency=".82"
              numOctaves="3"
              stitchTiles="stitch"
            />
          </filter>
        </defs>
        {layers.map((p, i) => (
          <path
            key={i}
            d={ridge(p, 123 + i * 425)}
            fill={"url(#hill" + i + ")"}
          >
            {moving && (
              <animate
                attributeName="d"
                dur={`${18 + i * 2}s`}
                begin="indefinite"
                repeatCount="indefinite"
                values={[0, 1, 2, 3, 4]
                  .map((phase) =>
                    ridge(
                      p.map(
                        (y, x) =>
                          y +
                          8 * Math.sin(x * 0.82 + (phase * Math.PI) / 2 + i),
                      ),
                      123 + i * 425,
                    ),
                  )
                  .join(";")}
              />
            )}
          </path>
        ))}
        <rect width="100%" height="100%" filter="url(#grain)" opacity=".042" />
      </svg>
    </div>
  );
}
export function Brand() {
  return (
    <a href="/" className="brand">
      <svg width="31" height="31" viewBox="0 0 40 40" fill="currentColor">
        <path d="M1 6h8l12 24-4 7zm13 0h8l4 9-4 8zm17 0h8L27 32l-4-8z" />
      </svg>
      Vistiqra
    </a>
  );
}
