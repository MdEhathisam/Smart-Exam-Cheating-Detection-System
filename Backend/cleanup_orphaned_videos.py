"""
Cleanup Orphaned Database Video Records
Finds database entries for videos that no longer exist on disk
and provides options to remove them
Run: python cleanup_orphaned_videos.py
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from database_improved import DatabaseConnection

def main():
    print("\n" + "="*70)
    print("  ORPHANED VIDEO CLEANUP UTILITY")
    print("="*70 + "\n")
    
    video_dir = os.path.join(os.path.dirname(__file__), "uploads", "videos")
    print(f"Checking videos directory: {video_dir}\n")
    
    if not os.path.exists(video_dir):
        print("[ERROR] Videos directory does not exist\n")
        return False
    
    try:
        print("[1/3] Querying database for all videos...\n")
        
        query = """
        SELECT id, exam_id, candidate_id, video_filename, file_path, file_size, 
               status, created_at 
        FROM recorded_videos 
        ORDER BY id DESC
        """
        
        results = DatabaseConnection.execute_query(query)
        
        if not results:
            print("[INFO] No videos found in database\n")
            return True
        
        print(f"Found {len(results)} database records\n")
        
        # Find orphaned records
        print("[2/3] Checking which videos are missing from disk...\n")
        
        orphaned = []
        found = 0
        
        for video in results:
            video_id = video.get('id')
            file_path = video.get('file_path')
            filename = video.get('video_filename')
            
            if file_path and os.path.exists(file_path) and os.path.isfile(file_path):
                found += 1
            else:
                orphaned.append({
                    'id': video_id,
                    'filename': filename,
                    'path': file_path,
                    'created_at': video.get('created_at')
                })
        
        print(f"Files found on disk: {found}")
        print(f"Orphaned (missing files): {len(orphaned)}\n")
        
        if orphaned:
            print("[3/3] Orphaned database records:\n")
            for i, record in enumerate(orphaned, 1):
                print(f"{i}. Video ID: {record['id']}")
                print(f"   Name: {record['filename']}")
                print(f"   Path: {record['path']}")
                print(f"   Created: {record['created_at']}\n")
            
            # Ask user what to do
            print("="*70)
            print("Options:")
            print("  1) Delete all orphaned records from database")
            print("  2) Delete specific orphaned record (enter ID)")
            print("  3) Do nothing")
            print("="*70 + "\n")
            
            choice = input("Choose option (1-3): ").strip()
            
            if choice == "1":
                print(f"\nDeleting {len(orphaned)} orphaned records...\n")
                deleted = 0
                for record in orphaned:
                    try:
                        delete_query = "DELETE FROM recorded_videos WHERE id=%s"
                        DatabaseConnection.execute_update(delete_query, (record['id'],))
                        print(f"[OK] Deleted: {record['filename']} (ID: {record['id']})")
                        deleted += 1
                    except Exception as e:
                        print(f"[ERROR] Failed to delete ID {record['id']}: {str(e)}")
                
                print(f"\n✓ Successfully deleted {deleted} orphaned record(s)\n")
                
            elif choice == "2":
                video_id = input("Enter video ID to delete: ").strip()
                try:
                    video_id = int(video_id)
                    record = next((r for r in orphaned if r['id'] == video_id), None)
                    
                    if record:
                        confirm = input(f"Delete '{record['filename']}'? (yes/no): ").strip().lower()
                        if confirm == 'yes':
                            delete_query = "DELETE FROM recorded_videos WHERE id=%s"
                            DatabaseConnection.execute_update(delete_query, (video_id,))
                            print(f"\n✓ Deleted: {record['filename']}\n")
                        else:
                            print("\nCancelled\n")
                    else:
                        print(f"\n[ERROR] Video ID {video_id} not found in orphaned list\n")
                except ValueError:
                    print("\n[ERROR] Invalid video ID\n")
            else:
                print("No action taken\n")
        else:
            print("✓ No orphaned records found - all database entries have files\n")
        
        return True
        
    except Exception as e:
        print(f"[ERROR] {str(e)}\n")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
