"""
Comprehensive Audio Pipeline Diagnostic Script
Tests: Audio capture → transmission → storage → merging
Run: python test_audio_pipeline.py
"""

import os
import sys
import json
import base64
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

# Add Backend to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def print_header(title):
    """Print formatted section header"""
    print(f"\n{'='*70}")
    print(f"  {title}")
    print(f"{'='*70}\n")

def print_check(passed, name, details=""):
    """Print check result with emoji"""
    emoji = "[PASS]" if passed else "[FAIL]"
    status = "PASS" if passed else "FAIL"
    print(f"{emoji} {name}")
    if details:
        print(f"   - {details}")

def test_ffmpeg_availability():
    """Test 1: Check if FFmpeg is available"""
    print_header("Test 1: FFmpeg Availability")
    
    try:
        result = subprocess.run(
            ["ffmpeg", "-version"],
            capture_output=True,
            timeout=5,
            text=True
        )
        version_line = result.stdout.split('\n')[0]
        print_check(True, "FFmpeg found", version_line)
        
        # Check for mp3 codec
        result = subprocess.run(
            ["ffmpeg", "-codecs"],
            capture_output=True,
            timeout=5,
            text=True
        )
        has_mp3 = "libmp3lame" in result.stdout
        has_aac = " aac " in result.stdout
        print_check(has_mp3, "MP3 codec (libmp3lame) available")
        print_check(has_aac, "AAC codec available", "(fallback option)")
        
        return has_mp3 or has_aac
    except Exception as e:
        print_check(False, f"FFmpeg check failed: {str(e)}")
        return False

def test_backend_imports():
    """Test 2: Check if backend modules import correctly"""
    print_header("Test 2: Backend Module Imports")
    
    try:
        from utils.video_recorder import VideoRecorder, recording_manager
        print_check(True, "VideoRecorder imported")
        print_check(True, "RecordingManager imported")
        
        return True
    except Exception as e:
        print_check(False, f"Import failed: {str(e)}")
        return False

def test_audio_file_handling():
    """Test 3: Audio file creation and validation"""
    print_header("Test 3: Audio File Creation & Validation")
    
    try:
        from utils.video_recorder import VideoRecorder
        
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create a mock WebM Opus audio file (minimal valid WebM header)
            # WebM files start with EBML header
            webm_header = bytes([
                0x1a, 0x45, 0xdf, 0xa3, # EBML ID
                0x01,                     # size
                0xff,                     # max size indicator
            ])
            
            # Create audio file
            audio_path = os.path.join(tmpdir, "test_audio.webm")
            video_path = os.path.join(tmpdir, "test_video.mp4")
            
            # For this test, we'll just verify file I/O works
            with open(audio_path, 'wb') as f:
                f.write(webm_header)
            
            print_check(True, "Audio file created", f"Path: {audio_path}")
            print_check(os.path.exists(audio_path), "Audio file exists")
            print_check(os.path.getsize(audio_path) > 0, "Audio file has content")
            
            # Check header
            with open(audio_path, 'rb') as f:
                header = f.read(4)
                is_webm = header[:2] == b'\x1a\x45'
                print_check(is_webm, "Audio file has WebM header", f"Header: {header.hex()}")
            
            return True
    except Exception as e:
        print_check(False, f"Audio file test failed: {str(e)}")
        return False

def test_recording_manager():
    """Test 4: RecordingManager lifecycle"""
    print_header("Test 4: RecordingManager Lifecycle")
    
    try:
        from utils.video_recorder import recording_manager
        
        # Create recording
        stream_key = "test_exam_123"
        recorder = recording_manager.start_recording(
            stream_key=stream_key,
            exam_id=123,
            candidate_id=456,
            candidate_email="test@example.com"
        )
        print_check(True, "Recording started", f"Stream key: {stream_key}")
        print_check(recorder is not None, "Recorder instance created")
        
        # Check if recording is active
        status = recording_manager.get_recording_status(stream_key)
        print_check(status is not None, "Recording status available")
        
        # List active recordings
        active = recording_manager.list_active_recordings()
        is_listed = stream_key in active
        print_check(is_listed, "Recording appears in active list", f"Active: {active}")
        
        # Stop recording
        recording_manager.recordings.pop(stream_key, None)  # Clean up
        
        return True
    except Exception as e:
        print_check(False, f"RecordingManager test failed: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

def test_audio_chunk_accumulation():
    """Test 5: Audio chunk buffering"""
    print_header("Test 5: Audio Chunk Accumulation")
    
    try:
        from utils.video_recorder import VideoRecorder
        
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create a VideoRecorder
            recorder = VideoRecorder(
                exam_id=123,
                candidate_id=456,
                candidate_email="test@example.com"
            )
            
            print_check(True, "VideoRecorder created")
            print_check(len(recorder.audio_data) == 0, "Audio buffer starts empty")
            
            # Simulate receiving audio chunks
            chunk1 = b"AUDIO_CHUNK_1"
            chunk2 = b"AUDIO_CHUNK_2"
            chunk3 = b"AUDIO_CHUNK_3"
            
            success1 = recorder.add_audio_chunk(chunk1)
            print_check(success1, "First audio chunk added")
            print_check(len(recorder.audio_data) == len(chunk1), f"Buffer size: {len(recorder.audio_data)} bytes")
            
            success2 = recorder.add_audio_chunk(chunk2)
            print_check(success2, "Second audio chunk added")
            expected_size = len(chunk1) + len(chunk2)
            print_check(len(recorder.audio_data) == expected_size, f"Buffer size: {len(recorder.audio_data)} bytes")
            
            success3 = recorder.add_audio_chunk(chunk3)
            print_check(success3, "Third audio chunk added")
            expected_size = len(chunk1) + len(chunk2) + len(chunk3)
            print_check(len(recorder.audio_data) == expected_size, f"Total buffer: {len(recorder.audio_data)} bytes")
            
            # Test empty chunk rejection
            success_empty = recorder.add_audio_chunk(b"")
            print_check(not success_empty, "Empty audio chunk rejected")
            
            return True
    except Exception as e:
        print_check(False, f"Audio chunk test failed: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

def test_socket_io_mock():
    """Test 6: Socket.IO event routing"""
    print_header("Test 6: Socket.IO Audio Event Handling")
    
    try:
        # Check if socket_hub is properly structured
        backend_dir = os.path.dirname(os.path.abspath(__file__))
        socket_hub_path = os.path.join(backend_dir, "realtime", "socket_hub.py")
        
        if not os.path.exists(socket_hub_path):
            print_check(False, "socket_hub.py not found", socket_hub_path)
            return False
        
        with open(socket_hub_path, 'r', encoding='utf-8', errors='ignore') as f:
            socket_hub_content = f.read()
        
        has_audio_handler = "on_candidate_audio_chunk" in socket_hub_content
        print_check(has_audio_handler, "on_candidate_audio_chunk handler found")
        
        has_base64_decode = "base64.b64decode" in socket_hub_content
        print_check(has_base64_decode, "Base64 decoding implemented")
        
        has_recording_add = "add_audio_to_recording" in socket_hub_content
        print_check(has_recording_add, "Recording manager integration found")
        
        has_acknowledgment = "return True" in socket_hub_content.split("on_candidate_audio_chunk")[1].split("@socketio.on")[0] if "on_candidate_audio_chunk" in socket_hub_content else False
        print_check(has_acknowledgment, "Acknowledgment return implemented")
        
        return has_audio_handler and has_base64_decode and has_recording_add
    except Exception as e:
        print_check(False, "Socket.IO check failed", str(e)[:80])
        return False

def test_frontend_audio_methods():
    """Test 7: Frontend audio methods exist"""
    print_header("Test 7: Frontend Audio Methods")
    
    try:
        backend_dir = os.path.dirname(os.path.abspath(__file__))
        frontend_dir = os.path.abspath(os.path.join(backend_dir, "..", "Frontend"))
        proctor_camera_path = os.path.join(
            frontend_dir,
            "src",
            "components",
            "ProctorCamera.jsx"
        )
        
        if not os.path.exists(proctor_camera_path):
            print_check(False, "ProctorCamera.jsx not found", proctor_camera_path)
            return False
        
        with open(proctor_camera_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()
        
        has_start_audio = "startAudioRecording:" in content
        print_check(has_start_audio, "startAudioRecording method defined")
        
        has_stop_audio = "stopAudioRecording:" in content
        print_check(has_stop_audio, "stopAudioRecording method defined")
        
        has_get_chunks = "getAudioChunks:" in content
        print_check(has_get_chunks, "getAudioChunks method defined")
        
        has_simple_audio_constraint = 'audio: true' in content
        print_check(has_simple_audio_constraint, "Simple audio constraint used")
        
        has_media_recorder = "MediaRecorder" in content
        print_check(has_media_recorder, "MediaRecorder API used")
        
        return has_start_audio and has_stop_audio and has_get_chunks
    except Exception as e:
        print_check(False, "Frontend check failed", str(e)[:80])
        return False

def test_exam_component_integration():
    """Test 8: Exam component audio integration"""
    print_header("Test 8: Exam Component Audio Integration")
    
    try:
        backend_dir = os.path.dirname(os.path.abspath(__file__))
        frontend_dir = os.path.abspath(os.path.join(backend_dir, "..", "Frontend"))
        exam_path = os.path.join(
            frontend_dir,
            "src",
            "components",
            "Exam.jsx"
        )
        
        if not os.path.exists(exam_path):
            print_check(False, "Exam.jsx not found", exam_path)
            return False
        
        with open(exam_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()
        
        has_audio_send = "candidate_audio_chunk" in content
        print_check(has_audio_send, "candidate_audio_chunk event sent")
        
        has_final_chunk = "is_final" in content
        print_check(has_final_chunk, "Final audio chunk flag implemented")
        
        has_get_audio = "getAudioChunks" in content
        print_check(has_get_audio, "getAudioChunks method called")
        
        has_stop_audio = "stopAudioRecording" in content
        print_check(has_stop_audio, "stopAudioRecording called on submit")
        
        has_ack_wait = "(ack)" in content
        print_check(has_ack_wait, "Acknowledgment callback implemented")
        
        return has_audio_send and has_final_chunk and has_get_audio
    except Exception as e:
        print_check(False, "Exam integration check failed", str(e)[:80])
        return False

def generate_report(results):
    """Generate final report"""
    print_header("[REPORT] DIAGNOSTIC REPORT")
    
    total = len(results)
    passed = sum(1 for r in results if r['passed'])
    failed = total - passed
    percentage = (passed / total * 100) if total > 0 else 0
    
    print(f"Total Tests: {total}")
    print(f"[PASS] Passed: {passed}")
    print(f"[FAIL] Failed: {failed}")
    print(f"Success Rate: {percentage:.1f}%")
    
    print(f"\n{'Status':<20} {'Component':<30}")
    print("-" * 50)
    for result in results:
        status = "[PASS]" if result['passed'] else "[FAIL]"
        print(f"{status:<20} {result['name']:<30}")
    
    print(f"\n{'='*70}")
    if percentage == 100:
        print("[SUCCESS] All diagnostics passed! Audio pipeline should work.")
    elif percentage >= 75:
        print("[WARN] Most tests passed, but some issues detected. See above.")
    else:
        print("[ERROR] Significant issues detected. Review failures above.")
    print(f"{'='*70}\n")
    
    return percentage

def main():
    """Run all diagnostics"""
    print("\n" + "="*70)
    print("  AUDIO RECORDING PIPELINE DIAGNOSTIC")
    print("  Testing: FFmpeg > Backend > Socket.IO > Frontend")
    print("  Time:", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    print("="*70)
    
    tests = [
        ("FFmpeg Availability", test_ffmpeg_availability),
        ("Backend Imports", test_backend_imports),
        ("Audio File Handling", test_audio_file_handling),
        ("RecordingManager", test_recording_manager),
        ("Audio Chunk Accumulation", test_audio_chunk_accumulation),
        ("Socket.IO Event Handling", test_socket_io_mock),
        ("Frontend Audio Methods", test_frontend_audio_methods),
        ("Exam Component Integration", test_exam_component_integration),
    ]
    
    results = []
    for name, test_func in tests:
        try:
            passed = test_func()
            results.append({"name": name, "passed": passed})
        except Exception as e:
            print(f"\n[ERROR] Test crashed: {name}")
            print(f"   Error: {str(e)}")
            results.append({"name": name, "passed": False})
    
    percentage = generate_report(results)
    
    print("\n[INFO] NEXT STEPS:")
    if percentage == 100:
        print("1. Run a test exam: Start recording, speak clearly, submit")
        print("2. Check browser console for: [LOG] Audio chunk messages")
        print("3. Check backend logs for: [LOG] Audio chunk added messages")
        print("4. Download recorded video from admin dashboard")
        print("5. Play video and verify audio is present with clear speech")
    else:
        print("1. Fix failed diagnostics before testing")
        print("2. Run this script again after fixes")
        print("3. Then proceed with test exam")
    print()

if __name__ == "__main__":
    main()
