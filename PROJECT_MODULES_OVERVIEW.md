# LightGlue 项目模块功能说明

## 📌 项目概述

**LightGlue** 是一个基于深度学习的**局部特征匹配系统**，用于在不同图像间匹配稀疏的局部特征点。本项目基于 ICCV 2023 论文 [LightGlue: Local Feature Matching at Light Speed](https://arxiv.org/abs/2306.13643)，专门应用于**医学影像领域（肝脏3D重建）**。

**核心功能：**
- 使用神经网络自动匹配图像间的特征点
- 从少量人工标注自动生成大量伪标签（用于训练数据增强）
- 基于 2D-3D 对应点的相机位姿估计
- 支持多种特征提取器：DISK、SuperPoint、ALIKED、SIFT、DoGHardNet

---

## 🏗️ 项目架构

```
LightGlue/
├── 📁 lightglue/              # 核心算法模块（特征提取与匹配）
├── 📁 Schema/                 # 数据格式定义
├── 📁 src/                    # 数据目录（原始图像、点云、标注）
├── 📁 useful_scripts/          # 工具脚本（位姿估计等）
├── 📁 normalize/              # 点云归一化处理
├── 📁 dataenhance/            # 数据增强
├── 📁 Docs/                   # 按模块拆分的详细文档
├── 📄 generate_pseudo_labels.py  # 伪标签生成主脚本
├── 📄 main.py                 # 简单示例脚本
├── 📄 label_to_mask.py        # 标注转mask
├── 📄 benchmark.py            # 性能基准测试
└── 配置文件（config.yaml等）
```

---

## 📦 模块详细功能

### 1. **lightglue/** - 核心特征匹配算法模块

这是项目的核心模块，实现了 LightGlue 深度神经网络。

#### 关键文件：

**lightglue.py** - LightGlue 主网络架构
- 实现基于 Transformer 的特征匹配网络
- 支持自适应深度（early stopping）和宽度（point pruning）
- 集成 FlashAttention 加速推理
- 核心类：`LightGlue`、`TransformerLayer`、`SelfBlock`、`CrossBlock`、`MatchAssignment`

**disk.py** - DISK 特征提取器
- DISK (Deep Invariant and Salient Keypoints) 特征检测与描述
- 提取图像的关键点和描述符

**superpoint.py** - SuperPoint 特征提取器
- SuperPoint 特征检测与描述网络

**aliked.py** - ALIKED 特征提取器
- ALIKED (Accelerated Large-scale Image Keypoints Detection) 特征提取

**sift.py** - SIFT 特征提取器
- 传统 SIFT 特征提取实现

**dog_hardnet.py** - DoGHardNet 特征提取器
- Difference of Gaussian + HardNet 特征提取

**utils.py** - 工具函数
- `load_image()`: 加载并预处理图像
- `rbd()`: 移除批次维度
- `match_pair()`: 便捷的特征匹配接口

**viz2d.py** - 可视化工具
- 绘制特征匹配结果

---

### 2. **generate_pseudo_labels.py** - 伪标签生成主脚本

**功能：** 从少量人工标注自动生成大量伪标签，用于训练数据增强

**工作流程：**
1. **配置加载** - 读取 `config.yaml` 配置
2. **组件初始化** - 加载相机内参、3D点云、Schema格式
3. **特征提取器** - 初始化 DISK 提取器 + LightGlue 匹配器
4. **图像配对** - 每张图像与其前一张、后一张各配一对，只保留「源图有标注、目标图无标注」的配对；每次运行只向相邻帧传播一步，不会迭代扩散
5. **特征匹配** - 对每对图像提取并匹配特征
6. **伪标签生成** - 基于匹配结果生成目标图像的伪标签
7. **点云投影优化** - 使用位姿估计和点云投影优化伪标签准确性
8. **结果保存** - 输出 JSON 格式的伪标签文件

**关键函数：**
- `generate_pseudo_labels()`: 根据匹配结果生成伪标签
- `estimate_pose()`: 使用 solvePnPRansac 估算相机位姿
- `project_points()`: 将3D点投影到2D图像平面
- `process_directory()`: 处理单个目录的完整流程

---

### 3. **useful_scripts/pose_estimation.py** - 相机位姿估计

**功能：** 从 2D-3D 对应点计算相机位姿（旋转矩阵和平移向量）

**工作流程：**
1. 加载配置文件 `pose_estimation_config.yaml`
2. 解析 Schema 文件格式
3. 加载相机内参
4. 遍历 JSON 文件，读取 2D-3D 对应点
5. 使用 `solvePnPRansac` 算法计算位姿
6. 保存为 YAML 格式（包含旋转矩阵 R 和平移向量 t）

**关键函数：**
- `estimate_pose()`: 使用 OpenCV 的 PnP 算法计算位姿
- `read_points_from_json()`: 从 JSON 读取 2D-3D 点
- `save_pose_to_yaml()`: 保存位姿到 YAML

---

### 4. **label_to_mask.py** - 标注格式转换

**功能：** 将 labelme 格式的 JSON 标注转换为 mask 图像

**支持格式：**
- 多边形标注（polygon）
- 矩形标注（rectangle）

**输出：** PNG 格式的 mask 图像，每个标签用不同颜色值表示

---

### 5. **normalize/normalize_point_cloud.py** - 点云归一化

**功能：** 将 3D 点云模型归一化到统一坐标系

**处理流程：**
1. 加载 OBJ 格式的点云文件
2. 计算点云的包围盒（bounding box）
3. 根据包围盒将点云归一化到 [-1, 1] 范围
4. 保存归一化后的点云和包围盒参数

---

### 6. **dataenhance/create_more_pairs.py** - 数据增强

**功能：** 通过点云投影增强现有标注数据

**工作流程：**
1. 读取现有标注（JSON 格式）
2. 使用位姿估计将 3D 点云投影到 2D 图像
3. 生成新的 2D-3D 对应点
4. 保存增强后的标注

**应用场景：** 扩充训练数据集，提高模型泛化能力

---

### 7. **Schema/** - 数据格式定义

**ManualAnnotation.json** - 人工标注格式
```json
[
  {
    "2d": ["<norm_x>", "<norm_y>"],  // 归一化2D坐标
    "3d": ["<x>", "<y>", "<z>"],     // 3D世界坐标
    "name": "<image_name>",           // 图像名称
    "id": "<id>"                      // 点ID
  }
]
```

**MeshVisiblePoints.json** - 网格可见点格式
- 定义 3D 网格点在 2D 图像上的投影标注格式

---

### 8. **配置系统**

**config.yaml** - 伪标签生成配置
```yaml
device: "auto"                    # 运行设备
resize_size: [225, 400]          # 图像尺寸
filter_threshold: 0.1            # 特征匹配阈值
score_threshold: 0.6             # 分数阈值
min_pseudo_labels: 10            # 最小伪标签数量
max_num_keypoints: 2048          # 最大特征点数
point_cloud_path: "src/10th_norm/Liver.obj"  # 点云文件路径（用于位姿估计与投影）
annotation_schema: "Schema/ManualAnnotation.json"  # 输入标注格式
output_schema: "Schema/ManualAnnotation.json"      # 输出标注格式
```

**useful_scripts/pose_estimation_config.yaml** - 位姿估计配置
**dataenhance/create_more_pairs_config.yaml** - 数据增强配置
**normalize/normalize_point_cloud_config.yaml** - 点云归一化配置

---

### 9. **main.py** - 简单示例脚本

**功能：** 演示基本的特征匹配流程

**流程：**
1. 加载两张示例图像
2. 使用 DISK 提取特征
3. 使用 LightGlue 匹配特征
4. 过滤低分匹配
5. 保存匹配结果和可视化

---

### 10. **benchmark.py** - 性能基准测试

**功能：** 测试 LightGlue 在不同硬件上的性能

**测试维度：**
- 不同特征点数量（256, 512, 1024, 2048, 4096）
- 不同设备（CPU/GPU）
- 自适应 vs 非自适应模式
- 编译优化效果

**输出：** 延迟/吞吐量图表

---

## 🔄 典型工作流程

### 流程1：生成伪标签

```bash
# 1. 准备数据
- 放置医学图像到 src/ 目录
- 准备相机内参文件 src/CAM_K.yaml
- 准备肝脏点云模型（`config.yaml` 的 `point_cloud_path`，默认 src/10th_norm/Liver.obj，由 normalize/ 脚本生成）

# 2. 配置参数
编辑 config.yaml

# 3. 执行
python generate_pseudo_labels.py

# 4. 查看结果
输出保存在 config.yaml 的 output_dir 下（默认 src/pseudo_labels/<output>/）
```

### 流程2：估计相机位姿

```bash
# 1. 确保已生成伪标签
# 2. 配置参数
编辑 useful_scripts/pose_estimation_config.yaml

# 3. 执行
python useful_scripts/pose_estimation.py

# 4. 查看结果
输出保存在 src/poses/
```

### 流程3：数据增强

```bash
# 使用点云投影增强标注
python dataenhance/create_more_pairs.py
```

---

## 🧠 技术架构

### 特征提取器
- **DISK** (默认): 深度学习特征，性能最优
- **SuperPoint**: 经典深度学习特征
- **ALIKED**: 加速版深度学习特征
- **SIFT**: 传统特征
- **DoGHardNet**: 混合特征

### 特征匹配器
- **LightGlue**: 基于 Transformer 的图神经网络
  - 9层自注意力 + 交叉注意力
  - 自适应深度（early stopping）
  - 自适应宽度（point pruning）
  - FlashAttention 加速

### 位姿估计
- **OpenCV solvePnPRansac**: 鲁棒的 PnP 算法
- 支持 2D-3D 对应点输入
- 输出旋转矩阵 R 和平移向量 t

---

## 📊 数据格式

### 输入
- **图像**: JPG 格式医学图像
- **点云**: OBJ 格式 3D 模型
- **相机内参**: YAML 格式

### 输出
- **伪标签**: JSON 格式（2D-3D对应点）
- **位姿**: YAML 格式（旋转矩阵+平移向量）
- **Mask**: PNG 格式分割掩码

---

## 🔧 依赖项

```txt
torch / torchvision  # PyTorch 深度学习框架
kornia               # LightGlue 依赖的图像处理库
numpy                # 数值计算
opencv-python        # 位姿估计、点云投影、mask 生成
pyyaml               # 读取 YAML 配置与相机内参文件
matplotlib           # 可视化（可选）
```

---

## 📝 应用场景

1. **医学影像分析**: 肝脏3D重建
2. **视觉定位**: 基于特征匹配的相机定位
3. **3D重建**: Structure-from-Motion
4. **数据增强**: 生成训练数据的伪标签
5. **模型训练**: 为深度学习模型提供标注数据

---

## 🎯 项目特点

✅ **模块化设计**: 清晰的模块划分，易于扩展
✅ **配置驱动**: YAML 配置文件，参数可调
✅ **多特征支持**: 兼容多种特征提取器
✅ **GPU加速**: 支持 CUDA 加速推理
✅ **自适应机制**: 根据难度自动调整计算复杂度
✅ **鲁棒性强**: RANSAC 算法处理异常点
✅ **可视化**: 支持匹配结果可视化

---

## 🚀 性能

- **GPU (RTX 3080)**: 150 FPS @ 1024 keypoints, 50 FPS @ 4096 keypoints
- **CPU (i7 10700K)**: 20 FPS @ 512 keypoints
- 比 SuperGlue 快 4-10 倍

---

## 📖 参考文献

- [LightGlue 论文](https://arxiv.org/abs/2306.13643)
- [Glue Factory (训练代码)](https://github.com/cvg/glue-factory)
- [SuperPoint](https://arxiv.org/abs/1712.07629)
- [DISK](https://arxiv.org/abs/2006.13566)
- [ALIKED](https://arxiv.org/abs/2304.03608)

---

## 📄 许可证

Apache-2.0 License（部分组件有不同许可证）

---

**创建日期**: 2024
**维护者**: 基于 ETH Zurich CVG 团队的 LightGlue 项目
**应用领域**: 医学影像、3D重建、视觉定位