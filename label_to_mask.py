import os
import json
import yaml
import cv2
import numpy as np
from pathlib import Path

def load_config(config_path):
    """
    加载 YAML 配置文件
    
    Args:
        config_path: 配置文件路径
    
    Returns:
        配置字典
    """
    with open(config_path, 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)
    return config

def labelme_to_mask(json_path, output_dir, label_colors=None):
    """
    将 labelme 格式的 JSON 标注文件转换为 mask 图片
    
    Args:
        json_path: labelme JSON 文件路径
        output_dir: 输出 mask 图片的目录
        label_colors: 标签颜色映射字典，默认会为每个标签分配不同颜色
    """
    # 确保输出目录存在
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # 读取 JSON 文件
    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    # 获取图片尺寸
    height = data.get('imageHeight', 1080)
    width = data.get('imageWidth', 1920)
    
    # 创建空白 mask
    mask = np.zeros((height, width), dtype=np.uint8)
    
    # 处理标签颜色映射
    if label_colors is None:
        # 为每个标签分配不同颜色
        label_colors = {}
        shapes = data.get('shapes', [])
        labels = list(set([shape['label'] for shape in shapes]))
        
        # 为每个标签分配从 1 开始的颜色值
        for i, label in enumerate(labels, 1):
            label_colors[label] = i
    
    # 填充多边形
    shapes = data.get('shapes', [])
    for shape in shapes:
        label = shape['label']
        points = shape['points']
        shape_type = shape.get('shape_type', 'polygon')
        
        if shape_type == 'polygon':
            # 转换点格式
            pts = np.array(points, dtype=np.int32)
            pts = pts.reshape((-1, 1, 2))
            
            # 获取颜色
            color = label_colors.get(label, 1)
            
            # 填充多边形
            cv2.fillPoly(mask, [pts], color)
        elif shape_type == 'rectangle':
            # 处理矩形
            x1, y1 = points[0]
            x2, y2 = points[1]
            color = label_colors.get(label, 1)
            cv2.rectangle(mask, (int(x1), int(y1)), (int(x2), int(y2)), color, -1)
    
    # 生成输出文件名
    json_name = Path(json_path).name
    mask_name = json_name.replace('.json', '_mask.png')
    mask_path = output_dir / mask_name
    
    # 保存 mask
    cv2.imwrite(str(mask_path), mask)
    
    return mask_path

def process_directory(input_dir, output_dir, label_colors=None):
    """
    处理目录中的所有 labelme JSON 文件
    
    Args:
        input_dir: 输入目录，包含 JSON 文件
        output_dir: 输出目录
        label_colors: 标签颜色映射字典
    """
    input_dir = Path(input_dir)
    output_dir = Path(output_dir)
    
    # 遍历所有 JSON 文件
    for json_path in input_dir.glob('*.json'):
        try:
            mask_path = labelme_to_mask(json_path, output_dir, label_colors)
            print(f"Processed: {json_path.name} -> {mask_path.name}")
        except Exception as e:
            print(f"Error processing {json_path.name}: {str(e)}")

def batch_process_all_directories(base_dir, config_path=None):
    """
    批处理所有目录下的 JSON 文件
    
    Args:
        base_dir: 基础目录
        config_path: 配置文件路径
    """
    base_dir = Path(base_dir)
    
    # 加载配置
    label_colors = {}
    if config_path:
        config = load_config(config_path)
        label_colors = config.get('label_colors', {})
    
    # 定义目录映射
    directory_mappings = [
        ('src/1_liver/original_after_ct', 'src/1_liver/masks/original_after_ct'),
        ('src/1_liver/original_after_ct2', 'src/1_liver/masks/original_after_ct2'),
        ('src/1_liver/original_before_ct', 'src/1_liver/masks/original_before_ct'),
    ]
    
    # 处理每个目录对
    for input_subdir, output_subdir in directory_mappings:
        input_dir = base_dir / input_subdir
        output_dir = base_dir / output_subdir
        
        if input_dir.exists():
            print(f"\n====================================")
            print(f"Processing directory:")
            print(f"Input: {input_subdir}")
            print(f"Output: {output_subdir}")
            print(f"====================================")
            
            # 创建输出目录
            output_dir.mkdir(parents=True, exist_ok=True)
            
            # 处理目录
            process_directory(input_dir, output_dir, label_colors)
        else:
            print(f"\n====================================")
            print(f"Directory not found: {input_subdir}")
            print(f"====================================")

if __name__ == '__main__':
    # 示例用法
    import argparse
    
    parser = argparse.ArgumentParser(description='Convert labelme JSON to mask images')
    parser.add_argument('--base-dir', type=str, default='.', help='Base directory')
    parser.add_argument('--config', type=str, default='mask_config.yaml', help='YAML config file path')
    
    args = parser.parse_args()
    
    print("Starting batch processing...")
    print(f"Base directory: {args.base_dir}")
    print(f"Config file: {args.config}")
    
    # 执行批处理
    batch_process_all_directories(args.base_dir, args.config)
    
    print("\n====================================")
    print("Batch processing completed!")
    print("====================================")
