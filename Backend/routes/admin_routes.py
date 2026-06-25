import os
import uuid
import json
import csv
import io
import re
from datetime import datetime, timedelta, timezone
from functools import wraps

import jwt
from flask import Blueprint, current_app, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from models.admin_model import create_admin_mfa_challenge, get_admin_by_email, get_admin_by_id, verify_admin_mfa_challenge
from models.exam_model import exam_state
from database_improved import DatabaseConnection
from utils.lms_service import LMSService
from utils.secure_store import encrypt_bytes

admin_bp = Blueprint("admin", __name__)

ALLOWED_EXTENSIONS = {"json", "csv", "xlsx", "xls", "txt", "pdf"}
def _allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def _parse_questions_from_upload(filename, raw_bytes):
    extension = (filename.rsplit(".", 1)[1] if "." in filename else "").lower()
    text = raw_bytes.decode("utf-8", errors="ignore")

    def _extract_questions_from_text(blob):
        normalized = (blob or "").replace("\r", "\n")
        pattern = r"(?:^|\n)\s*(?:Q?\d+\s*[\.\)]\s*)(.+?)(?=(?:\n\s*Q?\d+\s*[\.\)]\s*)|$)"
        matches = re.findall(pattern, normalized, flags=re.IGNORECASE | re.DOTALL)
        questions = []
        for item in matches:
            value = " ".join(str(item).split()).strip()
            if value:
                questions.append(value)
        if questions:
            return questions

        fallback = []
        for line in normalized.splitlines():
            value = " ".join(line.split()).strip()
            if value and len(value) > 8:
                fallback.append(value)
        return fallback

    if extension == "json":
        payload = json.loads(text)
        if isinstance(payload, dict) and isinstance(payload.get("questions"), list):
            payload = payload.get("questions")
        if isinstance(payload, list):
            questions = []
            for item in payload:
                if isinstance(item, str):
                    value = item.strip()
                elif isinstance(item, dict):
                    value = str(item.get("question_text") or item.get("question") or "").strip()
                else:
                    value = ""
                if value:
                    questions.append(value)
            return questions
        raise ValueError("JSON question file must be an array.")

    if extension == "csv":
        source = io.StringIO(text)
        dict_reader = csv.DictReader(source)
        questions = []
        if dict_reader.fieldnames:
            for row in dict_reader:
                value = str(
                    row.get("question_text")
                    or row.get("question")
                    or row.get("text")
                    or ""
                ).strip()
                if value:
                    questions.append(value)
        if questions:
            return questions

        source.seek(0)
        row_reader = csv.reader(source)
        for row in row_reader:
            if not row:
                continue
            value = str(row[0]).strip()
            if value and value.lower() not in {"question", "question_text", "text"}:
                questions.append(value)
        return questions

    if extension == "txt":
        return [line.strip() for line in text.splitlines() if line.strip()]

    if extension == "pdf":
        try:
            import pdfplumber
        except Exception:
            return []
        try:
            pages = []
            with pdfplumber.open(io.BytesIO(raw_bytes)) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text() or ""
                    if page_text.strip():
                        pages.append(page_text)
            return _extract_questions_from_text("\n".join(pages))
        except Exception:
            return []

    if extension == "xlsx":
        try:
            from openpyxl import load_workbook
        except Exception:
            return []
        try:
            workbook = load_workbook(filename=io.BytesIO(raw_bytes), read_only=True, data_only=True)
            lines = []
            for sheet in workbook.worksheets:
                for row in sheet.iter_rows(values_only=True):
                    values = [str(cell).strip() for cell in row if cell is not None and str(cell).strip()]
                    if not values:
                        continue
                    lines.append(values[0])
            return _extract_questions_from_text("\n".join(lines))
        except Exception:
            return []

    return []


def _publish_questions_to_exam(exam_id, questions):
    if not questions:
        raise ValueError("No parsable questions were found for publishing.")

    exam = DatabaseConnection.execute_query(
        "SELECT id FROM exams WHERE id=%s",
        (exam_id,),
        fetch_one=True,
    )
    if not exam:
        raise ValueError("Exam not found for question publishing.")

    DatabaseConnection.execute_update("DELETE FROM exam_questions WHERE exam_id=%s", (exam_id,))

    rows = []
    for index, question in enumerate(questions, start=1):
        rows.append((exam_id, index, question, "short_answer", 1, index))

    DatabaseConnection.execute_many(
        """
        INSERT INTO exam_questions(exam_id, question_number, question_text, question_type, marks, display_order)
        VALUES(%s, %s, %s, %s, %s, %s)
        """,
        rows,
    )
    return len(rows)


def admin_token_required(func):
    @wraps(func)
    def decorated(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "")
        parts = auth_header.split(" ")
        if len(parts) != 2 or parts[0].lower() != "bearer":
            return jsonify({"error": "Admin token is required"}), 401

        secret = str(current_app.config.get("JWT_SECRET") or current_app.config.get("SECRET_KEY", "secd_secret_key"))
        try:
            payload = jwt.decode(parts[1], secret, algorithms=["HS256"])
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "Admin token has expired"}), 401
        except jwt.InvalidTokenError:
            return jsonify({"error": "Invalid admin token"}), 401

        if payload.get("role") not in {"admin", "auditor", "moderator"}:
            return jsonify({"error": "Insufficient permissions"}), 403

        request.admin = payload
        return func(*args, **kwargs)

    return decorated


@admin_bp.route("/login", methods=["POST"])
def admin_login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password:
        return jsonify({"error": "Email and password are required"}), 400

    admin = get_admin_by_email(email)
    if not admin or not check_password_hash(admin["password_hash"], password) or not admin["is_active"]:
        return jsonify({"error": "Invalid credentials"}), 401

    if current_app.config.get("ADMIN_MFA_REQUIRED", True):
        challenge = create_admin_mfa_challenge(admin["admin_id"])
        payload = {
            "mfa_required": True,
            "challenge_token": challenge["challenge_token"],
            "delivery_channel": "secure_admin_code",
            "expires_in_seconds": challenge["expires_in_seconds"],
            "user": {"name": admin["name"], "email": admin["email"], "role": admin["role"], "id": admin["user_id"]},
        }
        if current_app.config.get("DEBUG"):
            payload["debug_otp"] = challenge["otp"]
        return jsonify(payload), 200

    secret = str(current_app.config.get("JWT_SECRET") or current_app.config.get("SECRET_KEY", "secd_secret_key"))
    token = jwt.encode(
        {
            "email": admin["email"],
            "role": admin["role"],
            "admin_id": admin["admin_id"],
            "user_id": admin["user_id"],
            "exp": datetime.now(timezone.utc) + timedelta(hours=24),
        },
        secret,
        algorithm="HS256",
    )

    return jsonify(
        {
            "token": token,
            "user": {
                "name": admin["name"],
                "email": admin["email"],
                "role": admin["role"],
                "id": admin["user_id"],
            },
        }
    ), 200


@admin_bp.route("/verify-mfa", methods=["POST"])
def verify_admin_mfa():
    data = request.get_json(silent=True) or {}
    challenge_token = (data.get("challenge_token") or "").strip()
    otp = (data.get("otp") or "").strip()

    if not challenge_token or not otp:
        return jsonify({"error": "Challenge token and MFA code are required"}), 400

    try:
        admin_id = verify_admin_mfa_challenge(challenge_token, otp)
    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    admin_record = get_admin_by_email((data.get("email") or "").strip().lower()) if data.get("email") else None
    if not admin_record or admin_record.get("admin_id") != admin_id:
        admin_record = get_admin_by_id(admin_id)
    
    # Verify admin record exists before proceeding
    if not admin_record:
        return jsonify({"error": "Admin user not found"}), 401

    try:
        secret = str(current_app.config.get("JWT_SECRET") or current_app.config.get("SECRET_KEY", "secd_secret_key"))
        token = jwt.encode(
            {
                "email": admin_record["email"],
                "role": admin_record["role"],
                "admin_id": admin_record["admin_id"],
                "user_id": admin_record["user_id"],
                "exp": datetime.now(timezone.utc) + timedelta(hours=24),
            },
            secret,
            algorithm="HS256",
        )
    except Exception as e:
        print(f"❌ JWT encoding error: {str(e)}")
        return jsonify({"error": "Failed to generate authentication token"}), 500

    return jsonify({
        "token": token,
        "user": {"name": admin_record["name"], "email": admin_record["email"], "role": admin_record["role"], "id": admin_record["user_id"]},
    }), 200


@admin_bp.route("/logs", methods=["GET"])
@admin_token_required
def logs():
    return jsonify(exam_state.get_incidents()), 200


@admin_bp.route("/exams", methods=["GET"])
@admin_token_required
def exams():
    return jsonify({"exams": exam_state.get_monitoring_data()}), 200


@admin_bp.route("/exams/manage", methods=["GET", "POST"])
@admin_token_required
def manage_exams():
    if request.method == "GET":
        return jsonify({"exams": exam_state.list_exams()}), 200

    data = request.get_json(silent=True) or {}
    required = ["user_id", "exam_name", "exam_code"]
    missing = [field for field in required if not data.get(field)]
    if missing:
        return jsonify({"error": f"Missing required fields: {', '.join(missing)}"}), 400

    exam = exam_state.create_exam(data)
    return jsonify({"exam": exam}), 201


@admin_bp.route("/exams/manage/<int:exam_id>", methods=["PUT", "DELETE"])
@admin_token_required
def manage_exam(exam_id):
    if request.method == "DELETE":
        try:
            result = exam_state.delete_exam(exam_id)
        except ValueError as error:
            return jsonify({"error": str(error)}), 404
        return jsonify(result), 200

    data = request.get_json(silent=True) or {}
    try:
        exam = exam_state.update_exam(exam_id, data)
    except ValueError as error:
        return jsonify({"error": str(error)}), 404
    return jsonify({"exam": exam}), 200


@admin_bp.route("/incidents", methods=["GET"])
@admin_token_required
def incidents():
    exam_id = request.args.get("exam_id", type=int)
    return jsonify({"incidents": exam_state.get_incidents(exam_id)}), 200


@admin_bp.route("/status", methods=["GET"])
@admin_token_required
def status():
    return jsonify(exam_state.get_system_status()), 200


@admin_bp.route("/reports", methods=["GET"])
@admin_token_required
def reports():
    return jsonify({"report": exam_state.get_reports()}), 200


@admin_bp.route("/reports/export", methods=["GET"])
@admin_token_required
def export_reports():
    export_format = request.args.get("format", "json")
    return jsonify(exam_state.export_report(export_format)), 200


@admin_bp.route("/appeals", methods=["GET"])
@admin_token_required
def appeals():
    exam_id = request.args.get("exam_id", type=int)
    status = request.args.get("status")
    return jsonify({"appeals": exam_state.get_appeals(exam_id=exam_id, status=status)}), 200


@admin_bp.route("/appeals/<int:appeal_id>/resolve", methods=["POST"])
@admin_token_required
def resolve_appeal(appeal_id):
    data = request.get_json(silent=True) or {}
    decision = data.get("decision", "reviewed")
    notes = data.get("notes", "")
    try:
        appeal = exam_state.resolve_appeal(appeal_id, decision, notes, actor=request.admin["email"])
    except ValueError as error:
        return jsonify({"error": str(error)}), 404
    return jsonify({"appeal": appeal}), 200


@admin_bp.route("/audit-logs", methods=["GET"])
@admin_token_required
def audit_logs():
    return jsonify({"audit_logs": exam_state.get_audit_logs()}), 200


@admin_bp.route("/system-logs", methods=["GET"])
@admin_token_required
def system_logs():
    return jsonify({"system_logs": exam_state.get_system_logs()}), 200


@admin_bp.route("/security", methods=["GET"])
@admin_token_required
def security_snapshot():
    return jsonify({"security": exam_state.get_security_snapshot()}), 200


@admin_bp.route("/security/reset-halt", methods=["POST"])
@admin_token_required
def reset_security_halt():
    return jsonify({"runtime": exam_state.reset_runtime_state(actor=request.admin["email"])}), 200


@admin_bp.route("/integrations/lms", methods=["GET", "PUT"])
@admin_token_required
def lms_integration():
    secret = current_app.config.get("FILE_ENCRYPTION_KEY")
    if request.method == "GET":
        return jsonify({"lms": LMSService.status(secret)}), 200

    data = request.get_json(silent=True) or {}
    try:
        status = LMSService.configure(data, secret)
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    return jsonify({"message": "LMS integration saved", "lms": status}), 200


@admin_bp.route("/integrations/lms/sync/<int:exam_id>", methods=["POST"])
@admin_token_required
def sync_lms_exam(exam_id):
    secret = current_app.config.get("FILE_ENCRYPTION_KEY")
    try:
        result = LMSService.sync_exam_result(exam_id, secret)
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    except RuntimeError as error:
        return jsonify({"error": str(error)}), 502
    return jsonify({"sync": result}), 200


@admin_bp.route("/rules", methods=["GET", "PUT"])
@admin_token_required
def rules():
    if request.method == "GET":
        return jsonify({"rules": exam_state.get_rules()}), 200

    data = request.get_json(silent=True) or {}
    rules_payload = data.get("rules")
    try:
        rules = exam_state.update_rules(rules_payload)
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    return jsonify({"message": "Rules updated successfully", "rules": rules}), 200


@admin_bp.route("/users", methods=["GET", "POST"])
@admin_token_required
def users():
    if request.method == "GET":
        return jsonify({"users": exam_state.list_users()}), 200

    data = request.get_json(silent=True) or {}
    required = ["name", "email", "password"]
    missing = [field for field in required if not data.get(field)]
    if missing:
        return jsonify({"error": f"Missing required fields: {', '.join(missing)}"}), 400

    user = exam_state.create_user(
        name=data["name"].strip(),
        email=data["email"].strip().lower(),
        password_hash=generate_password_hash(data["password"]),
        phone=(data.get("phone") or "").strip() or None,
        status=data.get("status", "active"),
    )
    return jsonify({"user": user}), 201


@admin_bp.route("/users/<int:user_id>", methods=["PUT", "DELETE"])
@admin_token_required
def user_detail(user_id):
    if request.method == "DELETE":
        try:
            result = exam_state.delete_user(user_id)
        except ValueError as error:
            return jsonify({"error": str(error)}), 404
        return jsonify(result), 200

    data = request.get_json(silent=True) or {}
    try:
        user = exam_state.update_user(
            user_id=user_id,
            name=(data.get("name") or "").strip(),
            email=(data.get("email") or "").strip().lower(),
            phone=(data.get("phone") or "").strip() or None,
            status=data.get("status", "active"),
        )
    except ValueError as error:
        return jsonify({"error": str(error)}), 404
    return jsonify({"user": user}), 200


@admin_bp.route("/users/<int:user_id>/reset-mfa", methods=["POST"])
@admin_token_required
def reset_user_mfa(user_id):
    from routes.auth_routes import reset_candidate_mfa_state

    users = exam_state.list_users()
    if not any(int(candidate["id"]) == int(user_id) for candidate in users):
        return jsonify({"error": "User not found"}), 404

    mfa_status = reset_candidate_mfa_state(user_id)
    return jsonify({"message": "Candidate MFA reset successfully", "user_id": user_id, "mfa_status": mfa_status}), 200


@admin_bp.route("/users/bulk", methods=["POST"])
@admin_token_required
def bulk_user_actions():
    data = request.get_json(silent=True) or {}
    action = (data.get("action") or "").strip().lower()
    user_ids = data.get("user_ids") or []
    if action not in {"activate", "deactivate", "delete"}:
        return jsonify({"error": "Unsupported bulk action"}), 400
    if not isinstance(user_ids, list) or not user_ids:
        return jsonify({"error": "user_ids must be a non-empty array"}), 400

    completed = []
    failed = []
    user_lookup = {int(item["id"]): item for item in exam_state.list_users()}
    for raw_id in user_ids:
        try:
            user_id = int(raw_id)
            if action == "delete":
                exam_state.delete_user(user_id)
            else:
                existing = user_lookup.get(user_id)
                if not existing:
                    raise ValueError("User not found")
                exam_state.update_user(
                    user_id=user_id,
                    name=existing["name"],
                    email=existing["email"],
                    phone=existing.get("phone"),
                    status="active" if action == "activate" else "inactive",
                )
            completed.append(user_id)
        except Exception as error:
            failed.append({"user_id": raw_id, "error": str(error)})

    return jsonify({"action": action, "completed": completed, "failed": failed}), 200


@admin_bp.route("/question-banks", methods=["GET"])
@admin_token_required
def question_banks():
    return jsonify({"question_banks": exam_state.list_question_banks()}), 200


@admin_bp.route("/question-banks/<int:question_bank_id>", methods=["PUT", "DELETE"])
@admin_token_required
def question_bank_detail(question_bank_id):
    if request.method == "DELETE":
        try:
            result = exam_state.delete_question_bank(question_bank_id)
        except ValueError as error:
            return jsonify({"error": str(error)}), 404
        return jsonify(result), 200

    data = request.get_json(silent=True) or {}
    try:
        question_bank = exam_state.update_question_bank(question_bank_id, data)
    except ValueError as error:
        return jsonify({"error": str(error)}), 404
    return jsonify({"question_bank": question_bank}), 200


@admin_bp.route("/upload-question-bank", methods=["POST"])
@admin_token_required
def upload_question_bank():
    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400

    uploaded_file = request.files["file"]
    if uploaded_file.filename == "":
        return jsonify({"error": "No file selected"}), 400
    if not _allowed_file(uploaded_file.filename):
        return jsonify({"error": "Unsupported file type"}), 400

    upload_root = current_app.config.get("UPLOAD_FOLDER", "uploads")
    question_bank_dir = os.path.join(upload_root, "question_banks")
    os.makedirs(question_bank_dir, exist_ok=True)

    safe_name = secure_filename(uploaded_file.filename)
    extension = safe_name.rsplit(".", 1)[1].lower()
    stored_name = f"{uuid.uuid4().hex}.{extension}.enc"
    stored_path = os.path.join(question_bank_dir, stored_name)
    raw_payload = uploaded_file.read()
    encrypted_payload = encrypt_bytes(raw_payload, current_app.config.get("FILE_ENCRYPTION_KEY"))
    with open(stored_path, "wb") as file_handle:
        file_handle.write(encrypted_payload)

    question_bank = exam_state.create_question_bank(
        {
            "name": request.form.get("name") or os.path.splitext(safe_name)[0],
            "description": request.form.get("description"),
            "original_filename": safe_name,
            "stored_filename": stored_name,
            "file_size": os.path.getsize(stored_path),
            "mime_type": uploaded_file.mimetype,
            "uploaded_by": request.admin.get("user_id"),
            "access_window_start": request.form.get("access_window_start") or None,
            "access_window_end": request.form.get("access_window_end") or None,
            "is_active": True,
            "is_encrypted": True,
            "encryption_key_version": "v1",
        }
    )
    exam_state.log_question_bank_access(question_bank["id"], accessed_by=request.admin.get("user_id"), access_type="upload")

    # Parse questions from uploaded file
    parsed_questions = []
    try:
        print(f"[DEBUG] Parsing questions from {safe_name}")
        parsed_questions = _parse_questions_from_upload(safe_name, raw_payload)
        print(f"[DEBUG] Parsed {len(parsed_questions)} questions")
    except Exception as parse_error:
        print(f"[ERROR] Failed to parse questions: {str(parse_error)}")

    published_exam_id = request.form.get("exam_id", type=int)
    questions_published = 0
    publish_warning = None
    published_exams = []
    
    # AUTO-PUBLISH: If questions were parsed, publish to ALL exams
    if parsed_questions:
        print(f"[DEBUG] Auto-publishing {len(parsed_questions)} questions to all exams")
        try:
            # Get ALL exams from the database
            all_exams = DatabaseConnection.execute_query("SELECT id FROM exams")
            print(f"[DEBUG] Found {len(all_exams) if all_exams else 0} exams to publish to")
            
            if all_exams:
                all_exam_ids = [e["id"] for e in all_exams]
                # Use the backend method to publish questions
                result = exam_state.publish_questions_to_exams(parsed_questions, all_exam_ids)
                questions_published = result.get("published", 0)
                published_exams = result.get("exams", [])
                print(f"[DEBUG] Published to exams: {published_exams}")
            else:
                publish_warning = "No exams found to publish questions to. Create an exam first."
        except Exception as publish_error:
            print(f"[ERROR] Auto-publish failed: {str(publish_error)}")
            publish_warning = f"Questions parsed but auto-publish failed: {str(publish_error)}"
    else:
        publish_warning = "No questions were parsed from the uploaded file. Ensure the file is in JSON, CSV, or TXT format."

    # Also try to publish to specific exam_id if requested
    if published_exam_id and not published_exams:  # Only if auto-publish didn't already handle it
        try:
            print(f"[DEBUG] Also publishing to specific exam_id: {published_exam_id}")
            specific_result = _publish_questions_to_exam(published_exam_id, parsed_questions)
            questions_published = specific_result
        except Exception as error:
            print(f"[DEBUG] Specific exam publish failed: {str(error)}")

    return jsonify({
        "message": "Question bank uploaded successfully",
        "file_name": safe_name,
        "stored_name": stored_name,
        "size": os.path.getsize(stored_path),
        "uploaded_by": request.admin["email"],
        "question_bank": question_bank,
        "questions_parsed": len(parsed_questions),
        "published_to_exams": published_exams,
        "questions_published": questions_published,
        "publish_warning": publish_warning,
    }), 201


@admin_bp.route("/publish-questions-to-exams", methods=["POST"])
@admin_token_required
def publish_questions_to_exams_endpoint():
    """
    Publish questions to specific exams
    
    Request body:
    {
        "questions": ["Question 1", "Question 2", ...],
        "exam_ids": [1, 2, 3, ...],
        "publish_to_all_user_exams": false,
        "user_ids": [1, 2] (optional, for publish_to_all_user_exams)
    }
    """
    data = request.get_json(silent=True) or {}
    
    publish_to_all = data.get("publish_to_all_user_exams", False)
    exam_ids = data.get("exam_ids", [])
    questions = data.get("questions", [])
    user_ids = data.get("user_ids", [])
    
    if not questions:
        return jsonify({"error": "Questions are required"}), 400
    
    if not publish_to_all and not exam_ids:
        return jsonify({"error": "Either exam_ids or publish_to_all_user_exams must be provided"}), 400
    
    try:
        if publish_to_all:
            # Get all exams for specified users
            if user_ids:
                placeholders = ",".join(["%s"] * len(user_ids))
                exams = DatabaseConnection.execute_query(
                    f"SELECT id FROM exams WHERE user_id IN ({placeholders})",
                    user_ids
                )
            else:
                exams = DatabaseConnection.execute_query("SELECT id FROM exams")
            
            target_exam_ids = [e["id"] for e in (exams or [])]
        else:
            target_exam_ids = exam_ids
        
        result = exam_state.publish_questions_to_exams(questions, target_exam_ids)
        return jsonify({
            "message": "Questions published successfully",
            "result": result,
            "admin": request.admin["email"]
        }), 200
    except Exception as error:
        return jsonify({"error": str(error)}), 400


@admin_bp.route("/question-banks/<int:question_bank_id>/publish-to-exams", methods=["POST"])
@admin_token_required
def publish_question_bank_to_exams(question_bank_id):
    """
    Publish a question bank to multiple exams
    
    Request body:
    {
        "publish_to": "all_user_exams" | "specific_exams",
        "exam_ids": [1, 2, 3, ...] (if publish_to="specific_exams"),
        "user_ids": [1, 2] (if publish_to="all_user_exams", optional - if not provided, publishes to all exams)
    }
    """
    data = request.get_json(silent=True) or {}
    
    publish_to = data.get("publish_to", "all_user_exams")
    exam_ids = data.get("exam_ids", [])
    user_ids = data.get("user_ids", [])
    
    try:
        if publish_to == "all_user_exams":
            result = exam_state.publish_question_bank_to_all_user_exams(question_bank_id, user_ids or None)
        elif publish_to == "specific_exams" and exam_ids:
            # Read and parse the question bank
            qb = DatabaseConnection.execute_query(
                "SELECT * FROM question_banks WHERE id=%s",
                (question_bank_id,),
                fetch_one=True,
            )
            if not qb:
                return jsonify({"error": "Question bank not found"}), 404
            
            upload_root = current_app.config.get("UPLOAD_FOLDER", "uploads")
            question_bank_dir = os.path.join(upload_root, "question_banks")
            full_path = os.path.join(question_bank_dir, qb.get("stored_filename"))
            
            if not os.path.exists(full_path):
                return jsonify({"error": "Question bank file not found"}), 404
            
            with open(full_path, "rb") as f:
                encrypted_data = f.read()
            
            decryption_key = current_app.config.get("FILE_ENCRYPTION_KEY")
            from utils.secure_store import decrypt_bytes
            raw_payload = decrypt_bytes(encrypted_data, decryption_key)
            
            parsed_questions = _parse_questions_from_upload(qb.get("original_filename", ""), raw_payload)
            if not parsed_questions:
                return jsonify({"error": "No questions found in question bank"}), 400
            
            result = exam_state.publish_questions_to_exams(parsed_questions, exam_ids)
        else:
            return jsonify({"error": "Invalid publish_to option or missing exam_ids"}), 400
        
        return jsonify({
            "message": "Question bank published successfully",
            "question_bank_id": question_bank_id,
            "result": result,
            "admin": request.admin["email"]
        }), 200
    except Exception as error:
        return jsonify({"error": str(error)}), 400


@admin_bp.route("/exams/with-no-questions", methods=["GET"])
@admin_token_required
def exams_without_questions():
    """
    Get list of exams that don't have questions yet (optionally filtered by user_ids)
    
    Query parameters:
    - user_ids: Comma-separated list of user IDs (optional)
    """
    user_ids_param = request.args.get("user_ids", "").strip()
    user_ids = None
    
    if user_ids_param:
        try:
            user_ids = [int(uid.strip()) for uid in user_ids_param.split(",") if uid.strip()]
        except (ValueError, TypeError):
            return jsonify({"error": "Invalid user_ids format"}), 400
    
    try:
        exams = exam_state.get_exams_without_questions(user_ids)
        return jsonify({
            "exams": exams,
            "count": len(exams) if exams else 0,
            "filter": {"user_ids": user_ids}
        }), 200
    except Exception as error:
        return jsonify({"error": str(error)}), 400


@admin_bp.route("/publish-questions-to-users", methods=["POST"])
@admin_token_required
def publish_questions_to_users():
    """
    Publish questions to specific users by their email addresses
    Questions will be published to ALL exams of the specified users
    and randomized per exam
    
    Request body:
    {
        "user_emails": ["user@test.com", "student@secd.com"],
        "questions": ["Question 1", "Question 2", ...] (optional - if not provided, reads from file)
    }
    """
    print(f"[DEBUG] publish_questions_to_users endpoint called")
    data = request.get_json(silent=True) or {}
    print(f"[DEBUG] Request data: {data}")
    
    user_emails = data.get("user_emails", [])
    questions = data.get("questions", [])
    print(f"[DEBUG] user_emails: {user_emails}, questions count: {len(questions)}")
    
    if not user_emails or not isinstance(user_emails, list):
        return jsonify({"error": "user_emails must be a non-empty array"}), 400
    
    if not questions or not isinstance(questions, list):
        return jsonify({"error": "questions must be a non-empty array"}), 400
    
    try:
        print(f"[DEBUG] Looking up users: {user_emails}")
        # Get user IDs from emails
        user_records = []
        for email in user_emails:
            print(f"[DEBUG] Querying user with email: {email}")
            user = DatabaseConnection.execute_query(
                "SELECT id, email FROM users WHERE email=%s",
                (email,),
                fetch_one=True,
            )
            print(f"[DEBUG] User result for {email}: {user}")
            if user:
                user_records.append(user)
        
        print(f"[DEBUG] Found {len(user_records)} users")
        if not user_records:
            return jsonify({"error": f"No users found for provided emails"}), 404
        
        # Get all exams for these users
        user_ids = [u["id"] for u in user_records]
        print(f"[DEBUG] User IDs: {user_ids}")
        
        placeholders = ",".join(["%s"] * len(user_ids))
        print(f"[DEBUG] Query placeholders: {placeholders}")
        
        exams = DatabaseConnection.execute_query(
            f"SELECT id, user_id FROM exams WHERE user_id IN ({placeholders})",
            user_ids
        )
        print(f"[DEBUG] Found {len(exams) if exams else 0} exams")
        
        if not exams:
            return jsonify({"error": "No exams found for specified users"}), 404
        
        exam_ids = [e["id"] for e in exams]
        print(f"[DEBUG] Exam IDs: {exam_ids}")
        print(f"[DEBUG] Publishing {len(questions)} questions to {len(exam_ids)} exams")
        
        # Publish questions to all exams
        result = exam_state.publish_questions_to_exams(questions, exam_ids)
        print(f"[DEBUG] Publish result: {result}")
        
        return jsonify({
            "message": "Questions published successfully to all user exams",
            "users_count": len(user_records),
            "users": [{"id": u["id"], "email": u["email"]} for u in user_records],
            "exams_count": len(exam_ids),
            "exams": exam_ids,
            "result": result,
            "admin": request.admin["email"]
        }), 200
    
    except Exception as error:
        print(f"[ERROR] Exception in publish_questions_to_users: {str(error)}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(error)}), 400


# ═══════════════════════════════════════════════════════════════════════════
# VIDEO RECORDING ROUTES - Download and manage recorded videos
# ═══════════════════════════════════════════════════════════════════════════

@admin_bp.route("/videos/list", methods=["GET"])
@admin_token_required
def list_recorded_videos():
    """
    List all recorded videos for exams
    
    Query parameters:
    - exam_id: Filter by exam ID (optional)
    - candidate_id: Filter by candidate ID (optional)
    - status: Filter by status (recording, processing, completed, failed, archived)
    """
    exam_id = request.args.get("exam_id", type=int)
    candidate_id = request.args.get("candidate_id", type=int)
    status_filter = request.args.get("status", "").strip()
    
    try:
        query = "SELECT * FROM recorded_videos WHERE 1=1"
        params = []
        
        if exam_id:
            query += " AND exam_id=%s"
            params.append(exam_id)
        
        if candidate_id:
            query += " AND candidate_id=%s"
            params.append(candidate_id)
        
        if status_filter:
            query += " AND status=%s"
            params.append(status_filter)
        
        query += " ORDER BY created_at DESC LIMIT 100"
        
        videos = DatabaseConnection.execute_query(query, params)
        
        return jsonify({
            "message": "Videos retrieved successfully",
            "count": len(videos) if videos else 0,
            "videos": videos if videos else []
        }), 200
        
    except Exception as error:
        return jsonify({"error": f"Failed to retrieve videos: {str(error)}"}), 500


@admin_bp.route("/videos/exam/<int:exam_id>", methods=["GET"])
@admin_token_required
def list_exam_videos(exam_id):
    """
    List all recorded videos for a specific exam
    """
    try:
        query = """
        SELECT rv.*, u.name as candidate_name, u.email as candidate_email
        FROM recorded_videos rv
        LEFT JOIN users u ON rv.candidate_id = u.id
        WHERE rv.exam_id = %s
        ORDER BY rv.created_at DESC
        """
        
        videos = DatabaseConnection.execute_query(query, (exam_id,))
        
        return jsonify({
            "message": f"Videos for exam {exam_id} retrieved successfully",
            "exam_id": exam_id,
            "count": len(videos) if videos else 0,
            "videos": videos if videos else []
        }), 200
        
    except Exception as error:
        return jsonify({"error": f"Failed to retrieve exam videos: {str(error)}"}), 500


@admin_bp.route("/videos/download/<int:video_id>", methods=["GET"])
@admin_token_required
def download_video(video_id):
    """
    Download a recorded video file with proper streaming
    
    Returns: MP4 video file  
    """
    try:
        # Get video metadata from database
        video = DatabaseConnection.execute_query(
            "SELECT * FROM recorded_videos WHERE id=%s",
            (video_id,),
            fetch_one=True
        )
        
        if not video:
            print(f"⚠️ Video not found: id={video_id}")
            return jsonify({"error": "Video not found"}), 404
        
        file_path = video.get("file_path")
        print(f"📥 Download request: video_id={video_id}, file_path={file_path}")
        
        if not file_path:
            print(f"❌ No file_path in database for video {video_id}")
            return jsonify({"error": "Video file path not found in database"}), 404
        
        # Normalize path for current OS
        file_path = os.path.normpath(file_path)
        print(f"✓ Normalized path: {file_path}")
        
        if not os.path.exists(file_path):
            print(f"❌ Video file not found on disk: {file_path}")
            # Return helpful message indicating file is missing and offer cleanup option
            return jsonify({
                "error": "Video file not found on disk",
                "details": "The video was likely deleted. Use admin cleanup to remove this database entry.",
                "video_id": video_id
            }), 404
        
        # Verify file is readable before attempting to send
        if not os.path.isfile(file_path):
            print(f"❌ Path is not a file: {file_path}")
            return jsonify({"error": "Invalid video file path"}), 500
            
        if not os.access(file_path, os.R_OK):
            print(f"❌ Cannot read video file (permission denied): {file_path}")
            return jsonify({"error": "Cannot read video file (permission denied)"}), 500
        
        file_size = os.path.getsize(file_path)
        print(f"✓ File exists and is readable: {file_size} bytes")
        
        if file_size == 0:
            print(f"⚠️ Video file is empty: {file_path}")
            return jsonify({"error": "Video file is empty"}), 400
        
        # Update download metadata BEFORE sending file
        update_query = """
        UPDATE recorded_videos
        SET admin_downloaded=TRUE, downloaded_by=%s, downloaded_at=NOW()
        WHERE id=%s
        """
        
        # Get admin ID from token
        admin_id = request.admin.get("admin_id")
        try:
            DatabaseConnection.execute_update(update_query, (admin_id, video_id))
            print(f"✓ Updated download metadata for video {video_id}")
        except Exception as db_error:
            # Log but don't fail download if metadata update fails
            print(f"⚠️ Failed to update download metadata: {str(db_error)}")
        
        # Send file with proper streaming
        from flask import send_file
        filename = video.get("video_filename", f"video_{video_id}.mp4")
        
        print(f"📤 Sending file: {filename} ({file_size} bytes)")
        
        # Open file and send with proper headers
        try:
            response = send_file(
                file_path,
                as_attachment=True,
                download_name=filename,
                mimetype="video/mp4"
            )
            # Add headers to ensure proper download
            response.headers['Access-Control-Expose-Headers'] = 'Content-Disposition'
            print(f"✓ File sent successfully")
            return response
        except Exception as send_error:
            print(f"❌ Error sending file: {str(send_error)}")
            raise
        
    except Exception as error:
        print(f"❌ Download video error: {str(error)}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": f"Download failed: {str(error)}"}), 500


@admin_bp.route("/videos/<int:video_id>/info", methods=["GET"])
@admin_token_required
def get_video_info(video_id):
    """
    Get detailed information about a recorded video
    """
    try:
        query = """
        SELECT rv.*, 
               u.name as candidate_name, u.email as candidate_email,
               e.exam_name, e.exam_code,
               CASE WHEN admin.user_id IS NOT NULL THEN admin.user_id END as downloaded_by_id
        FROM recorded_videos rv
        LEFT JOIN users u ON rv.candidate_id = u.id
        LEFT JOIN exams e ON rv.exam_id = e.id
        LEFT JOIN admin_users admin ON rv.downloaded_by = admin.id
        WHERE rv.id = %s
        """
        
        video = DatabaseConnection.execute_query(query, (video_id,), fetch_one=True)
        
        if not video:
            return jsonify({"error": "Video not found"}), 404
        
        # Check if file exists
        file_exists = os.path.exists(video.get("file_path", ""))
        
        return jsonify({
            "message": "Video information retrieved successfully",
            "video": {
                **video,
                "file_exists": file_exists,
                "file_size_mb": video.get("file_size", 0) / (1024 * 1024)
            }
        }), 200
        
    except Exception as error:
        return jsonify({"error": f"Failed to retrieve video info: {str(error)}"}), 500


@admin_bp.route("/cleanup/orphaned-records", methods=["GET"])
@admin_token_required
def get_orphaned_records():
    """
    Get list of orphaned video records (database entries with missing files)
    
    Returns: List of videos where file_path doesn't exist on disk
    """
    try:
        # Query all recorded videos
        query = """
        SELECT id, exam_id, candidate_id, file_path, video_filename, 
               created_at, file_size, status
        FROM recorded_videos
        WHERE status != 'archived'
        ORDER BY created_at DESC
        """
        
        videos = DatabaseConnection.execute_query(query, fetch_one=False)
        
        if not videos:
            return jsonify({
                "message": "No videos found",
                "orphaned_count": 0,
                "orphaned_records": []
            }), 200
        
        orphaned = []
        accessible = 0
        
        for video in videos:
            file_path = video.get("file_path")
            
            # Check if file exists
            if file_path and os.path.exists(file_path) and os.path.isfile(file_path):
                accessible += 1
            else:
                orphaned.append({
                    "id": video.get("id"),
                    "exam_id": video.get("exam_id"),
                    "candidate_id": video.get("candidate_id"),
                    "video_filename": video.get("video_filename"),
                    "file_path": file_path,
                    "created_at": video.get("created_at"),
                    "file_size_mb": round(video.get("file_size", 0) / (1024 * 1024), 2),
                    "status": video.get("status"),
                    "reason": "File not found on disk" if not file_path else "File deleted from disk"
                })
        
        print(f"📊 Cleanup scan: {len(videos)} total, {accessible} accessible, {len(orphaned)} orphaned")
        
        return jsonify({
            "message": "Orphaned records retrieved successfully",
            "total_videos": len(videos),
            "accessible_count": accessible,
            "orphaned_count": len(orphaned),
            "orphaned_records": orphaned
        }), 200
        
    except Exception as error:
        print(f"❌ Error retrieving orphaned records: {str(error)}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": f"Failed to retrieve orphaned records: {str(error)}"}), 500


@admin_bp.route("/cleanup/orphaned-records/delete", methods=["POST"])
@admin_token_required
def delete_orphaned_records():
    """
    Delete orphaned video records from database
    
    Request body (JSON):
    {
        "video_ids": [1, 2, 3],  // or "all" string to delete all orphaned
        "reason": "Manual deletion reason (optional)"
    }
    
    Returns: Number of records deleted
    """
    try:
        data = request.get_json() or {}
        video_ids = data.get("video_ids", [])
        reason = data.get("reason", "Cleanup utility")
        admin_id = request.admin.get("admin_id")
        
        if not video_ids:
            return jsonify({"error": "No video IDs provided"}), 400
        
        # Handle "all" special value
        if isinstance(video_ids, str) and video_ids.lower() == "all":
            print("🔍 Finding all orphaned records for deletion...")
            
            query = """
            SELECT id, file_path FROM recorded_videos
            WHERE status != 'archived'
            """
            videos = DatabaseConnection.execute_query(query, fetch_one=False)
            
            video_ids = []
            for video in videos:
                file_path = video.get("file_path")
                if file_path and not os.path.exists(file_path):
                    video_ids.append(video.get("id"))
                elif not file_path:
                    video_ids.append(video.get("id"))
        
        if not video_ids:
            return jsonify({
                "message": "No orphaned records found to delete",
                "deleted_count": 0
            }), 200
        
        # Delete records
        deleted_count = 0
        failed_ids = []
        
        for video_id in video_ids:
            try:
                # Mark as archived instead of hard delete (safer approach)
                update_query = """
                UPDATE recorded_videos
                SET status='archived', updated_at=NOW()
                WHERE id=%s
                """
                DatabaseConnection.execute_update(update_query, (video_id,))
                deleted_count += 1
                print(f"✓ Archived orphaned video: {video_id}")
                
            except Exception as e:
                print(f"❌ Failed to archive video {video_id}: {str(e)}")
                failed_ids.append(video_id)
        
        print(f"🗑️ Cleanup completed: {deleted_count} archived, {len(failed_ids)} failed")
        
        return jsonify({
            "message": "Orphaned records cleaned up successfully",
            "deleted_count": deleted_count,
            "failed_count": len(failed_ids),
            "failed_ids": failed_ids,
            "admin_id": admin_id,
            "reason": reason
        }), 200
        
    except Exception as error:
        print(f"❌ Error deleting orphaned records: {str(error)}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": f"Failed to delete orphaned records: {str(error)}"}), 500


@admin_bp.route("/videos/<int:video_id>/delete", methods=["DELETE"])
@admin_token_required
def delete_video(video_id):
    """
    Delete a recorded video (marks as archived, optionally deletes file)
    
    Query parameters:
    - delete_file: If 'true', also deletes the video file from disk
    """
    try:
        # Get video metadata
        video = DatabaseConnection.execute_query(
            "SELECT * FROM recorded_videos WHERE id=%s",
            (video_id,),
            fetch_one=True
        )
        
        if not video:
            return jsonify({"error": "Video not found"}), 404
        
        delete_file = request.args.get("delete_file", "false").lower() == "true"
        
        # Update database FIRST (more critical than file deletion)
        try:
            update_query = """
            UPDATE recorded_videos
            SET status='archived', updated_at=NOW()
            WHERE id=%s
            """
            DatabaseConnection.execute_update(update_query, (video_id,))
        except Exception as db_error:
            print(f"\u274c Error updating database: {str(db_error)}")
            return jsonify({"error": "Failed to archive video in database"}), 500
        
        # Delete file if requested (non-critical if it fails)
        file_deleted = False
        if delete_file and video.get("file_path"):
            try:
                if os.path.exists(video["file_path"]):
                    os.remove(video["file_path"])
                    file_deleted = True
                    print(f"\ud83d\uddd1\ufe0f Video file deleted: {video['file_path']}")
            except Exception as e:
                print(f"\u26a0\ufe0f Error deleting video file: {str(e)}")
        
        return jsonify({
            "message": "Video archived successfully",
            "video_id": video_id,
            "file_deleted": file_deleted
        }), 200
        
    except Exception as error:
        print(f"\u274c Delete video error: {str(error)}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": f"Failed to delete video: {str(error)}"}), 500


@admin_bp.route("/mfa/check-videos", methods=["GET"])
@admin_token_required
def list_mfa_check_videos():
    """
    List all MFA check videos (environment and mobile distancing)
    
    Query parameters:
    - check_type: Filter by 'environment' or 'mobile_distancing'
    - user_id: Filter by user ID
    - limit: Maximum records to return (default 100)
    """
    check_type = request.args.get("check_type", "").strip()
    user_id = request.args.get("user_id", type=int)
    limit = request.args.get("limit", type=int, default=100)
    
    try:
        query = """
        SELECT mcv.*, u.name as user_name, u.email as user_email
        FROM mfa_check_videos mcv
        LEFT JOIN users u ON mcv.user_id = u.id
        WHERE 1=1
        """
        params = []
        
        if check_type:
            query += " AND mcv.check_type=%s"
            params.append(check_type)
        
        if user_id:
            query += " AND mcv.user_id=%s"
            params.append(user_id)
        
        query += f" ORDER BY mcv.created_at DESC LIMIT {min(limit, 500)}"
        
        videos = DatabaseConnection.execute_query(query, params)
        
        # Group by check type
        environment_videos = [v for v in (videos or []) if v.get("check_type") == "environment"]
        mobile_distance_videos = [v for v in (videos or []) if v.get("check_type") == "mobile_distancing"]
        
        return jsonify({
            "message": "MFA check videos retrieved successfully",
            "total_count": len(videos) if videos else 0,
            "environment_check": {
                "count": len(environment_videos),
                "videos": environment_videos
            },
            "mobile_distancing": {
                "count": len(mobile_distance_videos),
                "videos": mobile_distance_videos
            }
        }), 200
        
    except Exception as error:
        return jsonify({"error": f"Failed to retrieve MFA check videos: {str(error)}"}), 500


@admin_bp.route("/mfa/check-videos/<int:video_id>/info", methods=["GET"])
@admin_token_required
def get_mfa_video_info(video_id):
    """Get detailed information about an MFA check video"""
    try:
        query = """
        SELECT mcv.*, u.name as user_name, u.email as user_email
        FROM mfa_check_videos mcv
        LEFT JOIN users u ON mcv.user_id = u.id
        WHERE mcv.id=%s
        """
        
        video = DatabaseConnection.execute_query(query, (video_id,), fetch_one=True)
        
        if not video:
            return jsonify({"error": "MFA check video not found"}), 404
        
        # Check if file exists
        file_exists = os.path.exists(video.get("file_path", ""))
        
        return jsonify({
            "message": "MFA video information retrieved successfully",
            "video": {
                **video,
                "file_exists": file_exists,
                "file_size_mb": video.get("file_size", 0) / (1024 * 1024),
                "check_type_label": "Environment Check" if video.get("check_type") == "environment" else "Mobile Distancing"
            }
        }), 200
        
    except Exception as error:
        return jsonify({"error": f"Failed to retrieve MFA video info: {str(error)}"}), 500


@admin_bp.route("/mfa/check-videos/<int:video_id>/download", methods=["GET"])
@admin_token_required
def download_mfa_video(video_id):
    """Download an MFA check video file"""
    try:
        # Get video metadata from database
        video = DatabaseConnection.execute_query(
            "SELECT * FROM mfa_check_videos WHERE id=%s",
            (video_id,),
            fetch_one=True
        )
        
        if not video:
            return jsonify({"error": "MFA check video not found"}), 404
        
        file_path = video.get("file_path")
        if not os.path.exists(file_path):
            return jsonify({"error": "Video file not found on disk"}), 404
        
        # Verify file is readable
        if not os.path.isfile(file_path) or not os.access(file_path, os.R_OK):
            return jsonify({"error": "Cannot read video file"}), 500
        
        # Update status to indicate it was viewed
        try:
            DatabaseConnection.execute_update(
                "UPDATE mfa_check_videos SET status='verified' WHERE id=%s",
                (video_id,)
            )
        except Exception as db_error:
            print(f"⚠️ Failed to update MFA video status: {str(db_error)}")
        
        # Send file
        from flask import send_file
        check_type = video.get("check_type", "check")
        timestamp = video.get("created_at", "")
        filename = f"mfa_{check_type}_{timestamp}.webm"
        
        return send_file(
            file_path,
            as_attachment=True,
            download_name=filename,
            mimetype="video/webm"
        )
        
    except Exception as error:
        print(f"❌ Download MFA video error: {str(error)}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": f"Failed to download MFA video: {str(error)}"}), 500


@admin_bp.route("/mfa/check-videos/<int:video_id>/delete", methods=["DELETE"])
@admin_token_required
def delete_mfa_video(video_id):
    """Delete an MFA check video"""
    try:
        # Get video metadata
        video = DatabaseConnection.execute_query(
            "SELECT * FROM mfa_check_videos WHERE id=%s",
            (video_id,),
            fetch_one=True
        )
        
        if not video:
            return jsonify({"error": "MFA check video not found"}), 404
        
        delete_file = request.args.get("delete_file", "false").lower() == "true"
        
        # Mark as deleted in database
        try:
            DatabaseConnection.execute_update(
                "UPDATE mfa_check_videos SET status='flagged' WHERE id=%s",
                (video_id,)
            )
        except Exception as db_error:
            print(f"❌ Error updating database: {str(db_error)}")
            return jsonify({"error": "Failed to delete MFA video from database"}), 500
        
        # Delete file if requested
        file_deleted = False
        if delete_file and video.get("file_path"):
            try:
                if os.path.exists(video["file_path"]):
                    os.remove(video["file_path"])
                    file_deleted = True
                    print(f"🗑️ MFA video file deleted: {video['file_path']}")
            except Exception as e:
                print(f"⚠️ Error deleting MFA video file: {str(e)}")
        
        return jsonify({
            "message": "MFA check video deleted successfully",
            "video_id": video_id,
            "file_deleted": file_deleted
        }), 200
        
    except Exception as error:
        print(f"❌ Delete MFA video error: {str(error)}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": f"Failed to delete MFA video: {str(error)}"}), 500


@admin_bp.route("/mfa/check-videos/stats", methods=["GET"])
@admin_token_required
def mfa_videos_stats():
    """Get statistics about MFA check videos"""
    try:
        # Overall stats
        stats_query = """
        SELECT 
            check_type,
            COUNT(*) as total_videos,
            SUM(file_size) as total_size,
            MIN(created_at) as earliest,
            MAX(created_at) as latest,
            SUM(CASE WHEN status='verified' THEN 1 ELSE 0 END) as verified_count,
            SUM(CASE WHEN status='flagged' THEN 1 ELSE 0 END) as flagged_count
        FROM mfa_check_videos
        GROUP BY check_type
        """
        
        stats = DatabaseConnection.execute_query(stats_query)
        
        return jsonify({
            "message": "MFA video statistics retrieved successfully",
            "statistics": stats if stats else []
        }), 200
        
    except Exception as error:
        return jsonify({"error": f"Failed to retrieve MFA video stats: {str(error)}"}), 500
    """
    Get statistics about recorded videos
    
    Returns: Total count, total size, status breakdown, etc.
    """
    try:
        # Overall stats
        stats_query = """
        SELECT 
            COUNT(*) as total_videos,
            SUM(file_size) as total_size,
            AVG(duration_seconds) as avg_duration,
            MIN(created_at) as earliest_recording,
            MAX(created_at) as latest_recording
        FROM recorded_videos
        """
        
        stats = DatabaseConnection.execute_query(stats_query, fetch_one=True)
        
        # Status breakdown
        status_query = """
        SELECT status, COUNT(*) as count, SUM(file_size) as total_size
        FROM recorded_videos
        GROUP BY status
        """
        
        status_breakdown = DatabaseConnection.execute_query(status_query)
        
        # Downloaded videos
        download_query = """
        SELECT COUNT(*) as downloaded_count, SUM(file_size) as downloaded_size
        FROM recorded_videos
        WHERE admin_downloaded = TRUE
        """
        
        download_stats = DatabaseConnection.execute_query(download_query, fetch_one=True)
        
        return jsonify({
            "message": "Video statistics retrieved successfully",
            "statistics": {
                "overall": {
                    "total_videos": stats.get("total_videos", 0),
                    "total_size_mb": (stats.get("total_size", 0) or 0) / (1024 * 1024),
                    "average_duration_seconds": stats.get("avg_duration") or 0,
                    "earliest_recording": stats.get("earliest_recording"),
                    "latest_recording": stats.get("latest_recording"),
                },
                "by_status": status_breakdown,
                "downloads": {
                    "downloaded_count": download_stats.get("downloaded_count", 0),
                    "downloaded_size_mb": (download_stats.get("downloaded_size", 0) or 0) / (1024 * 1024),
                }
            }
        }), 200
        
    except Exception as error:
        return jsonify({"error": f"Failed to retrieve video stats: {str(error)}"}), 500


# ═══════════════════════════════════════════════════════════════════════════
# DEBUG ENDPOINT - Test video recording with sample frames
# ═══════════════════════════════════════════════════════════════════════════

@admin_bp.route("/test/create-sample-video", methods=["POST"])
@admin_token_required
def create_sample_video():
    """
    DEBUG ENDPOINT: Creates a test video file to verify recording system works
    This endpoint generates sample frames and saves them as an MP4 video
    """
    try:
        import cv2
        import numpy as np
        from utils.video_recorder import VideoRecorder
        from realtime.socket_hub import _save_recorded_video_metadata
        
        print("🧪 Creating test video...")
        
        # Create test recorder
        exam_id = 999
        candidate_id = 9999
        candidate_email = "test@example.com"
        
        recorder = VideoRecorder(exam_id, candidate_id, candidate_email, fps=30, width=640, height=360)
        
        # Generate 30 sample JPEG frames (1 second at 30 FPS)
        import base64
        for frame_num in range(30):
            # Create a simple frame with text
            frame = np.ones((360, 640, 3), dtype=np.uint8) * 100  # Gray background
            
            # Add some variation based on frame number
            color = int(100 + (frame_num * 5) % 150)
            cv2.rectangle(frame, (50, 50), (590, 310), (color, color, 255), 3)
            cv2.putText(
                frame,
                f"Test Frame {frame_num + 1}/30",
                (200, 180),
                cv2.FONT_HERSHEY_SIMPLEX,
                1.5,
                (255, 255, 255),
                2
            )
            
            # Encode frame to JPEG base64
            success, encoded = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 65])
            if success:
                frame_base64 = base64.b64encode(encoded.tobytes()).decode('utf-8')
                recorder.add_frame(frame_base64)
                print(f"  ✓ Added frame {frame_num + 1}/30")
        
        # Stop recording and save
        metadata = recorder.stop()
        print(f"📹 Recording completed: {metadata}")
        
        # Save metadata to database
        _save_recorded_video_metadata(exam_id, candidate_id, candidate_email, metadata)
        
        return jsonify({
            "message": "Test video created successfully",
            "file_path": metadata.get("file_path"),
            "frames": metadata.get("frame_count"),
            "duration_seconds": metadata.get("duration_seconds"),
            "file_size": metadata.get("file_size"),
        }), 201
        
    except Exception as error:
        print(f"❌ Error creating test video: {str(error)}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": f"Failed to create test video: {str(error)}"}), 500


@admin_bp.route("/debug/videos-db", methods=["GET"])
@admin_token_required
def debug_videos_database():
    """
    DEBUG ENDPOINT: Check what videos are in the database
    """
    try:
        # Get all videos from database
        all_query = "SELECT id, exam_id, candidate_id, video_filename, file_path, file_size, duration_seconds, status, created_at FROM recorded_videos ORDER BY created_at DESC"
        all_videos = DatabaseConnection.execute_query(all_query)
        
        # Get videos by status
        status_query = "SELECT status, COUNT(*) as count FROM recorded_videos GROUP BY status"
        status_counts = DatabaseConnection.execute_query(status_query)
        
        # Get file system videos
        videos_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "uploads", "videos")
        filesystem_videos = []
        if os.path.exists(videos_dir):
            filesystem_videos = os.listdir(videos_dir)
        
        return jsonify({
            "database_videos": {
                "total": len(all_videos) if all_videos else 0,
                "videos": all_videos if all_videos else [],
                "by_status": status_counts if status_counts else []
            },
            "filesystem_videos": {
                "directory": videos_dir,
                "exists": os.path.exists(videos_dir),
                "count": len(filesystem_videos),
                "files": filesystem_videos
            }
        }), 200
        
    except Exception as error:
        return jsonify({"error": f"Debug query failed: {str(error)}"}), 500
