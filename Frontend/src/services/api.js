const BASE = "http://localhost:5000/api";

export const sendOtp = (mobile) =>
  fetch(`${BASE}/auth/send-otp`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mobile })
  });

export const verifyOtp = (mobile, otp) =>
  fetch(`${BASE}/auth/verify-otp`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mobile, otp })
  });

export const uploadId = (image) =>
  fetch(`${BASE}/auth/upload-id`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ image })
  });

export const submitExam = (answers) =>
  fetch(`${BASE}/exam/submit`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ answers })
  });
