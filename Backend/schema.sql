-- Database Schema for SECD System
-- Create database
CREATE DATABASE IF NOT EXISTS secd_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE secd_db;

-- Users table
CREATE TABLE users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    phone VARCHAR(15),
    status ENUM('active', 'inactive', 'suspended') DEFAULT 'active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_email (email),
    INDEX idx_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Exams table
CREATE TABLE exams (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    exam_name VARCHAR(255) NOT NULL,
    exam_code VARCHAR(50) UNIQUE NOT NULL,
    duration_minutes INT DEFAULT 120,
    start_time TIMESTAMP,
    end_time TIMESTAMP,
    status ENUM('pending', 'in_progress', 'submitted', 'flagged', 'cancelled') DEFAULT 'pending',
    violation_count INT DEFAULT 0,
    total_questions INT,
    passing_score INT,
    score INT,
    question_randomization BOOLEAN DEFAULT TRUE,
    random_seed INT NULL,
    auto_submit_on_expiry BOOLEAN DEFAULT TRUE,
    grace_period_seconds INT DEFAULT 30,
    security_mode VARCHAR(30) DEFAULT 'strict',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_user_id (user_id),
    INDEX idx_exam_code (exam_code),
    INDEX idx_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Exam Questions table
CREATE TABLE exam_questions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    exam_id INT NOT NULL,
    question_number INT NOT NULL,
    question_text TEXT NOT NULL,
    question_type ENUM('short_answer', 'essay', 'multiple_choice') DEFAULT 'short_answer',
    marks INT DEFAULT 1,
    display_order INT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE CASCADE,
    INDEX idx_exam_id (exam_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Exam Answers table
CREATE TABLE exam_answers (
    id INT AUTO_INCREMENT PRIMARY KEY,
    exam_id INT NOT NULL,
    question_id INT NOT NULL,
    user_answer TEXT,
    marks_obtained INT DEFAULT 0,
    submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE CASCADE,
    FOREIGN KEY (question_id) REFERENCES exam_questions(id) ON DELETE CASCADE,
    INDEX idx_exam_id (exam_id),
    UNIQUE KEY unique_exam_question (exam_id, question_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Violations table
CREATE TABLE violations (
    id INT AUTO_INCREMENT PRIMARY KEY,
    exam_id INT NOT NULL,
    violation_type VARCHAR(100) NOT NULL,
    severity ENUM('low', 'medium', 'high', 'critical') DEFAULT 'medium',
    description TEXT,
    evidence_path VARCHAR(500),
    detected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    reviewed_at TIMESTAMP NULL,
    reviewed_by INT,
    status ENUM('pending', 'reviewed', 'resolved', 'dismissed') DEFAULT 'pending',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE CASCADE,
    FOREIGN KEY (reviewed_by) REFERENCES users(id),
    INDEX idx_exam_id (exam_id),
    INDEX idx_severity (severity),
    INDEX idx_status (status),
    INDEX idx_violation_type (violation_type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ID Verification table
CREATE TABLE id_verifications (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    exam_id INT,
    id_filename VARCHAR(500) NOT NULL,
    id_type ENUM('government_id', 'passport', 'driver_license') DEFAULT 'government_id',
    status ENUM('pending', 'verified', 'rejected') DEFAULT 'pending',
    verified_at TIMESTAMP NULL,
    verified_by INT,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE SET NULL,
    FOREIGN KEY (verified_by) REFERENCES users(id),
    INDEX idx_user_id (user_id),
    INDEX idx_exam_id (exam_id),
    INDEX idx_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Admin Users table
CREATE TABLE admin_users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    role ENUM('admin', 'moderator', 'auditor') DEFAULT 'moderator',
    permissions JSON,
    is_active BOOLEAN DEFAULT TRUE,
    last_login TIMESTAMP NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    UNIQUE KEY unique_admin_user (user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- System Rules table
CREATE TABLE system_rules (
    id INT AUTO_INCREMENT PRIMARY KEY,
    rule_name VARCHAR(255) NOT NULL,
    rule_key VARCHAR(100) UNIQUE NOT NULL,
    description TEXT,
    rule_config JSON,
    is_enabled BOOLEAN DEFAULT TRUE,
    severity ENUM('low', 'medium', 'high', 'critical') DEFAULT 'medium',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_is_enabled (is_enabled),
    INDEX idx_rule_key (rule_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Audit Logs table
CREATE TABLE audit_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    admin_id INT,
    action VARCHAR(255) NOT NULL,
    entity_type VARCHAR(100),
    entity_id INT,
    old_values JSON,
    new_values JSON,
    ip_address VARCHAR(50),
    user_agent TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (admin_id) REFERENCES admin_users(id),
    INDEX idx_admin_id (admin_id),
    INDEX idx_action (action),
    INDEX idx_created_at (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- System Logs table
CREATE TABLE system_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    log_level ENUM('DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL') DEFAULT 'INFO',
    message TEXT NOT NULL,
    context JSON,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_log_level (log_level),
    INDEX idx_created_at (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Telemetry Events table
CREATE TABLE telemetry_events (
    id INT AUTO_INCREMENT PRIMARY KEY,
    exam_id INT NOT NULL,
    candidate_id INT NOT NULL,
    event_type VARCHAR(100) NOT NULL,
    metrics JSON,
    evaluation JSON,
    captured_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE CASCADE,
    INDEX idx_telemetry_exam_id (exam_id),
    INDEX idx_telemetry_event_type (event_type),
    INDEX idx_telemetry_captured_at (captured_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Incident Appeals table
CREATE TABLE incident_appeals (
    id INT AUTO_INCREMENT PRIMARY KEY,
    incident_id INT NOT NULL,
    exam_id INT NOT NULL,
    candidate_id INT NOT NULL,
    reason TEXT NOT NULL,
    status VARCHAR(50) DEFAULT 'pending',
    resolution_notes TEXT,
    submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    resolved_at TIMESTAMP NULL,
    FOREIGN KEY (incident_id) REFERENCES violations(id) ON DELETE CASCADE,
    FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE CASCADE,
    FOREIGN KEY (candidate_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_appeal_incident_id (incident_id),
    INDEX idx_appeal_exam_id (exam_id),
    INDEX idx_appeal_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Question Banks table
CREATE TABLE question_banks (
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
    is_encrypted BOOLEAN DEFAULT TRUE,
    encryption_key_version VARCHAR(32) DEFAULT 'v1',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (uploaded_by) REFERENCES users(id) ON DELETE SET NULL,
    INDEX idx_question_banks_uploaded_by (uploaded_by),
    INDEX idx_question_banks_active (is_active)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Question Bank Access Logs table
CREATE TABLE question_bank_access_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    question_bank_id INT NULL,
    exam_id INT NULL,
    accessed_by INT NULL,
    access_type VARCHAR(100) DEFAULT 'read',
    outside_window BOOLEAN DEFAULT FALSE,
    details JSON,
    accessed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (question_bank_id) REFERENCES question_banks(id) ON DELETE SET NULL,
    FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE SET NULL,
    FOREIGN KEY (accessed_by) REFERENCES users(id) ON DELETE SET NULL,
    INDEX idx_question_bank_access_bank_id (question_bank_id),
    INDEX idx_question_bank_access_exam_id (exam_id),
    INDEX idx_question_bank_accessed_at (accessed_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Admin MFA Challenges table
CREATE TABLE admin_mfa_challenges (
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
    INDEX idx_admin_mfa_expires_at (expires_at),
    FOREIGN KEY (admin_id) REFERENCES admin_users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Runtime Security State table
CREATE TABLE system_runtime_state (
    id INT PRIMARY KEY,
    is_halted BOOLEAN DEFAULT FALSE,
    reason TEXT,
    details JSON,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Insert sample system rules
INSERT INTO system_rules (rule_name, rule_key, description, rule_config, is_enabled, severity) VALUES
('Tab Switch Detection', 'tab_switch', 'Detects when user switches tabs during exam', JSON_OBJECT('max_switches', 3), TRUE, 'high'),
('Multiple Faces Detection', 'multiple_faces', 'Detects multiple people in frame', JSON_OBJECT('threshold', 1), TRUE, 'critical'),
('Screen Share Detection', 'screen_share', 'Detects screen sharing attempt', JSON_OBJECT('enabled', true), TRUE, 'high'),
('Network VPN Detection', 'vpn_detection', 'Detects VPN or proxy usage', JSON_OBJECT('enabled', true), TRUE, 'medium'),
('Copy-Paste Prevention', 'copy_paste', 'Prevents copy-paste operations', JSON_OBJECT('enabled', true), TRUE, 'medium'),
('Unusual Typing Speed', 'typing_speed', 'Flags unusually fast typing', JSON_OBJECT('threshold_wpm', 150), TRUE, 'low'),
('Excessive Movement', 'movement_detection', 'Detects excessive body movement', JSON_OBJECT('threshold', 5), TRUE, 'medium'),
('Prolonged Eye Closure', 'eye_closure', 'Detects prolonged eye closure', JSON_OBJECT('threshold_seconds', 5), TRUE, 'medium');

INSERT INTO system_rules (rule_name, rule_key, description, rule_config, is_enabled, severity) VALUES
('Tab Switch Limit', 'tab_switch_limit', 'Maximum allowed tab switches before auto-flagging', JSON_OBJECT('value', 3), TRUE, 'high'),
('Audio Threshold', 'audio_threshold', 'Audio spike threshold for alerts', JSON_OBJECT('value', 7), TRUE, 'medium'),
('Multiple Faces Threshold', 'multiple_faces_threshold', 'Maximum allowed faces in frame', JSON_OBJECT('value', 1), TRUE, 'critical'),
('Typing Speed Threshold', 'typing_speed_wpm', 'Typing speed anomaly threshold', JSON_OBJECT('value', 150), TRUE, 'low'),
('Movement Threshold', 'movement_threshold', 'Movement score threshold', JSON_OBJECT('value', 5), TRUE, 'medium'),
('Clipboard Events Limit', 'clipboard_events_limit', 'Maximum clipboard events before escalation', JSON_OBJECT('value', 2), TRUE, 'medium'),
('Fullscreen Exit Limit', 'fullscreen_exit_limit', 'Maximum fullscreen exits before escalation', JSON_OBJECT('value', 2), TRUE, 'high'),
('Network Change Limit', 'network_change_limit', 'Maximum network changes before escalation', JSON_OBJECT('value', 2), TRUE, 'high'),
('Device Change Limit', 'device_change_limit', 'Maximum device changes before escalation', JSON_OBJECT('value', 1), TRUE, 'high'),
('Eye Closure Threshold', 'eye_closure_seconds', 'Eye closure threshold in seconds', JSON_OBJECT('value', 5), TRUE, 'medium'),
('Gaze Away Threshold', 'gaze_away_seconds', 'Gaze away threshold in seconds', JSON_OBJECT('value', 8), TRUE, 'medium'),
('Distance Ratio Minimum', 'distance_ratio_min', 'Minimum acceptable face ratio in the frame', JSON_OBJECT('value', 0.05), TRUE, 'medium'),
('Distance Ratio Maximum', 'distance_ratio_max', 'Maximum acceptable face ratio in the frame', JSON_OBJECT('value', 0.45), TRUE, 'medium')
ON DUPLICATE KEY UPDATE
    rule_name = VALUES(rule_name),
    description = VALUES(description),
    rule_config = VALUES(rule_config),
    severity = VALUES(severity);

INSERT INTO system_runtime_state (id, is_halted, reason, details)
VALUES (1, FALSE, NULL, JSON_OBJECT())
ON DUPLICATE KEY UPDATE id = VALUES(id);

-- Recorded Videos table - for storing candidate videos when admin is unavailable
CREATE TABLE recorded_videos (
    id INT AUTO_INCREMENT PRIMARY KEY,
    exam_id INT NOT NULL,
    candidate_id INT NOT NULL,
    video_filename VARCHAR(500) NOT NULL,
    file_path VARCHAR(1000) NOT NULL,
    file_size BIGINT DEFAULT 0,
    duration_seconds INT DEFAULT 0,
    frame_count INT DEFAULT 0,
    fps INT DEFAULT 30,
    width INT DEFAULT 640,
    height INT DEFAULT 360,
    codec VARCHAR(50) DEFAULT 'H264',
    has_audio BOOLEAN DEFAULT FALSE,
    status ENUM('recording', 'processing', 'completed', 'failed', 'archived') DEFAULT 'recording',
    admin_downloaded BOOLEAN DEFAULT FALSE,
    downloaded_by INT,
    downloaded_at TIMESTAMP NULL,
    start_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    end_time TIMESTAMP NULL,
    admin_available_at TIMESTAMP NULL,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE CASCADE,
    FOREIGN KEY (candidate_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (downloaded_by) REFERENCES admin_users(id) ON DELETE SET NULL,
    INDEX idx_exam_id (exam_id),
    INDEX idx_candidate_id (candidate_id),
    INDEX idx_status (status),
    INDEX idx_created_at (created_at),
    INDEX idx_exam_candidate (exam_id, candidate_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Create indexes for performance
CREATE INDEX idx_violations_created_at ON violations(created_at);
CREATE INDEX idx_exam_answers_submitted_at ON exam_answers(submitted_at);
CREATE INDEX idx_id_verifications_created_at ON id_verifications(created_at);
