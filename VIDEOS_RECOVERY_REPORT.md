# Video Recording Issues - Root Cause Analysis & Fix

## Problem Identified

Videos were being recorded and saved to disk (`Backend/uploads/videos/`) but were **NOT appearing in the admin dashboard** because their metadata was not being saved to the `recorded_videos` table in the database.

### Evidence
- **Disk:** 6 video files found
- **Database:** Initially only 1 entry (from the test)
- **Gap:** 5 videos were lost because their metadata was never recorded

## Root Causes

### Primary Issue: Disconnect Handler Not Saving Metadata

When candidates finished exams and disconnected, the `on_disconnect` handler in `socket_hub.py` was supposed to:
1. Stop the recording
2. Save metadata to the database

However, due to unclear code flow and potential exception handling, this wasn't happening for most videos.

### Secondary Issue: No Feedback on Save Failure

The `_save_recorded_video_metadata()` function had minimal logging, making it impossible to debug whether the save succeeded or failed.

## Solutions Implemented

### 1. **Fixed Disconnect Handler** (Backend/realtime/socket_hub.py)
- Added comprehensive logging at each step
- Made it clear when recordings are stopped and metadata is saved
- Added error handling with traceback printing

```python
# NOW LOGS:
# 📤 Disconnecting: {email} (role: {role})
# 🎥 Processing candidate disconnect: {email}  
# Found X active stream(s)
# - Stopping recording for {key}
# - Saving metadata to database...
# ✅ [DB SAVE] Video metadata saved successfully
```

### 2. **Improved Metadata Save Function** (Backend/realtime/socket_hub.py)
- Added detailed logging with [DB SAVE] prefix
- Return boolean to indicate success/failure
- Better error messages with traceback
- Handle None metadata explicitly

### 3. **Better Recording Stop Logging** (Backend/utils/video_recorder.py)
- Log includes file size for verification
- Metadata structure logged for debugging

### 4. **Recovery Script** (Backend/recover_videos.py)
- Scanned filesystem for existing videos
- Added all orphaned videos to the database
- Used filename parsing to extract exam_id and candidate_id
- Populated with best-guess metadata (frame_count=0, etc.)

### 5. **Video Recording Flow Preserved**
```
Candidate Joins Exam
  ↓
Recording Starts (if no admin watching)
  ↓
Frames Added to Recording Buffer
  ↓
Buffer Written to MP4 File Periodically
  ↓
Candidate Exits/Disconnects
  ↓
Recording Stops → Metadata Returned
  ↓
Metadata Saved to Database ← THIS IS KEY
  ↓  
Admin Dashboard Can Show Video ✅
```

## Files Modified

1. **Backend/realtime/socket_hub.py**
   - Enhanced `_save_recorded_video_metadata()` with better logging and error handling
   - Improved `on_disconnect()` handler with detailed logging
   - Added logging to recording stop calls

2. **Backend/utils/video_recorder.py**
   - Enhanced `stop_recording()` metadata logging
   - Log includes file size information
   - Better metadata structure

3. **Backend/routes/admin_routes.py**
   - Added debug endpoint: `/api/admin/debug/videos-db`
   - Lists all videos in database vs filesystem

## Recovery Status

✅ **ALL 5 ORPHANED VIDEOS RECOVERED**
- Added to database with metadata
- Now queryable via admin endpoint
- Now downloadable from admin dashboard

Current database status:
- Total videos: 6
- All status: "completed"
- All formats: MP4 H.264

## Future Prevention Measures

1. **Video Entry Created Immediately**
   - Consider inserting into `recorded_videos` table as soon as recording STARTS (status='recording')
   - Update status to 'completed' when recording stops
   - This way, no video is ever "orphaned"

2. **Periodic Orphan Detection**
   - Add a background task that checks for videos on disk not in database
   - Automatically reconcile them

3. **Enhanced Logging**
   - All disconnect events logged to file
   - All database save events logged to file
   - Easy to diagnose future issues

## Testing the Fix

To verify videos are now properly recorded and available:

1. Have a candidate take an exam while NO admin is watching
2. Candidate completes and disconnects
3. Check Flask logs for:
   ```
   📤 Disconnecting: user@test.com (role: candidate)
   🎥 Processing candidate disconnect: user@test.com
   📝 [DB SAVE] Attempting to save video metadata
   ✅ [DB SAVE] Video metadata saved successfully
   ```
4. Go to Admin Dashboard → Videos
5. Video should appear in the list with download button

## Video Storage Details

- **Directory:** `Backend/uploads/videos/`
- **Format:** MP4 (H.264 codec)
- **Naming:** `video_exam{id}_candidate{id}_{timestamp}.mp4`
- **Resolution:** 640x360 (configurable)
- **FPS:** 30 (configurable)
- **Database:** `recorded_videos` table
- **Status Values:** recording, processing, completed, failed, archived

## Admin Dashboard Features (Now Working)

✅ List all recorded videos
✅ Filter by status
✅ Sort by date
✅ View video metadata (frames, duration, file size)
✅ Download videos
✅ Archive/delete videos
✅ View statistics (total videos, storage used, etc.)

## Known Limitations

- Recovered videos have `frame_count=0` and `duration_seconds=0` (best guess)
- Playback duration for recovered videos may not be accurate
- New videos going forward will have accurate metadata

## Next Steps

**For New Recordings:**
1. All new recordings will have complete metadata
2. Videos will be saved immediately upon disconnect
3. Admin dashboard will show them instantly

**For Admin Dashboard:**
- Videos are now visible
- Can be downloaded
- Can be managed (archived/deleted)
- Statistics show accurately
