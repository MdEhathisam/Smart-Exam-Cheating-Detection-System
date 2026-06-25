import base64
import json

import requests

from database_improved import DatabaseConnection
from utils.secure_store import decrypt_bytes, encrypt_bytes


def _ensure_table():
    DatabaseConnection.execute_script(
        [
            """
            CREATE TABLE IF NOT EXISTS integration_settings (
                id INT AUTO_INCREMENT PRIMARY KEY,
                setting_key VARCHAR(120) NOT NULL UNIQUE,
                setting_value TEXT,
                is_secret BOOLEAN DEFAULT FALSE,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """
        ]
    )


def _upsert_setting(key, value, is_secret=False, encryption_secret=None):
    raw_value = value if value is not None else ""
    if is_secret and raw_value:
        encrypted = encrypt_bytes(str(raw_value).encode("utf-8"), encryption_secret)
        raw_value = base64.b64encode(encrypted).decode("ascii")
    DatabaseConnection.execute_update(
        """
        INSERT INTO integration_settings(setting_key, setting_value, is_secret)
        VALUES(%s, %s, %s)
        ON DUPLICATE KEY UPDATE setting_value=VALUES(setting_value), is_secret=VALUES(is_secret)
        """,
        (key, raw_value, bool(is_secret)),
    )


def _read_setting_map(encryption_secret=None):
    _ensure_table()
    rows = DatabaseConnection.execute_query(
        "SELECT setting_key, setting_value, is_secret FROM integration_settings WHERE setting_key LIKE 'lms.%'"
    )
    values = {}
    for row in rows:
        key = row["setting_key"]
        value = row.get("setting_value") or ""
        if row.get("is_secret") and value:
            try:
                decrypted = decrypt_bytes(base64.b64decode(value), encryption_secret)
                value = decrypted.decode("utf-8")
            except Exception:
                value = ""
        values[key] = value
    return values


class LMSService:
    @staticmethod
    def get_config(encryption_secret=None):
        setting_map = _read_setting_map(encryption_secret)
        return {
            "provider": (setting_map.get("lms.provider") or "").strip().lower(),
            "base_url": (setting_map.get("lms.base_url") or "").strip().rstrip("/"),
            "api_token": (setting_map.get("lms.api_token") or "").strip(),
            "course_id": (setting_map.get("lms.course_id") or "").strip(),
            "assignment_id": (setting_map.get("lms.assignment_id") or "").strip(),
            "enabled": str(setting_map.get("lms.enabled") or "false").lower() == "true",
        }

    @staticmethod
    def configure(config, encryption_secret=None):
        _ensure_table()
        provider = str(config.get("provider") or "").strip().lower()
        if provider not in {"moodle", "canvas"}:
            raise ValueError("Provider must be either 'moodle' or 'canvas'")

        _upsert_setting("lms.provider", provider, False, encryption_secret)
        _upsert_setting("lms.base_url", str(config.get("base_url") or "").strip().rstrip("/"), False, encryption_secret)
        _upsert_setting("lms.course_id", str(config.get("course_id") or "").strip(), False, encryption_secret)
        _upsert_setting("lms.assignment_id", str(config.get("assignment_id") or "").strip(), False, encryption_secret)
        _upsert_setting("lms.enabled", "true" if bool(config.get("enabled", True)) else "false", False, encryption_secret)
        if config.get("api_token"):
            _upsert_setting("lms.api_token", str(config.get("api_token") or "").strip(), True, encryption_secret)

        return LMSService.status(encryption_secret=encryption_secret)

    @staticmethod
    def _check_canvas(config):
        headers = {"Authorization": f"Bearer {config['api_token']}"}
        response = requests.get(
            f"{config['base_url']}/api/v1/users/self",
            headers=headers,
            timeout=10,
        )
        if response.status_code >= 400:
            raise RuntimeError(f"Canvas status check failed: HTTP {response.status_code}")
        profile = response.json() if response.headers.get("content-type", "").startswith("application/json") else {}
        return {"user": profile.get("name") or profile.get("id")}

    @staticmethod
    def _check_moodle(config):
        response = requests.get(
            f"{config['base_url']}/webservice/rest/server.php",
            params={
                "wstoken": config["api_token"],
                "wsfunction": "core_webservice_get_site_info",
                "moodlewsrestformat": "json",
            },
            timeout=10,
        )
        data = response.json() if response.headers.get("content-type", "").startswith("application/json") else {}
        if response.status_code >= 400 or data.get("exception"):
            raise RuntimeError(f"Moodle status check failed: {data.get('message') or response.status_code}")
        return {"user": data.get("fullname") or data.get("username")}

    @staticmethod
    def status(encryption_secret=None):
        config = LMSService.get_config(encryption_secret=encryption_secret)
        masked = {
            **config,
            "api_token": "***" if config.get("api_token") else "",
        }
        if not config["enabled"]:
            return {"connected": False, "provider": config["provider"] or "unconfigured", "config": masked, "message": "LMS integration is disabled."}
        if not config["provider"] or not config["base_url"] or not config["api_token"]:
            return {"connected": False, "provider": config["provider"] or "unconfigured", "config": masked, "message": "LMS integration is not fully configured."}

        try:
            if config["provider"] == "canvas":
                details = LMSService._check_canvas(config)
            else:
                details = LMSService._check_moodle(config)
            return {"connected": True, "provider": config["provider"], "config": masked, "details": details}
        except Exception as error:
            return {"connected": False, "provider": config["provider"], "config": masked, "message": str(error)}

    @staticmethod
    def sync_exam_result(exam_id, encryption_secret=None):
        config = LMSService.get_config(encryption_secret=encryption_secret)
        if not config["enabled"]:
            raise ValueError("LMS integration is disabled")
        if config["provider"] not in {"moodle", "canvas"}:
            raise ValueError("LMS provider is not configured")
        if not config["base_url"] or not config["api_token"]:
            raise ValueError("LMS credentials are incomplete")

        exam = DatabaseConnection.execute_query(
            """
            SELECT e.id, e.user_id, e.exam_name, e.score, e.passing_score, u.email, COALESCE(u.phone, '') AS lms_user_id
            FROM exams e
            INNER JOIN users u ON u.id = e.user_id
            WHERE e.id=%s
            """,
            (exam_id,),
            fetch_one=True,
        )
        if not exam:
            raise ValueError("Exam not found")

        grade = float(exam.get("score") or 0)
        assignment_id = config.get("assignment_id")
        course_id = config.get("course_id")
        external_user_id = str(exam.get("lms_user_id") or "").strip() or str(exam["user_id"])

        if config["provider"] == "canvas":
            if not assignment_id or not course_id:
                raise ValueError("Canvas sync requires course_id and assignment_id")
            response = requests.put(
                f"{config['base_url']}/api/v1/courses/{course_id}/assignments/{assignment_id}/submissions/{external_user_id}",
                headers={"Authorization": f"Bearer {config['api_token']}"},
                data={"submission[posted_grade]": str(grade)},
                timeout=12,
            )
            if response.status_code >= 400:
                raise RuntimeError(f"Canvas sync failed: HTTP {response.status_code}")
            result = {"provider": "canvas", "status_code": response.status_code}
        else:
            if not assignment_id:
                raise ValueError("Moodle sync requires assignment_id")
            response = requests.post(
                f"{config['base_url']}/webservice/rest/server.php",
                data={
                    "wstoken": config["api_token"],
                    "wsfunction": "mod_assign_save_grade",
                    "moodlewsrestformat": "json",
                    "assignmentid": int(assignment_id),
                    "userid": int(external_user_id),
                    "grade": grade,
                    "attemptnumber": -1,
                    "addattempt": 0,
                    "workflowstate": "graded",
                    "applytoall": 0,
                },
                timeout=12,
            )
            data = response.json() if response.headers.get("content-type", "").startswith("application/json") else {}
            if response.status_code >= 400 or data.get("exception"):
                raise RuntimeError(f"Moodle sync failed: {data.get('message') or response.status_code}")
            result = {"provider": "moodle", "status_code": response.status_code}

        DatabaseConnection.execute_insert(
            "INSERT INTO system_logs(log_level, message, context) VALUES(%s, %s, %s)",
            ("INFO", "LMS sync completed", json.dumps({"exam_id": exam_id, "provider": config["provider"], "grade": grade})),
        )
        return {
            "synced": True,
            "exam_id": exam_id,
            "provider": config["provider"],
            "user_id": external_user_id,
            "grade": grade,
            "result": result,
        }
