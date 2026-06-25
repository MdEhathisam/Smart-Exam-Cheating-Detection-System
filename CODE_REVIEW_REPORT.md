# Smart Exam Cheating Detection System (SECD) - Code Review Report

**Review Date:** January 27, 2026  
**Reviewer:** GitHub Copilot  
**Project:** Smart Exam Cheating Detection System (SECD)  
**Tech Stack:** React (Frontend) + Flask (Backend) + MySQL (Database)

---

## Executive Summary

Your SECD system demonstrates a **solid foundational structure** with proper component separation and API integration. However, there are **critical production-readiness issues** that need immediate attention before deployment. The code requires improvements in security, error handling, database integration, and professional standards compliance.

### Overall Status
- ✅ **Structure & Architecture:** Good
- ❌ **Security:** Critical Issues
- ❌ **Error Handling:** Weak
- ❌ **Database Integration:** Incomplete
- ⚠️ **Code Quality:** Needs Refactoring
- ❌ **Environment Configuration:** Insecure
- ⚠️ **Documentation:** Minimal

---

## 🔴 CRITICAL ISSUES

### 1. **Hardcoded Credentials & Insecure Configuration**

**File:** [Backend/config.py](Backend/config.py)

```python
class Config:
    SECRET_KEY = "secd_secret_key"  # ❌ HARDCODED
    MYSQL_HOST = "localhost"         # ❌ HARDCODED
    MYSQL_USER = "root"              # ❌ HARDCODED
    MYSQL_PASSWORD = "password"      # ❌ HARDCODED
    MYSQL_DB = "secd_db"            # ❌ HARDCODED
```

**Issues:**
- Credentials exposed in version control
- Violates GDPR/security compliance
- No environment variable usage

**Fix Required:**
```python
import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-key-change-in-production")
    MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
    MYSQL_USER = os.getenv("MYSQL_USER", "root")
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "password")
    MYSQL_DB = os.getenv("MYSQL_DB", "secd_db")
```

Create `.env` file (add to `.gitignore`):
```
SECRET_KEY=your_strong_secret_key_here
MYSQL_HOST=localhost
MYSQL_USER=root
MYSQL_PASSWORD=secure_password
MYSQL_DB=secd_db
```

---

### 2. **OTP Storage Security Vulnerability**

**File:** [Backend/routes/auth_routes.py](Backend/routes/auth_routes.py)

```python
otp_store = {}  # ❌ In-memory storage - Lost on restart, no expiration
```

**Issues:**
- OTPs never expire
- No rate limiting on OTP generation
- No validation of mobile number format
- Vulnerable to brute force attacks
- OTP printed to console (security leak)

**Fix Required:**
```python
# Use the otp_service.py utility properly
import time

otp_data = {}  # Format: {mobile: {"otp": code, "timestamp": time.time()}}

@auth_bp.route("/send-otp", methods=["POST"])
def send_otp():
    mobile = request.json.get("mobile", "").strip()
    
    # Validate mobile format
    if not mobile or len(mobile) != 10 or not mobile.isdigit():
        return jsonify({"error": "Invalid mobile format"}), 400
    
    # Rate limiting: Check if OTP was sent in last 60 seconds
    if mobile in otp_data:
        if time.time() - otp_data[mobile]["timestamp"] < 60:
            return jsonify({"error": "OTP already sent. Try again later."}), 429
    
    otp = random.randint(100000, 999999)
    otp_data[mobile] = {"otp": otp, "timestamp": time.time()}
    
    # TODO: Send via SMS/Email service (Twilio, AWS SNS, etc.)
    # DO NOT print to console in production
    print(f"[LOG] OTP sent to {mobile}")  # Remove in production
    
    return jsonify({"message": "OTP sent successfully"}), 200
```

---

### 3. **No Database Connection in Backend**

**File:** [Backend/database.py](Backend/database.py)

```python
from flask_mysqldb import MySQL
mysql = MySQL()  # ❌ Initialized but never configured in app.py
```

**Issue:** MySQL is imported but never initialized with Flask app configuration.

**Fix Required in app.py:**
```python
from flask import Flask
from flask_cors import CORS
from config import Config
from database import mysql

app = Flask(__name__)
app.config.from_object(Config)

# Initialize MySQL
mysql.init_app(app)

CORS(app)

from routes.auth_routes import auth_bp
from routes.exam_routes import exam_bp

app.register_blueprint(auth_bp, url_prefix="/api/auth")
app.register_blueprint(exam_bp, url_prefix="/api/exam")

if __name__ == "__main__":
    app.run(debug=False)  # Debug should be False in production
```

---

### 4. **Missing Password Hashing**

**File:** [Backend/routes/auth_routes.py](Backend/routes/auth_routes.py)

```python
@auth_bp.route("/login", methods=["POST"])
def login():
    data = request.json
    if data.get("email") and data.get("password"):
        return jsonify({"message":"Login OK"}),200  # ❌ No password verification
```

**Issue:** Passwords are never validated against database. This is a critical security flaw.

**Fix Required:**
```python
from werkzeug.security import check_password_hash
from models.user_model import get_user_by_email

@auth_bp.route("/login", methods=["POST"])
def login():
    data = request.json
    email = data.get("email", "").strip()
    password = data.get("password", "")
    
    if not email or not password:
        return jsonify({"error": "Email and password required"}), 400
    
    user = get_user_by_email(email)
    
    if not user or not check_password_hash(user[3], password):
        return jsonify({"error": "Invalid credentials"}), 401
    
    # TODO: Generate JWT token
    return jsonify({
        "message": "Login successful",
        "user_id": user[0],
        "token": "jwt_token_here"
    }), 200
```

---

### 5. **Frontend API Calls Missing Error Handling**

**File:** [Frontend/src/services/api.js](Frontend/src/services/api.js)

```javascript
export const sendOtp = (mobile) =>
  fetch(`${BASE}/auth/send-otp`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mobile })
  });  // ❌ No error handling, doesn't return JSON
```

**Issue:** API functions don't handle errors properly. MFA component expects `.json()` method.

**Fix Required:**
```javascript
const BASE = "http://localhost:5000/api";

const handleResponse = async (response) => {
  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.error || "Request failed");
  }
  return response.json();
};

export const sendOtp = async (mobile) => {
  try {
    const response = await fetch(`${BASE}/auth/send-otp`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mobile })
    });
    return handleResponse(response);
  } catch (error) {
    console.error("OTP Error:", error);
    throw error;
  }
};

export const verifyOtp = async (mobile, otp) => {
  try {
    const response = await fetch(`${BASE}/auth/verify-otp`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mobile, otp })
    });
    return handleResponse(response);
  } catch (error) {
    console.error("OTP Verification Error:", error);
    throw error;
  }
};

export const uploadId = async (image) => {
  try {
    const response = await fetch(`${BASE}/auth/upload-id`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ image })
    });
    return handleResponse(response);
  } catch (error) {
    console.error("ID Upload Error:", error);
    throw error;
  }
};

export const submitExam = async (answers) => {
  try {
    const response = await fetch(`${BASE}/exam/submit`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ answers })
    });
    return handleResponse(response);
  } catch (error) {
    console.error("Exam Submit Error:", error);
    throw error;
  }
};
```

---

### 6. **No ID Upload Validation or Security**

**File:** [Backend/routes/auth_routes.py](Backend/routes/auth_routes.py)

```python
@auth_bp.route("/upload-id", methods=["POST"])
def upload_id():
    img_data = request.json["image"].split(",")[1]  # ❌ No error handling
    os.makedirs("uploads/ids", exist_ok=True)
    with open("uploads/ids/id.png","wb") as f:  # ❌ Same filename always - overwrites
        f.write(base64.b64decode(img_data))
    return jsonify({"message":"ID Saved"}),200
```

**Issues:**
- No file validation (format, size, resolution)
- No encryption of stored images
- Same filename overwrites previous uploads
- No GDPR compliance for data storage
- No file access controls

**Fix Required:**
```python
import uuid
from werkzeug.utils import secure_filename
from utils.image_store import save_id_image

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg'}
MAX_FILE_SIZE = 5 * 1024 * 1024  # 5MB

@auth_bp.route("/upload-id", methods=["POST"])
def upload_id():
    try:
        data = request.json
        if not data or "image" not in data:
            return jsonify({"error": "No image provided"}), 400
        
        img_base64 = data["image"]
        
        # Validate base64 format
        if "," not in img_base64:
            return jsonify({"error": "Invalid image format"}), 400
        
        try:
            header, img_data = img_base64.split(",")
            image_bytes = base64.b64decode(img_data)
        except Exception as e:
            return jsonify({"error": "Invalid base64 encoding"}), 400
        
        # Validate file size
        if len(image_bytes) > MAX_FILE_SIZE:
            return jsonify({"error": "Image too large (max 5MB)"}), 413
        
        # Save with unique filename
        filename = save_id_image(img_base64)
        
        return jsonify({
            "message": "ID uploaded successfully",
            "filename": filename
        }), 200
        
    except Exception as e:
        return jsonify({"error": "Image upload failed"}), 500
```

---

## 🟠 MAJOR ISSUES

### 7. **Missing Requirements.txt Dependencies**

**File:** [Backend/requirements.txt](Backend/requirements.txt)

```
Flask
Flask-Cors
```

**Missing Critical Dependencies:**
```
Flask-Cors
Flask-MySQLdb
python-dotenv          # For environment variables
Werkzeug              # For password hashing
PyJWT                 # For token management
cryptography          # For encryption
requests              # For external API calls
```

**Updated requirements.txt:**
```
Flask==2.3.0
Flask-Cors==4.0.0
Flask-MySQLdb==2.0.0
python-dotenv==1.0.0
Werkzeug==2.3.0
PyJWT==2.8.0
cryptography==41.0.0
requests==2.31.0
```

---

### 8. **Frontend API Base URL Hardcoded**

**File:** [Frontend/src/services/api.js](Frontend/src/services/api.js)

```javascript
const BASE = "http://localhost:5000/api";  // ❌ Hardcoded for development
```

**Fix with environment variables:**
```javascript
const BASE = process.env.VITE_API_URL || "http://localhost:5000/api";
```

Create `.env.development` in Frontend:
```
VITE_API_URL=http://localhost:5000/api
```

Create `.env.production` in Frontend:
```
VITE_API_URL=https://api.secd-exam.com/api
```

---

### 9. **No Token/Session Management**

**Issue:** After login/MFA verification, no token is generated or stored.

**Fix Required:**
```python
# Backend: Generate JWT on successful login
import jwt
from datetime import datetime, timedelta

@auth_bp.route("/login", methods=["POST"])
def login():
    # ... validation code ...
    
    token = jwt.encode({
        "user_id": user[0],
        "email": email,
        "exp": datetime.utcnow() + timedelta(hours=1)
    }, app.config["SECRET_KEY"], algorithm="HS256")
    
    return jsonify({
        "message": "Login successful",
        "token": token
    }), 200
```

**Frontend:** Store and use token
```javascript
// In MFA.jsx after successful verification
localStorage.setItem("examToken", token);

// In api.js for authenticated requests
export const submitExam = async (answers) => {
  const token = localStorage.getItem("examToken");
  const response = await fetch(`${BASE}/exam/submit`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "Authorization": `Bearer ${token}`
    },
    body: JSON.stringify({ answers })
  });
  return handleResponse(response);
};
```

---

### 10. **Incomplete Admin Dashboard**

**File:** [Frontend/src/components/AdminDashboard.jsx](Frontend/src/components/AdminDashboard.jsx)

```jsx
export default function AdminDashboard() {
  return (
    <div className="admin-container">
      <div className="admin-card">
        <h2 className="admin-title">Admin Dashboard</h2>
        <!-- Placeholder content only -->
      </div>
    </div>
  );
}  // ❌ No actual functionality implemented
```

**Missing Features:**
- Real-time exam monitoring
- Incident logging and reporting
- Rule configuration interface
- User and exam management
- Analytics and reporting

---

### 11. **No Error Handling on Frontend**

**File:** [Frontend/src/components/MFA.jsx](Frontend/src/components/MFA.jsx)

```javascript
const handleVerifyOtp = async () => {
    const res = await verifyOtp(mobile, enteredOtp);
    const data = await res.json();  // ❌ Will crash if res is error
```

**Fix Required:**
```javascript
const handleVerifyOtp = async () => {
    try {
        const data = await verifyOtp(mobile, enteredOtp);
        setOtpVerified(true);
        setError("");
    } catch (error) {
        setError(error.message || "OTP verification failed");
    }
};
```

---

### 12. **No Database Schema or Initialization**

**Issue:** Database tables are referenced but never created.

**Missing:**
- Database schema file
- Migration system
- Initialization script

**Create [Backend/schema.sql](Backend/schema.sql):**
```sql
CREATE DATABASE IF NOT EXISTS secd_db;
USE secd_db;

CREATE TABLE users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    phone VARCHAR(15),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE exams (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    exam_name VARCHAR(255) NOT NULL,
    start_time TIMESTAMP,
    end_time TIMESTAMP,
    status ENUM('pending', 'active', 'completed', 'flagged'),
    violation_count INT DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE incidents (
    id INT AUTO_INCREMENT PRIMARY KEY,
    exam_id INT NOT NULL,
    violation_type VARCHAR(100),
    severity ENUM('low', 'medium', 'high', 'critical'),
    description TEXT,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (exam_id) REFERENCES exams(id)
);

CREATE TABLE audit_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT,
    action VARCHAR(255),
    details TEXT,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id)
);
```

---

## 🟡 MEDIUM PRIORITY ISSUES

### 13. **Weak Input Validation**

**Issues:**
- No email format validation
- No length restrictions
- No SQL injection protection (though using parameterized queries helps)

**Frontend fix in Login.jsx:**
```javascript
const validateEmail = (email) => {
  const regex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
  return regex.test(email);
};

const handleLogin = () => {
  if (!validateEmail(email)) {
    setError("Invalid email format");
    return;
  }
  if (password.length < 6) {
    setError("Password must be at least 6 characters");
    return;
  }
  // Proceed with login
};
```

---

### 14. **No Logout Functionality**

**Issue:** Users can navigate between pages without proper session management.

**Missing:** Logout route and token invalidation.

---

### 15. **Exam Component Hard-coded Question**

**File:** [Frontend/src/components/Exam.jsx](Frontend/src/components/Exam.jsx)

```jsx
<p><b>Q1.</b> What is Artificial Intelligence?</p>
```

**Issue:** Questions should be fetched from backend, not hardcoded.

**Fix:**
```javascript
const [questions, setQuestions] = useState([]);

useEffect(() => {
  fetchQuestions();
}, []);

const fetchQuestions = async () => {
  try {
    const response = await fetch("http://localhost:5000/api/exam/questions", {
      headers: { "Authorization": `Bearer ${token}` }
    });
    const data = await handleResponse(response);
    setQuestions(data.questions);
  } catch (error) {
    setError(error.message);
  }
};
```

---

### 16. **No Fullscreen Enforcement (ScreenLock)**

**File:** [Frontend/src/components/ScreenLock.jsx](Frontend/src/components/ScreenLock.jsx)

```javascript
const handleFullscreenExit = () => {
  if (!document.fullscreenElement) {
    alert("Fullscreen exit detected!");  // ❌ Just alerts, doesn't prevent
  }
};
```

**Issue:** Can only alert, cannot force fullscreen in modern browsers. Should flag violation instead.

---

### 17. **Unused Utility Files**

- [Backend/utils/otp_service.py](Backend/utils/otp_service.py) - Defined but not used
- [Backend/utils/rule_engine.py](Backend/utils/rule_engine.py) - Incomplete
- [Backend/models/log_model.py](Backend/models/log_model.py) - Empty

**Should either be implemented or removed.**

---

### 18. **No CORS Specific Configuration**

**Current:** Generic CORS
```python
CORS(app)  # ❌ Allows all origins
```

**Fix:**
```python
CORS(app, resources={
    r"/api/*": {
        "origins": ["http://localhost:3000", "https://secd-exam.com"],
        "methods": ["GET", "POST", "PUT", "DELETE"],
        "allow_headers": ["Content-Type", "Authorization"]
    }
})
```

---

## ✅ POSITIVE ASPECTS

1. **Good Component Structure** - React components are modular and focused
2. **Proper Blueprint Organization** - Flask routes are well-organized
3. **API Service Layer** - Separation of API calls in frontend is good practice
4. **Multi-step MFA Flow** - Logical progression through authentication steps
5. **Tab Monitor Implementation** - Good violation detection pattern
6. **Responsive Design** - Components use CSS for styling

---

## 📋 IMPLEMENTATION CHECKLIST

### Phase 1: Critical Security Fixes (Do First)
- [ ] Move credentials to `.env` file
- [ ] Implement password hashing (bcrypt/werkzeug)
- [ ] Add JWT token authentication
- [ ] Initialize MySQL connection properly
- [ ] Fix API error handling

### Phase 2: Core Functionality
- [ ] Create database schema
- [ ] Implement user registration
- [ ] Add logout endpoint
- [ ] Fetch questions from database
- [ ] Implement incident logging

### Phase 3: Admin Dashboard
- [ ] Real-time exam monitoring
- [ ] User management interface
- [ ] Rule configuration panel
- [ ] Reporting and analytics

### Phase 4: Advanced Features
- [ ] Email/SMS OTP delivery
- [ ] Video stream analysis
- [ ] Machine learning for violation detection
- [ ] Encryption for sensitive data

### Phase 5: Production Ready
- [ ] Load testing
- [ ] Security audit
- [ ] GDPR compliance review
- [ ] Performance optimization
- [ ] CI/CD pipeline setup

---

## 🔒 Security Recommendations

1. **Use HTTPS** only in production
2. **Implement rate limiting** on all endpoints
3. **Add CSRF protection** to forms
4. **Use secure session cookies** (httpOnly, secure flags)
5. **Encrypt sensitive files** (ID cards, exam answers)
6. **Implement audit logging** for all admin actions
7. **Regular security updates** for dependencies
8. **Penetration testing** before deployment
9. **GDPR compliance** - Data retention policies
10. **Privacy by design** - Minimize data collection

---

## 📚 Recommended Improvements

1. **Add TypeScript** for frontend type safety
2. **Implement testing** (Jest for frontend, pytest for backend)
3. **Add API documentation** (Swagger/OpenAPI)
4. **Implement caching** (Redis) for performance
5. **Load balancing** for scalability
6. **Docker containerization** for deployment
7. **Monitoring and logging** (ELK stack or Datadog)
8. **CI/CD pipeline** (GitHub Actions, GitLab CI)

---

## Summary

Your SECD system has a **solid architectural foundation** but requires **immediate attention to security and functionality** before production deployment. The most critical fixes are:

1. Remove hardcoded credentials
2. Implement proper password hashing
3. Add JWT token authentication
4. Initialize database properly
5. Fix API error handling

The system shows good understanding of React and Flask, but needs maturation in error handling, security practices, and feature completeness. With these fixes implemented, you'll have a professional, secure exam proctoring system.

---

## Next Steps

1. **Start with Phase 1** security fixes immediately
2. Review each critical issue above
3. Implement fixes in order of priority
4. Add comprehensive testing
5. Consider deployment options (AWS, Google Cloud, Docker)

**Estimated effort:** 40-60 hours for all critical and major fixes

Good foundation. Keep building! 🚀
