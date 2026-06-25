# PowerShell Script to Publish exam.json to Both Users
# Run this from PowerShell on Windows

# Configuration
$apiBase = "http://localhost:5000/api"
$adminToken = Read-Host "Enter your Admin Token"
$questionBankId = Read-Host "Enter Question Bank ID (from admin dashboard)"

# Both users' IDs
$usersToPublish = @(1, 2)

Write-Host "`n========================================" -ForegroundColor Cyan
Write-Host "Publishing exam.json Questions to Users" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan

Write-Host "`nConfiguration:" -ForegroundColor Yellow
Write-Host "- API Base: $apiBase"
Write-Host "- Question Bank ID: $questionBankId"
Write-Host "- Target User IDs: $($usersToPublish -join ', ')"

# Step 1: Verify question bank exists
Write-Host "`n[1/3] Verifying question bank exists..." -ForegroundColor Blue
try {
    $headers = @{
        "Authorization" = "Bearer $adminToken"
        "Content-Type" = "application/json"
    }
    
    $qbResponse = Invoke-WebRequest `
        -Uri "$apiBase/admin/question-banks" `
        -Method GET `
        -Headers $headers
    
    $qbData = $qbResponse.Content | ConvertFrom-Json
    $qb = $qbData.question_banks | Where-Object { $_.id -eq [int]$questionBankId }
    
    if ($qb) {
        Write-Host "✓ Found question bank: $($qb.name)" -ForegroundColor Green
        Write-Host "  - Filename: $($qb.original_filename)"
        Write-Host "  - File Size: $($qb.file_size) bytes"
    } else {
        Write-Host "✗ Question bank not found!" -ForegroundColor Red
        Write-Host "Available question banks:" -ForegroundColor Yellow
        $qbData.question_banks | ForEach-Object {
            Write-Host "  - ID: $($_.id), Name: $($_.name)"
        }
        exit 1
    }
} catch {
    Write-Host "✗ Error checking question bank: $_" -ForegroundColor Red
    exit 1
}

# Step 2: Check which exams exist for the users
Write-Host "`n[2/3] Checking existing exams for users..." -ForegroundColor Blue
try {
    $examsResponse = Invoke-WebRequest `
        -Uri "$apiBase/admin/exams/manage" `
        -Method GET `
        -Headers $headers
    
    $examsData = $examsResponse.Content | ConvertFrom-Json
    $targetExams = $examsData.exams | Where-Object { $_.user_id -in $usersToPublish }
    
    if ($targetExams) {
        Write-Host "✓ Found $($targetExams.Count) exams for target users:" -ForegroundColor Green
        $targetExams | ForEach-Object {
            $userName = if ($_.user_id -eq 1) { "User 1" } else { "User 2" }
            Write-Host "  - Exam ID: $($_.id), Name: $($_.exam_name), User: $userName"
        }
    } else {
        Write-Host "✗ No exams found for target users!" -ForegroundColor Red
        exit 1
    }
} catch {
    Write-Host "✗ Error checking exams: $_" -ForegroundColor Red
    exit 1
}

# Step 3: Publish questions
Write-Host "`n[3/3] Publishing questions to user exams..." -ForegroundColor Blue

$publishBody = @{
    publish_to = "all_user_exams"
    user_ids = $usersToPublish
} | ConvertTo-Json

try {
    $publishResponse = Invoke-WebRequest `
        -Uri "$apiBase/admin/question-banks/$questionBankId/publish-to-exams" `
        -Method POST `
        -Headers $headers `
        -Body $publishBody
    
    $publishData = $publishResponse.Content | ConvertFrom-Json
    
    if ($publishResponse.StatusCode -eq 200) {
        Write-Host "✓ Questions published successfully!" -ForegroundColor Green
        Write-Host "`nPublishing Results:" -ForegroundColor Yellow
        Write-Host "  - Total Questions Published: $($publishData.result.published)"
        Write-Host "  - Target Exams: $($publishData.result.exams -join ', ')"
        Write-Host "  - Total Exams: $($publishData.result.total_exams)"
        Write-Host "  - Successful: $($publishData.result.successful_exams)"
    } else {
        Write-Host "✗ Unexpected response code: $($publishResponse.StatusCode)" -ForegroundColor Red
        Write-Host $publishData
        exit 1
    }
} catch {
    Write-Host "✗ Error publishing questions: $_" -ForegroundColor Red
    if ($_.Exception.Response) {
        $errorResponse = $_.Exception.Response.Content | ConvertFrom-Json -ErrorAction SilentlyContinue
        Write-Host "Error Message: $($errorResponse.error)" -ForegroundColor Red
    }
    exit 1
}

# Verification
Write-Host "`n[4/4] Verifying publication..." -ForegroundColor Blue
try {
    $userIdsParam = ($usersToPublish -join ",")
    $verifyResponse = Invoke-WebRequest `
        -Uri "$apiBase/admin/exams/with-no-questions?user_ids=$userIdsParam" `
        -Method GET `
        -Headers $headers
    
    $verifyData = $verifyResponse.Content | ConvertFrom-Json
    
    if ($verifyData.count -eq 0) {
        Write-Host "✓ Verification successful! All target exams now have questions." -ForegroundColor Green
    } else {
        Write-Host "⚠ Warning: Some exams may still be without questions:" -ForegroundColor Yellow
        $verifyData.exams | ForEach-Object {
            Write-Host "  - Exam ID: $($_.id) ($($_.exam_name))"
        }
    }
} catch {
    Write-Host "⚠ Could not verify (non-critical): $_" -ForegroundColor Yellow
}

Write-Host "`n========================================" -ForegroundColor Cyan
Write-Host "✓ Process Complete!" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Cyan

Write-Host "`nNext Steps:" -ForegroundColor Yellow
Write-Host "1. Have students log in to the exam"
Write-Host "2. They should now see the questions from exam.json"
Write-Host "3. Questions are permanently stored and will persist across restarts"

Write-Host "`nIf questions still don't appear:" -ForegroundColor Yellow
Write-Host "- Students should refresh the page (F5)"
Write-Host "- Clear browser cache if needed"
Write-Host "- Verify API is still running"
