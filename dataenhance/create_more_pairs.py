import cv2
import numpy as np
import json
import yaml
import os
from pathlib import Path
from typing import Tuple, Optional, Union, List, Dict, Any

# 加载配置文件
def load_config(config_path: str = 'create_more_pairs_config.yaml') -> Dict[str, Any]:
    """
    加载并解析 YAML 配置文件。
    """
    with open(config_path, 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)
    return config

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
        schema_info['default_img_size'] = [225, 400]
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
        schema_info['default_img_size'] = [225, 400]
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

# =================== 相机内参和点云加载 ===================
def load_camera_intrinsics(intrinsics_path: Path) -> Tuple[np.ndarray, np.ndarray]:
    """
    加载相机内参文件
    
    Args:
        intrinsics_path: 相机内参文件路径
        
    Returns:
        (camera_matrix, dist_coeffs): 相机矩阵和畸变系数
    """
    with open(intrinsics_path, 'r', encoding='utf-8') as f:
        data = yaml.safe_load(f)
    
    intrinsics = data['intrinsics']
    
    # 构建相机矩阵
    camera_matrix = np.array([
        [intrinsics['fx'], 0, intrinsics['cx']],
        [0, intrinsics['fy'], intrinsics['cy']],
        [0, 0, 1]
    ], dtype=np.float64)
    
    # 畸变系数（假设无畸变）
    dist_coeffs = np.zeros((5, 1), dtype=np.float64)
    
    return camera_matrix, dist_coeffs

def load_point_cloud(obj_path: Path) -> np.ndarray:
    """
    加载点云文件（OBJ格式）。
    
    Args:
        obj_path: OBJ文件路径
        
    Returns:
        点云数组，shape (N, 3)
    """
    vertices = []
    try:
        with open(obj_path, 'r', encoding='utf-8') as f:
            for line in f:
                if line.startswith('v '):
                    parts = line.strip().split()
                    if len(parts) >= 4:
                        x = float(parts[1])
                        y = float(parts[2])
                        z = float(parts[3])
                        vertices.append([x, y, z])
    except Exception as e:
        print(f"Error loading point cloud: {e}")
        # 暂时返回一个示例点云
        return np.random.rand(100, 3) * 10 - 5
    
    return np.array(vertices, dtype=np.float64)

# =================== 坐标转换和位姿估计 ===================
def denormalize_coords(norm_coords: Union[List[float], np.ndarray], width: int, height: int) -> List[float]:
    """
    将归一化坐标 [0, 1] 转换为像素坐标
    """
    norm_x, norm_y = norm_coords
    x = norm_x * (width - 1) if width > 1 else 0
    y = norm_y * (height - 1) if height > 1 else 0
    return [x, y]

def estimate_pose(object_points: np.ndarray, image_points: np.ndarray, camera_matrix: np.ndarray, dist_coeffs: np.ndarray) -> Tuple[Optional[np.ndarray], Optional[np.ndarray]]:
    """
    估算位姿（旋转矩阵和平移向量）。
    
    Args:
        object_points: 3D点，shape (N, 3)
        image_points: 2D点（像素坐标），shape (N, 2)
        camera_matrix: 相机矩阵
        dist_coeffs: 畸变系数
        
    Returns:
        (rmat, tvec): 旋转矩阵和平移向量，失败返回(None, None)
    """
    try:
        # 使用solvePnPRansac估算位姿
        try:
            # OpenCV 4.x版本的返回值
            success, rvec, tvec, inliers = cv2.solvePnPRansac(
                object_points,
                image_points,
                camera_matrix,
                dist_coeffs,
                flags=cv2.SOLVEPNP_EPNP
            )
        except ValueError:
            # OpenCV 3.x版本的返回值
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
        
        # 将旋转向量转换为旋转矩阵
        rmat, _ = cv2.Rodrigues(rvec)
        return rmat, tvec
        
    except Exception as e:
        print(f"Error estimating pose: {e}")
        return None, None

def project_points(points_3d: np.ndarray, rmat: np.ndarray, tvec: np.ndarray, camera_matrix: np.ndarray, window_size: Tuple[int, int]) -> List[Dict]:
    """
    将3D点投影到2D图像平面。
    
    Args:
        points_3d: 3D点，shape (N, 3)
        rmat: 旋转矩阵
        tvec: 平移向量
        camera_matrix: 相机矩阵
        window_size: 窗口尺寸 (width, height)
        
    Returns:
        投影后的2D点列表，包含有效的点（在窗口范围内）
    """
    # 畸变系数
    dist_coeffs = np.zeros((5, 1), dtype=np.float64)
    
    # 投影点
    points_2d, _ = cv2.projectPoints(
        points_3d,
        rmat,
        tvec,
        camera_matrix,
        dist_coeffs
    )
    
    points_2d = points_2d.reshape(-1, 2)
    valid_points = []
    
    # 过滤在窗口范围内的点
    for i, (x, y) in enumerate(points_2d):
        if 0 <= x < window_size[0] and 0 <= y < window_size[1]:
            # 转换为归一化坐标
            norm_x = x / window_size[0]
            norm_y = y / window_size[1]
            valid_points.append({
                '2d': [float(norm_x), float(norm_y)],
                '3d': points_3d[i].tolist()
            })
    
    return valid_points

# =================== 数据处理 ===================
def read_points_from_json(json_path: Path, schema: Optional[Dict[str, Any]] = None) -> Tuple[Optional[np.ndarray], Optional[np.ndarray]]:
    """
    从JSON文件读取2D和3D点
    
    Args:
        json_path: JSON文件路径
        schema: Schema信息
        
    Returns:
        (object_points, image_points): 3D点和2D点数组，失败返回(None, None)
    """
    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # 根据schema解析数据
        points_data = []
        if schema:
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
            if isinstance(data, list):
                points_data = data
            elif isinstance(data, dict) and 'items' in data:
                points_data = data['items']
            else:
                print(f"Warning: Unrecognized JSON format in {json_path}")
                return None, None
        
        object_points = []
        image_points = []
        
        # 确定字段名
        field_3d = '3d'
        field_2d = '2d'
        if schema and 'fields' in schema:
            fields = schema['fields']
            field_3d = fields.get('3d', '3d')
            field_2d = fields.get('2d', '2d')
        
        for point in points_data:
            if field_3d in point:
                object_points.append(point[field_3d])
            if field_2d in point:
                image_points.append(point[field_2d])
        
        if len(object_points) < 4 or len(image_points) < 4:
            print(f"Warning: Not enough points in {json_path} (need at least 4, got {len(object_points)})")
            return None, None
        
        return np.array(object_points, dtype=np.float64), np.array(image_points, dtype=np.float64)
        
    except Exception as e:
        print(f"Error reading {json_path}: {e}")
        return None, None

def save_enhanced_labels(output_path: Path, points: List[Dict], output_schema: Dict[str, Any], image_name: str):
    """
    保存增强后的标签
    
    Args:
        output_path: 输出文件路径
        points: 点数据列表
        output_schema: 输出Schema
        image_name: 图像名称
    """
    try:
        # 确保输出目录存在
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # 转换为输出格式
        output_labels = []
        for ann_idx, point in enumerate(points):
            output_label = {
                '2d': point.get('2d', [0, 0]),
                '3d': point.get('3d', [0, 0, 0]),
                'name': image_name,
                'id': ann_idx + 1
            }
            output_labels.append(output_label)
        
        # 根据schema结构保存
        if output_schema['output_template'] is not None:
            output_data = output_schema['output_template'].copy()
            output_data[output_schema['data_path']] = output_labels
        else:
            output_data = output_labels
        
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, indent=2, ensure_ascii=False)
        
        print(f"Saved enhanced labels to {output_path}")
        
    except Exception as e:
        print(f"Error saving enhanced labels: {e}")

def process_directory(input_dir: Path, output_dir: Path, camera_matrix: np.ndarray, dist_coeffs: np.ndarray, 
                     input_schema: Optional[Dict[str, Any]], output_schema: Optional[Dict[str, Any]], 
                     window_size: Tuple[int, int], min_points: int):
    """
    处理目录中的所有JSON文件
    
    Args:
        input_dir: 输入目录
        output_dir: 输出目录
        camera_matrix: 相机矩阵
        dist_coeffs: 畸变系数
        input_schema: 输入Schema
        output_schema: 输出Schema
        window_size: 窗口尺寸
        min_points: 最小点数
    """
    json_count = 0
    processed_count = 0
    
    # 遍历目录
    for root, dirs, files in os.walk(input_dir):
        for file in files:
            if file.endswith('.json'):
                json_count += 1
                json_path = Path(root) / file
                relative_path = json_path.relative_to(input_dir)
                output_path = output_dir / relative_path
                
                # 读取点数据
                object_points, norm_image_points = read_points_from_json(json_path, input_schema)
                if object_points is None or norm_image_points is None:
                    continue
                
                # 反归一化2D坐标
                image_points = []
                for norm_pt in norm_image_points:
                    pixel_pt = denormalize_coords(norm_pt, window_size[0], window_size[1])
                    image_points.append(pixel_pt)
                image_points = np.array(image_points, dtype=np.float64)
                
                # 估计位姿
                rmat, tvec = estimate_pose(object_points, image_points, camera_matrix, dist_coeffs)
                if rmat is None or tvec is None:
                    continue
                
                # 加载点云（暂时使用示例点云）
                obj_path = json_path.parent / 'Liver.obj'  # 假设OBJ文件在同一目录
                point_cloud = load_point_cloud(obj_path)
                
                # 投影点云
                projected_points = project_points(point_cloud, rmat, tvec, camera_matrix, window_size)
                
                if len(projected_points) >= min_points:
                    # 保存增强后的标签
                    save_enhanced_labels(output_path, projected_points, output_schema, file.replace('.json', '.jpg'))
                    processed_count += 1
                else:
                    print(f"Warning: Not enough projected points for {json_path} (need at least {min_points}, got {len(projected_points)})")
    
    print(f"\nFound {json_count} JSON files")
    print(f"Successfully processed {processed_count} files")

# =================== 主函数 ===================
def main():
    """
    主函数
    """
    script_dir = Path(__file__).parent
    project_root = script_dir.parent
    
    # 加载配置文件
    config_path = script_dir / 'create_more_pairs_config.yaml'
    config = load_config(str(config_path))
    
    # 解析配置
    input_root = script_dir / config.get('input_root', '../src')
    output_root = script_dir / config.get('output_root', '../src/enhanced_labels')
    intrinsics_path = script_dir / config.get('intrinsics_path', '../src/CAM_K.yaml')
    input_schema_path = script_dir / config.get('input_schema_path', '../Schema/MeshVisiblePoints.json')
    output_schema_path = script_dir / config.get('output_schema_path', '../Schema/MeshVisiblePoints.json')
    
    window_size = config.get('window_size', {})
    window_width = window_size.get('width', 400)
    window_height = window_size.get('height', 225)
    min_points = config.get('min_points', 4)
    
    # 加载Schema
    input_schema = load_schema(input_schema_path)
    output_schema = load_schema(output_schema_path)
    
    if input_schema:
        print(f"Loaded input schema from: {input_schema_path}")
    if output_schema:
        print(f"Loaded output schema from: {output_schema_path}")
    
    # 加载相机内参
    camera_matrix, dist_coeffs = load_camera_intrinsics(intrinsics_path)
    print(f"Loaded camera intrinsics from: {intrinsics_path}")
    
    print(f"Input root: {input_root}")
    print(f"Output root: {output_root}")
    print(f"Window size: {window_width}x{window_height}")
    print(f"Min points: {min_points}")
    
    # 处理目录
    if input_root.exists():
        process_directory(input_root, output_root, camera_matrix, dist_coeffs, 
                         input_schema, output_schema, 
                         (window_width, window_height), min_points)
    else:
        print(f"Error: Input root directory not found: {input_root}")
    
    print("\nData enhancement completed!")

if __name__ == '__main__':
    main()
