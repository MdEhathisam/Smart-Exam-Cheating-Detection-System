"""
Video Download Troubleshooting Script
Tests if video files exist and are accessible for download
Run: python test_download.py
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def main():
    print("\n" + "="*70)
    print("  VIDEO DOWNLOAD DIAGNOSTIC")
    print("="*70 + "\n")
    
    # Check videos directory
    video_dir = os.path.join(os.path.dirname(__file__), "uploads", "videos")
    print(f"Checking video directory: {video_dir}\n")
    
    if not os.path.exists(video_dir):
        print(f"[ERROR] Videos directory does not exist!")
        print(f"        Please create: {video_dir}")
        return False
    
    print(f"[OK] Videos directory exists\n")
    
    # List all videos
    try:
        videos = [f for f in os.listdir(video_dir) if f.endswith(('.mp4', '.webm'))]
        print(f"Found {len(videos)} video file(s):\n")
        
        if len(videos) == 0:
            print("[WARNING] No mp4 or webm files found")
            print("          Videos directory might be empty\n")
            return True
        
        # Check each video
        all_accessible = True
        for filename in videos:
            filepath = os.path.join(video_dir, filename)
            file_size = os.path.getsize(filepath)
            is_readable = os.access(filepath, os.R_OK)
            
            status = "[OK]" if is_readable else "[ERROR]"
            print(f"{status} {filename}")
            print(f"     Size: {file_size:,} bytes")
            print(f"     Readable: {'Yes' if is_readable else 'No'}")
            print(f"     Path: {filepath}\n")
            
            if not is_readable:
                all_accessible = False
        
        if not all_accessible:
            print("[ERROR] Some files are not readable!")
            print("        Check file permissions\n")
            return False
        
        print("[SUCCESS] All video files are accessible and can be downloaded\n")
        return True
        
    except Exception as e:
        print(f"[ERROR] Failed to list videos: {str(e)}\n")
        return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
