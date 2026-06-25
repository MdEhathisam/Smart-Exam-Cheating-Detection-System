import { BrowserRouter, Routes, Route } from "react-router-dom";
import Login from "./components/Login";
import MFA from "./components/MFA";
import Exam from "./components/Exam";
import AdminLogin from "./components/AdminLogin";
import AdminDashboard from "./components/AdminDashboard";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Login />} />
        <Route path="/mfa" element={<MFA />} />
        <Route path="/exam" element={<Exam />} />
        <Route path="/admin-login" element={<AdminLogin />} />
        <Route path="/admin" element={<AdminDashboard />} />
      </Routes>
    </BrowserRouter>
  );
}
