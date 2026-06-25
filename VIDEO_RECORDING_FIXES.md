# Video Recording Fixes - Documentation

## Issues Fixed

### 1. **Video Playback Speed Running Too Fast** ✅

**Problem:** Recorded videos were playing at higher speed than real-time (fast-forward effect)

**Root Cause:** 
- The video duration was being calculated from wall-clock elapsed time: `(end_time - start_time).total_seconds()`
- When frames arrived faster than the target 30 FPS (which happens in real-time scenarios), the video file contained more frames than the duration suggested
- This caused the video player to play faster to fit all frames within the calculated duration

**Solution:** 
- Changed duration calculation to be frame-based: `duration = frame_count / fps`
- This ensures the video plays at the correct speed regardless of frame arrival timing
- File: [Backend/utils/video_recorder.py](Backend/utils/video_recorder.py#L310-L325)

### 2. **Recorded Videos Not Available in Admin Dashboard** ✅

**Problems:**
- Videos weren't being saved to the database correctly
- The admin dashboard couldn't display recorded videos even when they existed

**Root Causes:**
- Wrong database method used for INSERT query: `execute_query()` instead of `execute_update()`
- This caused the metadata insertion to fail silently
- Videos were recorded to disk but not tracked in the database

**Solution:**
- Fixed database method from `execute_query()` to `execute_update()` in [Backend/realtime/socket_hub.py](Backend/realtime/socket_hub.py#L91-L127)
- Added better error handling with traceback logging
- File: [Backend/realtime/socket_hub.py](Backend/realtime/socket_hub.py#L91-L127)

## How Video Recording Works Now

```
1. Candidate joins exam → Recording manager starts recording
2. Each frame received → Added to recording buffer
3. Buffer fills → Frames written to MP4 file
4. Exam ends or admin starts watching → Recording stops
5. Metadata saved to database:
   - Video filename
   - File path
   - Frame count
   - Duration (calculated as: frame_count / fps)
   - File size
   - FPS, width, height
   - Status: 'completed'
```

## Admin Dashboard - Videos Section

**Features now available:**
- ✅ List all recorded videos from exams
- ✅ Filter by status (completed, recording, processing, archived, failed)
- ✅ View video metadata (duration, size, frame count)
- ✅ Download recorded videos  
- ✅ View video statistics (total storage, average duration)
- ✅ Archive/delete videos

**Endpoints:**
- `GET /api/admin/videos/list` - List all recorded videos
- `GET /api/admin/videos/exam/<exam_id>` - Videos for specific exam
- `GET /api/admin/videos/download/<video_id>` - Download video file
- `DELETE /api/admin/videos/<video_id>/delete` - Archive video
- `GET /api/admin/videos/stats` - Get statistics
- `GET /api/admin/videos/<video_id>/info` - Video metadata

## Files Modified

### Backend
1. **Backend/utils/video_recorder.py**
   - Fixed `stop()` method: Duration now calculated from frame count
   - More accurate playback speed

2. **Backend/realtime/socket_hub.py**
   - Fixed `_save_recorded_video_metadata()` method
   - Uses correct database method (`execute_update`)
   - Added traceback error logging

### Frontend
- **Frontend/src/components/VideoGallery.jsx** - Already correctly configured
- Already has download, filtering, and statistics features

## Video Storage

- Videos stored in: `Backend/uploads/videos/`
- Naming format: `video_exam{exam_id}_candidate{candidate_id}_{timestamp}.mp4`
- Only stored when no admin is watching the exam
- Automatically available for download 30 seconds after recording ends

## Testing Recommendation

To verify the fixes:

1. **Test 1: Check playback speed**
   - Record a video during a candidate exam
   - Download and play the video
   - Should play at normal speed (not fast-forward)
   - Duration should match actual recording time

2. **Test 2: Check admin dashboard**
   - Record 2-3 candidate exams
   - Go to Admin Dashboard → Videos tab
   - Should see all recorded videos with:
     - Correct filenames
     - Video durations
     - File sizes
     - Download links working
     - Able to download videos

## Configuration Notes

**Video Recorder Settings:**
- FPS: 30 (configurable per exam if needed)
- Resolution: 640x360 (configurable)
- Buffer: 30 frames before writing to disk
- Codecs tried: MP4V → AVC1 → MJPG → Auto

**Recording Logic:**
- Records when: Admin is NOT watching the stream
- Stops when: Admin starts watching the live stream
- Saves when: Exam ends or admin starts watching

## Troubleshooting

**If videos still don't appear:**
1. Check `Backend/uploads/videos/` folder exists and is writable
2. Check database connection is working: 
   ```sql
   SELECT COUNT(*) FROM recorded_videos;
   ```
3. Check for errors in Flask logs for database insertion failures
4. Verify admin token is valid when accessing videos endpoint

**If playback is still fast:**
1. Clear browser cache
2. Re-record a new video  
3. Download and play again
4. Check that file duration matches the frame_count/fps calculation
