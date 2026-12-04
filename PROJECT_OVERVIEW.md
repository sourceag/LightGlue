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
├── Schema/                # 标注格式定义文件（ManualAnnotation.json / MeshVisiblePoints.json）
├── lightglue/             # 上游 LightGlue 核心算法实现（特征提取器 + 匹配器）
├── normalize/             # 点云归一化脚本与配置
├── dataenhance/           # 数据增强（点云投影加密标注）脚本与配置
├── useful_scripts/        # 辅助脚本
│   ├── pose_estimation.py           # 位姿估计算法
│   ├── pose_estimation_config.yaml  # 位姿估计配置文件
│   └── change_name.py / uniform_name.py  # 文件重命名工具
├── Docs/                  # 按模块拆分的详细文档
├── src/                   # 数据目录（已 gitignore，需本地准备）
│   ├── photo/             # 内镜图像（N_liver/segmentX/*.jpg）
│   ├── Nth_obj_files/     # 各器官原始网格
│   ├── Nth_norm/          # 归一化后的网格与 bbox_params.yaml
│   ├── pigN/              # 少量帧的人工标注
│   ├── build/             # 流程产出的每帧标签（含伪标签）
│   ├── enhanced_pigN/     # 数据增强输出的标签
│   └── poses/             # 生成的位姿文件
├── config.yaml            # 伪标签生成配置文件
├── generate_pseudo_labels.py  # 伪标签生成主脚本
├── label_to_mask.py       # labelme 标注转 mask（配置见 mask_config.yaml）
└── 项目说明文档.md          # 数据关系、内参、归一化与关键参数说明
```

## 3. 项目流程

整个流程的目标：每个视频分段只人工标注少量帧，最终得到**每一帧**的 2D-3D 伪标签和相机位姿。各步骤对应的脚本、配置文件和目录见 README 的「处理流程」。

### 3.1 点云归一化（`normalize/normalize_point_cloud.py`）

1. 加载 `normalize_point_cloud_config.yaml` 中 `input_dir` 下的所有 OBJ 文件
2. 对所有点云取共同包围盒，以包围盒中心为原点，把最长边等比缩放到 `target_range`（默认 [-1, 1]）
3. 把归一化后的网格写入 `output_dir`，并保存 `bbox_params.yaml`

### 3.2 人工标注（手工，仓库外）

1. 每个分段挑少量帧，在图像上点一个像素、在肝网格上点对应顶点，每帧约 10 对
2. 按 `Schema/ManualAnnotation.json` 的格式保存为 `src/pigN/segmentX/<帧号>.json`

### 3.3 人工标注加密（`dataenhance/create_more_pairs.py`）

1. 加载 `create_more_pairs_config.yaml`，读取相机内参和 Schema
2. 遍历 `input_root` 下的每个标注 JSON，取其中的 2D-3D 对应点
3. 用 `solvePnPRansac` 估计该帧位姿，再把整个肝脏点云投影到图像上，取落在图像内的点作为标签
4. 保存到 `output_root`，每帧从约 10 对加密为数千对

### 3.4 并入源标注目录（手工）

- 把 `src/enhanced_pigN/segmentX/` 中的标签改名为四位帧号（`13.json` → `0013.json`），放入 `src/build/pigN/segmentX/`

### 3.5 伪标签传播（`generate_pseudo_labels.py`）

1. **配置和数据加载**
   - 加载 `config.yaml` 配置文件
   - 加载相机内参和 3D 点云模型（`point_cloud_path`）
   - 加载标注格式 Schema

2. **初始化组件**
   - 初始化 DISK 特征提取器
   - 初始化 LightGlue 特征匹配器

3. **遍历处理目录**
   - 处理 `directories` 中定义的每个目录
   - 收集 `annotations` 目录下已有标注的帧作为源图片

4. **生成图片对**
   - 每张图片与其前一张、后一张各配一对，只保留「源图有标注、目标图无标注」的配对

5. **特征匹配**
   - 对每对图片提取特征并匹配
   - 过滤低质量匹配

6. **生成伪标签**
   - 根据源图片的标注和特征匹配结果生成目标图片的伪标签

7. **点云投影优化**
   - 使用相机内参和 3D 点云，通过位姿估计将 3D 点投影到 2D 图像
   - 以落在图像内的投影点作为最终伪标签，提高准确性

8. **保存伪标签**
   - 将生成的伪标签保存为 JSON 文件，与源标注放在同一目录（`src/build/`）
   - 每次运行只向相邻帧传播一步，反复运行直到整段每一帧都有标签

### 3.6 位姿估计流程（`useful_scripts/pose_estimation.py`）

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
| score_threshold | 匹配分数阈值 | 0.6 |
| min_pseudo_labels | 最小伪标签数量 | 10 |
| src_dir | 源数据目录 | src |
| output_dir | 输出目录 | src/pseudo_labels |
| annotation_schema | 输入标注格式Schema文件 | Schema/ManualAnnotation.json |
| output_schema | 输出格式Schema文件 | Schema/ManualAnnotation.json |
| directories | 处理目录配置（每项含 images / annotations / output） | 见配置文件 |
| max_num_keypoints | 最大特征点数量 | 2048 |
| point_cloud_path | 用于位姿估计与点云投影的肝脏点云 | src/10th_norm/Liver.obj |

### 4.2 位姿估计配置 (`useful_scripts/pose_estimation_config.yaml`)

| 参数 | 说明 | 默认值 |
|------|------|--------|
| input_dir | 输入目录（包含JSON文件） | ../src/build/pig10/segment2 |
| output_dir | 输出目录（保存YAML文件） | ../src/poses/pig10/segment2 |
| intrinsics_path | 相机内参文件路径 | ../src/CAM_K.yaml |
| schema_path | Schema文件路径 | ../Schema/ManualAnnotation.json |
| image_size | 图像尺寸（用于坐标转换） | width: 400, height: 225 |

以上路径均相对于 `useful_scripts/` 目录解析；`image_size` 必须与 `config.yaml` 的 `resize_size`（高 225 × 宽 400）保持一致。

## 5. 使用方法

按「项目流程」的顺序执行，下面以 pig10 的 segment2 为例。

### 5.1 准备数据

- 内镜图像放在 `src/photo/10_liver/segment2/`，器官网格放在 `src/10th_obj_files/`
- 确保 `src/CAM_K.yaml` 存在相机内参文件

### 5.2 点云归一化

1. 编辑 `normalize/normalize_point_cloud_config.yaml`，把 `input_dir` / `output_dir` 设为 `../src/10th_obj_files` / `../src/10th_norm`
2. 运行

   ```powershell
   python .\normalize\normalize_point_cloud.py
   ```

### 5.3 人工标注（手工）

- 在分段里挑少量帧，为每帧标注约 10 对「图像像素 ↔ 肝网格顶点」
- 按 `Schema/ManualAnnotation.json` 的格式保存为 `src/pig10/segment2/<帧号>.json`（`2d` 为归一化坐标，`3d` 为归一化点云坐标）

### 5.4 加密人工标注

1. 编辑 `dataenhance/create_more_pairs_config.yaml`，把 `input_root` / `output_root` 设为 `../src/pig10` / `../src/enhanced_pig10`，`point_cloud_path` 指向归一化后的肝脏点云
2. 运行

   ```powershell
   python .\dataenhance\create_more_pairs.py
   ```

### 5.5 并入源标注目录（手工）

- 把 `src/enhanced_pig10/segment2/` 中的 JSON 复制到 `src/build/pig10/segment2/`，再把文件名统一为四位帧号（`13.json` → `0013.json`）：

   ```powershell
   python .\useful_scripts\uniform_name.py -i src/build/pig10/segment2
   ```

### 5.6 伪标签传播

1. 编辑 `config.yaml`：`images` 设为 `photo/10_liver/segment2`，`annotations` 设为 `build/pig10/segment2`，`output` 设为 `pig10/segment2`，并把 `output_dir` 设为 `src/build`（与 `annotations` 同一目录）
2. 在**仓库根目录**反复运行（该脚本的路径都相对于当前工作目录）：

   ```powershell
   python .\generate_pseudo_labels.py
   ```

3. 每次运行向已有标注的两侧各推进一帧，日志末尾会打印 `Annotation coverage`；重复运行直到覆盖率达到 100%

### 5.7 估计相机位姿

1. 编辑 `useful_scripts/pose_estimation_config.yaml`，把 `input_dir` / `output_dir` 设为 `../src/build/pig10/segment2` / `../src/poses/pig10/segment2`
2. 运行

   ```powershell
   python .\useful_scripts\pose_estimation.py
   ```

### 5.8 其他工具

| 工具 | 命令 | 说明 |
|---|---|---|
| 标注转 mask | `python .\label_to_mask.py` | 读取 `mask_config.yaml`，把 labelme 格式的 JSON 标注转换为分割 mask |

除 `generate_pseudo_labels.py` 外，脚本的配置路径都相对于脚本自身所在目录解析。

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
- **原因**：伪标签中2D-3D对应点不足或质量差（每帧至少需要 4 对）
- **解决方案**：确保生成的伪标签包含足够数量的高质量对应点

### 8.4 错误: 运行 `generate_pseudo_labels.py` 时提示 `config.yaml` 或数据目录不存在
- **原因**：该脚本的路径都相对于当前工作目录解析
- **解决方案**：在仓库根目录运行该脚本

### 8.5 伪标签或位姿结果整体偏移
- **原因**：`config.yaml` 的 `resize_size`、`pose_estimation_config.yaml` 的 `image_size`、`create_more_pairs_config.yaml` 的 `window_size` 三处图像尺寸不一致
- **解决方案**：三处统一为高 225 × 宽 400（相机内参也是按该尺寸给出的）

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
