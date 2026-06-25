import { useEffect, useRef, useState, forwardRef, useImperativeHandle } from "react";

// Reusable offscreen canvas — created once, reused every frame (no GC pressure)
let _captureCanvas = null;
let _captureCtx = null;

// 640x360 = optimal balance: fast encode (~5ms), small wire size (~80KB), clear monitoring
const STREAM_W = 640;
const STREAM_H = 360;

const buildSnapshot = (video) => {
  if (!video || video.readyState < 2 || video.videoWidth === 0) return null;

  if (!_captureCanvas) {
    _captureCanvas = document.createElement("canvas");
    _captureCanvas.width = STREAM_W;
    _captureCanvas.height = STREAM_H;
    _captureCtx = _captureCanvas.getContext("2d", {
      alpha: false,
      desynchronized: true,
      willReadFrequently: false,
    });
    _captureCtx.imageSmoothingQuality = "high"; // better quality downscaling
    _captureCtx.imageSmoothingEnabled = true;
  }

  // Flip horizontally to convert mirror view to normal view for recording
  _captureCtx.save();
  _captureCtx.translate(STREAM_W, 0);
  _captureCtx.scale(-1, 1);
  _captureCtx.drawImage(video, 0, 0, STREAM_W, STREAM_H);
  _captureCtx.restore();
  // 0.85 JPEG = ~150-200KB per frame — better quality for recording, reduces blur
  // (Backend video recording benefits from higher quality source frames)
  return _captureCanvas.toDataURL("image/jpeg", 0.85);
};

/**
 * Apply sharpening filter to enhance image clarity
 * Uses convolution matrix for edge enhancement
 */
const applySharpen = (imageData) => {
  const pixels = imageData.data;
  const width = imageData.width;
  const height = imageData.height;
  
  // Sharpening kernel (3x3 convolution matrix)
  const kernel = [
    0, -1, 0,
    -1, 5, -1,
    0, -1, 0
  ];
  
  const output = new ImageData(width, height);
  const outputPixels = output.data;
  
  // Apply convolution (skip edges for simplicity and performance)
  for (let y = 1; y < height - 1; y++) {
    for (let x = 1; x < width - 1; x++) {
      for (let c = 0; c < 3; c++) { // RGB channels only
        let sum = 0;
        for (let ky = -1; ky <= 1; ky++) {
          for (let kx = -1; kx <= 1; kx++) {
            const pixelIndex = ((y + ky) * width + (x + kx)) * 4 + c;
            const kernelIndex = (ky + 1) * 3 + (kx + 1);
            sum += pixels[pixelIndex] * kernel[kernelIndex];
          }
        }
        const outputIndex = (y * width + x) * 4 + c;
        outputPixels[outputIndex] = Math.min(255, Math.max(0, sum));
      }
      // Copy alpha channel
      const alphaIndex = (y * width + x) * 4 + 3;
      outputPixels[alphaIndex] = 255;
    }
  }
  
  // Copy edges without sharpening
  for (let i = 0; i < pixels.length; i++) {
    if (outputPixels[i] === 0 && i % 4 === 3) {
      outputPixels[i] = pixels[i];
    } else if (outputPixels[i] === 0) {
      outputPixels[i] = pixels[i];
    }
  }
  
  return output;
};

export default forwardRef(function ProctorCamera({ onEvent, onStatus, onLocalStream, showPreview = true }, ref) {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const [cameraState, setCameraState] = useState("initializing");
  const mediaRecorderRef = useRef(null);
  const audioChunksRef = useRef([]);

  // Expose captureFrame method to parent
  useImperativeHandle(ref, () => ({
    captureFrame: () => {
      if (videoRef.current && videoRef.current.readyState >= 2) {
        return buildSnapshot(videoRef.current);
      }
      return null;
    },
    startAudioRecording: () => {
      if (streamRef.current && !mediaRecorderRef.current) {
        try {
          audioChunksRef.current = [];
          const audioTracks = streamRef.current.getAudioTracks();
          console.log(`📦 Available audio tracks: ${audioTracks.length}`);
          
          if (audioTracks.length === 0) {
            console.error("❌ NO AUDIO TRACKS - Microphone may be permission denied or unavailable!");
            // Try to enable audio tracks if they're disabled
            streamRef.current.getTracks().forEach((track) => {
              console.log(`Track: kind=${track.kind}, enabled=${track.enabled}, label="${track.label}"`);
              if (track.kind === 'audio' && !track.enabled) {
                track.enabled = true;
                console.log("🔊 Re-enabled disabled audio track");
              }
            });
            return false;
          }

          // Log audio track details
          audioTracks.forEach((track, i) => {
            const settings = track.getSettings?.() || {};
            track.enabled = true; // Force enable
            console.log(`🎤 Audio track ${i}: enabled=${track.enabled}, label="${track.label}"`);
            console.log(`   Settings: sampleRate=${settings.sampleRate}, channelCount=${settings.channelCount}`);
          });

          const audioStream = new MediaStream(audioTracks);
          if (audioStream.getAudioTracks().length === 0) {
            console.error("❌ Failed to create audio stream with tracks");
            return false;
          }
          
          console.log(`✅ Audio stream created with ${audioStream.getAudioTracks().length} track(s)`);
          
          // Try multiple MIME types for audio encoding
          let mimeType = "audio/webm";
          const possibleMimeTypes = [
            "audio/webm",
            "audio/webm;codecs=opus",
            "audio/ogg;codecs=opus",
            "audio/mp4"
          ];
          
          // Find supported MIME type
          for (const type of possibleMimeTypes) {
            if (MediaRecorder.isTypeSupported(type)) {
              mimeType = type;
              console.log(`✅ Using MIME type: ${mimeType}`);
              break;
            }
          }

          if (!mimeType) {
            mimeType = ""; // Let browser choose
            console.log("⚠️ Using browser default MIME type");
          }
          
          const mediaRecorder = new MediaRecorder(audioStream, { 
            mimeType,
            audioBitsPerSecond: 128000 // 128kbps bitrate
          });

          let audioChunkCount = 0;
          mediaRecorder.ondataavailable = (event) => {
            if (event.data.size > 0) {
              audioChunkCount++;
              console.log(`📥 Audio chunk ${audioChunkCount}: ${event.data.size} bytes`);
              audioChunksRef.current.push(event.data);
            }
          };

          mediaRecorder.onerror = (event) => {
            console.error(`❌ Audio recording error: ${event.error}`, event);
          };

          mediaRecorder.onstop = () => {
            const totalSize = audioChunksRef.current.reduce((sum, chunk) => sum + chunk.size, 0);
            console.log(`🛑 Audio recording stopped. Total chunks: ${audioChunkCount}, Total size: ${totalSize} bytes`);
          };

          mediaRecorder.start(1000); // Capture every 1 second
          mediaRecorderRef.current = mediaRecorder;
          console.log(`🎙️ Audio recording STARTED (format: ${mimeType || 'default'}, bitrate: 128kbps)`);
          return true;
        } catch (e) {
          console.error("❌ Error starting audio recording:", e);
          return false;
        }
      }
      return false;
    },
    stopAudioRecording: async () => {
      if (mediaRecorderRef.current) {
        return new Promise((resolve) => {
          mediaRecorderRef.current.onstop = () => {
            const audioBlob = new Blob(audioChunksRef.current, { type: "audio/webm" });
            mediaRecorderRef.current = null;
            audioChunksRef.current = [];
            console.log("🎙️ Audio recording stopped");
            resolve(audioBlob);
          };
          mediaRecorderRef.current.stop();
        });
      }
      return null;
    },
    getAudioChunks: () => {
      const chunks = audioChunksRef.current;
      audioChunksRef.current = []; // Clear after retrieval
      return chunks;
    },
  }), []);

  useEffect(() => {
    let detector = null;
    let animationFrameId = null;
    let lastFrameTime = 0;
    let lastHeartbeatTime = 0;
    const HEARTBEAT_INTERVAL = 10000;
    let gazeMisses = 0;
    let eyeClosureTicks = 0;

    const stopStream = () => {
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((track) => track.stop());
      }
    };

    const startCamera = async () => {
      if (!navigator.mediaDevices?.getUserMedia) {
        setCameraState("unsupported");
        onStatus?.("Camera API unavailable in this browser.");
        onEvent?.("CAMERA_BLOCKED", { reason: "camera_api_unavailable" });
        return;
      }

      try {
        // Request higher resolution for better video quality
        // Try HD first (1280x720), fall back to SD (640x480) if not available
        let stream = null;
        try {
          stream = await navigator.mediaDevices.getUserMedia({ 
            video: { 
              width: { ideal: 1280, min: 640 },
              height: { ideal: 720, min: 480 },
              frameRate: { ideal: 30, min: 15 },
              facingMode: "user"
            },
            audio: true  // Simple audio without strict constraints for better compatibility
          });
        } catch (hdError) {
          console.warn("HD camera not available, trying standard definition:", hdError);
          try {
            // Fallback to standard definition with same audio constraints
            stream = await navigator.mediaDevices.getUserMedia({ 
              video: { 
                width: { ideal: 640 },
                height: { ideal: 480 },
                frameRate: { ideal: 15 },
                facingMode: "user"
              },
              audio: true  // Simple audio
            });
          } catch (sdError) {
            console.error("Camera/audio request failed:", sdError);
            throw sdError;
          }
        }
        
        streamRef.current = stream;
        onLocalStream?.(stream);
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          videoRef.current.onloadedmetadata = () => {
            videoRef.current.play().catch(() => {});
            console.log("📹 Camera resolution:", videoRef.current.videoWidth, "x", videoRef.current.videoHeight);
          };
        }
        setCameraState("active");
        onStatus?.("Camera monitoring active.");

        // ─── FACE DETECTION LOOP ─────────────────────────────────────────
        // Separate from streaming. Uses requestAnimationFrame — it's OK if this
        // throttles in background; face events can tolerate 1-2s delay. What must
        // NOT throttle is the stream sending above.
        // ─────────────────────────────────────────────────────────────────
        if ("FaceDetector" in window) {
          detector = new window.FaceDetector({ fastMode: true, maxDetectedFaces: 3 });

          const faceLoop = async (timestamp) => {
            // 5fps face detection — sufficient for all behavioral events
            if (timestamp - lastFrameTime < 200) {
              animationFrameId = requestAnimationFrame(faceLoop);
              return;
            }
            lastFrameTime = timestamp;

            if (!videoRef.current || videoRef.current.readyState < 2) {
              animationFrameId = requestAnimationFrame(faceLoop);
              return;
            }

            try {
              const faces = await detector.detect(videoRef.current);

              if (timestamp - lastHeartbeatTime >= HEARTBEAT_INTERVAL) {
                lastHeartbeatTime = timestamp;
                onEvent?.("CAMERA_HEARTBEAT", {
                  faces: faces.length,
                  captured_at: new Date().toISOString(),
                });
              }

              if (faces.length > 1) {
                onEvent?.("MULTI_FACE", {
                  faces: faces.length,
                  snapshot: buildSnapshot(videoRef.current),
                });
              }

              if (faces.length === 1 && faces[0].boundingBox && videoRef.current?.videoWidth) {
                const box = faces[0].boundingBox;
                const faceRatio = Number(((box.width * box.height) /
                  (videoRef.current.videoWidth * videoRef.current.videoHeight)).toFixed(4));
                onEvent?.("DISTANCE_ANOMALY", {
                  face_ratio: faceRatio,
                  snapshot: buildSnapshot(videoRef.current),
                });

                const distanceScore =
                  Math.abs(box.x + box.width / 2 - videoRef.current.videoWidth / 2) / Math.max(videoRef.current.videoWidth / 2, 1) +
                  Math.abs(box.y + box.height / 2 - videoRef.current.videoHeight / 2) / Math.max(videoRef.current.videoHeight / 2, 1);
                if (distanceScore > 0.65) {
                  onEvent?.("POSTURE_ALERT", {
                    movement_score: Number((distanceScore * 10).toFixed(2)),
                    snapshot: buildSnapshot(videoRef.current),
                  });
                }
              }

              if (faces.length === 0) {
                gazeMisses += 1;
                eyeClosureTicks += 1;
                if (gazeMisses >= 2) {
                  onEvent?.("GAZE_AWAY", {
                    duration_seconds: gazeMisses * 4,
                    snapshot: buildSnapshot(videoRef.current),
                  });
                }
                if (eyeClosureTicks >= 2) {
                  onEvent?.("EYE_CLOSURE", {
                    duration_seconds: eyeClosureTicks * 4,
                    snapshot: buildSnapshot(videoRef.current),
                  });
                }
              } else {
                gazeMisses = 0;
                eyeClosureTicks = 0;
              }
            } catch {
              onStatus?.("Face detection temporarily unavailable.");
            }

            animationFrameId = requestAnimationFrame(faceLoop);
          };

          animationFrameId = requestAnimationFrame(faceLoop);
        }

      } catch {
        setCameraState("blocked");
        onStatus?.("Camera permission denied.");
        onEvent?.("CAMERA_BLOCKED", { reason: "permission_denied" });
      }
    };

    startCamera();

    return () => {
      if (animationFrameId) cancelAnimationFrame(animationFrameId);
      onLocalStream?.(null);
      stopStream();
    };
  }, [onEvent, onStatus, onLocalStream]);

  return (
    <div className="proctor-panel">
      <div className="monitor-chip">
        Camera: <strong>{cameraState}</strong>
      </div>
      <video
        ref={videoRef}
        autoPlay
        muted
        playsInline
        className={showPreview ? "proctor-video" : "proctor-video-hidden"}
      />
      {!showPreview && (
        <p className="monitor-status">Live camera is active for admin monitoring. Candidate preview is hidden.</p>
      )}
    </div>
  );
});
