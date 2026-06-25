#!/usr/bin/env python3
"""
Fix video duration metadata in database by reading actual MP4 video durations
This will fix the "0s" duration issue and incorrect playback speeds
"""
import os
import sys
from pathlib import Path
from app_improved import create_app
import subprocess
import shutil

def get_video_duration_from_file(video_path):
    """
    Extract actual duration from MP4 file without external tools
    Uses Python to read MP4 atoms/boxes directly
    """
    if not os.path.exists(video_path):
        return None
    
    try:
        ffprobe_path = _get_ffprobe_path()
        if ffprobe_path:
            duration = _get_duration_via_ffprobe(video_path, ffprobe_path)
            if duration:
                return duration

        # Try using moviepy if available
        try:
            from moviepy.editor import VideoFileClip
            clip = VideoFileClip(video_path)
            duration = clip.duration
            clip.close()
            return duration
        except:
            pass
        
        # Try using opencv
        try:
            import cv2
            cap = cv2.VideoCapture(video_path)
            if cap.isOpened():
                fps = cap.get(cv2.CAP_PROP_FPS)
                frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
                cap.release()
                
                if fps > 0 and frame_count > 0:
                    duration = frame_count / fps
                    return duration
        except:
            pass
        
        # Try reading MP4 structure manually
        return _read_mp4_duration(video_path)
        
    except Exception as e:
        print(f"   ⚠️ Error reading duration: {str(e)}")
        return None


def _get_ffprobe_path():
    candidates = [
        "ffprobe",
        "C:\\Users\\acer\\Downloads\\ffmpeg\\bin\\ffprobe.exe",
        "C:\\ffmpeg\\bin\\ffprobe.exe",
        shutil.which("ffprobe"),
    ]
    for path in candidates:
        if not path:
            continue
        if os.path.exists(path):
            return path
    return None


def _get_duration_via_ffprobe(video_path, ffprobe_path):
    try:
        probe_cmd = [
            ffprobe_path,
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            video_path,
        ]
        probe_result = subprocess.run(probe_cmd, capture_output=True, text=True, timeout=10)
        if probe_result.returncode == 0:
            duration_str = probe_result.stdout.strip()
            if duration_str:
                return float(duration_str)
    except Exception:
        return None
    return None


def _read_mp4_duration(video_path):
    """
    Read duration from MP4 file by parsing the moov atom
    Returns duration in seconds or None
    """
    try:
        with open(video_path, 'rb') as f:
            # Look for 'moov' atom
            data = f.read()
            
            moov_pos = data.find(b'moov')
            if moov_pos == -1:
                return None
            
            # Look for 'mvhd' (movie header) within moov
            mvhd_pos = data.find(b'mvhd', moov_pos)
            if mvhd_pos == -1:
                return None
            
            # mvhd structure (simplified):
            # 4 bytes: box size
            # 4 bytes: 'mvhd'
            # 1 byte: version
            # 3 bytes: flags
            # Then either 100 (version 0) or 120 (version 1) bytes of data
            
            version_flags = data[mvhd_pos + 8:mvhd_pos + 12]
            version = version_flags[0]
            
            if version == 0:
                # 32-bit durations
                duration_pos = mvhd_pos + 16 + 16  # Skip to duration field
                timescale_pos = mvhd_pos + 16 + 12  # Timescale comes first
                
                timescale = int.from_bytes(data[timescale_pos:timescale_pos + 4], 'big')
                duration = int.from_bytes(data[duration_pos:duration_pos + 4], 'big')
                
                if timescale > 0:
                    return duration / timescale
            
            elif version == 1:
                # 64-bit durations
                duration_pos = mvhd_pos + 16 + 16  # Skip to duration field
                timescale_pos = mvhd_pos + 16 + 12  # Timescale comes first
                
                timescale = int.from_bytes(data[timescale_pos:timescale_pos + 4], 'big')
                duration = int.from_bytes(data[duration_pos:duration_pos + 8], 'big')
                
                if timescale > 0:
                    return duration / timescale
        
        return None
        
    except Exception as e:
        print(f"   ⚠️ Error parsing MP4: {str(e)}")
        return None


def fix_video_durations():
    """
    Fix video durations in database by reading actual file durations
    """
    app = create_app()
    with app.app_context():
        from database_improved import DatabaseConnection
        
        print("=" * 70)
        print("FIX VIDEO DURATIONS IN DATABASE")
        print("=" * 70)
        
        # Get all videos from database
        videos = DatabaseConnection.execute_query(
            'SELECT id, video_filename, file_path, duration_seconds, frame_count FROM recorded_videos ORDER BY id'
        )
        
        if not videos:
            print("No videos found in database")
            return
        
        print(f"\nFound {len(videos)} videos in database\n")
        
        fixed_count = 0
        
        for video in videos:
            video_id = video.get('id')
            filename = video.get('video_filename')
            file_path = video.get('file_path')
            old_duration = video.get('duration_seconds', 0)
            frame_count = video.get('frame_count', 0)
            
            print(f"[{video_id}] {filename}")
            print(f"     Current: duration={old_duration}s, frames={frame_count}")
            
            # Check if video file exists
            if not os.path.exists(file_path):
                print(f"     ⚠️ File not found on disk")
                continue
            
            # Get actual file size
            file_size = os.path.getsize(file_path)
            print(f"     File size: {file_size:,} bytes")
            
            # Read actual duration from file
            actual_duration = get_video_duration_from_file(file_path)
            
            if actual_duration is None:
                print(f"     ⚠️ Could not determine duration from file")
                
                # If file is large, estimate from file size
                # Typical rate: ~150-200KB per second at 30fps with 85% quality
                if file_size > 100_000:
                    estimated_duration = file_size / 175_000  # 175KB per second average
                    print(f"     📊 Estimated from file size: {estimated_duration:.1f}s")
                    actual_duration = estimated_duration
                else:
                    print(f"     ❌ File too small to estimate")
                    continue
            
            print(f"     Actual: duration={actual_duration:.2f}s")
            
            # Update database if duration changed significantly
            if abs(actual_duration - old_duration) > 0.1 or old_duration == 0:
                try:
                    DatabaseConnection.execute_update(
                        'UPDATE recorded_videos SET duration_seconds=%s WHERE id=%s',
                        (round(actual_duration, 2), video_id)
                    )
                    fixed_count += 1
                    print(f"     ✅ UPDATED to {actual_duration:.2f}s")
                except Exception as e:
                    print(f"     ❌ Update failed: {str(e)}")
            else:
                print(f"     ℹ️ Duration unchanged")
            
            print()
        
        print("=" * 70)
        print(f"✅ Fixed {fixed_count} videos")
        print("=" * 70)
        
        # Verify the fix
        print("\nVerifying fix...")
        result = DatabaseConnection.execute_query(
            'SELECT id, video_filename, duration_seconds FROM recorded_videos WHERE duration_seconds > 0 ORDER BY id'
        )
        
        if result:
            print(f"Videos with correct duration: {len([v for v in videos if v.get('duration_seconds', 0) > 0])}/{len(videos)}")
            for video in result[:5]:
                print(f"  - {video.get('video_filename')}: {video.get('duration_seconds')}s")


if __name__ == "__main__":
    fix_video_durations()
