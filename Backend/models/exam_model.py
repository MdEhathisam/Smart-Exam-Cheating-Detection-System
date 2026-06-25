import csv
import base64
import hashlib
import io
import json
import os
import random
import uuid
from datetime import datetime, timedelta, timezone

from flask import current_app
from werkzeug.security import generate_password_hash
try:
    import psutil
except Exception:
    psutil = None

from database_improved import DatabaseConnection
from models.user_model import list_users
from utils.lms_service import LMSService
from utils.behavior_engine import get_behavior_analyzer
from utils.pdf_export import build_pdf_report
from utils.rule_engine import evaluate_event
from utils.secure_store import encrypt_bytes, decrypt_bytes


def _iso_now():
    return datetime.now(timezone.utc).isoformat()


def _json_dump(value):
    return json.dumps(value or {})


def _json_load(value, fallback=None):
    if value in (None, ""):
        return {} if fallback is None else fallback
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return {} if fallback is None else fallback


def _parse_datetime(value):
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)


class ExamState:
    def __init__(self):
        self.default_rules = {
            "tab_switch_limit": {
                "name": "Tab Switch Limit",
                "description": "Maximum allowed tab switches before auto-flagging.",
                "value": 3,
                "severity": "high",
            },
            "audio_threshold": {
                "name": "Audio Threshold",
                "description": "Audio spike level that triggers a review.",
                "value": 7,
                "severity": "medium",
            },
            "multiple_faces_threshold": {
                "name": "Multiple Faces Threshold",
                "description": "Maximum permitted faces in frame.",
                "value": 1,
                "severity": "critical",
            },
            "typing_speed_wpm": {
                "name": "Typing Speed Threshold",
                "description": "Words per minute threshold for anomaly detection.",
                "value": 150,
                "severity": "low",
            },
            "movement_threshold": {
                "name": "Movement Threshold",
                "description": "Movement score threshold for posture and mouse alerts.",
                "value": 5,
                "severity": "medium",
            },
            "clipboard_events_limit": {
                "name": "Clipboard Events Limit",
                "description": "Maximum clipboard events before escalation.",
                "value": 2,
                "severity": "medium",
            },
            "fullscreen_exit_limit": {
                "name": "Fullscreen Exit Limit",
                "description": "Maximum fullscreen exits permitted.",
                "value": 2,
                "severity": "high",
            },
            "network_change_limit": {
                "name": "Network Change Limit",
                "description": "Maximum network changes before escalation.",
                "value": 2,
                "severity": "high",
            },
            "device_change_limit": {
                "name": "Device Change Limit",
                "description": "Maximum device changes before escalation.",
                "value": 1,
                "severity": "high",
            },
            "eye_closure_seconds": {
                "name": "Eye Closure Threshold",
                "description": "Duration of eye closure before review.",
                "value": 5,
                "severity": "medium",
            },
            "gaze_away_seconds": {
                "name": "Gaze Away Threshold",
                "description": "Duration away from screen before review.",
                "value": 8,
                "severity": "medium",
            },
            "distance_ratio_min": {
                "name": "Distance Ratio Minimum",
                "description": "Minimum acceptable on-camera face ratio.",
                "value": 0.05,
                "severity": "medium",
            },
            "distance_ratio_max": {
                "name": "Distance Ratio Maximum",
                "description": "Maximum acceptable on-camera face ratio.",
                "value": 0.45,
                "severity": "medium",
            },
            "overall_violation_limit": {
                "name": "Overall Violation Limit",
                "description": "Total triggered violations before automatic submission.",
                "value": 3,
                "severity": "critical",
            },
        }
        self.integrations = {
            "lms": {"connected": False, "provider": "unconfigured", "last_sync": None},
            "email": {"connected": False, "provider": "smtp", "last_sync": None},
            "load_balancer": {"enabled": False, "strategy": "round_robin"},
        }
        self.monitored_files = [
            os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "app.py")),
            os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "routes", "auth_routes.py")),
            os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "routes", "admin_routes.py")),
            os.path.abspath(os.path.join(os.path.dirname(__file__), "exam_model.py")),
        ]
        self.integrity_baseline = self._capture_integrity_baseline()
        self.initialized = False

    def initialize_storage(self):
        if self.initialized:
            return

        DatabaseConnection.execute_script(
            [
                """
                CREATE TABLE IF NOT EXISTS telemetry_events (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    exam_id INT NOT NULL,
                    candidate_id INT NOT NULL,
                    event_type VARCHAR(100) NOT NULL,
                    metrics JSON,
                    evaluation JSON,
                    captured_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    INDEX idx_exam_id (exam_id),
                    INDEX idx_event_type (event_type),
                    INDEX idx_captured_at (captured_at)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """,
                """
                CREATE TABLE IF NOT EXISTS incident_appeals (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    incident_id INT NOT NULL,
                    exam_id INT NOT NULL,
                    candidate_id INT NOT NULL,
                    reason TEXT NOT NULL,
                    status VARCHAR(50) DEFAULT 'pending',
                    resolution_notes TEXT,
                    submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    resolved_at TIMESTAMP NULL,
                    INDEX idx_incident_id (incident_id),
                    INDEX idx_exam_id (exam_id),
                    INDEX idx_status (status)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """,
                """
                CREATE TABLE IF NOT EXISTS question_banks (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    name VARCHAR(255) NOT NULL,
                    description TEXT,
                    original_filename VARCHAR(255) NOT NULL,
                    stored_filename VARCHAR(255) NOT NULL,
                    file_size BIGINT DEFAULT 0,
                    mime_type VARCHAR(120),
                    uploaded_by INT NULL,
                    access_window_start TIMESTAMP NULL,
                    access_window_end TIMESTAMP NULL,
                    is_active BOOLEAN DEFAULT TRUE,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    INDEX idx_uploaded_by (uploaded_by),
                    INDEX idx_is_active (is_active)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """,
                """
                CREATE TABLE IF NOT EXISTS question_bank_access_logs (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    question_bank_id INT NULL,
                    exam_id INT NULL,
                    accessed_by INT NULL,
                    access_type VARCHAR(100) DEFAULT 'read',
                    outside_window BOOLEAN DEFAULT FALSE,
                    details JSON,
                    accessed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    INDEX idx_question_bank_id (question_bank_id),
                    INDEX idx_exam_id (exam_id),
                    INDEX idx_accessed_at (accessed_at)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """,
                """
                CREATE TABLE IF NOT EXISTS admin_mfa_challenges (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    admin_id INT NOT NULL,
                    challenge_token VARCHAR(255) NOT NULL,
                    otp_hash VARCHAR(128) NOT NULL,
                    attempts INT DEFAULT 0,
                    expires_at TIMESTAMP NOT NULL,
                    verified_at TIMESTAMP NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE KEY uniq_admin_mfa_token (challenge_token),
                    INDEX idx_admin_mfa_admin_id (admin_id),
                    INDEX idx_admin_mfa_expires_at (expires_at)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """,
                """
                CREATE TABLE IF NOT EXISTS system_runtime_state (
                    id INT PRIMARY KEY,
                    is_halted BOOLEAN DEFAULT FALSE,
                    reason TEXT,
                    details JSON,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """,
            ]
        )
        self._ensure_schema_extensions()
        DatabaseConnection.execute_update(
            "INSERT INTO system_runtime_state(id, is_halted, reason, details) VALUES(1, %s, %s, %s) ON DUPLICATE KEY UPDATE id=id",
            (False, None, _json_dump({})),
        )
        self._seed_default_rules()
        self._seed_demo_exam_data()
        self._append_system_log("INFO", "SECD persistence initialized", {"rules_seeded": True})
        self.initialized = True

    def _column_exists(self, table_name, column_name):
        row = DatabaseConnection.execute_query(
            """
            SELECT COUNT(*) AS total
            FROM information_schema.columns
            WHERE table_schema = DATABASE() AND table_name=%s AND column_name=%s
            """,
            (table_name, column_name),
            fetch_one=True,
        )
        return bool((row or {}).get("total"))

    def _ensure_column(self, table_name, column_name, definition):
        if self._column_exists(table_name, column_name):
            return
        DatabaseConnection.execute_update(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {definition}")

    def _ensure_schema_extensions(self):
        self._ensure_column("exams", "question_randomization", "BOOLEAN DEFAULT TRUE")
        self._ensure_column("exams", "random_seed", "INT NULL")
        self._ensure_column("exams", "auto_submit_on_expiry", "BOOLEAN DEFAULT TRUE")
        self._ensure_column("exams", "grace_period_seconds", "INT DEFAULT 30")
        self._ensure_column("exams", "security_mode", "VARCHAR(30) DEFAULT 'strict'")
        self._ensure_column("question_banks", "is_encrypted", "BOOLEAN DEFAULT TRUE")
        self._ensure_column("question_banks", "encryption_key_version", "VARCHAR(32) DEFAULT 'v1'")

    def _hash_file(self, path):
        if not os.path.exists(path):
            return None
        digest = hashlib.sha256()
        with open(path, "rb") as file_handle:
            digest.update(file_handle.read())
        return digest.hexdigest()

    def _capture_integrity_baseline(self):
        return {path: self._hash_file(path) for path in self.monitored_files}

    def _append_system_log(self, level, message, context=None):
        return DatabaseConnection.execute_insert(
            "INSERT INTO system_logs(log_level, message, context) VALUES(%s, %s, %s)",
            (level, message, _json_dump(context)),
        )

    def _refresh_lms_integration_state(self):
        try:
            lms_status = LMSService.status(current_app.config.get("FILE_ENCRYPTION_KEY"))
            self.integrations["lms"] = {
                "connected": bool(lms_status.get("connected")),
                "provider": lms_status.get("provider") or "unconfigured",
                "last_sync": _iso_now() if lms_status.get("connected") else self.integrations["lms"].get("last_sync"),
                "message": lms_status.get("message"),
            }
        except Exception as error:
            self.integrations["lms"] = {
                "connected": False,
                "provider": "unconfigured",
                "last_sync": None,
                "message": str(error),
            }

    def _append_audit_log(self, action, actor_email=None, entity_type=None, entity_id=None, old_values=None, new_values=None):
        admin_row = None
        if actor_email:
            admin_row = DatabaseConnection.execute_query(
                """
                SELECT a.id
                FROM admin_users a
                INNER JOIN users u ON u.id = a.user_id
                WHERE u.email=%s
                """,
                (actor_email,),
                fetch_one=True,
            )

        return DatabaseConnection.execute_insert(
            """
            INSERT INTO audit_logs(admin_id, action, entity_type, entity_id, old_values, new_values, ip_address, user_agent)
            VALUES(%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                admin_row["id"] if admin_row else None,
                action,
                entity_type,
                entity_id,
                _json_dump(old_values),
                _json_dump(new_values),
                None,
                None,
            ),
        )

    def _persist_incident_snapshot(self, exam_id, telemetry_id, metrics):
        snapshot = (metrics or {}).get("snapshot")
        if not isinstance(snapshot, str) or "," not in snapshot:
            return None

        header, encoded = snapshot.split(",", 1)
        if "base64" not in header.lower():
            return None

        try:
            payload = base64.b64decode(encoded)
        except Exception:
            return None

        if not payload:
            return None

        upload_root = current_app.config.get("UPLOAD_FOLDER", "uploads")
        incident_dir = os.path.join(upload_root, "incidents")
        os.makedirs(incident_dir, exist_ok=True)
        stored_name = f"exam_{exam_id}_telemetry_{telemetry_id}_{uuid.uuid4().hex}.jpg.enc"
        stored_path = os.path.join(incident_dir, stored_name)

        with open(stored_path, "wb") as file_handle:
            file_handle.write(encrypt_bytes(payload, current_app.config.get("FILE_ENCRYPTION_KEY")))

        return stored_path

    def _seed_default_rules(self):
        for key, metadata in self.default_rules.items():
            DatabaseConnection.execute_update(
                """
                INSERT INTO system_rules(rule_name, rule_key, description, rule_config, is_enabled, severity)
                VALUES(%s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    rule_name = VALUES(rule_name),
                    description = VALUES(description),
                    rule_config = VALUES(rule_config),
                    severity = VALUES(severity)
                """,
                (
                    metadata["name"],
                    key,
                    metadata["description"],
                    _json_dump({"value": metadata["value"]}),
                    True,
                    metadata["severity"],
                ),
            )

    def _seed_demo_exam_data(self):
        demo_candidates = [
            {
                "name": "Demo Student",
                "email": "student@secd.com",
                "password": "student123",
                "exam_name": "Artificial Intelligence Fundamentals",
                "exam_code": "AI-101",
            },
            {
                "name": "Demo User",
                "email": "user@test.com",
                "password": "user123",
                "exam_name": "Secure Exam Basics",
                "exam_code": "SECD-101",
            },
        ]

        for candidate in demo_candidates:
            row = DatabaseConnection.execute_query(
                "SELECT id FROM users WHERE email=%s",
                (candidate["email"],),
                fetch_one=True,
            )
            if not row:
                candidate_id = DatabaseConnection.execute_insert(
                    "INSERT INTO users(name, email, password_hash, status) VALUES(%s, %s, %s, %s)",
                    (candidate["name"], candidate["email"], generate_password_hash(candidate["password"]), "active"),
                )
            else:
                candidate_id = row["id"]

            existing_exam = DatabaseConnection.execute_query(
                "SELECT id FROM exams WHERE user_id=%s ORDER BY id ASC LIMIT 1",
                (candidate_id,),
                fetch_one=True,
            )
            if existing_exam:
                continue

            exam_id = DatabaseConnection.execute_insert(
                """
                INSERT INTO exams(user_id, exam_name, exam_code, duration_minutes, start_time, end_time, status, violation_count, total_questions, passing_score, score)
                VALUES(%s, %s, %s, %s, UTC_TIMESTAMP(), DATE_ADD(UTC_TIMESTAMP(), INTERVAL 120 MINUTE), %s, %s, %s, %s, %s)
                """,
                (candidate_id, candidate["exam_name"], candidate["exam_code"], 120, "in_progress", 0, 2, 50, 0),
            )
            DatabaseConnection.execute_many(
                """
                INSERT INTO exam_questions(exam_id, question_number, question_text, question_type, marks, display_order)
                VALUES(%s, %s, %s, %s, %s, %s)
                """,
                [
                    (
                        exam_id,
                        1,
                        "Define Artificial Intelligence and explain one real-world use case in online proctoring.",
                        "essay",
                        10,
                        1,
                    ),
                    (
                        exam_id,
                        2,
                        "List three rule-based signals that may indicate suspicious activity during an exam.",
                        "short_answer",
                        5,
                        2,
                    ),
                ],
            )

    def _get_exam(self, exam_id):
        self.initialize_storage()
        exam = DatabaseConnection.execute_query(
            "SELECT * FROM exams WHERE id=%s",
            (exam_id,),
            fetch_one=True,
        )
        if not exam:
            raise ValueError("Exam not found")
        return exam

    def ensure_candidate_exam_access(self, exam_id, candidate_id):
        self.initialize_storage()
        exam = DatabaseConnection.execute_query(
            "SELECT id, user_id, status FROM exams WHERE id=%s",
            (exam_id,),
            fetch_one=True,
        )
        if not exam:
            raise ValueError("Exam not found")
        if int(exam["user_id"]) != int(candidate_id):
            raise PermissionError("Candidate is not assigned to this exam")
        return exam

    def get_candidate_current_exam(self, candidate_id):
        self.initialize_storage()
        return DatabaseConnection.execute_query(
            """
            SELECT id, user_id, exam_name, exam_code, duration_minutes, start_time, end_time, status,
                   violation_count, total_questions, passing_score, score,
                   question_randomization, random_seed, auto_submit_on_expiry, grace_period_seconds,
                   security_mode, created_at, updated_at
            FROM exams
            WHERE user_id=%s
            ORDER BY
                CASE status
                    WHEN 'in_progress' THEN 0
                    WHEN 'pending' THEN 1
                    WHEN 'flagged' THEN 2
                    WHEN 'submitted' THEN 3
                    WHEN 'completed' THEN 4
                    ELSE 5
                END,
                COALESCE(start_time, created_at) DESC,
                id DESC
            LIMIT 1
            """,
            (candidate_id,),
            fetch_one=True,
        )

    def _get_runtime_state(self):
        self.initialize_storage()
        return DatabaseConnection.execute_query(
            "SELECT id, is_halted, reason, details, updated_at FROM system_runtime_state WHERE id=1",
            fetch_one=True,
        ) or {"is_halted": False, "reason": None, "details": {}}

    def _set_runtime_state(self, is_halted, reason=None, details=None):
        DatabaseConnection.execute_update(
            """
            INSERT INTO system_runtime_state(id, is_halted, reason, details)
            VALUES(1, %s, %s, %s)
            ON DUPLICATE KEY UPDATE is_halted=VALUES(is_halted), reason=VALUES(reason), details=VALUES(details)
            """,
            (bool(is_halted), reason, _json_dump(details)),
        )

    def _enforce_operational_state(self):
        runtime_state = self._get_runtime_state()
        if runtime_state.get("is_halted"):
            raise RuntimeError(runtime_state.get("reason") or "System is halted pending integrity review.")

    def reset_runtime_state(self, actor="admin"):
        self.integrity_baseline = self._capture_integrity_baseline()
        self._set_runtime_state(False, None, {"reset_by": actor, "reset_at": _iso_now()})
        self._append_audit_log("security.reset_halt", actor_email=actor, entity_type="system", entity_id=1)
        return self._get_runtime_state()

    def _build_exam_window(self, exam):
        now = datetime.now(timezone.utc)
        start_time = _parse_datetime(exam.get("start_time"))
        explicit_end = _parse_datetime(exam.get("end_time"))
        duration_minutes = int(exam.get("duration_minutes") or 0)
        derived_end = start_time + timedelta(minutes=duration_minutes) if start_time and duration_minutes > 0 else None
        candidate_end_times = [value for value in [explicit_end, derived_end] if value is not None]
        effective_end = min(candidate_end_times) if candidate_end_times else None
        grace_period_seconds = int(exam.get("grace_period_seconds") or 30)

        if start_time and now < start_time:
            raise ValueError("Exam has not started yet.")

        if effective_end and now > effective_end + timedelta(seconds=grace_period_seconds):
            if bool(exam.get("auto_submit_on_expiry", True)) and exam.get("status") in {"pending", "in_progress"}:
                DatabaseConnection.execute_update(
                    "UPDATE exams SET status=%s, end_time=UTC_TIMESTAMP() WHERE id=%s",
                    ("submitted", exam["id"]),
                )
            raise ValueError("Exam time window has expired.")

        remaining_seconds = max(0, int((effective_end - now).total_seconds())) if effective_end else None
        return {
            "start_time": start_time.isoformat() if start_time else None,
            "end_time": effective_end.isoformat() if effective_end else None,
            "remaining_seconds": remaining_seconds,
            "grace_period_seconds": grace_period_seconds,
            "question_randomization": bool(exam.get("question_randomization", True)),
            "auto_submit_on_expiry": bool(exam.get("auto_submit_on_expiry", True)),
            "security_mode": exam.get("security_mode") or "strict",
        }

    def _randomize_questions(self, exam, questions):
        if not bool(exam.get("question_randomization", True)):
            return questions

        seed = exam.get("random_seed") or ((exam["id"] * 1009) + len(questions))
        rng = random.Random(int(seed))
        shuffled = list(questions)
        rng.shuffle(shuffled)
        return shuffled

    def _enforce_question_bank_access_window(self, exam_id):
        now = datetime.now(timezone.utc)
        question_banks = DatabaseConnection.execute_query(
            """
            SELECT id, name, access_window_start, access_window_end
            FROM question_banks
            WHERE is_active=TRUE
            """
        )
        violations = []
        for bank in question_banks:
            start = _parse_datetime(bank.get("access_window_start"))
            end = _parse_datetime(bank.get("access_window_end"))
            outside_window = bool((start and now < start) or (end and now > end))
            self.log_question_bank_access(
                question_bank_id=bank["id"],
                exam_id=exam_id,
                access_type="exam_fetch_guard",
                outside_window=outside_window,
                details={"bank_name": bank.get("name"), "checked_at": _iso_now()},
            )
            if outside_window:
                violations.append({"id": bank["id"], "name": bank.get("name")})

        if violations:
            self._append_system_log(
                "WARNING",
                "Question bank access blocked outside approved window",
                {"exam_id": exam_id, "question_banks": violations},
            )
            raise RuntimeError("Question bank access blocked outside approved exam window.")

    def _resolve_rule_values(self):
        self.initialize_storage()
        rows = DatabaseConnection.execute_query(
            "SELECT rule_key, rule_config FROM system_rules WHERE is_enabled=TRUE"
        )
        values = {key: meta["value"] for key, meta in self.default_rules.items()}
        for row in rows:
            config = _json_load(row["rule_config"], {"value": values.get(row["rule_key"])})
            if isinstance(config, dict) and "value" in config:
                values[row["rule_key"]] = config["value"]
        return values

    def get_exam_questions(self, exam_id):
        self._enforce_operational_state()
        print(f"[DEBUG] get_exam_questions called for exam_id: {exam_id}")
        
        exam = self._get_exam(exam_id)
        print(f"[DEBUG] Exam found: {exam['exam_name']} (status: {exam.get('status')})")
        
        window = self._build_exam_window(exam)
        self._enforce_question_bank_access_window(exam_id)
        
        if exam.get("status") == "pending":
            print(f"[DEBUG] Exam status is pending, updating to in_progress")
            DatabaseConnection.execute_update(
                "UPDATE exams SET status=%s, start_time=COALESCE(start_time, UTC_TIMESTAMP()) WHERE id=%s",
                ("in_progress", exam_id),
            )
            exam = self._get_exam(exam_id)
            window = self._build_exam_window(exam)

        questions = DatabaseConnection.execute_query(
            """
            SELECT id, question_number, question_text, question_type, marks
            FROM exam_questions
            WHERE exam_id=%s
            ORDER BY COALESCE(display_order, question_number), question_number
            """,
            (exam_id,),
        )
        print(f"[DEBUG] Database returned {len(questions) if questions else 0} questions for exam {exam_id}")
        if questions:
            for q in questions[:3]:
                print(f"[DEBUG] Sample question: {q.get('question_text', 'N/A')[:60]}...")
        
        questions = self._randomize_questions(exam, questions)
        print(f"[DEBUG] After randomization: {len(questions) if questions else 0} questions")
        
        DatabaseConnection.execute_insert(
            """
            INSERT INTO question_bank_access_logs(question_bank_id, exam_id, accessed_by, access_type, outside_window, details)
            VALUES(%s, %s, %s, %s, %s, %s)
            """,
            (None, exam_id, None, "question_fetch", False, _json_dump({"question_count": len(questions)})),
        )
        return {
            "questions": questions,
            "exam": {
                "id": exam["id"],
                "exam_name": exam["exam_name"],
                "exam_code": exam["exam_code"],
                "status": exam["status"],
                "duration_minutes": exam.get("duration_minutes"),
                **window,
            },
        }

    def ingest_telemetry(self, exam_id, event_type, metrics=None, candidate_id=1):
        self.initialize_storage()
        self._enforce_operational_state()
        exam = self._get_exam(exam_id)
        window = self._build_exam_window(exam)
        rules = self._resolve_rule_values()
        sanitized_metrics = dict(metrics or {})
        if event_type == "CAMERA_HEARTBEAT":
            sanitized_metrics.pop("snapshot", None)

        behavior_analyzer = get_behavior_analyzer()
        if candidate_id not in behavior_analyzer.behavior_profiles:
            behavior_analyzer.initialize_profile(candidate_id, exam_id)

        self._update_behavior_profile(behavior_analyzer, candidate_id, event_type, sanitized_metrics)
        behavior_score = behavior_analyzer.calculate_behavior_score(candidate_id)
        sanitized_metrics["behavior_score"] = behavior_score

        evaluation = evaluate_event(rules, event_type, sanitized_metrics)
        stored_metrics = dict(sanitized_metrics)
        if not evaluation["triggered"]:
            stored_metrics.pop("snapshot", None)
        telemetry_id = DatabaseConnection.execute_insert(
            """
            INSERT INTO telemetry_events(exam_id, candidate_id, event_type, metrics, evaluation)
            VALUES(%s, %s, %s, %s, %s)
            """,
            (exam_id, candidate_id, event_type, _json_dump(stored_metrics), _json_dump(evaluation)),
        )
        incident = None

        if evaluation["triggered"]:
            evidence_path = f"telemetry:{telemetry_id}"
            snapshot_path = self._persist_incident_snapshot(exam_id, telemetry_id, sanitized_metrics)
            if snapshot_path:
                evidence_path = snapshot_path
            incident_id = DatabaseConnection.execute_insert(
                """
                INSERT INTO violations(exam_id, violation_type, severity, description, evidence_path, status)
                VALUES(%s, %s, %s, %s, %s, %s)
                """,
                (
                    exam_id,
                    event_type,
                    evaluation["severity"],
                    evaluation["description"],
                    evidence_path,
                    "pending",
                ),
            )
            DatabaseConnection.execute_update(
                "UPDATE exams SET violation_count = violation_count + 1 WHERE id=%s",
                (exam_id,),
            )
            updated_exam = self._get_exam(exam_id)
            if int(updated_exam["violation_count"] or 0) >= int(rules.get("overall_violation_limit", 3)):
                DatabaseConnection.execute_update(
                    "UPDATE exams SET status=%s, end_time=UTC_TIMESTAMP() WHERE id=%s",
                    ("flagged", exam_id),
                )
            incident = {
                "id": incident_id,
                "exam_id": exam_id,
                "candidate_id": candidate_id,
                "violation_type": event_type,
                "severity": evaluation["severity"],
                "description": evaluation["description"],
                "status": "pending",
                "telemetry_id": telemetry_id,
                "detected_at": _iso_now(),
            }
            self._append_audit_log(
                "incident.created",
                entity_type="incident",
                entity_id=incident_id,
                new_values={"event_type": event_type, "exam_id": exam_id},
            )

        self._append_system_log(
            "INFO",
            f"Telemetry received: {event_type}",
            {"exam_id": exam_id, "candidate_id": candidate_id, "metrics": metrics or {}},
        )

        final_exam = self._get_exam(exam_id)
        return {
            "exam_id": exam_id,
            "telemetry": {
                "id": telemetry_id,
                "exam_id": exam_id,
                "candidate_id": candidate_id,
                "event_type": event_type,
                "metrics": metrics or {},
                "evaluation": evaluation,
                "captured_at": _iso_now(),
            },
            "behavior": behavior_score,
            "incident": incident,
            "violations": int(final_exam["violation_count"] or 0),
            "submitted": final_exam["status"] == "flagged",
            "evaluation": evaluation,
            "exam": window,
        }

    def _update_behavior_profile(self, analyzer, candidate_id, event_type, metrics):
        event = str(event_type or "").upper()
        if event in {"TAB_SWITCH", "FULLSCREEN_EXIT"}:
            analyzer.record_focus_event(candidate_id, "tab_switch", float(metrics.get("duration_seconds", 0) or 0))
            return
        if event in {"GAZE_AWAY", "EYE_CLOSURE"}:
            analyzer.record_focus_event(candidate_id, event.lower(), float(metrics.get("duration_seconds", 0) or 0))
            return
        if event == "KEYSTROKE_ANOMALY":
            analyzer.record_input_pattern(candidate_id, "typing_speed", float(metrics.get("wpm", 0) or 0))
            return
        if event == "MOUSE_ANOMALY":
            analyzer.record_input_pattern(candidate_id, "mouse_movement", float(metrics.get("movement_rate", 0) or 0))
            return
        if event in {"AUDIO_ALERT", "MULTI_FACE", "POSTURE_ALERT", "DISTANCE_ANOMALY", "CAMERA_BLOCKED"}:
            analyzer.record_interaction(candidate_id, event.lower())

    def record_violation(self, exam_id=1, violation_type="TAB_SWITCH", description=""):
        result = self.ingest_telemetry(
            exam_id=exam_id,
            event_type=violation_type,
            metrics={"description": description, "count": 1},
            candidate_id=1,
        )
        if description and result["incident"]:
            result["incident"]["description"] = description
        return result

    def submit_exam(self, exam_id=1, answers=None, auto=False, violations=0):
        self.initialize_storage()
        self._enforce_operational_state()
        exam = self._get_exam(exam_id)
        window = self._build_exam_window(exam)
        answers = answers or {}
        for question_id, answer in answers.items():
            DatabaseConnection.execute_update(
                """
                INSERT INTO exam_answers(exam_id, question_id, user_answer, marks_obtained)
                VALUES(%s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE user_answer=VALUES(user_answer), submitted_at=CURRENT_TIMESTAMP
                """,
                (exam_id, int(question_id), answer, 0),
            )
        DatabaseConnection.execute_update(
            "UPDATE exams SET status=%s, end_time=UTC_TIMESTAMP(), violation_count=GREATEST(violation_count, %s) WHERE id=%s",
            ("flagged" if auto else "submitted", violations, exam_id),
        )
        self._append_audit_log(
            "exam.submitted",
            entity_type="exam",
            entity_id=exam_id,
            new_values={"auto": auto, "violations": violations},
        )
        return {
            "submitted": True,
            "auto": auto,
            "exam_id": exam_id,
            "violations": violations,
            "remaining_seconds": window.get("remaining_seconds"),
        }

    def get_monitoring_data(self):
        self.initialize_storage()
        return DatabaseConnection.execute_query(
            """
            SELECT
                e.id,
                e.exam_name AS title,
                e.exam_code AS examCode,
                1 AS candidates,
                CASE WHEN e.status='in_progress' THEN 1 ELSE 0 END AS active,
                e.violation_count AS flagged,
                CASE
                    WHEN e.status='in_progress' THEN 'ongoing'
                    WHEN e.status='cancelled' THEN 'cancelled'
                    ELSE e.status
                END AS status,
                DATE_FORMAT(e.start_time, '%h:%i %p') AS startTime,
                e.violation_count,
                (SELECT COUNT(*) FROM telemetry_events t WHERE t.exam_id = e.id) AS recent_events,
                (SELECT COUNT(*) FROM incident_appeals a WHERE a.exam_id = e.id) AS appeals
            FROM exams e
            ORDER BY e.created_at DESC
            """
        )

    def get_incidents(self, exam_id=None):
        self.initialize_storage()
        query = "SELECT id, exam_id, violation_type, severity, description, status, detected_at, evidence_path FROM violations"
        args = None
        if exam_id is not None:
            query += " WHERE exam_id=%s"
            args = (exam_id,)
        query += " ORDER BY detected_at DESC"
        incidents = DatabaseConnection.execute_query(query, args)
        for incident in incidents:
            incident["candidate_id"] = 1
        return incidents

    def get_appeals(self, exam_id=None, status=None, candidate_id=None):
        self.initialize_storage()
        query = "SELECT id, incident_id, exam_id, candidate_id, reason, status, resolution_notes, submitted_at, resolved_at FROM incident_appeals WHERE 1=1"
        args = []
        if exam_id is not None:
            query += " AND exam_id=%s"
            args.append(exam_id)
        if candidate_id is not None:
            query += " AND candidate_id=%s"
            args.append(candidate_id)
        if status:
            query += " AND status=%s"
            args.append(status)
        query += " ORDER BY submitted_at DESC"
        return DatabaseConnection.execute_query(query, tuple(args) if args else None)

    def create_appeal(self, exam_id, candidate_id, incident_id, reason):
        self.initialize_storage()
        appeal_id = DatabaseConnection.execute_insert(
            "INSERT INTO incident_appeals(incident_id, exam_id, candidate_id, reason, status) VALUES(%s, %s, %s, %s, %s)",
            (incident_id, exam_id, candidate_id, reason, "pending"),
        )
        self._append_audit_log(
            "appeal.created",
            entity_type="appeal",
            entity_id=appeal_id,
            new_values={"exam_id": exam_id, "incident_id": incident_id},
        )
        return DatabaseConnection.execute_query(
            "SELECT id, incident_id, exam_id, candidate_id, reason, status, resolution_notes, submitted_at, resolved_at FROM incident_appeals WHERE id=%s",
            (appeal_id,),
            fetch_one=True,
        )

    def resolve_appeal(self, appeal_id, decision, notes, actor="admin"):
        self.initialize_storage()
        existing = DatabaseConnection.execute_query(
            "SELECT * FROM incident_appeals WHERE id=%s",
            (appeal_id,),
            fetch_one=True,
        )
        if not existing:
            raise ValueError("Appeal not found")
        DatabaseConnection.execute_update(
            "UPDATE incident_appeals SET status=%s, resolution_notes=%s, resolved_at=UTC_TIMESTAMP() WHERE id=%s",
            (decision, notes, appeal_id),
        )
        self._append_audit_log(
            "appeal.resolved",
            actor_email=actor,
            entity_type="appeal",
            entity_id=appeal_id,
            old_values={"status": existing["status"]},
            new_values={"status": decision},
        )
        return DatabaseConnection.execute_query(
            "SELECT id, incident_id, exam_id, candidate_id, reason, status, resolution_notes, submitted_at, resolved_at FROM incident_appeals WHERE id=%s",
            (appeal_id,),
            fetch_one=True,
        )

    def get_reports(self):
        self.initialize_storage()
        self._refresh_lms_integration_state()
        summary = DatabaseConnection.execute_query(
            """
            SELECT
                COUNT(*) AS total_exams,
                SUM(CASE WHEN status IN ('submitted', 'flagged') THEN 1 ELSE 0 END) AS submitted_exams,
                SUM(CASE WHEN status='flagged' THEN 1 ELSE 0 END) AS flagged_exams
            FROM exams
            """,
            fetch_one=True,
        ) or {}
        total_incidents_row = DatabaseConnection.execute_query(
            "SELECT COUNT(*) AS total_incidents FROM violations",
            fetch_one=True,
        ) or {"total_incidents": 0}
        pending_appeals_row = DatabaseConnection.execute_query(
            "SELECT COUNT(*) AS pending_appeals FROM incident_appeals WHERE status='pending'",
            fetch_one=True,
        ) or {"pending_appeals": 0}
        total_appeals_row = DatabaseConnection.execute_query(
            "SELECT COUNT(*) AS total_appeals FROM incident_appeals",
            fetch_one=True,
        ) or {"total_appeals": 0}
        breakdown_rows = DatabaseConnection.execute_query(
            "SELECT event_type, COUNT(*) AS total FROM telemetry_events GROUP BY event_type ORDER BY total DESC"
        )
        access_logs = DatabaseConnection.execute_query(
            "SELECT id, question_bank_id, exam_id, access_type, outside_window, accessed_at, details FROM question_bank_access_logs ORDER BY accessed_at DESC LIMIT 10"
        )
        total_exams = int(summary.get("total_exams") or 0)
        total_incidents = int(total_incidents_row.get("total_incidents") or 0)
        pending_appeals = int(pending_appeals_row.get("pending_appeals") or 0)
        incidents_by_type = {row["event_type"]: int(row["total"] or 0) for row in breakdown_rows}
        return {
            "summary": {
                "total_exams": total_exams,
                "submitted_exams": int(summary.get("submitted_exams") or 0),
                "flagged_exams": int(summary.get("flagged_exams") or 0),
                "incident_rate": round((total_incidents / total_exams) * 100, 2) if total_exams else 0,
                "false_positive_rate": round((pending_appeals / total_incidents) * 100, 2) if total_incidents else 0,
                "pending_appeals": pending_appeals,
                "total_appeals": int(total_appeals_row.get("total_appeals") or 0),
            },
            "incidents_by_type": incidents_by_type,
            "question_bank_access": [{**row, "details": _json_load(row.get("details"), {})} for row in access_logs],
            "integrations": self.integrations,
            "runtime": self._get_runtime_state(),
        }

    def export_report(self, export_format="json"):
        report = self.get_reports()
        normalized_format = (export_format or "json").lower()
        if normalized_format == "csv":
            buffer = io.StringIO()
            writer = csv.writer(buffer)
            writer.writerow(["metric", "value"])
            for key, value in report["summary"].items():
                writer.writerow([key, value])
            for key, value in report["incidents_by_type"].items():
                writer.writerow([f"incident_{key.lower()}", value])
            return {"format": "csv", "content": buffer.getvalue(), "mime_type": "text/csv", "filename": "secd-report.csv"}
        if normalized_format == "pdf":
            lines = [
                f"Total exams: {report['summary']['total_exams']}",
                f"Submitted exams: {report['summary']['submitted_exams']}",
                f"Flagged exams: {report['summary']['flagged_exams']}",
                f"Incident rate: {report['summary']['incident_rate']}%",
                f"False positive rate: {report['summary']['false_positive_rate']}%",
                f"Pending appeals: {report['summary']['pending_appeals']}",
                "",
                "Incident breakdown:",
            ]
            lines.extend([f"- {key}: {value}" for key, value in report["incidents_by_type"].items()])
            pdf_bytes = build_pdf_report("SECD Exam Integrity Report", lines)
            return {
                "format": "pdf",
                "content": base64.b64encode(pdf_bytes).decode("ascii"),
                "encoding": "base64",
                "mime_type": "application/pdf",
                "filename": "secd-report.pdf",
            }
        return {"format": "json", "content": report, "mime_type": "application/json", "filename": "secd-report.json"}

    def get_audit_logs(self):
        self.initialize_storage()
        return DatabaseConnection.execute_query(
            """
            SELECT
                l.id,
                COALESCE(u.email, 'system') AS actor,
                l.action,
                l.entity_type,
                l.entity_id,
                l.created_at
            FROM audit_logs l
            LEFT JOIN admin_users a ON a.id = l.admin_id
            LEFT JOIN users u ON u.id = a.user_id
            ORDER BY l.created_at DESC
            LIMIT 100
            """
        )

    def get_system_logs(self):
        self.initialize_storage()
        rows = DatabaseConnection.execute_query(
            "SELECT id, log_level AS level, message, context, created_at FROM system_logs ORDER BY created_at DESC LIMIT 100"
        )
        for row in rows:
            row["context"] = _json_load(row.get("context"), {})
        return rows

    def run_integrity_checks(self):
        results = []
        status = "healthy"
        for path, baseline_hash in self.integrity_baseline.items():
            current_hash = self._hash_file(path)
            file_status = "passed"
            if baseline_hash != current_hash:
                file_status = "changed"
                status = "halted"
            results.append(
                {
                    "file": os.path.basename(path),
                    "path": path,
                    "status": file_status,
                    "baseline_hash": baseline_hash,
                    "current_hash": current_hash,
                }
            )
        if status == "halted":
            self._set_runtime_state(True, "System integrity check detected unauthorized file changes.", {"files": results, "checked_at": _iso_now()})
        return {"status": status, "checked_at": _iso_now(), "files": results}

    def get_security_snapshot(self):
        self.initialize_storage()
        integrity = self.run_integrity_checks()
        runtime_state = self._get_runtime_state()
        audit_count = DatabaseConnection.execute_query("SELECT COUNT(*) AS total FROM audit_logs", fetch_one=True)
        system_count = DatabaseConnection.execute_query("SELECT COUNT(*) AS total FROM system_logs", fetch_one=True)
        return {
            "rbac": True,
            "session_timeout_minutes": 15,
            "encryption": "AES-256 Fernet",
            "gdpr_compliance": integrity["status"] == "healthy",
            "integrity": integrity,
            "mfa_enforced": True,
            "halted": bool(runtime_state.get("is_halted")),
            "halt_reason": runtime_state.get("reason"),
            "audit_log_count": int((audit_count or {}).get("total") or 0),
            "system_log_count": int((system_count or {}).get("total") or 0),
        }

    def get_system_status(self):
        self.initialize_storage()
        self._refresh_lms_integration_state()
        counts = DatabaseConnection.execute_query(
            """
            SELECT
                SUM(CASE WHEN status='in_progress' THEN 1 ELSE 0 END) AS active_exams,
                SUM(violation_count) AS total_alerts
            FROM exams
            """,
            fetch_one=True,
        ) or {}
        pending_appeals = DatabaseConnection.execute_query(
            "SELECT COUNT(*) AS total FROM incident_appeals WHERE status='pending'",
            fetch_one=True,
        ) or {}
        integrity = self.run_integrity_checks()
        runtime_state = self._get_runtime_state()
        resource_usage = {
            "cpu_percent": psutil.cpu_percent(interval=0.1) if psutil else None,
            "memory_percent": psutil.virtual_memory().percent if psutil else None,
            "disk_percent": psutil.disk_usage(os.path.abspath(os.sep)).percent if psutil else None,
        }
        return {
            "backend": "halted" if runtime_state.get("is_halted") else "healthy",
            "database": "configured",
            "storage": "encrypted",
            "active_exams": int(counts.get("active_exams") or 0),
            "total_alerts": int(counts.get("total_alerts") or 0),
            "pending_appeals": int(pending_appeals.get("total") or 0),
            "integrity_status": integrity["status"],
            "integrations": self.integrations,
            "halted": bool(runtime_state.get("is_halted")),
            "halt_reason": runtime_state.get("reason"),
            "last_check": _iso_now(),
            "resources": resource_usage,
        }

    def get_rules(self):
        self.initialize_storage()
        return self._resolve_rule_values()

    def update_rules(self, rules):
        self.initialize_storage()
        if not isinstance(rules, dict):
            raise ValueError("Rules payload must be an object")
        current = self.get_rules()
        for key, value in rules.items():
            metadata = self.default_rules.get(
                key,
                {
                    "name": key.replace("_", " ").title(),
                    "description": f"Runtime-configured rule for {key}.",
                    "severity": "medium",
                },
            )
            DatabaseConnection.execute_update(
                """
                INSERT INTO system_rules(rule_name, rule_key, description, rule_config, is_enabled, severity)
                VALUES(%s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    rule_name = VALUES(rule_name),
                    description = VALUES(description),
                    rule_config = VALUES(rule_config),
                    is_enabled = VALUES(is_enabled),
                    severity = VALUES(severity)
                """,
                (metadata["name"], key, metadata["description"], _json_dump({"value": value}), True, metadata["severity"]),
            )
        self._append_audit_log("rules.updated", entity_type="rule-set", old_values=current, new_values=rules)
        return self.get_rules()

    def list_users(self):
        self.initialize_storage()
        return list_users()

    def create_user(self, name, email, password_hash, phone=None, status="active"):
        self.initialize_storage()
        user_id = DatabaseConnection.execute_insert(
            "INSERT INTO users(name, email, password_hash, phone, status) VALUES(%s, %s, %s, %s, %s)",
            (name, email, password_hash, phone, status),
        )
        return DatabaseConnection.execute_query(
            "SELECT id, name, email, phone, status, created_at, updated_at FROM users WHERE id=%s",
            (user_id,),
            fetch_one=True,
        )

    def update_user(self, user_id, name, email, phone=None, status="active"):
        self.initialize_storage()
        existing = DatabaseConnection.execute_query(
            "SELECT id, name, email, phone, status FROM users WHERE id=%s",
            (user_id,),
            fetch_one=True,
        )
        if not existing:
            raise ValueError("User not found")
        DatabaseConnection.execute_update(
            "UPDATE users SET name=%s, email=%s, phone=%s, status=%s WHERE id=%s",
            (name, email, phone, status, user_id),
        )
        self._append_audit_log("user.updated", entity_type="user", entity_id=user_id, old_values=existing, new_values={"name": name, "email": email, "phone": phone, "status": status})
        return DatabaseConnection.execute_query(
            "SELECT id, name, email, phone, status, created_at, updated_at FROM users WHERE id=%s",
            (user_id,),
            fetch_one=True,
        )

    def delete_user(self, user_id):
        self.initialize_storage()
        existing = DatabaseConnection.execute_query(
            "SELECT id, name, email FROM users WHERE id=%s",
            (user_id,),
            fetch_one=True,
        )
        if not existing:
            raise ValueError("User not found")
        DatabaseConnection.execute_update("DELETE FROM users WHERE id=%s", (user_id,))
        self._append_audit_log("user.deleted", entity_type="user", entity_id=user_id, old_values=existing)
        return {"deleted": True, "user_id": user_id}

    def list_exams(self):
        self.initialize_storage()
        return DatabaseConnection.execute_query(
            """
            SELECT id, user_id, exam_name, exam_code, duration_minutes, start_time, end_time, status, violation_count, total_questions, passing_score, score,
                   question_randomization, random_seed, auto_submit_on_expiry, grace_period_seconds, security_mode, created_at, updated_at
            FROM exams
            ORDER BY created_at DESC
            """
        )

    def create_exam(self, payload):
        self.initialize_storage()
        exam_id = DatabaseConnection.execute_insert(
            """
            INSERT INTO exams(user_id, exam_name, exam_code, duration_minutes, start_time, end_time, status, violation_count, total_questions, passing_score, score, question_randomization, random_seed, auto_submit_on_expiry, grace_period_seconds, security_mode)
            VALUES(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                payload["user_id"],
                payload["exam_name"],
                payload["exam_code"],
                payload.get("duration_minutes", 120),
                payload.get("start_time"),
                payload.get("end_time"),
                payload.get("status", "pending"),
                payload.get("violation_count", 0),
                payload.get("total_questions"),
                payload.get("passing_score"),
                payload.get("score", 0),
                payload.get("question_randomization", True),
                payload.get("random_seed"),
                payload.get("auto_submit_on_expiry", True),
                payload.get("grace_period_seconds", 30),
                payload.get("security_mode", "strict"),
            ),
        )
        self._append_audit_log("exam.created", entity_type="exam", entity_id=exam_id, new_values=payload)
        return DatabaseConnection.execute_query("SELECT * FROM exams WHERE id=%s", (exam_id,), fetch_one=True)

    def update_exam(self, exam_id, payload):
        self.initialize_storage()
        existing = DatabaseConnection.execute_query("SELECT * FROM exams WHERE id=%s", (exam_id,), fetch_one=True)
        if not existing:
            raise ValueError("Exam not found")
        DatabaseConnection.execute_update(
            """
            UPDATE exams
            SET user_id=%s, exam_name=%s, exam_code=%s, duration_minutes=%s, start_time=%s, end_time=%s,
                status=%s, violation_count=%s, total_questions=%s, passing_score=%s, score=%s,
                question_randomization=%s, random_seed=%s, auto_submit_on_expiry=%s, grace_period_seconds=%s, security_mode=%s
            WHERE id=%s
            """,
            (
                payload.get("user_id", existing["user_id"]),
                payload.get("exam_name", existing["exam_name"]),
                payload.get("exam_code", existing["exam_code"]),
                payload.get("duration_minutes", existing["duration_minutes"]),
                payload.get("start_time", existing["start_time"]),
                payload.get("end_time", existing["end_time"]),
                payload.get("status", existing["status"]),
                payload.get("violation_count", existing["violation_count"]),
                payload.get("total_questions", existing["total_questions"]),
                payload.get("passing_score", existing["passing_score"]),
                payload.get("score", existing["score"]),
                payload.get("question_randomization", existing.get("question_randomization", True)),
                payload.get("random_seed", existing.get("random_seed")),
                payload.get("auto_submit_on_expiry", existing.get("auto_submit_on_expiry", True)),
                payload.get("grace_period_seconds", existing.get("grace_period_seconds", 30)),
                payload.get("security_mode", existing.get("security_mode", "strict")),
                exam_id,
            ),
        )
        self._append_audit_log("exam.updated", entity_type="exam", entity_id=exam_id, old_values=existing, new_values=payload)
        return DatabaseConnection.execute_query("SELECT * FROM exams WHERE id=%s", (exam_id,), fetch_one=True)

    def delete_exam(self, exam_id):
        self.initialize_storage()
        existing = DatabaseConnection.execute_query("SELECT * FROM exams WHERE id=%s", (exam_id,), fetch_one=True)
        if not existing:
            raise ValueError("Exam not found")
        DatabaseConnection.execute_update("DELETE FROM exams WHERE id=%s", (exam_id,))
        self._append_audit_log("exam.deleted", entity_type="exam", entity_id=exam_id, old_values=existing)
        return {"deleted": True, "exam_id": exam_id}

    def list_question_banks(self):
        self.initialize_storage()
        return DatabaseConnection.execute_query(
            """
            SELECT qb.id, qb.name, qb.description, qb.original_filename, qb.stored_filename, qb.file_size, qb.mime_type,
                   qb.uploaded_by, qb.access_window_start, qb.access_window_end, qb.is_active, qb.created_at, qb.updated_at,
                     qb.is_encrypted, qb.encryption_key_version,
                   u.email AS uploaded_by_email
            FROM question_banks qb
            LEFT JOIN users u ON u.id = qb.uploaded_by
            ORDER BY qb.created_at DESC
            """
        )

    def create_question_bank(self, payload):
        self.initialize_storage()
        question_bank_id = DatabaseConnection.execute_insert(
            """
            INSERT INTO question_banks(name, description, original_filename, stored_filename, file_size, mime_type, uploaded_by, access_window_start, access_window_end, is_active, is_encrypted, encryption_key_version)
            VALUES(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                payload["name"],
                payload.get("description"),
                payload["original_filename"],
                payload["stored_filename"],
                payload.get("file_size", 0),
                payload.get("mime_type"),
                payload.get("uploaded_by"),
                payload.get("access_window_start"),
                payload.get("access_window_end"),
                payload.get("is_active", True),
                payload.get("is_encrypted", True),
                payload.get("encryption_key_version", "v1"),
            ),
        )
        self._append_audit_log("question_bank.created", entity_type="question_bank", entity_id=question_bank_id, new_values=payload)
        return DatabaseConnection.execute_query("SELECT * FROM question_banks WHERE id=%s", (question_bank_id,), fetch_one=True)

    def update_question_bank(self, question_bank_id, payload):
        self.initialize_storage()
        existing = DatabaseConnection.execute_query("SELECT * FROM question_banks WHERE id=%s", (question_bank_id,), fetch_one=True)
        if not existing:
            raise ValueError("Question bank not found")
        DatabaseConnection.execute_update(
            """
            UPDATE question_banks
            SET name=%s, description=%s, access_window_start=%s, access_window_end=%s, is_active=%s
            WHERE id=%s
            """,
            (
                payload.get("name", existing["name"]),
                payload.get("description", existing["description"]),
                payload.get("access_window_start", existing["access_window_start"]),
                payload.get("access_window_end", existing["access_window_end"]),
                payload.get("is_active", existing["is_active"]),
                question_bank_id,
            ),
        )
        self._append_audit_log("question_bank.updated", entity_type="question_bank", entity_id=question_bank_id, old_values=existing, new_values=payload)
        return DatabaseConnection.execute_query("SELECT * FROM question_banks WHERE id=%s", (question_bank_id,), fetch_one=True)

    def delete_question_bank(self, question_bank_id):
        self.initialize_storage()
        existing = DatabaseConnection.execute_query("SELECT * FROM question_banks WHERE id=%s", (question_bank_id,), fetch_one=True)
        if not existing:
            raise ValueError("Question bank not found")
        DatabaseConnection.execute_update("DELETE FROM question_banks WHERE id=%s", (question_bank_id,))
        self._append_audit_log("question_bank.deleted", entity_type="question_bank", entity_id=question_bank_id, old_values=existing)
        return {"deleted": True, "question_bank_id": question_bank_id}

    def log_question_bank_access(self, question_bank_id, exam_id=None, accessed_by=None, access_type="read", outside_window=False, details=None):
        self.initialize_storage()
        return DatabaseConnection.execute_insert(
            """
            INSERT INTO question_bank_access_logs(question_bank_id, exam_id, accessed_by, access_type, outside_window, details)
            VALUES(%s, %s, %s, %s, %s, %s)
            """,
            (question_bank_id, exam_id, accessed_by, access_type, outside_window, _json_dump(details)),
        )

    def get_exams_without_questions(self, user_ids=None):
        """Get all exams that don't have questions yet, optionally filtered by user_ids"""
        self.initialize_storage()
        query = """
        SELECT DISTINCT e.id, e.user_id, e.exam_name, e.exam_code, COUNT(eq.id) AS question_count
        FROM exams e
        LEFT JOIN exam_questions eq ON e.id = eq.exam_id
        """
        params = []
        
        if user_ids and len(user_ids) > 0:
            placeholders = ",".join(["%s"] * len(user_ids))
            query += f" WHERE e.user_id IN ({placeholders})"
            params.extend(user_ids)
        
        query += " GROUP BY e.id HAVING question_count = 0"
        
        return DatabaseConnection.execute_query(query, params)

    def publish_questions_to_exams(self, questions, target_exam_ids):
        """Publish questions to multiple exams at once"""
        self.initialize_storage()
        
        print(f"[DEBUG] publish_questions_to_exams called with {len(questions)} questions for exams: {target_exam_ids}")
        
        if not questions or not target_exam_ids:
            return {"published": 0, "exams": []}
        
        total_published = 0
        published_exams = []
        
        for exam_id in target_exam_ids:
            print(f"[DEBUG] Processing exam_id: {exam_id}")
            
            # Verify exam exists
            exam = DatabaseConnection.execute_query(
                "SELECT id FROM exams WHERE id=%s",
                (exam_id,),
                fetch_one=True,
            )
            if not exam:
                print(f"[DEBUG] Exam {exam_id} not found, skipping")
                continue
            
            # Delete existing questions for this exam
            print(f"[DEBUG] Deleting existing questions for exam {exam_id}")
            DatabaseConnection.execute_update("DELETE FROM exam_questions WHERE exam_id=%s", (exam_id,))
            
            # Insert new questions
            rows = []
            for index, question_text in enumerate(questions, start=1):
                print(f"[DEBUG] Question {index}: {question_text[:50]}...")
                rows.append((exam_id, index, question_text, "short_answer", 1, index))
            
            print(f"[DEBUG] Inserting {len(rows)} questions for exam {exam_id}")
            DatabaseConnection.execute_many(
                """
                INSERT INTO exam_questions(exam_id, question_number, question_text, question_type, marks, display_order)
                VALUES(%s, %s, %s, %s, %s, %s)
                """,
                rows,
            )
            
            # Verify insertion
            verify = DatabaseConnection.execute_query(
                "SELECT COUNT(*) as count FROM exam_questions WHERE exam_id=%s",
                (exam_id,),
                fetch_one=True,
            )
            print(f"[DEBUG] Verification: Exam {exam_id} now has {verify['count']} questions")
            
            total_published += len(rows)
            published_exams.append(exam_id)
            
            # Log the action
            self.log_question_bank_access(
                question_bank_id=None,
                exam_id=exam_id,
                accessed_by=None,
                access_type="questions_published",
                details={"question_count": len(rows), "method": "bulk_publish"}
            )
        
        print(f"[DEBUG] publish_questions_to_exams complete: {total_published} questions published")
        return {
            "published": total_published,
            "exams": published_exams,
            "total_exams": len(target_exam_ids),
            "successful_exams": len(published_exams)
        }

    def publish_question_bank_to_all_user_exams(self, question_bank_id, user_ids=None):
        """Publish a question bank to all exams for specified users (or all users if user_ids is None)"""
        self.initialize_storage()
        
        # Get the question bank
        qb = DatabaseConnection.execute_query(
            "SELECT * FROM question_banks WHERE id=%s",
            (question_bank_id,),
            fetch_one=True,
        )
        if not qb:
            raise ValueError("Question bank not found")
        
        # Get questions from question bank file
        stored_path = qb.get("stored_filename")
        upload_root = current_app.config.get("UPLOAD_FOLDER", "uploads")
        question_bank_dir = os.path.join(upload_root, "question_banks")
        full_path = os.path.join(question_bank_dir, stored_path)
        
        if not os.path.exists(full_path):
            raise ValueError("Question bank file not found on disk")
        
        # Decrypt and read the file
        with open(full_path, "rb") as f:
            encrypted_data = f.read()
        
        decryption_key = current_app.config.get("FILE_ENCRYPTION_KEY")
        raw_payload = decrypt_bytes(encrypted_data, decryption_key)
        
        # Parse questions from the file - import here to avoid circular imports
        from routes.admin_routes import _parse_questions_from_upload
        original_filename = qb.get("original_filename", "")
        questions = _parse_questions_from_upload(original_filename, raw_payload)
        
        if not questions:
            raise ValueError("No questions found in question bank")
        
        # Get target exams
        if user_ids:
            exams = DatabaseConnection.execute_query(
                """
                SELECT id FROM exams WHERE user_id IN ({})
                """.format(",".join(["%s"] * len(user_ids))),
                user_ids
            )
        else:
            # Publish to all exams
            exams = DatabaseConnection.execute_query("SELECT id FROM exams")
        
        if not exams:
            return {"published": 0, "message": "No target exams found"}
        
        exam_ids = [e["id"] for e in exams]
        result = self.publish_questions_to_exams(questions, exam_ids)
        
        # Log this action
        self._append_audit_log(
            "question_bank.published_to_exams",
            entity_type="question_bank",
            entity_id=question_bank_id,
            details={
                "target_exams": exam_ids,
                "target_users": user_ids,
                "question_count": len(questions),
                "result": result
            }
        )
        
        return result


exam_state = ExamState()
