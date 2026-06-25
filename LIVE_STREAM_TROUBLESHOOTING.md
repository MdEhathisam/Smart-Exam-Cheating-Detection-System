# 🔧 Live Stream Troubleshooting Guide

## 🎯 Issue: Hand Movement Not Showing in Admin Panel

**Problem**: Frame resolution is good, but when shaking hand in front of camera, the admin panel doesn't update.

---

## ✅ Fixes Applied

### 1. **Added Unique Keys to Force React Re-render**
The image component now has a unique key that changes with each frame:
```javascript
key={`${feed.stream_key}-${feed.captured_at}-${feed.frameId}`}
```

### 2. **Added Frame Counter Display**
Admin panel now shows "Frames Received" counter that increments with each frame.

### 3. **Added Comprehensive Logging**
- Candidate side logs when sending frames
- Backend logs every 30th frame
- Admin side logs when receiving frames
- Image onLoad event confirms rendering

### 4. **Verified Frame ID Updates**
Each frame now has a random `frameId` to ensure React detects state changes.

---

## 🔍 Debugging Steps

### Step 1: Check Candidate Side (Browser Console)

**Open candidate exam page, press F12, check console:**

✅ **Expected Output:**
```
📹 Camera resolution: 1280 x 720
⚡ INSTANT capture started at 30 FPS
📊 Actual FPS: 30/s
🚀 SENDING frame to admin { exam_id: 1, faces: 1, frameSize: 450000 }
🚀 SENDING frame to admin { exam_id: 1, faces: 1, frameSize: 450000 }
... (repeating 30 times per second)
```

❌ **If you see:**
```
⚠️ Frame blocked: { isAuthorized: false, ... }
```
→ **Problem**: Exam not authorized. Refresh and login again.

```
⚠️ Socket not connected
```
→ **Problem**: WebSocket disconnected. Check backend is running.

```
📊 Actual FPS: 0/s
```
→ **Problem**: Camera not capturing. Check camera permissions.

### Step 2: Check Backend (Terminal/Console)

**Check backend terminal output:**

✅ **Expected Output:**
```
✅ Candidate user@example.com connected
✅ user@example.com joined exam 1
✅ 30 frames received from user@example.com (total: 30)
✅ 30 frames received from user@example.com (total: 60)
... (every second)
```

❌ **If you see:**
```
❌ Frame rejected: Invalid role
```
→ **Problem**: Candidate not properly authenticated

```
❌ Frame rejected: user@example.com not in exam 1
```
→ **Problem**: Candidate never joined exam via `candidate_join_exam`

**No output at all:**
→ **Problem**: Frames not reaching backend. Check WebSocket connection.

### Step 3: Check Admin Side (Browser Console)

**Open admin dashboard, press F12, check console:**

✅ **Expected Output:**
```
✅ Admin WebSocket connected
📡 Subscribing to live streams...
🔴 FRAME RECEIVED: 1:123 at 10:30:45
✅ Frame rendered: 1:123
🔴 FRAME RECEIVED: 1:123 at 10:30:46
✅ Frame rendered: 1:123
... (repeating 30 times per second)
```

❌ **If you see:**
```
✅ Admin WebSocket connected
(nothing else)
```
→ **Problem**: Frames not being received. Check:
  - Admin subscribed to room "admins"
  - Candidate actually sending frames
  - No firewall blocking WebSocket

```
🔴 FRAME RECEIVED: ...
(but no "✅ Frame rendered")
```
→ **Problem**: Image failing to load. Check:
  - Frame data is valid base64
  - Image too large
  - Browser rendering issues

### Step 4: Check Frame Counter on Screen

**Look at admin panel video card:**

✅ **Expected**: "Frames Received: 125" (incrementing rapidly)

❌ **If counter is:**
- **0**: No frames received at all
- **1**: Only initial frame, no updates
- **Slow increment (< 30/sec)**: Frames arriving but slowly

### Step 5: Check Visual Indicators

**On admin panel:**

✅ **Expected**:
- "⚡ INSTANT (30 FPS)" in header
- "⚡ 30 FPS" pulsing badge (green)
- "INSTANT" overlay on video
- "Just now (~50ms)" in Last Update

❌ **If you see:**
- "Loading full resolution stream..."
  → No frames at all
  
- "5s ago" in Last Update
  → Frames stopped coming

---

## 🛠️ Common Issues & Solutions

### Issue 1: Frames Not Sending (Candidate Side)

**Symptoms:**
- Console shows no "🚀 SENDING frame" messages
- FPS counter shows 0

**Solutions:**
1. **Check camera permissions**
   ```javascript
   // Grant camera access when prompted
   // If denied, refresh and allow
   ```

2. **Check exam authorization**
   - Ensure you started the exam properly
   - Check `isAuthorized` is true

3. **Check WebSocket connection**
   - Backend must be running
   - Check network connectivity
   - Look for connection errors

### Issue 2: Frames Not Reaching Backend

**Symptoms:**
- Candidate sends frames
- Backend receives nothing

**Solutions:**
1. **Check WebSocket endpoint**
   - Verify backend URL is correct
   - Check CORS settings

2. **Check exam join**
   - Candidate must emit `candidate_join_exam` first
   - Check backend logs for "joined exam"

3. **Check network**
   - Firewall not blocking WebSocket
   - No proxy issues

### Issue 3: Frames Not Reaching Admin

**Symptoms:**
- Backend receives frames
- Admin receives nothing

**Solutions:**
1. **Check admin subscription**
   ```javascript
   // Admin must be in "admins" room
   // Check console for "Subscribing to live streams..."
   ```

2. **Check room membership**
   - Backend: Check admin joined "admins" room
   - Look for "joined 'admins' room" in logs

3. **Refresh admin page**
   - Sometimes socket needs reconnection

### Issue 4: Frames Received But Not Displaying

**Symptoms:**
- Console shows "🔴 FRAME RECEIVED"
- Image not updating on screen

**Solutions:**
1. **Check React state**
   - Frame counter should increment
   - If counter stuck, state not updating

2. **Check image rendering**
   - Look for "✅ Frame rendered" in console
   - If missing, image load failed

3. **Check browser cache**
   - Hard refresh: Ctrl+Shift+R
   - Clear browser cache

4. **Check frame data**
   - Verify base64 string is valid
   - Check frame size not too large

### Issue 5: Slow/Laggy Updates

**Symptoms:**
- Frames update but slowly
- Movement has delay

**Check:**
1. **Actual FPS** (candidate console)
   - Should show "30/s"
   - If lower, CPU overloaded

2. **Network latency**
   - Ping backend server
   - Should be < 50ms

3. **Frame counter increment rate**
   - Should increase ~30 per second
   - If slower, bottleneck somewhere

---

## 📊 Expected Performance Metrics

### Candidate Side:
```
Camera FPS: 30 fps
Capture FPS: 30 fps
Frame Size: 350-500KB
Send Rate: 30 frames/sec
```

### Backend:
```
Frames Received: 30/sec per candidate
Processing Time: < 2ms per frame
Broadcast Time: < 1ms per frame
```

### Admin Side:
```
Frames Received: 30/sec per stream
Display Rate: 30 fps
Latency: 50ms average
Frame Counter: +30 per second
```

---

## 🧪 Quick Test Procedure

### Test 1: Basic Connectivity

1. **Start backend**: `python app.py`
2. **Candidate**: Login, start exam, check console
3. **Admin**: Login, go to Monitoring, check console
4. **Verify**: Both show WebSocket connected

### Test 2: Frame Sending

1. **Candidate**: Wave hand in front of camera
2. **Check console**: "🚀 SENDING frame" 30 times/sec
3. **Check FPS**: "📊 Actual FPS: 30/s"
4. **If not**: Check camera permissions, exam authorization

### Test 3: Frame Reception

1. **Backend**: Check logs for "✅ 30 frames received"
2. **Admin console**: Check "🔴 FRAME RECEIVED" messages
3. **Frame counter**: Should increment rapidly
4. **If not**: Check WebSocket rooms, subscriptions

### Test 4: Display Update

1. **Admin panel**: Watch the video
2. **Candidate**: Wave hand quickly
3. **Admin**: Should see movement instantly (< 100ms)
4. **Check**: "✅ Frame rendered" in console
5. **If not**: Check React re-render, image loading

---

## 🔬 Advanced Debugging

### Enable Verbose Logging

**Candidate (ProctorCamera.jsx):**
```javascript
console.log("Frame captured:", snapshot.length, "bytes");
```

**Backend (socket_hub.py):**
```python
# Uncomment to log every frame
print(f"📹 Frame from {email}: {len(frame)} bytes")
```

**Admin (AdminDashboard.jsx):**
```javascript
console.log("State updated:", feed.stream_key, feed.frameId);
```

### Monitor Frame Rate

**Add to Admin component:**
```javascript
useEffect(() => {
  const interval = setInterval(() => {
    console.log("📊 Frames/sec:", 
      Object.keys(frameCounters).map(k => 
        `${k}: ${frameCounters[k]}`
      )
    );
  }, 1000);
  return () => clearInterval(interval);
}, [frameCounters]);
```

### Check WebSocket Health

**Candidate:**
```javascript
console.log("Socket connected:", socketRef.current?.connected);
console.log("Socket ID:", socketRef.current?.id);
```

**Admin:**
```javascript
console.log("Socket connected:", socket?.connected);
console.log("Socket rooms:", socket?.rooms);
```

---

## ✅ Success Checklist

When everything works correctly:

- [ ] Candidate console shows "📊 Actual FPS: 30/s"
- [ ] Candidate console shows "🚀 SENDING frame" 30x/sec
- [ ] Backend logs show "✅ 30 frames received" every second
- [ ] Admin console shows "🔴 FRAME RECEIVED" 30x/sec  
- [ ] Admin console shows "✅ Frame rendered" 30x/sec
- [ ] Frame counter increments by ~30 every second
- [ ] Video shows movement instantly when hand waves
- [ ] Latency shows "Just now (~50ms)"
- [ ] Status badge shows "⚡ 30 FPS"

---

## 🆘 Still Not Working?

### Last Resort Checks:

1. **Restart everything**
   - Kill backend
   - Close all browser tabs
   - Start fresh

2. **Check browser compatibility**
   - Use Chrome or Edge (best support)
   - Enable hardware acceleration
   - Disable extensions

3. **Check network**
   - Use local network (not remote)
   - Disable VPN
   - Check firewall rules

4. **Verify code changes**
   - Ensure all files saved
   - Rebuild frontend: `npm run dev`
   - Restart backend: `python app.py`

5. **Check database**
   - Candidate has exam access
   - Exam is active
   - User roles correct

---

## 📝 Report Template

If still having issues, collect this info:

```
**Candidate Console Output:**
[Paste last 20 lines]

**Backend Console Output:**
[Paste last 20 lines]

**Admin Console Output:**
[Paste last 20 lines]

**Frame Counter Value:** [number]

**Browser:** Chrome/Firefox/Safari [version]

**Network:** Local/Remote

**Issue Description:**
[Describe what you see vs what you expect]
```

---

**Date**: March 11, 2026
**Status**: Enhanced debugging enabled
**Next Step**: Follow debugging steps above to identify issue
