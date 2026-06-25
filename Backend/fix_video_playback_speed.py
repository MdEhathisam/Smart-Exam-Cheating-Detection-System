#!/usr/bin/env python3
"""
Fix video playback speed by re-encoding MP4 files
This converts videos from fast playback to normal 1.0x speed
"""
import os
import sys
import subprocess
import shutil
from datetime import datetime
from pathlib import Path
from app_improved import create_app
from database_improved import DatabaseConnection

def install_ffmpeg_instructions():
    """Print FFmpeg installation instructions"""
    print("\n" + "=" * 70)
    print("FFMPEG INSTALLATION REQUIRED")
    print("=" * 70)
    print("\nTo fix video playback speed, FFmpeg must be installed.\n")
    print("Windows (Chocolatey):")
    print("  choco install ffmpeg\n")
    print("Windows (Manual):")
    print("  1. Download from: https://ffmpeg.org/download.html")
    print("  2. Extract to: C:\\ffmpeg")
    print("  3. Add to PATH\n")
    print("macOS (Homebrew):")
    print("  brew install ffmpeg\n")
    print("Linux (Ubuntu/Debian):")
    print("  sudo apt-get install ffmpeg\n")
    print("=" * 70)


def check_ffmpeg():
    """Check if ffmpeg is installed"""
    # Try multiple locations
    ffmpeg_paths = [
        "ffmpeg",  # In PATH
        "C:\\Users\\acer\\Downloads\\ffmpeg\\bin\\ffmpeg.exe",  # Downloaded location
        "C:\\ffmpeg\\bin\\ffmpeg.exe",  # Common location
        shutil.which("ffmpeg")  # Use shutil to find in PATH
    ]
    
    for ffmpeg_path in ffmpeg_paths:
        if ffmpeg_path is None:
            continue
        try:
            result = subprocess.run(
                [ffmpeg_path, "-version"],
                capture_output=True,
                timeout=5
            )
            if result.returncode == 0:
                return ffmpeg_path  # Return the working path
        except:
            continue
    
    return None  # Return None if not found


def _parse_datetime(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f"):
            try:
                return datetime.strptime(value, fmt)
            except ValueError:
                continue
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None
    return None


def get_target_duration_seconds(video_filename):
    """Read target duration from DB using start/end times or duration_seconds."""
    try:
        row = DatabaseConnection.execute_query(
            "SELECT duration_seconds, start_time, end_time FROM recorded_videos WHERE video_filename=%s ORDER BY id DESC LIMIT 1",
            (video_filename,),
            fetch_one=True,
        )
    except Exception:
        return None

    if not row:
        return None

    start_time = _parse_datetime(row.get("start_time"))
    end_time = _parse_datetime(row.get("end_time"))
    if start_time and end_time:
        duration = (end_time - start_time).total_seconds()
        if duration > 0:
            return duration

    duration_seconds = row.get("duration_seconds")
    if duration_seconds and duration_seconds > 0:
        return float(duration_seconds)

    return None


def get_actual_duration_seconds(video_path, ffprobe_path):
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


def fix_single_video(video_path, ffmpeg_path, target_duration=None, output_path=None):
    """
    Fix video playback speed by re-encoding with ffmpeg
    Uses -r 30 to force 30fps encoding (prevents fast playback)
    """
    if not os.path.exists(video_path):
        print(f"❌ File not found: {video_path}")
        return False
    
    if output_path is None:
        output_path = video_path
    
    if not ffmpeg_path:
        print("❌ FFmpeg not found. Please install it first.")
        install_ffmpeg_instructions()
        return False
    
    temp_path = output_path + ".tmp.mp4"
    backup_path = video_path + ".backup"
    
    print(f"\n🔄 Re-encoding video to fix playback speed...")
    print(f"   Input:  {os.path.basename(video_path)}")
    print(f"   Output: {os.path.basename(output_path)}")
    
    # Create backup
    if output_path == video_path and not os.path.exists(backup_path):
        print(f"   Creating backup: {os.path.basename(backup_path)}")
        shutil.copy2(video_path, backup_path)
    
    try:
        # Get input video info first
        print(f"   Analyzing input video...")
        
        # Determine ffprobe path (same directory as ffmpeg)
        ffmpeg_dir = os.path.dirname(ffmpeg_path)
        ffprobe_path = os.path.join(ffmpeg_dir, "ffprobe.exe") if os.name == 'nt' else os.path.join(ffmpeg_dir, "ffprobe")
        
        actual_duration = get_actual_duration_seconds(video_path, ffprobe_path)
        if actual_duration:
            print(f"   Input Duration: {actual_duration:.2f}s")
        if target_duration:
            print(f"   Target Duration: {target_duration:.2f}s")
        
        ratio = None
        if target_duration and actual_duration and actual_duration > 0:
            ratio = target_duration / actual_duration
            ratio = max(0.25, min(4.0, ratio))
            print(f"   Time Stretch Ratio: {ratio:.3f}x")
        
        # Re-encode with correct frame rate
        # Key settings:
        # -r 30 : force 30 fps on output
        # -c:v libx264 : h.264 codec
        # -preset fast : encoding speed
        # -crf 23 : quality level (0-51, lower=better, 23=default)
        cmd = [
            ffmpeg_path,
            "-i", video_path,
            "-r", "30",           # Force 30 fps output
            "-vsync", "cfr",      # Constant frame rate
            "-c:v", "libx264",    # H.264 codec
            "-preset", "fast",    # Balance speed and quality
            "-crf", "23",         # Quality (default)
            "-c:a", "aac",        # Audio codec
            "-b:a", "128k",       # Audio bitrate
            "-y",                 # Overwrite without asking
            temp_path
        ]

        if ratio and abs(ratio - 1.0) > 0.01:
            cmd = [
                ffmpeg_path,
                "-i", video_path,
                "-vf", f"setpts=PTS*{ratio}",
                "-r", "30",
                "-vsync", "cfr",
                "-c:v", "libx264",
                "-preset", "fast",
                "-crf", "23",
                "-c:a", "aac",
                "-b:a", "128k",
                "-y",
                temp_path,
            ]
        
        print(f"   Running FFmpeg...")
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=600
        )
        
        if result.returncode != 0:
            print(f"   ❌ FFmpeg error:")
            print(f"   {result.stderr[:500]}")
            if os.path.exists(temp_path):
                os.remove(temp_path)
            return False
        
        # Check if encoding succeeded
        if not os.path.exists(temp_path):
            print(f"   ❌ Output file not created")
            return False
        
        temp_size = os.path.getsize(temp_path)
        if temp_size < 1000:  # Less than 1KB probably failed
            print(f"   ❌ Output file too small ({temp_size} bytes)")
            os.remove(temp_path)
            return False
        
        # Replace original if needed
        if output_path == video_path:
            os.remove(video_path)
            os.rename(temp_path, output_path)
            print(f"   ✅ Fixed! Original file replaced")
        else:
            os.rename(temp_path, output_path)
            print(f"   ✅ Created fixed version")
        
        # Show size comparison
        final_size = os.path.getsize(output_path)
        orig_size = os.path.getsize(backup_path) if os.path.exists(backup_path) else 0
        if orig_size > 0:
            size_change = ((final_size - orig_size) / orig_size) * 100
            print(f"   File size: {orig_size/1024:.1f}KB → {final_size/1024:.1f}KB ({size_change:+.0f}%)")
        
        return True
        
    except subprocess.TimeoutExpired:
        print(f"   ❌ Encoding timed out")
        if os.path.exists(temp_path):
            os.remove(temp_path)
        if os.path.exists(backup_path) and output_path == video_path:
            os.remove(video_path)
            shutil.copy2(backup_path, video_path)
        return False
    except Exception as e:
        print(f"   ❌ Error: {str(e)}")
        if os.path.exists(temp_path):
            os.remove(temp_path)
        if os.path.exists(backup_path) and output_path == video_path:
            os.remove(video_path)
            shutil.copy2(backup_path, video_path)
        return False


def fix_all_videos():
    """Fix all videos in the backend uploads directory"""
    videos_dir = os.path.join(
        os.path.dirname(__file__),
        "uploads",
        "videos"
    )
    
    if not os.path.exists(videos_dir):
        print(f"❌ Videos directory not found: {videos_dir}")
        return
    
    video_files = list(Path(videos_dir).glob("*.mp4"))
    
    if not video_files:
        print(f"❌ No MP4 files found in {videos_dir}")
        return
    
    print("=" * 70)
    print("FIX VIDEO PLAYBACK SPEED - RE-ENCODE WITH FFMPEG")
    print("=" * 70)
    print(f"\nFound {len(video_files)} MP4 files to fix")
    
    app = create_app()
    app.app_context().push()

    ffmpeg_path = check_ffmpeg()
    if not ffmpeg_path:
        print("\n❌ FFmpeg is not installed!")
        install_ffmpeg_instructions()
        return
    
    print(f"✅ Using FFmpeg: {ffmpeg_path}")
    
    fixed_count = 0
    failed_count = 0
    
    for i, video_file in enumerate(sorted(video_files), 1):
        print(f"\n[{i}/{len(video_files)}] {video_file.name}")
        
        target_duration = get_target_duration_seconds(video_file.name)
        if fix_single_video(str(video_file), ffmpeg_path, target_duration=target_duration):
            fixed_count += 1
        else:
            failed_count += 1
    
    print("\n" + "=" * 70)
    print(f"RESULTS:")
    print(f"  ✅ Fixed: {fixed_count}")
    print(f"  ❌ Failed: {failed_count}")
    print(f"  Total: {len(video_files)}")
    print("=" * 70)
    
    if fixed_count > 0:
        print("\n✅ Videos have been fixed!")
        print("   All videos now play at normal 1.0x speed")
        print("   Admin dashboard will reflect this on next refresh")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        # Fix specific video
        video_file = sys.argv[1]
        ffmpeg_path = check_ffmpeg()
        if not ffmpeg_path:
            print("❌ FFmpeg not installed")
            install_ffmpeg_instructions()
            sys.exit(1)
        
        app = create_app()
        app.app_context().push()
        target_duration = get_target_duration_seconds(os.path.basename(video_file))
        if fix_single_video(video_file, ffmpeg_path, target_duration=target_duration):
            print("\n✅ Video fixed successfully!")
        else:
            print("\n❌ Failed to fix video")
            sys.exit(1)
    else:
        # Fix all videos
        fix_all_videos()
