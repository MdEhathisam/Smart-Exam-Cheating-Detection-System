-- MFA Check Videos table - for storing environment and mobile distancing check videos
CREATE TABLE IF NOT EXISTS mfa_check_videos (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    check_type ENUM('environment', 'mobile_distancing') NOT NULL,
    file_path VARCHAR(1000) NOT NULL,
    distance_cm INT DEFAULT 0,
    file_size BIGINT DEFAULT 0,
    status ENUM('pending', 'verified', 'flagged') DEFAULT 'pending',
    admin_notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_user_id (user_id),
    INDEX idx_check_type (check_type),
    INDEX idx_created_at (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Add index for admin dashboard queries
CREATE INDEX idx_mfa_checks_time ON mfa_check_videos(created_at DESC);
