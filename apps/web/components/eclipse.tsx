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
    const hero = sun.closest<HTMLElement>(".hero")!;
    const home = hero.closest<HTMLElement>(".home")!;
    const details = home.querySelector<HTMLElement>(".details")!;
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
    // Measure the fixed anchor independently of the growing disc.
    // Using the track position makes reverse scroll follow exactly the same path.
    let fullScale = 1;
    let diameter = 0;
    let travel = 0;
    let frame = 0;
    let progress = 0;
    let reveal = 0;
    let lastTime = 0;
    let initialized = false;
    const landscape = hero.querySelector<SVGSVGElement>(".landscape svg")!;
    function render() {
      // Keep the outgoing section in place when a flick jumps back to the hero.
      const offset =
        reveal > 0 && travel ? Math.max(0, travel - window.scrollY) : 0;
      details.style.translate = offset ? `0 -${offset}px` : "";
      // Scaling a small composited layer magnifies its cached antialiased edge.
      // Size the circle directly so the browser paints it at display resolution.
      const scale = 1 + progress * (fullScale - 1);
      disc.style.width = diameter * scale + "px";
      disc.style.fontSize = scale + "px";
      // Finish the intro only once; resetting it on reverse scroll flashes the corona.
      if (progress > 0 && !sun.classList.contains("formed"))
        sun.classList.add("formed");
      sun.classList.toggle("expanding", progress > 0);
      details.style.opacity = motion.matches ? "" : String(reveal);
      const hideDetails = !motion.matches && reveal === 0;
      const hideHero = !motion.matches && reveal === 1;
      if (details.inert !== hideDetails) details.inert = hideDetails;
      if (hero.inert !== hideHero) hero.inert = hideHero;
    }
    function target() {
      if (!travel) return 0;
      return Math.min(1, Math.max(0, window.scrollY / (travel - 1)));
    }
    function draw(now: number) {
      frame = 0;
      const goal = target();
      const delta = goal - progress;
      const elapsed = lastTime ? Math.min(34, now - lastTime) : 16;
      lastTime = now;
      // Smooth wheel notches across frames, with the same response at 60 and 120 Hz.
      // Limit only large jumps so a fling still shows the disc crossing the screen.
      const step = Math.min(
        Math.abs(delta) * (1 - Math.exp(-elapsed / 38)),
        elapsed / 115,
      );
      progress =
        Math.abs(delta) * travel < 0.3
          ? goal
          : progress + Math.sign(delta) * step;
      // The fade never blocks the disc when the user reverses direction.
      const show = goal === 1 && progress >= 0.97;
      reveal = show
        ? Math.min(1, reveal + elapsed / 185)
        : Math.max(0, reveal - elapsed / 115);
      const moving = progress !== goal || reveal !== (show ? 1 : 0);
      // Avoid repainting the six morphing SVG ridges while scaling the disc.
      const pause = moving || reveal === 1;
      if (pause !== landscape.animationsPaused()) {
        if (pause) landscape.pauseAnimations();
        else landscape.unpauseAnimations();
        hero.classList.toggle("zooming", pause);
      }
      render();
      if (moving) scroll();
      else lastTime = 0;
    }
    function measure() {
      home.toggleAttribute("data-zoom", !motion.matches);
      const box = sun.getBoundingClientRect();
      const bounds = hero.getBoundingClientRect();
      const x = box.left + box.width / 2 - bounds.left;
      const y = box.top + box.height / 2 - bounds.top;
      diameter = box.width;
      fullScale =
        (2 *
          (Math.hypot(
            Math.max(x, bounds.width - x),
            Math.max(y, Math.min(bounds.height, window.innerHeight) - y),
          ) +
            8)) /
        box.width;
      travel = motion.matches ? 0 : track.getBoundingClientRect().height;
      if (!initialized || motion.matches) {
        progress = target();
        reveal = progress === 1 ? 1 : 0;
      }
      initialized = true;
      render();
      scroll();
    }
    function scroll() {
      if (!frame) frame = requestAnimationFrame(draw);
    }
    const observer = new ResizeObserver(measure);
    observer.observe(track);
    observer.observe(hero);
    observer.observe(sun);
    motion.addEventListener("change", measure);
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
        left: x + "px",
        top: y + "px",
        width: width + "px",
      });
      document.body.append(disk);
      const size = (d: number) => ({
        width: d + "px",
        fontSize: d / diameter + "px",
      });
      await disk
        .animate(
          [
            size(width),
            { ...size(width * 1.13), offset: 0.26 },
            size(2 * radius + width * 0.1),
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
      if (dest !== "/chat" && dest !== "/chat?login=1" && dest !== "/demo")
        return;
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
      motion.removeEventListener("change", measure);
      home.removeAttribute("data-zoom");
      details.style.translate = "";
      details.style.opacity = "";
      landscape.unpauseAnimations();
      hero.classList.remove("zooming");
      details.inert = false;
      hero.inert = false;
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
