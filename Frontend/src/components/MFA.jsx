import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  completeMfa,
  confirmEnvironment,
  confirmMobileDistancing,
  sendOtp,
  uploadId,
  verifyOtp,
} from "../services/api_improved";
import "../styles/MFA.css";

export default function MFA() {
  const navigate = useNavigate();
  const [mobile, setMobile] = useState("");
  const [otpMobile, setOtpMobile] = useState("");
  const [otpSent, setOtpSent] = useState(false);
  const [otpSending, setOtpSending] = useState(false);
  const [enteredOtp, setEnteredOtp] = useState("");
  const [otpVerified, setOtpVerified] = useState(false);
  const [cameraOn, setCameraOn] = useState(false);
  const [idPreview, setIdPreview] = useState(null);
  const [idVerified, setIdVerified] = useState(false);
  const [environmentConfirmed, setEnvironmentConfirmed] = useState(false);
  const [mobileDistance, setMobileDistance] = useState("50");
  const [mobileDistanceVerified, setMobileDistanceVerified] = useState(false);
  const [error, setError] = useState("");

  const videoRef = useRef(null);
  const streamRef = useRef(null);

  useEffect(() => {
    const token = localStorage.getItem("examToken");
    if (!token) {
      setError("Session expired. Please log in again.");
      navigate("/");
    }
  }, [navigate]);

  useEffect(() => {
    if (!cameraOn || !videoRef.current || !streamRef.current) {
      return;
    }

    videoRef.current.srcObject = streamRef.current;
    videoRef.current.onloadedmetadata = () => {
      videoRef.current.play().catch(() => {});
    };
  }, [cameraOn]);

  useEffect(() => {
    return () => {
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((track) => track.stop());
      }
    };
  }, []);

  const handleSendOtp = async () => {
    if (otpSending) {
      return;
    }
    if (mobile.length !== 10) {
      setError("Enter a valid 10-digit mobile number");
      return;
    }

    setOtpSending(true);
    try {
      console.log("[MFA] Sending OTP request", { mobile });
      const result = await sendOtp(mobile);
      console.log("[MFA] sendOtp response", JSON.stringify(result));
      if (!result.ok) {
        setError(result.error || "OTP sending failed");
        return;
      }

      setOtpSent(true);
      setOtpMobile(mobile);
      setError("");
    } finally {
      setOtpSending(false);
    }
  };

  const handleVerifyOtp = async () => {
    if (enteredOtp.length !== 6) {
      setError("Enter a valid 6-digit OTP");
      return;
    }

    const targetMobile = otpMobile || mobile;
    console.log("[MFA] Verifying OTP", { mobile: targetMobile, otpLength: enteredOtp.length });
    const result = await verifyOtp(targetMobile, enteredOtp);
    console.log("[MFA] verifyOtp response", JSON.stringify(result));
    if (!result.ok) {
      setError(result.error || "Invalid OTP");
      return;
    }

    setOtpVerified(true);
    setError("");
  };

  const startCamera = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: true });
      streamRef.current = stream;
      setCameraOn(true);
    } catch {
      setError("Camera permission required");
    }
  };

  const captureId = async () => {
    const video = videoRef.current;
    if (!video || video.videoWidth === 0) {
      return;
    }

    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;

    const context = canvas.getContext("2d");
    context.translate(canvas.width, 0);
    context.scale(-1, 1);
    context.drawImage(video, 0, 0);

    const imageData = canvas.toDataURL("image/png");
    const result = await uploadId(imageData);
    if (!result.ok) {
      setError(result.error || "ID upload failed");
      return;
    }

    setIdPreview(imageData);
    setIdVerified(true);
    setError("");
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
    }
    setCameraOn(false);
  };

  const handleConfirmEnvironment = async () => {
    const result = await confirmEnvironment();
    if (!result.ok) {
      setError(result.error || "Environment confirmation failed");
      return;
    }
    setEnvironmentConfirmed(true);
    setError("");
  };

  const handleConfirmMobileDistance = async () => {
    const distance = Number(mobileDistance || 0);
    const result = await confirmMobileDistancing(distance, 50);
    if (!result.ok) {
      setError(result.error || "Mobile distancing verification failed");
      return;
    }
    setMobileDistanceVerified(true);
    setError("");
  };

  const handleStartExam = async () => {
    if (!(otpVerified && idVerified && environmentConfirmed && mobileDistanceVerified)) {
      setError("Complete all verification steps");
      return;
    }

    const result = await completeMfa();
    if (!result.ok || !result.data?.token) {
      setError(result.error || "Unable to complete MFA verification");
      return;
    }

    localStorage.setItem("examToken", result.data.token);
    navigate("/exam");
  };

  return (
    <div className="mfa-page">
      <div className="mfa-card">
        <h1 className="mfa-title">Multi-Factor Verification</h1>
        <p className="mfa-subtitle">Complete all checks before exam access</p>

        <div className="mfa-steps">
          <div className={`mfa-step ${otpVerified ? "completed" : ""}`}>1. OTP Verification</div>
          <div className={`mfa-step ${idVerified ? "completed" : ""}`}>2. ID Verification</div>
          <div className={`mfa-step ${environmentConfirmed ? "completed" : ""}`}>3. Environment Check</div>
          <div className={`mfa-step ${mobileDistanceVerified ? "completed" : ""}`}>4. Mobile Distancing</div>
        </div>

        <div className="mfa-block">
          <label className="mfa-label">Mobile Number</label>
          <input
            className="mfa-input"
            placeholder="Enter 10-digit number"
            maxLength={10}
            value={mobile}
            disabled={otpSent && !otpVerified}
            onChange={(event) => setMobile(event.target.value.replace(/\D/g, ""))}
          />
          <button className="mfa-secondary-button" onClick={handleSendOtp} disabled={otpSending}>
            {otpSending ? "Sending..." : "Send OTP"}
          </button>
        </div>

        {otpSent && (
          <div className="mfa-block">
            <label className="mfa-label">OTP Code</label>
            <input
              className="mfa-input"
              placeholder="Enter 6-digit OTP"
              maxLength={6}
              value={enteredOtp}
              onChange={(event) => setEnteredOtp(event.target.value.replace(/\D/g, ""))}
            />
            <button className="mfa-secondary-button" onClick={handleVerifyOtp}>
              Verify OTP
            </button>
          </div>
        )}

        {otpVerified && <p className="mfa-success">OTP verified successfully.</p>}

        {otpVerified && !idVerified && (
          <div className="mfa-block">
            {!cameraOn && (
              <button className="mfa-secondary-button" onClick={startCamera}>
                Start Camera
              </button>
            )}
            {cameraOn && (
              <div className="camera-box">
                <video ref={videoRef} autoPlay muted playsInline width="280" className="camera-video" />
                <button className="mfa-secondary-button" onClick={captureId}>
                  Capture ID Card
                </button>
              </div>
            )}
          </div>
        )}

        {idPreview && (
          <div className="preview-box">
            <p>Captured ID Preview</p>
            <img src={idPreview} alt="Captured ID" />
          </div>
        )}

        {idVerified && <p className="mfa-success">ID uploaded and verified.</p>}

        {idVerified && !environmentConfirmed && (
          <div className="environment-box">
            <h3>Environment Declaration</h3>
            <ul>
              <li>Only one person is present</li>
              <li>No phone/books are nearby</li>
              <li>Room is adequately lit</li>
            </ul>
            <button className="mfa-secondary-button" onClick={handleConfirmEnvironment}>
              Confirm Environment
            </button>
          </div>
        )}

        {environmentConfirmed && <p className="mfa-success">Environment confirmed.</p>}

        {environmentConfirmed && !mobileDistanceVerified && (
          <div className="environment-box">
            <h3>Mobile Distancing Check</h3>
            <label className="mfa-label">Mobile Distance (cm)</label>
            <input
              className="mfa-input"
              type="number"
              min="10"
              max="250"
              value={mobileDistance}
              onChange={(event) => setMobileDistance(event.target.value.replace(/[^\d]/g, "").slice(0, 3))}
            />
            <button className="mfa-secondary-button" onClick={handleConfirmMobileDistance}>
              Confirm Mobile Distancing
            </button>
          </div>
        )}

        {mobileDistanceVerified && <p className="mfa-success">Mobile distancing verified.</p>}

        <button className="mfa-button" onClick={handleStartExam}>
          Verify and Start Exam
        </button>

        {error && <p className="mfa-error">{error}</p>}
      </div>
    </div>
  );
}
