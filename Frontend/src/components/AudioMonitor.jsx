import { useEffect, useRef, useState } from "react";

/**
 * Enhanced Audio Monitor with Voice Detection
 * Distinguishes voice/speech from background noise using frequency analysis
 */
function AudioMonitor({ onAlert, examId }) {
  const [audioLevel, setAudioLevel] = useState(0);
  const [voiceDetected, setVoiceDetected] = useState(false);
  const audioContextRef = useRef(null);
  const analyserRef = useRef(null);
  const lastAlertTimeRef = useRef(0);
  const streamRef = useRef(null);

  useEffect(() => {
    let animationId;

    const initAudio = async () => {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        streamRef.current = stream;

        const audioContext = new (window.AudioContext || window.webkitAudioContext)();
        const analyser = audioContext.createAnalyser();
        const source = audioContext.createMediaStreamSource(stream);

        analyser.fftSize = 2048;
        analyser.smoothingTimeConstant = 0.8;
        source.connect(analyser);

        audioContextRef.current = audioContext;
        analyserRef.current = analyser;

        monitorAudio();
      } catch (err) {
        console.error("Microphone access denied:", err);
      }
    };

    const monitorAudio = () => {
      if (!analyserRef.current) return;

      const analyser = analyserRef.current;
      const bufferLength = analyser.frequencyBinCount;
      const dataArray = new Uint8Array(bufferLength);
      const timeDataArray = new Uint8Array(bufferLength);

      const check = () => {
        analyser.getByteFrequencyData(dataArray);
        analyser.getByteTimeDomainData(timeDataArray);

        // Voice Detection Algorithm
        const voiceResult = detectVoice(dataArray, timeDataArray, analyser.context.sampleRate);
        
        setAudioLevel(voiceResult.overallLevel);
        setVoiceDetected(voiceResult.isVoice);

        // Alert on voice detection or high background noise
        const now = Date.now();
        if (voiceResult.shouldAlert && now - lastAlertTimeRef.current > 10000) {
          lastAlertTimeRef.current = now;
          onAlert?.("AUDIO_ALERT", {
            level: voiceResult.overallLevel,
            voice_detected: voiceResult.isVoice,
            voice_confidence: voiceResult.voiceConfidence,
            type: voiceResult.alertType,
            exam_id: examId
          });
        }

        animationId = requestAnimationFrame(check);
      };

      check();
    };

    initAudio();

    return () => {
      if (animationId) cancelAnimationFrame(animationId);
      if (audioContextRef.current) audioContextRef.current.close();
      if (streamRef.current) {
        streamRef.current.getTracks().forEach(track => track.stop());
      }
    };
  }, [examId, onAlert]);

  return (
    <div style={{ padding: "10px", background: "#f9f9f9", borderRadius: "8px", marginBottom: "10px" }}>
      <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
        <div style={{ flex: 1 }}>
          <div style={{ fontSize: "12px", fontWeight: "bold", marginBottom: "5px" }}>
            Audio Monitor: {voiceDetected ? "🎤 Voice Detected" : "🔇 Background Only"}
          </div>
          <div style={{
            width: "100%",
            height: "20px",
            background: "#ddd",
            borderRadius: "10px",
            overflow: "hidden"
          }}>
            <div style={{
              width: `${Math.min(audioLevel * 10, 100)}%`,
              height: "100%",
              background: voiceDetected ? "#e74c3c" : "#3498db",
              transition: "width 0.1s ease"
            }} />
          </div>
        </div>
        <div style={{ 
          fontSize: "20px",
          opacity: voiceDetected ? 1 : 0.3,
          transition: "opacity 0.3s"
        }}>
          {voiceDetected ? "🔊" : "🔉"}
        </div>
      </div>
    </div>
  );
}

/**
 * Voice Detection Algorithm
 * Analyzes frequency spectrum to distinguish voice from background noise
 * 
 * Voice characteristics:
 * - Fundamental frequency: 85-255 Hz (male) or 165-255 Hz (female)
 * - Formants: 500-3500 Hz
 * - Speech has distinct harmonic structure
 * - Zero-crossing rate different from noise
 */
function detectVoice(frequencyData, timeData, sampleRate) {
  const binCount = frequencyData.length;
  const binSize = sampleRate / (binCount * 2);

  // Calculate energy in different frequency bands
  const lowFreq = getEnergyInRange(frequencyData, 0, 300, binSize); // 0-300 Hz (sub-bass + fundamental)
  const voiceFreq = getEnergyInRange(frequencyData, 300, 3500, binSize); // 300-3500 Hz (voice formants)
  const highFreq = getEnergyInRange(frequencyData, 3500, 8000, binSize); // 3500-8000 Hz (high frequencies)

  // Calculate total energy
  const totalEnergy = frequencyData.reduce((sum, val) => sum + val, 0) / binCount;
  const normalizedLevel = Math.min(totalEnergy / 18, 10);

  // Calculate Zero Crossing Rate (ZCR) - voice has moderate ZCR
  const zcr = calculateZeroCrossingRate(timeData);

  // Voice detection heuristics
  const voiceToNoiseRatio = voiceFreq / (lowFreq + highFreq + 0.1);
  const hasVoiceSpectrum = voiceFreq > 15 && voiceToNoiseRatio > 1.5;
  const hasModerateZCR = zcr > 0.05 && zcr < 0.4;
  const hasSufficientEnergy = totalEnergy > 30;

  const isVoice = hasVoiceSpectrum && hasModerateZCR && hasSufficientEnergy;
  const voiceConfidence = calculateConfidence(voiceToNoiseRatio, zcr, totalEnergy);

  // Determine alert type
  let alertType = null;
  let shouldAlert = false;

  if (isVoice && voiceConfidence > 0.6) {
    alertType = "voice_detected";
    shouldAlert = true;
  } else if (!isVoice && normalizedLevel > 7) {
    alertType = "background_noise";
    shouldAlert = true;
  }

  return {
    overallLevel: normalizedLevel,
    isVoice,
    voiceConfidence,
    shouldAlert,
    alertType,
    metrics: {
      lowFreq,
      voiceFreq,
      highFreq,
      zcr,
      voiceToNoiseRatio
    }
  };
}

/**
 * Calculate energy in specific frequency range
 */
function getEnergyInRange(frequencyData, minFreq, maxFreq, binSize) {
  const startBin = Math.floor(minFreq / binSize);
  const endBin = Math.ceil(maxFreq / binSize);
  
  let energy = 0;
  let count = 0;
  
  for (let i = startBin; i < endBin && i < frequencyData.length; i++) {
    energy += frequencyData[i];
    count++;
  }
  
  return count > 0 ? energy / count : 0;
}

/**
 * Calculate Zero Crossing Rate
 * Measures how often the signal changes sign (used to detect voice)
 */
function calculateZeroCrossingRate(timeData) {
  let crossings = 0;
  const centerLine = 128; // 0 for unsigned 8-bit audio
  
  for (let i = 1; i < timeData.length; i++) {
    if ((timeData[i] >= centerLine && timeData[i - 1] < centerLine) ||
        (timeData[i] < centerLine && timeData[i - 1] >= centerLine)) {
      crossings++;
    }
  }
  
  return crossings / timeData.length;
}

/**
 * Calculate voice detection confidence score (0-1)
 */
function calculateConfidence(voiceToNoiseRatio, zcr, totalEnergy) {
  let confidence = 0;
  
  // Voice-to-noise ratio contributes 40%
  if (voiceToNoiseRatio > 2.5) confidence += 0.4;
  else if (voiceToNoiseRatio > 1.5) confidence += 0.25;
  
  // ZCR contributes 30%
  if (zcr > 0.1 && zcr < 0.3) confidence += 0.3;
  else if (zcr > 0.05 && zcr < 0.4) confidence += 0.15;
  
  // Energy contributes 30%
  if (totalEnergy > 50) confidence += 0.3;
  else if (totalEnergy > 30) confidence += 0.15;
  
  return Math.min(confidence, 1.0);
}

export default AudioMonitor;
