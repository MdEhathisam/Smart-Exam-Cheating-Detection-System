import { io } from "socket.io-client";

const SOCKET_URL = import.meta.env.VITE_SOCKET_URL || "http://localhost:5000";

export const PROCTOR_RTC_CONFIG = {
  iceServers: [
    { urls: ["stun:stun.l.google.com:19302", "stun:stun1.l.google.com:19302"] },
  ],
  iceCandidatePoolSize: 10,
};

let sharedSocket = null;
let sharedToken = null;
let sharedRole = null;

// ═══════════════════════════════════════════════════════════════
// GLOBAL FRAME BUFFER — Stores latest frame per stream OUTSIDE React
// Uses an integer frameSeq so canvas can compare with a simple integer
// instead of comparing 100KB+ base64 strings on every animation frame.
// ═══════════════════════════════════════════════════════════════
const _frameBuffer = new Map();   // streamKey -> { frame, frameSeq, receivedAt }
const _streamMeta = new Map();    // streamKey -> { exam_id, candidate_id, candidate_email }
const _frameSeq = new Map();      // streamKey -> integer counter

/** Write a frame to the buffer (called by socket handler) */
export function bufferFrame(streamKey, data) {
  const seq = (_frameSeq.get(streamKey) || 0) + 1;
  _frameSeq.set(streamKey, seq);
  _frameBuffer.set(streamKey, {
    frame: data.frame,
    frameSeq: seq,           // lightweight integer — canvas compares this, not the base64 string
    receivedAt: Date.now(),
  });
  if (!_streamMeta.has(streamKey)) {
    _streamMeta.set(streamKey, {
      stream_key: streamKey,
      exam_id: data.exam_id,
      candidate_id: data.candidate_id,
      candidate_email: data.candidate_email,
    });
  }
}

/** Read the latest frame for a stream (called by canvas render loop) */
export function readFrame(streamKey) {
  return _frameBuffer.get(streamKey) || null;
}

/** Get all active stream metadata (for React to know WHICH streams exist) */
export function getActiveStreams() {
  return Array.from(_streamMeta.values());
}

/** Remove a stream from the buffer */
export function removeStream(streamKey) {
  _frameBuffer.delete(streamKey);
  _streamMeta.delete(streamKey);
}

/** Clear all streams */
export function clearAllStreams() {
  _frameBuffer.clear();
  _streamMeta.clear();
}

export const connectLiveSocket = ({ token, role }) => {
  if (!token) {
    return null;
  }

  if (sharedSocket && sharedToken === token && sharedRole === role) {
    return sharedSocket;
  }

  if (sharedSocket) {
    sharedSocket.disconnect();
  }

  sharedToken = token;
  sharedRole = role;
  sharedSocket = io(SOCKET_URL, {
    transports: ["websocket"],  // WebSocket ONLY — skip HTTP polling entirely for zero-latency
    upgrade: false,             // No transport upgrade needed — already on WebSocket
    auth: { token },
    reconnection: true,
    reconnectionAttempts: 8,
    reconnectionDelay: 1000,
  });

  return sharedSocket;
};

export const disconnectLiveSocket = () => {
  if (sharedSocket) {
    sharedSocket.disconnect();
  }
  sharedSocket = null;
  sharedToken = null;
  sharedRole = null;
  clearAllStreams();
};
