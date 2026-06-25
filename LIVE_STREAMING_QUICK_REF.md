# 🎥 Live Streaming - Quick Reference Card

## ⚡ Quick Test (30 seconds)

### Terminal 1 - Backend:
```bash
cd Backend
python app.py
```
Watch for: `✅ Admin [email] connected and joined 'admins' room`

### Browser 1 - Admin:
1. Open `http://localhost:5173/admin-login`
2. Login → Go to "Monitoring" tab
3. Press **F12** → Check console for: `✅ Admin WebSocket connected`

### Browser 2 - Candidate:
1. Open `http://localhost:5173/` (new window/incognito)
2. Login → Complete MFA → Start exam
3. **Allow camera** when prompted
4. Press **F12** → Check console for: `📹 Sending proctor frame...`

### Result:
Admin dashboard should show **live video stream** updating every 4 seconds!

---

## 🔍 Quick Check Commands

### Is WebSocket Connected?
```javascript
// In browser console (Admin or Candidate)
console.log("Connected:", socket?.connected);
```

### See Active Streams (Admin):
```javascript
// In admin dashboard console
console.log("Streams:", Object.keys(liveFeeds).length);
```

### Manual Snapshot Request (Admin):
```javascript
// In admin dashboard console
socket.emit("admin_request_snapshot", {});
```

---

## ✅ Success Indicators

| Component | What to See |
|-----------|-------------|
| **Backend Logs** | `📹 Broadcasting frame from [email]` |
| **Admin Console** | `📹 Received live frame: {...}` |
| **Candidate Console** | `📹 Sending proctor frame to admin` |
| **Admin UI** | Video thumbnail with 🔴 LIVE badge |

---

## ❌ Common Issues

| Problem | Solution |
|---------|----------|
| No streams showing | Check camera permission granted |
| "Socket not connected" | Refresh page, check backend running |
| Camera not starting | Use Chrome/Edge, grant permissions |
| Frames not sending | Check console for connection errors |

---

## 📚 Documentation

- **Full Guide:** [LIVE_STREAMING_GUIDE.md](LIVE_STREAMING_GUIDE.md)
- **Fix Summary:** [LIVE_STREAMING_FIX_SUMMARY.md](LIVE_STREAMING_FIX_SUMMARY.md)
- **Test Script:** `Backend/test_websocket.py`

---

## 🎯 Expected Behavior

```
Candidate opens exam
    ↓
Camera starts (4s delay)
    ↓
Frame captured & sent via WebSocket
    ↓
Backend receives & broadcasts to "admins" room
    ↓
Admin receives & displays in UI
    ↓
(Repeat every 4 seconds)
```

---

## 🚨 Emergency Debug

If nothing works, run all these:

```bash
# 1. Backend
cd Backend
python app.py
# Check: "Starting SocketIO server" appears

# 2. Test WebSocket
cd Backend  
python test_websocket.py
# Check: "✅ Admin WebSocket connection SUCCESS"

# 3. Browser Console (both windows)
# Check for WebSocket connection errors

# 4. Network Tab (F12)
# Filter by "WS" - should see socket.io connection
```

---

**If all indicators show ✅ but still no video, check:**
- Camera permission in browser settings
- HTTPS in production (camera requires secure context)
- CORS settings allow your frontend domain

---

**Last Updated:** March 11, 2026  
**Status:** ✅ Fully Functional
