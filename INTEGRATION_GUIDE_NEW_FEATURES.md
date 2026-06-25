# Integration Guide for New Features

## Quick Integration Instructions for March 11, 2026 Updates

---

## 1. Load Balancer Integration

### Backend Integration (`Backend/app.py`)

Add to your Flask app initialization:

```python
from utils.load_balancer import configure_load_balancer, get_load_balancer

# Configure on app startup (after create_app)
if app.config.get('LOAD_BALANCER_ENABLED'):
    servers = []
    server_config = app.config.get('LOAD_BALANCER_SERVERS', 'primary:localhost:5000:100')
    
    for server_str in server_config.split(';'):
        parts = server_str.split(':')
        if len(parts) == 4:
            servers.append({
                'id': parts[0],
                'host': parts[1],
                'port': int(parts[2]),
                'capacity': int(parts[3])
            })
    
    configure_load_balancer(
        strategy=app.config.get('LOAD_BALANCER_STRATEGY', 'round_robin'),
        servers=servers
    )
    print(f"✓ Load balancer configured with {len(servers)} servers")
```

### Add Load Balancer API Endpoint (`Backend/routes/admin_routes.py`)

```python
@admin_routes.route('/load-balancer/stats', methods=['GET'])
@admin_token_required
def get_load_balancer_stats():
    """Get load balancer statistics"""
    from utils.load_balancer import get_load_balancer
    
    if not current_app.config.get('LOAD_BALANCER_ENABLED'):
        return jsonify({"error": "Load balancer not enabled"}), 400
    
    lb = get_load_balancer()
    stats = lb.get_stats()
    health = lb.health_check()
    
    return jsonify({
        "stats": stats,
        "health_status": health
    })
```

### Frontend Display (Admin Dashboard)

Add to `Frontend/src/components/AdminDashboard.jsx`:

```jsx
const [loadBalancerStats, setLoadBalancerStats] = useState(null);

// Fetch load balancer stats
const fetchLoadBalancerStats = async () => {
  try {
    const response = await fetch('/api/admin/load-balancer/stats', {
      headers: { 'Authorization': `Bearer ${token}` }
    });
    const data = await response.json();
    setLoadBalancerStats(data.stats);
  } catch (error) {
    console.error('Failed to fetch load balancer stats:', error);
  }
};

// In System Health tab, add:
{loadBalancerStats && (
  <div className="load-balancer-panel">
    <h4>Load Balancer Status</h4>
    <p>Strategy: {loadBalancerStats.strategy}</p>
    <p>Active Servers: {loadBalancerStats.active_servers} / {loadBalancerStats.total_servers}</p>
    <p>Utilization: {loadBalancerStats.utilization_percent}%</p>
  </div>
)}
```

---

## 2. Enhanced Audio Monitor Integration

### Replace Existing Audio Component

In `Frontend/src/components/Exam.jsx`, replace:

```jsx
// OLD:
import AudioCheck from './AudioCheck';

// NEW:
import AudioMonitor from './AudioMonitor';
```

### Update Component Usage

Replace the audio check component:

```jsx
{/* OLD: */}
<AudioCheck onAlert={handleAlert} examId={examId} />

{/* NEW: */}
<AudioMonitor onAlert={handleAlert} examId={examId} />
```

The new `AudioMonitor` component provides:
- Voice detection with confidence scoring
- Frequency band analysis (low/voice/high)
- Zero-crossing rate calculation
- Separate alerts for voice vs background noise

### Backend Alert Handling (Already Compatible)

The existing backend in `Backend/routes/exam_routes.py` already handles the alerts:

```python
@exam_routes.route('/telemetry', methods=['POST'])
def record_telemetry():
    data = request.json
    event_type = data.get('event_type')  # 'AUDIO_ALERT'
    
    # New fields available:
    # - voice_detected: boolean
    # - voice_confidence: float (0-1)
    # - type: 'voice_detected' or 'background_noise'
    
    # Your existing evaluation logic works automatically
    evaluation = evaluate_rules(event_type, data.get('metrics', {}))
    # ...
```

---

## 3. Behavioral Verification Engine Integration

### Backend Integration

Add behavioral tracking to exam routes (`Backend/routes/exam_routes.py`):

```python
from utils.behavior_engine import get_behavior_analyzer

@exam_routes.route('/start', methods=['POST'])
def start_exam():
    data = request.json
    candidate_id = data.get('candidate_id')
    exam_id = data.get('exam_id')
    
    # Initialize behavior profile
    analyzer = get_behavior_analyzer()
    analyzer.initialize_profile(candidate_id, exam_id)
    
    # ... rest of your code
```

### Track Question Timings

```python
@exam_routes.route('/submit-answer', methods=['POST'])
def submit_answer():
    data = request.json
    candidate_id = data.get('candidate_id')
    question_id = data.get('question_id')
    time_spent = data.get('time_spent')  # seconds
    
    # Record timing
    analyzer = get_behavior_analyzer()
    analyzer.record_question_timing(candidate_id, question_id, time_spent)
    
    # ... rest of your code
```

### Track Input Patterns

```python
@exam_routes.route('/telemetry', methods=['POST'])
def record_telemetry():
    data = request.json
    event_type = data.get('event_type')
    candidate_id = data.get('candidate_id')
    
    analyzer = get_behavior_analyzer()
    
    if event_type == 'KEYSTROKE_ANOMALY':
        wpm = data.get('metrics', {}).get('wpm', 0)
        analyzer.record_input_pattern(candidate_id, 'typing_speed', wpm)
    
    elif event_type in ['TAB_SWITCH', 'FULLSCREEN_EXIT', 'GAZE_AWAY']:
        duration = data.get('metrics', {}).get('duration_seconds', 0)
        analyzer.record_focus_event(candidate_id, event_type.lower(), duration)
    
    # ... rest of your code
```

### Get Behavior Score

```python
@exam_routes.route('/behavior-score/<int:candidate_id>', methods=['GET'])
def get_behavior_score(candidate_id):
    analyzer = get_behavior_analyzer()
    score_data = analyzer.calculate_behavior_score(candidate_id)
    
    return jsonify(score_data)
```

### Frontend Display

Add to exam submission page or admin dashboard:

```jsx
const [behaviorScore, setBehaviorScore] = useState(null);

const fetchBehaviorScore = async (candidateId) => {
  const response = await fetch(`/api/exam/behavior-score/${candidateId}`);
  const data = await response.json();
  setBehaviorScore(data);
};

// Display:
{behaviorScore && (
  <div className="behavior-score">
    <h4>Behavior Score: {behaviorScore.overall_score}/100</h4>
    <p>Status: {behaviorScore.status}</p>
    <div>
      <p>Timing: {behaviorScore.component_scores.timing_consistency}/100</p>
      <p>Input: {behaviorScore.component_scores.input_patterns}/100</p>
      <p>Focus: {behaviorScore.component_scores.focus_maintenance}/100</p>
      <p>Rhythm: {behaviorScore.component_scores.interaction_rhythm}/100</p>
    </div>
    {behaviorScore.flags.length > 0 && (
      <div className="behavior-flags">
        <h5>Behavioral Flags:</h5>
        {behaviorScore.flags.map((flag, idx) => (
          <div key={idx} className={`flag-${flag.severity}`}>
            {flag.type}: {flag.details}
          </div>
        ))}
      </div>
    )}
  </div>
)}
```

---

## 4. Production Environment Setup

### Step 1: Copy Environment File

```bash
# Windows
copy Backend\.env.production Backend\.env

# Linux
cp Backend/.env.production Backend/.env
```

### Step 2: Update Critical Values

Edit `Backend/.env`:

```bash
# Generate secure keys (Python):
python -c "import secrets; print(secrets.token_urlsafe(32))"

# Update these lines:
JWT_SECRET=<generated_key_1>
SECRET_KEY=<generated_key_2>
FILE_ENCRYPTION_KEY=<generated_key_3>
DESKTOP_AGENT_SECRET=<generated_key_4>

# Update database credentials:
MYSQL_USER=your_mysql_user
MYSQL_PASSWORD=your_secure_password
MYSQL_DB=secd_production

# Enable new features:
LOAD_BALANCER_ENABLED=True
ENABLE_BEHAVIOR_TRACKING=True
```

### Step 3: Update Frontend Environment

Edit `Frontend/.env.production`:

```bash
VITE_API_URL=https://yourdomain.com/api
VITE_SOCKET_URL=https://yourdomain.com
```

---

## 5. Deployment

### Windows Deployment

```powershell
cd deployment
.\deploy_windows.ps1 -Action install -DomainName "yourdomain.com"
```

### Linux Deployment

```bash
cd deployment
chmod +x deploy_production.sh
sudo ./deploy_production.sh
```

---

## 6. Testing New Features

### Test Load Balancer

```python
# Test script: test_load_balancer.py
from Backend.utils.load_balancer import configure_load_balancer, get_load_balancer

configure_load_balancer(
    strategy="round_robin",
    servers=[
        {"id": "s1", "host": "localhost", "port": 5000, "capacity": 10},
        {"id": "s2", "host": "localhost", "port": 5001, "capacity": 10}
    ]
)

lb = get_load_balancer()
for i in range(10):
    server = lb.get_next_server()
    print(f"Request {i}: Assigned to {server['id']}")
    lb.acquire_connection(server['id'])

print(lb.get_stats())
```

### Test Audio Monitor

1. Navigate to exam page
2. Speak into microphone → Should show "Voice Detected"
3. Play background music → Should show different behavior
4. Check console for alert events

### Test Behavior Engine

```python
# Test script: test_behavior.py
from Backend.utils.behavior_engine import get_behavior_analyzer

analyzer = get_behavior_analyzer()
analyzer.initialize_profile(candidate_id=1, exam_id=101)

# Simulate normal behavior
for i in range(10):
    analyzer.record_question_timing(1, i, 30 + i * 2)
    analyzer.record_input_pattern(1, "typing_speed", 60 + i * 5)

score = analyzer.calculate_behavior_score(1)
print(f"Score: {score['overall_score']}, Status: {score['status']}")
```

---

## 7. Configuration Reference

### Load Balancer (.env)

```bash
LOAD_BALANCER_ENABLED=True
LOAD_BALANCER_STRATEGY=round_robin  # or least_connections
LOAD_BALANCER_SERVERS=s1:192.168.1.10:5000:100;s2:192.168.1.11:5000:100
```

### Behavior Engine (.env)

```bash
ENABLE_BEHAVIOR_TRACKING=True
BEHAVIOR_ANALYSIS_INTERVAL=30  # seconds
BEHAVIOR_ALERT_THRESHOLD=40    # score below this triggers alert
```

### Audio Monitoring

No configuration needed - works automatically with new component.

---

## 8. Monitoring and Troubleshooting

### Check Load Balancer Status

```bash
# Via API
curl -H "Authorization: Bearer <admin_token>" \
  http://localhost:5000/api/admin/load-balancer/stats
```

### Check Behavior Scores

```bash
# Via API
curl http://localhost:5000/api/exam/behavior-score/1
```

### View Logs

```bash
# Windows
Get-Content Backend\logs\secd_production.log -Tail 50

# Linux
tail -f Backend/logs/secd_production.log
```

---

## Success Indicators

✅ Load balancer distributes requests across servers  
✅ Audio monitor distinguishes voice from noise  
✅ Behavior engine calculates scores  
✅ Production deployment completes without errors  
✅ All new API endpoints respond correctly  

---

**Last Updated:** March 11, 2026  
**Integration Status:** Ready for production
