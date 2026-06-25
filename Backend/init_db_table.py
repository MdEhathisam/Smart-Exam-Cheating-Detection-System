#!/usr/bin/env python3
"""
Initialize recorded_videos table in database
"""

import MySQLdb
from MySQLdb.cursors import DictCursor

# Database config
config = {
    'host': 'localhost',
    'user': 'root',
    'passwd': 'password',
    'db': 'secd_db',
    'port': 3306,
    'charset': 'utf8mb4',
}

# CREATE TABLE SQL
CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS recorded_videos (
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
"""

try:
    # Connect to database
    connection = MySQLdb.connect(**config)
    cursor = connection.cursor()
    
    print("✅ Connected to database")
    
    # Create table
    cursor.execute(CREATE_TABLE_SQL)
    connection.commit()
    
    print("✅ Table 'recorded_videos' created successfully")
    
    # Verify table exists
    cursor.execute("DESCRIBE recorded_videos")
    columns = cursor.fetchall()
    print(f"✅ Table has {len(columns)} columns")
    
    cursor.close()
    connection.close()
    
except Exception as e:
    print(f"❌ Error: {str(e)}")
    import traceback
    traceback.print_exc()
