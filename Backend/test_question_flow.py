#!/usr/bin/env python3
"""
Complete diagnostic test for question upload and retrieval flow
"""
import json
import sys
from app_improved import create_app
from models.exam_model import exam_state
from database_improved import DatabaseConnection

def test_complete_flow():
    """Test the complete flow of uploading, publishing, and retrieving questions"""
    app = create_app()
    
    with app.app_context():
        print("=" * 80)
        print("DIAGNOSTIC TEST: Complete Question Flow")
        print("=" * 80)
        
        # Step 1: Check if exams exist
        print("\n[STEP 1] Checking if exams exist...")
        exams = DatabaseConnection.execute_query("SELECT id, exam_name, user_id FROM exams")
        print(f"  ✓ Found {len(exams) if exams else 0} exams")
        if exams:
            for exam in exams[:3]:
                print(f"    - Exam ID {exam['id']}: {exam['exam_name']} (user_id: {exam['user_id']})")
        else:
            print("  ✗ NO EXAMS FOUND - This is the problem!")
            return False
        
        # Step 2: Parse exam.json
        print("\n[STEP 2] Parsing Exam.json...")
        try:
            with open("../Exam.json", "rb") as f:
                raw_bytes = f.read()
            
            # Parse questions
            text = raw_bytes.decode("utf-8", errors="ignore")
            data = json.loads(text)
            
            questions = []
            if isinstance(data, dict) and isinstance(data.get("questions"), list):
                for item in data.get("questions"):
                    if isinstance(item, dict):
                        q_text = item.get("question_text") or item.get("question")
                        if q_text:
                            questions.append(q_text.strip())
            
            print(f"  ✓ Parsed {len(questions)} questions from Exam.json")
            if questions:
                print(f"    - Sample Q1: {questions[0][:60]}...")
                print(f"    - Sample Q2: {questions[1][:60]}...")
        except Exception as e:
            print(f"  ✗ Failed to parse: {str(e)}")
            return False
        
        # Step 3: Publish to all exams
        print("\n[STEP 3] Publishing questions to all exams...")
        try:
            all_exam_ids = [e["id"] for e in exams]
            result = exam_state.publish_questions_to_exams(questions, all_exam_ids)
            print(f"  ✓ Published result: {result}")
        except Exception as e:
            print(f"  ✗ Failed to publish: {str(e)}")
            import traceback
            traceback.print_exc()
            return False
        
        # Step 4: Verify questions in database
        print("\n[STEP 4] Verifying questions in database...")
        for exam in exams[:2]:
            exam_id = exam["id"]
            count = DatabaseConnection.execute_query(
                "SELECT COUNT(*) as cnt FROM exam_questions WHERE exam_id=%s",
                (exam_id,),
                fetch_one=True
            )
            print(f"  ✓ Exam {exam_id}: {count['cnt']} questions in database")
            
            # Get sample questions
            sample_qs = DatabaseConnection.execute_query(
                "SELECT question_number, question_text FROM exam_questions WHERE exam_id=%s LIMIT 2",
                (exam_id,)
            )
            if sample_qs:
                for q in sample_qs:
                    print(f"    - Q{q['question_number']}: {q['question_text'][:50]}...")
        
        # Step 5: Test retrieval API
        print("\n[STEP 5] Testing question retrieval...")
        for exam in exams[:1]:
            exam_id = exam["id"]
            try:
                payload = exam_state.get_exam_questions(exam_id)
                retrieved_questions = payload.get("questions", [])
                print(f"  ✓ Retrieved {len(retrieved_questions)} questions for exam {exam_id}")
                if retrieved_questions:
                    for q in retrieved_questions[:2]:
                        print(f"    - {q.get('question_text', 'N/A')[:50]}...")
            except Exception as e:
                print(f"  ✗ Failed to retrieve: {str(e)}")
                import traceback
                traceback.print_exc()
        
        print("\n" + "=" * 80)
        print("TEST COMPLETE ✓")
        print("=" * 80)
        return True

if __name__ == "__main__":
    try:
        success = test_complete_flow()
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"\n✗ Critical error: {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
