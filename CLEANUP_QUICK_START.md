# Quick Start: Database Cleanup

## Start Using Cleanup in 30 Seconds

### 1. Open Admin Dashboard
```
http://localhost:5173
Login: admin credentials
```

### 2. Click "🗑️ Database Cleanup" Tab
Located in the navigation at the top of the admin dashboard.

### 3. Click "🔄 Scan for Orphaned"
Waits ~1 second to scan the database for orphaned records.

### 4. Review Results
- **Total Videos**: All videos in database
- **Accessible**: Videos with files on disk ✓
- **Orphaned**: Videos missing files ✗

### 5. Delete Orphaned Records

**Option A - Delete Selected:**
- Click checkboxes next to specific records
- Click "🗑️ Delete Selected (X)"
- Confirm deletion
- Done!

**Option B - Delete All:**
- Click "⚠️ Delete All X Orphaned"
- Confirm deletion
- Done!

---

## When to Use Cleanup

### After Manual File Deletion
```
1. Delete video file from Backend/uploads/videos/
2. Dashboard shows "Download failed: Video file not found"
3. Open Cleanup tab
4. Scan and delete orphaned record
5. Problem solved!
```

### Regular Maintenance
```
Weekly: Run cleanup after deleting test videos
Monthly: Check orphaned count to ensure health
Quarterly: Archive old completed exams
```

---

## Try It Now

### Simulate Orphaned Record (Testing)
```bash
# 1. List existing videos
cd Backend/uploads/videos
dir

# 2. Manually delete a video file
del exam_video_*.mp4

# 3. Open admin dashboard
# 4. Try to download deleted video → Error
# 5. Use Cleanup tab → Scan → Delete → Fixed!
```

---

## Features

✅ **Scan** - Automatically detects missing files  
✅ **Preview** - Shows detailed list with file info  
✅ **Select** - Choose specific or all records  
✅ **Delete** - Mark as archived (safe deletion)  
✅ **Summary** - Shows statistics and health

---

## Data Preserved

When you delete a record:
- ✓ Database entry archived (soft delete)
- ✓ Other videos unaffected
- ✓ Exam data unchanged
- ✓ Can potentially recover if needed

---

## Keyboard Shortcuts

| Shortcut | Action |
|----------|--------|
| Click header checkbox | Select/deselect all |
| Ctrl+Click rows | Multi-select (if supported) |

---

## What Gets Deleted?

**Before Cleanup:**
```
Database: ✓ Video record for exam_123
Disk: ✗ File missing (exam_123.mp4 deleted)
→ Download fails
```

**After Cleanup:**
```
Database: ✗ Video record archived (hidden)
Disk: ✗ File still not there
→ Download no longer attempts
→ Database clean
```

---

## API Usage

```bash
# Get list of orphaned records
curl -H "Authorization: Bearer {token}" \
  http://localhost:5000/api/admin/cleanup/orphaned-records

# Delete specific records
curl -X POST \
  -H "Authorization: Bearer {token}" \
  -H "Content-Type: application/json" \
  -d '{"video_ids": [123, 456]}' \
  http://localhost:5000/api/admin/cleanup/orphaned-records/delete
```

---

## Troubleshooting

**Q: Button disabled/grayed out**  
A: Backend not running. Start backend on `localhost:5000`

**Q: "Scanning..." never finishes**  
A: Database connection issue. Check MySQL status.

**Q: Can't see my video in the list**  
A: Video still has file on disk. Not orphaned.

**Q: Accidentally deleted something**  
A: Records are only marked as archived, not permanently deleted. Can be reversed.

---

## Dashboard Layout

```
┌─ Admin Dashboard ─────────────────────────────────┐
│ [Monitoring] [Reports] [...] [🗑️ Database Cleanup] │
├─────────────────────────────────────────────────────┤
│                                                    │
│  🗑️ Database Cleanup                              │
│  Manage orphaned video records                    │
│                                                    │
│  Statistics:                                       │
│  ┌──────────┬─────────┬──────────┐                │
│  │ Total: 50│ Ok: 48  │ Bad: 2   │                │
│  └──────────┴─────────┴──────────┘                │
│                                                    │
│  [🔄 Scan] [🗑️ Delete All 2] [📋 Detailed View]   │
│                                                    │
│  Orphaned Records (2):                            │
│  ┌──────────────────────────────────────────────┐ │
│  │ [✓] exam_123.mp4 • 2024-01-15 • 245MB       │ │
│  │ [✓] exam_456.mp4 • 2024-01-16 • 180MB       │ │
│  └──────────────────────────────────────────────┘ │
│                                                    │
│                           [Delete Selected (2)]   │
│                                                    │
└─────────────────────────────────────────────────────┘
```

---

## Next Steps

1. ✅ Cleanup orphaned records
2. ✅ Download remaining videos (should work now)
3. ✅ Set up regular maintenance schedule
4. ✅ Monitor database health via cleanup tab

Done! Your database is clean. 🎉

