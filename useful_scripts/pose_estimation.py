import cv2
import numpy as np
import json
import yaml
import os
from pathlib import Path
from typing import Tuple, Optional, Union, List, Dict, Any

# Image dimensions
IMG_WIDTH = 400
IMG_HEIGHT = 225

# =================== Schema Parsing Functions ===================
def parse_schema(schema_data: Union[List[Dict], Dict]) -> Dict[str, Any]:
    """
    从直观的占位符格式 schema 中解析出结构信息。
    """
    schema_info = {}
    
    if isinstance(schema_data, list):
        schema_info['structure'] = 'array'
        schema_info['data_path'] = ''
        schema_info['items'] = schema_data[0] if schema_data else {}
        
        schema_info['fields'] = {}
        for key in schema_info['items'].keys():
            schema_info['fields'][key] = key
        
        schema_info['metadata_fields'] = []
        schema_info['output_template'] = None
        schema_info['img_size_field'] = None
        schema_info['default_img_size'] = [IMG_HEIGHT, IMG_WIDTH]
        schema_info['format_name'] = 'manual_annotation'
        
    else:
        schema_info['structure'] = 'object'
        
        data_path = None
        items = {}
        for key, value in schema_data.items():
            if isinstance(value, list) and len(value) > 0 and isinstance(value[0], dict):
                data_path = key
                items = value[0]
                break
        
        schema_info['data_path'] = data_path or 'items'
        schema_info['items'] = items
        
        schema_info['fields'] = {}
        for key in items.keys():
            schema_info['fields'][key] = key
        
        schema_info['metadata_fields'] = []
        for key in schema_data.keys():
            if key != schema_info['data_path']:
                schema_info['metadata_fields'].append(key)
        
        schema_info['output_template'] = schema_data.copy()
        schema_info['output_template'][schema_info['data_path']] = []
        schema_info['img_size_field'] = 'img_size' if 'img_size' in schema_data else None
        schema_info['default_img_size'] = [IMG_HEIGHT, IMG_WIDTH]
        schema_info['format_name'] = 'structured_annotation'
    
    return schema_info

def load_schema(schema_path: Optional[Path]) -> Optional[Dict[str, Any]]:
    """
    加载并解析 schema 文件。
    """
    if not schema_path or not schema_path.exists():
        return None
    
    try:
        with open(schema_path, 'r', encoding='utf-8') as f:
            schema_data = json.load(f)
        return parse_schema(schema_data)
    except Exception as e:
        print(f"Error loading schema: {e}")
        return None

def load_camera_intrinsics(intrinsics_path: Path) -> Tuple[np.ndarray, np.ndarray]:
    """
    Load camera intrinsics from file
    
    Args:
        intrinsics_path: Path to camera intrinsics file
        
    Returns:
        (camera_matrix, dist_coeffs): Camera matrix and distortion coefficients
    """
    with open(intrinsics_path, 'r', encoding='utf-8') as f:
        data = yaml.safe_load(f)
    
    intrinsics = data['intrinsics']
    
    # Build camera matrix
    camera_matrix = np.array([
        [intrinsics['fx'], 0, intrinsics['cx']],
        [0, intrinsics['fy'], intrinsics['cy']],
        [0, 0, 1]
    ], dtype=np.float64)
    
    # Distortion coefficients (assuming no distortion)
    dist_coeffs = np.zeros((5, 1), dtype=np.float64)
    
    return camera_matrix, dist_coeffs

def read_points_from_json(json_path: Path, schema: Optional[Dict[str, Any]] = None) -> Tuple[Optional[np.ndarray], Optional[np.ndarray]]:
    """
    Read 2D and 3D points from JSON file using schema information if provided
    
    Args:
        json_path: Path to JSON file
        schema: Schema information for parsing JSON data
        
    Returns:
        (object_points, image_points): Arrays of 3D and 2D points, returns (None, None) on failure
    """
    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # Handle different data formats based on schema
        points_data = []
        if schema:
            # Use schema-defined structure
            if schema['structure'] == 'array':
                points_data = data
            else:
                data_path = schema['data_path']
                if data_path and isinstance(data, dict):
                    points_data = data.get(data_path, [])
                else:
                    print(f"Warning: Schema data path '{schema['data_path']}' not found in {json_path}")
                    return None, None
        else:
            # Fallback to default format detection
            if isinstance(data, list):
                points_data = data
            elif isinstance(data, dict) and 'items' in data:
                points_data = data['items']
            else:
                print(f"Warning: Unrecognized JSON format in {json_path}")
                return None, None
        
        object_points = []
        image_points = []
        
        # Determine field names based on schema
        field_3d = '3d'
        field_2d = '2d'
        if schema and 'fields' in schema:
            fields = schema['fields']
            field_3d = fields.get('3d', '3d')
            field_2d = fields.get('2d', '2d')
        
        for point in points_data:
            # Read 3D point
            if field_3d in point:
                object_points.append(point[field_3d])
            else:
                continue
            
            # Read 2D point (normalized coordinates) and convert to pixel coordinates
            if field_2d in point:
                norm_x, norm_y = point[field_2d]
                pixel_x = norm_x * IMG_WIDTH
                pixel_y = norm_y * IMG_HEIGHT
                image_points.append([pixel_x, pixel_y])
            else:
                continue
        
        if len(object_points) < 4 or len(image_points) < 4:
            print(f"Warning: Not enough points in {json_path} (need at least 4, got {len(object_points)})")
            return None, None
        
        return np.array(object_points, dtype=np.float64), np.array(image_points, dtype=np.float64)
        
    except Exception as e:
        print(f"Error reading {json_path}: {e}")
        return None, None

def estimate_pose(object_points: np.ndarray, image_points: np.ndarray, camera_matrix: np.ndarray, dist_coeffs: np.ndarray) -> Tuple[Optional[np.ndarray], Optional[np.ndarray]]:
    """
    Estimate pose using solvePnPRansac
    
    Args:
        object_points: Array of 3D points
        image_points: Array of 2D points
        camera_matrix: Camera matrix
        dist_coeffs: Distortion coefficients
        
    Returns:
        (rmat, tvec): Rotation matrix and translation vector, returns (None, None) on failure
    """
    try:
        # Use RANSAC for robustness
        try:
            # OpenCV 4.x return values
            success, rvec, tvec, inliers = cv2.solvePnPRansac(
                object_points,
                image_points,
                camera_matrix,
                dist_coeffs,
                flags=cv2.SOLVEPNP_EPNP
            )
        except ValueError:
            # OpenCV 3.x return values
            ret = cv2.solvePnPRansac(
                object_points,
                image_points,
                camera_matrix,
                dist_coeffs,
                flags=cv2.SOLVEPNP_EPNP
            )
            success = ret[0]
            rvec = ret[1]
            tvec = ret[2]
        
        if not success:
            print("Warning: solvePnPRansac failed")
            return None, None
        
        # Convert rotation vector to rotation matrix
        rmat, _ = cv2.Rodrigues(rvec)
        
        return rmat, tvec
        
    except Exception as e:
        print(f"Error estimating pose: {e}")
        return None, None

def save_pose_to_yaml(output_path: Path, rmat: np.ndarray, tvec: np.ndarray):
    """
    Save pose to YAML file in the same format as example.yaml
    
    Args:
        output_path: Path to output YAML file
        rmat: Rotation matrix
        tvec: Translation vector
    """
    try:
        # Ensure output directory exists
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Prepare data in format matching example.yaml
        # R: each row as space-separated numbers
        # t: translation vector
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write("R:\n")
            for row in rmat:
                row_str = ' '.join([f'{x:.8f}' for x in row])
                f.write(f"- {row_str}\n")
            
            f.write("t:\n")
            for val in tvec.flatten():
                f.write(f"- {val:.8f}\n")
        
        print(f"Saved pose to {output_path}")
        
    except Exception as e:
        print(f"Error saving pose to {output_path}: {e}")

def process_directory(input_dir: Path, output_dir: Path, intrinsics_path: Path, schema: Optional[Dict[str, Any]] = None):
    """
    Process all JSON files in directory and subdirectories
    
    Args:
        input_dir: Input directory
        output_dir: Output directory
        intrinsics_path: Path to camera intrinsics file
        schema: Schema information for parsing JSON data
    """
    json_count = 0
    processed_count = 0
    
    # Load camera intrinsics
    camera_matrix, dist_coeffs = load_camera_intrinsics(intrinsics_path)
    print(f"Loaded camera intrinsics from: {intrinsics_path}")
    
    # Walk through input directory
    for root, dirs, files in os.walk(input_dir):
        for file in files:
            if file.endswith('.json'):
                json_count += 1
                json_path = Path(root) / file
                relative_path = json_path.relative_to(input_dir)
                yaml_filename = file.replace('.json', '.yaml')
                yaml_path = output_dir / relative_path.parent / yaml_filename
                
                # Read points using schema if provided
                object_points, image_points = read_points_from_json(json_path, schema)
                if object_points is None or image_points is None:
                    continue
                
                # Estimate pose
                rmat, tvec = estimate_pose(object_points, image_points, camera_matrix, dist_coeffs)
                if rmat is None or tvec is None:
                    continue
                
                # Save result
                save_pose_to_yaml(yaml_path, rmat, tvec)
                processed_count += 1
    
    print(f"\nFound {json_count} JSON files")
    print(f"Successfully processed {processed_count} files")

def main():
    """
    Main function
    """
    import argparse
    
    script_dir = Path(__file__).parent
    project_root = script_dir.parent
    
    parser = argparse.ArgumentParser(description='Pose estimation from 2D-3D correspondences')
    parser.add_argument('--input', type=str, 
                        default=str(project_root / 'src' / 'pseudo_labels'),
                        help='Input directory containing JSON files')
    parser.add_argument('--output', type=str, 
                        default=str(project_root / 'src' / 'poses'),
                        help='Output directory to save YAML files')
    parser.add_argument('--intrinsics', type=str, 
                        default=str(project_root / 'src' / 'CAM_K.yaml'),
                        help='Path to camera intrinsics file')
    parser.add_argument('--schema', type=str, 
                        default=None,
                        help='Path to schema file for parsing JSON data')
    
    args = parser.parse_args()
    
    input_dir = Path(args.input)
    output_dir = Path(args.output)
    intrinsics_path = Path(args.intrinsics)
    schema_path = Path(args.schema) if args.schema else None
    
    # Load schema if provided
    schema = None
    if schema_path:
        schema = load_schema(schema_path)
        if schema:
            print(f"Loaded schema from: {schema_path}")
            print(f"Schema format: {schema.get('format_name', 'unknown')}")
            print(f"Schema structure: {schema.get('structure', 'unknown')}")
        else:
            print(f"Warning: Failed to load schema from {schema_path}")
    
    print(f"Script directory: {script_dir}")
    print(f"Project root: {project_root}")
    print(f"Processing directory: {input_dir}")
    print(f"Output directory: {output_dir}")
    print(f"Camera intrinsics path: {intrinsics_path}")
    print(f"Schema path: {schema_path}")
    print(f"Input directory exists: {input_dir.exists()}")
    print(f"Intrinsics file exists: {intrinsics_path.exists()}")
    
    if input_dir.exists() and intrinsics_path.exists():
        process_directory(input_dir, output_dir, intrinsics_path, schema)
    else:
        if not input_dir.exists():
            print(f"Error: Input directory not found: {input_dir}")
        if not intrinsics_path.exists():
            print(f"Error: Camera intrinsics file not found: {intrinsics_path}")
    
    print("\nPose estimation completed!")

if __name__ == '__main__':
    main()
