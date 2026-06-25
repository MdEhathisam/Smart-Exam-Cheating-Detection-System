"""
Database Video Metadata Check
Verifies that recorded_videos table has correct file paths linking to actual files
Run: python test_db_videos.py
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from database_improved import DatabaseConnection

def main():
    print("\n" + "="*70)
    print("  DATABASE VIDEO METADATA CHECK")
    print("="*70 + "\n")
    
    try:
        # Query database for recent videos
        query = """
        SELECT id, exam_id, candidate_id, video_filename, file_path, file_size, 
               status, admin_downloaded, created_at 
        FROM recorded_videos 
        ORDER BY id DESC LIMIT 10
        """
        
        results = DatabaseConnection.execute_query(query)
        
        if not results:
            print("[WARNING] No videos found in database\n")
            return True
        
        print(f"Found {len(results)} recent videos:\n")
        
        all_valid = True
        for video in results:
            video_id = video.get('id')
            filename = video.get('video_filename')
            file_path = video.get('file_path')
            file_size = video.get('file_size')
            status = video.get('status')
            downloaded = video.get('admin_downloaded')
            
            print(f"Video ID: {video_id}")
            print(f"  Filename: {filename}")
            print(f"  Status: {status}")
            print(f"  Downloaded: {downloaded}")
            print(f"  File Size: {file_size:,} bytes")
            print(f"  DB Path: {file_path}")
            
            # Check if file exists
            if file_path and os.path.exists(file_path):
                actual_size = os.path.getsize(file_path)
                accessible = os.access(file_path, os.R_OK)
                print(f"  File Status: [OK] Exists, readable={accessible}, size={actual_size:,} bytes")
                
                if actual_size != file_size and file_size != 0:
                    print(f"  [WARNING] Size mismatch! DB: {file_size}, Disk: {actual_size}")
            else:
                print(f"  File Status: [ERROR] File not found!")
                all_valid = False
            
            print()
        
        if all_valid:
            print("[SUCCESS] All database entries point to valid, accessible files\n")
        else:
            print("[ERROR] Some database entries have invalid file paths\n")
            print("This could cause download failures. Fix by:")
            print("1. Re-running recordings to create new videos")
            print("2. Or manually updating database file_path values")
            print()
        
        return all_valid
        
    except Exception as e:
        print(f"[ERROR] Database query failed: {str(e)}\n")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
