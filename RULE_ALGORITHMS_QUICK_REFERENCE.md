# Rule-Based Algorithms: Quick Reference Guide

## Frontend Event Generation Points

### ProctorCamera.jsx (Face Detection Loop - 5fps)
| Line | Event | Condition | Payload |
|------|-------|-----------|---------|
| 215-220 | CAMERA_HEARTBEAT | Every 10 seconds | faces, timestamp |
| 222-227 | MULTI_FACE | faces.length > 1 | faces count, snapshot |
| 230-235 | DISTANCE_ANOMALY | Calculates face ratio | face_ratio |
| 236-243 | POSTURE_ALERT | distanceScore > 0.65 | movement_score (0-10) |
| 245-258 | GAZE_AWAY | gazeMisses >= 2 (8s+) | duration_seconds |
| 250-257 | EYE_CLOSURE | eyeClosureTicks >= 2 (8s+) | duration_seconds |

### AudioMonitor.jsx (Voice Analysis)
| Line | Algorithm | Method | Trigger |
|------|-----------|--------|---------|
| 89-93 | Frequency Band Analysis | FFT 0-300Hz, 300-3500Hz, 3500-8000Hz | Energy calculation |
| 96-99 | Voice Detection | voiceFreq > 15 AND voiceToNoiseRatio > 1.5 | And ZCR and Energy |
| 140-151 | Zero Crossing Rate | Count signal transitions / total samples | ZCR 0.05-0.4 |
| 153-172 | Confidence Scoring | Weighted: 40% ratio + 30% ZCR + 30% energy | Score 0-1.0 |
| 105-113 | Alert Triggers | Voice (conf > 0.6) OR Noise (level > 7) | Every 10s+ |

### TabMonitor.jsx (Tab Visibility)
| Line | Event | Condition | Notes |
|------|-------|-----------|-------|
| 7-20 | TAB_SWITCH | document.hidden = true | Records on EACH tab switch |

### Exam.jsx (Input & Network Events)
| Event | Collection Interval | Metric Calculation | Trigger |
|-------|-------------------|-------------------|---------|
| KEYSTROKE_ANOMALY | 15 seconds | wpm = keyCount / 5 / 0.25 | Reported every 15s if keys pressed |
| MOUSE_ANOMALY | 12 seconds | movementRate = distance / 500 | Reported every 12s if mouse moved |
| USB_DEVICE_CHANGE | 10 seconds | count incremented | On device count change |
| VPN_SUSPECT | 30 seconds | indicator (0-1.0) | Connection analysis |
| NETWORK_CHANGE | On event | online status + VPN check | On online/offline event |
| DEVICE_CHANGE | On event | device count incremented | On media device change |

---

## Backend Rule Engine (rule_engine.py)

### Scoring Function: `_threshold_exceeded(actual, limit, comparison)`
- **"gte"** (default): `actual >= limit`
- **"gt"**: `actual > limit`

### Result Structure
```json
{
  "triggered": boolean,
  "severity": "critical|high|medium|low",
  "description": "human readable message",
  "score": 0-100,
  "recommended_action": "pause_exam|review|warn_candidate|none|lock_content"
}
```

### Rule Evaluation Matrix

| Event Type | Backend Check | Threshold | Triggered Severity |
|---|---|---|---|
| TAB_SWITCH | count >= limit | 3 | HIGH |
| FULLSCREEN_EXIT | count >= limit | 2 | HIGH |
| COPY_PASTE | count >= limit | 2 | MEDIUM |
| KEYSTROKE_ANOMALY | wpm > limit | 150 | MEDIUM |
| MOUSE_ANOMALY | movement > limit | 5.0 | MEDIUM |
| AUDIO_ALERT | level > limit | 7.0 | HIGH |
| MULTI_FACE | faces >= (limit + 1) | 1 | CRITICAL |
| GAZE_AWAY | seconds > limit | 8.0 | MEDIUM |
| EYE_CLOSURE | seconds > limit | 5.0 | MEDIUM |
| POSTURE_ALERT | movement > limit | 5.0 | MEDIUM |
| DISTANCE_ANOMALY | ratio < min OR > max | 0.05-0.45 | MEDIUM |
| NETWORK_CHANGE | count >= limit | 2 | HIGH |
| DEVICE_CHANGE | count >= limit | 1 | HIGH |
| USB_DEVICE_CHANGE | count >= limit | 1 | HIGH |
| VPN_SUSPECT | indicator >= 0.75 | 0.75 | HIGH |
| CAMERA_BLOCKED | always | N/A | HIGH |
| CAMERA_HEARTBEAT | never | N/A | - |

---

## Violation Count Management

### Location: `exam_model.py`, Lines 739-745

**Counter Increment**: Every triggered evaluation increments `exam.violation_count`

**Auto-Submit Condition**:
```
IF violation_count >= overall_violation_limit (default: 3)
  THEN exam.status = "flagged"
       auto-submit exam to backend
```

**Result**: Exam exits after 3 violations

---

## Behavior Analysis Scoring

### Components (exam_model.py → behavior_engine.py)

| Component | Weight | Triggers | Input Event |
|-----------|--------|----------|------------|
| Timing Consistency | 25% | Fast answers, timing variation | QUESTION timing |
| Input Patterns | 25% | Typing spikes, unusual rhythms | KEYSTROKE_ANOMALY, MOUSE_ANOMALY |
| Focus Maintenance | 30% | Tab switches, gaze away | TAB_SWITCH, GAZE_AWAY, FULLSCREEN_EXIT |
| Interaction Rhythm | 20% | Action timing patterns | All interaction events |

### Status Classification
- **0-39**: `suspicious` ⚠️
- **40-59**: `concerning` ⚡
- **60-79**: `normal` ✓
- **80-100**: `excellent` ⭐

---

## Telemetry Throttle Intervals

```javascript
TELEMETRY_INTERVALS = {
  CAMERA_HEARTBEAT: 10000,      // Don't send heartbeat same type > 2x per 20s
  MULTI_FACE: 2000,              // Max 1 MULTI_FACE per 2s
  DISTANCE_ANOMALY: 3000,        // Max 1 per 3s
  POSTURE_ALERT: 2000,           // Max 1 per 2s
  GAZE_AWAY: 4000,               // Max 1 per 4s
  EYE_CLOSURE: 4000,             // Max 1 per 4s
}
```

**Purpose**: Prevent duplicate telemetry reports within time window

---

## Admin Configuration Endpoints

### Get Current Rules
```
GET /admin/rules
Response:
{
  "rules": {
    "tab_switch_limit": 3,
    "audio_threshold": 7,
    "multiple_faces_threshold": 1,
    "typing_speed_wpm": 150,
    "movement_threshold": 5,
    ...
  }
}
```

### Update Rules
```
PUT /admin/rules
Request:
{
  "rules": {
    "tab_switch_limit": 5,
    "audio_threshold": 8
  }
}
```

---

## Key Algorithms by Complexity

### Simple Threshold Rules (Most Rules)
```
IF event_metric > rule_threshold THEN triggered = true
Example: IF audio_level > 7 THEN violation
```

### Compound Detection (Voice Analysis)
```
IF (voiceFreq > 15 AND voiceToNoiseRatio > 1.5) 
   AND (zcr > 0.05 AND zcr < 0.4) 
   AND (totalEnergy > 30)
   AND (confidence > 0.6)
THEN voice_detected = true
```

### Range-Based Detection (Distance)
```
IF face_ratio < 0.05 OR face_ratio > 0.45 THEN triggered = true
```

### Counter-Based Detection (Network Changes)
```
IF network_change_count >= 2 THEN triggered = true
```

### Pattern Analysis (Behavior)
```
IF recent_answer_time < (avg_time * 0.3) AND recent_time < 10s
THEN suspicious_fast_answer = true
```

### Composite Score (VPN Detection)
```
indicator = max(
  connection_type_check,
  relay_candidate_check (0.8),
  private_ip_check (0.75)
)
IF indicator >= 0.75 THEN vpn_suspect = true
```

---

## Evidence Preservation

### Snapshot Storage (Face Images)
Snapshots stored for:
- `MULTI_FACE` (when violation triggered)
- `GAZE_AWAY` (when violation triggered)
- `DISTANCE_ANOMALY` (when violation triggered)
- `POSTURE_ALERT` (when violation triggered)

**Storage Path**: `evidence_path` in violations table

**Retention**: Linked to incident record via `evidence_path`

### Telemetry Storage
All events logged to `telemetry_events` table:
```sql
INSERT INTO telemetry_events (exam_id, candidate_id, event_type, 
  metrics, evaluation, captured_at)
```

---

## Frontend to Backend Flow Example

### MULTI_FACE Detection Flow

1. **Frontend** (ProctorCamera.jsx:222):
   ```javascript
   if (faces.length > 1) {
     onEvent?.("MULTI_FACE", { faces: 2, snapshot: "data:image/jpeg;base64,..." })
   }
   ```

2. **Frontend** (Exam.jsx:418):
   ```javascript
   const result = await reportTelemetry("MULTI_FACE", { faces: 2, snapshot: "..." })
   ```

3. **Backend** (exam_routes.py:134):
   ```python
   result = exam_state.ingest_telemetry(
     exam_id=exam_id,
     event_type="MULTI_FACE",
     metrics={"faces": 2, "snapshot": "..."}
   )
   ```

4. **Backend** (rule_engine.py:82):
   ```python
   faces = 2
   limit = 1
   triggered = (faces >= limit + 1)  # 2 >= 2 → TRUE
   severity = "critical"
   ```

5. **Backend** (exam_model.py:719):
   ```python
   if evaluation["triggered"]:
     violation_id = create_violation(event_type, severity, description)
     increment violation_count
     IF violation_count >= 3: flag exam
   ```

6. **Frontend** (Exam.jsx:334):
   ```javascript
   if (data.submitted) {
     await submitExam(examId, answers, violations, { auto: true })
   }
   ```

---

## Common Misconfigurations & Issues

| Issue | Symptom | Fix |
|-------|---------|-----|
| Threshold too low | Too many false positives | Increase rule threshold (e.g., wpm: 150 → 200) |
| Threshold too high | Real cheating missed | Decrease threshold |
| Heartbeat failures | Camera gaps in recording | Check HEARTBEAT_INTERVAL (10s) |
| Audio false alerts | Noisy environments trigger alerts | Increase audio_threshold (7 → 9) |
| VPN false positives | Legitimate users flagged | Increase vpn indicator threshold (0.75 → 0.85) |
| Offline mode issues | Network changes flagged incorrectly | Use privacy_mode exam setting |

---

## Database Schema for Rules

### violations table
```sql
CREATE TABLE violations (
  id INT PRIMARY KEY,
  exam_id INT,
  violation_type VARCHAR(100),      -- Event name
  severity VARCHAR(50),             -- critical|high|medium|low
  description TEXT,                 -- Rule evaluation message
  evidence_path VARCHAR(255),       -- Snapshot path or telemetry:ID
  status VARCHAR(50)                -- pending|reviewed|resolved
);
```

### telemetry_events table
```sql
CREATE TABLE telemetry_events (
  id INT PRIMARY KEY,
  exam_id INT,
  candidate_id INT,
  event_type VARCHAR(100),          -- Event name
  metrics JSON,                     -- Raw event metrics
  evaluation JSON,                  -- {triggered, severity, description, score, action}
  captured_at TIMESTAMP
);
```

---

## Performance Notes

### Frontend Detection Loop (ProctorCamera)
- **Face detection**: 5 FPS (200ms throttle)
- **Frame capture**: 10 FPS for recording (100ms interval via heartbeat)
- **CPU impact**: ~15-25% on modern CPUs

### Backend Evaluation
- **Per-event latency**: ~50-100ms (rule evaluation + DB insert)
- **Concurrent handling**: async with Flask threading

### Network Usage
- **Heartbeat**: ~1KB per beat (100ms interval = 10 beats/sec = 10KB/s when streaming)
- **Frame upload**: ~80KB per frame (10 FPS = 800KB/s max)
- **Audio chunks**: ~20KB per 1-second chunk

---

## Recommended Admin Configurations

### Strict Mode (Cheating Prevention)
```json
{
  "tab_switch_limit": 2,
  "audio_threshold": 6,
  "multiple_faces_threshold": 1,
  "typing_speed_wpm": 120,
  "movement_threshold": 4,
  "gaze_away_seconds": 6,
  "eye_closure_seconds": 3,
  "overall_violation_limit": 2
}
```

### Normal Mode (Balanced)
```json
{
  "tab_switch_limit": 3,
  "audio_threshold": 7,
  "multiple_faces_threshold": 1,
  "typing_speed_wpm": 150,
  "movement_threshold": 5,
  "gaze_away_seconds": 8,
  "eye_closure_seconds": 5,
  "overall_violation_limit": 3
}
```

### Lenient Mode (Accessibility)
```json
{
  "tab_switch_limit": 5,
  "audio_threshold": 9,
  "multiple_faces_threshold": 1,
  "typing_speed_wpm": 200,
  "movement_threshold": 8,
  "gaze_away_seconds": 15,
  "eye_closure_seconds": 10,
  "overall_violation_limit": 5
}
```

