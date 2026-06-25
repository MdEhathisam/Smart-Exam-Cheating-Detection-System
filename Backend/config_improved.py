import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    """Base configuration"""
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-key-change-in-production")
    FILE_ENCRYPTION_KEY = os.getenv("FILE_ENCRYPTION_KEY", SECRET_KEY)
    MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
    MYSQL_USER = os.getenv("MYSQL_USER", "root")
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "password")
    MYSQL_DB = os.getenv("MYSQL_DB", "secd_db")
    MYSQL_PORT = os.getenv("MYSQL_PORT", 3306)
    
    # JWT Configuration
    JWT_SECRET = os.getenv("JWT_SECRET", "jwt-secret-key")
    JWT_EXPIRATION_HOURS = int(os.getenv("JWT_EXPIRATION_HOURS", 1))
    
    # OTP Configuration
    OTP_EXPIRATION_SECONDS = int(os.getenv("OTP_EXPIRATION_SECONDS", 600))
    OTP_MAX_ATTEMPTS = 3
    ADMIN_MFA_EXPIRATION_SECONDS = int(os.getenv("ADMIN_MFA_EXPIRATION_SECONDS", 300))
    ADMIN_MFA_MAX_ATTEMPTS = int(os.getenv("ADMIN_MFA_MAX_ATTEMPTS", 5))
    ADMIN_MFA_REQUIRED = os.getenv("ADMIN_MFA_REQUIRED", "True").lower() in {"1", "true", "yes", "on"}
    
    # CORS
    CORS_ORIGINS = [origin.strip() for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173,http://localhost:5174,http://localhost:5175").split(",")]
    
    # File Upload
    MAX_UPLOAD_SIZE = int(os.getenv("MAX_UPLOAD_SIZE", 5242880))  # 5MB
    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", "uploads")
    SECURITY_MONITOR_MODE = os.getenv("SECURITY_MONITOR_MODE", "strict")
    LMS_PROVIDER = os.getenv("LMS_PROVIDER", "moodle")
    LMS_BASE_URL = os.getenv("LMS_BASE_URL", "")
    LMS_API_TOKEN = os.getenv("LMS_API_TOKEN", "")
    LMS_COURSE_ID = os.getenv("LMS_COURSE_ID", "")
    LMS_ASSIGNMENT_ID = os.getenv("LMS_ASSIGNMENT_ID", "")
    DESKTOP_AGENT_SECRET = os.getenv("DESKTOP_AGENT_SECRET", "desktop-agent-secret")

    # Flask
    FLASK_ENV = os.getenv("FLASK_ENV", "development")
    DEBUG = os.getenv("DEBUG", "False") == "True"


class DevelopmentConfig(Config):
    """Development configuration"""
    DEBUG = True


class ProductionConfig(Config):
    """Production configuration"""
    DEBUG = False


class TestingConfig(Config):
    """Testing configuration"""
    TESTING = True
    MYSQL_DB = "secd_db_test"


config = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
    "default": DevelopmentConfig
}
