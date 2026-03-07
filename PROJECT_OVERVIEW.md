# 项目流程与使用指南

## 1. 项目概述

本项目基于 LightGlue 特征匹配算法，实现了从少量人工标注自动生成大量伪标签，并计算相机位姿的完整流程。项目主要用于医学影像领域的肝脏3D重建和分析。

### 核心功能
- 基于 LightGlue 的高精度特征匹配
- 从少量人工标注自动生成伪标签
- 利用点云投影优化伪标签
- 基于 2D-3D 对应点的相机位姿估计

## 2. 项目结构

```
LightGlue/
├── Schema/                # 标注格式定义文件
├── lightglue/             # LightGlue 核心算法实现
├── useful_scripts/        # 辅助脚本
│   ├── pose_estimation.py           # 位姿估计算法
│   └── pose_estimation_config.yaml  # 位姿估计配置文件
├── src/                   # 数据目录
│   ├── 1_liver/           # 肝脏数据
│   ├── pseudo_labels/     # 生成的伪标签
│   └── poses/             # 生成的位姿文件
├── config.yaml            # 伪标签生成配置文件
└── generate_pseudo_labels.py  # 伪标签生成主脚本
```

## 3. 项目流程

### 3.1 伪标签生成流程

1. **配置和数据加载**
   - 加载 `config.yaml` 配置文件
   - 加载相机内参和3D点云模型
   - 加载标注格式 Schema

2. **初始化组件**
   - 初始化 DISK 特征提取器
   - 初始化 LightGlue 特征匹配器

3. **遍历处理目录**
   - 处理配置文件中定义的每个目录
   - 收集有原始标注的图片作为源图片

4. **生成图片对**
   - 为每个源图片生成与相邻图片的配对（前一张和后一张）

5. **特征匹配**
   - 对每对图片提取特征并匹配
   - 过滤低质量匹配

6. **生成伪标签**
   - 根据源图片的标注和特征匹配结果生成目标图片的伪标签

7. **点云投影优化**
   - 使用相机内参和3D点云，通过位姿估计将3D点投影到2D图像
   - 优化伪标签，提高准确性

8. **保存伪标签**
   - 将生成的伪标签保存为JSON文件

### 3.2 位姿估计流程

1. **配置加载**
   - 加载 `pose_estimation_config.yaml` 配置文件
   - 读取输入输出目录、相机内参文件路径等参数

2. **Schema 解析**
   - 加载并解析 Schema 文件，支持不同格式的JSON数据

3. **相机内参加载**
   - 加载相机内参，构建相机矩阵

4. **遍历处理JSON文件**
   - 读取生成的伪标签JSON文件
   - 解析2D-3D对应点

5. **位姿计算**
   - 使用 `solvePnPRansac` 算法计算相机位姿
   - 处理异常点，提高鲁棒性

6. **保存位姿**
   - 将计算得到的位姿保存为YAML文件

## 4. 配置文件说明

### 4.1 伪标签生成配置 (`config.yaml`)

| 参数 | 说明 | 默认值 |
|------|------|--------|
| device | 运行设备 (auto/cuda/cpu) | auto |
| resize_size | 图像处理尺寸 [高度, 宽度] | [225, 400] |
| filter_threshold | 特征匹配过滤阈值 | 0.1 |
| score_threshold | 匹配分数阈值 | 0.3 |
| min_pseudo_labels | 最小伪标签数量 | 10 |
| src_dir | 源数据目录 | src |
| output_dir | 输出目录 | src/pseudo_labels |
| annotation_schema | 标注格式Schema文件 | Schema/MeshVisiblePoints.json |
| output_schema | 输出格式Schema文件 | Schema/MeshVisiblePoints.json |
| directories | 处理目录配置 | 见配置文件 |
| max_num_keypoints | 最大特征点数量 | 2048 |

### 4.2 位姿估计配置 (`useful_scripts/pose_estimation_config.yaml`)

| 参数 | 说明 | 默认值 |
|------|------|--------|
| input_dir | 输入目录（包含JSON文件） | ../src/pseudo_labels |
| output_dir | 输出目录（保存YAML文件） | ../src/poses |
| intrinsics_path | 相机内参文件路径 | ../src/CAM_K.yaml |
| schema_path | Schema文件路径 | ../Schema/MeshVisiblePoints.json |
| image_size | 图像尺寸（用于坐标转换） | width: 400, height: 225 |

## 5. 使用方法

### 5.1 生成伪标签

1. **准备数据**
   - 确保 `src` 目录下有医学影像数据
   - 确保 `src/CAM_K.yaml` 存在相机内参文件
   - 确保 `src/Liver.obj` 存在3D点云模型

2. **配置参数**
   - 编辑 `config.yaml` 文件，设置合适的参数

3. **运行伪标签生成**

   ```powershell
   python .\generate_pseudo_labels.py
   ```

4. **查看结果**
   - 生成的伪标签保存在 `src/pseudo_labels` 目录下

### 5.2 估计相机位姿

1. **准备数据**
   - 确保已生成伪标签（运行 `generate_pseudo_labels.py`）

2. **配置参数**
   - 编辑 `useful_scripts/pose_estimation_config.yaml` 文件，设置合适的参数

3. **运行位姿估计**

   ```powershell
   python .\useful_scripts\pose_estimation.py
   ```

4. **查看结果**
   - 生成的位姿文件保存在 `src/poses` 目录下

## 6. 技术细节

### 6.1 特征提取与匹配
- 使用 DISK 作为特征提取器，提取图像特征点和描述符
- 使用 LightGlue 作为特征匹配器，匹配两张图像的特征点
- LightGlue 采用自适应机制，根据图像对的难度调整计算复杂度

### 6.2 伪标签生成
- 基于源图片的标注和特征匹配结果，为目标图片生成伪标签
- 使用归一化坐标，确保不同尺寸图片的兼容性
- 通过点云投影优化伪标签，提高准确性

### 6.3 位姿估计
- 使用 `solvePnPRansac` 算法，根据2D-3D对应点计算相机位姿
- 支持不同格式的JSON数据，通过Schema解析实现
- 输出格式与示例YAML文件保持一致，便于后续使用

## 7. 输出格式

### 7.1 伪标签格式

伪标签以JSON格式保存，包含以下信息：
- 2D归一化坐标
- 3D坐标
- 图片名称
- 点ID

### 7.2 位姿文件格式

位姿以YAML格式保存，包含以下信息：
- 旋转矩阵 (R)
- 平移向量 (t)

## 8. 常见问题与解决方案

### 8.1 错误: `'>' not supported between instances of 'str' and 'int'`
- **原因**：标注文件中图片尺寸为字符串类型，与整数比较时出错
- **解决方案**：修改代码，始终使用配置文件中的 `resize_size`，不读取标注数据中的尺寸

### 8.2 错误: 输入目录不存在
- **原因**：配置文件中的路径设置不正确
- **解决方案**：检查配置文件中的路径设置，确保路径正确

### 8.3 位姿估计失败
- **原因**：伪标签中2D-3D对应点不足或质量差
- **解决方案**：确保生成的伪标签包含足够数量的高质量对应点

## 9. 性能优化

- **GPU加速**：默认使用GPU运行，提高处理速度
- **特征点数量**：根据硬件性能调整 `max_num_keypoints` 参数
- **自适应机制**：LightGlue的自适应机制可根据图像对的难度调整计算复杂度

## 10. 后续步骤

生成的伪标签和位姿文件可用于：
- 3D重建：使用位姿文件和点云模型进行3D重建
- 模型训练：使用伪标签训练深度学习模型
- 医学分析：基于3D模型进行肝脏分析和测量

## 11. 总结

本项目实现了从少量人工标注自动生成大量伪标签，并计算相机位姿的完整流程。通过使用 LightGlue 特征匹配算法和点云投影优化，提高了伪标签的准确性和生成效率。项目结构清晰，配置灵活，可根据具体需求进行调整。
