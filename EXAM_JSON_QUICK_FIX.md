# Quick Fix: Permanently Publish exam.json to Both Users

## Problem Recap
- exam.json uploaded to Admin Dashboard ✓ (visible in admin)
- Questions NOT showing for users ✗

## Solution (3 Steps)

### Step 1: Get Admin Token
Login to admin dashboard. Token appears in browser console or API response.

### Step 2: Get Question Bank ID
After uploading exam.json:
```
GET /api/admin/question-banks
```
Find the entry with your exam.json - note the `id`

### Step 3: Publish to Both Users

**Using PowerShell (Windows):**
```powershell
$token = "your_admin_token_here"
$questionBankId = 1  # Replace with actual ID
$userIds = @(1, 2)

$body = @{
    publish_to = "all_user_exams"
    user_ids = $userIds
} | ConvertTo-Json

$response = Invoke-WebRequest `
  -Uri "http://localhost:5000/api/admin/question-banks/$questionBankId/publish-to-exams" `
  -Method POST `
  -Headers @{
      "Authorization" = "Bearer $token"
      "Content-Type" = "application/json"
  } `
  -Body $body

Write-Host "Response:"
$response.Content | ConvertFrom-Json | ConvertTo-Json -Depth 10
```

**Using cURL (any OS):**
```bash
curl -X POST "http://localhost:5000/api/admin/question-banks/1/publish-to-exams" \
  -H "Authorization: Bearer YOUR_ADMIN_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "publish_to": "all_user_exams",
    "user_ids": [1, 2]
  }'
```

**Using Postman:**
1. Create POST request to: `http://localhost:5000/api/admin/question-banks/1/publish-to-exams`
2. Headers:
   - `Authorization: Bearer YOUR_TOKEN`
   - `Content-Type: application/json`
3. Body (raw JSON):
```json
{
  "publish_to": "all_user_exams",
  "user_ids": [1, 2]
}
```

## Verification

### Check if questions were published:
```
GET /api/admin/exams/with-no-questions?user_ids=1,2
```

Should return empty list (0 exams without questions)

### Student login and verify:
- Login as: `student@secd.com` / `student123`
- Navigate to exam page
- **Questions should now be visible** ✓

## That's It!

The exam.json questions are now **permanently stored** in both users' exams and will persist across:
- Page refreshes ✓
- App restarts ✓
- Multiple attempts ✓

## Alternative: If You Know Specific Exam IDs

If you know the exact exam IDs (not just user IDs):
```json
POST /api/admin/question-banks/{id}/publish-to-exams

{
  "publish_to": "specific_exams",
  "exam_ids": [1, 2, 3, 4]
}
```

## Alternative: If Issues Persist

Check which exams belong to your users:
```
GET /api/admin/exams/manage
```

Find exams with:
- `"user_id": 1` → belongs to student@secd.com
- `"user_id": 2` → belongs to user@test.com

Then use "specific_exams" method with those exam IDs.

---

**See [EXAM_JSON_PERMANENT_FIX.md](./EXAM_JSON_PERMANENT_FIX.md) for detailed information**
