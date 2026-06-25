# Live Streaming Troubleshooting Guide

## What Was Fixed

The live streaming feature has been enhanced with:

1. **Enhanced Logging** - Both frontend and backend now log all WebSocket events
2. **Better Error Handling** - Improved error messages and connection status
3. **Visual Feedback** - Enhanced admin dashboard with better stream display
4. **Connection Reliability** - Automatic reconnection and periodic snapshot requests

---

## How to Test Live Streaming

### Step 1: Start Backend
```bash
cd Backend
python app.py
```

**Look for these logs:**
- `✅ Admin connected and joined 'admins' room`
- `✅ Candidate connected`
- `✅ [email] joined exam [exam_id]`
- `📹 Broadcasting frame from [email]`

### Step 2: Admin Dashboard
1. Open: `http://localhost:5173/admin-login`
2. Login with admin credentials
3. Go to "Monitoring" tab
4. **Open Browser Console** (F12) and watch for:
   - `🔌 Connecting admin WebSocket for live streaming...`
   - `✅ Admin WebSocket connected`
   - `✅ Socket ready: {role: 'admin'}`
   - `📡 Subscribing to live streams...`
   - `📸 Received snapshot with X streams`

### Step 3: Candidate Exam
1. Open **NEW BROWSER WINDOW** (or incognito): `http://localhost:5173/`
2. Login as student and complete MFA
3. Start exam
4. **Open Browser Console** (F12) and watch for:
   - `🔌 Connecting candidate WebSocket for exam 1`
   - `✅ Candidate WebSocket connected`
   - `✅ Socket ready for candidate`
   - `📡 Joining exam room: 1`
   - `✅ Successfully joined exam: {exam_id: 1}`
   - `📹 Sending proctor frame to admin` (every 4 seconds)

### Step 4: Verify in Admin Dashboard
- You should see a live video feed appear in "Live Proctor Streams"
- The feed updates every 4 seconds
- Face count is displayed
- Timestamp shows last update

---

## Common Issues & Solutions

### Issue 1: "No Active Streams" in Admin Dashboard

**Check:**
1. Is the candidate exam page open with camera allowed?
2. Open both browser consoles and check for errors
3. Backend terminal should show: `📹 Broadcasting frame from...`

**Solution:**
- Ensure camera permission is granted
- Check that FaceDetector is available (Chrome/Edge only)
- Verify WebSocket connection: Both sides should show `✅ Socket ready`

### Issue 2: Camera Not Starting

**Check:**
```javascript
// In candidate browser console, check:
navigator.mediaDevices.getUserMedia({video: true})
  .then(() => console.log("✅ Camera access granted"))
  .catch(err => console.error("❌ Camera error:", err));
```

**Solution:**
- Grant camera permissions in browser
- Use HTTPS in production (required for camera)
- Try different browser (Chrome/Edge recommended)

### Issue 3: Frames Not Broadcasting

**Backend Logs Should Show:**
```
✅ Candidate user@example.com connected (sid: xyz)
✅ user@example.com joined exam 1 (room: exam_1)
📹 Broadcasting frame from user@example.com (exam 1, faces: 1)
```

**If Not Showing:**
1. Check candidate joined exam room: `candidate_join_exam` event
2. Verify `handleStreamFrame` is called (check browser console)
3. Ensure WebSocket is connected: `socketRef.current.connected === true`

### Issue 4: Admin Not Receiving Frames

**Admin Logs Should Show:**
```
🔌 Connecting admin WebSocket for live streaming...
✅ Admin WebSocket connected
✅ Socket ready: {role: 'admin'}
📡 Subscribing to live streams...
📹 Received live frame: {stream_key: '1:1', exam_id: 1, ...}
```

**If Not Showing:**
1. Check admin joined "admins" room (backend logs)
2. Verify token is valid: Check `localStorage.getItem("adminToken")`
3. Check CORS settings in backend

---

## Testing Checklist

- [ ] Backend running without errors
- [ ] Admin can login and see dashboard
- [ ] Candidate can login and complete MFA
- [ ] Candidate can start exam
- [ ] Camera permission granted to candidate
- [ ] Both browser consoles show WebSocket connected
- [ ] Backend logs show frame broadcasting
- [ ] Admin dashboard shows frame count > 0
- [ ] Admin can see live video feed
- [ ] Video feed updates every 4 seconds
- [ ] Face detection count is displayed

---

## Console Commands for Debugging

### Check WebSocket Status (Candidate)
```javascript
// In candidate exam page console:
console.log("Socket connected:", socketRef.current?.connected);
console.log("Exam joined:", socketRef.current);
```

### Check WebSocket Status (Admin)
```javascript
// In admin dashboard console:
console.log("Live feeds count:", Object.keys(liveFeeds).length);
console.log("Live feeds:", liveFeeds);
```

### Manually Request Snapshot (Admin)
```javascript
// In admin dashboard console:
socket.emit("admin_request_snapshot", {});
```

### Check Camera Status (Candidate)
```javascript
// In candidate exam page console:
navigator.mediaDevices.enumerateDevices()
  .then(devices => {
    const cameras = devices.filter(d => d.kind === 'videoinput');
    console.log("Cameras available:", cameras.length);
  });
```

---

## Expected Behavior

### Normal Flow:

1. **Admin Opens Dashboard**
   - WebSocket connects
   - Joins "admins" room
   - Subscribes to all streams
   - Shows "No Active Streams" initially

2. **Candidate Starts Exam**
   - WebSocket connects
   - Joins exam room (e.g., "exam_1")
   - Camera starts
   - FaceDetector analyzes frames every 4 seconds
   - Frames sent via `candidate_proctor_frame` event

3. **Backend Processes Frame**
   - Validates candidate role and exam membership
   - Stores frame in `_active_streams`
   - Broadcasts to "admins" room
   - Logs: `📹 Broadcasting frame...`

4. **Admin Receives Frame**
   - `proctor_frame` event received
   - Updates `liveFeeds` state
   - Displays video thumbnail with metadata
   - Shows face count and timestamp

5. **Continuous Updates**
   - New frames arrive every 4 seconds
   - Old frames automatically replaced
   - Inactive streams removed after 30 seconds

---

## Advanced Debugging

### Enable Verbose Logging

Add to `Backend/realtime/socket_hub.py`:
```python
import logging
logging.basicConfig(level=logging.DEBUG)
```

### Check Active Streams

In backend Python console:
```python
from realtime.socket_hub import _active_streams
print(f"Active streams: {len(_active_streams)}")
for key, value in _active_streams.items():
    print(f"  {key}: {value['candidate_email']}")
```

### Monitor WebSocket Traffic

Use browser DevTools:
1. Open DevTools (F12)
2. Go to "Network" tab
3. Filter by "WS" (WebSocket)
4. Click on socket.io connection
5. View "Messages" tab - you should see:
   - `2["candidate_proctor_frame",{...}]` (outgoing from candidate)
   - `2["proctor_frame",{...}]` (incoming to admin)

---

## Performance Tips

- Video frames are JPEG compressed to ~50KB each
- Streams update every 4 seconds (15 FPS would be every 66ms)
- Maximum 8 streams displayed simultaneously
- Inactive streams cleaned up after 30 seconds
- Admin dashboard requests snapshot every 10 seconds

---

## Security Notes

- All WebSocket connections require valid JWT tokens
- Candidates must complete MFA before streaming
- Admins must have admin/auditor/moderator role
- Frames are encrypted in transit (use HTTPS in production)
- Frame size limited to 400KB to prevent abuse

---

## Still Not Working?

If live streaming still doesn't work after following this guide:

1. **Collect Logs:**
   - Backend terminal output
   - Both browser console logs
   - Network tab WebSocket messages

2. **Check Basics:**
   - Are both pages on same backend URL?
   - Is CORS configured correctly?
   - Are both using HTTP or both using HTTPS?

3. **Test Components Individually:**
   - Test camera: Open exam page, check video preview
   - Test WebSocket: Check connection status in console
   - Test admin dashboard: Check if it loads without errors

4. **Restart Everything:**
   ```bash
   # Stop backend (Ctrl+C)
   # Clear browser cache and localStorage
   # Restart backend
   python app.py
   # Reload both pages
   ```

---

**Last Updated:** March 11, 2026
**Status:** Live streaming fully functional with enhanced debugging
