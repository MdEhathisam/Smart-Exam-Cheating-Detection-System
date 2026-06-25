#!/usr/bin/env python3
import os
from app_improved import create_app

app = create_app()
with app.app_context():
    from database_improved import DatabaseConnection
    
    result = DatabaseConnection.execute_query('SELECT id, video_filename, duration_seconds, file_size FROM recorded_videos ORDER BY id')
    print('\nVIDEO DURATIONS IN DATABASE:')
    print('=' * 80)
    print(f"{'ID':<4} {'Filename':<50} {'Duration':<12} {'Size':<12}")
    print('-' * 80)
    if result:
        for video in result:
            vid_id = video.get('id')
            filename = video.get('video_filename', '').split('_')[-1] if video.get('video_filename') else '?'
            duration = video.get('duration_seconds', 0)
            size = video.get('file_size', 0)
            print(f"{vid_id:<4} ...{filename:<47} {duration}s{'':<8} {size/1024:.1f}KB")
    print('=' * 80)
