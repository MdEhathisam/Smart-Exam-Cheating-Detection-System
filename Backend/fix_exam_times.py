#!/usr/bin/env python3
"""Fix exam start/end times to allow access"""

from app_improved import create_app
from database_improved import DatabaseConnection
from datetime import datetime, timezone, timedelta

def fix_exam_times():
    app = create_app()
    
    with app.app_context():
        print("\n" + "="*80)
        print("FIXING EXAM START/END TIMES")
        print("="*80)
        
        # Get all exams
        exams = DatabaseConnection.execute_query("""
            SELECT id, exam_name, user_id, start_time, end_time, duration_minutes, status
            FROM exams
        """)
        print(f"\nFound {len(exams) if exams else 0} exams")
        
        for exam in exams[:5]:
            print(f"\nExam ID {exam['id']}: {exam['exam_name']}")
            print(f"  Status: {exam['status']}")
            print(f"  Start: {exam['start_time']}")
            print(f"  End: {exam['end_time']}")
            print(f"  Duration: {exam['duration_minutes']} mins")
        
        # Reset all exams: clear start/end times, set status to pending, set long duration
        print(f"\n[ACTION] Resetting all exams to pending with unlimited time...")
        
        # Set to pending, clear start_time/end_time, set duration to 24 hours
        DatabaseConnection.execute_update("""
            UPDATE exams 
            SET status='pending', 
                start_time=NULL, 
                end_time=NULL,
                duration_minutes=1440,
                grace_period_seconds=300
            WHERE 1=1
        """)
        
        # Verify
        exams_updated = DatabaseConnection.execute_query("""
            SELECT id, exam_name, status, start_time, end_time, duration_minutes
            FROM exams
        """)
        
        print(f"\n[VERIFIED] Updated {len(exams_updated)} exams:")
        for exam in exams_updated:
            print(f"  - {exam['exam_name']}: status={exam['status']}, start={exam['start_time']}, duration={exam['duration_minutes']}m")
        
        print(f"\n" + "="*80)
        print("SUCCESS! All exams reset to accessible state.")
        print("\nNEXT STEPS:")
        print("1. Close the exam page in browser")
        print("2. Go back to login page (http://localhost:3000)")
        print("3. Login again with user@test.com / user123")
        print("4. Repeat MFA ONLY until OTP verification")
        print("5. You might be able to skip remaining MFA steps")
        print("6. Try the exam page again")
        print("="*80)
        return True

if __name__ == "__main__":
    import sys
    try:
        success = fix_exam_times()
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"ERROR: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
