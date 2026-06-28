import numpy as np
import yaml
import os
from pathlib import Path
from typing import List, Dict, Tuple, Any

# 加载配置文件
def load_config(config_path: str = 'normalize_point_cloud_config.yaml') -> Dict[str, Any]:
    """
    加载并解析 YAML 配置文件。
    """
    with open(config_path, 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)
    return config

# 加载OBJ文件
def load_obj_file(obj_path: Path) -> Tuple[np.ndarray, List[str]]:
    """
    加载OBJ文件中的顶点数据和其他信息。
    
    Args:
        obj_path: OBJ文件路径
        
    Returns:
        (vertices, other_lines): 顶点数组和其他行信息
    """
    vertices = []
    other_lines = []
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
                else:
                    other_lines.append(line)
    except Exception as e:
        print(f"Error loading OBJ file {obj_path}: {e}")
    
    return np.array(vertices, dtype=np.float64), other_lines

# 保存OBJ文件
def save_obj_file(obj_path: Path, vertices: np.ndarray, other_lines: List[str]):
    """
    保存顶点数据和其他信息到OBJ文件。
    
    Args:
        obj_path: OBJ文件路径
        vertices: 顶点数组，shape (N, 3)
        other_lines: 其他行信息
    """
    try:
        # 确保输出目录存在
        obj_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(obj_path, 'w', encoding='utf-8') as f:
            # 写回顶点数据
            for vertex in vertices:
                f.write(f"v {vertex[0]} {vertex[1]} {vertex[2]}\n")
            # 写回其他信息（法向量、面片等）
            for line in other_lines:
                f.write(line)
        print(f"Saved normalized point cloud to {obj_path}")
    except Exception as e:
        print(f"Error saving OBJ file {obj_path}: {e}")

# 计算包围盒
def calculate_bbox(points: np.ndarray) -> Dict[str, Any]:
    """
    计算点云的包围盒。
    
    Args:
        points: 点云数组，shape (N, 3)
        
    Returns:
        包围盒信息字典
    """
    if len(points) == 0:
        return {
            'min': [0, 0, 0],
            'max': [0, 0, 0],
            'center': [0, 0, 0],
            'size': [0, 0, 0]
        }
    
    min_coords = np.min(points, axis=0)
    max_coords = np.max(points, axis=0)
    center = (min_coords + max_coords) / 2
    size = max_coords - min_coords
    
    return {
        'min': min_coords.tolist(),
        'max': max_coords.tolist(),
        'center': center.tolist(),
        'size': size.tolist()
    }

# 归一化点云
def normalize_points(points: np.ndarray, bbox: Dict[str, Any], target_range: Tuple[float, float]) -> np.ndarray:
    """
    根据包围盒归一化点云。
    
    Args:
        points: 点云数组，shape (N, 3)
        bbox: 包围盒信息
        target_range: 归一化目标范围 (min, max)
        
    Returns:
        归一化后的点云数组
    """
    if len(points) == 0:
        return points
    
    # 计算缩放因子
    min_val, max_val = target_range
    scale = (max_val - min_val) / np.max(bbox['size'])
    
    # 归一化
    normalized = (points - bbox['center']) * scale + (min_val + max_val) / 2
    
    return normalized

# 收集所有点云
def collect_all_points(input_dir: Path, obj_pattern: str) -> List[Tuple[Path, np.ndarray, List[str]]]:
    """
    收集输入目录下所有OBJ文件的点云数据和其他信息。
    
    Args:
        input_dir: 输入目录
        obj_pattern: OBJ文件匹配模式
        
    Returns:
        包含文件路径、点云数组和其他行信息的列表
    """
    all_points = []
    all_files = []
    
    # 遍历目录
    for root, dirs, files in os.walk(input_dir):
        for file in files:
            if file.endswith('.obj'):
                obj_path = Path(root) / file
                points, other_lines = load_obj_file(obj_path)
                if len(points) > 0:
                    all_points.append(points)
                    all_files.append((obj_path, points, other_lines))
    
    return all_files

# 主函数
def main():
    """
    主函数
    """
    script_dir = Path(__file__).parent
    project_root = script_dir.parent
    
    # 加载配置文件
    config_path = script_dir / 'normalize_point_cloud_config.yaml'
    config = load_config(str(config_path))
    
    # 解析配置
    input_dir = script_dir / config.get('input_dir', '../src')
    output_dir = script_dir / config.get('output_dir', '../src/normalized_point_clouds')
    normalize_method = config.get('normalize_method', 'bbox')
    target_range = config.get('target_range', [-1, 1])
    obj_pattern = config.get('obj_file_pattern', '*.obj')
    
    print(f"Input directory: {input_dir}")
    print(f"Output directory: {output_dir}")
    print(f"Normalize method: {normalize_method}")
    print(f"Target range: {target_range}")
    
    # 收集所有点云文件
    obj_files = collect_all_points(input_dir, obj_pattern)
    print(f"Found {len(obj_files)} OBJ files")
    
    if not obj_files:
        print("No OBJ files found. Exiting.")
        return
    
    # 合并所有点云以计算共同包围盒
    all_points = np.vstack([points for _, points, _ in obj_files])
    print(f"Total points: {len(all_points)}")
    
    # 计算包围盒
    bbox = calculate_bbox(all_points)
    print(f"Bounding box min: {bbox['min']}")
    print(f"Bounding box max: {bbox['max']}")
    print(f"Bounding box center: {bbox['center']}")
    print(f"Bounding box size: {bbox['size']}")
    
    # 保存包围盒参数
    bbox_path = output_dir / 'bbox_params.yaml'
    bbox_path.parent.mkdir(parents=True, exist_ok=True)
    
    bbox_params = {
        'bounding_box': bbox,
        'normalize_method': normalize_method,
        'target_range': target_range,
        'total_points': len(all_points),
        'num_files': len(obj_files)
    }
    
    with open(bbox_path, 'w', encoding='utf-8') as f:
        yaml.dump(bbox_params, f, default_flow_style=False, allow_unicode=True)
    print(f"Saved bounding box parameters to {bbox_path}")
    
    # 归一化并保存每个点云，同时收集每个文件的范围信息
    per_file_ranges = []
    for obj_path, points, other_lines in obj_files:
        # 计算相对路径
        relative_path = obj_path.relative_to(input_dir)
        output_path = output_dir / relative_path
        
        # 归一化点云
        normalized_points = normalize_points(points, bbox, target_range)
        
        # 计算归一化后该文件的包围盒（各轴数据范围）
        file_bbox = calculate_bbox(normalized_points)
        per_file_ranges.append({
            'file': str(relative_path.as_posix()),
            'num_points': len(normalized_points),
            'x_range': [file_bbox['min'][0], file_bbox['max'][0]],
            'y_range': [file_bbox['min'][1], file_bbox['max'][1]],
            'z_range': [file_bbox['min'][2], file_bbox['max'][2]],
        })
        
        # 保存归一化后的点云（包含法向量、面片等信息）
        save_obj_file(output_path, normalized_points, other_lines)
    
    # 将每个文件的范围信息加入 bbox_params
    bbox_params['per_file_ranges'] = per_file_ranges

    # 重新写入 YAML（补充 per_file_ranges）
    with open(bbox_path, 'w', encoding='utf-8') as f:
        yaml.dump(bbox_params, f, default_flow_style=False, allow_unicode=True)
    
    print(f"\nNormalization completed! Processed {len(obj_files)} files.")

if __name__ == '__main__':
    main()
