#!/usr/bin/env bash
# Video Recording Feature - Deployment Checklist & Verification Script
# Run this script to verify installation and setup

set -e

echo "╔════════════════════════════════════════════════════════════════╗"
echo "║   Video Recording Feature - Deployment Verification Script    ║"
echo "╚════════════════════════════════════════════════════════════════╝"
echo ""

# Color codes
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Counters
PASSED=0
FAILED=0

# Helper function
check_item() {
    local name=$1
    local command=$2
    local description=${3:-"Check: $name"}
    
    echo -n "Checking: $description ... "
    
    if eval "$command" > /dev/null 2>&1; then
        echo -e "${GREEN}✓ PASS${NC}"
        ((PASSED++))
        return 0
    else
        echo -e "${RED}✗ FAIL${NC}"
        ((FAILED++))
        return 1
    fi
}

# Check Python and packages
echo "═══════════════════════════════════════════════════════════════"
echo "1. Checking Python Dependencies"
echo "═══════════════════════════════════════════════════════════════"

check_item "Python 3" "python3 --version" "Python 3 installed"
check_item "Flask" "python3 -c \"import flask\" 2>/dev/null" "Flask package"
check_item "Flask-SocketIO" "python3 -c \"import flask_socketio\" 2>/dev/null" "Flask-SocketIO package"
check_item "OpenCV" "python3 -c \"import cv2\" 2>/dev/null" "OpenCV (cv2) package"
check_item "NumPy" "python3 -c \"import numpy\" 2>/dev/null" "NumPy package"
check_item "PyJWT" "python3 -c \"import jwt\" 2>/dev/null" "PyJWT package"

echo ""

# Check directory structure
echo "═══════════════════════════════════════════════════════════════"
echo "2. Checking Directory Structure"
echo "═══════════════════════════════════════════════════════════════"

check_item "Backend folder" "test -d Backend" "Backend directory exists"
check_item "Frontend folder" "test -d Frontend" "Frontend directory exists"
check_item "Uploads folder" "test -d Backend/uploads" "Uploads directory exists"
check_item "Videos folder" "test -d Backend/uploads/videos" "Videos storage directory exists"
check_item "Video storage writable" "test -w Backend/uploads/videos" "Videos folder is writable"

echo ""

# Check new files
echo "═══════════════════════════════════════════════════════════════"
echo "3. Checking New/Modified Files"
echo "═══════════════════════════════════════════════════════════════"

check_item "video_recorder.py" "test -f Backend/utils/video_recorder.py" "Video recorder utility exists"
check_item "RecordingIndicator.jsx" "test -f Frontend/src/components/RecordingIndicator.jsx" "Recording indicator component exists"
check_item "RecordingIndicator.css" "test -f Frontend/src/styles/RecordingIndicator.css" "Recording indicator styling exists"
check_item "Updated schema.sql" "grep -q 'recorded_videos' Backend/schema.sql" "Schema includes recorded_videos table"
check_item "Updated socket_hub.py" "grep -q 'recording_manager' Backend/realtime/socket_hub.py" "Socket hub has recording logic"
check_item "Updated admin_routes.py" "grep -q '/videos/list' Backend/routes/admin_routes.py" "Admin routes include video endpoints"

echo ""

# Check documentation
echo "═══════════════════════════════════════════════════════════════"
echo "4. Checking Documentation"
echo "═══════════════════════════════════════════════════════════════"

check_item "Implementation Guide" "test -f VIDEO_RECORDING_GUIDE.md" "VIDEO_RECORDING_GUIDE.md exists"
check_item "Quick Reference" "test -f VIDEO_RECORDING_QUICK_REF.md" "VIDEO_RECORDING_QUICK_REF.md exists"
check_item "Implementation Complete" "test -f IMPLEMENTATION_COMPLETE.md" "IMPLEMENTATION_COMPLETE.md exists"

echo ""

# Check database (if connection available)
echo "═══════════════════════════════════════════════════════════════"
echo "5. Checking Database (Optional)"
echo "═══════════════════════════════════════════════════════════════"

if command -v mysql &> /dev/null; then
    echo "MySQL client found. Checking database..."
    
    # Try to check if table exists (requires DB access)
    check_item "recorded_videos table" \
        "mysql -u root -e \"SELECT 1 FROM secd_db.recorded_videos LIMIT 1\" 2>/dev/null" \
        "recorded_videos table in database" || true
else
    echo -e "${YELLOW}⚠ MySQL client not found - skipping database checks${NC}"
    echo "To manually verify, run:"
    echo "  mysql -u root -p secd_db < Backend/schema.sql"
fi

echo ""

# Check configuration
echo "═══════════════════════════════════════════════════════════════"
echo "6. Checking Configuration"
echo "═══════════════════════════════════════════════════════════════"

check_item "config.py exists" "test -f Backend/config.py" "Backend configuration file"
check_item "Requirements file" "test -f Backend/requirements_updated.txt" "Updated requirements file"

echo ""

# Summary
echo "═══════════════════════════════════════════════════════════════"
echo "VERIFICATION SUMMARY"
echo "═══════════════════════════════════════════════════════════════"
echo ""
echo -e "Passed: ${GREEN}$PASSED${NC}"
echo -e "Failed: ${RED}$FAILED${NC}"
echo ""

if [ $FAILED -eq 0 ]; then
    echo -e "${GREEN}✓ All checks passed! System is ready.${NC}"
    echo ""
    echo "Next steps:"
    echo "1. Update database: mysql -u root -p secd_db < Backend/schema.sql"
    echo "2. Install requirements: pip install -r Backend/requirements_updated.txt"
    echo "3. Integrate RecordingIndicator in Frontend/src/components/Exam.jsx"
    echo "4. Start the backend: python Backend/app_improved.py"
    echo "5. Test with an exam (no admin online)"
    echo ""
    echo "For detailed setup: See VIDEO_RECORDING_QUICK_REF.md"
    exit 0
else
    echo -e "${RED}✗ Some checks failed. Please address the issues above.${NC}"
    echo ""
    echo "Common issues:"
    echo "• Missing directory: mkdir -p Backend/uploads/videos"
    echo "• Missing package: pip install -r Backend/requirements_updated.txt"
    echo "• Missing file: Check git status or file creation"
    echo ""
    exit 1
fi
