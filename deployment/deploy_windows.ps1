# SECD Production Deployment Script for Windows
# PowerShell script to automate deployment on Windows servers

param(
    [string]$Action = "install",
    [string]$DomainName = "localhost",
    [string]$MysqlRootPassword = ""
)

$ErrorActionPreference = "Stop"

# Colors
function Write-Step {
    param([string]$Message)
    Write-Host "`n➜ $Message" -ForegroundColor Green
}

function Write-Warning {
    param([string]$Message)
    Write-Host "⚠ $Message" -ForegroundColor Yellow
}

function Write-ErrorMsg {
    param([string]$Message)
    Write-Host "✗ $Message" -ForegroundColor Red
}

# Configuration
$ProjectDir = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $ProjectDir "Backend"
$FrontendDir = Join-Path $ProjectDir "Frontend"
$Timestamp = Get-Date -Format "yyyyMMdd_HHmmss"

function Check-Requirements {
    Write-Step "Checking system requirements..."
    
    # Check Python
    try {
        $pythonVersion = python --version
        Write-Host "✓ Python installed: $pythonVersion"
    } catch {
        Write-ErrorMsg "Python 3 is not installed"
        exit 1
    }
    
    # Check Node.js
    try {
        $nodeVersion = node --version
        Write-Host "✓ Node.js installed: $nodeVersion"
    } catch {
        Write-ErrorMsg "Node.js is not installed"
        exit 1
    }
    
    # Check MySQL
    $mysqlPath = "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe"
    if (Test-Path $mysqlPath) {
        Write-Host "✓ MySQL found"
    } else {
        Write-Warning "MySQL not found at default location"
    }
    
    Write-Host "✓ All requirements met"
}

function Setup-Database {
    Write-Step "Setting up MySQL database..."
    
    if (-not $MysqlRootPassword) {
        $securePassword = Read-Host "Enter MySQL root password" -AsSecureString
        $MysqlRootPassword = [Runtime.InteropServices.Marshal]::PtrToStringAuto(
            [Runtime.InteropServices.Marshal]::SecureStringToBSTR($securePassword)
        )
    }
    
    $mysqlPath = "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe"
    
    # Create database
    $createDbScript = @"
CREATE DATABASE IF NOT EXISTS secd_production CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS 'secd_user'@'localhost' IDENTIFIED BY 'SecurePassword123!';
GRANT ALL PRIVILEGES ON secd_production.* TO 'secd_user'@'localhost';
FLUSH PRIVILEGES;
"@
    
    $createDbScript | & $mysqlPath -u root -p"$MysqlRootPassword"
    
    # Import schema
    $schemaFile = Join-Path $BackendDir "schema.sql"
    Get-Content $schemaFile | & $mysqlPath -u root -p"$MysqlRootPassword" secd_production
    
    Write-Host "✓ Database setup complete"
}

function Configure-Environment {
    Write-Step "Configuring environment variables..."
    
    # Generate secure keys
    function New-SecureKey {
        $bytes = New-Object byte[] 32
        [Security.Cryptography.RNGCryptoServiceProvider]::Create().GetBytes($bytes)
        return [Convert]::ToBase64String($bytes)
    }
    
    $jwtSecret = New-SecureKey
    $secretKey = New-SecureKey
    $fileEncryptionKey = New-SecureKey
    $desktopAgentSecret = New-SecureKey
    
    # Copy and update .env file
    $envProductionFile = Join-Path $BackendDir ".env.production"
    $envFile = Join-Path $BackendDir ".env"
    
    $envContent = Get-Content $envProductionFile -Raw
    $envContent = $envContent -replace "CHANGE_THIS_TO_CRYPTOGRAPHICALLY_RANDOM_SECRET_KEY_xyz123", $jwtSecret
    $envContent = $envContent -replace "CHANGE_THIS_TO_ANOTHER_RANDOM_SECRET_KEY_abc456", $secretKey
    $envContent = $envContent -replace "CHANGE_THIS_TO_32_BYTE_ENCRYPTION_KEY_789def", $fileEncryptionKey
    $envContent = $envContent -replace "CHANGE_THIS_AGENT_SECRET_ghi012", $desktopAgentSecret
    $envContent = $envContent -replace "localhost", $DomainName
    
    Set-Content -Path $envFile -Value $envContent
    
    # Frontend environment
    $frontendEnv = @"
VITE_API_URL=http://${DomainName}:5000/api
VITE_SOCKET_URL=http://${DomainName}:5000
"@
    
    Set-Content -Path (Join-Path $FrontendDir ".env.production") -Value $frontendEnv
    
    Write-Host "✓ Environment configured"
}

function Install-Dependencies {
    Write-Step "Installing dependencies..."
    
    # Backend dependencies
    Push-Location $BackendDir
    python -m pip install -r requirements_updated.txt
    Pop-Location
    
    # Frontend dependencies
    Push-Location $FrontendDir
    npm ci --production
    Pop-Location
    
    Write-Host "✓ Dependencies installed"
}

function Build-Frontend {
    Write-Step "Building frontend for production..."
    
    Push-Location $FrontendDir
    npm run build
    Pop-Location
    
    Write-Host "✓ Frontend built successfully"
}

function Install-WindowsService {
    Write-Step "Setting up Windows Service..."
    
    # Install NSSM (Non-Sucking Service Manager) if not present
    $nssmPath = "C:\nssm\nssm.exe"
    if (-not (Test-Path $nssmPath)) {
        Write-Warning "NSSM not found. Please download from https://nssm.cc/download"
        Write-Warning "Extract to C:\nssm\ and run this script again"
        return
    }
    
    # Remove existing service if present
    & $nssmPath stop SECDBackend | Out-Null
    & $nssmPath remove SECDBackend confirm | Out-Null
    
    # Install service
    $pythonPath = (Get-Command python).Source
    $appPath = Join-Path $BackendDir "app.py"
    
    & $nssmPath install SECDBackend $pythonPath $appPath
    & $nssmPath set SECDBackend AppDirectory $BackendDir
    & $nssmPath set SECDBackend DisplayName "SECD Backend Service"
    & $nssmPath set SECDBackend Description "Smart Exam Cheating Detection Backend"
    & $nssmPath set SECDBackend Start SERVICE_AUTO_START
    
    Write-Host "✓ Windows Service configured"
}

function Setup-Firewall {
    Write-Step "Configuring Windows Firewall..."
    
    # Allow Flask port
    New-NetFirewallRule -DisplayName "SECD Backend" -Direction Inbound -LocalPort 5000 -Protocol TCP -Action Allow -ErrorAction SilentlyContinue
    
    # Allow Vite dev server (if needed)
    New-NetFirewallRule -DisplayName "SECD Frontend Dev" -Direction Inbound -LocalPort 5173 -Protocol TCP -Action Allow -ErrorAction SilentlyContinue
    
    Write-Host "✓ Firewall rules configured"
}

function Setup-Backup {
    Write-Step "Setting up automated backups..."
    
    $backupDir = "C:\Backups\SECD"
    if (-not (Test-Path $backupDir)) {
        New-Item -Path $backupDir -ItemType Directory | Out-Null
    }
    
    # Create backup script
    $backupScript = @'
$BackupDir = "C:\Backups\SECD"
$Timestamp = Get-Date -Format "yyyyMMdd_HHmmss"

# Backup database
$mysqlDump = "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqldump.exe"
& $mysqlDump -u secd_user -p secd_production | Out-File "$BackupDir\db_$Timestamp.sql"

# Compress
Compress-Archive -Path "$BackupDir\db_$Timestamp.sql" -DestinationPath "$BackupDir\db_$Timestamp.zip"
Remove-Item "$BackupDir\db_$Timestamp.sql"

# Backup uploads
$uploadsPath = Join-Path $PSScriptRoot "Backend\uploads"
Compress-Archive -Path $uploadsPath -DestinationPath "$BackupDir\uploads_$Timestamp.zip"

# Remove old backups (older than 30 days)
Get-ChildItem $BackupDir -Filter "*.zip" | Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-30) } | Remove-Item

Write-Host "Backup completed: $Timestamp"
'@
    
    $backupScriptPath = Join-Path $BackendDir "backup.ps1"
    Set-Content -Path $backupScriptPath -Value $backupScript
    
    # Schedule task (daily at 2 AM)
    $action = New-ScheduledTaskAction -Execute "PowerShell.exe" -Argument "-File `"$backupScriptPath`""
    $trigger = New-ScheduledTaskTrigger -Daily -At 2am
    $principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount
    
    Register-ScheduledTask -TaskName "SECD_Backup" -Action $action -Trigger $trigger -Principal $principal -Force | Out-Null
    
    Write-Host "✓ Backup scheduled"
}

function Start-Services {
    Write-Step "Starting services..."
    
    # Start MySQL if not running
    $mysqlService = Get-Service -Name "MySQL80" -ErrorAction SilentlyContinue
    if ($mysqlService -and $mysqlService.Status -ne "Running") {
        Start-Service -Name "MySQL80"
    }
    
    # Start backend service
    $nssmPath = "C:\nssm\nssm.exe"
    if (Test-Path $nssmPath) {
        & $nssmPath start SECDBackend
        Write-Host "✓ Backend service started"
    } else {
        Write-Warning "NSSM not found. Starting backend manually..."
        Start-Process python -ArgumentList (Join-Path $BackendDir "app.py") -WorkingDirectory $BackendDir
    }
}

function Print-Summary {
    Write-Host "`n============================================" -ForegroundColor Cyan
    Write-Host "  Deployment Complete!" -ForegroundColor Cyan
    Write-Host "============================================`n" -ForegroundColor Cyan
    
    Write-Host "Backend API: http://${DomainName}:5000"
    Write-Host "Frontend Dev: http://localhost:5173 (run 'npm run dev' in Frontend folder)"
    Write-Host ""
    Write-Host "Default Admin Credentials:"
    Write-Host "  Email: admin@secd.com"
    Write-Host "  Password: admin123"
    Write-Host ""
    Write-Host "⚠ IMPORTANT: Change default passwords immediately!" -ForegroundColor Yellow
    Write-Host ""
    Write-Host "Next steps:"
    Write-Host "  1. Change default admin password"
    Write-Host "  2. Configure SMS gateway for OTP"
    Write-Host "  3. Test all features in production"
    Write-Host "  4. Set up monitoring"
    Write-Host "  5. Review security checklist"
    Write-Host ""
}

# Main execution
function Main {
    Write-Host "============================================" -ForegroundColor Cyan
    Write-Host "  SECD Production Deployment (Windows)" -ForegroundColor Cyan
    Write-Host "============================================" -ForegroundColor Cyan
    
    Check-Requirements
    
    if ($Action -eq "install") {
        Setup-Database
        Configure-Environment
        Install-Dependencies
        Build-Frontend
        Install-WindowsService
        Setup-Firewall
        Setup-Backup
        Start-Services
        Print-Summary
    } elseif ($Action -eq "start") {
        Start-Services
    } elseif ($Action -eq "backup") {
        Setup-Backup
    } else {
        Write-ErrorMsg "Unknown action: $Action"
        Write-Host "Usage: .\deploy_windows.ps1 -Action [install|start|backup] -DomainName your.domain.com"
        exit 1
    }
}

# Run if not dot-sourced
if ($MyInvocation.InvocationName -ne '.') {
    Main
}
