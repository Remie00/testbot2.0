import sys, os
sys.path.append(os.path.abspath(os.path.dirname(__file__)))

try:
    from ideahub_bot import main
    print("✅ Import OK:", main)
except Exception as e:
    print("❌ Import failed:", e)
