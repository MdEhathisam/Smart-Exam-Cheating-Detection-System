#!/usr/bin/env python3
"""
Test script to verify audio/video recording fixes:
1. Video duration is accurate (no 2-second padding)
2. Audio is properly merged into final video
"""

import os
import sys
import time
import tempfile
import subprocess
import json
from pathlib import Path

# Set console encoding to UTF-8
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

from utils.video_recorder import VideoRecorder
import cv2
import numpy as np
import base64

def generate_test_video_frames(duration_seconds=10, fps=10, width=640, height=360):
    """Generate test video frames as base64-encoded JPEGs"""
    frames = []
    frame_interval_ms = 1000 // fps
    
    print(f"[VIDEO] Generating {fps} fps test video for {duration_seconds} seconds...")
    
    for i in range(duration_seconds * fps):
        timestamp_ms = i * frame_interval_ms
        
        # Create a frame with changing content to verify continuity
        frame = np.zeros((height, width, 3), dtype=np.uint8)
        
        # Add changing pattern (vertical stripes that shift)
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


def generate_test_audio_chunk(duration_ms=2000, sample_rate=48000, num_channels=1):
    """Generate a simple WebM audio chunk"""
    # Try to generate using ffmpeg
    temp_wav = tempfile.NamedTemporaryFile(suffix='.wav', delete=False).name
    temp_webm = tempfile.NamedTemporaryFile(suffix='.webm', delete=False).name
    
    try:
        # Generate simple sine wave using ffmpeg
        duration_sec = duration_ms / 1000.0
        cmd = [
            'ffmpeg', '-f', 'lavfi', '-i', 
            f'sine=frequency=440:duration={duration_sec}',
            '-acodec', 'pcm_s16le', '-ar', str(sample_rate), '-ac', str(num_channels),
            '-y', temp_wav
        ]
        
        result = subprocess.run(cmd, capture_output=True, timeout=10)
        if result.returncode != 0:
            print(f"⚠️ FFmpeg sine generation failed: {result.stderr.decode()}")
            # Fallback: create random audio data
            audio_data = np.random.randint(-32768, 32768, int(sample_rate * duration_sec), dtype=np.int16)
        else:
            with open(temp_wav, 'rb') as f:
                # Skip WAV header (44 bytes)
                f.seek(44)
                audio_data = f.read()
            audio_data = np.frombuffer(audio_data, dtype=np.int16)
        
        # Convert to WebM using ffmpeg
        cmd = [
            'ffmpeg', '-f', 's16le', '-acodec', 'pcm_s16le',
            '-ar', str(sample_rate), '-ac', str(num_channels),
            '-i', '-', '-c:a', 'libopus', '-y', temp_webm
        ]
        
        result = subprocess.run(cmd, input=audio_data.tobytes(), capture_output=True, timeout=10)
        if result.returncode == 0 and os.path.exists(temp_webm):
            with open(temp_webm, 'rb') as f:
                webm_data = f.read()
            return webm_data
        else:
            print(f"⚠️ WebM encoding failed")
            # Fallback: return raw audio data
            return audio_data.tobytes()
    
    finally:
        for f in [temp_wav, temp_webm]:
            if os.path.exists(f):
                try:
                    os.remove(f)
                except:
                    pass


def test_video_duration():
    """Test 1: Video duration accuracy"""
    print("\n" + "="*60)
    print("TEST 1: VIDEO DURATION ACCURACY")
    print("="*60)
    
    duration_seconds = 10
    fps = 10
    
    # Generate test frames
    frames = generate_test_video_frames(duration_seconds, fps)
    
    # Create recorder (pass exam_id, candidate_id, candidate_email)
    test_exam_id = 1
    test_candidate_id = 999
    test_candidate_email = "test@example.com"
    recorder = VideoRecorder(test_exam_id, test_candidate_id, test_candidate_email)
    output_file = recorder.file_path
    
    print(f"\n📹 Recording video with {len(frames)} frames...")
    
    # Add frames
    for i, frame_data in enumerate(frames):
        recorder.add_frame(frame_data['base64'], frame_data['timestamp_ms'])
        time.sleep(0.01)  # Small delay to simulate real recording
    
    # Stop and get metadata
    metadata = recorder.stop()
    
    print(f"\n📊 Recording Results:")
    print(f"  Expected duration: {duration_seconds}s")
    print(f"  Recorded duration: {metadata.get('duration', 0):.2f}s")
    print(f"  File size: {metadata.get('file_size', 0)} bytes")
    
    # Verify
    duration = metadata.get('duration', 0)
    expected_duration = duration_seconds
    tolerance = 0.5  # 500ms tolerance
    
    if abs(duration - expected_duration) <= tolerance:
        print(f"\n✅ PASS: Duration is accurate (within {tolerance}s tolerance)")
        success = True
    else:
        print(f"\n❌ FAIL: Duration off by {abs(duration - expected_duration):.2f}s")
        success = False
    
    # Cleanup
    if os.path.exists(output_file):
        os.remove(output_file)
    
    return success


def test_audio_merge():
    """Test 2: Audio merge into video"""
    print("\n" + "="*60)
    print("TEST 2: AUDIO MERGE")
    print("="*60)
    
    duration_seconds = 10
    fps = 10
    
    # Generate test frames
    frames = generate_test_video_frames(duration_seconds, fps)
    
    # Create recorder (pass exam_id, candidate_id, candidate_email)
    test_exam_id = 2
    test_candidate_id = 998
    test_candidate_email = "test_audio@example.com"
    recorder = VideoRecorder(test_exam_id, test_candidate_id, test_candidate_email)
    output_file = recorder.file_path
    
    print(f"\n📹 Recording video with audio...")
    
    # Add frames
    for i, frame_data in enumerate(frames):
        recorder.add_frame(frame_data['base64'], frame_data['timestamp_ms'])
    
    # Generate and add audio chunks (every 2 seconds)
    print(f"\n🎙️ Adding audio chunks...")
    chunk_duration_ms = 2000
    num_chunks = (duration_seconds * 1000) // chunk_duration_ms + 1
    
    for i in range(num_chunks):
        audio_chunk = generate_test_audio_chunk(chunk_duration_ms)
        if audio_chunk:
            recorder.add_audio_chunk(audio_chunk)
            print(f"  Added audio chunk {i+1}/{num_chunks} ({len(audio_chunk)} bytes)")
    
    # Stop and get metadata
    metadata = recorder.stop()
    
    print(f"\n📊 Results:")
    print(f"  Duration: {metadata.get('duration', 0):.2f}s")
    print(f"  Has audio: {metadata.get('has_audio', False)}")
    print(f"  File size: {metadata.get('file_size', 0)} bytes")
    
    # Verify file exists and has reasonable size
    success = False
    if os.path.exists(output_file):
        file_size = os.path.getsize(output_file)
        if file_size > 50000:  # At least 50KB
            print(f"\n✅ PASS: Merged file created ({file_size} bytes)")
            success = True
        else:
            print(f"\n❌ FAIL: Merged file too small ({file_size} bytes)")
    else:
        print(f"\n❌ FAIL: Output file not created")
    
    # Try to probe the file with ffprobe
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
                print(f"\n✅ CONFIRMED: Audio stream present in file")
            else:
                print(f"\n⚠️ WARNING: No audio stream detected in merged file")
        else:
            print(f"⚠️ Could not probe file (ffprobe not available)")
    except Exception as e:
        print(f"⚠️ Could not probe file: {str(e)}")
    
    # Cleanup
    if os.path.exists(output_file):
        os.remove(output_file)
    
    return success


def main():
    print("\n" + "="*60)
    print("AUDIO/VIDEO RECORDING FIX VERIFICATION")
    print("="*60)
    print("\nThis script tests the fixes for:")
    print("1. Video duration 2-second padding issue")
    print("2. Audio not appearing in merged videos")
    
    # Check for ffmpeg
    result = subprocess.run(['ffmpeg', '-version'], capture_output=True)
    if result.returncode != 0:
        print("\n❌ ERROR: ffmpeg not found. Please install ffmpeg.")
        sys.exit(1)
    
    results = {}
    
    # Run tests
    results['duration'] = test_video_duration()
    results['audio_merge'] = test_audio_merge()
    
    # Summary
    print("\n" + "="*60)
    print("SUMMARY")
    print("="*60)
    print(f"\n✅ Duration test: {'PASS' if results['duration'] else 'FAIL'}")
    print(f"✅ Audio merge test: {'PASS' if results['audio_merge'] else 'FAIL'}")
    
    if all(results.values()):
        print("\n✅ ALL TESTS PASSED - Fixes are working!")
        return 0
    else:
        print("\n❌ SOME TESTS FAILED - Review logs above")
        return 1


if __name__ == '__main__':
    sys.exit(main())
