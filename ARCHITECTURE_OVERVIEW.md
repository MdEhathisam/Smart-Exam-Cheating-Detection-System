# System Architecture Overview

## Complete Video Recording & Management System

```
┌─────────────────────────────────────────────────────────────────────────┐
│                    ADMIN DASHBOARD (React/Vite)                        │
│                        http://localhost:5173                            │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  ┌─ Navigation ────────────────────────────────────────────────────┐   │
│  │ [Monitoring] [Reports] [Security] [Videos] [🗑️ Database Cleanup] │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│                                                                         │
│  ┌─ Videos Tab ────────────────────────────────────────────────────┐   │
│  │ VideoGallery Component                                          │   │
│  │ • List all recorded videos                                      │   │
│  │ • Filter by exam/status                                         │   │
│  │ • Download button → GET /api/admin/videos/download/{id}        │   │
│  │ • Enhanced error handling with [DOWNLOAD] logging              │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│                                                                         │
│  ┌─ Database Cleanup Tab ──────────────────────────────────────────┐   │
│  │ OrphanedVideosCleanup Component                                 │   │
│  │ • Scan for orphaned records                                     │   │
│  │ • Show summary: Total / Accessible / Orphaned                  │   │
│  │ • Select individual or all orphaned records                    │   │
│  │ • Delete button → POST /api/admin/cleanup/orphaned-records/... │   │
│  │ • Real-time status and confirmation                            │   │
│  │ • Detailed/Compact view modes                                  │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
                                    │
                                    │ HTTPS/Socket.IO
                                    │
┌─────────────────────────────────────────────────────────────────────────┐
│                      BACKEND API (Flask)                                │
│                       http://localhost:5000                             │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  ┌─ Video Management Endpoints ────────────────────────────────────┐   │
│  │ GET    /api/admin/videos/list                                   │   │
│  │ GET    /api/admin/videos/stats                                  │   │
│  │ GET    /api/admin/videos/download/{id}   ← Enhanced validation  │   │
│  │ GET    /api/admin/videos/{id}/info                              │   │
│  │ DELETE /api/admin/videos/{id}/delete                            │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│                                                                         │
│  ┌─ Database Cleanup Endpoints (NEW) ──────────────────────────────┐   │
│  │ GET  /api/admin/cleanup/orphaned-records                        │   │
│  │      → Returns: total, accessible, orphaned counts + records    │   │
│  │                                                                  │   │
│  │ POST /api/admin/cleanup/orphaned-records/delete                │   │
│  │      → Accepts: video_ids (array or "all")                      │   │
│  │      → Returns: deleted_count, failed_count, details            │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│                                                                         │
│  ┌─ Socket.IO Handlers (Real-time) ────────────────────────────────┐   │
│  │ on_candidate_audio_chunk() ← Audio streaming from frontend      │   │
│  │ • Receives base64 audio data                                    │   │
│  │ • Buffers in RecordingManager                                   │   │
│  │ • Sends acknowledgment back to frontend                         │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│                                                                         │
│  ┌─ Utils & Services ──────────────────────────────────────────────┐   │
│  │ VideoRecorder (video_recorder.py)                               │   │
│  │ • add_audio_chunk() - Buffer audio chunks                       │   │
│  │ • save_audio_file() - Save as WebM Opus                         │   │
│  │ • _merge_audio_video() - FFmpeg merge to MP4                    │   │
│  │                                                                  │   │
│  │ RecordingManager                                                │   │
│  │ • Manages recording lifecycle per exam                          │   │
│  │ • Calls VideoRecorder for merge                                 │   │
│  │ • Stores metadata in database                                   │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
                                    │
                                    │ SQL Queries
                                    │
┌─────────────────────────────────────────────────────────────────────────┐
│                   MYSQL DATABASE                                        │
│                  recorded_videos table                                  │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│ Columns:                                                                │
│ • id (PRIMARY KEY)                                                      │
│ • exam_id, candidate_id (FOREIGN KEYS)                                 │
│ • file_path (VARCHAR) ← Used for orphaned detection                    │
│ • video_filename, file_size, duration, fps, frame_count                │
│ • has_audio (BOOLEAN)                                                   │
│ • status ('pending', 'completed', 'archived')                          │
│ • admin_downloaded, downloaded_by, downloaded_at                       │
│ • created_at, updated_at (TIMESTAMPS)                                  │
│                                                                         │
│ Queries executed by cleanup endpoints:                                 │
│ • SELECT * FROM recorded_videos WHERE status != 'archived'            │
│ • UPDATE recorded_videos SET status='archived' WHERE id=X             │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
                                    │
                                    │
┌─────────────────────────────────────────────────────────────────────────┐
│                   FILE SYSTEM STORAGE                                   │
│            Backend/uploads/videos/                                      │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│ Video Files (MP4 with embedded MP3 audio):                             │
│ • exam_video_123.mp4  ✅ File exists (accessible)                      │
│ • exam_video_124.mp4  ✅ File exists (accessible)                      │
│ • exam_video_125.mp4  ❌ FILE DELETED (orphaned in DB)                │
│                                                                         │
│ Cleanup Process:                                                        │
│ 1. Detect: Check if file_path points to existing file                 │
│ 2. Report: List orphaned records (file missing, DB entry exists)       │
│ 3. Delete: Mark DB record as archived (soft delete)                    │
│ 4. Result: Database and filesystem consistent                          │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## Data Flow Diagrams

### Audio Recording Flow
```
Candidate
    │
    ├─→ Microphone Permission
    │     │
    │     ├→ MediaRecorder initialized
    │     │   Constraint: audio: true (✅ Compatible)
    │     │
    │     └→ Audio Track forced enabled
    │
    ├─→ Speak into Microphone
    │     │
    │     └→ PCM captured → WebM Opus encoded (128kbps)
    │
    ├─→ 1-Second Audio Chunks
    │     │
    │     └→ Base64 encoded
    │
    └─→ Socket.IO every 2 seconds
         │
         └→ Backend: on_candidate_audio_chunk()
              │
              ├→ Decode base64 → Raw audio
              │
              ├→ Buffer in RecordingManager
              │
              └→ Send acknowledgment (True)
                 
When exam submits:
    │
    ├→ Final audio chunk sent (is_final: true)
    │
    ├→ VideoRecorder.save_audio_file()
    │   └→ Save buffered data as WebM Opus
    │
    ├→ FFmpeg merge:
    │   ├─ Input: video MP4 + audio WebM
    │   ├─ Codec: libmp3lame (MP3 192kbps) or AAC fallback
    │   ├─ Output: Single MP4 file
    │   └─ Cleanup: Remove temporary audio file
    │
    └→ Store in Backend/uploads/videos/
       Database record saved with metadata
```

### Download Flow
```
Admin clicks Download
    │
    ├→ Frontend: handleDownload(videoId, filename)
    │   │
    │   └→ Console: [DOWNLOAD] Starting for video X
    │
    ├→ Fetch: GET /api/admin/videos/download/{id}
    │   │
    │   └→ Header: Authorization: Bearer {token}
    │
    └→ Backend: download_video() endpoint
         │
         ├─ [VALIDATE] File exists
         │   └─ If not: Return 404 with hint to use cleanup
         │
         ├─ [VALIDATE] File is regular file (not directory)
         │   └─ If not: Return 500 with error
         │
         ├─ [VALIDATE] File readable (permission check)
         │   └─ If not: Return 500 with permission error
         │
         ├─ [VALIDATE] File not empty (size > 0)
         │   └─ If not: Return 400 with empty error
         │
         ├─ [LOG] File ready: X bytes
         │
         ├─ [UPDATE] Database: admin_downloaded=TRUE, downloaded_at=NOW()
         │   └─ Non-critical (continues if fails)
         │
         └─ [STREAM] Flask send_file()
              │
              ├─ MIME type: video/mp4
              ├─ Headers: Content-Disposition (attachment)
              └─ Headers: CORS access headers
                 
Frontend receives response:
    │
    ├→ Check response.ok
    │   │
    │   ├─ If yes: Get blob
    │   │   └─ Validate blob size
    │   │   └─ Create download link
    │   │   └─ Trigger download
    │   │
    │   └─ If no: Parse error JSON
    │       └─ Show specific error to user
    │       └─ Console: [DOWNLOAD] Error: {specific reason}
    │
    └→ Console: [DOWNLOAD] Download complete/failed
```

### Cleanup Flow
```
Admin: Click "🗑️ Database Cleanup" tab
    │
    ├→ Frontend: OrphanedVideosCleanup component loads
    │
    └→ Click "🔄 Scan for Orphaned"
         │
         ├→ Fetch: GET /api/admin/cleanup/orphaned-records
         │   │
         │   └→ Header: Authorization: Bearer {token}
         │
         └→ Backend: get_orphaned_records() endpoint
              │
              ├─ [QUERY] SELECT all recorded_videos (not archived)
              │
              ├─ [LOOP] For each video:
              │   │
              │   ├─ Get file_path from record
              │   │
              │   ├─ Check: os.path.exists(file_path)?
              │   │   ├─ Yes → Add to accessible_count
              │   │   └─ No → Add to orphaned list
              │   │
              │   └─ Collect metadata (id, filename, size, date, reason)
              │
              ├─ [RESPONSE] Return summary + orphaned records list
              │
              └─ Frontend displays:
                  │
                  ├─ Summary stats
                  ├─ Detailed/compact table view
                  ├─ Checkboxes for selection
                  └─ Delete button enabled
                
Admin: Select records & click "Delete"
    │
    ├→ Show confirmation dialog
    │   └─ "Delete X record(s)? Cannot be undone."
    │
    └→ If confirmed:
         │
         ├→ POST /api/admin/cleanup/orphaned-records/delete
         │   │
         │   └→ Body: {video_ids: [123, 456], reason: "..."}
         │
         └→ Backend: delete_orphaned_records() endpoint
              │
              ├─ [LOOP] For each video_id:
              │   │
              │   ├─ [UPDATE] SET status='archived' WHERE id=X
              │   │   ├─ Success → deleted_count++
              │   │   └─ Failure → failed_ids.push(id)
              │   │
              │   └─ [LOG] Archived video X
              │
              ├─ [RESPONSE] Return counts and details
              │
              └─ Frontend shows success message
                  │
                  ├─ "✓ Successfully deleted X record(s)"
                  ├─ Refresh list (auto-call scan again)
                  └─ Orphaned count decreases
```

---

## Integration Points

### Audio System
- **ProctorCamera.jsx** → Captures audio
- **Exam.jsx** → Sends audio chunks
- **Socket.IO** → Transmits to backend
- **socket_hub.py** → Receives chunks
- **VideoRecorder.py** → Merges audio
- **database** → Stores has_audio flag

### Download System
- **VideoGallery.jsx** → UI for download
- **admin_routes.py** → Validates and streams
- **database** → Queries video metadata
- **filesystem** → Retrieves MP4 file

### Cleanup System
- **OrphanedVideosCleanup.jsx** → Cleanup UI
- **AdminDashboard.jsx** → Tab integration
- **admin_routes.py** → Cleanup endpoints
- **database** → Identifies orphaned records
- **filesystem** → Verifies file existence

---

## Error Handling Strategy

```
┌─ Frontend Error ────────────────────────────────────┐
│ User Action → HTTP Request                          │
│              │                                       │
│              └→ Response received                    │
│                 │                                    │
│                 ├─ 200 OK → Process data            │
│                 │  └─ Validate blob size            │
│                 │  └─ Show result                   │
│                 │                                    │
│                 └─ 4xx/5xx → Parse error JSON       │
│                    └─ Extract error message         │
│                    └─ Console: [PREFIX] Error: msg  │
│                    └─ Show to user                  │
│                                                     │
└─────────────────────────────────────────────────────┘

┌─ Backend Error ─────────────────────────────────────┐
│ Request received → Access check                      │
│                  └─ Token valid?                     │
│                  └─ Admin authorized?                │
│                                                     │
│ → Business Logic                                     │
│ ├─ SQL query failed → 500 Internal Error           │
│ ├─ File not found → 404 with details               │
│ ├─ Permission denied → 500 with reason             │
│                                                     │
│ → Response sent → Console logged                     │
│    ├─ 📥 Request info                              │
│    ├─ ✓ Success or ✗ Error                         │
│    └─ 📤 Response data                             │
│                                                     │
└─────────────────────────────────────────────────────┘
```

---

## Security Layers

```
Layer 1: Authentication
├─ Admin login required (username/password)
└─ Token stored in localStorage

Layer 2: Authorization  
├─ All API calls check Authorization header
├─ Token validated against admin session
└─ Invalid/expired → 401 Unauthorized

Layer 3: Input Validation
├─ video_ids must be integers or "all"
├─ file_path normalized with os.path.normpath()
├─ SQL queries use parameterized statements (no injection)

Layer 4: Output Sanitization
├─ Error messages don't expose file system paths
├─ Database errors shown as generic messages
├─ Detailed logs in backend only

Layer 5: Soft Deletes
├─ Records marked archived, not permanently deleted
├─ Can be recovered if needed
└─ No data loss on accidental cleanup
```

---

## Performance Considerations

```
Download Performance:
├─ Flask send_file() uses streaming (not loading entire file)
├─ Works efficiently for large MP4 files (100MB+)
└─ No memory issue even with multiple concurrent downloads

Cleanup Performance:
├─ scan: O(n) where n = number of videos in DB
│  └─ File existence check: os.path.exists() (fast)
├─ delete: O(m) where m = selected videos
│  └─ One UPDATE per video (indexed by id)
└─ Should complete in <1 second for 1000+ records

Audio Pipeline:
├─ Streaming chunks (not one huge upload)
├─ 2-second transmission interval
├─ Socket.IO acknowledgment prevents queue buildup
├─ FFmpeg merge is CPU-bound (not network-bound)
```

---

This architecture ensures:
✅ Reliable audio recording on all systems
✅ Safe video downloads with validation
✅ Easy database maintenance
✅ Clear error messages for users
✅ Efficient implementation
✅ Secure operations

**Production ready!** 🚀
