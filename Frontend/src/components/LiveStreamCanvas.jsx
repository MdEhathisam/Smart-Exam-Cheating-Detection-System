import { useRef, useEffect } from 'react';
import { readFrame } from '../services/liveSocket';

/**
 * LiveStreamCanvas — ZERO-DELAY live stream renderer
 *
 * Uses a direct DOM <img> ref updated inside a RAF loop.
 * No pendingBitmapRef that can get stuck. No atob/Uint8Array blocking main thread.
 * No canvas. Just: new frame arrives → img.src = dataURL → browser decodes in background.
 *
 * The previous createImageBitmap approach had a fatal bug:
 *   pendingBitmapRef.current = true  ← set here
 *   createImageBitmap(new Blob([Uint8Array.from(atob(...))]))  ← if atob() throws,
 *   .then(...)  ← pendingBitmapRef is NEVER reset to false → display frozen forever
 */
export default function LiveStreamCanvas({ streamKey }) {
  const imgRef = useRef(null);
  const lastSeqRef = useRef(-1);
  const rafIdRef = useRef(null);
  const fpsCountRef = useRef(0);
  const fpsDisplayRef = useRef(null);

  useEffect(() => {
    const img = imgRef.current;
    if (!img) return;

    const renderLoop = () => {
      const data = readFrame(streamKey);

      // Integer comparison — never throws, never blocks
      if (data && data.frameSeq !== lastSeqRef.current) {
        lastSeqRef.current = data.frameSeq;
        fpsCountRef.current++;
        img.src = data.frame; // Browser decodes JPEG in background, shows when ready
      }

      rafIdRef.current = requestAnimationFrame(renderLoop);
    };

    rafIdRef.current = requestAnimationFrame(renderLoop);

    const fpsInterval = setInterval(() => {
      if (fpsDisplayRef.current) {
        fpsDisplayRef.current.textContent = `${fpsCountRef.current} FPS`;
      }
      fpsCountRef.current = 0;
    }, 1000);

    return () => {
      cancelAnimationFrame(rafIdRef.current);
      clearInterval(fpsInterval);
    };
  }, [streamKey]);

  return (
    <div style={{ position: 'relative' }}>
      <img
        ref={imgRef}
        alt="live stream"
        style={{
          width: '100%',
          height: 'auto',
          borderRadius: '8px',
          border: '2px solid #27ae60',
          minHeight: '240px',
          maxHeight: '480px',
          objectFit: 'contain',
          backgroundColor: '#1a1a1a',
          display: 'block',
          willChange: 'transform',
          transform: 'translateZ(0) scaleX(-1)',
        }}
      />
      {/* Live FPS overlay */}
      <div style={{
        position: 'absolute',
        top: '8px',
        right: '8px',
        background: 'rgba(0,0,0,0.75)',
        color: '#2ecc71',
        padding: '3px 8px',
        borderRadius: '4px',
        fontSize: '0.7rem',
        fontWeight: 'bold',
        display: 'flex',
        alignItems: 'center',
        gap: '5px',
        border: '1px solid rgba(46,204,113,0.3)',
        pointerEvents: 'none',
      }}>
        <span style={{
          width: '7px', height: '7px', borderRadius: '50%',
          backgroundColor: '#2ecc71', boxShadow: '0 0 6px #2ecc71',
          animation: 'pulse 0.8s ease-in-out infinite',
        }} />
        <span ref={fpsDisplayRef}>-- FPS</span>
      </div>
    </div>
  );
}
