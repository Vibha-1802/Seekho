import { useEffect, useRef } from 'react';

const BARS = 32;

export default function Waveform({ analyser }) {
  const canvas = useRef(null);

  useEffect(() => {
    if (!analyser) return undefined;
    const node = canvas.current; // kept: a frame can run after removal
    const context = node.getContext('2d');
    const data = new Uint8Array(analyser.fftSize);
    const levels = new Array(BARS).fill(0);
    let frame;
    let last = 0;
    const draw = (now) => {
      frame = requestAnimationFrame(draw);
      if (now - last < 66) return; // 15 frames a second is enough on a small phone
      last = now;
      analyser.getByteTimeDomainData(data);
      levels.shift();
      levels.push(Math.min(1, data.reduce((max, v) => Math.max(max, Math.abs(v - 128)), 0) / 64));
      const { width, height } = node;
      context.clearRect(0, 0, width, height);
      context.fillStyle = '#5b45b0';
      levels.forEach((level, i) => {
        const bar = Math.max(4, level * height);
        context.fillRect(i * (width / BARS) + 2, (height - bar) / 2, width / BARS - 4, bar);
      });
    };
    frame = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(frame);
  }, [analyser]);

  return <canvas ref={canvas} className="waveform" width="320" height="64" aria-hidden="true" />;
}
