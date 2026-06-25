"""
WebSocket Live Streaming Test Script
Run this to verify WebSocket connectivity and live streaming functionality
"""

import sys
import time
import jwt
from datetime import datetime, timedelta, timezone
from socketio import Client

# Configuration
BACKEND_URL = "http://localhost:5000"
JWT_SECRET = "your-secret-key-here"  # Update this from your .env file

def create_test_token(role="admin", user_id=1, email="admin@test.com"):
    """Create a test JWT token"""
    payload = {
        "user_id": user_id,
        "email": email,
        "role": role,
        "mfa_verified": True if role == "candidate" else False,
        "exp": datetime.now(timezone.utc) + timedelta(hours=1)
    }
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")

def test_admin_connection():
    """Test admin WebSocket connection"""
    print("\n" + "="*60)
    print("Testing Admin WebSocket Connection")
    print("="*60)
    
    client = Client()
    token = create_test_token(role="admin", user_id=999, email="test-admin@secd.com")
    
    events_received = []
    
    @client.on("connect")
    def on_connect():
        print("✅ Connected to backend")
    
    @client.on("socket_ready")
    def on_socket_ready(data):
        print(f"✅ Socket ready: {data}")
        events_received.append("socket_ready")
        # Subscribe to streams
        client.emit("admin_subscribe", {})
        print("📡 Sent admin_subscribe event")
    
    @client.on("proctor_snapshot")
    def on_proctor_snapshot(data):
        streams_count = len(data.get("streams", []))
        print(f"📸 Received snapshot: {streams_count} active streams")
        events_received.append("proctor_snapshot")
        for stream in data.get("streams", [])[:3]:  # Show first 3
            print(f"   - Stream: {stream.get('stream_key')} | Candidate: {stream.get('candidate_email')}")
    
    @client.on("proctor_frame")
    def on_proctor_frame(data):
        print(f"📹 Received live frame: Exam {data.get('exam_id')} | Candidate: {data.get('candidate_email')} | Faces: {data.get('metrics', {}).get('faces', '?')}")
        events_received.append("proctor_frame")
    
    @client.on("stream_error")
    def on_stream_error(data):
        print(f"❌ Stream error: {data.get('error')}")
        events_received.append("stream_error")
    
    @client.on("disconnect")
    def on_disconnect():
        print("⚠️ Disconnected from backend")
    
    try:
        # Connect with authentication
        print(f"🔌 Connecting to {BACKEND_URL}...")
        client.connect(BACKEND_URL, auth={"token": token})
        
        # Wait for events
        print("\n⏳ Waiting 15 seconds for events...")
        print("   (Start an exam with a candidate to see live frames)")
        time.sleep(15)
        
        # Request snapshot
        print("\n📡 Requesting snapshot...")
        client.emit("admin_request_snapshot", {})
        time.sleep(2)
        
        # Summary
        print("\n" + "="*60)
        print("Test Summary:")
        print(f"   Events received: {len(events_received)}")
        for event in set(events_received):
            count = events_received.count(event)
            print(f"   - {event}: {count}")
        
        if "socket_ready" in events_received:
            print("\n✅ Admin WebSocket connection SUCCESS")
        else:
            print("\n❌ Admin WebSocket connection FAILED")
        
        if "proctor_frame" in events_received:
            print("✅ Live streaming working - frames received!")
        else:
            print("⚠️ No live frames received (no active exams?)")
        
    except Exception as e:
        print(f"\n❌ Connection failed: {str(e)}")
        print("\nTroubleshooting:")
        print("   1. Make sure backend is running: python app.py")
        print("   2. Check backend URL is correct")
        print("   3. Update JWT_SECRET in this script to match your .env")
        
    finally:
        client.disconnect()
        print("\n" + "="*60)

def test_candidate_connection():
    """Test candidate WebSocket connection (simulation)"""
    print("\n" + "="*60)
    print("Testing Candidate WebSocket Connection")
    print("="*60)
    
    client = Client()
    token = create_test_token(role="candidate", user_id=998, email="test-candidate@secd.com")
    
    @client.on("connect")
    def on_connect():
        print("✅ Connected to backend")
    
    @client.on("socket_ready")
    def on_socket_ready(data):
        print(f"✅ Socket ready: {data}")
        # Join exam
        client.emit("candidate_join_exam", {"exam_id": 1})
        print("📡 Sent candidate_join_exam event")
    
    @client.on("candidate_joined_exam")
    def on_candidate_joined_exam(data):
        print(f"✅ Successfully joined exam: {data}")
    
    @client.on("stream_error")
    def on_stream_error(data):
        print(f"❌ Stream error: {data.get('error')}")
    
    @client.on("disconnect")
    def on_disconnect():
        print("⚠️ Disconnected from backend")
    
    try:
        print(f"🔌 Connecting to {BACKEND_URL}...")
        client.connect(BACKEND_URL, auth={"token": token})
        
        print("⏳ Waiting 5 seconds...")
        time.sleep(5)
        
        print("\n✅ Candidate WebSocket test complete")
        print("   (Cannot test frame sending without actual camera)")
        
    except Exception as e:
        print(f"\n❌ Connection failed: {str(e)}")
    finally:
        client.disconnect()
        print("="*60)

if __name__ == "__main__":
    print("\n" + "="*60)
    print("SECD Live Streaming Test")
    print("="*60)
    print("\nThis script tests WebSocket connectivity for live streaming")
    print("Make sure the backend is running before starting this test")
    print("\nPress Ctrl+C to stop at any time")
    
    input("\nPress Enter to start tests...")
    
    try:
        # Test admin connection
        test_admin_connection()
        
        time.sleep(2)
        
        # Test candidate connection  
        test_candidate_connection()
        
        print("\n" + "="*60)
        print("All tests complete!")
        print("="*60)
        print("\nNext steps:")
        print("   1. If admin connection works, open admin dashboard")
        print("   2. Start an exam with a real candidate")
        print("   3. Check browser consoles for live streaming logs")
        print("   4. Refer to LIVE_STREAMING_GUIDE.md for troubleshooting")
        print("\n")
        
    except KeyboardInterrupt:
        print("\n\n⚠️ Tests interrupted by user")
        sys.exit(0)
