#!/usr/bin/env python3
"""
Recovery script to add all existing videos to the database
"""
import os
import sys
import re
from app_improved import create_app

def recover_videos():
    app = create_app()
    with app.app_context():
        from database_improved import DatabaseConnection
        
        print("=" * 70)
        print("RECOVERY: Adding existing videos to database")
        print("=" * 70)
        
        videos_dir = os.path.join(os.getcwd(), 'uploads', 'videos')
        existing_files = os.listdir(videos_dir)
        
        # Get files already in database
        db_videos = DatabaseConnection.execute_query('SELECT video_filename FROM recorded_videos')
        db_filenames = {v.get('video_filename') for v in db_videos} if db_videos else set()
        
        added_count = 0
        for filename in existing_files:
            if filename in db_filenames:
                continue
            
            full_path = os.path.join(videos_dir, filename)
            file_size = os.path.getsize(full_path)
            
            # Parse filename: video_exam{exam_id}_candidate{candidate_id}_{timestamp}.mp4
            match = re.match(r'video_exam(\d+)_candidate(\d+)_', filename)
            if not match:
                print(f"  ⚠️ Could not parse filename: {filename}")
                continue
            
            exam_id = int(match.group(1))
            candidate_id = int(match.group(2))
            
            # Get candidate email
            user = DatabaseConnection.execute_query(
                'SELECT email FROM users WHERE id=%s',
                (candidate_id,),
                fetch_one=True
            )
            candidate_email = user.get('email') if user else f'candidate_{candidate_id}'
            
            # Insert into database with best-guess metadata
            try:
                query = """
                INSERT INTO recorded_videos 
                (exam_id, candidate_id, video_filename, file_path, file_size, 
                 duration_seconds, frame_count, fps, width, height, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """
                
                params = (
                    exam_id,
                    candidate_id,
                    filename,
                    full_path,
                    file_size,
                    0,  # Unknown duration
                    0,  # Unknown frame count
                    30,  # Assume 30 fps
                    640,  # Assume standard width
                    360,  # Assume standard height
                    "completed"
                )
                
                DatabaseConnection.execute_update(query, params)
                added_count += 1
                print(f"  ✓ Added: {filename} ({candidate_email})")
                
            except Exception as e:
                print(f"  ❌ Failed to add {filename}: {e}")
        
        print(f"\n✅ Recovery complete: {added_count} videos added to database")
        
        # Verify
        result = DatabaseConnection.execute_query('SELECT COUNT(*) as count FROM recorded_videos')
        if result:
            total = result[0].get('count', 0) if isinstance(result, list) else result.get('count', 0)
            print(f"   Total videos in database: {total}")

if __name__ == "__main__":
    recover_videos()
