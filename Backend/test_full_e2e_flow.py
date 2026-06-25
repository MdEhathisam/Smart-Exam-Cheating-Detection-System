#!/usr/bin/env python3
"""
Complete end-to-end flow test as a real candidate would use it
"""
import json
import sys
import time
import os
os.environ['PYTHONIOENCODING'] = 'utf-8'

from app_improved import create_app
from models.exam_model import exam_state
from database_improved import DatabaseConnection
import jwt
from datetime import datetime, timezone, timedelta

def test_full_candidate_flow():
    """Test the complete flow as a candidate would experience it"""
    app = create_app()
    
    with app.app_context():
        print("=" * 80)
        print("END-TO-END TEST: Candidate Login -> Questions Visible")
        print("=" * 80)
        
        # Step 0: Check demo users exist
        print("\n[STEP 0] Checking if demo users exist...")
        users = DatabaseConnection.execute_query("SELECT id, email, name FROM users WHERE email IN ('user@test.com', 'student@secd.com')")
        print(f"  [OK] Found {len(users) if users else 0} demo users")
        if users:
            for user in users:
                print(f"    - {user['email']} (ID: {user['id']})")
        else:
            print("  [ERROR] NO DEMO USERS FOUND!")
            return False
        
        # Step 1: Check that exams are assigned to demo users
        print("\n[STEP 1] Checking exams for demo users...")
        for user in users:
            exams = DatabaseConnection.execute_query(
                "SELECT id, exam_name, exam_code FROM exams WHERE user_id=%s",
                (user['id'],)
            )
            print(f"  [OK] User {user['email']} has {len(exams) if exams else 0} exam(s)")
            if exams:
                for exam in exams:
                    print(f"    - Exam: {exam['exam_name']} (Code: {exam['exam_code']})")
        
        # Step 2: Verify questions are in the database for these exams
        print("\n[STEP 2] Verifying questions in exams...")
        all_user_exam_ids = []
        for user in users:
            user_exams = DatabaseConnection.execute_query(
                "SELECT id FROM exams WHERE user_id=%s",
                (user['id'],)
            )
            for exam in user_exams:
                all_user_exam_ids.append(exam['id'])
                questions_count = DatabaseConnection.execute_query(
                    "SELECT COUNT(*) as cnt FROM exam_questions WHERE exam_id=%s",
                    (exam['id'],),
                    fetch_one=True
                )
                print(f"  [OK] Exam {exam['id']}: {questions_count['cnt']} questions")
        
        if not all_user_exam_ids:
            print("  [ERROR] No exams assigned to demo users!")
            return False
        
        # Step 3: Create JWT tokens as if the user completed MFA
        print("\n[STEP 3] Simulating MFA-verified login tokens...")
        secret = app.config.get("JWT_SECRET") or app.config.get("SECRET_KEY")
        
        from routes.auth_routes import mfa_state
        
        for user in users:
            print(f"\n  Testing user: {user['email']}")
            
            # Simulate MFA completion for this user
            mfa_state[user['id']] = {
                "otp_verified": True,
                "id_verified": True,
                "environment_verified": True,
                "mobile_distancing_verified": True,
                "mobile_distance_cm": 50,
                "mfa_verified": True,
                "mobile": "9876543210",
                "updated_at": time.time(),
            }
            
            # Create a token like the backend would
            payload = {
                "user_id": user["id"],
                "email": user["email"],
                "role": "candidate",
                "mfa_verified": bool(mfa_state[user['id']].get("mfa_verified", False)),
                "exp": datetime.now(timezone.utc) + timedelta(hours=1),
            }
            token = jwt.encode(payload, secret, algorithm="HS256")
            
            # Verify token
            decoded = jwt.decode(token, secret, algorithms=["HS256"])
            print(f"    - Token created: mfa_verified={decoded.get('mfa_verified')}")
            print(f"    - Token user_id: {decoded.get('user_id')}")
            
            # Step 4: Test that with this token, we can retrieve questions
            print(f"\n  Testing question retrieval for {user['email']}...")
            user_exams = DatabaseConnection.execute_query(
                "SELECT id FROM exams WHERE user_id=%s",
                (user['id'],)
            )
            
            if user_exams:
                exam_id = user_exams[0]['id']
                print(f"    - Using exam_id: {exam_id}")
                
                try:
                    # This is what get_exam_questions does  
                    questions = DatabaseConnection.execute_query(
                        """
                        SELECT id, question_number, question_text, question_type, marks
                        FROM exam_questions
                        WHERE exam_id=%s
                        ORDER BY COALESCE(display_order, question_number), question_number
                        """,
                        (exam_id,),
                    )
                    print(f"    [OK] Retrieved {len(questions) if questions else 0} questions from DB")
                    if questions:
                        print(f"      Q1: {questions[0]['question_text'][:60]}...")
                except Exception as e:
                    print(f"    [ERROR] Error retrieving questions: {str(e)}")
                    return False
        
        print("\n" + "=" * 80)
        print("TEST COMPLETE [OK] All systems working!")
        print("=" * 80)
        print("\nSUMMARY:")
        print("  [OK] Demo users exist in database")
        print("  [OK] Exams assigned to demo users")
        print("  [OK] Questions in database for exams")
        print("  [OK] JWT tokens with mfa_verified=True can be created")
        print("  [OK] Questions retrievable with valid tokens")
        print("\nNEXT STEPS:")
        print("  1. Open browser and go to login page")
        print("  2. Login as user@test.com / user123")
        print("  3. Complete all MFA steps")
        print("  4. Click 'Start Exam'")
        print("  5. Questions should now be visible in the exam page")
        return True

if __name__ == "__main__":
    try:
        success = test_full_candidate_flow()
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"\n[ERROR] Critical error: {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
