import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import {
  createAppeal,
  getCurrentExam,
  getExamQuestions,
  sendTelemetry,
  submitExam,
  verifyToken,
} from "../services/api_improved";
import { connectLiveSocket, disconnectLiveSocket, PROCTOR_RTC_CONFIG } from "../services/liveSocket";
import "../styles/Exam.css";
import AudioMonitor from "./AudioMonitor";
import ProctorCamera from "./ProctorCamera";
import TabMonitor from "./TabMonitor";
import ScreenLock from "./ScreenLock";

const parseMcqQuestion = (questionText = "") => {
  const normalized = String(questionText).replace(/\s+/g, " ").trim();
  const pattern = /^(.*?)(?:\s+)?A\.\s*(.*?)(?:\s+)?B\.\s*(.*?)(?:\s+)?C\.\s*(.*?)(?:\s+)?D\.\s*(.*?)$/i;
  const match = normalized.match(pattern);
  if (!match) {
    return null;
  }

  const prompt = match[1]?.trim();
  const options = [match[2], match[3], match[4], match[5]].map((value) => (value || "").trim());
  if (!prompt || options.some((value) => !value)) {
    return null;
  }

  return {
    prompt,
    options,
  };
};

export default function Exam() {
  const TELEMETRY_INTERVALS = {
    CAMERA_HEARTBEAT: 10000,
    MULTI_FACE: 2000,
    DISTANCE_ANOMALY: 3000,
    POSTURE_ALERT: 2000,
    GAZE_AWAY: 4000,
    EYE_CLOSURE: 4000,
  };
  const navigate = useNavigate();
  const [examId, setExamId] = useState(null);
  const [answers, setAnswers] = useState({});
  const [examMeta, setExamMeta] = useState(null);
  const [message, setMessage] = useState("");
  const [submitted, setSubmitted] = useState(false);
  const [violations, setViolations] = useState(0);
  const [questions, setQuestions] = useState([]);
  const [monitorMessage, setMonitorMessage] = useState("Initializing exam safeguards...");
  const [latestIncident, setLatestIncident] = useState(null);
  const [appealReason, setAppealReason] = useState("");
  const [appealStatus, setAppealStatus] = useState("");
  const [timeRemaining, setTimeRemaining] = useState(null);
  const [isAuthorized, setIsAuthorized] = useState(false);
  const answersRef = useRef({});
  const violationsRef = useRef(0);
  const keyCounterRef = useRef(0);
  const mouseDistanceRef = useRef(0);
  const mouseLastPositionRef = useRef(null);
  const networkChangesRef = useRef(0);
  const deviceChangesRef = useRef(0);
  const usbChangesRef = useRef(0);
  const usbDeviceCountRef = useRef(0);
  const vpnChecksRef = useRef(0);
  const socketRef = useRef(null);
  const autoSubmittingRef = useRef(false);
  const telemetryLastSentRef = useRef({});
  const localStreamRef = useRef(null);
  const candidatePeersRef = useRef(new Map());
  const streamHeartbeatRef = useRef(null);
  const proctorCameraRef = useRef(null);

  useEffect(() => {
    const guard = async () => {
      const result = await verifyToken();
      if (!result.ok || !result.data?.mfa_verified) {
        setIsAuthorized(false);
        navigate("/mfa");
        return;
      }
      setIsAuthorized(true);
    };
    guard();
  }, [navigate]);

  useEffect(() => {
    if (!isAuthorized) {
      return;
    }

    const resolveCurrentExam = async () => {
      const result = await getCurrentExam();
      if (result.ok && result.data?.exam?.id) {
        setExamId(result.data.exam.id);
        return;
      }

      setExamId(null);
      setMessage(result.error || "No assigned exam found for this account.");
    };

    resolveCurrentExam();
  }, [isAuthorized]);

  useEffect(() => {
    if (!isAuthorized || !examId) {
      return;
    }

    const loadQuestions = async () => {
      const result = await getExamQuestions(examId);
      if (result.ok) {
        setQuestions(result.data?.questions || []);
        setExamMeta(result.data?.exam || null);
        setTimeRemaining(result.data?.exam?.remaining_seconds ?? null);
      } else {
        setMessage(result.error || "Failed to load exam questions.");
      }
    };

    loadQuestions();
  }, [examId, isAuthorized]);

  useEffect(() => {
    answersRef.current = answers;
  }, [answers]);

  useEffect(() => {
    violationsRef.current = violations;
  }, [violations]);

  useEffect(() => {
    if (!isAuthorized || !examId) {
      return undefined;
    }

    const token = localStorage.getItem("examToken");
    if (!token) {
      console.error("❌ No exam token found");
      return undefined;
    }

    console.log("🔌 Connecting candidate WebSocket for exam", examId);
    const socket = connectLiveSocket({ token, role: "candidate" });
    socketRef.current = socket;

    const closeCandidatePeer = (adminSid) => {
      const peer = candidatePeersRef.current.get(adminSid);
      if (!peer) {
        return;
      }
      peer.onicecandidate = null;
      peer.onconnectionstatechange = null;
      peer.close();
      candidatePeersRef.current.delete(adminSid);
    };

    const closeAllCandidatePeers = () => {
      candidatePeersRef.current.forEach((_, adminSid) => {
        closeCandidatePeer(adminSid);
      });
    };

    const startHeartbeat = () => {
      if (streamHeartbeatRef.current) {
        window.clearInterval(streamHeartbeatRef.current);
      }
      
      // Start audio recording
      proctorCameraRef.current?.startAudioRecording?.();
      
      let frameCount = 0;
      let audioSendCount = 0;
      streamHeartbeatRef.current = window.setInterval(() => {
        socket?.emit("candidate_stream_heartbeat", { exam_id: examId });
        
        // Capture and send frame for recording (every 3 frames ~= 10 FPS)
        let frameData = proctorCameraRef.current?.captureFrame?.();
        if (frameData && socket?.connected) {
          // Extract base64 from data URL: "data:image/jpeg;base64,BASE64_HERE" -> "BASE64_HERE"
          if (frameData.startsWith("data:image")) {
            frameData = frameData.split(",")[1];
          }
          
          frameCount++;
          if (frameCount % 10 === 0) {
            console.log(`📹 Frame ${frameCount} captured and sent (${frameData.length} bytes)`);
          }
          socket.emit("candidate_proctor_frame", {
            exam_id: examId,
            frame: frameData,
            metrics: {
              timestamp: Date.now(),
              connection_type: "socket.io"
            }
          });
        } else {
          console.warn("⚠️ Frame not sent:", { frame_exists: !!frameData, socket_connected: socket?.connected });
        }
        
        // Send audio chunks every 2 seconds (~20 frames * 100ms interval)
        audioSendCount++;
        if (audioSendCount % 20 === 0 && socket?.connected) {
          const audioChunks = proctorCameraRef.current?.getAudioChunks?.();
          if (audioChunks && audioChunks.length > 0) {
            // Combine and send audio chunks as base64
            const audioBlob = new Blob(audioChunks, { type: "audio/webm" });
            const reader = new FileReader();
            reader.onload = () => {
              // Convert ArrayBuffer to base64 for socket.io transmission
              const uint8Array = new Uint8Array(reader.result);
              let base64String = '';
              for (let i = 0; i < uint8Array.length; i++) {
                base64String += String.fromCharCode(uint8Array[i]);
              }
              const base64Audio = btoa(base64String);
              socket.emit("candidate_audio_chunk", {
                exam_id: examId,
                audio_data: base64Audio,
                format: "webm"
              });
              console.log(`🎙️ Audio chunk sent (${audioBlob.size} bytes, base64 ${base64Audio.length} chars)`);
            };
            reader.readAsArrayBuffer(audioBlob);
          }
        }
      }, 100); // 100ms = 10 FPS captured for recording
      socket?.emit("candidate_stream_heartbeat", { exam_id: examId });
    };

    const startWebRTCStream = async (adminSid, streamKey) => {
      const localStream = localStreamRef.current;
      if (!localStream || !socket) {
        console.warn("⚠️ Local camera stream unavailable for WebRTC");
        return;
      }

      closeCandidatePeer(adminSid);
      const peer = new RTCPeerConnection(PROCTOR_RTC_CONFIG);
      candidatePeersRef.current.set(adminSid, peer);

      localStream.getTracks().forEach((track) => {
        peer.addTrack(track, localStream);
      });

      peer.onicecandidate = (event) => {
        if (!event.candidate) {
          return;
        }
        socket.emit("candidate_webrtc_ice", {
          stream_key: streamKey,
          admin_sid: adminSid,
          candidate: event.candidate,
        });
      };

      peer.onconnectionstatechange = () => {
        if (["failed", "disconnected", "closed"].includes(peer.connectionState)) {
          closeCandidatePeer(adminSid);
        }
      };

      try {
        const offer = await peer.createOffer({ offerToReceiveAudio: false, offerToReceiveVideo: true });
        await peer.setLocalDescription(offer);
        socket.emit("candidate_webrtc_offer", {
          stream_key: streamKey,
          admin_sid: adminSid,
          sdp: offer,
        });
      } catch (error) {
        console.error("❌ Failed to create WebRTC offer", error);
        closeCandidatePeer(adminSid);
      }
    };
    
    const joinExam = () => {
      console.log("📡 Joining exam room:", examId);
      socket?.emit("candidate_join_exam", { exam_id: examId });
    };

    socket?.on("connect", () => {
      console.log("✅ Candidate WebSocket connected");
      joinExam();
    });
    
    socket?.on("socket_ready", (data) => {
      console.log("✅ Socket ready for candidate:", data);
      joinExam();
    });
    
    socket?.on("candidate_joined_exam", (data) => {
      console.log("✅ Successfully joined exam:", data);
      startHeartbeat();
    });

    socket?.on("admin_webrtc_watch", (payload) => {
      if (!payload?.admin_sid || !payload?.stream_key) {
        return;
      }
      startWebRTCStream(payload.admin_sid, payload.stream_key);
    });

    socket?.on("admin_webrtc_answer", async (payload) => {
      const peer = candidatePeersRef.current.get(payload?.admin_sid);
      if (!peer || !payload?.sdp) {
        return;
      }

      try {
        await peer.setRemoteDescription(new RTCSessionDescription(payload.sdp));
      } catch (error) {
        console.error("❌ Failed to apply admin WebRTC answer", error);
      }
    });

    socket?.on("admin_webrtc_ice", async (payload) => {
      const peer = candidatePeersRef.current.get(payload?.admin_sid);
      if (!peer || !payload?.candidate) {
        return;
      }

      try {
        await peer.addIceCandidate(new RTCIceCandidate(payload.candidate));
      } catch (error) {
        console.error("❌ Failed to add admin ICE candidate", error);
      }
    });

    socket?.on("admin_webrtc_stop", (payload) => {
      if (!payload?.admin_sid) {
        return;
      }
      closeCandidatePeer(payload.admin_sid);
    });
    
    socket?.on("stream_error", (error) => {
      console.error("❌ Stream error:", error);
    });

    socket?.on("disconnect", () => {
      console.warn("⚠️ Candidate WebSocket disconnected");
      if (streamHeartbeatRef.current) {
        window.clearInterval(streamHeartbeatRef.current);
        streamHeartbeatRef.current = null;
      }
      closeAllCandidatePeers();
    });

    // Initial join attempt
    if (socket?.connected) {
      joinExam();
    }

    return () => {
      socket?.off("connect");
      socket?.off("socket_ready");
      socket?.off("candidate_joined_exam");
      socket?.off("admin_webrtc_watch");
      socket?.off("admin_webrtc_answer");
      socket?.off("admin_webrtc_ice");
      socket?.off("admin_webrtc_stop");
      socket?.off("stream_error");
      socket?.off("disconnect");
      if (streamHeartbeatRef.current) {
        window.clearInterval(streamHeartbeatRef.current);
        streamHeartbeatRef.current = null;
      }
      closeAllCandidatePeers();
      socketRef.current = null;
      disconnectLiveSocket();
    };
  }, [examId, isAuthorized]);

  useEffect(() => {
    if (!isAuthorized || !examId || submitted || timeRemaining === null) {
      return undefined;
    }

    const intervalId = window.setInterval(() => {
      setTimeRemaining((current) => {
        if (current === null) {
          return current;
        }

        if (current <= 1) {
          window.clearInterval(intervalId);
          submitExam(examId, answersRef.current, violationsRef.current, { auto: true }).then((result) => {
            if (result.ok) {
              setSubmitted(true);
              setMessage("Exam time expired. Your responses were auto-submitted.");
            } else {
              setMessage(result.error || "Exam time expired and auto-submit failed.");
            }
          });
          return 0;
        }

        return current - 1;
      });
    }, 1000);

    return () => window.clearInterval(intervalId);
  }, [examId, submitted, timeRemaining, isAuthorized]);

  const reportTelemetry = useCallback(async (eventType, metrics = {}) => {
    if (!isAuthorized || !examId || submitted) {
      return { ok: false, error: "Telemetry blocked until candidate authentication completes." };
    }

    const now = Date.now();
    const throttleWindow = TELEMETRY_INTERVALS[eventType] || 0;
    const lastSent = telemetryLastSentRef.current[eventType] || 0;

    if (throttleWindow > 0 && now - lastSent < throttleWindow) {
      return { ok: true, skipped: true };
    }

    telemetryLastSentRef.current[eventType] = now;

    const nextMetrics = { ...metrics };
    if (eventType === "CAMERA_HEARTBEAT") {
      delete nextMetrics.snapshot;
    }

    const result = await sendTelemetry(examId, eventType, nextMetrics);
    if (!result.ok) {
      return result;
    }

    const data = result.data;
    setViolations(data.violations ?? 0);
    if (data.incident) {
      setLatestIncident(data.incident);
      setMonitorMessage(data.incident.description);
    } else if (data.evaluation?.description) {
      setMonitorMessage(data.evaluation.description);
    }

    if (data.submitted) {
      if (!autoSubmittingRef.current) {
        autoSubmittingRef.current = true;
        await submitExam(examId, answersRef.current, data.violations ?? violationsRef.current, { auto: true });
      }
      setSubmitted(true);
      setMessage("Exam auto-submitted due to repeated suspicious activity.");
    }

    return result;
  }, [examId, isAuthorized, submitted]);

  useEffect(() => {
    if (!isAuthorized || !examId) {
      return undefined;
    }

    const collectRtcCandidates = async () => {
      if (!window.RTCPeerConnection) {
        return [];
      }

      return new Promise((resolve) => {
        const candidates = [];
        const peer = new window.RTCPeerConnection({ iceServers: [] });
        peer.createDataChannel("probe");
        peer.onicecandidate = (event) => {
          if (!event.candidate) {
            resolve(candidates);
            peer.close();
            return;
          }
          candidates.push(event.candidate.candidate || "");
        };
        peer
          .createOffer()
          .then((offer) => peer.setLocalDescription(offer))
          .catch(() => {
            resolve([]);
            peer.close();
          });

        window.setTimeout(() => {
          resolve(candidates);
          peer.close();
        }, 1800);
      });
    };

    const computeVpnIndicator = async () => {
      let indicator = 0;
      const connectionType = navigator.connection?.type || navigator.connection?.effectiveType || "";
      if (String(connectionType).toLowerCase().includes("vpn")) {
        indicator = Math.max(indicator, 1);
      }

      const candidates = await collectRtcCandidates();
      const hasRelay = candidates.some((line) => line.includes(" typ relay "));
      if (hasRelay) {
        indicator = Math.max(indicator, 0.8);
      }

      const hasPrivateCandidate = candidates.some(
        (line) => /192\.168\.|10\.|172\.(1[6-9]|2[0-9]|3[01])\./.test(line)
      );
      if (!hasPrivateCandidate && candidates.length > 0) {
        indicator = Math.max(indicator, 0.75);
      }

      return Number(indicator.toFixed(2));
    };

    const typingInterval = window.setInterval(async () => {
      if (submitted || keyCounterRef.current === 0) {
        keyCounterRef.current = 0;
        return;
      }

      const wpm = Math.round(keyCounterRef.current / 5 / 0.25);
      keyCounterRef.current = 0;
      await reportTelemetry("KEYSTROKE_ANOMALY", { wpm });
    }, 15000);

    const mouseInterval = window.setInterval(async () => {
      if (submitted || mouseDistanceRef.current === 0) {
        mouseDistanceRef.current = 0;
        return;
      }

      const movementRate = Number((mouseDistanceRef.current / 500).toFixed(2));
      mouseDistanceRef.current = 0;
      await reportTelemetry("MOUSE_ANOMALY", { movement_rate: movementRate });
    }, 12000);

    const usbInterval = window.setInterval(async () => {
      if (submitted || !navigator.usb?.getDevices) {
        return;
      }
      try {
        const devices = await navigator.usb.getDevices();
        if (!Array.isArray(devices)) {
          return;
        }
        if (usbDeviceCountRef.current === 0) {
          usbDeviceCountRef.current = devices.length;
          return;
        }
        if (devices.length !== usbDeviceCountRef.current) {
          usbChangesRef.current += 1;
          usbDeviceCountRef.current = devices.length;
          await reportTelemetry("USB_DEVICE_CHANGE", {
            count: usbChangesRef.current,
            connected_devices: devices.length,
          });
        }
      } catch {
        // WebUSB can throw if permission is not granted; ignore silently.
      }
    }, 10000);

    const vpnInterval = window.setInterval(async () => {
      if (submitted) {
        return;
      }
      vpnChecksRef.current += 1;
      const indicator = await computeVpnIndicator();
      if (indicator > 0) {
        await reportTelemetry("VPN_SUSPECT", {
          indicator,
          check: vpnChecksRef.current,
          connection_type: navigator.connection?.type || navigator.connection?.effectiveType || "unknown",
        });
      }
    }, 30000);

    const handleMouseMove = (event) => {
      if (!mouseLastPositionRef.current) {
        mouseLastPositionRef.current = { x: event.clientX, y: event.clientY };
        return;
      }
      const deltaX = event.clientX - mouseLastPositionRef.current.x;
      const deltaY = event.clientY - mouseLastPositionRef.current.y;
      mouseDistanceRef.current += Math.sqrt(deltaX * deltaX + deltaY * deltaY);
      mouseLastPositionRef.current = { x: event.clientX, y: event.clientY };
    };

    const handleOnlineStatus = async () => {
      networkChangesRef.current += 1;
      const indicator = await computeVpnIndicator();
      await reportTelemetry("NETWORK_CHANGE", {
        count: networkChangesRef.current,
        online: navigator.onLine,
        vpn_indicator: indicator,
      });
      if (indicator > 0) {
        await reportTelemetry("VPN_SUSPECT", { indicator, source: "network_change" });
      }
    };

    const handleDeviceChange = async () => {
      deviceChangesRef.current += 1;
      await reportTelemetry("DEVICE_CHANGE", { count: deviceChangesRef.current });
    };

    window.addEventListener("mousemove", handleMouseMove);
    window.addEventListener("online", handleOnlineStatus);
    window.addEventListener("offline", handleOnlineStatus);
    navigator.mediaDevices?.addEventListener?.("devicechange", handleDeviceChange);

    return () => {
      window.clearInterval(typingInterval);
      window.clearInterval(mouseInterval);
      window.clearInterval(usbInterval);
      window.clearInterval(vpnInterval);
      window.removeEventListener("mousemove", handleMouseMove);
      window.removeEventListener("online", handleOnlineStatus);
      window.removeEventListener("offline", handleOnlineStatus);
      navigator.mediaDevices?.removeEventListener?.("devicechange", handleDeviceChange);
    };
  }, [submitted, isAuthorized, reportTelemetry]);

  const handleAutoSubmit = () => {
    setSubmitted(true);
    setMessage("Exam auto-submitted due to multiple violations.");
  };

  const handleViolationUpdate = (count) => {
    setViolations(count);
  };

  const handleSubmit = async () => {
    if (submitted) return;

    // Stop audio recording before submission
    const audioBlob = await proctorCameraRef.current?.stopAudioRecording?.();
    
    // Ensure final audio chunk is sent and received before submitting
    let audioSendComplete = false;
    
    if (audioBlob && socketRef.current?.connected) {
      const reader = new FileReader();
      reader.onload = () => {
        // Convert ArrayBuffer to base64
        const uint8Array = new Uint8Array(reader.result);
        let base64String = '';
        for (let i = 0; i < uint8Array.length; i++) {
          base64String += String.fromCharCode(uint8Array[i]);
        }
        const base64Audio = btoa(base64String);
        console.log(`📤 Sending final audio chunk: ${base64Audio.length} chars (${Math.round(base64Audio.length / 1.33)} bytes)`);
        
        socketRef.current.emit("candidate_audio_chunk", {
          exam_id: examId,
          audio_data: base64Audio,
          format: "webm",
          is_final: true // Mark this as final audio chunk
        }, (ack) => {
          // Wait for backend acknowledgment before proceeding
          console.log("✅ Final audio chunk acknowledged by server");
          audioSendComplete = true;
        });

        // Safety timeout in case server doesn't acknowledge
        setTimeout(() => {
          if (!audioSendComplete) {
            console.warn("⚠️ Audio chunk acknowledgment timeout, proceeding with submission");
            audioSendComplete = true;
          }
        }, 2000);
      };
      reader.readAsArrayBuffer(audioBlob);

      // Wait for audio to be sent (with timeout)
      await new Promise(resolve => {
        const checkAudioSent = setInterval(() => {
          if (audioSendComplete) {
            clearInterval(checkAudioSent);
            resolve();
          }
        }, 50);
        
        setTimeout(() => {
          clearInterval(checkAudioSent);
          resolve();
        }, 3000);
      });
    }

    const result = await submitExam(examId, answers, violations);

    if (result.ok) {
      setMessage("Exam Submitted Successfully!");
      setSubmitted(true);
    } else {
      setMessage(result.error || "Failed to submit exam");
    }
  };

  const handleAnswerChange = (questionId, value) => {
    setAnswers((current) => ({ ...current, [questionId]: value }));
  };

  const handleAppealSubmit = async () => {
    if (!latestIncident?.id || !appealReason.trim()) {
      setAppealStatus("Provide an appeal reason after an incident is flagged.");
      return;
    }

    const result = await createAppeal(examId, latestIncident.id, appealReason.trim());
    if (!result.ok) {
      setAppealStatus(result.error || "Failed to submit appeal.");
      return;
    }

    setAppealStatus("Appeal submitted for manual review.");
    setAppealReason("");
  };

  const handleMonitorStatus = useCallback((status) => {
    setMonitorMessage(status);
  }, []);

  const handleLocalStream = useCallback((stream) => {
    localStreamRef.current = stream;
  }, []);

  const cameraRequired = (examMeta?.security_mode || "strict") !== "privacy";

  return (
    <div className="exam-container">
      <ScreenLock examId={examId} onSignal={reportTelemetry} />

      {!submitted && (
        <TabMonitor
          examId={examId}
          onAutoSubmit={handleAutoSubmit}
          onViolation={handleViolationUpdate}
        />
      )}

      <div className="exam-card">
        <div className="exam-header">
          <h2>Online Examination</h2>
        </div>
        {examMeta && (
          <p className="monitor-status exam-meta">
            <strong>{examMeta.exam_name}</strong>
            {timeRemaining !== null && (
              <span>
                {" "}| Time Remaining: {Math.floor(timeRemaining / 60)}:{String(timeRemaining % 60).padStart(2, "0")}
              </span>
            )}
            <span>{" "}| Security Mode: {examMeta.security_mode || "strict"}</span>
          </p>
        )}
        <div className="monitor-strip">
          {cameraRequired ? (
            <ProctorCamera
              ref={proctorCameraRef}
              onEvent={reportTelemetry}
              onStatus={handleMonitorStatus}
              onLocalStream={handleLocalStream}
              showPreview={false}
            />
          ) : (
            <div className="monitor-chip">Camera disabled for this exam policy.</div>
          )}
          <AudioMonitor
            examId={examId}
            onAlert={(eventType, metrics) => reportTelemetry(eventType, metrics)}
          />
        </div>

        <p className="violation-counter">
          Violations Detected: {violations} / 3
        </p>
        <p className="monitor-status">{monitorMessage}</p>

        {questions.map((question, index) => (
          <div key={question.id} className="question-block">
            {(() => {
              const mcq = parseMcqQuestion(question.question_text);
              if (!mcq) {
                return (
                  <>
                    <p className="question-title"><b>Q{index + 1}.</b> {question.question_text}</p>
                    <textarea
                      rows="5"
                      value={answers[question.id] || ""}
                      disabled={submitted}
                      onChange={(event) => {
                        keyCounterRef.current += 1;
                        handleAnswerChange(question.id, event.target.value);
                      }}
                    />
                  </>
                );
              }

              return (
                <>
                  <p className="question-title"><b>Q{index + 1}.</b> {mcq.prompt}</p>
                  <div className="mcq-options">
                    {mcq.options.map((optionText, optionIndex) => {
                      const label = String.fromCharCode(65 + optionIndex);
                      const optionValue = `${label}. ${optionText}`;
                      return (
                        <label key={`${question.id}-${label}`} className="mcq-option">
                          <input
                            type="radio"
                            name={`question-${question.id}`}
                            value={optionValue}
                            checked={answers[question.id] === optionValue}
                            disabled={submitted}
                            onChange={(event) => handleAnswerChange(question.id, event.target.value)}
                          />
                          <span><b>{label}.</b> {optionText}</span>
                        </label>
                      );
                    })}
                  </div>
                </>
              );
            })()}
          </div>
        ))}

        <button className="primary-button" onClick={handleSubmit} disabled={submitted}>
          Submit Exam
        </button>

        {message && <p className="result-message">{message}</p>}

        <div className="appeal-panel">
          <h3>Candidate Feedback Loop</h3>
          <p>
            If you believe a flagged event was a false positive, submit an appeal for human review.
          </p>
          <textarea
            rows="3"
            placeholder="Explain the incident and why it should be reviewed."
            value={appealReason}
            onChange={(event) => setAppealReason(event.target.value)}
          />
          <button type="button" className="secondary-button" onClick={handleAppealSubmit}>
            Submit Appeal
          </button>
          {appealStatus && <p className="appeal-status">{appealStatus}</p>}
        </div>
      </div>
    </div>
  );
}
