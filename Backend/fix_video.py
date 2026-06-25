#!/usr/bin/env python3
"""
Utility to fix existing video files:
1. Fix playback speed (duration metadata)
2. Re-encode with better quality
"""
import os
import sys
import subprocess
import shutil
from pathlib import Path

def fix_video_playback_speed(video_file):
    """
    Fix MP4 playback speed using ffmpeg
    Uses -c copy to avoid re-encoding, just fixes metadata
    """
    if not os.path.exists(video_file):
        print(f"❌ File not found: {video_file}")
        return False
    
    if shutil.which("ffmpeg") is None:
        print("❌ ffmpeg is not installed. Please install it first:")
        print("   Windows: choco install ffmpeg")
        print("   macOS: brew install ffmpeg")
        print("   Linux: apt-get install ffmpeg")
        return False
    
    print(f"🔧 Analyzing video: {video_file}")
    
    # Get video info using ffprobe
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1:nokey=1", video_file],
            capture_output=True,
            text=True,
            timeout=30
        )
        
        if result.returncode == 0:
            current_duration = float(result.stdout.strip())
            print(f"   Current duration: {current_duration:.2f} seconds")
        else:
            print(f"   Could not determine current duration (will let ffmpeg recalculate)")
            current_duration = None
            
    except Exception as e:
        print(f"   Info: {str(e)}")
        current_duration = None
    
    # Create backup
    backup_file = video_file + ".backup"
    print(f"📦 Creating backup: {backup_file}")
    shutil.copy2(video_file, backup_file)
    
    # Fix metadata
    temp_file = video_file + ".tmp.mp4"
    print(f"🔄 Fixing playback speed (duration metadata)...")
    
    try:
        cmd = [
            "ffmpeg",
            "-i", video_file,
            "-c", "copy",  # Copy all streams (no re-encoding)
            "-y",
            temp_file
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        
        if result.returncode == 0:
            # Replace original with fixed version
            os.remove(video_file)
            os.rename(temp_file, video_file)
            
            # Get new duration
            try:
                result = subprocess.run(
                    ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1:nokey=1", video_file],
                    capture_output=True,
                    text=True,
                    timeout=30
                )
                if result.returncode == 0:
                    new_duration = float(result.stdout.strip())
                    print(f"   ✅ Fixed! New duration: {new_duration:.2f} seconds")
            except:
                pass
                
            print(f"✅ Video playback speed fixed: {video_file}")
            print(f"   Backup saved: {backup_file}")
            return True
        else:
            print(f"❌ ffmpeg error: {result.stderr[:300]}")
            # Restore from backup
            if os.path.exists(backup_file):
                os.remove(video_file)
                shutil.copy2(backup_file, video_file)
                print(f"   Restored original from backup")
            # Clean up temp
            if os.path.exists(temp_file):
                os.remove(temp_file)
            return False
            
    except subprocess.TimeoutExpired:
        print(f"❌ ffmpeg timed out")
        if os.path.exists(backup_file):
            os.remove(video_file)
            shutil.copy2(backup_file, video_file)
        if os.path.exists(temp_file):
            os.remove(temp_file)
        return False
    except Exception as e:
        print(f"❌ Error: {str(e)}")
        if os.path.exists(backup_file):
            os.remove(video_file)
            shutil.copy2(backup_file, video_file)
        if os.path.exists(temp_file):
            os.remove(temp_file)
        return False


def improve_video_quality(video_file):
    """
    Re-encode video with better quality
    WARNING: This takes longer and creates a larger file
    """
    if not os.path.exists(video_file):
        print(f"❌ File not found: {video_file}")
        return False
    
    if shutil.which("ffmpeg") is None:
        print("❌ ffmpeg is not installed")
        return False
    
    print(f"🎥 Re-encoding video with better quality: {video_file}")
    print("   (This may take a few minutes)")
    
    temp_file = video_file + ".improved.mp4"
    backup_file = video_file + ".backup_original"
    
    # Create backup
    shutil.copy2(video_file, backup_file)
    
    try:
        cmd = [
            "ffmpeg",
            "-i", video_file,
            "-c:v", "libx264",  # Use H.264 codec
            "-preset", "medium",  # Quality/speed tradeoff
            "-crf", "18",  # Quality (0=lossless, 51=worst, 18=good balance)
            "-c:a", "aac",  # Audio codec
            "-b:a", "128k",  # Audio bitrate
            "-y",
            temp_file
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        
        if result.returncode == 0:
            # Check if new file is better
            orig_size = os.path.getsize(video_file)
            new_size = os.path.getsize(temp_file)
            
            print(f"\n   Original size: {orig_size:,} bytes")
            print(f"   Improved size: {new_size:,} bytes")
            print(f"   Change: {((new_size - orig_size) / orig_size * 100):+.1f}%")
            
            # Replace original
            os.remove(video_file)
            os.rename(temp_file, video_file)
            
            print(f"✅ Video quality improved: {video_file}")
            print(f"   Backup saved: {backup_file}")
            return True
        else:
            print(f"❌ ffmpeg error: {result.stderr[:300]}")
            if os.path.exists(temp_file):
                os.remove(temp_file)
            return False
            
    except Exception as e:
        print(f"❌ Error: {str(e)}")
        if os.path.exists(temp_file):
            os.remove(temp_file)
        return False


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Video File Fixer - Fixes playback speed and quality issues")
        print("\nUsage:")
        print("  python fix_video.py <video_file> [--quality]")
        print("\nOptions:")
        print("  <video_file>  - Path to MP4 video file")
        print("  --quality     - Also re-encode with better quality (slower)")
        print("\nExample:")
        print("  python fix_video.py Backend/uploads/videos/video_exam2_candidate1000_20260320_103627.mp4")
        print("  python fix_video.py Backend/uploads/videos/video_exam2_candidate1000_20260320_103627.mp4 --quality")
        sys.exit(1)
    
    video_file = sys.argv[1]
    improve_quality = "--quality" in sys.argv
    
    print("=" * 70)
    print("VIDEO FILE FIXER")
    print("=" * 70)
    
    # Fix playback speed first
    if not fix_video_playback_speed(video_file):
        print("\n⚠️ Playback speed fix failed, skipping quality improvement")
        sys.exit(1)
    
    # Optionally improve quality
    if improve_quality:
        print("\n" + "=" * 70)
        improve_video_quality(video_file)
    
    print("\n" + "=" * 70)
    print("Done! Video file has been fixed.")
    print("Try playing it in VLC media player now.")
