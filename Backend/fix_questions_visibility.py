#!/usr/bin/env python3
"""Fix script - Ensure questions are permanently accessible to demo users"""

from app_improved import create_app
from models.exam_model import exam_state
from database_improved import DatabaseConnection
import json

def fix_demo_user_questions():
    app = create_app()
    
    with app.app_context():
        print("\n" + "="*80)
        print("QUESTIONS PERMANENT VISIBILITY FIX")
        print("="*80)
        
        # Load exam.json and ensure it's in all demo exams
        try:
            with open("../Exam.json", "rb") as f:
                raw_bytes = f.read()
            
            text = raw_bytes.decode("utf-8", errors="ignore")
            data = json.loads(text)
            questions = []
            if isinstance(data, dict) and isinstance(data.get("questions"), list):
                for item in data.get("questions"):
                    if isinstance(item, dict):
                        q_text = item.get("question_text") or item.get("question")
                        if q_text:
                            questions.append(q_text.strip())
            
            print(f"\n[1] Loaded {len(questions)} questions from Exam.json [OK]")
        except Exception as e:
            print(f"\n[ERROR] Failed to load questions: {e}")
            return False
        
        # Get all exams
        exams = DatabaseConnection.execute_query("SELECT id, exam_name, user_id FROM exams")
        print(f"[2] Found {len(exams)} exams in database [OK]")
        for exam in exams:
            print(f"    - Exam {exam['id']}: {exam['exam_name']} (user: {exam['user_id']})")
        
        # Publish questions to ALL exams
        exam_ids = [e['id'] for e in exams]
        result = exam_state.publish_questions_to_exams(questions, exam_ids)
        
        print(f"\n[3] Published questions to {result['successful_exams']} exams [OK]")
        print(f"    - Total questions published: {result['published']}")
        print(f"    - Exams updated: {result['exams']}")
        
        # Verify all exams have questions
        print(f"\n[4] Verification:")
        all_have_questions = True
        for exam in exams:
            count = DatabaseConnection.execute_query(
                "SELECT COUNT(*) as cnt FROM exam_questions WHERE exam_id=%s",
                (exam['id'],),
                fetch_one=True
            )
            status = "OK" if count['cnt'] > 0 else "FAIL"
            print(f"    [{status}] Exam {exam['id']}: {count['cnt']} questions")
            if count['cnt'] == 0:
                all_have_questions = False
        
        print(f"\n" + "="*80)
        if all_have_questions:
            print("SUCCESS! Questions are now in all exams.")
            print("\nNEXT STEPS TO SEE QUESTIONS:")
            print("  1. Open browser -> http://localhost:3000")
            print("  2. Login: user@test.com / user123")
            print("  3. Complete ALL MFA steps (OTP, ID, Environment, Distancing)")
            print("  4. Click 'Start Exam'")
            print("  5. Questions should be visible!")
            print("="*80)
            return True
        else:
            print("ERROR: Some exams don't have questions!")
            return False

if __name__ == "__main__":
    import sys
    success = fix_demo_user_questions()
    sys.exit(0 if success else 1)
