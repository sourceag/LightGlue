import sys
from pathlib import Path

# Add the useful_scripts directory to the path
sys.path.insert(0, str(Path(__file__).parent / 'useful_scripts'))

from pose_estimation import (
    load_camera_intrinsics,
    read_points_from_json,
    estimate_pose,
    save_pose_to_yaml
)

# Test loading camera intrinsics
print("Testing camera intrinsics loading...")
intrinsics_path = Path(__file__).parent / 'src' / 'CAM_K.yaml'
print(f"Intrinsics path: {intrinsics_path}")
print(f"Exists: {intrinsics_path.exists()}")

camera_matrix, dist_coeffs = load_camera_intrinsics(intrinsics_path)
print(f"Camera matrix:\n{camera_matrix}")

# Test reading points from a JSON file
print("\nTesting JSON reading...")
json_path = Path(__file__).parent / 'src' / 'liver1_resize' / 'original_after_ct1' / '9_mesh_visible_points.json'
print(f"JSON path: {json_path}")
print(f"Exists: {json_path.exists()}")

object_points, image_points = read_points_from_json(json_path)
print(f"Object points shape: {object_points.shape if object_points is not None else 'None'}")
print(f"Image points shape: {image_points.shape if image_points is not None else 'None'}")

# Test pose estimation
if object_points is not None and image_points is not None:
    print("\nTesting pose estimation...")
    rmat, tvec = estimate_pose(object_points, image_points, camera_matrix, dist_coeffs)
    print(f"Rotation matrix:\n{rmat}")
    print(f"Translation vector:\n{tvec}")
    
    # Test saving pose
    if rmat is not None and tvec is not None:
        print("\nTesting pose saving...")
        output_path = Path(__file__).parent / 'test_pose.yaml'
        save_pose_to_yaml(output_path, rmat, tvec)
        print(f"Saved to: {output_path}")
