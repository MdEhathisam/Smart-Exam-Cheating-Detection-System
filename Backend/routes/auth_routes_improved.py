from flask import Blueprint, request, jsonify, current_app
from werkzeug.security import check_password_hash, generate_password_hash
import jwt
from datetime import datetime, timedelta
import time
import base64
import os
from functools import wraps

from config_improved import Config
from models.user_model import get_user_by_email, create_user
from utils.otp_service import generate_otp, verify_otp
from utils.image_store import save_id_image

auth_bp = Blueprint("auth", __name__)

# Configuration
MAX_LOGIN_ATTEMPTS = 5
LOGIN_ATTEMPT_TIMEOUT = 900  # 15 minutes
ALLOWED_IMAGE_EXTENSIONS = {'png', 'jpg', 'jpeg'}
MAX_FILE_SIZE = 5 * 1024 * 1024  # 5MB

# In-memory store for login attempts (use Redis in production)
login_attempts = {}


def token_required(f):
    """Decorator to protect routes with JWT"""
    @wraps(f)
    def decorated(*args, **kwargs):
        token = None
        
        # Get token from header
        if 'Authorization' in request.headers:
            auth_header = request.headers['Authorization']
            try:
                token = auth_header.split(" ")[1]
            except IndexError:
                return jsonify({"error": "Invalid authorization header"}), 401
        
        if not token:
            return jsonify({"error": "Token is missing"}), 401
        
        try:
            data = jwt.decode(token, Config.JWT_SECRET, algorithms=["HS256"])
            request.user_id = data['user_id']
            request.email = data['email']
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "Token has expired"}), 401
        except jwt.InvalidTokenError:
            return jsonify({"error": "Invalid token"}), 401
        
        return f(*args, **kwargs)
    
    return decorated


@auth_bp.route("/register", methods=["POST"])
def register():
    """Register a new user"""
    try:
        data = request.json
        
        if not data:
            return jsonify({"error": "No data provided"}), 400
        
        name = data.get("name", "").strip()
        email = data.get("email", "").strip()
        password = data.get("password", "")
        confirm_password = data.get("confirm_password", "")
        
        # Validation
        if not name or len(name) < 3:
            return jsonify({"error": "Name must be at least 3 characters"}), 400
        
        if not email or "@" not in email:
            return jsonify({"error": "Invalid email format"}), 400
        
        if not password or len(password) < 8:
            return jsonify({"error": "Password must be at least 8 characters"}), 400
        
        if password != confirm_password:
            return jsonify({"error": "Passwords do not match"}), 400
        
        # Check if user exists
        existing_user = get_user_by_email(email)
        if existing_user:
            return jsonify({"error": "Email already registered"}), 409
        
        # Hash password
        password_hash = generate_password_hash(password)
        
        # Create user
        create_user(name, email, password_hash)
        
        return jsonify({
            "message": "User registered successfully",
            "email": email
        }), 201
        
    except Exception as e:
        return jsonify({"error": f"Registration failed: {str(e)}"}), 500


@auth_bp.route("/login", methods=["POST"])
def login():
    """Authenticate user and return JWT token"""
    try:
        data = request.json
        
        if not data:
            return jsonify({"error": "No data provided"}), 400
        
        email = data.get("email", "").strip()
        password = data.get("password", "")
        
        # Validation
        if not email:
            return jsonify({"error": "Email is required"}), 400
        
        if not password:
            return jsonify({"error": "Password is required"}), 400
        
        # Rate limiting - check login attempts
        current_time = time.time()
        if email in login_attempts:
            attempts, last_attempt = login_attempts[email]
            
            # Reset counter if timeout has passed
            if current_time - last_attempt > LOGIN_ATTEMPT_TIMEOUT:
                login_attempts[email] = (0, current_time)
                attempts = 0
            
            # Check if max attempts exceeded
            if attempts >= MAX_LOGIN_ATTEMPTS:
                return jsonify({
                    "error": f"Too many failed attempts. Try again in {LOGIN_ATTEMPT_TIMEOUT // 60} minutes"
                }), 429
        
        # Get user from database
        user = get_user_by_email(email)
        
        if not user:
            # Record failed attempt
            login_attempts[email] = (login_attempts.get(email, (0, current_time))[0] + 1, current_time)
            return jsonify({"error": "Invalid email or password"}), 401
        
        # Check password
        if not check_password_hash(user[3], password):
            # Record failed attempt
            login_attempts[email] = (login_attempts.get(email, (0, current_time))[0] + 1, current_time)
            return jsonify({"error": "Invalid email or password"}), 401
        
        # Clear login attempts on successful login
        if email in login_attempts:
            del login_attempts[email]
        
        # Generate JWT token
        token = jwt.encode({
            "user_id": user[0],
            "email": user[2],
            "exp": datetime.utcnow() + timedelta(hours=Config.JWT_EXPIRATION_HOURS)
        }, Config.JWT_SECRET, algorithm="HS256")
        
        return jsonify({
            "message": "Login successful",
            "token": token,
            "user": {
                "id": user[0],
                "name": user[1],
                "email": user[2]
            }
        }), 200
        
    except Exception as e:
        return jsonify({"error": f"Login failed: {str(e)}"}), 500


@auth_bp.route("/send-otp", methods=["POST"])
def send_otp():
    """Generate and send OTP"""
    try:
        data = request.json
        
        if not data:
            return jsonify({"error": "No data provided"}), 400
        
        mobile = data.get("mobile", "").strip()
        
        # Validation
        if not mobile or len(mobile) != 10 or not mobile.isdigit():
            return jsonify({"error": "Invalid mobile number format (10 digits required)"}), 400
        
        # Rate limiting - check if OTP was sent recently
        # In production, use Redis with TTL
        otp = generate_otp(mobile)
        
        # TODO: Implement actual OTP sending via SMS/Email
        # Example: Twilio, AWS SNS, SendGrid
        # otp_sent = send_sms(mobile, f"Your SECD exam OTP is: {otp}")
        
        # For now, log to console (REMOVE IN PRODUCTION)
        print(f"OTP for {mobile}: {otp}", flush=True)
        
        return jsonify({
            "message": "OTP sent successfully",
            "mobile": mobile  # Remove in production
        }), 200
        
    except Exception as e:
        return jsonify({"error": f"OTP sending failed: {str(e)}"}), 500


@auth_bp.route("/verify-otp", methods=["POST"])
def verify_otp_route():
    """Verify OTP sent to user"""
    try:
        data = request.json
        
        if not data:
            return jsonify({"error": "No data provided"}), 400
        
        mobile = data.get("mobile", "").strip()
        otp = data.get("otp", "").strip()
        
        # Validation
        if not mobile or len(mobile) != 10:
            return jsonify({"error": "Invalid mobile number"}), 400
        
        if not otp or len(otp) != 6 or not otp.isdigit():
            return jsonify({"error": "Invalid OTP format"}), 400
        
        # Verify OTP
        if not verify_otp(mobile, otp):
            return jsonify({"error": "Invalid or expired OTP"}), 400
        
        return jsonify({
            "message": "OTP verified successfully",
            "mobile": mobile
        }), 200
        
    except Exception as e:
        return jsonify({"error": f"OTP verification failed: {str(e)}"}), 500


@auth_bp.route("/upload-id", methods=["POST"])
def upload_id():
    """Upload and validate government ID"""
    try:
        data = request.json
        
        if not data or "image" not in data:
            return jsonify({"error": "No image provided"}), 400
        
        img_base64 = data.get("image", "")
        
        # Validate base64 format
        if "," not in img_base64:
            return jsonify({"error": "Invalid image format. Expected base64 with header."}), 400
        
        try:
            header, img_data = img_base64.split(",", 1)
            image_bytes = base64.b64decode(img_data)
        except Exception:
            return jsonify({"error": "Invalid base64 encoding"}), 400
        
        # Validate file size
        if len(image_bytes) > MAX_FILE_SIZE:
            return jsonify({
                "error": f"Image too large (max {MAX_FILE_SIZE / 1024 / 1024}MB)"
            }), 413
        
        # Validate file format by magic bytes
        valid_formats = {
            b'\x89PNG': 'png',
            b'\xff\xd8\xff': 'jpg'
        }
        
        file_format = None
        for magic_bytes, fmt in valid_formats.items():
            if image_bytes.startswith(magic_bytes):
                file_format = fmt
                break
        
        if not file_format:
            return jsonify({
                "error": "Invalid image format. Only PNG and JPG are allowed."
            }), 415
        
        # Save ID image
        filename = save_id_image(img_base64)
        
        if not filename:
            return jsonify({"error": "Failed to save image"}), 500
        
        return jsonify({
            "message": "ID uploaded and verified successfully",
            "filename": filename
        }), 200
        
    except Exception as e:
        return jsonify({"error": f"ID upload failed: {str(e)}"}), 500


@auth_bp.route("/logout", methods=["POST"])
@token_required
def logout():
    """Logout user (token-based, so just return success)"""
    try:
        # In production, implement token blacklist or invalidation
        return jsonify({
            "message": "Logged out successfully"
        }), 200
        
    except Exception as e:
        return jsonify({"error": f"Logout failed: {str(e)}"}), 500


@auth_bp.route("/verify-token", methods=["GET"])
@token_required
def verify_token():
    """Verify if token is valid"""
    try:
        return jsonify({
            "message": "Token is valid",
            "user_id": request.user_id,
            "email": request.email
        }), 200
        
    except Exception as e:
        return jsonify({"error": f"Token verification failed: {str(e)}"}), 500
