import { useNavigate } from "react-router-dom";
import { useState } from "react";
import { FaEye, FaEyeSlash } from "react-icons/fa";
import { loginAdmin, verifyAdminMfa } from "../services/api_improved";
import "../styles/AdminLogin.css";

const validateEmail = (email) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email);

export default function AdminLogin() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [otp, setOtp] = useState("");
  const [challengeToken, setChallengeToken] = useState("");
  const [debugOtp, setDebugOtp] = useState("");
  const [mfaRequired, setMfaRequired] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();

  const finalizeLogin = (payload) => {
    localStorage.setItem("adminToken", payload.token);
    localStorage.setItem("admin", JSON.stringify(payload.user));
    navigate("/admin");
  };

  const handleLogin = async (event) => {
    event.preventDefault();
    setError("");
    setLoading(true);

    try {
      if (!mfaRequired) {
        if (!email.trim()) {
          setError("Email is required");
          return;
        }
        if (!validateEmail(email)) {
          setError("Invalid email format");
          return;
        }
        if (!password) {
          setError("Password is required");
          return;
        }
        if (password.length < 6) {
          setError("Password must be at least 6 characters");
          return;
        }

        const result = await loginAdmin(email, password);
        if (!result.ok) {
          setError(result.error || "Login failed. Please try again.");
          return;
        }

        if (result.data?.mfa_required) {
          setMfaRequired(true);
          setChallengeToken(result.data.challenge_token || "");
          setDebugOtp(result.data.debug_otp || "");
          return;
        }

        if (result.data?.token) {
          finalizeLogin(result.data);
          return;
        }

        setError("Unexpected login response from server.");
        return;
      }

      if (!otp.trim()) {
        setError("MFA code is required");
        return;
      }

      const verifyResult = await verifyAdminMfa(challengeToken, otp, email);
      if (!verifyResult.ok || !verifyResult.data?.token) {
        setError(verifyResult.error || "MFA verification failed.");
        return;
      }

      finalizeLogin(verifyResult.data);
    } catch (e) {
      console.error("Admin login error:", e);
      setError("An unexpected error occurred. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="admin-login-page">
      <div className="admin-login-card">
        <div className="admin-login-header">
          <h2 className="admin-login-title">Admin Login</h2>
          <p className="admin-login-subtitle">
            {mfaRequired ? "MULTI-FACTOR VERIFICATION" : "SYSTEM ADMINISTRATION PORTAL"}
          </p>
        </div>

        <form onSubmit={handleLogin}>
          {!mfaRequired && (
            <>
              <input
                type="email"
                placeholder="Admin Email"
                className="admin-login-input"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                disabled={loading}
                required
              />

              <div className="admin-password-wrapper">
                <input
                  type={showPassword ? "text" : "password"}
                  placeholder="Password"
                  className="admin-login-input"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  disabled={loading}
                  required
                />
                <button
                  className="admin-toggle-password"
                  type="button"
                  onClick={() => setShowPassword((current) => !current)}
                  disabled={loading}
                  aria-label="Toggle password visibility"
                >
                  {showPassword ? <FaEyeSlash /> : <FaEye />}
                </button>
              </div>
            </>
          )}

          {mfaRequired && (
            <>
              <div className="admin-login-note">Enter the 6-digit verification code for this session.</div>
              {debugOtp && (
                <div className="admin-login-note admin-login-note-debug">
                  Development MFA code: <strong>{debugOtp}</strong>
                </div>
              )}
              <input
                type="text"
                inputMode="numeric"
                maxLength={6}
                placeholder="6-digit MFA code"
                className="admin-login-input"
                value={otp}
                onChange={(event) => setOtp(event.target.value.replace(/\D/g, "").slice(0, 6))}
                disabled={loading}
                required
              />
              <button
                className="admin-secondary-button"
                type="button"
                disabled={loading}
                onClick={() => {
                  setMfaRequired(false);
                  setOtp("");
                  setChallengeToken("");
                  setDebugOtp("");
                  setError("");
                }}
              >
                Back to Credentials
              </button>
            </>
          )}

          {error && <p className="admin-login-error">{error}</p>}

          <button className="admin-login-button" type="submit" disabled={loading}>
            {loading ? (mfaRequired ? "Verifying..." : "Logging in...") : (mfaRequired ? "Verify MFA" : "Login")}
          </button>
        </form>

        <p className="admin-login-footer">Secure Exam System - Admin Portal</p>
      </div>
    </div>
  );
}
