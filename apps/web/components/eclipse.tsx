"use client";
import { useRef, useEffect } from "react";
import { useRouter } from "next/navigation";

// Paint fine filaments and broad rays once. CSS moves the two layers independently.
function paint(canvas: HTMLCanvasElement, seed: number) {
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const r = canvas.width / 2;
  const rays = ctx.createConicGradient(0, r, r);
  const bands = [9, 23, 64, 150, 450].map((n) =>
    Array.from(
      { length: n },
      () => (seed = (seed * 16807) % 2147483647) / 2147483647,
    ),
  );
  for (let i = 0; i <= 1440; i++) {
    const a = i / 1440;
    let power = 0;
    bands.forEach((samples, j) => {
      const x = a * samples.length,
        n = Math.floor(x),
        f = x - n;
      power +=
        (samples[n % samples.length] * (1 - f) +
          samples[(n + 1) % samples.length] * f) /
        (j + 1);
    });
    const alpha = Math.min(1, 0.04 + Math.pow(power / 1.83, 3) * 0.82);
    rays.addColorStop(a, `rgba(255,164,91,${alpha})`);
  }
  ctx.clearRect(0, 0, r * 2, r * 2);
  ctx.fillStyle = rays;
  ctx.fillRect(0, 0, r * 2, r * 2);
}

export function Eclipse() {
  const ref = useRef<HTMLDivElement>(null);
  const router = useRouter();
  useEffect(() => {
    const sun = ref.current!;
    const hero = sun.closest(".hero")!;
    const home = hero.closest(".home")!;
    const track = sun.closest(".eclipse-track")!;
    const disc = sun.querySelector<HTMLElement>(".lunar-disc")!;
    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    const waves = hero.querySelectorAll<SVGAnimateElement>("animate");
    const animate = () =>
      waves.forEach((w) =>
        motion.matches ? w.endElement() : w.beginElement(),
      );
    animate();
    motion.addEventListener("change", animate);
    sun.querySelectorAll("canvas").forEach((c, i) => paint(c, 145 + i * 390));
    let cover: HTMLDivElement | null = null;
    // Measure the unscaled anchor; the disc is the only element that grows.
    // Using the track position makes reverse scroll follow exactly the same path.
    let fullScale = 1;
    let travel = 0;
    let frame = 0;
    function draw() {
      frame = 0;
      const progress =
        travel > 0
          ? Math.min(
              1,
              Math.max(0, -track.getBoundingClientRect().top / travel),
            )
          : 0;
      const eased = progress * progress * (2 - progress);
      disc.style.transform = `scale(${1 + eased * (fullScale - 1)})`;
      // Finish the intro only once; resetting it on reverse scroll flashes the corona.
      if (progress > 0) sun.classList.add("formed");
      sun.classList.toggle("expanding", progress > 0);
    }
    function measure() {
      const box = sun.getBoundingClientRect();
      const bounds = hero.getBoundingClientRect();
      const x = box.left + box.width / 2 - bounds.left;
      const y = box.top + box.height / 2 - bounds.top;
      fullScale =
        (2 *
          (Math.hypot(
            Math.max(x, bounds.width - x),
            Math.max(y, bounds.height - y),
          ) +
            8)) /
        box.width;
      travel = motion.matches ? 0 : track.clientHeight - hero.clientHeight;
      draw();
    }
    function scroll() {
      if (!frame) frame = requestAnimationFrame(draw);
    }
    const observer = new ResizeObserver(measure);
    observer.observe(track);
    observer.observe(sun);
    measure();
    function clear() {
      cover?.remove();
      cover = null;
    }
    async function transition(dest: string) {
      if (cover) return;
      const { left, top, width } = disc.getBoundingClientRect();
      const x = left + width / 2,
        y = top + width / 2;
      const radius = Math.hypot(
        Math.max(x, innerWidth - x),
        Math.max(y, innerHeight - y),
      );
      const disk = document.createElement("div");
      cover = disk;
      disk.className = "eclipse-cover";
      Object.assign(disk.style, {
        left: left + "px",
        top: top + "px",
        width: width + "px",
      });
      document.body.append(disk);
      const scale = (2 * radius) / width + 0.1;
      await disk
        .animate(
          [
            { transform: "scale(1)" },
            { transform: "scale(1.13)", offset: 0.26 },
            { transform: `scale(${scale})` },
          ],
          {
            duration: 930,
            easing: "cubic-bezier(.6,0,.28,1)",
            fill: "forwards",
          },
        )
        .finished.catch(() => {});
      if (cover !== disk) return;
      router.push(dest);
    }
    function click(event: Event) {
      if (
        !(event instanceof MouseEvent) ||
        event.defaultPrevented ||
        event.button !== 0 ||
        event.metaKey ||
        event.ctrlKey ||
        event.shiftKey ||
        event.altKey ||
        motion.matches
      )
        return;
      const link =
        event.target instanceof Element ? event.target.closest("a") : null;
      const dest = link?.getAttribute("href");
      if (dest !== "/chat" && dest !== "/chat?login=1") return;
      event.preventDefault();
      void transition(dest);
    }
    home.addEventListener("click", click);
    window.addEventListener("scroll", scroll, { passive: true });
    return () => {
      clear();
      observer.disconnect();
      cancelAnimationFrame(frame);
      home.removeEventListener("click", click);
      window.removeEventListener("scroll", scroll);
      motion.removeEventListener("change", animate);
    };
  }, [router]);
  return (
    <div aria-hidden="true" className="eclipse" ref={ref}>
      <div className="corona">
        <canvas width="900" height="900" />
        <canvas width="900" height="900" />
      </div>
      <div className="lunar-disc" />
      <svg viewBox="0 0 200 200">
        <circle cx="100" cy="100" r="99.5" pathLength="1" />
      </svg>
    </div>
  );
}
