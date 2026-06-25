#!/usr/bin/env python3
import os
from app_improved import create_app

app = create_app()
with app.app_context():
    from database_improved import DatabaseConnection
    
    result = DatabaseConnection.execute_query('SELECT id, exam_id, candidate_id, video_filename, status FROM recorded_videos ORDER BY created_at DESC LIMIT 20')
    print('VIDEOS IN DATABASE:')
    print(f'Total: {len(result) if result else 0}\n')
    if result:
        for video in result:
            print(f"  ID {video.get('id')}: {video.get('video_filename')} (exam={video.get('exam_id')}, cand={video.get('candidate_id')}, status={video.get('status')})")
