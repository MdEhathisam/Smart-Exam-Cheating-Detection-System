# Database Cleanup Guide

## Overview
The database cleanup system helps manage orphaned video records (database entries where the video file has been manually deleted from disk).

## When You Need Cleanup
- After manually deleting video files from the `Backend/uploads/videos/` folder
- When you see "Video file not found on disk" errors in the admin dashboard
- When the database has stale records that no longer correspond to files on disk

## Usage Options

### Option 1: Admin Dashboard Cleanup (Easiest)

1. Open Admin Dashboard in your browser
2. Click the **"🗑️ Database Cleanup"** tab
3. Click **"🔄 Scan for Orphaned"** to find all orphaned records
4. Review the list showing:
   - Total videos in database
   - Accessible videos (files exist on disk)
   - Orphaned videos (files missing)

#### Delete Orphaned Records
- **Individual Selection**: Click checkboxes next to specific records, then click "Delete Selected"
- **Delete All**: Click "⚠️ Delete All X Orphaned" to remove all orphaned records at once
- **Confirm**: Always confirm the deletion (this action cannot be undone)

### Option 2: Command-Line Cleanup Script

Run the interactive cleanup utility:

```bash
cd Backend
python cleanup_orphaned_videos.py
```

This script will:
1. Query the database for all recorded videos
2. Check which files exist on disk
3. Display list of orphaned records
4. Provide an interactive menu to:
   - Delete all orphaned records
   - Delete specific orphaned records
   - Do nothing (exit)

### Option 3: API Endpoints (For Automation)

#### List Orphaned Records
```bash
GET /api/admin/cleanup/orphaned-records
Headers: Authorization: Bearer {admin_token}

Response:
{
  "total_videos": 50,
  "accessible_count": 48,
  "orphaned_count": 2,
  "orphaned_records": [
    {
      "id": 12345,
      "exam_id": 5,
      "candidate_id": 203,
      "video_filename": "exam_video_203_20240115.mp4",
      "file_path": "/path/to/videos/exam_video_203_20240115.mp4",
      "created_at": "2024-01-15 10:30:00",
      "file_size_mb": 245.5,
      "status": "completed",
      "reason": "File deleted from disk"
    }
  ]
}
```

#### Delete Orphaned Records
```bash
POST /api/admin/cleanup/orphaned-records/delete
Headers: Authorization: Bearer {admin_token}
Body: {
  "video_ids": [12345, 12346],  // Or "all" to delete all orphaned
  "reason": "Manual cleanup"  // Optional
}

Response:
{
  "deleted_count": 2,
  "failed_count": 0,
  "failed_ids": [],
  "reason": "Manual cleanup"
}
```

## Understanding the Summary Stats

- **Total Videos**: All recorded videos in the database
- **Accessible**: Videos with files present on disk (healthy)
- **Orphaned**: Videos missing their files on disk (need cleanup)

## Important Notes

⚠️ **Warning**: Deleting a record is permanent and cannot be undone.

✓ **Safe**: Deleting a database record only removes the database entry. It does NOT delete the file if it still exists.

✓ **No Side Effects**: Removing orphaned records has no impact on:
- Other videos
- Exam data
- Candidate scores
- System functionality

## Troubleshooting

### "Download failed: Video file not found on disk"
This means the database has a record but the file was deleted. Use cleanup to remove the orphaned record.

### "Permission denied" error in cleanup
Ensure the backend process has database connections available. Restart the backend if needed.

### API returns 404 "Video file not found on disk"
After seeing this error in dashboard, use the cleanup tool to remove the orphaned record.

## Best Practices

1. **Regular Cleanup**: Run cleanup weekly if you regularly delete videos
2. **Before Backup**: Clean up orphaned records before backing up the database
3. **After Migration**: Run cleanup after moving files between directories
4. **Monitoring**: Check the cleanup summary periodically for orphaned count
5. **Confirmation**: Always confirm deletions - use the compact/detailed view to verify records first

## Data Architecture

```
Database (recorded_videos table)
├── id (primary key)
├── exam_id (foreign key)
├── candidate_id (foreign key)
├── file_path (path to MP4 file)
├── video_filename (display name)
├── created_at (timestamp)
├── admin_downloaded (boolean)
└── status ('completed', 'archived', etc)

Filesystem
└── Backend/uploads/videos/
    ├── exam_video_123.mp4  ✓ File exists (accessible)
    ├── exam_video_124.mp4  ✓ File exists (accessible)
    └── exam_video_125.mp4  ✗ File deleted (orphaned in DB)
```

## Related Features

- **Download Videos**: Use "Videos" tab to download accessible videos
- **View Video Info**: Check file size, creation date, download status
- **Monitor Health**: Database Cleanup tab shows overall video storage health

## Support

If you encounter issues:
1. Check backend logs: `Backend/logs/`
2. Verify database connection running
3. Ensure MySQL service is running
4. Check file permissions on videos folder

## Example Workflow

1. Manually delete some video files from `Backend/uploads/videos/`
2. Try downloading that video from admin dashboard → Get "File not found" error
3. Open Admin Dashboard → "Database Cleanup" tab
4. Click "Scan for Orphaned" → See count of orphaned records
5. Review the list to confirm
6. Click "Delete All X Orphaned" → Confirm → Done
7. Download should now work for remaining videos

