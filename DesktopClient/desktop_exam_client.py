import hashlib
import hmac
import json
import os
import platform
import socket
import tkinter as tk
from tkinter import messagebox
import time

import psutil
import requests

API_BASE = os.getenv("SECD_API_BASE", "http://localhost:5000/api")
EXAM_ID = int(os.getenv("SECD_EXAM_ID", "1"))
CANDIDATE_ID = int(os.getenv("SECD_CANDIDATE_ID", "1"))
DESKTOP_AGENT_SECRET = os.getenv("DESKTOP_AGENT_SECRET", "desktop-agent-secret")
SUSPICIOUS_PROCESSES = {
    "obs64.exe",
    "obs.exe",
    "anydesk.exe",
    "teamviewer.exe",
    "zoom.exe",
    "teams.exe",
    "discord.exe",
    "slack.exe",
    "chrome_remote_desktop_host.exe",
}

WINDOWS_SYSTEM_ALLOWLIST = {
    "system",
    "system idle process",
    "wininit.exe",
    "services.exe",
    "lsass.exe",
    "svchost.exe",
    "csrss.exe",
    "smss.exe",
    "winlogon.exe",
    "dwm.exe",
    "explorer.exe",
    "spoolsv.exe",
    "runtimebroker.exe",
    "searchindexer.exe",
    "audiodg.exe",
    "fontdrvhost.exe",
    "sihost.exe",
}

WINDOWS_DEFAULT_ALLOWLIST = {
    "python.exe",
    "pythonw.exe",
}


class SecureExamApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Secure Exam System")
        self.root.attributes("-fullscreen", True)
        self.root.attributes("-topmost", True)
        self.root.protocol("WM_DELETE_WINDOW", self.disable_close)
        self.root.bind("<FocusOut>", self.on_focus_out)

        self.violations = 0
        self.network_signature = self._capture_network_signature()
        self.device_signature = self._capture_device_signature()
        self.flagged_processes = set()
        self.lockdown_mode = "best_effort"
        self.allow_processes = self._build_allow_processes()

        tk.Label(root, text="Hybrid Secure Examination", font=("Segoe UI", 26, "bold")).pack(pady=20)

        self.violation_label = tk.Label(
            root,
            text="Violations Detected: 0",
            font=("Segoe UI", 14),
            fg="red",
        )
        self.violation_label.pack()

        self.status_label = tk.Label(
            root,
            text="Desktop monitoring active: focus, apps, removable devices, and network changes.",
            font=("Segoe UI", 11),
            fg="#334155",
            wraplength=960,
            justify="left",
        )
        self.status_label.pack(pady=8)

        tk.Label(root, text="Q1. What is Artificial Intelligence?", font=("Segoe UI", 16)).pack(pady=10)

        self.answer_box = tk.Text(root, height=8, width=80, font=("Segoe UI", 12))
        self.answer_box.pack(pady=10)
        self.answer_box.configure(state="disabled")

        tk.Button(
            root,
            text="Submit Exam",
            font=("Segoe UI", 14),
            bg="#2563eb",
            fg="white",
            command=self.submit_exam,
        ).pack(pady=20)

        self._send_telemetry("DEVICE_CHANGE", {"count": 0, "source": "desktop-client-startup"})
        self._enforce_lockdown_startup()
        self.root.after(5000, self.monitor_environment)

    def disable_close(self):
        messagebox.showwarning("Warning", "Closing exam is not allowed!")

    def _send_telemetry(self, event_type, metrics):
        payload = {
            "exam_id": EXAM_ID,
            "candidate_id": CANDIDATE_ID,
            "signals": [
                {
                    "event_type": event_type,
                    "metrics": metrics,
                }
            ],
        }
        payload_text = json.dumps(payload, separators=(",", ":"), ensure_ascii=True)
        timestamp = str(int(time.time()))
        signature_message = f"{timestamp}.{payload_text}".encode("utf-8")
        signature = hmac.new(
            DESKTOP_AGENT_SECRET.encode("utf-8"),
            signature_message,
            hashlib.sha256,
        ).hexdigest()

        try:
            requests.post(
                f"{API_BASE}/exam/desktop-attestation",
                data=payload_text,
                headers={
                    "Content-Type": "application/json",
                    "X-Desktop-Agent-Signature": signature,
                    "X-Desktop-Agent-Timestamp": timestamp,
                },
                timeout=5,
            )
        except requests.RequestException:
            self.status_label.config(text=f"Unable to send {event_type} telemetry to backend.")

    def _increment_violation(self, reason):
        self.violations += 1
        self.violation_label.config(text=f"Violations Detected: {self.violations}")
        self.status_label.config(text=reason)

        if self.violations >= 3:
            self._send_telemetry("MANUAL_FLAG", {"reason": "Desktop client auto-terminated after repeated violations."})
            messagebox.showerror("Exam Terminated", "Too many violations. Exam closed.")
            self.root.destroy()

    def _capture_network_signature(self):
        signature = []
        for interface, addresses in psutil.net_if_addrs().items():
            ip_values = sorted(addr.address for addr in addresses if addr.family in {socket.AF_INET, socket.AF_INET6})
            if ip_values:
                signature.append((interface, tuple(ip_values)))
        return tuple(sorted(signature))

    def _capture_device_signature(self):
        removable = []
        for partition in psutil.disk_partitions(all=False):
            options = partition.opts.lower()
            if "removable" in options or partition.device.lower().startswith(("e:", "f:", "g:", "h:")):
                removable.append((partition.device, partition.mountpoint))
        return tuple(sorted(removable))

    def _detect_suspicious_processes(self):
        detected = set()
        for process in psutil.process_iter(["name"]):
            try:
                name = (process.info.get("name") or "").lower()
                if name in SUSPICIOUS_PROCESSES:
                    detected.add(name)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return detected

    def on_focus_out(self, _event):
        self._increment_violation("Application switching detected. Return to the exam window immediately.")
        self._send_telemetry("TAB_SWITCH", {"count": self.violations, "source": "desktop-client"})

    def _build_allow_processes(self):
        allowlist = set(WINDOWS_DEFAULT_ALLOWLIST)
        env_allowlist = os.getenv("SECD_ALLOW_PROCESSES", "")
        if env_allowlist:
            allowlist.update(name.strip().lower() for name in env_allowlist.split(",") if name.strip())
        try:
            allowlist.add(psutil.Process(os.getpid()).name().lower())
        except psutil.Error:
            pass
        return allowlist

    def _enforce_lockdown_startup(self):
        if platform.system().lower() == "windows":
            self.lockdown_mode = "windows_strong"
            self._apply_windows_shortcut_blocking()
            self._close_unapproved_apps_windows(reason="startup")
        else:
            self.lockdown_mode = "best_effort"
            self.status_label.config(
                text=(
                    "Best-effort lockdown active on this OS. Full app closing is not supported. "
                    "Please avoid switching apps during the exam."
                )
            )
        self._send_telemetry("LOCKDOWN_MODE", {"mode": self.lockdown_mode})

    def _apply_windows_shortcut_blocking(self):
        def block_alt_shortcuts(event):
            if event.state & 0x0008 and event.keysym in {"Tab", "F4", "Escape"}:
                return "break"
            return None

        self.root.bind_all("<Alt-KeyPress>", block_alt_shortcuts)
        self.root.bind_all("<Alt-F4>", lambda _event: "break")
        self.root.bind_all("<Control-Escape>", lambda _event: "break")

    def _close_unapproved_apps_windows(self, reason="periodic"):
        closed = []
        for process in psutil.process_iter(["pid", "name"]):
            try:
                if process.pid == os.getpid():
                    continue
                name = (process.info.get("name") or "").lower()
                if not name:
                    continue
                if name in WINDOWS_SYSTEM_ALLOWLIST:
                    continue
                if name in self.allow_processes:
                    continue
                process.terminate()
                closed.append(name)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        if closed:
            unique_closed = sorted(set(closed))
            self._send_telemetry(
                "APP_CLOSE_ATTEMPT",
                {"reason": reason, "processes": unique_closed, "source": "desktop-client"},
            )
            self.status_label.config(
                text=f"Closed non-allowed applications: {', '.join(unique_closed)}"
            )

    def monitor_environment(self):
        if self.lockdown_mode == "windows_strong":
            self._close_unapproved_apps_windows(reason="monitor")

        current_network = self._capture_network_signature()
        if current_network != self.network_signature:
            self.network_signature = current_network
            self._increment_violation("Network interface change detected during the exam.")
            self._send_telemetry("NETWORK_CHANGE", {"count": self.violations, "source": "desktop-client"})

        current_devices = self._capture_device_signature()
        if current_devices != self.device_signature:
            self.device_signature = current_devices
            self._increment_violation("Removable storage or device change detected during the exam.")
            self._send_telemetry("DEVICE_CHANGE", {"count": self.violations, "devices": list(current_devices)})

        detected_processes = self._detect_suspicious_processes()
        new_processes = detected_processes - self.flagged_processes
        if new_processes:
            self.flagged_processes = detected_processes
            self._increment_violation(f"Suspicious applications detected: {', '.join(sorted(new_processes))}")
            self._send_telemetry("SCREEN_SHARE_ATTEMPT", {"processes": sorted(new_processes), "source": "desktop-client"})

        self.root.after(5000, self.monitor_environment)

    def submit_exam(self):
        answer = self.answer_box.get("1.0", tk.END).strip()
        if not answer:
            messagebox.showerror("Error", "Please enter an answer")
            return

        payload = {
            "exam_id": EXAM_ID,
            "candidate_id": CANDIDATE_ID,
            "answers": {101: answer},
            "violations": self.violations,
        }
        payload_text = json.dumps(payload, separators=(",", ":"), ensure_ascii=True)
        timestamp = str(int(time.time()))
        signature_message = f"{timestamp}.{payload_text}".encode("utf-8")
        signature = hmac.new(
            DESKTOP_AGENT_SECRET.encode("utf-8"),
            signature_message,
            hashlib.sha256,
        ).hexdigest()

        try:
            response = requests.post(
                f"{API_BASE}/exam/desktop-submit",
                data=payload_text,
                headers={
                    "Content-Type": "application/json",
                    "X-Desktop-Agent-Signature": signature,
                    "X-Desktop-Agent-Timestamp": timestamp,
                },
                timeout=10,
            )
            if response.status_code == 200:
                self._send_telemetry("MANUAL_FLAG", {"reason": "Desktop client submitted exam successfully."})
                messagebox.showinfo("Success", "Exam submitted successfully!")
                self.root.destroy()
            else:
                payload = response.json() if response.headers.get("content-type", "").startswith("application/json") else {}
                messagebox.showerror("Error", payload.get("error") or "Submission failed")
        except requests.RequestException:
            messagebox.showerror("Server Error", "Backend not reachable!")


if __name__ == "__main__":
    root = tk.Tk()
    app = SecureExamApp(root)
    root.mainloop()
