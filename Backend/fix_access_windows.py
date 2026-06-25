#!/usr/bin/env python3
"""Fix question bank access windows to allow permanent access"""

from app_improved import create_app
from database_improved import DatabaseConnection
from datetime import datetime, timezone, timedelta

def fix_access_windows():
    app = create_app()
    
    with app.app_context():
        print("\n" + "="*80)
        print("FIXING QUESTION BANK ACCESS WINDOWS")
        print("="*80)
        
        # Get all question banks
        qbs = DatabaseConnection.execute_query("SELECT id, name, access_window_start, access_window_end FROM question_banks")
        print(f"\nFound {len(qbs) if qbs else 0} question banks")
        
        if not qbs:
            print("[ERROR] No question banks found!")
            return False
        
        for qb in qbs:
            print(f"\nQuestion Bank ID {qb['id']}: {qb['name']}")
            print(f"  Current window: {qb['access_window_start']} to {qb['access_window_end']}")
        
        # Set access windows to unlimited (NULL) - allows permanent access
        print(f"\n[ACTION] Setting all question banks to unlimited access (NULL windows)...")
        DatabaseConnection.execute_update(
            "UPDATE question_banks SET access_window_start=NULL, access_window_end=NULL WHERE 1=1"
        )
        
        # Verify
        qbs_updated = DatabaseConnection.execute_query("SELECT id, name, access_window_start, access_window_end FROM question_banks")
        print(f"\n[VERIFIED] All {len(qbs_updated)} question banks updated:")
        for qb in qbs_updated:
            print(f"  - {qb['name']}: window={qb['access_window_start']} to {qb['access_window_end']} (unlimited)")
        
        print(f"\n" + "="*80)
        print("SUCCESS! Question banks now have unlimited access.")
        print("\nNEXT: Refresh your browser and try again!")
        print("="*80)
        return True

if __name__ == "__main__":
    import sys
    try:
        success = fix_access_windows()
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"ERROR: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
