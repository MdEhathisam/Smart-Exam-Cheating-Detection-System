import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import {
  FaChartLine,
  FaUsers,
  FaCog,
  FaShieldAlt,
  FaServer,
  FaFileAlt,
  FaSignOutAlt,
  FaBell,
  FaCheckCircle,
  FaExclamationCircle,
  FaTimesCircle,
  FaVideo,
  FaBroom,
} from "react-icons/fa";

import {
  createManagedExam,
  createUser,
  deleteManagedExam,
  deleteQuestionBank,
  deleteUser,
  exportReports,
  getAppeals,
  getAuditLogs,
  getExamMonitoring,
  getIncidents,
  getLmsIntegration,
  getManagedExams,
  getQuestionBanks,
  getReports,
  getRules,
  getSecuritySnapshot,
  getSystemLogs,
  getSystemStatus,
  getUsers,
  resetSecurityHalt,
  resolveAppeal,
  saveLmsIntegration,
  syncExamToLms,
  bulkUserAction,
  resetUserMfa,
  updateManagedExam,
  updateQuestionBank,
  updateRules,
  updateUser,
} from "../services/api_improved";
import { connectLiveSocket, disconnectLiveSocket, removeStream } from "../services/liveSocket";
import QuestionUpload from "./QuestionUpload";
import LiveStreamPlayer from "./LiveStreamPlayer";
import VideoGallery from "./VideoGallery";
import OrphanedVideosCleanup from "./OrphanedVideosCleanup";
import "../styles/AdminDashboard.css";

export default function AdminDashboard() {
  const [activeTab, setActiveTab] = useState("monitoring");
  const [adminData, setAdminData] = useState(null);
  const [exams, setExams] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [loading, setLoading] = useState(false);
  const [showUploadModal, setShowUploadModal] = useState(false);
  const [uploadedQuestionBanks, setUploadedQuestionBanks] = useState([]);
  const [systemStatus, setSystemStatus] = useState(null);
  const [ruleConfig, setRuleConfig] = useState({
    tab_switch_limit: 3,
    multiple_faces_threshold: 1,
    typing_speed_wpm: 150,
    audio_threshold: 7,
  });
  const [dashboardError, setDashboardError] = useState("");
  const [reportData, setReportData] = useState(null);
  const [securityData, setSecurityData] = useState(null);
  const [auditLogs, setAuditLogs] = useState([]);
  const [systemLogs, setSystemLogs] = useState([]);
  const [appeals, setAppeals] = useState([]);
  const [managedUsers, setManagedUsers] = useState([]);
  const [managedExams, setManagedExams] = useState([]);
  const [questionBanks, setQuestionBanks] = useState([]);
  const [liveFeeds, setLiveFeeds] = useState({});
  const [lmsStatus, setLmsStatus] = useState(null);
  const [lmsConfig, setLmsConfig] = useState({
    provider: "moodle",
    base_url: "",
    api_token: "",
    course_id: "",
    assignment_id: "",
    enabled: false,
  });
  const [selectedUserIds, setSelectedUserIds] = useState([]);
  const [userForm, setUserForm] = useState({ name: "", email: "", password: "", phone: "", status: "active" });
  const [examForm, setExamForm] = useState({ user_id: "", exam_name: "", exam_code: "", duration_minutes: 120, status: "pending", total_questions: 0, passing_score: 50, start_time: "", end_time: "", question_randomization: true, auto_submit_on_expiry: true, grace_period_seconds: 30, security_mode: "strict" });
  const navigate = useNavigate();

  useEffect(() => {
    // Load admin data from localStorage without crashing on malformed values
    let admin = null;
    const rawAdmin = localStorage.getItem("admin");
    if (rawAdmin) {
      try {
        admin = JSON.parse(rawAdmin);
      } catch (error) {
        console.warn("Invalid admin payload in localStorage. Resetting.", error);
        localStorage.removeItem("admin");
      }
    }
    setAdminData(admin);

    fetchDashboardData();
    const token = localStorage.getItem("adminToken");
    if (token) {
      console.log("🔌 Connecting admin WebSocket for live streaming...");
      const socket = connectLiveSocket({ token, role: "admin" });

      const subscribeAll = () => {
        console.log("📡 Subscribing to live streams...");
        socket?.emit("admin_subscribe", {});
        socket?.emit("admin_request_snapshot", {});
      };

      socket?.on("connect", () => {
        console.log("✅ Admin WebSocket connected");
        subscribeAll();
      });
      
      socket?.on("socket_ready", (data) => {
        console.log("✅ Socket ready:", data);
        subscribeAll();
      });
      
      socket?.on("proctor_frame", (payload) => {
        setLiveFeeds((current) => {
          if (current[payload.stream_key]) return current;
          return {
            ...current,
            [payload.stream_key]: {
              stream_key: payload.stream_key,
              exam_id: payload.exam_id,
              candidate_id: payload.candidate_id,
              candidate_email: payload.candidate_email,
            }
          };
        });
      });

      socket?.on("proctor_stream_available", (payload) => {
        if (!payload?.stream_key) {
          return;
        }
        setLiveFeeds((current) => ({
          ...current,
          [payload.stream_key]: {
            stream_key: payload.stream_key,
            exam_id: payload.exam_id,
            candidate_id: payload.candidate_id,
            candidate_email: payload.candidate_email,
          },
        }));
      });
      
      socket?.on("proctor_snapshot", (payload) => {
        console.log("📸 Received snapshot with", payload?.streams?.length || 0, "streams");
        const next = {};
        (payload?.streams || []).forEach((stream) => {
          next[stream.stream_key] = {
            stream_key: stream.stream_key,
            exam_id: stream.exam_id,
            candidate_id: stream.candidate_id,
            candidate_email: stream.candidate_email,
          };
        });
        setLiveFeeds(next);
      });
      
      socket?.on("proctor_stream_ended", (payload) => {
        console.log("🛑 Stream ended:", payload.stream_key);
        removeStream(payload.stream_key);
        setLiveFeeds((current) => {
          const updated = { ...current };
          delete updated[payload.stream_key];
          return updated;
        });
      });
      
      socket?.on("stream_error", (payload) => {
        console.error("❌ Stream error:", payload?.error);
        setDashboardError(payload?.error || "Live stream subscription failed.");
      });

      socket?.on("disconnect", () => {
        console.warn("⚠️ Admin WebSocket disconnected");
      });

      // No periodic requests needed - frames stream continuously from candidates
      // Admin receives frames in real-time via 'proctor_frame' event

      return () => {
        socket?.off("proctor_frame");
        socket?.off("proctor_stream_available");
        socket?.off("proctor_snapshot");
        socket?.off("proctor_stream_ended");
        socket?.off("stream_error");
        socket?.off("disconnect");
        disconnectLiveSocket();
      };
    }

    return () => {
      disconnectLiveSocket();
    };
  }, []);

  const loadDemoData = () => {
    setExams([
      {
        id: 1,
        title: "Java Programming Midterm",
        candidates: 45,
        active: 23,
        flagged: 3,
        status: "ongoing",
        startTime: "09:00 AM",
      },
      {
        id: 2,
        title: "Database Design Final",
        candidates: 38,
        active: 0,
        flagged: 2,
        status: "completed",
        startTime: "01:00 PM",
      },
      {
        id: 3,
        title: "Web Development Quiz",
        candidates: 52,
        active: 52,
        flagged: 5,
        status: "ongoing",
        startTime: "02:00 PM",
      },
    ]);

    setAlerts([
      {
        id: 1,
        type: "warning",
        message: "Multiple tab switches detected in Exam ID: 1",
        timestamp: "2 minutes ago",
        severity: "high",
      },
      {
        id: 2,
        type: "info",
        message: "System backup completed successfully",
        timestamp: "15 minutes ago",
        severity: "low",
      },
      {
        id: 3,
        type: "error",
        message: "Video feed interrupted for Candidate ID: 5",
        timestamp: "8 minutes ago",
        severity: "medium",
      },
      {
        id: 4,
        type: "success",
        message: "ID verification completed for 23 candidates",
        timestamp: "35 minutes ago",
        severity: "low",
      },
    ]);
  };

  const mapIncidentsToAlerts = (incidents) =>
    incidents.map((incident) => ({
      id: incident.id,
      message: `${incident.violation_type} detected in Exam ID: ${incident.exam_id}`,
      timestamp: new Date(incident.detected_at).toLocaleString(),
      severity: incident.severity || "medium",
    }));

  const fetchDashboardData = async () => {
    setLoading(true);
    setDashboardError("");

    const [
      examsResult,
      incidentsResult,
      statusResult,
      rulesResult,
      reportsResult,
      securityResult,
      auditResult,
      logsResult,
      appealsResult,
      usersResult,
      managedExamsResult,
      questionBanksResult,
      lmsResult,
    ] = await Promise.all([
      getExamMonitoring(),
      getIncidents(),
      getSystemStatus(),
      getRules(),
      getReports(),
      getSecuritySnapshot(),
      getAuditLogs(),
      getSystemLogs(),
      getAppeals(),
      getUsers(),
      getManagedExams(),
      getQuestionBanks(),
      getLmsIntegration(),
    ]);

    if (examsResult.ok) {
      setExams(examsResult.data?.exams || []);
    }

    if (incidentsResult.ok) {
      setAlerts(mapIncidentsToAlerts(incidentsResult.data?.incidents || []));
    }

    if (statusResult.ok) {
      setSystemStatus(statusResult.data);
    }

    if (rulesResult.ok) {
      setRuleConfig((current) => ({ ...current, ...(rulesResult.data?.rules || {}) }));
    }

    if (reportsResult.ok) {
      setReportData(reportsResult.data?.report || null);
    }

    if (securityResult.ok) {
      setSecurityData(securityResult.data?.security || null);
    }

    if (auditResult.ok) {
      setAuditLogs(auditResult.data?.audit_logs || []);
    }

    if (logsResult.ok) {
      setSystemLogs(logsResult.data?.system_logs || []);
    }

    if (appealsResult.ok) {
      setAppeals(appealsResult.data?.appeals || []);
    }

    if (usersResult.ok) {
      setManagedUsers(usersResult.data?.users || []);
      setExamForm((current) => ({
        ...current,
        user_id: current.user_id || usersResult.data?.users?.[0]?.id || "",
      }));
    }

    if (managedExamsResult.ok) {
      setManagedExams(managedExamsResult.data?.exams || []);
    }

    if (questionBanksResult.ok) {
      const banks = questionBanksResult.data?.question_banks || [];
      setQuestionBanks(banks);
      setUploadedQuestionBanks(banks.map((bank) => ({
        id: bank.id,
        name: bank.name,
        description: bank.description,
        fileName: bank.original_filename,
        size: bank.file_size,
        uploadedAt: bank.created_at,
      })));
    }

    if (lmsResult.ok) {
      const incoming = lmsResult.data?.lms || null;
      setLmsStatus(incoming);
      if (incoming?.config) {
        setLmsConfig((current) => ({ ...current, ...incoming.config, api_token: "" }));
      }
    }

    if (!examsResult.ok || !incidentsResult.ok || !statusResult.ok || !rulesResult.ok) {
      loadDemoData();
      setDashboardError("Backend monitoring endpoints are unavailable. Showing fallback dashboard data.");
    }

    setLoading(false);
  };

  const handleLogout = () => {
    localStorage.removeItem("adminToken");
    localStorage.removeItem("admin");
    navigate("/admin-login");
  };

  const handleRefresh = async () => {
    await fetchDashboardData();
  };

  const handleRuleChange = (key, value) => {
    setRuleConfig((current) => ({ ...current, [key]: Number(value) }));
  };

  const handleSaveRules = async () => {
    setLoading(true);
    const result = await updateRules(ruleConfig);
    if (!result.ok) {
      setDashboardError(result.error || "Failed to save rule configuration.");
      setLoading(false);
      return;
    }

    setDashboardError("");
    setLoading(false);
  };

  const handleQuestionUploadSuccess = (questionBankData) => {
    // Add uploaded question bank to the list
    setUploadedQuestionBanks([
      {
        id: Date.now(),
        ...questionBankData,
        uploadedAt: new Date().toLocaleString(),
      },
      ...uploadedQuestionBanks,
    ]);
    if (questionBankData.questionBank) {
      setQuestionBanks((current) => [questionBankData.questionBank, ...current]);
    }
    setShowUploadModal(false);
  };

  const handleUserFormChange = (key, value) => {
    setUserForm((current) => ({ ...current, [key]: value }));
  };

  const handleExamFormChange = (key, value) => {
    setExamForm((current) => ({ ...current, [key]: value }));
  };

  const handleCreateUser = async () => {
    const result = await createUser(userForm);
    if (!result.ok) {
      setDashboardError(result.error || "Failed to create user.");
      return;
    }
    setUserForm({ name: "", email: "", password: "", phone: "", status: "active" });
    await fetchDashboardData();
  };

  const handleEditUser = async (user) => {
    const name = window.prompt("User name", user.name);
    if (!name) {
      return;
    }
    const email = window.prompt("User email", user.email);
    if (!email) {
      return;
    }
    const phone = window.prompt("Phone", user.phone || "") || "";
    const status = window.prompt("Status", user.status || "active") || user.status;
    const result = await updateUser(user.id, { name, email, phone, status });
    if (!result.ok) {
      setDashboardError(result.error || "Failed to update user.");
      return;
    }
    await fetchDashboardData();
  };

  const handleDeleteUser = async (userId) => {
    const result = await deleteUser(userId);
    if (!result.ok) {
      setDashboardError(result.error || "Failed to delete user.");
      return;
    }
    await fetchDashboardData();
  };

  const handleCreateExam = async () => {
    const payload = {
      ...examForm,
      user_id: Number(examForm.user_id),
      duration_minutes: Number(examForm.duration_minutes),
      total_questions: Number(examForm.total_questions),
      passing_score: Number(examForm.passing_score),
      grace_period_seconds: Number(examForm.grace_period_seconds),
    };
    const result = await createManagedExam(payload);
    if (!result.ok) {
      setDashboardError(result.error || "Failed to create exam.");
      return;
    }
    setExamForm((current) => ({ ...current, exam_name: "", exam_code: "", total_questions: 0, start_time: "", end_time: "" }));
    await fetchDashboardData();
  };

  const handleEditExam = async (exam) => {
    const examName = window.prompt("Exam name", exam.exam_name);
    if (!examName) {
      return;
    }
    const examCode = window.prompt("Exam code", exam.exam_code);
    if (!examCode) {
      return;
    }
    const status = window.prompt("Status", exam.status || "pending") || exam.status;
    const duration = window.prompt("Duration minutes", exam.duration_minutes || 120) || exam.duration_minutes;
    const result = await updateManagedExam(exam.id, {
      exam_name: examName,
      exam_code: examCode,
      status,
      duration_minutes: Number(duration),
    });
    if (!result.ok) {
      setDashboardError(result.error || "Failed to update exam.");
      return;
    }
    await fetchDashboardData();
  };

  const handleDeleteExam = async (examId) => {
    const result = await deleteManagedExam(examId);
    if (!result.ok) {
      setDashboardError(result.error || "Failed to delete exam.");
      return;
    }
    await fetchDashboardData();
  };

  const handleToggleQuestionBank = async (bank) => {
    const result = await updateQuestionBank(bank.id, { is_active: !bank.is_active });
    if (!result.ok) {
      setDashboardError(result.error || "Failed to update question bank.");
      return;
    }
    await fetchDashboardData();
  };

  const handleDeleteQuestionBank = async (bankId) => {
    const result = await deleteQuestionBank(bankId);
    if (!result.ok) {
      setDashboardError(result.error || "Failed to delete question bank.");
      return;
    }
    await fetchDashboardData();
  };

  const toggleUserSelection = (userId) => {
    setSelectedUserIds((current) =>
      current.includes(userId) ? current.filter((id) => id !== userId) : [...current, userId]
    );
  };

  const handleResetUserMfa = async (userId) => {
    const result = await resetUserMfa(userId);
    if (!result.ok) {
      setDashboardError(result.error || "Failed to reset candidate MFA.");
      return;
    }
    setDashboardError("");
  };

  const handleBulkUserAction = async (action) => {
    if (!selectedUserIds.length) {
      setDashboardError("Select at least one candidate for bulk action.");
      return;
    }
    const result = await bulkUserAction(action, selectedUserIds);
    if (!result.ok) {
      setDashboardError(result.error || "Bulk action failed.");
      return;
    }
    setSelectedUserIds([]);
    setDashboardError("");
    await fetchDashboardData();
  };

  const handleLmsConfigChange = (key, value) => {
    setLmsConfig((current) => ({ ...current, [key]: value }));
  };

  const handleSaveLms = async () => {
    const result = await saveLmsIntegration(lmsConfig);
    if (!result.ok) {
      setDashboardError(result.error || "Failed to save LMS integration.");
      return;
    }
    setLmsStatus(result.data?.lms || null);
    setDashboardError("");
  };

  const handleSyncToLms = async (examId) => {
    const result = await syncExamToLms(examId);
    if (!result.ok) {
      setDashboardError(result.error || "Failed to sync exam to LMS.");
      return;
    }
    setDashboardError("");
  };

  const handleExportReport = async (format = "json") => {
    const result = await exportReports(format);
    if (!result.ok) {
      setDashboardError(result.error || "Failed to export report.");
      return;
    }

    const payload = result.data?.content;
    const mimeType = result.data?.mime_type || (format === "csv" ? "text/csv" : format === "pdf" ? "application/pdf" : "application/json");
    const filename = result.data?.filename || `secd-report.${format}`;
    let blob;

    if (result.data?.encoding === "base64") {
      const binary = window.atob(payload || "");
      const bytes = new Uint8Array(binary.length);
      for (let index = 0; index < binary.length; index += 1) {
        bytes[index] = binary.charCodeAt(index);
      }
      blob = new Blob([bytes], { type: mimeType });
    } else {
      const serialized = typeof payload === "string" ? payload : JSON.stringify(payload, null, 2);
      blob = new Blob([serialized], { type: mimeType });
    }

    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename;
    anchor.click();
    URL.revokeObjectURL(url);
  };

  const handleResetSecurityHalt = async () => {
    const result = await resetSecurityHalt();
    if (!result.ok) {
      setDashboardError(result.error || "Failed to reset halted security state.");
      return;
    }

    await fetchDashboardData();
  };

  const handleResolveAppeal = async (appealId, decision) => {
    const result = await resolveAppeal(appealId, decision, `Marked as ${decision} by admin dashboard.`);
    if (!result.ok) {
      setDashboardError(result.error || "Failed to resolve appeal.");
      return;
    }

    await fetchDashboardData();
  };

  return (
    <div className="admin-dashboard">
      {/* Header */}
      <header className="admin-header">
        <div className="admin-header-left">
          <h1 className="admin-logo">SECD Admin Panel</h1>
          <p className="admin-subtitle">Smart Exam Cheating Detection System</p>
        </div>
        <div className="admin-header-right">
          <span className="admin-user">
            {adminData?.name || "Administrator"}
          </span>
          <button
            className="admin-logout-btn"
            onClick={handleLogout}
            title="Logout"
          >
            <FaSignOutAlt /> Logout
          </button>
        </div>
      </header>

      <div className="admin-main">
        {/* Navigation Tabs */}
        <nav className="admin-nav">
          <button
            className={`nav-item ${activeTab === "monitoring" ? "active" : ""}`}
            onClick={() => setActiveTab("monitoring")}
          >
            <FaChartLine /> Exam Monitoring
          </button>
          <button
            className={`nav-item ${activeTab === "users" ? "active" : ""}`}
            onClick={() => setActiveTab("users")}
          >
            <FaUsers /> User Management
          </button>
          <button
            className={`nav-item ${activeTab === "config" ? "active" : ""}`}
            onClick={() => setActiveTab("config")}
          >
            <FaCog /> Rule Configuration
          </button>
          <button
            className={`nav-item ${activeTab === "analytics" ? "active" : ""}`}
            onClick={() => setActiveTab("analytics")}
          >
            <FaFileAlt /> Analytics & Reports
          </button>
          <button
            className={`nav-item ${activeTab === "system" ? "active" : ""}`}
            onClick={() => setActiveTab("system")}
          >
            <FaServer /> System Health
          </button>
          <button
            className={`nav-item ${activeTab === "security" ? "active" : ""}`}
            onClick={() => setActiveTab("security")}
          >
            <FaShieldAlt /> Security & Audit
          </button>
          <button
            className={`nav-item ${activeTab === "videos" ? "active" : ""}`}
            onClick={() => setActiveTab("videos")}
          >
            <FaVideo /> Videos
          </button>
          <button
            className={`nav-item ${activeTab === "cleanup" ? "active" : ""}`}
            onClick={() => setActiveTab("cleanup")}
          >
            <FaBroom /> Database Cleanup
          </button>
        </nav>

        {/* Content Area */}
        <div className="admin-content">
          {/* Real-Time Exam Monitoring */}
          {activeTab === "monitoring" && (
            <section className="admin-section-content">
              <div className="section-header">
                <h2>Real-Time Exam Monitoring Dashboard</h2>
                <button
                  className="refresh-btn"
                  onClick={handleRefresh}
                  disabled={loading}
                >
                  {loading ? "Refreshing..." : "Refresh"}
                </button>
              </div>

              {dashboardError && <p className="panel-description">{dashboardError}</p>}

              {/* Alerts Panel */}
              <div className="alerts-panel">
                <h3>
                  <FaBell /> Recent Alerts ({alerts.length})
                </h3>
                <div className="alerts-list">
                  {alerts.map((alert) => (
                    <div
                      key={alert.id}
                      className={`alert-item alert-${alert.severity}`}
                    >
                      <div className="alert-icon">
                        {alert.severity === "high" && <FaExclamationCircle />}
                        {alert.severity === "medium" && <FaExclamationCircle />}
                        {alert.severity === "low" && <FaCheckCircle />}
                      </div>
                      <div className="alert-content">
                        <p className="alert-message">{alert.message}</p>
                        <small className="alert-timestamp">
                          {alert.timestamp}
                        </small>
                      </div>
                      <span className={`severity-badge ${alert.severity}`}>
                        {alert.severity.toUpperCase()}
                      </span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="alerts-panel">
                <h3>Live Proctor Streams ({Object.keys(liveFeeds).length})</h3>
                <div className="exams-grid">
                  {Object.values(liveFeeds).slice(0, 8).map((feed) => (
                    <div key={feed.stream_key} className="exam-card exam-ongoing">
                      <div className="exam-header">
                        <h4>Exam {feed.exam_id} - {feed.candidate_email || `Candidate #${feed.candidate_id}`}</h4>
                        <span className="status-badge ongoing" style={{
                          animation: "pulse 0.8s ease-in-out infinite",
                          boxShadow: "0 0 12px rgba(46, 204, 113, 0.6)",
                          background: "#27ae60"
                        }}>LIVE</span>
                      </div>
                      <div style={{ marginBottom: "0.75rem" }}>
                        <LiveStreamPlayer streamKey={feed.stream_key} />
                      </div>
                      <div className="exam-stats">
                        <div className="stat">
                          <span className="label">Candidate:</span>
                          <span className="value">{feed.candidate_email || `#${feed.candidate_id}`}</span>
                        </div>
                        <div className="stat">
                          <span className="label">Stream:</span>
                          <span className="value" style={{ color: "#2ecc71", fontWeight: "bold" }}>Real-time</span>
                        </div>
                      </div>
                    </div>
                  ))}
                  {Object.keys(liveFeeds).length === 0 && (
                    <div style={{
                      padding: "2rem",
                      textAlign: "center",
                      backgroundColor: "#ecf0f1",
                      borderRadius: "8px",
                      color: "#7f8c8d"
                    }}>
                      <p style={{ fontSize: "1.2rem", marginBottom: "0.5rem" }}>📹 No Active Streams</p>
                      <p style={{ fontSize: "0.9rem" }}>Instant video streams will appear here when candidates start their exams.</p>
                      <p style={{ fontSize: "0.8rem", marginTop: "0.5rem", fontStyle: "italic" }}>⚡ Maximum speed monitoring (30 FPS, ~33ms delay, full resolution)</p>
                    </div>
                  )}
                </div>
              </div>

              {/* Ongoing Exams */}
              <div className="exams-panel">
                <h3>Ongoing Exams</h3>
                <div className="exams-grid">
                  {exams.map((exam) => (
                    <div
                      key={exam.id}
                      className={`exam-card exam-${exam.status}`}
                    >
                      <div className="exam-header">
                        <h4>{exam.title}</h4>
                        <span className={`status-badge ${exam.status}`}>
                          {exam.status.toUpperCase()}
                        </span>
                      </div>
                      <div className="exam-stats">
                        <div className="stat">
                          <span className="label">Total Candidates:</span>
                          <span className="value">{exam.candidates}</span>
                        </div>
                        <div className="stat">
                          <span className="label">Active Now:</span>
                          <span className="value active">{exam.active}</span>
                        </div>
                        <div className="stat">
                          <span className="label">Flagged:</span>
                          <span className="value flagged">{exam.flagged}</span>
                        </div>
                      </div>
                      <div className="exam-footer">
                        <small>Started: {exam.startTime}</small>
                        <button className="view-btn">View Details</button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </section>
          )}

          {/* User & Exam Management */}
          {activeTab === "users" && (
            <section className="admin-section-content">
              <div className="section-header">
                <h2>User and Exam Management</h2>
                <button className="add-btn">+ Add New</button>
              </div>

              {/* Uploaded Question Banks Display */}
              {uploadedQuestionBanks.length > 0 && (
                <div className="uploaded-banks-section">
                  <h3>Recently Uploaded Question Banks</h3>
                  <div className="banks-list">
                    {uploadedQuestionBanks.map((bank) => (
                      <div key={bank.id} className="bank-item">
                        <div className="bank-info">
                          <strong>{bank.name}</strong>
                          {bank.description && <p>{bank.description}</p>}
                          <small>
                            {bank.fileName} • {(bank.size / 1024).toFixed(2)} KB • Uploaded: {bank.uploadedAt}
                          </small>
                        </div>
                        <div className="bank-actions">
                          <button className="bank-action-btn">View</button>
                          <button className="bank-action-btn">Delete</button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div className="management-container">
                <div className="management-panel">
                  <h3>Candidate Management</h3>
                  <p className="panel-description">
                    Create, edit, and delete candidate profiles stored in MySQL.
                  </p>
                  <div className="rule-item">
                    <input className="setting-select" placeholder="Full name" value={userForm.name} onChange={(event) => handleUserFormChange("name", event.target.value)} />
                    <input className="setting-select" placeholder="Email" value={userForm.email} onChange={(event) => handleUserFormChange("email", event.target.value)} />
                    <input className="setting-select" placeholder="Password" type="password" value={userForm.password} onChange={(event) => handleUserFormChange("password", event.target.value)} />
                    <input className="setting-select" placeholder="Phone" value={userForm.phone} onChange={(event) => handleUserFormChange("phone", event.target.value)} />
                    <select className="setting-select" value={userForm.status} onChange={(event) => handleUserFormChange("status", event.target.value)}>
                      <option value="active">Active</option>
                      <option value="inactive">Inactive</option>
                      <option value="suspended">Suspended</option>
                    </select>
                    <button className="action-btn" onClick={handleCreateUser}>Create Candidate</button>
                  </div>
                  <div className="rule-item">
                    <button className="action-btn" onClick={() => handleBulkUserAction("activate")}>Bulk Activate</button>
                    <button className="action-btn" onClick={() => handleBulkUserAction("deactivate")}>Bulk Deactivate</button>
                    <button className="action-btn" onClick={() => handleBulkUserAction("delete")}>Bulk Delete</button>
                  </div>
                  <div className="banks-list">
                    {managedUsers.map((user) => (
                      <div key={user.id} className="bank-item">
                        <div className="bank-info">
                          <label className="security-feature">
                            <input
                              type="checkbox"
                              checked={selectedUserIds.includes(user.id)}
                              onChange={() => toggleUserSelection(user.id)}
                            /> Select
                          </label>
                          <strong>{user.name}</strong>
                          <p>{user.email}</p>
                          <small>{user.status} {user.phone ? `• ${user.phone}` : ""}</small>
                        </div>
                        <div className="bank-actions">
                          <button className="bank-action-btn" onClick={() => handleEditUser(user)}>Edit</button>
                          <button className="bank-action-btn" onClick={() => handleResetUserMfa(user.id)}>Reset MFA</button>
                          <button className="bank-action-btn" onClick={() => handleDeleteUser(user.id)}>Delete</button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="management-panel">
                  <h3>Exam Schedule Management</h3>
                  <p className="panel-description">
                    Create, update, and remove real exam records.
                  </p>
                  <div className="rule-item">
                    <select className="setting-select" value={examForm.user_id} onChange={(event) => handleExamFormChange("user_id", event.target.value)}>
                      <option value="">Select candidate</option>
                      {managedUsers.map((user) => (
                        <option key={user.id} value={user.id}>{user.name} ({user.email})</option>
                      ))}
                    </select>
                    <input className="setting-select" placeholder="Exam name" value={examForm.exam_name} onChange={(event) => handleExamFormChange("exam_name", event.target.value)} />
                    <input className="setting-select" placeholder="Exam code" value={examForm.exam_code} onChange={(event) => handleExamFormChange("exam_code", event.target.value)} />
                    <input className="setting-select" placeholder="Duration minutes" type="number" value={examForm.duration_minutes} onChange={(event) => handleExamFormChange("duration_minutes", event.target.value)} />
                    <input className="setting-select" placeholder="Start time (YYYY-MM-DD HH:MM:SS)" value={examForm.start_time} onChange={(event) => handleExamFormChange("start_time", event.target.value)} />
                    <input className="setting-select" placeholder="End time (YYYY-MM-DD HH:MM:SS)" value={examForm.end_time} onChange={(event) => handleExamFormChange("end_time", event.target.value)} />
                    <input className="setting-select" placeholder="Total questions" type="number" value={examForm.total_questions} onChange={(event) => handleExamFormChange("total_questions", event.target.value)} />
                    <input className="setting-select" placeholder="Passing score" type="number" value={examForm.passing_score} onChange={(event) => handleExamFormChange("passing_score", event.target.value)} />
                    <input className="setting-select" placeholder="Grace period seconds" type="number" value={examForm.grace_period_seconds} onChange={(event) => handleExamFormChange("grace_period_seconds", event.target.value)} />
                    <select className="setting-select" value={examForm.security_mode} onChange={(event) => handleExamFormChange("security_mode", event.target.value)}>
                      <option value="strict">Strict</option>
                      <option value="review">Review</option>
                    </select>
                    <select className="setting-select" value={examForm.status} onChange={(event) => handleExamFormChange("status", event.target.value)}>
                      <option value="pending">Pending</option>
                      <option value="in_progress">In Progress</option>
                      <option value="submitted">Submitted</option>
                      <option value="flagged">Flagged</option>
                      <option value="cancelled">Cancelled</option>
                    </select>
                    <label className="security-feature"><input type="checkbox" checked={examForm.question_randomization} onChange={(event) => handleExamFormChange("question_randomization", event.target.checked)} /> Randomize question order</label>
                    <label className="security-feature"><input type="checkbox" checked={examForm.auto_submit_on_expiry} onChange={(event) => handleExamFormChange("auto_submit_on_expiry", event.target.checked)} /> Auto-submit on expiry</label>
                    <button className="action-btn" onClick={handleCreateExam}>Create Exam</button>
                  </div>
                  <div className="banks-list">
                    {managedExams.map((exam) => (
                      <div key={exam.id} className="bank-item">
                        <div className="bank-info">
                          <strong>{exam.exam_name}</strong>
                          <p>{exam.exam_code}</p>
                          <small>{exam.status} • {exam.duration_minutes} minutes • Violations: {exam.violation_count}</small>
                        </div>
                        <div className="bank-actions">
                          <button className="bank-action-btn" onClick={() => handleEditExam(exam)}>Edit</button>
                          <button className="bank-action-btn" onClick={() => handleDeleteExam(exam.id)}>Delete</button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="management-panel">
                  <h3>Question Bank Management</h3>
                  <p className="panel-description">
                    Upload, activate, deactivate, and delete secured question banks.
                  </p>
                  <button 
                    className="action-btn"
                    onClick={() => setShowUploadModal(true)}
                  >
                    Upload Question Bank
                  </button>
                  <div className="banks-list">
                    {questionBanks.map((bank) => (
                      <div key={bank.id} className="bank-item">
                        <div className="bank-info">
                          <strong>{bank.name}</strong>
                          <p>{bank.original_filename}</p>
                          <small>{bank.is_active ? "Active" : "Inactive"} • {(Number(bank.file_size || 0) / 1024).toFixed(2)} KB</small>
                        </div>
                        <div className="bank-actions">
                          <button className="bank-action-btn" onClick={() => handleToggleQuestionBank(bank)}>{bank.is_active ? "Disable" : "Enable"}</button>
                          <button className="bank-action-btn" onClick={() => handleDeleteQuestionBank(bank.id)}>Delete</button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </section>
          )}

          {/* Rule & Threshold Configuration */}
          {activeTab === "config" && (
            <section className="admin-section-content">
              <div className="section-header">
                <h2>Rule and Threshold Configuration</h2>
                <button className="reset-btn">Reset to Defaults</button>
              </div>

              <div className="config-container">
                <div className="config-panel">
                  <h3>Detection Rules</h3>
                  <div className="rule-item">
                    <label>
                      <input type="checkbox" defaultChecked /> Tab Switch
                      Detection
                    </label>
                    <input
                      type="range"
                      min="1"
                      max="10"
                      value={ruleConfig.tab_switch_limit}
                      onChange={(event) => handleRuleChange("tab_switch_limit", event.target.value)}
                      className="rule-slider"
                    />
                    <span className="threshold-value">Threshold: {ruleConfig.tab_switch_limit}/10</span>
                  </div>
                  <div className="rule-item">
                    <label>
                      <input type="checkbox" defaultChecked /> Multiple Faces
                      Detection
                    </label>
                    <input
                      type="range"
                      min="1"
                      max="10"
                      value={ruleConfig.multiple_faces_threshold}
                      onChange={(event) => handleRuleChange("multiple_faces_threshold", event.target.value)}
                      className="rule-slider"
                    />
                    <span className="threshold-value">Threshold: {ruleConfig.multiple_faces_threshold}/10</span>
                  </div>
                  <div className="rule-item">
                    <label>
                      <input type="checkbox" defaultChecked /> Keystroke
                      Anomaly Detection
                    </label>
                    <input
                      type="range"
                      min="100"
                      max="220"
                      value={ruleConfig.typing_speed_wpm}
                      onChange={(event) => handleRuleChange("typing_speed_wpm", event.target.value)}
                      className="rule-slider"
                    />
                    <span className="threshold-value">Threshold: {ruleConfig.typing_speed_wpm} WPM</span>
                  </div>
                  <div className="rule-item">
                    <label>
                      <input type="checkbox" defaultChecked /> Audio/Voice
                      Monitoring
                    </label>
                    <input
                      type="range"
                      min="1"
                      max="10"
                      value={ruleConfig.audio_threshold}
                      onChange={(event) => handleRuleChange("audio_threshold", event.target.value)}
                      className="rule-slider"
                    />
                    <span className="threshold-value">Threshold: {ruleConfig.audio_threshold}/10</span>
                  </div>
                </div>

                <div className="config-panel">
                  <h3>Advanced Settings</h3>
                  <div className="setting-group">
                    <label>False Positive Tolerance:</label>
                    <select className="setting-select">
                      <option>Strict (2% FP rate)</option>
                      <option>Moderate (5% FP rate)</option>
                      <option>Lenient (8% FP rate)</option>
                    </select>
                  </div>
                  <div className="setting-group">
                    <label>Alert Escalation Level:</label>
                    <select className="setting-select">
                      <option>Immediate</option>
                      <option>After 2 Incidents</option>
                      <option>After 3 Incidents</option>
                    </select>
                  </div>
                  <div className="setting-group">
                    <label>Video Feed Quality:</label>
                    <select className="setting-select">
                      <option>HD 720p</option>
                      <option>Full HD 1080p</option>
                      <option>Standard 480p</option>
                    </select>
                  </div>
                  <div className="setting-group">
                    <label>Record Session Data:</label>
                    <input type="checkbox" defaultChecked /> Enable Recording
                  </div>
                </div>

                <button className="save-config-btn" onClick={handleSaveRules} disabled={loading}>
                  {loading ? "Saving..." : "Save Configuration"}
                </button>
              </div>
            </section>
          )}

          {/* Analytics & Reports */}
          {activeTab === "analytics" && (
            <section className="admin-section-content">
              <div className="section-header">
                <h2>Analytics and Reports</h2>
                <button className="export-btn" onClick={() => handleExportReport("json")}>Export JSON</button>
              </div>

              <div className="analytics-container">
                <div className="analytics-card">
                  <h3>Exam Integrity Metrics</h3>
                  <div className="metric">
                    <span>Total Exams Conducted:</span>
                    <strong>{reportData?.summary?.total_exams ?? exams.length}</strong>
                  </div>
                  <div className="metric">
                    <span>Submitted Exams:</span>
                    <strong>{reportData?.summary?.submitted_exams ?? 0}</strong>
                  </div>
                  <div className="metric">
                    <span>Cheating Detection Rate:</span>
                    <strong>{reportData?.summary?.incident_rate ?? 0}%</strong>
                  </div>
                  <div className="metric">
                    <span>False Positive Rate:</span>
                    <strong>{reportData?.summary?.false_positive_rate ?? 0}%</strong>
                  </div>
                </div>

                <div className="analytics-card">
                  <h3>Incident Report (Last 30 Days)</h3>
                  {Object.entries(reportData?.incidents_by_type || {}).map(([key, value]) => (
                    <div className="metric" key={key}>
                      <span>{key.replaceAll("_", " ")}:</span>
                      <strong>{value}</strong>
                    </div>
                  ))}
                </div>

                <div className="analytics-card">
                  <h3>Appeals and Compliance</h3>
                  <div className="metric">
                    <span>Total Appeals:</span>
                    <strong>{reportData?.summary?.total_appeals ?? 0}</strong>
                  </div>
                  <div className="metric">
                    <span>Pending Appeals:</span>
                    <strong>{reportData?.summary?.pending_appeals ?? 0}</strong>
                  </div>
                  <div className="metric">
                    <span>Integrity Status:</span>
                    <strong>{securityData?.integrity?.status || systemStatus?.integrity_status || "unknown"}</strong>
                  </div>
                  <div className="metric">
                    <span>LMS Integration:</span>
                    <strong>{reportData?.integrations?.lms?.connected ? "Connected" : "Not Connected"}</strong>
                  </div>
                </div>

                <div className="report-options">
                  <h3>Generate Custom Reports</h3>
                  <div className="report-filters">
                    <select>
                      <option>Select Date Range</option>
                      <option>Last 7 Days</option>
                      <option>Last 30 Days</option>
                      <option>Last 90 Days</option>
                    </select>
                    <select>
                      <option>Select Report Type</option>
                      <option>Exam Integrity</option>
                      <option>Incident Analysis</option>
                      <option>Performance</option>
                      <option>Compliance Audit</option>
                    </select>
                    <button className="generate-btn" onClick={() => handleExportReport("csv")}>Generate CSV</button>
                    <button className="generate-btn" onClick={() => handleExportReport("pdf")}>Generate PDF</button>
                  </div>
                  <div className="audit-log compact-list">
                    {appeals.slice(0, 4).map((appeal) => (
                      <div className="audit-entry" key={appeal.id}>
                        <div className="audit-time">Exam {appeal.exam_id}</div>
                        <div className="audit-action">
                          Incident #{appeal.incident_id}: {appeal.reason}
                        </div>
                        <div className="audit-ip">Status: {appeal.status}</div>
                        {appeal.status === "pending" && (
                          <div className="inline-actions">
                            <button className="bank-action-btn" onClick={() => handleResolveAppeal(appeal.id, "approved")}>Approve</button>
                            <button className="bank-action-btn" onClick={() => handleResolveAppeal(appeal.id, "rejected")}>Reject</button>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>

                <div className="analytics-card">
                  <h3>LMS Integration</h3>
                  <div className="metric">
                    <span>Connection:</span>
                    <strong>{lmsStatus?.connected ? "Connected" : "Disconnected"}</strong>
                  </div>
                  <div className="metric">
                    <span>Provider:</span>
                    <strong>{lmsStatus?.provider || lmsConfig.provider}</strong>
                  </div>
                  <div className="setting-group">
                    <label>Provider</label>
                    <select className="setting-select" value={lmsConfig.provider} onChange={(event) => handleLmsConfigChange("provider", event.target.value)}>
                      <option value="moodle">Moodle</option>
                      <option value="canvas">Canvas</option>
                    </select>
                  </div>
                  <div className="setting-group">
                    <label>Base URL</label>
                    <input className="setting-select" value={lmsConfig.base_url || ""} onChange={(event) => handleLmsConfigChange("base_url", event.target.value)} />
                  </div>
                  <div className="setting-group">
                    <label>API Token</label>
                    <input className="setting-select" type="password" value={lmsConfig.api_token || ""} onChange={(event) => handleLmsConfigChange("api_token", event.target.value)} placeholder="Leave blank to keep existing token" />
                  </div>
                  <div className="setting-group">
                    <label>Course ID</label>
                    <input className="setting-select" value={lmsConfig.course_id || ""} onChange={(event) => handleLmsConfigChange("course_id", event.target.value)} />
                  </div>
                  <div className="setting-group">
                    <label>Assignment ID</label>
                    <input className="setting-select" value={lmsConfig.assignment_id || ""} onChange={(event) => handleLmsConfigChange("assignment_id", event.target.value)} />
                  </div>
                  <div className="setting-group">
                    <label>
                      <input type="checkbox" checked={Boolean(lmsConfig.enabled)} onChange={(event) => handleLmsConfigChange("enabled", event.target.checked)} /> Enable LMS Sync
                    </label>
                  </div>
                  <button className="generate-btn" onClick={handleSaveLms}>Save LMS Config</button>
                  <div className="audit-log compact-list">
                    {managedExams.slice(0, 4).map((exam) => (
                      <div className="audit-entry" key={exam.id}>
                        <div className="audit-time">{exam.exam_code}</div>
                        <div className="audit-action">{exam.exam_name}</div>
                        <div className="inline-actions">
                          <button className="bank-action-btn" onClick={() => handleSyncToLms(exam.id)}>Sync to LMS</button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </section>
          )}

          {/* System Health & Logs */}
          {activeTab === "system" && (
            <section className="admin-section-content">
              <div className="section-header">
                <h2>System Health and Logs</h2>
              </div>

              <div className="system-health-container">
                <div className="health-panel">
                  <h3>Service Status</h3>
                  <div className="service-item">
                    <span>Backend API Server</span>
                    <span className="status-indicator operational">
                      â— {systemStatus?.backend || "Operational"}
                    </span>
                  </div>
                  <div className="service-item">
                    <span>Database Server</span>
                    <span className="status-indicator operational">
                      â— {systemStatus?.database || "Operational"}
                    </span>
                  </div>
                  <div className="service-item">
                    <span>Video Processing Service</span>
                    <span className="status-indicator operational">
                      â— Operational
                    </span>
                  </div>
                  <div className="service-item">
                    <span>Authentication Service</span>
                    <span className="status-indicator operational">
                      â— Operational
                    </span>
                  </div>
                </div>

                <div className="health-panel">
                  <h3>Server Resources</h3>
                  <div className="resource">
                    <label>CPU Usage:</label>
                    <div className="progress-bar">
                      <div
                        className="progress"
                        style={{ width: "42%" }}
                      ></div>
                    </div>
                    <span>42%</span>
                  </div>
                  <div className="resource">
                    <label>Memory Usage:</label>
                    <div className="progress-bar">
                      <div
                        className="progress"
                        style={{ width: "68%" }}
                      ></div>
                    </div>
                    <span>68%</span>
                  </div>
                  <div className="resource">
                    <label>Disk Usage:</label>
                    <div className="progress-bar">
                      <div
                        className="progress"
                        style={{ width: "55%" }}
                      ></div>
                    </div>
                    <span>55%</span>
                  </div>
                  <div className="resource">
                    <label>Network Bandwidth:</label>
                    <div className="progress-bar">
                      <div
                        className="progress"
                        style={{ width: "31%" }}
                      ></div>
                    </div>
                    <span>31%</span>
                  </div>
                </div>

                <div className="health-panel">
                  <h3>Recent System Logs</h3>
                  <div className="logs-list">
                    {(systemLogs.length ? systemLogs : alerts.slice(0, 4)).map((alert) => (
                      <div key={alert.id} className="log-entry">
                        <time>{alert.created_at || alert.timestamp}</time>
                        <span className={`log-level ${(alert.level || alert.severity) === "high" ? "warning" : "info"}`}>
                          {(alert.level || alert.severity || "info").toUpperCase()}
                        </span>
                        <span>{alert.message}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </section>
          )}

          {/* Security & Audit */}
          {activeTab === "security" && (
            <section className="admin-section-content">
              <div className="section-header">
                <h2>Security Controls and Audit Logs</h2>
              </div>

              <div className="security-container">
                <div className="security-panel">
                  <h3>Access Control Management</h3>
                  <div className="access-item">
                    <label>Role-Based Access Control (RBAC)</label>
                    <p className="description">
                      Enforce granular permissions by role
                    </p>
                    <div className="roles-list">
                      <div className="role">
                        <strong>Super Admin:</strong> Full system access
                      </div>
                      <div className="role">
                        <strong>Exam Proctor:</strong> Monitor exams, review
                        incidents
                      </div>
                      <div className="role">
                        <strong>Report Manager:</strong> View analytics and
                        reports
                      </div>
                      <div className="role">
                        <strong>Auditor:</strong> Access audit logs only
                      </div>
                    </div>
                  </div>
                </div>

                <div className="security-panel">
                  <h3>Session and Data Security</h3>
                  <div className="security-feature">
                    <input type="checkbox" defaultChecked /> Automatic Session
                    Timeout (15 min)
                  </div>
                  <div className="security-feature">
                    <input type="checkbox" defaultChecked /> Encrypted Data
                    Storage (AES-256)
                  </div>
                  <div className="security-feature">
                    <input type="checkbox" defaultChecked /> HTTPS/TLS
                    Enforcement
                  </div>
                  <div className="security-feature">
                    <input type="checkbox" checked readOnly /> Multi-Factor
                    Authentication (MFA)
                  </div>
                  <div className="security-feature">
                    <input type="checkbox" defaultChecked /> IP Whitelist
                    Protection
                  </div>
                  <button className="security-action-btn">
                    Configure Security Settings
                  </button>
                  <button className="security-action-btn" onClick={handleResetSecurityHalt}>
                    Reset Halted State
                  </button>
                </div>

                <div className="security-panel">
                  <h3>Audit Trail (Recent Activities)</h3>
                  <div className="audit-log">
                    {auditLogs.slice(0, 6).map((entry) => (
                      <div className="audit-entry" key={entry.id}>
                        <div className="audit-time">{entry.created_at}</div>
                        <div className="audit-action">
                          <strong>{entry.actor}</strong> {entry.action}
                        </div>
                        <div className="audit-ip">{entry.entity_type} #{entry.entity_id || "-"}</div>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="security-panel">
                  <h3>Compliance Status</h3>
                  <div className="compliance-item">
                    <span>GDPR Compliance:</span>
                    <strong className="compliant">{securityData?.gdpr_compliance ? "âœ“ Compliant" : "Review Needed"}</strong>
                  </div>
                  <div className="compliance-item">
                    <span>Data Privacy Standards:</span>
                    <strong className="compliant">{securityData?.encryption || "configured"}</strong>
                  </div>
                  <div className="compliance-item">
                    <span>System Integrity Checks:</span>
                    <strong className="compliant">{securityData?.integrity?.status || "unknown"}</strong>
                  </div>
                  <div className="compliance-item">
                    <span>Runtime Halt State:</span>
                    <strong>{securityData?.halted ? "Halted" : "Operational"}</strong>
                  </div>
                  <div className="compliance-item">
                    <span>Halt Reason:</span>
                    <strong>{securityData?.halt_reason || "None"}</strong>
                  </div>
                  <div className="compliance-item">
                    <span>Last Security Audit:</span>
                    <strong>{securityData?.integrity?.checked_at || "Not available"}</strong>
                  </div>
                </div>
              </div>
            </section>
          )}

          {/* Recorded Videos Management */}
          {activeTab === "videos" && (
            <VideoGallery adminToken={adminData?.token || localStorage.getItem("adminToken")} />
          )}

          {/* Database Cleanup */}
          {activeTab === "cleanup" && (
            <OrphanedVideosCleanup />
          )}
        </div>
      </div>

      {/* Question Upload Modal */}
      {showUploadModal && (
        <QuestionUpload
          onClose={() => setShowUploadModal(false)}
          onSuccess={handleQuestionUploadSuccess}
        />
      )}
    </div>
  );
}


