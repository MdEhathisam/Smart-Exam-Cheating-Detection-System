# Flask Route Issues - Code Samples & Fixes

## Issue #1: CRITICAL - Database Update Before send_file()

### Current Code (Problematic)
**File:** Backend/routes/admin_routes.py, Lines 707-753

```python
@admin_bp.route("/videos/download/<int:video_id>", methods=["GET"])
@admin_token_required
def download_video(video_id):
    """Download a recorded video file"""
    try:
        # Get video metadata from database
        video = DatabaseConnection.execute_query(
            "SELECT * FROM recorded_videos WHERE id=%s",
            (video_id,),
            fetch_one=True
        )
        
        if not video:
            return jsonify({"error": "Video not found"}), 404
        
        file_path = video.get("file_path")
        if not os.path.exists(file_path):
            return jsonify({"error": "Video file not found on disk"}), 404
        
        # ❌ DATABASE UPDATE HAPPENS HERE - BEFORE RESPONSE STARTS
        from flask import send_file
        
        update_query = """
        UPDATE recorded_videos
        SET admin_downloaded=TRUE, downloaded_by=%s, downloaded_at=NOW()
        WHERE id=%s
        """
        
        admin_id = request.admin.get("admin_id")
        DatabaseConnection.execute_update(update_query, (admin_id, video_id))
        
        # ❌ RESPONSE STARTS HERE - AFTER DB UPDATE
        # If this fails after headers are sent, exception handler will fail
        filename = video.get("video_filename", f"video_{video_id}.mp4")
        return send_file(
            file_path,
            as_attachment=True,
            download_name=filename,
            mimetype="video/mp4"
        )
        
    except Exception as error:
        # ❌ PROBLEM: If headers already sent by send_file, this will error
        return jsonify({"error": f"Failed to download video: {str(error)}"}), 500
```

### Why This Fails
1. Database is updated at line 741
2. send_file() starts streaming at line 745 (headers sent)
3. If streaming fails (network error, file read error, etc.) after headers sent
4. Exception caught at line 752
5. Tries to return jsonify() error response
6. **RESULT:** "write() before start_response" error

### Fixed Code

```python
@admin_bp.route("/videos/download/<int:video_id>", methods=["GET"])
@admin_token_required
def download_video(video_id):
    """Download a recorded video file"""
    try:
        from flask import send_file
        
        # ✅ GET AND VALIDATE - No response started yet
        video = DatabaseConnection.execute_query(
            "SELECT * FROM recorded_videos WHERE id=%s",
            (video_id,),
            fetch_one=True
        )
        
        if not video:
            return jsonify({"error": "Video not found"}), 404
        
        file_path = video.get("file_path")
        if not os.path.exists(file_path):
            return jsonify({"error": "Video file not found on disk"}), 404
        
        # ✅ VALIDATE FILE CAN BE READ (optional but helpful)
        try:
            file_size = os.path.getsize(file_path)
            if file_size == 0:
                return jsonify({"error": "Video file is empty"}), 400
        except OSError as err:
            return jsonify({"error": f"Cannot read video file: {str(err)}"}), 400
        
        # ✅ DATABASE UPDATE ONLY AFTER ALL VALIDATIONS PASS
        # At this point, we haven't sent any response headers yet
        update_query = """
        UPDATE recorded_videos
        SET admin_downloaded=TRUE, downloaded_by=%s, downloaded_at=NOW()
        WHERE id=%s
        """
        
        admin_id = request.admin.get("admin_id")
        try:
            DatabaseConnection.execute_update(update_query, (admin_id, video_id))
        except Exception as db_error:
            # If DB update fails, we haven't sent response yet - safe to return error
            return jsonify({"error": f"Failed to update download metadata: {str(db_error)}"}), 500
        
        # ✅ NOW SEND FILE - DB already updated
        # If this fails, we've already committed the DB change, which is acceptable
        filename = video.get("video_filename", f"video_{video_id}.mp4")
        return send_file(
            file_path,
            as_attachment=True,
            download_name=filename,
            mimetype="video/mp4"
        )
        
    except Exception as error:
        # ✅ Specific handling for file send errors
        app.logger.error(f"Video download failed: {str(error)}")
        return jsonify({"error": "Failed to download video"}), 500
```

---

## Issue #2: CRITICAL - Null Pointer After get_admin_by_id()

### Current Code (Problematic)
**File:** Backend/routes/admin_routes.py, Lines 241-276

```python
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

    # ❌ PROBLEM: admin_record might be None
    admin_record = get_admin_by_email((data.get("email") or "").strip().lower()) if data.get("email") else None
    if not admin_record or admin_record["admin_id"] != admin_id:
        # ❌ PROBLEM: get_admin_by_id() might return None
        #    But no check before accessing its attributes below
        admin_record = get_admin_by_id(admin_id)

    # ❌ CRASH HERE if admin_record is None
    secret = str(current_app.config.get("JWT_SECRET") or current_app.config.get("SECRET_KEY", "secd_secret_key"))
    token = jwt.encode(
        {
            "email": admin_record["email"],        # ❌ AttributeError if None
            "role": admin_record["role"],          # ❌ AttributeError if None
            "admin_id": admin_record["admin_id"],  # ❌ AttributeError if None
            "user_id": admin_record["user_id"],    # ❌ AttributeError if None
            "exp": datetime.now(timezone.utc) + timedelta(hours=24),
        },
        secret,
        algorithm="HS256",
    )

    return jsonify({
        "token": token,
        "user": {
            "name": admin_record["name"],          # ❌ AttributeError if None
            "email": admin_record["email"],        # ❌ AttributeError if None
            "role": admin_record["role"],          # ❌ AttributeError if None
            "id": admin_record["user_id"],         # ❌ AttributeError if None
        },
    }), 200
```

### Fixed Code

```python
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

    # ✅ Initial lookup attempt
    admin_record = None
    if data.get("email"):
        admin_record = get_admin_by_email((data.get("email") or "").strip().lower())
    
    # ✅ If not found or mismatch, lookup by ID
    if not admin_record or admin_record.get("admin_id") != admin_id:
        admin_record = get_admin_by_id(admin_id)
    
    # ✅ NULL CHECK BEFORE ACCESSING ATTRIBUTES
    if not admin_record:
        return jsonify({"error": "Admin user not found or verification failed"}), 404

    # ✅ Now safe to access admin_record attributes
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
    except (KeyError, TypeError) as err:
        # ✅ Handle malformed admin_record
        app.logger.error(f"Admin record malformed: {str(err)}")
        return jsonify({"error": "Invalid admin record format"}), 500
    except Exception as err:
        # ✅ Handle JWT encoding errors
        app.logger.error(f"JWT encoding failed: {str(err)}")
        return jsonify({"error": "Token generation failed"}), 500

    return jsonify({
        "token": token,
        "user": {
            "name": admin_record["name"],
            "email": admin_record["email"],
            "role": admin_record["role"],
            "id": admin_record["user_id"],
        },
    }), 200
```

---

## Issue #3: HIGH - Silent Database Error in upload_id()

### Current Code (Problematic)
**File:** Backend/routes/auth_routes.py, Lines 301-338

```python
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

    # File write succeeds
    with open(filepath, "wb") as file_handle:
        file_handle.write(encrypt_bytes(image_bytes, current_app.config.get("FILE_ENCRYPTION_KEY")))

    # ❌ DATABASE INSERT - ERROR SILENTLY SWALLOWED
    try:
        DatabaseConnection.execute_insert(
            "INSERT INTO id_verifications(user_id, exam_id, id_filename, status) VALUES(%s, %s, %s, %s)",
            (request.user["user_id"], None, filename, "pending"),
        )
    except Exception:
        # ❌ ERROR IGNORED - NO LOGGING, NO FEEDBACK
        pass

    # ❌ MFA state marked as verified even if DB insert failed
    state = _get_or_create_mfa_state(request.user["user_id"])
    state["id_verified"] = True
    state["updated_at"] = time.time()
    return jsonify({
        "message": "ID uploaded successfully",
        "filename": filename,
        "mfa_status": _current_mfa_status(request.user["user_id"])
    }), 200
```

### Fixed Code

```python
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

    # ✅ FILE WRITE - in separate try block
    try:
        with open(filepath, "wb") as file_handle:
            file_handle.write(encrypt_bytes(image_bytes, current_app.config.get("FILE_ENCRYPTION_KEY")))
    except IOError as err:
        app.logger.error(f"Failed to write ID image file: {str(err)}")
        return jsonify({"error": "Failed to save image file"}), 500

    # ✅ DATABASE INSERT - WITH PROPER ERROR HANDLING
    try:
        DatabaseConnection.execute_insert(
            "INSERT INTO id_verifications(user_id, exam_id, id_filename, status) VALUES(%s, %s, %s, %s)",
            (request.user["user_id"], None, filename, "pending"),
        )
    except Exception as db_err:
        # ✅ LOG THE ERROR
        app.logger.error(f"Failed to insert ID verification record: {str(db_err)}")
        
        # ✅ CLEAN UP FILE IF DB FAILED
        try:
            if os.path.exists(filepath):
                os.remove(filepath)
        except OSError:
            pass  # Cleanup failed, but don't block response
        
        # ✅ RETURN ERROR TO CLIENT
        return jsonify({"error": "Failed to process ID verification. Try again."}), 500

    # ✅ UPDATE MFA STATE ONLY AFTER DB SUCCESS
    state = _get_or_create_mfa_state(request.user["user_id"])
    state["id_verified"] = True
    state["updated_at"] = time.time()
    return jsonify({
        "message": "ID uploaded successfully",
        "filename": filename,
        "mfa_status": _current_mfa_status(request.user["user_id"])
    }), 200
```

---

## Issue #4: HIGH - Wrong User ID on Creation Failure

### Current Code (Problematic)
**File:** Backend/routes/auth_routes.py, Lines 170-195

```python
@auth_bp.route("/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    confirm_password = data.get("confirm_password") or ""

    if len(password) < 8:
        return jsonify({"error": "Password must be at least 8 characters"}), 400
    if password != confirm_password:
        return jsonify({"error": "Passwords do not match"}), 400
    if _get_user(email):
        return jsonify({"error": "Email already registered"}), 409

    password_hash = generate_password_hash(password)
    user_id = None
    
    # ❌ DATABASE INSERT - ERROR SILENTLY CAUGHT
    try:
        user_id = create_user(name, email, password_hash)
    except Exception:
        # ❌ FALLBACK ID - WRONG AND INCONSISTENT
        user_id = len(memory_users) + 1

    # ❌ USER ADDED TO MEMORY WITH WRONG ID
    memory_users[email] = {
        "id": user_id,                    # ❌ May not match DB user ID
        "name": name,
        "email": email,
        "password_hash": password_hash,
        "status": "active",
    }

    return jsonify({
        "message": "User registered successfully",
        "email": email
    }), 201
```

### Problems
1. Database insert fails but error is silently swallowed
2. Fallback ID assigned (len(memory_users) + 1) doesn't match database
3. Memory user added with wrong ID
4. Later token validation uses wrong user ID
5. No feedback to user that something failed

### Fixed Code

```python
@auth_bp.route("/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    confirm_password = data.get("confirm_password") or ""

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
    
    # ✅ DATABASE INSERT - WITH PROPER ERROR HANDLING
    try:
        user_id = create_user(name, email, password_hash)
        if not user_id:
            raise ValueError("Database did not return user ID")
    except ValueError as val_err:
        app.logger.error(f"User validation error: {str(val_err)}")
        return jsonify({"error": f"Registration failed: {str(val_err)}"}), 400
    except Exception as db_err:
        app.logger.error(f"Failed to create user: {str(db_err)}")
        return jsonify({"error": "Failed to register user. Please try again later."}), 500

    # ✅ USER ADDED TO MEMORY ONLY AFTER DB SUCCESS
    memory_users[email] = {
        "id": user_id,  # ✅ Guaranteed to match database
        "name": name,
        "email": email,
        "password_hash": password_hash,
        "status": "active",
    }

    return jsonify({
        "message": "User registered successfully",
        "email": email
    }), 201
```

---

## Summary of Fix Patterns

### Pattern 1: Separate Validation and DB Operations
```python
# ❌ WRONG
try:
    db.update()
    response_data = process()
except:
    return error()

# ✅ RIGHT
# Validate first (no side effects)
if not valid():
    return error()

# Then update DB
try:
    db.update()
except:
    return error()

# Only after everything succeeds
return success()
```

### Pattern 2: Proper Exception Handling
```python
# ❌ WRONG
try:
    critical_operation()
except Exception:
    pass  # Silent fail

# ✅ RIGHT
try:
    critical_operation()
except SpecificError as err:
    logger.error(f"Specific error: {str(err)}")
    return error_response()
except Exception as err:
    logger.error(f"Unexpected error: {str(err)}")
    return error_response()
```

### Pattern 3: Null Checks
```python
# ❌ WRONG
result = external_function()
return jsonify({"field": result["key"]})

# ✅ RIGHT
result = external_function()
if not result:
    return error_response()
if "key" not in result:
    return error_response()
return jsonify({"field": result["key"]})
```
