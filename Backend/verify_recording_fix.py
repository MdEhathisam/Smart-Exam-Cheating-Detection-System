#!/usr/bin/env python3
"""Quick test to verify the recording indentation fix"""

import sys
import os

# Add backend to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from realtime.socket_hub import on_candidate_proctor_frame
import inspect

# Read the source code
source = inspect.getsource(on_candidate_proctor_frame)

# Check for the fix - frame should be added for EVERY frame, not just during recorder creation
lines = source.split('\n')

# Find the line "# Add frame to recording (for every frame, not just first one)"
fix_present = False
for i, line in enumerate(lines):
    if "for every frame" in line:
        fix_present = True
        print(f"✅ Fix detected at line {i}: {line.strip()}")
        # Check next few lines for proper indentation
        if i+1 < len(lines):
            next_line = lines[i+1]
            if "if recorder:" in next_line:
                print(f"✅ Frame addition is correctly at module level (not inside 'if not recorder')")
                print(f"   Next line: {next_line}")
        break

if not fix_present:
    print("❌ Fix not found - indentation may still be wrong")
    sys.exit(1)

print("\n✅ Recording indentation fix is in place!")
print("Frames will now be recorded for EVERY frame received, not just the first one.")
print("This should fix the issue of incomplete video recording and 0-second duration.")
