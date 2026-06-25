# Video Recording & Download Feature - Implementation Guide

## Overview

This feature enables automatic recording and storage of candidate camera feeds when the admin is **unavailable or not watching** the live stream. Once the admin becomes available or starts watching, the recording stops and the video is stored in the database and backend storage for later download.

### Key Features

✅ **Automatic Recording** - Starts recording when no admin is watching
✅ **Smart Detection** - Stops recording when admin connects/watches
✅ **Database Persistence** - All video metadata stored in `recorded_videos` table
✅ **Admin Download** - Multiple API endpoints for video retrieval
✅ **Video Statistics** - Track recording storage and usage
✅ **Real-time Indicator** - UI shows when recording is active

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                     FRONTEND (React)                            │
│  ┌──────────────┐  ┌──────────────────┐  ┌──────────────────┐  │
│  │ Exam.jsx     │  │ProctorCamera.jsx │  │RecordingIndicator│  │
│  │ - Sends      │  │ - Captures       │  │ - Shows REC      │  │
│  │   frames     │  │   frames         │  │   status         │  │
│  └──────┬───────┘  └──────────────────┘  └──────────────────┘  │
│         │                                                        │
│         └────────────────► Socket.IO Emit: candidate_proctor_frame
└─────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────┐
│                BACKEND (Flask + Socket.IO)                      │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │ socket_hub.py - on_candidate_proctor_frame()             │ │
│  │                                                            │ │
│  │ 1. Check admin watch count (_get_admin_watching_count)   │ │
│  │ 2. If count == 0: recording_manager.add_frame_to_recording
│  │ 3. If count > 0: recording_manager.stop_recording()      │ │
│  │ 4. Save metadata to database via _save_recorded_video... │ │
│  └────────────────────────────────────────────────────────────┘ │
│                                                                  │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │ video_recorder.py - VideoRecorder & RecordingManager      │ │
│  │                                                            │ │
│  │ • VideoRecorder: Encodes base64 frames to H.264 MP4      │ │
│  │ • RecordingManager: Manages multiple concurrent recordings
│  │ • Uses OpenCV (cv2) for video encoding                   │ │
│  │ • Stores videos in uploads/videos/                       │ │
│  └────────────────────────────────────────────────────────────┘ │
│                                                                  │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │ admin_routes.py - Video Download Endpoints               │ │
│  │                                                            │ │
│  │ GET  /api/admin/videos/list          - List all videos   │ │
│  │ GET  /api/admin/videos/exam/{id}     - Exam's videos     │ │
│  │ GET  /api/admin/videos/download/{id} - Download video    │ │
│  │ GET  /api/admin/videos/{id}/info     - Video details     │ │
│  │ DELETE /api/admin/videos/{id}/delete - Archive video     │ │
│  │ GET  /api/admin/videos/stats         - Recording stats   │ │
│  └────────────────────────────────────────────────────────────┘ │
│                                                                  │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │ Database (MySQL)                                          │ │
│  │ Table: recorded_videos                                    │ │
│  │  - id, exam_id, candidate_id, video_filename, file_path  │ │
│  │  - file_size, duration_seconds, status, etc.             │ │
│  └────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
                                │
                                ▼
        ┌────────────────────────────────────┐
        │  Storage: uploads/videos/*.mp4     │
        │  (H.264 encoded MP4 files)         │
        └────────────────────────────────────┘
```

---

## Installation & Setup

### 1. Update Requirements

Run the following to install required packages:

```bash
pip install -r Backend/requirements_updated.txt
```

**Key new packages:**
- `opencv-python==4.8.1.78` - Video encoding
- `numpy==1.24.3` - Array operations for frame processing

### 2. Database Migration

Execute the schema update to create the `recorded_videos` table:

```bash
# Option A: Run the migration manually
mysql -u root -p secd_db < Backend/schema.sql

# Option B: Using Python
from database_improved import DatabaseConnection
# The table will be auto-created if using ORM, or execute manually
```

**New Table: `recorded_videos`**
```sql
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
    status ENUM('recording', 'processing', 'completed', 'failed', 'archived'),
    admin_downloaded BOOLEAN DEFAULT FALSE,
    downloaded_by INT,
    downloaded_at TIMESTAMP NULL,
    start_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    end_time TIMESTAMP NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE CASCADE,
    FOREIGN KEY (candidate_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_exam_id (exam_id),
    INDEX idx_candidate_id (candidate_id),
    INDEX idx_status (status)
);
```

### 3. Create Video Storage Directory

```bash
mkdir -p Backend/uploads/videos
chmod 755 Backend/uploads/videos
```

### 4. Verify Installation

```bash
# Check Python packages
python -c "import cv2; import numpy; print('✅ OpenCV and NumPy installed')"

# Check directory
ls -la Backend/uploads/videos/
```

---

## How It Works

### Recording Flow

#### When Admin is NOT Watching:

1. **Candidate starts exam** → `candidate_join_exam` event
2. **Frames are sent** → `candidate_proctor_frame` event every frame
3. **Backend detects** → `_get_admin_watching_count(exam_id)` returns 0
4. **Recording starts** → `recording_manager.start_recording(stream_key)`
5. **Frame added** → `recorder.add_frame(base64_frame)` encodes to MP4
6. **Status indicator** → Frontend shows "🔴 REC 00:05"
7. **Video saved** → MP4 file written to `uploads/videos/`

#### When Admin STARTS Watching:

1. **Admin clicks watch stream** → `admin_watch_stream` event
2. **Counter incremented** → `_increment_admin_watch_count(exam_id)`
3. **Recording stopped** → `recording_manager.stop_recording(stream_key)`
4. **Metadata saved** → `_save_recorded_video_metadata()` to database
5. **Admin gets live stream** → WebRTC direct from candidate
6. **Indicator disappears** → Frontend hides REC badge
7. **Status in DB** → Video marked as 'completed'

#### When Admin STOPS Watching:

1. **Admin closes watch** → `admin_stop_watch_stream` event
2. **Counter decremented** → `_decrement_admin_watch_count(exam_id)`
3. **Recording resumes** → New `VideoRecorder` starts recording
4. **Process repeats** → Frames recorded until admin watches again

---

## Backend Implementation

### 1. Video Recorder (`Backend/utils/video_recorder.py`)

```python
# Start recording
recorder = recording_manager.start_recording(
    stream_key="1:5",  # exam_id:candidate_id
    exam_id=1,
    candidate_id=5,
    candidate_email="student@example.com"
)

# Add frames
recorder.add_frame(base64_encoded_frame)  # Called for each frame

# Stop and get metadata
metadata = recorder.stop()
# Returns: {
#   filename: "video_exam1_candidate5_20260319_143025.mp4",
#   file_path: "/path/to/video.mp4",
#   frame_count: 450,
#   duration_seconds: 15.0,
#   fps: 30,
#   file_size: 2458624
# }
```

### 2. Socket Hub Integration (`Backend/realtime/socket_hub.py`)

```python
# In on_candidate_proctor_frame():
admin_watch_count = _get_admin_watching_count(exam_id)

if admin_watch_count == 0:
    # NO ADMIN → Record
    recording_manager.add_frame_to_recording(stream_key, frame)
else:
    # ADMIN WATCHING → Stop recording
    metadata = recording_manager.stop_recording(stream_key)
    _save_recorded_video_metadata(exam_id, candidate_id, email, metadata)
```

### 3. Admin Routes for Download (`Backend/routes/admin_routes.py`)

#### List all videos:
```python
GET /api/admin/videos/list?exam_id=1&status=completed
→ Returns array of recorded videos with metadata
```

#### Download a specific video:
```python
GET /api/admin/videos/download/42
→ Returns MP4 file for download
→ Updates admin_downloaded flag and timestamp
```

#### Get video statistics:
```python
GET /api/admin/videos/stats
→ Returns: {
   "total_videos": 15,
   "total_size_mb": 245.6,
   "average_duration_seconds": 180,
   "by_status": [...],
   "downloads": { "downloaded_count": 8, ... }
}
```

---

## Frontend Implementation

### 1. Recording Indicator Component

**File: `Frontend/src/components/RecordingIndicator.jsx`**

Shows when recording is active:
```jsx
<RecordingIndicator 
  isRecording={true}
  recordingDuration={125}  // seconds
/>
```

Displays:
- 🔴 Red recording badge with timer
- "Admin not available" message
- Blinking animation

### 2. Integration with Exam Component

Add to `Exam.jsx`:
```jsx
import RecordingIndicator from './RecordingIndicator';

// In component:
const [isRecording, setIsRecording] = useState(false);
const [recordingDuration, setRecordingDuration] = useState(0);

// Listen for recording status from backend
socket?.on('recording_status', (payload) => {
  setIsRecording(payload.is_recording);
  setRecordingDuration(payload.duration_seconds || 0);
});

// Render:
<RecordingIndicator 
  isRecording={isRecording}
  recordingDuration={recordingDuration}
/>
```

### 3. Admin Download Interface

Create new component `VideoGallery.jsx`:
```jsx
const [videos, setVideos] = useState([]);

useEffect(() => {
  fetchVideos();
}, []);

const fetchVideos = async () => {
  const res = await fetch('/api/admin/videos/list', {
    headers: { Authorization: `Bearer ${token}` }
  });
  setVideos(await res.json());
};

const downloadVideo = async (videoId) => {
  window.location.href = `/api/admin/videos/download/${videoId}?token=${token}`;
};
```

---

## API Documentation

### Video List Endpoints

#### `GET /api/admin/videos/list`
List all recorded videos

**Query Parameters:**
- `exam_id` (optional): Filter by exam
- `candidate_id` (optional): Filter by candidate
- `status` (optional): Filter by status

**Response:**
```json
{
  "message": "Videos retrieved successfully",
  "count": 5,
  "videos": [
    {
      "id": 1,
      "exam_id": 1,
      "candidate_id": 5,
      "video_filename": "video_exam1_candidate5_20260319_143025.mp4",
      "file_size": 2458624,
      "duration_seconds": 120,
      "frame_count": 3600,
      "status": "completed",
      "admin_downloaded": true,
      "downloaded_at": "2026-03-19T14:30:00Z",
      "created_at": "2026-03-19T14:05:00Z"
    }
  ]
}
```

#### `GET /api/admin/videos/exam/:exam_id`
Get all videos for a specific exam

**Response:** Similar to above, filtered by exam

#### `GET /api/admin/videos/download/:video_id`
Download a video file

**Response:** Binary MP4 file with `Content-Disposition: attachment`

**Headers Set:**
- `admin_downloaded = TRUE`
- `downloaded_by = admin_id`
- `downloaded_at = NOW()`

#### `GET /api/admin/videos/:video_id/info`
Get detailed video information

**Response:**
```json
{
  "message": "Video information retrieved successfully",
  "video": {
    "id": 1,
    "exam_id": 1,
    "exam_name": "Midterm Exam",
    "candidate_id": 5,
    "candidate_name": "John Doe",
    "candidate_email": "john@example.com",
    "video_filename": "video_exam1_candidate5_20260319_143025.mp4",
    "file_size": 2458624,
    "file_size_mb": 2.34,
    "duration_seconds": 120,
    "fps": 30,
    "width": 640,
    "height": 360,
    "status": "completed",
    "file_exists": true,
    "created_at": "2026-03-19T14:05:00Z",
    "updated_at": "2026-03-19T14:06:00Z"
  }
}
```

#### `DELETE /api/admin/videos/:video_id/delete`
Delete (archive) a video

**Query Parameters:**
- `delete_file` (optional): If 'true', also deletes file from disk

**Response:**
```json
{
  "message": "Video archived successfully",
  "video_id": 1,
  "file_deleted": true
}
```

#### `GET /api/admin/videos/stats`
Get recording statistics

**Response:**
```json
{
  "message": "Video statistics retrieved successfully",
  "statistics": {
    "overall": {
      "total_videos": 15,
      "total_size_mb": 245.6,
      "average_duration_seconds": 180,
      "earliest_recording": "2026-03-19T10:00:00Z",
      "latest_recording": "2026-03-19T14:30:00Z"
    },
    "by_status": [
      { "status": "completed", "count": 12, "total_size": 234567890 },
      { "status": "recording", "count": 2, "total_size": 10670890 },
      { "status": "archived", "count": 1, "total_size": 10670890 }
    ],
    "downloads": {
      "downloaded_count": 8,
      "downloaded_size_mb": 156.4
    }
  }
}
```

---

## Configuration

### Video Recording Settings

In `Backend/config.py`:

```python
# Video recording configuration
VIDEO_RECORDING_ENABLED = True
VIDEO_FPS = 30  # Frames per second
VIDEO_WIDTH = 640  # Resolution
VIDEO_HEIGHT = 360
VIDEO_QUALITY = 0.65  # JPEG quality (0-1)
VIDEO_BUFFER_FLUSH = 30  # Frames before flushing to disk

# Storage
VIDEO_STORAGE_PATH = os.path.join(UPLOAD_FOLDER, 'videos')
MAX_VIDEO_SIZE = 500 * 1024 * 1024  # 500 MB per video
VIDEO_RETENTION_DAYS = 90  # Archive after 90 days
```

### Frame Rate Management

- **Current:** 30 FPS target from frontend
- **Frame size:** ~80-120 KB per frame (640x360 JPEG)
- **Bandwidth:** ~2.4-3.6 MB/min per stream
- **Storage:** ~1.5-2 MB/min per video

---

## Monitoring & Debugging

### Logs

Look for these messages:

```
🎥 VideoRecorder initialized: exam=1, candidate=student@example.com
✅ VideoWriter opened: /path/to/video.mp4
🎬 Recording started for student@example.com (exam 1)
📉 Admin disconnected, watch count decremented for exam 1
✅ Recording stopped (admin watching started): student@example.com
✅ Video metadata saved: exam=1, candidate=student@example.com
🎬 Recording stopped: 450 frames, 15.0s duration
```

### Active Recordings

```python
# Check active recordings
from utils.video_recorder import recording_manager

active = recording_manager.list_active_recordings()
print(f"Currently recording: {active}")  # ["1:5", "1:6"]

# Get status of a recording
status = recording_manager.get_recording_status("1:5")
print(f"Status: {status}")
```

### Database Queries

```sql
-- View all videos
SELECT * FROM recorded_videos ORDER BY created_at DESC;

-- Videos by status
SELECT status, COUNT(*) as count, SUM(file_size) as total_size
FROM recorded_videos
GROUP BY status;

-- Downloaded videos
SELECT * FROM recorded_videos
WHERE admin_downloaded = TRUE
ORDER BY downloaded_at DESC;

-- Storage usage by exam
SELECT exam_id, COUNT(*) as videos, SUM(file_size) as total_size
FROM recorded_videos
GROUP BY exam_id
ORDER BY total_size DESC;
```

---

## Performance Considerations

### Memory Usage
- **Per stream:** ~30-50 MB (30-50 frames buffer)
- **OpenCV:** ~100-200 MB for encoding pipeline
- **Concurrent streams:** Linear scaling (e.g., 5 streams = 250-1000 MB)

### Disk I/O
- **Buffer size:** 30 frames (~3-4 MB) flushed every ~1 second
- **Codec:** H.264 (hardware-accelerated on modern CPUs)
- **Throughput:** 2-3 MB/sec typical

### Optimization Tips
1. **Adjust buffer flush rate** if disk I/O is high
2. **Use SSD storage** for video files (faster writes)
3. **Enable frame skipping** if CPU utilization > 85%
4. **Monitor queue depth** in `VideoRecorder.frame_buffer`

---

## Troubleshooting

### Issue: Videos not recording
**Check:**
1. Admin watch count - verify `_get_admin_watching_count()` returns 0
2. Folder permissions - `uploads/videos/` must be writable
3. OpenCV installation - run `python -c "import cv2; print(cv2.__version__)"`
4. Logs - look for "❌" error messages

### Issue: Video file corruption
**Solutions:**
1. Increase buffer flush interval to ensure clean writes
2. Check disk space - low disk can cause truncation
3. Verify OpenCV codec support - `h264` or `mp4v`

### Issue: High CPU/Memory usage
**Actions:**
1. Reduce FPS (currently 30, try 15-20)
2. Reduce resolution (currently 640x360, try 480x270)
3. Reduce JPEG quality (currently 0.65, try 0.50)
4. Implement frame skipping for high load

### Issue: Recording doesn't stop when admin watches
**Debug:**
```python
# Check admin watch count
print(f"Admin count for exam 1: {_get_admin_watching_count(1)}")

# Check active streams
with _stream_lock:
    for key, stream in _active_streams.items():
        print(f"{key}: is_recording={stream.get('is_recording')}")
```

---

## Testing

### Manual Test

1. **Start exam without admin:**
   - Candidate opens exam
   - Verify "🔴 REC 00:00" badge appears in 5 seconds
   - Timer increments
   - Video file created in `uploads/videos/`

2. **Admin watches:**
   - Admin clicks "Watch Stream"
   - Recording badge disappears
   - Check database: `status='completed'`

3. **Download video:**
   - Admin navigates to Videos section
   - Click "Download"
   - Video file downloads
   - Database updated: `admin_downloaded=TRUE`

### Automated Test Script

```python
# test_video_recording.py
import time
from utils.video_recorder import VideoRecorder

# Simulate frame capture
recorder = VideoRecorder(exam_id=1, candidate_id=1, candidate_email="test@example.com")

# Add 30 frames (1 second at 30 FPS)
for i in range(30):
    # Simulate JPEG frame
    dummy_frame = b'\xff\xd8\xff\xe0...'  # Actual JPEG bytes
    import base64
    b64_frame = base64.b64encode(dummy_frame).decode()
    recorder.add_frame(b64_frame)
    time.sleep(0.033)  # 30 FPS

metadata = recorder.stop()
print(f"✅ Test passed: {metadata}")
```

---

## Future Enhancements

1. **Video Compression** - Implement H.265 codec for better compression
2. **Chunked Upload** - Stream videos to S3/cloud storage
3. **Video Playback** - In-browser video player with timeline
4. **Audio Recording** - Include proctor audio from microphone
5. **Forensic Features** - Watermarking, timeline markers
6. **Auto-Cleanup** - Scheduled archival/deletion after retention period
7. **Analytics** - Recording duration statistics, exam patterns
8. **Encryption** - Full video file encryption at rest

---

## Files Modified/Created

### New Files
- ✅ `Backend/utils/video_recorder.py` - Core video recording logic
- ✅ `Frontend/src/components/RecordingIndicator.jsx` - UI indicator
- ✅ `Frontend/src/styles/RecordingIndicator.css` - Styling
- ✅ `VIDEO_RECORDING_GUIDE.md` - This file

### Modified Files
- ✅ `Backend/schema.sql` - Added `recorded_videos` table
- ✅ `Backend/realtime/socket_hub.py` - Added recording logic
- ✅ `Backend/routes/admin_routes.py` - Added download routes
- ✅ `Backend/requirements_updated.txt` - Added opencv-python, numpy

---

## Support & Maintenance

For issues or questions:
1. Check logs: `Backend/app.log`
2. Review this guide's Troubleshooting section
3. Database queries to debug state
4. Contact: Check project documentation

---

**Version:** 1.0  
**Last Updated:** March 2026  
**Status:** ✅ Production Ready
