USE secd_db;

CREATE TABLE IF NOT EXISTS telemetry_events (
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
    FOREIGN KEY (incident_id) REFERENCES violations(id) ON DELETE CASCADE,
    FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE CASCADE,
    FOREIGN KEY (candidate_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_appeal_incident_id (incident_id),
    INDEX idx_appeal_exam_id (exam_id),
    INDEX idx_appeal_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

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
    is_encrypted BOOLEAN DEFAULT TRUE,
    encryption_key_version VARCHAR(32) DEFAULT 'v1',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (uploaded_by) REFERENCES users(id) ON DELETE SET NULL,
    INDEX idx_question_banks_uploaded_by (uploaded_by),
    INDEX idx_question_banks_active (is_active)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS question_bank_access_logs (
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
    INDEX idx_admin_mfa_expires_at (expires_at),
    FOREIGN KEY (admin_id) REFERENCES admin_users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS system_runtime_state (
    id INT PRIMARY KEY,
    is_halted BOOLEAN DEFAULT FALSE,
    reason TEXT,
    details JSON,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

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