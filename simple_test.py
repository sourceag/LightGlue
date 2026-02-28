print("Hello from simple test!")
import sys
print(f"Python version: {sys.version}")

from pathlib import Path

print("\nChecking files...")
script_dir = Path(__file__).parent
print(f"Script directory: {script_dir}")

intrinsics_path = script_dir / 'src' / 'CAM_K.yaml'
print(f"CAM_K.yaml exists: {intrinsics_path.exists()}")

json_path = script_dir / 'src' / 'liver1_resize' / 'original_after_ct1' / '9_mesh_visible_points.json'
print(f"JSON exists: {json_path.exists()}")

print("\nSimple test completed!")
