import os
import json
import yaml
import numpy as np
import torch
from typing import Dict, List, Optional, Tuple, Any, Union
from pathlib import Path
from lightglue import LightGlue, DISK
from lightglue.utils import load_image, rbd

# =================== 加载配置 ===================
def load_config(config_path: str = 'config.yaml') -> Dict[str, Any]:
    """
    加载并解析 YAML 配置文件。
    """
    with open(config_path, 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)
    return config

def load_camera_intrinsics(intrinsics_path: Path) -> Dict[str, float]:
    """
    加载相机内参文件。
    
    Args:
        intrinsics_path: 相机内参文件路径
        
    Returns:
        相机内参字典，包含 fx, fy, cx, cy
    """
    with open(intrinsics_path, 'r', encoding='utf-8') as f:
        data = yaml.safe_load(f)
    return data['intrinsics']

def load_point_cloud(obj_path: Path) -> np.ndarray:
    """
    加载点云文件（OBJ格式）。
    
    Args:
        obj_path: OBJ文件路径
        
    Returns:
        点云数组，shape (N, 3)
    """
    vertices = []
    with open(obj_path, 'r', encoding='utf-8') as f:
        for line in f:
            if line.startswith('v '):
                parts = line.strip().split()
                if len(parts) >= 4:
                    x = float(parts[1])
                    y = float(parts[2])
                    z = float(parts[3])
                    vertices.append([x, y, z])
    return np.array(vertices, dtype=np.float64)

# 加载并解析标注格式 schema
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
        schema_info['default_img_size'] = [450, 800]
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
        schema_info['format_name'] = 'mesh_visible_points'
    
    return schema_info

def load_annotation_schema(schema_path: str) -> Dict[str, Any]:
    """加载并解析标注格式 schema JSON 文件。"""
    schema_file = Path(schema_path)
    if not schema_file.exists():
        raise FileNotFoundError(f"Schema file not found: {schema_path}")
    
    with open(schema_file, 'r', encoding='utf-8') as f:
        schema_data = json.load(f)
    
    schema_info = parse_schema(schema_data)
    return schema_info

config = load_config()

# 设备选择
if config['device'] == 'auto':
    DEVICE = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
elif config['device'] == 'cuda':
    DEVICE = torch.device('cuda')
else:
    DEVICE = torch.device('cpu')

print(f'Using device: {DEVICE}')

# 从配置文件读取参数
RESIZE_SIZE = tuple(config['resize_size'])
FILTER_THRESHOLD = config['filter_threshold']
SCORE_THRESHOLD = config['score_threshold']
MIN_PSEUDO_LABELS = config.get('min_pseudo_labels', 1)
SRC_DIR = Path(config['src_dir'])
OUTPUT_DIR = Path(config['output_dir'])
DIRECTORIES = config['directories']
MAX_NUM_KEYPOINTS = config['max_num_keypoints']
ANNOTATION_SCHEMA_PATH = config.get('annotation_schema')
OUTPUT_SCHEMA_PATH = config.get('output_schema')

# 相机内参和点云文件路径
CAMERA_INTRINSICS_PATH = SRC_DIR / 'CAM_K.yaml'
POINT_CLOUD_PATH = SRC_DIR / 'Liver.obj'

# 加载标注格式 schema
ANNOTATION_SCHEMA = load_annotation_schema(ANNOTATION_SCHEMA_PATH)
OUTPUT_SCHEMA = load_annotation_schema(OUTPUT_SCHEMA_PATH)
print(f'Loaded annotation schema: {ANNOTATION_SCHEMA["format_name"]}')
print(f'Loaded output schema: {OUTPUT_SCHEMA["format_name"]}')

# 加载相机内参和点云
print('\nLoading camera intrinsics and point cloud...')
camera_intrinsics = load_camera_intrinsics(CAMERA_INTRINSICS_PATH)
point_cloud = load_point_cloud(POINT_CLOUD_PATH)
print(f'Loaded camera intrinsics: fx={camera_intrinsics["fx"]}, fy={camera_intrinsics["fy"]}, cx={camera_intrinsics["cx"]}, cy={camera_intrinsics["cy"]}')
print(f'Loaded point cloud: {len(point_cloud)} vertices')

# 创建输出目录结构
for dir_config in DIRECTORIES:
    output_path = OUTPUT_DIR / dir_config['output']
    output_path.mkdir(parents=True, exist_ok=True)
    print(f'Created output directory: {output_path}')

# 初始化特征提取器和匹配器
extractor = DISK(max_num_keypoints=MAX_NUM_KEYPOINTS).eval().to(DEVICE)
matcher = LightGlue(features='disk', filter_threshold=FILTER_THRESHOLD).eval().to(DEVICE)
print('\nInitialized extractor and matcher...')

# =================== 辅助函数 ===================
def load_annotations(annotation_path: Path, schema: Dict) -> Tuple[Optional[List[Dict]], Optional[Tuple[int, int]], Optional[Dict]]:
    """根据 schema 加载标注文件"""
    if not annotation_path.exists():
        return None, None, None
    
    with open(annotation_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    if schema['structure'] == 'array':
        annotations = data
        img_size = schema['default_img_size']
    else:
        data_path = schema['data_path']
        if data_path:
            annotations = data.get(data_path, [])
        else:
            annotations = []
        
        img_size_field = schema['img_size_field']
        if img_size_field:
            img_size = data.get(img_size_field, schema['default_img_size'])
        else:
            img_size = schema['default_img_size']
    
    return annotations, img_size, data

def get_image_pairs(image_paths: List[Path]) -> List[Tuple[Path, Path, str]]:
    """生成图片对，每个图片和它的前后图片配对"""
    pairs = []
    for i in range(len(image_paths)):
        source_img = image_paths[i]
        if i < len(image_paths) - 1:
            target_img_next = image_paths[i + 1]
            pairs.append((source_img, target_img_next, 'next'))
        if i > 0:
            target_img_prev = image_paths[i - 1]
            pairs.append((source_img, target_img_prev, 'prev'))
    return pairs

def normalize_coords(coords: Union[List[float], np.ndarray], width: int, height: int) -> List[float]:
    """将像素坐标转换为归一化坐标 [0, 1] 范围"""
    x, y = coords
    norm_x = x / (width - 1) if width > 1 else 0.0
    norm_y = y / (height - 1) if height > 1 else 0.0
    return [float(norm_x), float(norm_y)]

def denormalize_coords(norm_coords: Union[List[float], np.ndarray], width: int, height: int) -> List[float]:
    """将归一化坐标 [0, 1] 转换为像素坐标"""
    norm_x, norm_y = norm_coords
    x = norm_x * (width - 1) if width > 1 else 0
    y = norm_y * (height - 1) if height > 1 else 0
    return [x, y]

def match_images(
    source_img_path: Path,
    target_img_path: Path
) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
    """使用 LightGlue 匹配两张图片，返回匹配点和分数"""
    source_img = load_image(source_img_path, resize=RESIZE_SIZE).to(DEVICE)
    target_img = load_image(target_img_path, resize=RESIZE_SIZE).to(DEVICE)
    
    feats0 = extractor.extract(source_img)
    feats1 = extractor.extract(target_img)
    
    matches01 = matcher({'image0': feats0, 'image1': feats1})
    feats0, feats1, matches01 = [rbd(x) for x in [feats0, feats1, matches01]]
    
    matches = matches01['matches']
    scores = matches01['scores']
    
    if SCORE_THRESHOLD > 0 and len(scores) > 0:
        mask = scores > SCORE_THRESHOLD
        matches = matches[mask]
        scores = scores[mask]
    
    return matches, scores, feats0['keypoints'], feats1['keypoints']

def generate_pseudo_labels(
    source_annotations: List[Dict],
    source_keypoints: torch.Tensor,
    target_keypoints: torch.Tensor,
    matches: torch.Tensor,
    source_img_name: str,
    target_img_name: str,
    img_size: Tuple[int, int],
    schema: Dict
) -> List[Dict]:
    """根据图片匹配结果生成目标图片的伪标签"""
    pseudo_labels = []
    fields = schema['fields']
    
    match_map = {}
    for i, match in enumerate(matches):
        source_idx, target_idx = match
        match_map[int(source_idx)] = int(target_idx)
    
    for ann_idx, annotation in enumerate(source_annotations):
        norm_x, norm_y = annotation[fields['2d']]
        pixel_x, pixel_y = denormalize_coords([norm_x, norm_y], img_size[1], img_size[0])
        
        source_point = np.array([pixel_x, pixel_y])
        distances = np.linalg.norm(source_keypoints.cpu().numpy() - source_point, axis=1)
        closest_idx = int(np.argmin(distances))
        
        if closest_idx in match_map:
            target_idx = match_map[closest_idx]
            target_point = target_keypoints[target_idx].cpu().numpy()
            norm_target_x, norm_target_y = normalize_coords(target_point, img_size[1], img_size[0])
            target_pixel_x, target_pixel_y = denormalize_coords([norm_target_x, norm_target_y], img_size[1], img_size[0])
            
            pseudo_label = {}
            pseudo_label[fields['2d']] = [norm_target_x, norm_target_y]
            pseudo_label[fields['3d']] = annotation[fields['3d']]
            
            if 'pixel' in fields and 'pixel' in annotation:
                pseudo_label[fields['pixel']] = [target_pixel_x, target_pixel_y]
            
            for field_name in ['vertex_idx_liver', 'vertex_idx_global', 'patch_idx']:
                if field_name in fields and field_name in annotation:
                    pseudo_label[fields[field_name]] = annotation[field_name]
            
            pseudo_labels.append(pseudo_label)
    
    return pseudo_labels

def convert_to_output_format(pseudo_labels, target_img_name, input_schema, output_schema):
    """将伪标签转换为统一的输出格式"""
    output_labels = []
    
    input_fields = input_schema['fields']
    output_fields = output_schema['fields']
    
    for ann_idx, label in enumerate(pseudo_labels):
        output_label = {}
        
        if '2d' in input_fields and '2d' in output_fields:
            output_label[output_fields['2d']] = label[input_fields['2d']]
        
        if '3d' in input_fields and '3d' in output_fields:
            output_label[output_fields['3d']] = label[input_fields['3d']]
        
        if 'name' in output_fields:
            output_label[output_fields['name']] = target_img_name
        
        if 'id' in output_fields:
            output_label[output_fields['id']] = ann_idx + 1
        
        output_labels.append(output_label)
    
    if output_schema['output_template'] is not None:
        output_data = output_schema['output_template'].copy()
        output_data[output_schema['data_path']] = output_labels
        return output_data
    else:
        return output_labels

def estimate_pose(object_points, image_points, intrinsics):
    """
    估算位姿（旋转矩阵和平移向量）。
    
    Args:
        object_points: 3D点，shape (N, 3)
        image_points: 2D点（像素坐标），shape (N, 2)
        intrinsics: 相机内参
        
    Returns:
        (rmat, tvec): 旋转矩阵和平移向量，失败返回(None, None)
    """
    import cv2
    
    # 构建相机矩阵
    camera_matrix = np.array([
        [intrinsics['fx'], 0, intrinsics['cx']],
        [0, intrinsics['fy'], intrinsics['cy']],
        [0, 0, 1]
    ], dtype=np.float64)
    
    # 畸变系数（假设无畸变）
    dist_coeffs = np.zeros((5, 1), dtype=np.float64)
    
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
            return None, None
        
        # 将旋转向量转换为旋转矩阵
        rmat, _ = cv2.Rodrigues(rvec)
        return rmat, tvec
        
    except Exception as e:
        print(f"Error estimating pose: {e}")
        return None, None

def project_points(points_3d, rmat, tvec, intrinsics, img_size):
    """
    将3D点投影到2D图像平面。
    
    Args:
        points_3d: 3D点，shape (N, 3)
        rmat: 旋转矩阵
        tvec: 平移向量
        intrinsics: 相机内参
        img_size: 图像尺寸 (height, width)
        
    Returns:
        投影后的2D点列表，包含有效的点（在图像范围内）
    """
    import cv2
    
    # 构建相机矩阵
    camera_matrix = np.array([
        [intrinsics['fx'], 0, intrinsics['cx']],
        [0, intrinsics['fy'], intrinsics['cy']],
        [0, 0, 1]
    ], dtype=np.float64)
    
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
    
    # 过滤在图像范围内的点
    for i, (x, y) in enumerate(points_2d):
        if 0 <= x < img_size[1] and 0 <= y < img_size[0]:
            # 转换为归一化坐标
            norm_x = x / img_size[1]
            norm_y = y / img_size[0]
            valid_points.append({
                '2d': [norm_x, norm_y],
                '3d': points_3d[i].tolist()
            })
    
    return valid_points

# =================== 主流程 ===================
def process_directory(dir_config: Dict[str, str]) -> None:
    """处理单个目录的伪标签生成"""
    image_dir = dir_config['images']
    annotation_dir = dir_config['annotations']
    output_subdir = dir_config['output']
    output_dir = OUTPUT_DIR / output_subdir
    
    print(f'\n=== Processing directory: {image_dir} ===')
    print(f'Image directory: {SRC_DIR / image_dir}')
    print(f'Annotation directory: {SRC_DIR / annotation_dir}')
    
    if not (SRC_DIR / image_dir).exists():
        print(f'Image directory does not exist: {SRC_DIR / image_dir}')
        return
    
    if not (SRC_DIR / annotation_dir).exists():
        print(f'Annotation directory does not exist: {SRC_DIR / annotation_dir}')
        return
    
    image_paths = []
    for file in os.listdir(SRC_DIR / image_dir):
        if file.endswith('.jpg'):
            image_paths.append(SRC_DIR / image_dir / file)
    
    image_paths.sort(key=lambda x: x.name)
    print(f'Found {len(image_paths)} images')
    
    # 收集所有已有的标注文件（包括原始标注和之前生成的伪标签）
    def get_annotation_for_image(img_path: Path) -> Tuple[Optional[Path], Optional[str]]:
        """获取图片对应的标注文件路径和来源类型（'source'或'output'）"""
        img_num = img_path.name.replace('.jpg', '')
        img_num_stripped = img_num.lstrip('0')
        
        # 检查原始标注目录
        source_ann_names = [
            f'{img_num}_mesh_visible_points.json',
            f'{img_num_stripped}_mesh_visible_points.json',
            f'{img_num}.json',
            f'{img_num_stripped}.json',
        ]
        
        for ann_name in source_ann_names:
            test_path = SRC_DIR / annotation_dir / ann_name
            if test_path.exists():
                return test_path, 'source'
        
        # 检查输出目录（已生成的伪标签）
        target_ann_name = img_path.name.replace('.jpg', '.json')
        output_path = output_dir / target_ann_name
        if output_path.exists():
            return output_path, 'output'
        
        return None, None
    
    def auto_detect_schema_and_load(annotation_path: Path) -> Tuple[Optional[List[Dict]], Optional[Tuple[int, int]], Optional[Dict], Dict]:
        """自动检测标注文件格式并加载，返回(annotations, img_size, data, used_schema)"""
        if not annotation_path.exists():
            return None, None, None, None
        
        with open(annotation_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # 自动检测数据结构
        if isinstance(data, list):
            # 数组格式 - 使用 OUTPUT_SCHEMA
            used_schema = OUTPUT_SCHEMA
            annotations = data
            img_size = used_schema['default_img_size']
        else:
            # 对象格式 - 使用 ANNOTATION_SCHEMA
            used_schema = ANNOTATION_SCHEMA
            data_path = used_schema['data_path']
            if data_path:
                annotations = data.get(data_path, [])
            else:
                annotations = []
            
            img_size_field = used_schema['img_size_field']
            if img_size_field:
                img_size = data.get(img_size_field, used_schema['default_img_size'])
            else:
                img_size = used_schema['default_img_size']
        
        return annotations, img_size, data, used_schema
    
    # 只从原始标注生成邻近图片的伪标签，不进行迭代
    print('\n--- Generating pseudo labels from original annotations ---')
    
    # 只收集有原始标注的图片（ann_type == 'source'）
    source_images = []
    for img_path in image_paths:
        ann_path, ann_type = get_annotation_for_image(img_path)
        if ann_path and ann_type == 'source':
            source_images.append(img_path)
    
    print(f'Found {len(source_images)} images with original annotations')
    
    # 生成图片对：从有原始标注的图片到邻近未标注的图片
    image_pairs = []
    for img_path in source_images:
        img_num = int(img_path.name.replace('.jpg', ''))
        
        # 生成前后相邻的图片对
        for delta in [-1, 1]:
            target_num = img_num + delta
            target_img_name = f'{target_num:04d}.jpg'
            target_img_path = img_path.parent / target_img_name
            
            if target_img_path.exists():
                # 检查目标图片是否已有标注
                target_ann_path, _ = get_annotation_for_image(target_img_path)
                if not target_ann_path:
                    image_pairs.append((img_path, target_img_path))
        
        # 处理每对图片
        for source_img_path, target_img_path in image_pairs:
            source_ann_path, source_ann_type = get_annotation_for_image(source_img_path)
            target_ann_path, target_ann_type = get_annotation_for_image(target_img_path)
            
            # 只有当源图片有标注而目标图片没有标注时才处理
            if source_ann_path and not target_ann_path:
                source_img_name = source_img_path.name
                target_img_name = target_img_path.name
                print(f'Processing pair: {source_img_name} -> {target_img_name}')
                
                # 自动检测并加载源图片的标注
                source_annotations, img_size, source_data, used_schema = auto_detect_schema_and_load(source_ann_path)
                if not source_annotations:
                    print(f'No annotations found for {source_img_name}')
                    continue
                
                try:
                    # 匹配图片
                    matches, scores, source_keypoints, target_keypoints = match_images(source_img_path, target_img_path)
                    print(f'Found {len(matches)} matches')
                    
                    if len(matches) == 0:
                        print(f'No valid matches found')
                        continue
                    
                    # 生成伪标签 - 使用检测到的 schema
                    pseudo_labels = generate_pseudo_labels(
                        source_annotations, 
                        source_keypoints, 
                        target_keypoints, 
                        matches, 
                        source_img_name, 
                        target_img_name,
                        img_size,
                        used_schema
                    )
                    
                    if pseudo_labels:
                        # 检查伪标签数量是否达到最低要求
                        if len(pseudo_labels) >= MIN_PSEUDO_LABELS:
                            # 使用相机内参和点云投影生成更准确的标签
                            print(f'Using point cloud projection for more accurate labels...')
                            
                            # 准备3D点和2D点用于位姿估算
                            object_points = []
                            image_points = []
                            
                            for label in pseudo_labels:
                                if '3d' in label and '2d' in label:
                                    # 3D点
                                    object_points.append(label['3d'])
                                    # 2D点（归一化坐标转换为像素坐标）
                                    norm_x, norm_y = label['2d']
                                    pixel_x = norm_x * img_size[1]
                                    pixel_y = norm_y * img_size[0]
                                    image_points.append([pixel_x, pixel_y])
                            
                            if len(object_points) >= 4:
                                # 估算位姿
                                rmat, tvec = estimate_pose(
                                    np.array(object_points),
                                    np.array(image_points),
                                    camera_intrinsics
                                )
                                
                                if rmat is not None and tvec is not None:
                                    # 使用点云投影生成更准确的标签
                                    projected_points = project_points(
                                        point_cloud,
                                        rmat,
                                        tvec,
                                        camera_intrinsics,
                                        img_size
                                    )
                                    
                                    if len(projected_points) >= MIN_PSEUDO_LABELS:
                                        # 使用投影的点作为最终标签
                                        final_labels = projected_points
                                        print(f'Projected {len(final_labels)} points from point cloud')
                                    else:
                                        # 如果投影点不足，使用原始伪标签
                                        final_labels = pseudo_labels
                                        print(f'Using original pseudo labels (projection only got {len(projected_points)} points)')
                                else:
                                    # 位姿估算失败，使用原始伪标签
                                    final_labels = pseudo_labels
                                    print(f'Pose estimation failed, using original pseudo labels')
                            else:
                                # 点不足，使用原始伪标签
                                final_labels = pseudo_labels
                                print(f'Not enough points for pose estimation, using original pseudo labels')
                            
                            # 保存最终标签
                            target_ann_name = target_img_name.replace('.jpg', '.json')
                            output_path = output_dir / target_ann_name
                            
                            # 转换为输出格式
                            output_data = []
                            for ann_idx, label in enumerate(final_labels):
                                output_label = {
                                    '2d': label.get('2d', [0, 0]),
                                    '3d': label.get('3d', [0, 0, 0]),
                                    'name': target_img_name,
                                    'id': ann_idx + 1
                                }
                                output_data.append(output_label)
                            
                            with open(output_path, 'w', encoding='utf-8') as f:
                                json.dump(output_data, f, indent=2, ensure_ascii=False)
                            
                            print(f'Generated pseudo labels for {target_img_name}: {len(final_labels)} points')
                        else:
                            print(f'Skipping {target_img_name}: only {len(pseudo_labels)} points (need at least {MIN_PSEUDO_LABELS})')
                    else:
                        print(f'No pseudo labels generated')
                        
                except Exception as e:
                    print(f'Error processing pair {source_img_name} -> {target_img_name}: {str(e)}')
                    continue
    
    # 统计最终生成的伪标签数量
    generated_count = 0
    for img_path in image_paths:
        ann_path, _ = get_annotation_for_image(img_path)
        if ann_path:
            generated_count += 1
    
    print(f'\n--- Final Results ---')
    print(f'Total images: {len(image_paths)}')
    print(f'Images with annotations: {generated_count}')
    print(f'Annotation coverage: {generated_count / len(image_paths) * 100:.1f}%')

# =================== 执行 ===================
def main() -> None:
    """主函数：执行伪标签生成的完整流程"""
    print('=' * 60)
    print('Starting pseudo label generation...')
    print(f'Working directory: {os.getcwd()}')
    print(f'Source directory: {SRC_DIR}')
    print(f'Output directory: {OUTPUT_DIR}')
    print('=' * 60)
    
    for dir_config in DIRECTORIES:
        process_directory(dir_config)
    
    print('\n' + '=' * 60)
    print('=== Pseudo label generation completed! ===')
    print('=' * 60)

if __name__ == '__main__':
    main()