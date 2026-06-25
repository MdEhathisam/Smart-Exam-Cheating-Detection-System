import base64
import os
import random
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from functools import wraps

import jwt
from flask import Blueprint, current_app, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

from database_improved import DatabaseConnection
from models.user_model import create_user, get_user_by_email
from utils.secure_store import encrypt_bytes

auth_bp = Blueprint("auth", __name__)

OTP_EXPIRATION_SECONDS = 600
OTP_MAX_ATTEMPTS = 3
MAX_FILE_SIZE = 5 * 1024 * 1024
MAX_LOGIN_ATTEMPTS = 5
LOGIN_ATTEMPT_TIMEOUT = 900

otp_store = {}
login_attempts = {}
mfa_state = {}
memory_users = {
    "student@secd.com": {
        "id": 1,
        "name": "Demo Student",
        "email": "student@secd.com",
        "password_hash": generate_password_hash("student123"),
        "status": "active",
    }
}


def _normalize_user(user):
    if not user:
        return None
    if isinstance(user, dict):
        return {
            "id": user.get("id"),
            "name": user.get("name"),
            "email": user.get("email"),
            "password_hash": user.get("password_hash") or user.get("password"),
            "status": user.get("status", "active"),
        }
    return {
        "id": user[0],
        "name": user[1],
        "email": user[2],
        "password_hash": user[3],
        "status": user[4] if len(user) > 4 else "active",
    }


def _get_user(email):
    # Always prefer the actual database user to keep token user_id aligned
    # with exam ownership checks.
    try:
        db_user = DatabaseConnection.execute_query(
            "SELECT id, name, email, password_hash, status FROM users WHERE email=%s",
            (email,),
            fetch_one=True,
        )
        db_user = _normalize_user(db_user)
        if db_user:
            return db_user
    except Exception:
        pass

    # Fallback memory user only when database lookup is unavailable.
    db_user = _normalize_user(get_user_by_email(email))
    return db_user or memory_users.get(email)


def _create_token(user):
    secret = current_app.config.get("JWT_SECRET") or current_app.config.get("SECRET_KEY")
    session = mfa_state.get(user["id"], {})
    payload = {
        "user_id": user["id"],
        "email": user["email"],
        "role": "candidate",
        "mfa_verified": bool(session.get("mfa_verified", False)),
        "exp": datetime.now(timezone.utc) + timedelta(hours=1),
    }
    return jwt.encode(payload, secret, algorithm="HS256")


def _get_or_create_mfa_state(user_id):
    state = mfa_state.get(user_id)
    if state:
        return state

    state = {
        "otp_verified": False,
        "id_verified": False,
        "environment_verified": False,
        "mobile_distancing_verified": False,
        "mobile_distance_cm": 0,
        "mfa_verified": False,
        "mobile": None,
        "updated_at": time.time(),
    }
    mfa_state[user_id] = state
    return state


def _current_mfa_status(user_id):
    state = _get_or_create_mfa_state(user_id)
    return {
        "otp_verified": bool(state.get("otp_verified")),
        "id_verified": bool(state.get("id_verified")),
        "environment_verified": bool(state.get("environment_verified")),
        "mobile_distancing_verified": bool(state.get("mobile_distancing_verified")),
        "mobile_distance_cm": float(state.get("mobile_distance_cm") or 0),
        "mfa_verified": bool(state.get("mfa_verified")),
    }


def reset_candidate_mfa_state(user_id):
    state = _get_or_create_mfa_state(int(user_id))
    state.update(
        {
            "otp_verified": False,
            "id_verified": False,
            "environment_verified": False,
            "mobile_distancing_verified": False,
            "mobile_distance_cm": 0,
            "mfa_verified": False,
            "updated_at": time.time(),
        }
    )
    return _current_mfa_status(int(user_id))


def token_required(func):
    @wraps(func)
    def decorated(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "")
        parts = auth_header.split(" ")
        if len(parts) != 2 or parts[0].lower() != "bearer":
            return jsonify({"error": "Authorization token is required"}), 401

        secret = current_app.config.get("JWT_SECRET") or current_app.config.get("SECRET_KEY")
        try:
            payload = jwt.decode(parts[1], secret, algorithms=["HS256"])
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "Token has expired"}), 401
        except jwt.InvalidTokenError:
            return jsonify({"error": "Invalid token"}), 401

        request.user = payload
        return func(*args, **kwargs)

    return decorated


@auth_bp.route("/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}
    name = data.get("name", "").strip()
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")
    confirm_password = data.get("confirm_password", "")

    if len(name) < 3:
        return jsonify({"error": "Name must be at least 3 characters"}), 400
    if "@" not in email:
        return jsonify({"error": "Valid email is required"}), 400
    if len(password) < 8:
        return jsonify({"error": "Password must be at least 8 characters"}), 400
    if password != confirm_password:
        return jsonify({"error": "Passwords do not match"}), 400
    if _get_user(email):
        return jsonify({"error": "Email already registered"}), 409

    password_hash = generate_password_hash(password)
    user_id = None
    try:
        user_id = create_user(name, email, password_hash)
    except Exception:
        user_id = len(memory_users) + 1

    memory_users[email] = {
        "id": user_id,
        "name": name,
        "email": email,
        "password_hash": password_hash,
        "status": "active",
    }

    return jsonify({"message": "User registered successfully", "email": email}), 201


@auth_bp.route("/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    print(f"[AUTH] Login attempt email={email or '<empty>'}", flush=True)

    if not email or not password:
        return jsonify({"error": "Email and password are required"}), 400

    now = time.time()
    attempts, last_attempt = login_attempts.get(email, (0, 0))
    if attempts >= MAX_LOGIN_ATTEMPTS and now - last_attempt < LOGIN_ATTEMPT_TIMEOUT:
        return jsonify({"error": "Too many failed login attempts. Try again later."}), 429
    if now - last_attempt >= LOGIN_ATTEMPT_TIMEOUT:
        attempts = 0

    user = _get_user(email)
    if not user or not check_password_hash(user["password_hash"], password):
        print(f"[AUTH] Login failed email={email}", flush=True)
        login_attempts[email] = (attempts + 1, now)
        return jsonify({"error": "Invalid email or password"}), 401

    login_attempts.pop(email, None)
    _get_or_create_mfa_state(user["id"])
    token = _create_token(user)
    print(f"[AUTH] Login success user_id={user['id']} email={email}", flush=True)
    return jsonify({
        "message": "Login successful",
        "token": token,
        "mfa_required": True,
        "mfa_status": _current_mfa_status(user["id"]),
        "user": {
            "id": user["id"],
            "name": user["name"],
            "email": user["email"],
        },
    }), 200


@auth_bp.route("/send-otp", methods=["POST"])
@token_required
def send_otp():
    data = request.get_json(silent=True) or {}
    mobile = data.get("mobile", "").strip()
    print(f"[AUTH] send-otp user_id={request.user.get('user_id')} mobile={mobile}", flush=True)
    if len(mobile) != 10 or not mobile.isdigit():
        print(f"[AUTH] send-otp rejected invalid mobile={mobile}", flush=True)
        return jsonify({"error": "Invalid mobile number format"}), 400

    otp = f"{random.randint(100000, 999999)}"
    otp_store[mobile] = {
        "otp": otp,
        "expires_at": time.time() + OTP_EXPIRATION_SECONDS,
        "attempts": 0,
        "user_id": request.user["user_id"],
    }
    print(f"OTP for {mobile}: {otp}", flush=True)
    state = _get_or_create_mfa_state(request.user["user_id"])
    state["mobile"] = mobile
    state["updated_at"] = time.time()
    return jsonify({"message": "OTP sent successfully", "mobile": mobile}), 200


@auth_bp.route("/verify-otp", methods=["POST"])
@token_required
def verify_otp_route():
    data = request.get_json(silent=True) or {}
    mobile = data.get("mobile", "").strip()
    otp = data.get("otp", "").strip()
    print(f"[AUTH] verify-otp user_id={request.user.get('user_id')} mobile={mobile} otp_len={len(otp)}", flush=True)

    record = otp_store.get(mobile)
    if not record:
        print(f"[AUTH] verify-otp failed: no record for mobile={mobile}", flush=True)
        return jsonify({"error": "OTP not found. Request a new OTP."}), 404
    if int(record.get("user_id") or 0) != int(request.user["user_id"]):
        print("[AUTH] verify-otp failed: user mismatch", flush=True)
        return jsonify({"error": "OTP challenge does not belong to this user"}), 403
    if time.time() > record["expires_at"]:
        otp_store.pop(mobile, None)
        print("[AUTH] verify-otp failed: expired", flush=True)
        return jsonify({"error": "OTP expired"}), 400
    if record["attempts"] >= OTP_MAX_ATTEMPTS:
        otp_store.pop(mobile, None)
        print("[AUTH] verify-otp failed: max attempts exceeded", flush=True)
        return jsonify({"error": "Maximum OTP attempts exceeded"}), 429
    if otp != record["otp"]:
        record["attempts"] += 1
        print("[AUTH] verify-otp failed: invalid otp", flush=True)
        return jsonify({"error": "Invalid OTP"}), 400

    otp_store.pop(mobile, None)
    state = _get_or_create_mfa_state(request.user["user_id"])
    state["otp_verified"] = True
    state["mobile"] = mobile
    state["updated_at"] = time.time()
    print(f"[AUTH] verify-otp success user_id={request.user.get('user_id')} mobile={mobile}", flush=True)
    return jsonify({"message": "OTP verified successfully", "mobile": mobile, "mfa_status": _current_mfa_status(request.user["user_id"])}), 200


@auth_bp.route("/upload-id", methods=["POST"])
@token_required
def upload_id():
    data = request.get_json(silent=True) or {}
    image = data.get("image", "")
    if not image or "," not in image:
        return jsonify({"error": "A valid base64 image is required"}), 400

    header, encoded = image.split(",", 1)
    try:
        image_bytes = base64.b64decode(encoded)
    except Exception:
        return jsonify({"error": "Invalid base64 image"}), 400

    if len(image_bytes) > MAX_FILE_SIZE:
        return jsonify({"error": "Image exceeds 5MB limit"}), 413

    extension = "png" if "png" in header.lower() else "jpg"
    upload_dir = os.path.join(current_app.config.get("UPLOAD_FOLDER", "uploads"), "ids")
    os.makedirs(upload_dir, exist_ok=True)
    filename = f"id_{request.user['user_id']}_{uuid.uuid4().hex}.{extension}.enc"
    filepath = os.path.join(upload_dir, filename)

    with open(filepath, "wb") as file_handle:
        file_handle.write(encrypt_bytes(image_bytes, current_app.config.get("FILE_ENCRYPTION_KEY")))

    try:
        DatabaseConnection.execute_insert(
            "INSERT INTO id_verifications(user_id, exam_id, id_filename, status) VALUES(%s, %s, %s, %s)",
            (request.user["user_id"], None, filename, "pending"),
        )
    except Exception:
        pass

    state = _get_or_create_mfa_state(request.user["user_id"])
    state["id_verified"] = True
    state["updated_at"] = time.time()
    return jsonify({"message": "ID uploaded successfully", "filename": filename, "mfa_status": _current_mfa_status(request.user["user_id"])}), 200


@auth_bp.route("/mfa/environment-confirm", methods=["POST"])
@token_required
def confirm_environment():
    state = _get_or_create_mfa_state(request.user["user_id"])
    state["environment_verified"] = True
    state["updated_at"] = time.time()
    return jsonify({"message": "Environment check confirmed", "mfa_status": _current_mfa_status(request.user["user_id"])}), 200


@auth_bp.route("/mfa/mobile-distancing", methods=["POST"])
@token_required
def confirm_mobile_distancing():
    data = request.get_json(silent=True) or {}
    distance_cm = float(data.get("distance_cm") or 0)
    min_distance = float(data.get("min_distance_cm") or 50)
    if distance_cm <= 0:
        return jsonify({"error": "distance_cm must be provided"}), 400

    state = _get_or_create_mfa_state(request.user["user_id"])
    state["mobile_distance_cm"] = distance_cm
    state["mobile_distancing_verified"] = distance_cm >= min_distance
    state["updated_at"] = time.time()
    if not state["mobile_distancing_verified"]:
        return jsonify(
            {
                "error": f"Mobile distancing below threshold ({min_distance:.0f} cm required)",
                "mfa_status": _current_mfa_status(request.user["user_id"]),
            }
        ), 400
    return jsonify({"message": "Mobile distancing confirmed", "mfa_status": _current_mfa_status(request.user["user_id"])}), 200


@auth_bp.route("/mfa-status", methods=["GET"])
@token_required
def mfa_status():
    return jsonify({"mfa_status": _current_mfa_status(request.user["user_id"])}), 200


@auth_bp.route("/mfa/complete", methods=["POST"])
@token_required
def complete_mfa():
    state = _get_or_create_mfa_state(request.user["user_id"])
    if not (
        state.get("otp_verified")
        and state.get("id_verified")
        and state.get("environment_verified")
        and state.get("mobile_distancing_verified")
    ):
        return jsonify({"error": "All MFA steps must be completed before exam access", "mfa_status": _current_mfa_status(request.user["user_id"])}), 400

    state["mfa_verified"] = True
    state["updated_at"] = time.time()
    user = _get_user(request.user["email"])
    if not user:
        return jsonify({"error": "User session is not valid"}), 401

    token = _create_token(user)
    return jsonify({"message": "MFA completed successfully", "token": token, "mfa_status": _current_mfa_status(request.user["user_id"])}), 200


@auth_bp.route("/mfa/upload-check-video", methods=["POST"])
@token_required
def upload_check_video():
    """Upload environment check or mobile distancing check video"""
    if "video" not in request.files:
        return jsonify({"error": "Video file is required"}), 400
    
    video_file = request.files["video"]
    check_type = request.form.get("check_type", "environment")  # 'environment' or 'mobile_distancing'
    distance_cm = request.form.get("distance_cm", "50")
    
    if not video_file.filename:
        return jsonify({"error": "Invalid video file"}), 400
    
    # Create directory structure
    upload_dir = os.path.join(current_app.config.get("UPLOAD_FOLDER", "uploads"), "mfa_checks")
    os.makedirs(upload_dir, exist_ok=True)
    
    # Create subdirectory based on check type
    if check_type == "environment":
        check_dir = os.path.join(upload_dir, "Environment Check")
    elif check_type == "mobile_distancing":
        check_dir = os.path.join(upload_dir, "Mobile Distancing")
    else:
        check_dir = upload_dir
    
    os.makedirs(check_dir, exist_ok=True)
    
    # Save video file
    user_id = request.user["user_id"]
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"user_{user_id}_{check_type}_{timestamp}.webm"
    filepath = os.path.join(check_dir, filename)
    
    try:
        video_file.save(filepath)
        file_size = os.path.getsize(filepath)
        
        # Store in database
        try:
            DatabaseConnection.execute_insert(
                """INSERT INTO mfa_check_videos 
                   (user_id, check_type, file_path, distance_cm, file_size, created_at) 
                   VALUES(%s, %s, %s, %s, %s, %s)""",
                (user_id, check_type, filepath, distance_cm, file_size, datetime.now())
            )
        except Exception as db_err:
            print(f"⚠️ Could not store MFA video in database: {str(db_err)}")
        
        print(f"✅ MFA {check_type} video saved: {filepath} ({file_size} bytes)")
        return jsonify({
            "message": f"{check_type} check video uploaded successfully",
            "file_path": filepath,
            "file_size": file_size
        }), 200
        
    except Exception as err:
        print(f"❌ Error saving MFA video: {str(err)}")
        return jsonify({"error": f"Failed to save {check_type} check video"}), 500


@auth_bp.route("/logout", methods=["POST"])
@token_required
def logout():
    return jsonify({"message": "Logged out successfully"}), 200


@auth_bp.route("/verify-token", methods=["GET"])
@token_required
def verify_token():
    return jsonify({
        "message": "Token is valid",
        "user_id": request.user["user_id"],
        "email": request.user["email"],
        "mfa_verified": bool(request.user.get("mfa_verified", False)),
        "mfa_status": _current_mfa_status(request.user["user_id"]),
    }), 200
