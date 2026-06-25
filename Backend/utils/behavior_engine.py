"""
Behavioral Verification Engine for SECD System
Analyzes user behavior patterns during exams using rule-based algorithms
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional
import statistics

class BehaviorAnalyzer:
    """
    Analyzes candidate behavior patterns during exams
    Uses simple statistical methods for compliance verification
    """
    
    def __init__(self):
        self.behavior_profiles: Dict[int, Dict] = {}
        
    def initialize_profile(self, candidate_id: int, exam_id: int):
        """Initialize behavior profile for a candidate"""
        self.behavior_profiles[candidate_id] = {
            "exam_id": exam_id,
            "start_time": datetime.now(),
            "question_timings": [],
            "input_patterns": [],
            "focus_events": [],
            "interaction_rhythm": [],
            "anomaly_score": 0.0,
            "behavior_flags": []
        }
    
    def record_question_timing(self, candidate_id: int, question_id: int, time_spent: float):
        """Record time spent on each question"""
        if candidate_id not in self.behavior_profiles:
            return
        
        profile = self.behavior_profiles[candidate_id]
        profile["question_timings"].append({
            "question_id": question_id,
            "time_spent": time_spent,
            "timestamp": datetime.now()
        })
        
        # Analyze timing patterns
        self._analyze_timing_consistency(candidate_id)
    
    def record_input_pattern(self, candidate_id: int, input_type: str, value: float):
        """
        Record input patterns (typing speed, pause duration, etc.)
        
        Args:
            candidate_id: Candidate ID
            input_type: "typing_speed", "pause_duration", "correction_rate"
            value: Measured value
        """
        if candidate_id not in self.behavior_profiles:
            return
        
        profile = self.behavior_profiles[candidate_id]
        profile["input_patterns"].append({
            "type": input_type,
            "value": value,
            "timestamp": datetime.now()
        })
        
        # Analyze input consistency
        self._analyze_input_consistency(candidate_id, input_type)
    
    def record_focus_event(self, candidate_id: int, event_type: str, duration: float = 0):
        """
        Record focus/attention events
        
        Args:
            event_type: "focus_loss", "tab_switch", "window_blur", "gaze_away"
            duration: Duration in seconds
        """
        if candidate_id not in self.behavior_profiles:
            return
        
        profile = self.behavior_profiles[candidate_id]
        profile["focus_events"].append({
            "type": event_type,
            "duration": duration,
            "timestamp": datetime.now()
        })
        
        # Analyze focus patterns
        self._analyze_focus_patterns(candidate_id)
    
    def record_interaction(self, candidate_id: int, action: str):
        """Record user interaction events"""
        if candidate_id not in self.behavior_profiles:
            return
        
        profile = self.behavior_profiles[candidate_id]
        profile["interaction_rhythm"].append({
            "action": action,
            "timestamp": datetime.now()
        })
    
    def calculate_behavior_score(self, candidate_id: int) -> Dict:
        """
        Calculate overall behavior compliance score
        
        Returns:
            Dict with score (0-100), flags, and recommendations
        """
        if candidate_id not in self.behavior_profiles:
            return {"score": 0, "flags": [], "status": "unknown"}
        
        profile = self.behavior_profiles[candidate_id]
        
        # Component scores (each 0-100)
        timing_score = self._get_timing_score(candidate_id)
        input_score = self._get_input_score(candidate_id)
        focus_score = self._get_focus_score(candidate_id)
        rhythm_score = self._get_rhythm_score(candidate_id)
        
        # Weighted average
        overall_score = (
            timing_score * 0.25 +
            input_score * 0.25 +
            focus_score * 0.30 +
            rhythm_score * 0.20
        )
        
        # Determine status
        status = "normal"
        if overall_score < 40:
            status = "suspicious"
        elif overall_score < 60:
            status = "concerning"
        elif overall_score >= 80:
            status = "excellent"
        
        return {
            "overall_score": round(overall_score, 2),
            "component_scores": {
                "timing_consistency": timing_score,
                "input_patterns": input_score,
                "focus_maintenance": focus_score,
                "interaction_rhythm": rhythm_score
            },
            "flags": profile["behavior_flags"],
            "status": status,
            "anomaly_count": len(profile["behavior_flags"]),
            "exam_duration": (datetime.now() - profile["start_time"]).total_seconds()
        }
    
    def _analyze_timing_consistency(self, candidate_id: int):
        """Check if question answering times are consistent"""
        profile = self.behavior_profiles[candidate_id]
        timings = [t["time_spent"] for t in profile["question_timings"]]
        
        if len(timings) < 3:
            return
        
        # Check for suspiciously fast answers
        avg_time = statistics.mean(timings)
        recent_time = timings[-1]
        
        if recent_time < avg_time * 0.3 and recent_time < 10:
            profile["behavior_flags"].append({
                "type": "suspiciously_fast_answer",
                "severity": "medium",
                "details": f"Answered in {recent_time:.1f}s (avg: {avg_time:.1f}s)",
                "timestamp": datetime.now()
            })
        
        # Check for extreme variations
        if len(timings) >= 5:
            stdev = statistics.stdev(timings)
            if stdev > avg_time * 0.8:
                profile["behavior_flags"].append({
                    "type": "inconsistent_timing_pattern",
                    "severity": "low",
                    "details": f"High timing variation (stdev: {stdev:.1f}s)",
                    "timestamp": datetime.now()
                })
    
    def _analyze_input_consistency(self, candidate_id: int, input_type: str):
        """Analyze consistency of input patterns"""
        profile = self.behavior_profiles[candidate_id]
        inputs = [i["value"] for i in profile["input_patterns"] if i["type"] == input_type]
        
        if len(inputs) < 5:
            return
        
        avg_value = statistics.mean(inputs)
        recent_value = inputs[-1]
        
        # Check for sudden spikes in typing speed
        if input_type == "typing_speed" and recent_value > avg_value * 2 and recent_value > 150:
            profile["behavior_flags"].append({
                "type": "typing_speed_spike",
                "severity": "medium",
                "details": f"Typing at {recent_value:.0f} WPM (avg: {avg_value:.0f} WPM)",
                "timestamp": datetime.now()
            })
    
    def _analyze_focus_patterns(self, candidate_id: int):
        """Analyze focus loss patterns"""
        profile = self.behavior_profiles[candidate_id]
        focus_events = profile["focus_events"]
        
        if len(focus_events) < 3:
            return
        
        # Check for frequent focus loss
        recent_events = [e for e in focus_events if 
                        (datetime.now() - e["timestamp"]).total_seconds() < 300]  # Last 5 minutes
        
        if len(recent_events) > 5:
            profile["behavior_flags"].append({
                "type": "frequent_focus_loss",
                "severity": "high",
                "details": f"{len(recent_events)} focus loss events in 5 minutes",
                "timestamp": datetime.now()
            })
        
        # Check for prolonged focus loss
        long_events = [e for e in focus_events if e["duration"] > 30]
        if len(long_events) > 0:
            profile["behavior_flags"].append({
                "type": "prolonged_focus_loss",
                "severity": "high",
                "details": f"Focus lost for {long_events[-1]['duration']:.0f}s",
                "timestamp": datetime.now()
            })
    
    def _get_timing_score(self, candidate_id: int) -> float:
        """Calculate timing consistency score (0-100)"""
        profile = self.behavior_profiles[candidate_id]
        timings = [t["time_spent"] for t in profile["question_timings"]]
        
        if len(timings) < 3:
            return 100.0
        
        # Lower score for high variance
        avg_time = statistics.mean(timings)
        if avg_time == 0:
            return 50.0
        
        stdev = statistics.stdev(timings) if len(timings) > 1 else 0
        coefficient_of_variation = stdev / avg_time
        
        # Score decreases with higher CV
        score = max(0, 100 - (coefficient_of_variation * 100))
        return score
    
    def _get_input_score(self, candidate_id: int) -> float:
        """Calculate input pattern score (0-100)"""
        profile = self.behavior_profiles[candidate_id]
        
        # Count input-related flags
        input_flags = [f for f in profile["behavior_flags"] 
                      if f["type"] in ["typing_speed_spike", "inconsistent_timing_pattern"]]
        
        # Deduct 20 points per flag
        score = max(0, 100 - (len(input_flags) * 20))
        return score
    
    def _get_focus_score(self, candidate_id: int) -> float:
        """Calculate focus maintenance score (0-100)"""
        profile = self.behavior_profiles[candidate_id]
        focus_events = profile["focus_events"]
        
        if len(focus_events) == 0:
            return 100.0
        
        # Calculate focus loss frequency
        exam_duration = (datetime.now() - profile["start_time"]).total_seconds()
        if exam_duration < 60:
            return 100.0
        
        focus_loss_rate = len(focus_events) / (exam_duration / 60)  # Per minute
        
        # Score decreases with more focus loss
        score = max(0, 100 - (focus_loss_rate * 30))
        return score
    
    def _get_rhythm_score(self, candidate_id: int) -> float:
        """Calculate interaction rhythm score (0-100)"""
        profile = self.behavior_profiles[candidate_id]
        interactions = profile["interaction_rhythm"]
        
        if len(interactions) < 5:
            return 100.0
        
        # Calculate time gaps between interactions
        gaps = []
        for i in range(1, len(interactions)):
            gap = (interactions[i]["timestamp"] - interactions[i-1]["timestamp"]).total_seconds()
            gaps.append(gap)
        
        # Natural rhythm has moderate gaps
        avg_gap = statistics.mean(gaps)
        
        # Score is highest for gaps between 2-15 seconds
        if 2 <= avg_gap <= 15:
            score = 100.0
        elif avg_gap < 1:
            score = 60.0  # Too fast (automated?)
        elif avg_gap > 30:
            score = 70.0  # Too slow (distracted?)
        else:
            score = 85.0
        
        return score
    
    def get_profile_summary(self, candidate_id: int) -> Optional[Dict]:
        """Get complete behavior profile summary"""
        if candidate_id not in self.behavior_profiles:
            return None
        
        profile = self.behavior_profiles[candidate_id]
        score_data = self.calculate_behavior_score(candidate_id)
        
        return {
            "candidate_id": candidate_id,
            "exam_id": profile["exam_id"],
            "start_time": profile["start_time"].isoformat(),
            "duration_seconds": (datetime.now() - profile["start_time"]).total_seconds(),
            "questions_answered": len(profile["question_timings"]),
            "focus_loss_count": len(profile["focus_events"]),
            "behavior_score": score_data,
            "recent_flags": profile["behavior_flags"][-5:]  # Last 5 flags
        }


# Global behavior analyzer instance
_behavior_analyzer: Optional[BehaviorAnalyzer] = None

def get_behavior_analyzer() -> BehaviorAnalyzer:
    """Get or create global behavior analyzer instance"""
    global _behavior_analyzer
    if _behavior_analyzer is None:
        _behavior_analyzer = BehaviorAnalyzer()
    return _behavior_analyzer
