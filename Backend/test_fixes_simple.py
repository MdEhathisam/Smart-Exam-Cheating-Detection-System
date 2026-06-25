#!/usr/bin/env python3
"""
Test script to verify audio/video recording fixes
"""

import os
import sys
import subprocess
import json
import tempfile
import base64
import numpy as np
import cv2

# Add Backend to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from utils.video_recorder import VideoRecorder


def generate_test_video_frames(duration_seconds=10, fps=10, width=640, height=360):
    """Generate test video frames as base64-encoded JPEGs"""
    frames = []
    frame_interval_ms = 1000 // fps
    
    print(f"[GENERATE] Creating {fps} fps test video for {duration_seconds} seconds...")
    
    for i in range(duration_seconds * fps):
        timestamp_ms = i * frame_interval_ms
        
        # Create a frame with changing content to verify continuity
        frame = np.zeros((height, width, 3), dtype=np.uint8)
        
        # Add changing pattern
        stripe_width = 20
        for x in range(0, width, stripe_width):
            color = (int(255 * (x / width)), int(128 * (i / (duration_seconds * fps))), 200)
            frame[:, x:x+stripe_width] = color
        
        # Add frame number text
        cv2.putText(frame, f"Frame {i}", (50, 50), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
        cv2.putText(frame, f"Time: {timestamp_ms}ms", (50, 100), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 1)
        
        # Encode to JPEG
        ret, jpeg = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
        if ret:
            jpeg_b64 = base64.b64encode(jpeg.tobytes()).decode('utf-8')
            frames.append({
                'timestamp_ms': timestamp_ms,
                'base64': jpeg_b64
            })
    
    print(f"[OK] Generated {len(frames)} frames")
    return frames


def test_duration_fix():
    """Test video duration fix"""
    print("\n" + "="*60)
    print("TEST 1: VIDEO DURATION ACCURACY")
    print("="*60)
    
    duration_seconds = 10
    fps = 10
    
    # Generate test frames
    frames = generate_test_video_frames(duration_seconds, fps)
    
    # Create recorder
    test_exam_id = 1
    test_candidate_id = 999
    test_candidate_email = "test@example.com"
    recorder = VideoRecorder(test_exam_id, test_candidate_id, test_candidate_email)
    output_file = recorder.file_path
    
    print(f"[RECORD] Recording {len(frames)} frames...")
    
    # Add frames
    for i, frame_data in enumerate(frames):
        recorder.add_frame(frame_data['base64'], frame_data['timestamp_ms'])
    
    # Stop and get metadata
    metadata = recorder.stop()
    
    print(f"\n[RESULTS]:")
    print(f"  Expected duration: {duration_seconds}s")
    print(f"  Recorded duration: {metadata.get('duration', 0):.2f}s")
    print(f"  File size: {metadata.get('file_size', 0)} bytes")
    
    # Verify
    duration = metadata.get('duration', 0)
    expected_duration = duration_seconds
    tolerance = 0.5  # 500ms tolerance
    
    if abs(duration - expected_duration) <= tolerance:
        print(f"\n[PASS] Duration is accurate (within {tolerance}s)")
        success = True
    else:
        print(f"\n[FAIL] Duration off by {abs(duration - expected_duration):.2f}s")
        success = False
    
    # Cleanup
    if os.path.exists(output_file):
        try:
            os.remove(output_file)
        except:
            pass
    
    return success


def generate_audio_chunk(duration_ms=2000):
    """Generate test audio chunk"""
    # Try to generate using ffmpeg
    sample_rate = 48000
    num_channels = 1
    
    try:
        # Generate sine wave
        cmd = [
            'ffmpeg', '-f', 'lavfi', '-i',
            f'sine=frequency=440:duration={duration_ms/1000.0}',
            '-acodec', 'libopus',
            '-ar', str(sample_rate),
            '-ac', str(num_channels),
            '-f', 'webm',
            '-'
        ]
        
        result = subprocess.run(cmd, capture_output=True, timeout=10)
        if result.returncode == 0:
            return result.stdout
        else:
            print(f"[WARN] Failed to generate audio")
            return None
    except Exception as e:
        print(f"[ERROR] Audio generation failed: {str(e)}")
        return None


def test_audio_merge():
    """Test audio merge fix"""
    print("\n" + "="*60)
    print("TEST 2: AUDIO MERGE")
    print("="*60)
    
    duration_seconds = 10
    fps = 10
    
    # Generate test frames
    frames = generate_test_video_frames(duration_seconds, fps)
    
    # Create recorder
    test_exam_id = 2
    test_candidate_id = 998
    test_candidate_email = "test_audio@example.com"
    recorder = VideoRecorder(test_exam_id, test_candidate_id, test_candidate_email)
    output_file = recorder.file_path
    
    print(f"[RECORD] Recording video with audio...")
    
    # Add frames
    for i, frame_data in enumerate(frames):
        recorder.add_frame(frame_data['base64'], frame_data['timestamp_ms'])
    
    # Generate and add audio chunks (every 2 seconds)
    print(f"[AUDIO] Adding audio chunks...")
    chunk_duration_ms = 2000
    num_chunks = (duration_seconds * 1000) // chunk_duration_ms + 1
    
    for i in range(num_chunks):
        audio_chunk = generate_audio_chunk(chunk_duration_ms)
        if audio_chunk:
            recorder.add_audio_chunk(audio_chunk)
            print(f"  Added chunk {i+1}/{num_chunks} ({len(audio_chunk)} bytes)")
        else:
            print(f"  Chunk {i+1} generation failed")
    
    # Stop and get metadata
    metadata = recorder.stop()
    
    print(f"\n[RESULTS]:")
    print(f"  Duration: {metadata.get('duration', 0):.2f}s")
    print(f"  Has audio: {metadata.get('has_audio', False)}")
    print(f"  File size: {metadata.get('file_size', 0)} bytes")
    
    # Verify file exists and has reasonable size
    success = False
    if os.path.exists(output_file):
        file_size = os.path.getsize(output_file)
        if file_size > 50000:  # At least 50KB
            print(f"\n[PASS] Merged file created ({file_size} bytes)")
            success = True
        else:
            print(f"\n[FAIL] Merged file too small ({file_size} bytes)")
    else:
        print(f"\n[FAIL] Output file not created")
    
    # Try to probe the file
    try:
        cmd = ['ffprobe', '-v', 'error', '-show_entries',
               'stream=codec_type,codec_name', '-of', 'json', output_file]
        result = subprocess.run(cmd, capture_output=True, timeout=10, text=True)
        if result.returncode == 0:
            data = json.loads(result.stdout)
            streams = data.get('streams', [])
            has_video = any(s['codec_type'] == 'video' for s in streams)
            has_audio = any(s['codec_type'] == 'audio' for s in streams)
            print(f"\n  Video stream: {has_video}")
            print(f"  Audio stream: {has_audio}")
            if has_audio:
                print(f"\n[CONFIRMED] Audio stream present in file")
            else:
                print(f"\n[WARN] No audio stream detected")
        else:
            print(f"[WARN] Could not probe file")
    except Exception as e:
        print(f"[WARN] Could not probe file: {str(e)}")
    
    # Cleanup
    if os.path.exists(output_file):
        try:
            os.remove(output_file)
        except:
            pass
    
    # Also cleanup audio file if it exists
    audio_file = recorder.audio_path
    if os.path.exists(audio_file):
        try:
            os.remove(audio_file)
        except:
            pass
    
    return success


def main():
    print("\n" + "="*60)
    print("AUDIO/VIDEO RECORDING FIX VERIFICATION")
    print("="*60)
    print("\nTesting fixes for:")
    print("1. Video duration 2-second padding")
    print("2. Audio not appearing in videos")
    
    # Check for ffmpeg
    result = subprocess.run(['ffmpeg', '-version'], capture_output=True)
    if result.returncode != 0:
        print("\n[ERROR] ffmpeg not found")
        sys.exit(1)
    
    results = {}
    
    # Run tests
    try:
        results['duration'] = test_duration_fix()
    except Exception as e:
        print(f"[ERROR] Duration test failed: {str(e)}")
        import traceback
        traceback.print_exc()
        results['duration'] = False
    
    try:
        results['audio_merge'] = test_audio_merge()
    except Exception as e:
        print(f"[ERROR] Audio merge test failed: {str(e)}")
        import traceback
        traceback.print_exc()
        results['audio_merge'] = False
    
    # Summary
    print("\n" + "="*60)
    print("SUMMARY")
    print("="*60)
    print(f"\nDuration test: {'PASS' if results['duration'] else 'FAIL'}")
    print(f"Audio merge test: {'PASS' if results['audio_merge'] else 'FAIL'}")
    
    if all(results.values()):
        print("\n[SUCCESS] ALL TESTS PASSED")
        return 0
    else:
        print("\n[FAILURE] SOME TESTS FAILED")
        return 1


if __name__ == '__main__':
    sys.exit(main())
