#!/usr/bin/env python3
"""
Test script to simulate the video recording and metadata save flow
"""
import os
import sys
from app_improved import create_app

def test_recording_flow():
    app = create_app()
    with app.app_context():
        from database_improved import DatabaseConnection
        from utils.video_recorder import recording_manager
        from realtime.socket_hub import _save_recorded_video_metadata
        
        print("=" * 70)
        print("TESTING RECORDING AND DATABASE SAVE FLOW")
        print("=" * 70)
        
        # Test 1: Start recording
        print("\n[TEST 1] Starting recording...")
        stream_key = "2:1000"
        recorder = recording_manager.start_recording(stream_key, 2, 1000, "test@example.com")
        print(f"  ✓ Recording started: {stream_key}")
        print(f"  Recorder: {recorder}")
        
        # Test 2: Add some test frames
        print("\n[TEST 2] Adding test frames...")
        import cv2
        import numpy as np
        import base64
        
        for i in range(30):
            frame = np.ones((360, 640, 3), dtype=np.uint8) * 100
            success, encoded = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 65])
            if success:
                frame_base64 = base64.b64encode(encoded.tobytes()).decode('utf-8')
                recorder.add_frame(frame_base64)
        print(f"  ✓ Added 30 test frames")
        
        # Test 3: Stop recording
        print("\n[TEST 3] Stopping recording...")
        metadata = recording_manager.stop_recording(stream_key)
        print(f"  Metadata returned: {metadata is not None}")
        if metadata:
            print(f"    - filename: {metadata.get('filename')}")
            print(f"    - frame_count: {metadata.get('frame_count')}")
            print(f"    - duration: {metadata.get('duration_seconds')}")
            print(f"    - file_size: {metadata.get('file_size')}")
            print(f"    - file exists: {os.path.exists(metadata.get('file_path', ''))}")
        else:
            print("  ❌ NO METADATA RETURNED!")
        
        # Test 4: Save metadata to database
        if metadata:
            print("\n[TEST 4] Saving metadata to database...")
            try:
                _save_recorded_video_metadata(2, 1000, "test@example.com", metadata)
                print("  ✓ Metadata save initiated")
            except Exception as e:
                print(f"  ❌ Error during save: {e}")
        
        # Test 5: Query database
        print("\n[TEST 5] Querying database for saved videos...")
        try:
            result = DatabaseConnection.execute_query('SELECT id, video_filename, status FROM recorded_videos WHERE exam_id=2 ORDER BY created_at DESC LIMIT 5')
            if result:
                print(f"  ✓ Found {len(result)} videos for exam 2:")
                for video in result:
                    print(f"    - {video.get('video_filename')} (status: {video.get('status')})")
            else:
                print("  ℹ️ No videos found for exam 2")
        except Exception as e:
            print(f"  ❌ Database query error: {e}")
        
        print("\n" + "=" * 70)

if __name__ == "__main__":
    test_recording_flow()
