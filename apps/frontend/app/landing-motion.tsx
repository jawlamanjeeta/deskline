"use client";

import { PhoneIncoming } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { createAsciiScene } from "./landing-ascii";
import styles from "./landing.module.css";

export function CallAnimation() {
  const canvas = useRef<HTMLCanvasElement>(null);
  const scene = useRef<ReturnType<typeof createAsciiScene>>(null);
  const pointer = useRef({ x: 0, y: 0 });
  const elapsed = useRef(0);
  const visible = useRef(true);
  const [reduced, setReduced] = useState(false);
  const [rendered, setRendered] = useState(false);

  useEffect(() => {
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const sync = () => setReduced(motion.matches);
    sync();
    motion.addEventListener("change", sync);
    const element = canvas.current;
    const renderer = element && createAsciiScene(element);
    if (!element || !renderer) return () => motion.removeEventListener("change", sync);
    scene.current = renderer;
    const resize = () => {
      renderer.resize();
      renderer.draw(elapsed.current, pointer.current);
    };
    resize();
    setRendered(true);
    const size = new ResizeObserver(resize);
    size.observe(element);
    const intersection = new IntersectionObserver(([entry]) => { visible.current = entry.isIntersecting; });
    intersection.observe(element);
    return () => {
      motion.removeEventListener("change", sync);
      size.disconnect();
      intersection.disconnect();
      scene.current = null;
    };
  }, []);

  useEffect(() => {
    if (reduced) return;
    let frame = 0;
    let previous = 0;
    function run(now: number) {
      frame = requestAnimationFrame(run);
      if (now - previous < 32) return;
      const step = previous ? Math.min(now - previous, 45) / 1000 : 0;
      previous = now;
      if (document.hidden || !visible.current) return;
      elapsed.current += step;
      scene.current?.draw(elapsed.current, pointer.current);
    }
    frame = requestAnimationFrame(run);
    return () => cancelAnimationFrame(frame);
  }, [reduced]);

  return (
    <figure className={styles.simulator} aria-label="Three-dimensional ASCII illustration of a phone, voice waveform, and calendar">
      <div className={styles.scene} onPointerMove={(event) => {
        const bounds = event.currentTarget.getBoundingClientRect();
        pointer.current = { x: (event.clientX - bounds.left) / bounds.width - .5, y: (event.clientY - bounds.top) / bounds.height - .5 };
      }} onPointerLeave={() => { pointer.current = { x: 0, y: 0 }; }}>
        <canvas ref={canvas} aria-hidden="true" className={styles.canvas} data-rendered={rendered} />
        {!rendered && <div className={styles.sceneFallback} aria-hidden="true"><PhoneIncoming /></div>}
      </div>
    </figure>
  );
}
