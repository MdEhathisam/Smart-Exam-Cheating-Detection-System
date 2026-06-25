/**
 * RecordingIndicator Component
 * Displays video recording status when admin is unavailable
 */

import { useEffect, useState } from 'react';
import '../styles/RecordingIndicator.css';

export default function RecordingIndicator({ isRecording = false, recordingDuration = 0 }) {
  const [displayDuration, setDisplayDuration] = useState('00:00');
  const [isBlinking, setIsBlinking] = useState(false);

  useEffect(() => {
    if (!isRecording) {
      setDisplayDuration('00:00');
      return;
    }

    // Update duration display
    const minutes = Math.floor(recordingDuration / 60);
    const seconds = recordingDuration % 60;
    setDisplayDuration(
      `${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`
    );

    // Blinking effect
    const blinkInterval = setInterval(() => {
      setIsBlinking((prev) => !prev);
    }, 500);

    return () => clearInterval(blinkInterval);
  }, [isRecording, recordingDuration]);

  if (!isRecording) {
    return null;
  }

  return (
    <div className="recording-indicator">
      <div className={`recording-badge ${isBlinking ? 'blink' : ''}`}>
        <span className="recording-dot"></span>
        <span className="recording-text">REC</span>
        <span className="recording-duration">{displayDuration}</span>
      </div>
      <p className="recording-message">
        ⚠️ Admin not available. Video is being recorded and stored.
      </p>
    </div>
  );
}
