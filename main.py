import torch
import numpy as np
from lightglue import LightGlue, SuperPoint, DISK, SIFT, ALIKED, DoGHardNet
from lightglue.utils import load_image, rbd

# ============= 配置参数 =============
# filter_threshold: LightGlue 内部筛选阈值，范围 0-1，越大越严格
# 默认为 0.1，建议范围：0.1-0.5
FILTER_THRESHOLD = 0.3

# score_threshold: 额外的分数筛选阈值，只保留分数高于此值的匹配
# 设为 0 表示不额外筛选
SCORE_THRESHOLD = 0.9

# 图片 resize 尺寸 (高度, 宽度)，设为 None 表示不 resize
# 建议尺寸: (480, 800) 或 (640, 480)
RESIZE_SIZE = (480, 800)  # (高度, 宽度)
# ===================================

# 自动检测可用设备
device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
print(f'Using device: {device}')
print(f'Filter threshold: {FILTER_THRESHOLD}')
print(f'Score threshold: {SCORE_THRESHOLD}')

# SuperPoint+LightGlue（使用 DISK 特征）
extractor = DISK(max_num_keypoints=2048).eval().to(device)
# 设置 filter_threshold 来控制匹配的严格程度
matcher = LightGlue(features='disk', filter_threshold=FILTER_THRESHOLD).eval().to(device)

# 加载图像（带 resize）
print(f'\nLoading images...')
print(f'Resize to: {RESIZE_SIZE[1]}×{RESIZE_SIZE[0]} (width×height)')

# 先读取原始图片尺寸
from lightglue.utils import read_image
img0_original = read_image('src/1_liver/original_after_ct/0009.jpg')
img1_original = read_image('src/1_liver/original_after_ct/0010.jpg')
print(f'Original size - Image 0: {img0_original.shape[1]}×{img0_original.shape[0]}')
print(f'Original size - Image 1: {img1_original.shape[1]}×{img1_original.shape[0]}')

# 加载并 resize 图像
image0 = load_image('src/1_liver/original_after_ct/0009.jpg', resize=RESIZE_SIZE).to(device)
image1 = load_image('src/1_liver/original_after_ct/0010.jpg', resize=RESIZE_SIZE).to(device)
print(f'Resized size: {image0.shape[-1]}×{image0.shape[-2]} (width×height)')

print('\nExtracting features...')
feats0 = extractor.extract(image0)
feats1 = extractor.extract(image1)

print('Matching features...')
matches01 = matcher({'image0': feats0, 'image1': feats1})
feats0, feats1, matches01 = [rbd(x) for x in [feats0, feats1, matches01]]

# 获取匹配和分数
matches = matches01['matches']
scores = matches01['scores']

print(f'\n=== Initial Matching Results ===')
print(f'Number of matches before score filter: {len(matches)}')

# 根据分数进一步筛选
if SCORE_THRESHOLD > 0 and len(scores) > 0:
    mask = scores > SCORE_THRESHOLD
    matches = matches[mask]
    scores = scores[mask]
    print(f'Number of matches after score filter: {len(matches)}')

# 获取最终的匹配点
points0 = feats0['keypoints'][matches[..., 0]]
points1 = feats1['keypoints'][matches[..., 1]]

# 输出结果
print(f'\n=== Final Matching Results ===')
print(f'Number of matches: {len(matches)}')
if len(matches) > 0:
    print(f'Score range: [{scores.min().cpu().detach().numpy():.3f}, {scores.max().cpu().detach().numpy():.3f}]')
    print(f'First 5 matches (score, image0 -> image1):')
    for i in range(min(5, len(matches))):
        print(f'  [{scores[i].cpu().detach().numpy():.3f}] {points0[i].cpu().numpy()} -> {points1[i].cpu().numpy()}')

# 保存匹配点和分数到文件
np.save('matches_points0.npy', points0.cpu().numpy())
np.save('matches_points1.npy', points1.cpu().numpy())
np.save('matches_scores.npy', scores.cpu().detach().numpy())
print(f'\nMatches saved to:')
print(f'  matches_points0.npy')
print(f'  matches_points1.npy')
print(f'  matches_scores.npy')

# 可视化（可选）
try:
    from lightglue import viz2d
    import matplotlib.pyplot as plt
    
    print('\nGenerating visualization...')
    
    # 将图像移回 CPU 用于可视化
    img0 = image0.cpu()
    img1 = image1.cpu()
    
    # 创建可视化
    axes = viz2d.plot_images([img0, img1])
    viz2d.plot_matches(points0.cpu(), points1.cpu(), color='lime', lw=0.5)
    viz2d.add_text(0, f'Image 0\n{len(feats0["keypoints"])} keypoints', fs=12)
    viz2d.add_text(1, f'Image 1\n{len(feats1["keypoints"])} keypoints', fs=12)
    
    # 保存可视化结果
    plt.savefig('matches_visualization.png', dpi=150, bbox_inches='tight')
    print('Visualization saved to: matches_visualization.png')
    
except ImportError as e:
    print(f'\nVisualization skipped (missing dependency: {e})')
    print('You can install matplotlib with: uv pip install matplotlib')

print('\nDone!')