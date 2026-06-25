#!/usr/bin/env python3
import os
import sys
from app_improved import create_app

app = create_app()
with app.app_context():
    from database_improved import DatabaseConnection
    
    print("=" * 60)
    print("DATABASE VIDEOS CHECK")
    print("=" * 60)
    
    # Check database videos
    try:
        result = DatabaseConnection.execute_query('SELECT id, video_filename, status, file_path, created_at FROM recorded_videos ORDER BY created_at DESC')
        print(f'\nTotal videos in database: {len(result) if result else 0}')
        if result:
            for video in result[:10]:
                print(f'\n  ID: {video.get("id")}')
                print(f'  File: {video.get("video_filename")}')
                print(f'  Status: {video.get("status")}')
                print(f'  Path: {video.get("file_path")}')
                print(f'  Created: {video.get("created_at")}')
        else:
            print('  No videos in database')
    except Exception as e:
        print(f'  Error querying database: {e}')
    
    # Check filesystem videos
    videos_dir = os.path.join(os.getcwd(), 'uploads', 'videos')
    print(f'\n\nFILESYSTEM VIDEOS')
    print("=" * 60)
    print(f'Directory: {videos_dir}')
    if os.path.exists(videos_dir):
        files = os.listdir(videos_dir)
        print(f'Total files: {len(files)}')
        for f in sorted(files):
            full_path = os.path.join(videos_dir, f)
            size = os.path.getsize(full_path)
            print(f'  {f} ({size:,} bytes)')
    else:
        print('  Directory does not exist!')
    
    print("\n" + "=" * 60)
