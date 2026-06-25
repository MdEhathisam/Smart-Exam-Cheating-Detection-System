# Exam Proctoring System: Rule-Based Algorithms Analysis

## Executive Summary
The exam proctoring system implements a multi-layered rule-based detection framework across frontend (real-time monitoring) and backend (violation flagging). The system evaluates 18+ types of events against configurable thresholds and uses behavior scoring to determine violations.

---

## 1. BEHAVIOR DETECTION RULES (ProctorCamera Component)

### Location: `Frontend/src/components/ProctorCamera.jsx`

#### 1.1 Multi-Face Detection Rule
- **Lines 222-227**: Multi-face event triggered when > 1 face detected
- **Threshold**: `multiple_faces_threshold = 1` (default)
- **Trigger Condition**: `if (faces.length > 1)`
- **Event Emitted**: `MULTI_FACE` with count and snapshot
- **Backend Severity**: CRITICAL
- **Backend Determination**: `faces >= limit + 1` (line 84 in rule_engine.py)

```javascript
// Line 222-227 in ProctorCamera.jsx
if (faces.length > 1) {
  onEvent?.("MULTI_FACE", {
    faces: faces.length,
    snapshot: buildSnapshot(videoRef.current),
  });
}
```

#### 1.2 Distance Anomaly Rule
- **Lines 230-243**: Detects unusual face distance/zoom
- **Calculation**: Face bounding box as ratio of video frame
- **Min Threshold**: `distance_ratio_min = 0.05` (default, too close detected as <5% of frame)
- **Max Threshold**: `distance_ratio_max = 0.45` (default, too far detected as >45% of frame)
- **Formula**: `faceRatio = (box.width * box.height) / (videoWidth * videoHeight)`
- **Event Emitted**: `DISTANCE_ANOMALY` with face_ratio and snapshot

```javascript
// Line 230-235 in ProctorCamera.jsx
const faceRatio = Number(((box.width * box.height) /
  (videoRef.current.videoWidth * videoRef.current.videoHeight)).toFixed(4));
onEvent?.("DISTANCE_ANOMALY", {
  face_ratio: faceRatio,
  snapshot: buildSnapshot(videoRef.current),
});
```

- **Backend Rule** (rule_engine.py, line 95): Triggers if `ratio < 0.05 OR ratio > 0.45`

#### 1.3 Posture Alert / Head Movement Rule
- **Lines 236-243**: Detects off-center head positioning
- **Formula**: Calculates distance of face center from screen center
  - `distanceScore = |face_center_X - screen_center_X| / max(screen_width/2, 1) + |face_center_Y - screen_center_Y| / max(screen_height/2, 1)`
- **Threshold**: `movement_threshold = 5.0` (default)
- **Trigger**: `if (distanceScore > 0.65)`
- **Event Emitted**: `POSTURE_ALERT` with movement_score (0-10 scale)

```javascript
// Line 236-243 in ProctorCamera.jsx
const distanceScore = 
  Math.abs(box.x + box.width / 2 - videoRef.current.videoWidth / 2) / 
  Math.max(videoRef.current.videoWidth / 2, 1) +
  Math.abs(box.y + box.height / 2 - videoRef.current.videoHeight / 2) / 
  Math.max(videoRef.current.videoHeight / 2, 1);
if (distanceScore > 0.65) {
  onEvent?.("POSTURE_ALERT", { movement_score: distanceScore * 10 });
}
```

- **Backend Rule** (rule_engine.py, line 100): Triggers if `movement > 5.0`

#### 1.4 Gaze Away Detection
- **Lines 245-258**: Detects when face/eyes are not visible
- **Detection Method**: 0 faces detected in face detection loop (runs 5fps)
- **Counter Logic**: Increments `gazeMisses` counter
- **Threshold**: `gaze_away_seconds = 8` (default)
- **Duration Trigger**: `if (gazeMisses >= 2)` (at 5fps = 8 seconds)
- **Event Emitted**: `GAZE_AWAY` with duration_seconds

```javascript
// Line 245-258 in ProctorCamera.jsx
if (faces.length === 0) {
  gazeMisses += 1;
  eyeClosureTicks += 1;
  if (gazeMisses >= 2) {
    onEvent?.("GAZE_AWAY", {
      duration_seconds: gazeMisses * 4,
      snapshot: buildSnapshot(videoRef.current),
    });
  }
  // ...
} else {
  gazeMisses = 0;
  eyeClosureTicks = 0;
}
```

**Note**: Duration calculated as `gazeMisses * 4` seconds (face detection runs every 200ms, triggers every 2 ticks)

- **Backend Rule** (rule_engine.py, line 88): Triggers if `seconds > 8.0`

#### 1.5 Eye Closure Detection
- **Same counter as gaze away** (line 246 and 250)
- **Threshold**: `eye_closure_seconds = 5` (default)
- **Counter Logic**: Same `eyeClosureTicks` counter
- **Trigger**: `if (eyeClosureTicks >= 2)`
- **Event Emitted**: `EYE_CLOSURE` with duration_seconds

```javascript
// Line 250-257 in ProctorCamera.jsx
if (eyeClosureTicks >= 2) {
  onEvent?.("EYE_CLOSURE", {
    duration_seconds: eyeClosureTicks * 4,
    snapshot: buildSnapshot(videoRef.current),
  });
}
```

- **Backend Rule** (rule_engine.py, line 92): Triggers if `seconds > 5.0`

#### 1.6 Camera Heartbeat (Health Check)
- **Lines 215-220**: Periodic camera availability check
- **Interval**: `HEARTBEAT_INTERVAL = 10000` ms (10 seconds)
- **Event Emitted**: `CAMERA_HEARTBEAT` with face count, no snapshot stored
- **Backend Rule**: Never triggers violation (returns `triggered: false`)

#### 1.7 Face Detection Loop Configuration
- **Line 193**: Face detection runs at 5fps (`200ms` throttle)
- **Line 194**: `fastMode: true` for performance
- **Line 195**: Limited to `maxDetectedFaces: 3` for efficiency

---

## 2. AUDIO/NOISE MONITORING RULES

### Location: `Frontend/src/components/AudioMonitor.jsx`

#### 2.1 Voice Detection Algorithm (Lines 84-127)

The system distinguishes voice from background noise using frequency analysis:

**Frequency Band Analysis**:
```javascript
// Lines 89-93 in AudioMonitor.jsx
const lowFreq = getEnergyInRange(frequencyData, 0, 300, binSize);       // Sub-bass + fundamental
const voiceFreq = getEnergyInRange(frequencyData, 300, 3500, binSize); // Voice formants
const highFreq = getEnergyInRange(frequencyData, 3500, 8000, binSize); // High frequencies
```

**Voice Characteristics**:
- Male fundamental: 85-255 Hz
- Female fundamental: 165-255 Hz
- Formants (resonance peaks): 500-3500 Hz
- Speech has distinct harmonic structure

**Decision Thresholds** (Lines 96-99):
- `hasVoiceSpectrum = voiceFreq > 15 AND voiceToNoiseRatio > 1.5`
- `hasModerateZCR = zcr > 0.05 AND zcr < 0.4`
- `hasSufficientEnergy = totalEnergy > 30`
- `isVoice = hasVoiceSpectrum AND hasModerateZCR AND hasSufficientEnergy`

**Zero Crossing Rate (ZCR) Calculation** (Lines 140-151):
- Measures how often audio signal changes from positive to negative
- Formula: `crossings / timeData.length`
- Voice has moderate ZCR; noise has higher ZCR

```javascript
// Lines 140-151 in AudioMonitor.jsx
function calculateZeroCrossingRate(timeData) {
  let crossings = 0;
  const centerLine = 128; // 0 for unsigned 8-bit audio
  
  for (let i = 1; i < timeData.length; i++) {
    if ((timeData[i] >= centerLine && timeData[i - 1] < centerLine) ||
        (timeData[i] < centerLine && timeData[i - 1] >= centerLine)) {
      crossings++;
    }
  }
  return crossings / timeData.length;
}
```

#### 2.2 Voice Confidence Scoring (Lines 153-172)

**Weighted Scoring System**:
- Voice-to-noise ratio (40% weight): >2.5 = 0.4, >1.5 = 0.25
- ZCR (30% weight): 0.1-0.3 = 0.3, 0.05-0.4 = 0.15
- Energy (30% weight): >50 = 0.3, >30 = 0.15
- **Result**: Confidence score 0-1.0

```javascript
// Lines 153-172 in AudioMonitor.jsx
function calculateConfidence(voiceToNoiseRatio, zcr, totalEnergy) {
  let confidence = 0;
  // Voice-to-noise ratio contributes 40%
  if (voiceToNoiseRatio > 2.5) confidence += 0.4;
  else if (voiceToNoiseRatio > 1.5) confidence += 0.25;
  // ZCR contributes 30%
  if (zcr > 0.1 && zcr < 0.3) confidence += 0.3;
  else if (zcr > 0.05 && zcr < 0.4) confidence += 0.15;
  // Energy contributes 30%
  if (totalEnergy > 50) confidence += 0.3;
  else if (totalEnergy > 30) confidence += 0.15;
  return Math.min(confidence, 1.0);
}
```

#### 2.3 Alert Triggering Rules (Lines 105-113)

```javascript
// Lines 105-113 in AudioMonitor.jsx
if (voiceResult.isVoice && voiceConfidence > 0.6) {
  alertType = "voice_detected";
  shouldAlert = true;
} else if (!isVoice && normalizedLevel > 7) {
  alertType = "background_noise";
  shouldAlert = true;
}
```

**Alert Conditions**:
1. **Voice Detection**: Voice detected + confidence > 0.6
2. **High Background Noise**: No voice detected + level > 7

**Alert Throttle**: Minimum 10000ms between alerts (line 60)

#### 2.4 Backend Audio Rule (rule_engine.py, Line 72-76)

```python
if event_type == "AUDIO_ALERT":
    level = float(metrics.get("level", 0))
    limit = float(rules.get("audio_threshold", 7))
    triggered = _threshold_exceeded(level, limit, "gt")  # level > 7
    severity = "high" if triggered else "low"
```

---

## 3. TAB SWITCHING DETECTION RULES

### Location: `Frontend/src/components/TabMonitor.jsx`

#### 3.1 Tab Visibility Change Detection
- **Lines 7-8**: Listens to `visibilitychange` event
- **Trigger Condition**: `if (!document.hidden)` - handles tab becoming hidden
- **Event Type**: `TAB_SWITCH`
- **Payload**: Description message

```javascript
// Lines 7-8 in TabMonitor.jsx
const handleVisibilityChange = async () => {
  if (!document.hidden) return;  // Skip when tab comes into focus
  
  const result = await recordViolation(
    examId,
    "TAB_SWITCH",
    "Candidate navigated away from the exam screen."
  );
};
```

#### 3.2 Backend Tab Switch Rule (rule_engine.py, Lines 22-27)

```python
if event_type == "TAB_SWITCH":
    count = int(metrics.get("count", 1))
    limit = int(rules.get("tab_switch_limit", 3))
    triggered = _threshold_exceeded(count, limit)  # count >= 3
    severity = "high" if triggered else "medium"
    description = f"Tab switch count reached {count} of {limit}."
```

**Rule**: Violation triggered when tab switches >= 3 (default)

---

## 4. TELEMETRY AND INPUT ANOMALY RULES

### Location: `Frontend/src/components/Exam.jsx`

#### 4.1 Telemetry Intervals (Lines 36-43)
```javascript
const TELEMETRY_INTERVALS = {
  CAMERA_HEARTBEAT: 10000,      // 10 seconds
  MULTI_FACE: 2000,              // 2 seconds
  DISTANCE_ANOMALY: 3000,        // 3 seconds
  POSTURE_ALERT: 2000,           // 2 seconds
  GAZE_AWAY: 4000,               // 4 seconds
  EYE_CLOSURE: 4000,             // 4 seconds
};
```

- **Purpose**: Throttle duplicate reports during telemetry submission
- **Mechanism**: Track `telemetryLastSentRef` for each event type

#### 4.2 Keystroke Anomaly Detection (Lines 391-399)
- **Collection**: Tracks key presses in `keyCounterRef`
- **Interval**: Evaluates every 15 seconds (line 390)
- **Formula**: `wpm = Math.round(keyCounterRef.current / 5 / 0.25)`
  - Approximates: 4 keystrokes per character, converts to 15-second window
- **Event**: `KEYSTROKE_ANOMALY` with WPM metric
- **Counter Reset**: After reporting or if exam is submitted

```javascript
// Lines 390-399 in Exam.jsx
const typingInterval = window.setInterval(async () => {
  if (submitted || keyCounterRef.current === 0) {
    keyCounterRef.current = 0;
    return;
  }
  const wpm = Math.round(keyCounterRef.current / 5 / 0.25);
  keyCounterRef.current = 0;
  await reportTelemetry("KEYSTROKE_ANOMALY", { wpm });
}, 15000);
```

#### 4.3 Backend Keystroke Rule (rule_engine.py, Lines 49-53)
```python
if event_type == "KEYSTROKE_ANOMALY":
    wpm = float(metrics.get("wpm", 0))
    limit = float(rules.get("typing_speed_wpm", 150))
    triggered = _threshold_exceeded(wpm, limit, "gt")  # wpm > 150
    severity = "medium" if triggered else "low"
```

**Rule**: Violation triggered when WPM > 150 (default)

#### 4.4 Mouse Movement Anomaly (Lines 401-409)
- **Collection**: Tracks mouse distance in `mouseDistanceRef`
- **Formula**: Euclidean distance: `√(ΔX² + ΔY²)`
- **Interval**: Evaluates every 12 seconds
- **Metric Calculation**: `movementRate = mouseDistance / 500`
- **Event**: `MOUSE_ANOMALY` with movement_rate

```javascript
// Lines 401-409 in Exam.jsx
const mouseInterval = window.setInterval(async () => {
  if (submitted || mouseDistanceRef.current === 0) {
    mouseDistanceRef.current = 0;
    return;
  }
  const movementRate = Number((mouseDistanceRef.current / 500).toFixed(2));
  mouseDistanceRef.current = 0;
  await reportTelemetry("MOUSE_ANOMALY", { movement_rate: movementRate });
}, 12000);
```

#### 4.5 Backend Mouse Movement Rule (rule_engine.py, Lines 55-59)
```python
if event_type == "MOUSE_ANOMALY":
    movement = float(metrics.get("movement_rate", 0))
    limit = float(rules.get("movement_threshold", 5))
    triggered = _threshold_exceeded(movement, limit, "gt")  # movement > 5
```

**Rule**: Violation triggered when movement_rate > 5.0 (default)

---

## 5. DEVICE AND NETWORK MONITORING RULES

### Location: `Frontend/src/components/Exam.jsx`

#### 5.1 USB Device Change Detection (Lines 411-428)
- **API**: `navigator.usb.getDevices()`
- **Initial Count**: Set on first check (`usbDeviceCountRef`)
- **Change Detection**: Compare current count with baseline
- **Event**: `USB_DEVICE_CHANGE` with count and connected_devices
- **Throttle**: Every 10 seconds

```javascript
// Lines 411-428 in Exam.jsx
const usbInterval = window.setInterval(async () => {
  if (submitted || !navigator.usb?.getDevices) return;
  const devices = await navigator.usb.getDevices();
  if (usbDeviceCountRef.current === 0) {
    usbDeviceCountRef.current = devices.length;
    return;
  }
  if (devices.length !== usbDeviceCountRef.current) {
    usbChangesRef.current += 1;
    usbDeviceCountRef.current = devices.length;
    await reportTelemetry("USB_DEVICE_CHANGE", {
      count: usbChangesRef.current,
      connected_devices: devices.length,
    });
  }
}, 10000);
```

#### 5.2 Backend USB Rule (rule_engine.py, Lines 125-130)
```python
if event_type == "USB_DEVICE_CHANGE":
    count = int(metrics.get("count", 1))
    limit = int(rules.get("device_change_limit", 1))
    triggered = _threshold_exceeded(count, limit)  # count >= 1
    severity = "high" if triggered else "medium"
```

**Rule**: Violation triggered on first USB device change (count >= 1)

#### 5.3 VPN/Proxy Detection (Lines 430-460)
- **Method 1**: Check connection type for "vpn" string (line 436-438)
- **Method 2**: RTCPeerConnection ICE candidate analysis
  - Check for relay candidates: `typ relay` indicates STUN (line 445)
  - Check for private IPs: Absence of 192.168.x.x or 10.x.x.x (line 449-450)
- **Indicator Scale**: 0-1.0
  - VPN connection type: 1.0
  - Relay candidates: 0.8
  - No private IPs: 0.75

```javascript
// Lines 436-451 in Exam.jsx
const computeVpnIndicator = async () => {
  let indicator = 0;
  const connectionType = navigator.connection?.type || 
    navigator.connection?.effectiveType || "";
  if (String(connectionType).toLowerCase().includes("vpn")) {
    indicator = Math.max(indicator, 1);  // Definite VPN
  }
  const candidates = await collectRtcCandidates();
  const hasRelay = candidates.some((line) => line.includes(" typ relay "));
  if (hasRelay) {
    indicator = Math.max(indicator, 0.8);  // Likely VPN/proxy
  }
  const hasPrivateCandidate = candidates.some(
    (line) => /192\.168\.|10\.|172\.(1[6-9]|2[0-9]|3[01])\./.test(line)
  );
  if (!hasPrivateCandidate && candidates.length > 0) {
    indicator = Math.max(indicator, 0.75);  // Suspicious
  }
  return Number(indicator.toFixed(2));
};
```

- **Evaluation Interval**: Every 30 seconds

#### 5.4 Backend VPN Rule (rule_engine.py, Lines 132-135)
```python
if event_type == "VPN_SUSPECT":
    indicator = float(metrics.get("indicator", 0))
    triggered = indicator >= 0.75  # threshold 0.75
    severity = "high" if triggered else "low"
```

**Rule**: Violation triggered when VPN indicator >= 0.75

#### 5.5 Network Change Detection (Lines 462-470)
- **Events**: Online/offline status changes
- **Metric**: Increment change counter
- **Payload**: Online status + VPN indicator
- **Backend Rule**: triggered when count >= 2 (default)

```javascript
// Lines 462-470 in Exam.jsx
const handleOnlineStatus = async () => {
  networkChangesRef.current += 1;
  const indicator = await computeVpnIndicator();
  await reportTelemetry("NETWORK_CHANGE", {
    count: networkChangesRef.current,
    online: navigator.onLine,
    vpn_indicator: indicator,
  });
};
```

#### 5.6 Device Change Detection (Lines 471-474)
- **Events**: Media device changes (camera, microphone, speakers)
- **API**: `navigator.mediaDevices.addEventListener('devicechange')`
- **Metric**: Counter incremented on each change

---

## 6. VIOLATION FLAGGING LOGIC

### Location: `Backend/models/exam_model.py` (Lines 686-750)

#### 6.1 Telemetry Ingestion Flow

```python
def ingest_telemetry(self, exam_id, event_type, metrics=None, candidate_id=1):
    # Step 1: Initialize storage
    self.initialize_storage()
    
    # Step 2: Get exam and rules
    exam = self._get_exam(exam_id)
    rules = self._resolve_rule_values()
    
    # Step 3: Update behavior profile
    behavior_analyzer = get_behavior_analyzer()
    self._update_behavior_profile(behavior_analyzer, candidate_id, event_type, metrics)
    behavior_score = behavior_analyzer.calculate_behavior_score(candidate_id)
    
    # Step 4: Evaluate event against rules
    evaluation = evaluate_event(rules, event_type, metrics)
    
    # Step 5: Store telemetry event
    telemetry_id = DatabaseConnection.execute_insert(
        "INSERT INTO telemetry_events(...) VALUES(...)"
    )
    
    # Step 6: If triggered, create incident
    if evaluation["triggered"]:
        incident_id = DatabaseConnection.execute_insert(
            "INSERT INTO violations(...) VALUES(...)"
        )
        DatabaseConnection.execute_update(
            "UPDATE exams SET violation_count = violation_count + 1 WHERE id=%s"
        )
```

#### 6.2 Violation Count Threshold (Lines 739-745)

```python
if int(updated_exam["violation_count"] or 0) >= int(rules.get("overall_violation_limit", 3)):
    DatabaseConnection.execute_update(
        "UPDATE exams SET status=%s, end_time=UTC_TIMESTAMP() WHERE id=%s",
        ("flagged", exam_id),  # Auto-flag exam after 3 violations
    )
```

**Rule**: Exam auto-submits/flags when **violation_count >= 3** (default)

#### 6.3 Incident Record Structure (Lines 746-762)

```python
incident = {
    "id": incident_id,
    "exam_id": exam_id,
    "candidate_id": candidate_id,
    "violation_type": event_type,
    "severity": evaluation["severity"],
    "description": evaluation["description"],
    "status": "pending",
    "telemetry_id": telemetry_id,
    "detected_at": _iso_now(),
}
```

---

## 7. VIOLATION SEVERITY LEVELS

### Backend Severity Classification (rule_engine.py)

| Event Type | Condition | Severity | Auto-Trigger |
|---|---|---|---|
| MULTI_FACE | faces > 1 | CRITICAL | Yes (immediate) |
| CAMERA_BLOCKED | Always | HIGH | Yes |
| TAB_SWITCH | count >= 3 | HIGH | Yes (3rd switch) |
| DEVICE_CHANGE | count >= 1 | HIGH | Yes (1st change) |
| USB_DEVICE_CHANGE | count >= 1 | HIGH | Yes |
| NETWORK_CHANGE | count >= 2 | HIGH | Yes |
| VPN_SUSPECT | indicator >= 0.75 | HIGH | Yes |
| AUDIO_ALERT | level > 7 | HIGH | Yes |
| POSTURE_ALERT | movement > 5 | MEDIUM | Yes |
| GAZE_AWAY | seconds > 8 | MEDIUM | Yes |
| EYE_CLOSURE | seconds > 5 | MEDIUM | Yes |
| KEYSTROKE_ANOMALY | wpm > 150 | MEDIUM | Yes |
| MOUSE_ANOMALY | movement > 5 | MEDIUM | Yes |
| DISTANCE_ANOMALY | ratio out of bounds | MEDIUM | Yes |
| FULLSCREEN_EXIT | count >= 2 | HIGH | Yes |
| COPY_PASTE | count >= 2 | MEDIUM | Yes |

---

## 8. BEHAVIOR ANALYSIS ENGINE

### Location: `Backend/utils/behavior_engine.py`

#### 8.1 Behavior Profile Components (Lines 29-46)

```python
{
    "exam_id": exam_id,
    "start_time": datetime.now(),
    "question_timings": [],        # Per-question time tracking
    "input_patterns": [],          # Typing speed, pause duration
    "focus_events": [],            # Tab switches, gaze away
    "interaction_rhythm": [],      # User action timestamps
    "anomaly_score": 0.0,
    "behavior_flags": []           # Detected anomalies
}
```

#### 8.2 Timing Consistency Analysis (Lines 74-99)

**Suspiciously Fast Answers**:
- Trigger: Recent answer time < 30% of average AND < 10 seconds
- Flag: `suspiciously_fast_answer` (MEDIUM severity)

**Inconsistent Timing Pattern**:
- Trigger: Standard deviation > 80% of average (3+ answers)
- Flag: `inconsistent_timing_pattern` (LOW severity)

#### 8.3 Input Pattern Analysis (Lines 101-119)

**Typing Speed Spike**:
- Trigger: Recent WPM > 2x average AND > 150 WPM
- Flag: `typing_speed_spike` (MEDIUM severity)

#### 8.4 Behavior Score Calculation (Lines 134-158)

**Weighted Components** (Total: 0-100):
- Timing consistency: 25% weight
- Input patterns: 25% weight
- Focus maintenance: 30% weight
- Interaction rhythm: 20% weight

**Status Classification**:
```python
if overall_score < 40: status = "suspicious"
elif overall_score < 60: status = "concerning"
else: status = "normal"
if overall_score >= 80: status = "excellent"
```

---

## 9. ADMIN RULE CONFIGURATION

### Location: `Backend/routes/admin_routes.py` (Lines 431-443)

#### 9.1 Rule Retrieval Endpoint
```python
@admin_bp.route("/rules", methods=["GET"])
@admin_token_required
def rules():
    return jsonify({"rules": exam_state.get_rules()}), 200
```

#### 9.2 Rule Update Endpoint
```python
@admin_bp.route("/rules", methods=["PUT"])
@admin_token_required
def rules():
    data = request.get_json(silent=True) or {}
    rules_payload = data.get("rules")
    try:
        rules = exam_state.update_rules(rules_payload)
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    return jsonify({"message": "Rules updated successfully", "rules": rules}), 200
```

### Default Rule Values (exam_model.py, Lines 60-151)

```python
self.default_rules = {
    "tab_switch_limit": {"value": 3, "severity": "high"},
    "audio_threshold": {"value": 7, "severity": "medium"},
    "multiple_faces_threshold": {"value": 1, "severity": "critical"},
    "typing_speed_wpm": {"value": 150, "severity": "low"},
    "movement_threshold": {"value": 5, "severity": "medium"},
    "clipboard_events_limit": {"value": 2, "severity": "medium"},
    "fullscreen_exit_limit": {"value": 2, "severity": "high"},
    "network_change_limit": {"value": 2, "severity": "high"},
    "device_change_limit": {"value": 1, "severity": "high"},
    "eye_closure_seconds": {"value": 5, "severity": "medium"},
    "gaze_away_seconds": {"value": 8, "severity": "medium"},
    "distance_ratio_min": {"value": 0.05, "severity": "medium"},
    "distance_ratio_max": {"value": 0.45, "severity": "medium"},
    "overall_violation_limit": {"value": 3, "severity": "critical"},
}
```

---

## 10. EXAM AUTO-SUBMISSION LOGIC

### Location: `Frontend/src/components/Exam.jsx` (Lines 329-343)

#### 10.1 Violation Response Handling
```javascript
if (data.submitted) {  // Backend signals exam should be auto-submitted
  if (!autoSubmittingRef.current) {
    autoSubmittingRef.current = true;
    await submitExam(examId, answersRef.current, 
                     data.violations ?? violationsRef.current, 
                     { auto: true });
  }
  setSubmitted(true);
  setMessage("Exam auto-submitted due to repeated suspicious activity.");
}
```

#### 10.2 Backend Trigger Condition
- Backend returns `submitted: true` when `violation_count >= 3`
- Frontend receives this and triggers auto-submission

---

## 11. SUMMARY TABLE OF ALL RULES

| Rule Category | Event Type | Frontend Trigger | Backend Threshold | Auto-Violate |
|---|---|---|---|---|
| **Behavior Detection** | MULTI_FACE | faces > 1 | faces >= 2 | YES |
| | GAZE_AWAY | no face 8s+ | seconds > 8 | YES |
| | EYE_CLOSURE | no face 5s+ | seconds > 5 | YES |
| | POSTURE_ALERT | head off-center | movement > 5 | YES |
| | DISTANCE_ANOMALY | face distance | ratio < 0.05 OR > 0.45 | YES |
| **Audio** | AUDIO_ALERT | voice OR noise | level > 7 | YES |
| **Tab Control** | TAB_SWITCH | visibility hidden | count >= 3 | YES (3rd) |
| **Input Anomalies** | KEYSTROKE_ANOMALY | 15s interval | wpm > 150 | YES |
| | MOUSE_ANOMALY | 12s interval | movement > 5 | YES |
| **Device Changes** | USB_DEVICE_CHANGE | device list change | count >= 1 | YES |
| | DEVICE_CHANGE | media devices change | count >= 1 | YES |
| **Network** | NETWORK_CHANGE | online/offline | count >= 2 | YES |
| | VPN_SUSPECT | connection analysis | indicator >= 0.75 | YES |
| **System** | CAMERA_BLOCKED | permission denied | always | YES |
| | CAMERA_HEARTBEAT | 10s interval | never | NO |

---

## 12. THREAT MODEL

### Rules Designed to Detect:
1. **Cheating via External Help**: Multi-face, gaze away, audio alerts
2. **Technical Assistance**: Device changes, USB devices, VPN/proxy
3. **Distraction/Sleep**: Eye closure, gaze away, posture
4. **Answer Copying**: Tab switches, clipboard events
5. **Unnatural Behavior**: Typing speed spikes, unnatural timings, mouse bursts
6. **Environmental Changes**: Network disconnections, device swaps

### Integration with Telemetry:
- All events flow through `exam_state.ingest_telemetry()`
- Behavior analyzer tracks patterns concurrently
- Desktop agent can submit high-trust signals with `source: "desktop_agent"`

---

## 13. FORENSIC LOGGING

### Logged at Multiple Levels:

**Telemetry Events** (telemetry_events table):
```sql
CREATE TABLE telemetry_events (
    id INT AUTO_INCREMENT PRIMARY KEY,
    exam_id INT NOT NULL,
    candidate_id INT NOT NULL,
    event_type VARCHAR(100) NOT NULL,       -- e.g., "MULTI_FACE"
    metrics JSON,                           -- raw event data
    evaluation JSON,                        -- rule evaluation result
    captured_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
```

**Violations** (violations table):
```sql
CREATE TABLE violations (
    id INT AUTO_INCREMENT PRIMARY KEY,
    exam_id INT NOT NULL,
    violation_type VARCHAR(100),
    severity VARCHAR(50),
    description TEXT,
    evidence_path VARCHAR(255),            -- snapshot path or telemetry ID
    status VARCHAR(50) DEFAULT 'pending'
)
```

**Appeals** (incident_appeals table):
```sql
CREATE TABLE incident_appeals (
    id INT AUTO_INCREMENT PRIMARY KEY,
    incident_id INT NOT NULL,
    reason TEXT NOT NULL,
    status VARCHAR(50) DEFAULT 'pending',
    submitted_at TIMESTAMP,
    resolved_at TIMESTAMP
)
```

---

## 14. KEY INSIGHTS

1. **Real-time Detection**: All frontend rules execute continuously without user interaction
2. **Configurable Thresholds**: Admin can adjust all 13+ rule parameters via `/admin/rules` endpoint
3. **Behavior Profiling**: Concurrent tracking enables machine learning-ready feature extraction
4. **Multi-layer Verification**: Frontend detects + backend validates + behavior analyzer flags
5. **Forensic Evidence**: Snapshots preserved for critical events (MULTI_FACE, GAZE_AWAY, DISTANCE_ANOMALY)
6. **Appeal System**: Candidates can challenge flagged incidents with manual review
7. **Auto-submission**: Exam automatically submitted after 3 violations
8. **Desktop Integration**: High-trust signals from desktop agent bypass some frontend verification

