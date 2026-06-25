import { useEffect, useState } from "react";

export default function AudioCheck({ onAlert, onStatus }) {
  const [audioState, setAudioState] = useState("initializing");

  useEffect(() => {
    let stream = null;
    let audioContext = null;
    let analyser = null;
    let timerId = null;
    let lastSentAt = 0;

    const monitorAudio = async () => {
      if (!navigator.mediaDevices?.getUserMedia) {
        setAudioState("unsupported");
        onStatus?.("Microphone API unavailable.");
        return;
      }

      try {
        stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        audioContext = new window.AudioContext();
        const source = audioContext.createMediaStreamSource(stream);
        analyser = audioContext.createAnalyser();
        analyser.fftSize = 512;
        source.connect(analyser);
        const samples = new Uint8Array(analyser.frequencyBinCount);
        setAudioState("active");
        onStatus?.("Microphone monitoring active.");

        const scan = () => {
          analyser.getByteFrequencyData(samples);
          const average = samples.reduce((sum, value) => sum + value, 0) / Math.max(samples.length, 1);
          const normalized = Number((average / 18).toFixed(2));

          if (normalized > 7 && Date.now() - lastSentAt > 12000) {
            lastSentAt = Date.now();
            onAlert?.(normalized);
          }

          timerId = window.setTimeout(scan, 2000);
        };

        scan();
      } catch {
        setAudioState("blocked");
        onStatus?.("Microphone permission denied.");
      }
    };

    monitorAudio();

    return () => {
      if (timerId) {
        window.clearTimeout(timerId);
      }
      if (audioContext) {
        audioContext.close();
      }
      if (stream) {
        stream.getTracks().forEach((track) => track.stop());
      }
    };
  }, [onAlert, onStatus]);

  return (
    <div className="monitor-chip">
      Microphone: <strong>{audioState}</strong>
    </div>
  );
}
