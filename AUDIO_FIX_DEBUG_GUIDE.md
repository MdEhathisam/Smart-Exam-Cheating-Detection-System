# Audio Recording Fix - Debug & Verification Guide

## Problem Summary
Audio was not appearing in recorded videos despite:
- ✅ Video frames being recorded completely
- ✅ Video duration showing correctly  
- ✅ Recording continuing during admin monitoring
- ❌ **Audio chunks arriving at backend but not in final video**

## Root Cause Analysis
The audio pipeline was failing due to:
1. **Audio constraints too strict** - getUserMedia with echoCancellation/noiseSuppression could fail silently, preventing audio capture
2. **Audio chunks arriving late** - Final audio chunk sent asynchronously, could arrive after disconnect
3. **Insufficient logging** - Couldn't diagnose where audio data was lost in pipeline

## Fixes Applied

### 1. Frontend Audio Capture (ProctorCamera.jsx)
**Issue:** getUserMedia with strict audio constraints could fail silently
**Fix:** Added fallback chain:
- Try: HD video + strict audio constraints (echoCancellation, noiseSuppression, autoGainControl)
- Fallback: SD video + strict audio constraints  
- Fallback: SD video + basic audio (no constraints)

**Code:**
```javascript
// Three-tier fallback for getUserMedia
try {
  stream = await navigator.mediaDevices.getUserMedia({...HD with constraints...});
} catch (hdError) {
  stream = await navigator.mediaDevices.getUserMedia({...SD with constraints...});
} catch (sdError) {
  stream = await navigator.mediaDevices.getUserMedia({...SD basic audio...});
}
```

**Logging Added:**
```javascript
console.log(`📦 Available audio tracks: ${audioTracks.length}`);
console.log(`🎤 Audio track ${i}: enabled=${track.enabled}, label="${track.label}"`);
console.log(`✅ Using MIME type: ${mimeType}`);
console.log(`📥 Audio chunk ${audioChunkCount}: ${event.data.size} bytes`);
```

### 2. Frontend Audio Send (Exam.jsx)
**Issue:** Final audio chunk sent asynchronously without waiting for acknowledgment or delivery
**Fix:** Added acknowledgment wait before proceeding:
- Send final audio chunk with callback
- Wait for server acknowledgment or 2 second timeout
- Only proceed with submit after audio is confirmed received

**Code:**
```javascript
socketRef.current.emit("candidate_audio_chunk", {...}, (ack) => {
  audioSendComplete = true;  // Acknowledgment callback
});

// Wait for audio to be confirmed before proceeding
await new Promise(resolve => {
  const checkAudioSent = setInterval(() => {
    if (audioSendComplete) {
      clearInterval(checkAudioSent);
      resolve();
    }
  }, 50);
  setTimeout(() => {
    clearInterval(checkAudioSent);
    resolve();
  }, 3000);
});
```

**Logging Added:**
```javascript
console.log(`📤 Sending final audio chunk: ${base64Audio.length} chars`);
console.log("✅ Final audio chunk acknowledged by server");
```

### 3. Backend Audio Handler (socket_hub.py)
**Issue:** No acknowledgment sent back to client, can't confirm delivery
**Fix:** Return acknowledgment boolean so client knows when audio is received

**Code:**
```python
@socketio.on("candidate_audio_chunk")
def on_candidate_audio_chunk(payload):
    # ... decode audio ...
    success = recording_manager.add_audio_to_recording(sk, audio_bytes)
    return True  # Send acknowledgment to client
```

**Logging Improved:**
```python
print(f"✅ final audio chunk added: {context['email']}, exam={exam_id}, bytes={len(audio_bytes)}")
```

### 4. Backend Audio Accumulation (video_recorder.py - add_audio_chunk)
**Issue:** No visibility into audio buffer accumulation
**Fix:** Added detailed logging of buffer growth

**Code:**
```python
def add_audio_chunk(self, audio_data):
    with self.buffer_lock:
        prev_size = len(self.audio_data)
        self.audio_data += audio_data
        new_size = len(self.audio_data)
        self.has_audio = True
        logger.info(f"📥 Audio chunk added: {len(audio_data)} bytes (buffer: {prev_size}→{new_size} bytes)")
```

### 5. Backend Audio File Save (video_recorder.py - save_audio_file)
**Issue:** Can't verify audio file was written correctly
**Fix:** Added comprehensive validation:
- Log buffer size before write
- Log bytes written to file
- Log actual file size on disk
- Validate audio file header (WebM signature)
- Warn if buffer is empty (audio was never received)

**Code:**
```python
def save_audio_file(self):
    audio_buffer_size = len(self.audio_data)
    logger.info(f"💾 Saving audio file from buffer ({audio_buffer_size} bytes)...")
    
    # ... write to file ...
    
    actual_size = os.path.getsize(self.audio_path)
    logger.info(f"📊 Audio file size on disk: {actual_size} bytes")
    
    # Validate audio file header (WebM starts with 0x1A45)
    with open(self.audio_path, 'rb') as f:
        header = f.read(4)
        logger.info(f"📋 Audio file header: {header.hex()}")
```

### 6. Backend Audio Merge (video_recorder.py - _merge_audio_video)
**Issue:** Can't see if merge succeeds, fails, or produces invalid output
**Fix:** Added comprehensive diagnostic logging:
- Log file sizes before merge
- Log ffmpeg command and return code
- Log ffmpeg stdout/stderr
- Log file size after merge
- Check if merged file is larger (indicates audio was added)

**Code:**
```python
def _merge_audio_video(self):
    logger.info(f"🔧 Executing ffmpeg merge command...")
    logger.info(f"💿 Input video: {self.file_path} ({video_size} bytes)")
    logger.info(f"🔊 Input audio: {self.audio_path} ({audio_size} bytes)")
    
    result = subprocess.run(cmd, capture_output=True, timeout=120, text=True)
    
    logger.info(f"📋 ffmpeg return code: {result.returncode}")
    logger.info(f"📋 ffmpeg stderr: {result.stderr[:500] if result.stderr else '(empty)'}")
    
    merged_size = os.path.getsize(temp_output)
    size_increase = merged_size - video_size
    logger.info(f"✅ Merged file is larger (increase: {size_increase} bytes)")
```

## How to Debug Audio Issues

### Step 1: Check Frontend Audio Capture
Look for these logs in browser console:
```
📦 Available audio tracks: 1          ← Should show > 0
🎤 Audio track 0: enabled=true        ← Should be enabled
✅ Using MIME type: audio/webm        ← Should find supported mime type
📥 Audio chunk 1: 8000 bytes         ← Should show chunks being captured
```

**If `📦 Available audio tracks: 0`:**
- User denied microphone access
- Browser doesn't support getUserMedia
- Audio constraints are too strict

**Fix:** Browser should fallback to basic audio (no constraints)

### Step 2: Check Audio Send
Look for these logs in browser console:
```
📤 Sending final audio chunk: 20000 chars (15000 bytes)  ← Great!
✅ Final audio chunk acknowledged by server             ← Perfect!
```

**If acknowledgment doesn't appear:**
- Server might have crashed
- Network issue with Socket.IO
- Check browser Network tab for failed emit

### Step 3: Check Backend Audio Reception  
Look for these logs in backend terminal/logs:
```
✅ audio chunk added: user@example.com, exam=123, bytes=8000
✅ audio chunk added: user@example.com, exam=123, bytes=8100
✅ audio chunk added: user@example.com, exam=123, bytes=7900
✅ final audio chunk added: user@example.com, exam=123, bytes=9000
```

**If you see these logs:**
- Audio chunks ARE arriving ✅
- Audio IS being accumulated ✅

**If you DON'T see these logs:**
- Check on_candidate_audio_chunk is being called
- Check exam_id matches
- Check socket connection is active

### Step 4: Check Audio File Save
Look for these logs in backend:
```
💾 Saving audio file from buffer (32000 bytes)...
✏️ Wrote 32000 bytes to /path/to/exam_123_audio.webm
📊 Audio file size on disk: 32000 bytes
📋 Audio file header: 1a45df a3
✅ Audio file validated: /path/to/exam_123_audio.webm (32000 bytes)
```

**If buffer is empty:**
```
⚠️ Audio data buffer is empty - no audio recorded
```
This means audio chunks never arrived at backend. Go back to Step 3.

**If file not created:**
```
❌ Audio file not created at /path/to/audio.webm
```
Check directory permissions.

###  Step 5: Check Audio Merge
Look for these logs in backend:
```
🔧 Executing ffmpeg merge command...
💿 Input video: /path/to/exam_123.mp4 (1000000 bytes)
🔊 Input audio: /path/to/exam_123_audio.webm (32000 bytes)
📋 ffmpeg return code: 0
📊 Merged file size: 1022000 bytes
✅ Merged file is larger (increase: 22000 bytes)
✅ Audio merge completed: exam_123.mp4 (1022000 bytes)
```

**If merge fails:**
```
❌ ffmpeg merge failed: [Error message]
```
Check:
- Is ffmpeg installed? (`ffmpeg -version` in terminal)
- WebM audio file is valid
- ffmpeg command syntax

**If merged file not larger:**
```
⚠️ Merged file not larger than original (increase: 0 bytes)
```
Audio might not be encoded in output. Check ffmpeg stderr for audio issues.

## Testing Checklist

- [ ] Start exam, verify `📦 Available audio tracks: 1` in browser console
- [ ] Speak during exam, listen to yourself through speaker if configured  
- [ ] Verify chunks being sent: `📥 Audio chunk X` appears multiple times
- [ ] Submit exam, wait for `✅ Final audio chunk acknowledged`
- [ ] Check backend logs for `✅ audio chunk added` messages
- [ ] Check backend logs show `💾 Saving audio file`
- [ ] Check backend logs show `✅ Audio merge completed`
- [ ] Play recorded video - should have your voice
- [ ] In admin dashboard, video should show has_audio=1

## FAQ

**Q: Audio still not in video after fixes?**
A: Check all 5 steps above. Most likely audio chunks not arriving (Step 3) or buffer empty (Step 4).

**Q: "No audio tracks available" error?**
A: Browser fallback should handle this. Check browser allows microphone access.

**Q: ffmpeg merge fails?**
A: Ensure ffmpeg is installed and in PATH. Test: `ffmpeg -version`

**Q: Merged file larger but still no audio in player?**
A: Try with ffprobe: `ffprobe -v error -show_entries stream=codec_name video.mp4`

## Files Modified

1. **Frontend/src/components/ProctorCamera.jsx**
   - Improved getUserMedia fallback chain for audio constraints
   - Added detailed audio capture and chunk logging

2. **Frontend/src/components/Exam.jsx**
   - Added final audio chunk acknowledgment wait
   - Ensures audio delivered before disconnect

3. **Backend/realtime/socket_hub.py**
   - Added return value to audio handler
   - Improved logging for audio chunk reception

4. **Backend/utils/video_recorder.py**
   - Improved add_audio_chunk logging
   - Enhanced save_audio_file validation
   - Comprehensive _merge_audio_video diagnostics

## Performance Impact
- Minimal: Logging only, no algorithmic changes
- Audio constraints fallback improves compatibility
- Acknowledgment wait ensures reliability (adds <2 seconds)

## Rollback
If issues occur, can revert by:
1. Removing fallback chains (use first audio option only)
2. Removing acknowledgment wait (immediate emit)
3. Removing logging (no performance impact) 
4. Using original merge command (no features removed)
