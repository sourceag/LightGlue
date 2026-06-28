# LightGlue 核心算法模块

## 模块概述

`lightglue/` 目录实现了 LightGlue 深度神经网络，这是一个基于 Transformer 的局部特征匹配系统，用于在不同图像间匹配稀疏的局部特征点。本项目基于 ICCV 2023 论文 [LightGlue: Local Feature Matching at Light Speed](https://arxiv.org/abs/2306.13643)。

## 核心架构

### 1. 主要组件

#### LightGlue 主网络 (`lightglue.py`)

LightGlue 的核心是一个基于图神经网络的特征匹配器，采用 Transformer 架构实现特征点之间的高效匹配。

**核心类：**

- **`LightGlue`**: 主网络类
  - 默认配置：
    - `input_dim`: 256（输入描述符维度）
    - `descriptor_dim`: 256（描述符维度）
    - `n_layers`: 9（Transformer 层数）
    - `num_heads`: 4（注意力头数）
    - `flash`: True（启用 FlashAttention 加速）
    - `depth_confidence`: 0.95（早停阈值）
    - `width_confidence`: 0.99（点剪枝阈值）
    - `filter_threshold`: 0.1（匹配过滤阈值）

**关键特性：**

1. **自适应深度（Early Stopping）**
   - 根据置信度阈值动态决定推理层数
   - 简单图像对可以提前停止，节省计算
   - 置信度阈值随层数递减：`threshold = 0.8 + 0.1 * exp(-4.0 * layer_index / n_layers)`

2. **自适应宽度（Point Pruning）**
   - 根据匹配置信度动态移除低质量特征点
   - 仅在特征点数量超过阈值时启用（GPU: 1024, Flash: 1536）
   - 保留高置信度和高匹配分数的点

3. **FlashAttention 加速**
   - 支持 PyTorch 2.0+ 的 scaled_dot_product_attention
   - 可选的 FlashAttention 后端
   - 显著提升推理速度

4. **混合精度支持**
   - 通过 `mp` 参数启用混合精度推理
   - 使用 `torch.autocast` 自动处理

**前向传播流程：**

```python
def _forward(self, data: dict) -> dict:
    # 1. 归一化关键点坐标到 [-1, 1]
    kpts0 = normalize_keypoints(kpts0, size0)
    kpts1 = normalize_keypoints(kpts1, size1)
    
    # 2. 输入投影（如果维度不匹配）
    desc0 = self.input_proj(desc0)
    desc1 = self.input_proj(desc1)
    
    # 3. 位置编码
    encoding0 = self.posenc(kpts0)
    encoding1 = self.posenc(kpts1)
    
    # 4. Transformer 层迭代
    for i in range(n_layers):
        # 自注意力 + 交叉注意力
        desc0, desc1 = self.transformers[i](desc0, desc1, encoding0, encoding1)
        
        # 早停检查
        if do_early_stop:
            if self.check_if_stop(token0, token1, i, m + n):
                break
        
        # 点剪枝
        if do_point_pruning:
            # 移除低置信度点
            ...
    
    # 5. 匹配分配
    scores, _ = self.log_assignment[i](desc0, desc1)
    
    # 6. 过滤匹配
    m0, m1, mscores0, mscores1 = filter_matches(scores, threshold)
    
    return {
        "matches0": m0,  # 图像0的匹配索引
        "matches1": m1,  # 图像1的匹配索引
        "matching_scores0": mscores0,  # 匹配置信度
        "stop": i + 1,  # 停止层数
        ...
    }
```

**支持的特征提取器：**

```python
features = {
    "superpoint": {"weights": "superpoint_lightglue", "input_dim": 256},
    "disk": {"weights": "disk_lightglue", "input_dim": 128},
    "aliked": {"weights": "aliked_lightglue", "input_dim": 128},
    "sift": {"weights": "sift_lightglue", "input_dim": 128, "add_scale_ori": True},
    "doghardnet": {"weights": "doghardnet_lightglue", "input_dim": 128, "add_scale_ori": True},
}
```

#### Transformer 层 (`TransformerLayer`)

每个 Transformer 层包含：

1. **自注意力块 (`SelfBlock`)**
   - 多头自注意力机制
   - 旋转位置编码（RoPE）
   - 前馈网络（FFN）

2. **交叉注意力块 (`CrossBlock`)**
   - 多头交叉注意力
   - 双向信息传递
   - 前馈网络

**注意力机制：**

```python
class Attention(nn.Module):
    def forward(self, q, k, v, mask=None):
        # 1. FlashAttention（如果可用）
        if self.enable_flash and q.device.type == "cuda":
            return F.scaled_dot_product_attention(q, k, v, attn_mask=mask)
        
        # 2. 标准注意力
        sim = torch.einsum("...id,...jd->...ij", q, k) * scale
        attn = F.softmax(sim, -1)
        return torch.einsum("...ij,...jd->...id", attn, v)
```

#### 匹配分配 (`MatchAssignment`)

将描述符转换为匹配矩阵：

```python
class MatchAssignment(nn.Module):
    def forward(self, desc0, desc1):
        # 1. 最终投影
        mdesc0 = self.final_proj(desc0)
        mdesc1 = self.final_proj(desc1)
        
        # 2. 计算相似度
        sim = torch.einsum("bmd,bnd->bmn", mdesc0, mdesc1)
        
        # 3. 计算匹配置信度
        z0 = self.matchability(desc0)
        z1 = self.matchability(desc1)
        
        # 4. 双 softmax + 置信度
        scores = sigmoid_log_double_softmax(sim, z0, z1)
        return scores, sim
```

#### 位置编码 (`LearnableFourierPositionalEncoding`)

使用可学习的傅里叶特征进行位置编码：

```python
class LearnableFourierPositionalEncoding(nn.Module):
    def forward(self, x):
        projected = self.Wr(x)
        cosines, sines = torch.cos(projected), torch.sin(projected)
        emb = torch.stack([cosines, sines], 0)
        return emb.repeat_interleave(2, dim=-1)
```

### 2. 工具函数 (`utils.py`)

**图像处理：**

- **`load_image()`**: 加载并预处理图像
- **`read_image()`**: 读取图像文件
- **`resize_image()`**: 调整图像尺寸
- **`numpy_image_to_torch()`**: 转换为 PyTorch 张量

**批处理：**

- **`batch_to_device()`**: 将批次数据移动到指定设备
- **`rbd()`**: 移除批次维度（Remove Batch Dimension）

**匹配接口：**

- **`match_pair()`**: 便捷的特征匹配接口

```python
def match_pair(extractor, matcher, image0, image1, device="cpu"):
    feats0 = extractor.extract(image0)
    feats1 = extractor.extract(image1)
    matches01 = matcher({"image0": feats0, "image1": feats1})
    return [batch_to_device(rbd(x), device) for x in [feats0, feats1, matches01]]
```

### 3. 特征提取器

#### DISK (`disk.py`)

DISK (Deep Invariant and Salient Keypoints) 是默认的特征提取器。

**特点：**
- 基于深度学习的特征检测和描述
- 128 维描述符
- 支持非极大值抑制（NMS）
- 可配置最大特征点数量

**实现：**

```python
class DISK(Extractor):
    def forward(self, data):
        image = data["image"]
        # 使用 Kornia 的 DISK 模型
        features = self.model(
            image,
            n=self.conf.max_num_keypoints,
            window_size=self.conf.nms_window_size,
            score_threshold=self.conf.detection_threshold,
        )
        return {
            "keypoints": keypoints,
            "keypoint_scores": scores,
            "descriptors": descriptors,
        }
```

#### SuperPoint (`superpoint.py`)

经典的深度学习特征提取器。

**特点：**
- 256 维描述符
- 共享编码器架构
- 密集关键点检测
- 自监督训练

**架构：**

```python
class SuperPoint(Extractor):
    def forward(self, data):
        # 1. 共享编码器
        x = self.relu(self.conv1a(image))
        x = self.pool(x)
        # ... 多层卷积
        
        # 2. 关键点检测
        scores = self.convPb(cPa)
        scores = simple_nms(scores, nms_radius)
        
        # 3. 描述符提取
        descriptors = self.convDb(cDa)
        descriptors = sample_descriptors(keypoints, descriptors)
        
        return {"keypoints": keypoints, "descriptors": descriptors}
```

#### ALIKED (`aliked.py`)

加速版大规模图像关键点检测。

**特点：**
- 128 维描述符
- 可变形卷积网络（DCN）
- 软关键点检测
- 高效的描述符学习

**架构：**

```python
class ALIKED(Extractor):
    def forward(self, data):
        # 1. 特征编码
        feature_map, score_map = self.extract_dense_map(image)
        
        # 2. 关键点检测（DKD）
        keypoints, kptscores, _ = self.dkd(score_map)
        
        # 3. 描述符提取（SDDH）
        descriptors, _ = self.desc_head(feature_map, keypoints)
        
        return {"keypoints": keypoints, "descriptors": descriptors}
```

#### SIFT (`sift.py`)

传统 SIFT 特征提取器。

**特点：**
- 支持 OpenCV 和 pycolmap 后端
- 128 维描述符
- 尺度空间检测
- 旋转不变性

**实现：**

```python
class SIFT(Extractor):
    def forward(self, data):
        image = rgb_to_grayscale(data["image"])
        
        if self.conf.backend == "opencv":
            keypoints, scores, scales, angles, descriptors = run_opencv_sift(
                self.sift, image
            )
        elif self.conf.backend.startswith("pycolmap"):
            detections, descriptors = self.sift.extract(image)
            keypoints = detections[:, :2]
            scales, angles = detections[:, -2:].T
        
        # 可选：RootSIFT 归一化
        if self.conf.rootsift:
            descriptors = sift_to_rootsift(descriptors)
        
        return {"keypoints": keypoints, "descriptors": descriptors}
```

### 4. 可视化工具 (`viz2d.py`)

提供匹配结果的可视化功能：

- `plot_images()`: 绘制图像
- `plot_matches()`: 绘制匹配线
- `add_text()`: 添加文本标注

## 性能优化

### 1. 编译优化

```python
# 使用 torch.compile 加速推理
model.compile(
    mode="reduce-overhead",
    static_lengths=[256, 512, 768, 1024, 1280, 1536]
)
```

### 2. GPU 加速

- 自动检测 CUDA 可用性
- 支持混合精度推理
- FlashAttention 加速

### 3. 自适应机制

- **早停**: 简单图像对提前停止
- **点剪枝**: 动态移除低质量点
- **置信度阈值**: 随层数动态调整

## 使用示例

```python
from lightglue import LightGlue, DISK
from lightglue.utils import load_image, rbd

# 初始化
extractor = DISK(max_num_keypoints=2048).eval().to(device)
matcher = LightGlue(features='disk', filter_threshold=0.1).eval().to(device)

# 加载图像
image0 = load_image('image0.jpg', resize=(225, 400)).to(device)
image1 = load_image('image1.jpg', resize=(225, 400)).to(device)

# 特征提取
feats0 = extractor.extract(image0)
feats1 = extractor.extract(image1)

# 特征匹配
matches01 = matcher({'image0': feats0, 'image1': feats1})

# 移除批次维度
feats0, feats1, matches01 = [rbd(x) for x in [feats0, feats1, matches01]]

# 获取匹配结果
matches = matches01['matches']
scores = matches01['scores']
```

## 参考文献

- [LightGlue 论文](https://arxiv.org/abs/2306.13643)
- [SuperPoint](https://arxiv.org/abs/1712.07629)
- [DISK](https://arxiv.org/abs/2006.13566)
- [ALIKED](https://arxiv.org/abs/2304.03608)
