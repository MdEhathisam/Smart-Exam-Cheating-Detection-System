/*
Frontend API Service Layer
Provides centralized API communication with error handling
*/

const isLocalRuntime = typeof window !== "undefined" && ["localhost", "127.0.0.1"].includes(window.location.hostname);
const configuredApiUrl = import.meta.env.VITE_API_URL;
const BASE_URL = isLocalRuntime ? "http://localhost:5000/api" : (configuredApiUrl || "http://localhost:5000/api");

if (typeof window !== "undefined") {
  console.info("[API] Base URL:", BASE_URL);
}

const getTokenForEndpoint = (endpoint) => {
  if (endpoint.startsWith("/admin")) {
    return localStorage.getItem("adminToken");
  }

  return localStorage.getItem("examToken");
};

/**
 * Generic fetch wrapper with error handling
 */
const apiCall = async (endpoint, options = {}) => {
  const defaultHeaders = {
    "Content-Type": "application/json",
  };

  // Add authorization token if available
  const token = getTokenForEndpoint(endpoint);
  if (token) {
    defaultHeaders["Authorization"] = `Bearer ${token}`;
  }

  const mergedHeaders = {
    ...defaultHeaders,
    ...(options.headers || {}),
  };

  const config = {
    ...options,
    headers: mergedHeaders,
  };

  try {
    const response = await fetch(`${BASE_URL}${endpoint}`, config);
    
    // Handle non-JSON responses
    let data = null;
    const contentType = response.headers.get("content-type");
    if (contentType && contentType.includes("application/json")) {
      data = await response.json();
    }

    if (!response.ok) {
      throw new Error(data?.error || `HTTP ${response.status}`);
    }

    return { ok: true, status: response.status, data };
  } catch (error) {
    console.error(`API Error: ${endpoint}`, error);
    return { ok: false, status: 0, error: error.message };
  }
};

/**
 * Authentication APIs
 */
export const registerUser = (name, email, password, confirmPassword) =>
  apiCall("/auth/register", {
    method: "POST",
    body: JSON.stringify({ name, email, password, confirm_password: confirmPassword }),
  });

export const loginUser = (email, password) =>
  apiCall("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });

export const verifyToken = () =>
  apiCall("/auth/verify-token", {
    method: "GET",
  });

export const logoutUser = () =>
  apiCall("/auth/logout", {
    method: "POST",
  });

export const loginAdmin = (email, password) =>
  apiCall("/admin/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });

export const verifyAdminMfa = (challengeToken, otp, email = "") =>
  apiCall("/admin/verify-mfa", {
    method: "POST",
    body: JSON.stringify({ challenge_token: challengeToken, otp, email }),
  });

/**
 * OTP APIs
 */
export const sendOtp = (mobile) =>
  apiCall("/auth/send-otp", {
    method: "POST",
    body: JSON.stringify({ mobile }),
  });

export const verifyOtp = (mobile, otp) =>
  apiCall("/auth/verify-otp", {
    method: "POST",
    body: JSON.stringify({ mobile, otp }),
  });

export const getMfaStatus = () =>
  apiCall("/auth/mfa-status", {
    method: "GET",
  });

export const confirmEnvironment = () =>
  apiCall("/auth/mfa/environment-confirm", {
    method: "POST",
  });

export const confirmMobileDistancing = (distanceCm, minDistanceCm = 50) =>
  apiCall("/auth/mfa/mobile-distancing", {
    method: "POST",
    body: JSON.stringify({ distance_cm: distanceCm, min_distance_cm: minDistanceCm }),
  });

export const uploadCheckVideo = (videoBlob, checkType, distanceCm = null) => {
  const formData = new FormData();
  formData.append("video", videoBlob, `${checkType}_check.webm`);
  formData.append("check_type", checkType);
  if (distanceCm !== null) {
    formData.append("distance_cm", distanceCm);
  }

  const token = localStorage.getItem("examToken");
  if (!token) {
    console.error("❌ No exam token found");
    return Promise.resolve({ ok: false, error: "Session expired. Please log in again." });
  }

  const headers = {
    "Authorization": `Bearer ${token}`
  };

  console.log(`📤 Uploading ${checkType} video (${(videoBlob.size / 1024 / 1024).toFixed(2)}MB)...`);

  return fetch(`http://localhost:5000/api/mfa/upload-check-video`, {
    method: "POST",
    headers,
    body: formData,
  })
    .then((response) => {
      console.log(`📨 Response status: ${response.status} ${response.statusText}`);
      
      if (!response.ok) {
        return response.json().then((data) => {
          const error = data?.error || `Upload failed: ${response.statusText}`;
          console.error("❌ Upload error:", error);
          throw new Error(error);
        }).catch((parseErr) => {
          console.error("❌ Could not parse error response:", parseErr);
          throw new Error(`Upload failed: ${response.statusText}`);
        });
      }

      return response.json().then((data) => {
        console.log("✅ Upload successful:", data);
        return { ok: true, data };
      });
    })
    .catch((error) => {
      const errorMsg = error?.message || error?.toString() || "Unknown error";
      console.error("❌ uploadCheckVideo failed:", errorMsg);
      return { ok: false, error: errorMsg };
    });
};

export const completeMfa = () =>
  apiCall("/auth/mfa/complete", {
    method: "POST",
  });

/**
 * ID Upload APIs
 */
export const uploadId = (image) =>
  apiCall("/auth/upload-id", {
    method: "POST",
    body: JSON.stringify({ image }),
  });

/**
 * Exam APIs
 */
export const getExamQuestions = async (examId) => {
  console.log(`[DEBUG] getExamQuestions called for examId: ${examId}`);
  const result = await apiCall(`/exam/questions/${examId}`, {
    method: "GET",
  });
  console.log(`[DEBUG] getExamQuestions response:`, result);
  if (result.ok && result.data) {
    console.log(`[DEBUG] Questions count: ${result.data.questions?.length || 0}`);
    if (result.data.questions && result.data.questions.length > 0) {
      console.log(`[DEBUG] First question: ${result.data.questions[0].question_text?.substring(0, 60)}...`);
    }
  }
  return result;
};

export const getCurrentExam = async () => {
  console.log(`[DEBUG] getCurrentExam called`);
  const result = await apiCall("/exam/current", {
    method: "GET",
  });
  console.log(`[DEBUG] getCurrentExam response:`, result);
  if (result.ok && result.data?.exam) {
    console.log(`[DEBUG] Current exam ID: ${result.data.exam.id}, Name: ${result.data.exam.exam_name}`);
  }
  return result;
};

export const recordViolation = (examId, violationType, description = "") =>
  apiCall("/exam/violation", {
    method: "POST",
    body: JSON.stringify({ exam_id: examId, violation_type: violationType, description }),
  });

export const submitExam = (examId, answers, violations = 0, extra = {}) =>
  apiCall("/exam/submit", {
    method: "POST",
    body: JSON.stringify({ exam_id: examId, answers, violations, ...extra }),
  });

export const autoSubmitExam = (examId) =>
  apiCall("/exam/submit", {
    method: "POST",
    body: JSON.stringify({ exam_id: examId, auto: true }),
  });

export const sendTelemetry = (examId, eventType, metrics = {}, candidateId = 1) =>
  apiCall("/exam/telemetry", {
    method: "POST",
    body: JSON.stringify({ exam_id: examId, event_type: eventType, metrics, candidate_id: candidateId }),
  });

export const getCandidateAppeals = (examId = null) =>
  apiCall(`/exam/appeals${examId ? `?exam_id=${examId}` : ""}`, {
    method: "GET",
  });

export const createAppeal = (examId, incidentId, reason, candidateId = 1) =>
  apiCall("/exam/appeals", {
    method: "POST",
    body: JSON.stringify({ exam_id: examId, incident_id: incidentId, reason, candidate_id: candidateId }),
  });

/**
 * Admin APIs
 */
export const getExamMonitoring = () =>
  apiCall("/admin/exams", {
    method: "GET",
  });

export const getManagedExams = () =>
  apiCall("/admin/exams/manage", {
    method: "GET",
  });

export const createManagedExam = (payload) =>
  apiCall("/admin/exams/manage", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const updateManagedExam = (examId, payload) =>
  apiCall(`/admin/exams/manage/${examId}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });

export const deleteManagedExam = (examId) =>
  apiCall(`/admin/exams/manage/${examId}`, {
    method: "DELETE",
  });

export const getIncidents = (examId = null) =>
  apiCall(`/admin/incidents${examId ? `?exam_id=${examId}` : ""}`, {
    method: "GET",
  });

export const getSystemStatus = () =>
  apiCall("/admin/status", {
    method: "GET",
  });

export const getRules = () =>
  apiCall("/admin/rules", {
    method: "GET",
  });

export const updateRules = (rules) =>
  apiCall("/admin/rules", {
    method: "PUT",
    body: JSON.stringify({ rules }),
  });

export const getUsers = () =>
  apiCall("/admin/users", {
    method: "GET",
  });

export const createUser = (payload) =>
  apiCall("/admin/users", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const updateUser = (userId, payload) =>
  apiCall(`/admin/users/${userId}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });

export const deleteUser = (userId) =>
  apiCall(`/admin/users/${userId}`, {
    method: "DELETE",
  });

export const resetUserMfa = (userId) =>
  apiCall(`/admin/users/${userId}/reset-mfa`, {
    method: "POST",
  });

export const bulkUserAction = (action, userIds) =>
  apiCall("/admin/users/bulk", {
    method: "POST",
    body: JSON.stringify({ action, user_ids: userIds }),
  });

export const getQuestionBanks = () =>
  apiCall("/admin/question-banks", {
    method: "GET",
  });

export const updateQuestionBank = (questionBankId, payload) =>
  apiCall(`/admin/question-banks/${questionBankId}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });

export const deleteQuestionBank = (questionBankId) =>
  apiCall(`/admin/question-banks/${questionBankId}`, {
    method: "DELETE",
  });

export const getReports = () =>
  apiCall("/admin/reports", {
    method: "GET",
  });

export const exportReports = (format = "json") =>
  apiCall(`/admin/reports/export?format=${format}`, {
    method: "GET",
  });

export const getSecuritySnapshot = () =>
  apiCall("/admin/security", {
    method: "GET",
  });

export const resetSecurityHalt = () =>
  apiCall("/admin/security/reset-halt", {
    method: "POST",
  });

export const getAuditLogs = () =>
  apiCall("/admin/audit-logs", {
    method: "GET",
  });

export const getSystemLogs = () =>
  apiCall("/admin/system-logs", {
    method: "GET",
  });

export const getLmsIntegration = () =>
  apiCall("/admin/integrations/lms", {
    method: "GET",
  });

export const saveLmsIntegration = (payload) =>
  apiCall("/admin/integrations/lms", {
    method: "PUT",
    body: JSON.stringify(payload),
  });

export const syncExamToLms = (examId) =>
  apiCall(`/admin/integrations/lms/sync/${examId}`, {
    method: "POST",
  });

export const getAppeals = (examId = null, status = "") => {
  const params = new URLSearchParams();
  if (examId) {
    params.set("exam_id", examId);
  }
  if (status) {
    params.set("status", status);
  }
  const query = params.toString();

  return apiCall(`/admin/appeals${query ? `?${query}` : ""}`, {
    method: "GET",
  });
};

export const resolveAppeal = (appealId, decision, notes) =>
  apiCall(`/admin/appeals/${appealId}/resolve`, {
    method: "POST",
    body: JSON.stringify({ decision, notes }),
  });

export const uploadQuestionBank = async (file, metadata = {}) => {
  const token = localStorage.getItem("adminToken") || localStorage.getItem("examToken");
  const formData = new FormData();
  formData.append("file", file);
  Object.entries(metadata).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      formData.append(key, value);
    }
  });

  try {
    const response = await fetch(`${BASE_URL}/admin/upload-question-bank`, {
      method: "POST",
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: formData,
    });

    let data = null;
    const contentType = response.headers.get("content-type");
    if (contentType && contentType.includes("application/json")) {
      data = await response.json();
    }

    if (!response.ok) {
      throw new Error(data?.error || `HTTP ${response.status}`);
    }

    return { ok: true, status: response.status, data };
  } catch (error) {
    console.error("API Error: /admin/upload-question-bank", error);
    return { ok: false, status: 0, error: error.message };
  }
};

export const publishQuestionsToUsers = async (userEmails, questions) => {
  const token = localStorage.getItem("adminToken");
  
  try {
    console.log("Starting question publish request with:", { userEmails, questionCount: questions.length });
    
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 30000); // 30 second timeout
    
    const response = await fetch(`${BASE_URL}/admin/publish-questions-to-users`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(token && { Authorization: `Bearer ${token}` })
      },
      body: JSON.stringify({
        user_emails: userEmails,
        questions: questions
      }),
      signal: controller.signal
    });

    clearTimeout(timeoutId);
    
    console.log("Publish response status:", response.status);

    let data = null;
    const contentType = response.headers.get("content-type");
    if (contentType && contentType.includes("application/json")) {
      data = await response.json();
      console.log("Publish response data:", data);
    }

    if (!response.ok) {
      throw new Error(data?.error || `HTTP ${response.status}`);
    }

    return { ok: true, status: response.status, data };
  } catch (error) {
    console.error("API Error: /admin/publish-questions-to-users", error);
    if (error.name === 'AbortError') {
      return { ok: false, status: 0, error: "Request timeout - backend server may be unresponsive" };
    }
    return { ok: false, status: 0, error: error.message };
  }
};
