import { useEffect, useRef, useState } from "react";

import { connectLiveSocket, PROCTOR_RTC_CONFIG } from "../services/liveSocket";

export default function LiveStreamPlayer({ streamKey }) {
  const videoRef = useRef(null);
  const peerRef = useRef(null);
  const sourceSidRef = useRef(null);
  const [status, setStatus] = useState("connecting");

  useEffect(() => {
    const token = localStorage.getItem("adminToken");
    const socket = connectLiveSocket({ token, role: "admin" });
    if (!socket) {
      setStatus("disconnected");
      return undefined;
    }

    const peer = new RTCPeerConnection(PROCTOR_RTC_CONFIG);
    peerRef.current = peer;

    const watchStream = () => {
      setStatus("connecting");
      socket.emit("admin_watch_stream", { stream_key: streamKey });
    };

    peer.ontrack = (event) => {
      const [stream] = event.streams || [];
      if (videoRef.current && stream) {
        videoRef.current.srcObject = stream;
        setStatus("live");
      }
    };

    peer.onicecandidate = (event) => {
      if (!event.candidate || !sourceSidRef.current) {
        return;
      }
      socket.emit("admin_webrtc_ice", {
        stream_key: streamKey,
        source_sid: sourceSidRef.current,
        candidate: event.candidate,
      });
    };

    peer.onconnectionstatechange = () => {
      const nextState = peer.connectionState;
      if (nextState === "connected") {
        setStatus("live");
      } else if (["failed", "disconnected", "closed"].includes(nextState)) {
        setStatus("reconnecting");
      }
    };

    const handleOffer = async (payload) => {
      if (payload?.stream_key !== streamKey || !payload?.sdp) {
        return;
      }

      try {
        sourceSidRef.current = payload.source_sid;
        await peer.setRemoteDescription(new RTCSessionDescription(payload.sdp));
        const answer = await peer.createAnswer();
        await peer.setLocalDescription(answer);
        socket.emit("admin_webrtc_answer", {
          stream_key: streamKey,
          source_sid: payload.source_sid,
          sdp: answer,
        });
      } catch (error) {
        console.error("Failed to handle WebRTC offer", error);
        setStatus("error");
      }
    };

    const handleIce = async (payload) => {
      if (payload?.stream_key !== streamKey || !payload?.candidate) {
        return;
      }

      try {
        await peer.addIceCandidate(new RTCIceCandidate(payload.candidate));
      } catch (error) {
        console.error("Failed to add remote ICE candidate", error);
      }
    };

    const handleStreamEnded = (payload) => {
      if (payload?.stream_key !== streamKey) {
        return;
      }
      if (videoRef.current) {
        videoRef.current.srcObject = null;
      }
      setStatus("ended");
    };

    socket.on("connect", watchStream);
    socket.on("candidate_webrtc_offer", handleOffer);
    socket.on("candidate_webrtc_ice", handleIce);
    socket.on("proctor_stream_ended", handleStreamEnded);

    if (socket.connected) {
      watchStream();
    }

    const retryIntervalId = window.setInterval(() => {
      if (peer.connectionState !== "connected") {
        watchStream();
      }
    }, 2000);

    return () => {
      window.clearInterval(retryIntervalId);
      socket.off("connect", watchStream);
      socket.off("candidate_webrtc_offer", handleOffer);
      socket.off("candidate_webrtc_ice", handleIce);
      socket.off("proctor_stream_ended", handleStreamEnded);
      socket.emit("admin_stop_watch_stream", {
        stream_key: streamKey,
        source_sid: sourceSidRef.current,
      });
      if (videoRef.current?.srcObject) {
        videoRef.current.srcObject = null;
      }
      peer.close();
      peerRef.current = null;
      sourceSidRef.current = null;
    };
  }, [streamKey]);

  return (
    <div style={{ position: "relative" }}>
      <video
        ref={videoRef}
        autoPlay
        playsInline
        muted
        style={{
          width: "100%",
          height: "auto",
          borderRadius: "8px",
          border: "2px solid #27ae60",
          minHeight: "240px",
          maxHeight: "480px",
          objectFit: "cover",
          backgroundColor: "#111",
          display: "block",
          transform: "scaleX(-1)",
        }}
      />
      <div style={{
        position: "absolute",
        top: "8px",
        right: "8px",
        background: "rgba(0,0,0,0.75)",
        color: status === "live" ? "#2ecc71" : "#f1c40f",
        padding: "3px 8px",
        borderRadius: "4px",
        fontSize: "0.7rem",
        fontWeight: "bold",
        border: "1px solid rgba(255,255,255,0.15)",
        pointerEvents: "none",
      }}>
        {status === "live" ? "LIVE" : status.toUpperCase()}
      </div>
    </div>
  );
}