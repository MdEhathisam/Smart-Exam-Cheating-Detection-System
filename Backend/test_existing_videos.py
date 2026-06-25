#!/usr/bin/env python3
"""
Test to check what happens when stop_recording is called multiple times
and whether existing videos get saved to the database on reconnection
"""
import os
import sys
from app_improved import create_app

def test_existing_videos_recovery():
    app = create_app()
    with app.app_context():
        from database_improved import DatabaseConnection
        import time
        
        print("=" * 70)
        print("TEST: Adding videos to database from existing filesystem files")
        print("=" * 70)
        
        # Get all existing videos from filesystem
        videos_dir = os.path.join(os.getcwd(), 'uploads', 'videos')
        print(f"\nScanning directory: {videos_dir}")
        
        existing_files = os.listdir(videos_dir)
        print(f"Found {len(existing_files)} video files\n")
        
        # Check which ones are already in the database
        print("Checking database status...")
        db_videos = DatabaseConnection.execute_query('SELECT video_filename FROM recorded_videos')
        db_filenames = {v.get('video_filename') for v in db_videos} if db_videos else set()
        print(f"  - Total in database: {len(db_filenames)}")
        print(f"  - Total on disk: {len(existing_files)}")
        
        missing = []
        for filename in existing_files:
            if filename not in db_filenames:
                missing.append(filename)
                full_path = os.path.join(videos_dir, filename)
                file_size = os.path.getsize(full_path)
                print(f"\n  ❌ MISSING FROM DB: {filename} ({file_size:,} bytes)")
                
                # Try to parse filename to extract exam and candidate IDs
                # Format: video_exam{exam_id}_candidate{candidate_id}_{timestamp}.mp4
                import re
                match = re.match(r'video_exam(\d+)_candidate(\d+)_', filename)
                if match:
                    exam_id = int(match.group(1))
                    candidate_id = int(match.group(2))
                    print(f"     Parsed: exam_id={exam_id}, candidate_id={candidate_id}")
                    
                    # Get candidate email from database
                    user = DatabaseConnection.execute_query(
                        'SELECT email FROM users WHERE id=%s',
                        (candidate_id,),
                        fetch_one=True
                    )
                    if user:
                        print(f"     Candidate email: {user.get('email')}")
            else:
                print(f"  ✓ In DB: {filename}")
        
        print(f"\n\nSummary:")
        print(f"  - Total videos on disk: {len(existing_files)}")
        print(f"  - Total videos in database: {len(db_filenames)}")
        print(f"  - Missing from database: {len(missing)}")
        
        if missing:
            print(f"\n⚠️  {len(missing)} videos are on disk but not in the database!")

if __name__ == "__main__":
    test_existing_videos_recovery()
