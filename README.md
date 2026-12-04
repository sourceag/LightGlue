# 基于 LightGlue 的肝脏内镜伪标签生成与相机位姿估计

本项目基于 [LightGlue](https://github.com/cvg/LightGlue)（ICCV 2023）特征匹配算法，实现了**从少量人工标注自动生成大量 2D-3D 伪标签，并估计每帧相机位姿**的完整流程，用于猪肝腹腔镜影像的肝脏 3D 重建与分析。

`lightglue/` 目录是上游 LightGlue 的推理代码（DISK / SuperPoint / ALIKED / SIFT / DoGHardNet 特征提取器 + LightGlue 匹配器），仓库中的其他脚本是本项目的数据处理流程。上游 LightGlue 的介绍见文末「[关于 LightGlue](#关于-lightglue)」。

## 处理流程

整个流程的目标：每个视频分段只人工标注少量帧，最终得到**每一帧**的 2D-3D 伪标签和相机位姿。

```
src/Nth_obj_files/*.obj ──① 归一化──▶ src/Nth_norm/*.obj（后面投影用的点云）

少量帧 ──② 人工标注──▶ src/pigN/segmentX/NN.json          每帧约 10 对
       ──③ 加密─────▶ src/enhanced_pigN/segmentX/NN.json  每帧数千对
       ──④ 改名并入─▶ src/build/pigN/segmentX/NNNN.json
       ──⑤ 传播─────▶ src/build/pigN/segmentX/ 其余每一帧  反复运行，每次向两侧各推进一帧
       ──⑥ 位姿─────▶ src/poses/pigN/segmentX/NNNN.yaml   R、t
```

| 步骤 | 类型 | 脚本 / 操作 | 配置文件 | 输入 → 输出 |
|---|---|---|---|---|
| ① 点云归一化 | 脚本 | `normalize/normalize_point_cloud.py` | `normalize/normalize_point_cloud_config.yaml` | `src/Nth_obj_files/*.obj` → `src/Nth_norm/*.obj` + `bbox_params.yaml` |
| ② 人工标注 | 手工（仓库外） | 每个分段挑少量帧，在图像上点一个像素、在肝网格上点对应顶点 | — | → `src/pigN/segmentX/NN.json`（ManualAnnotation 格式，每帧约 10 对） |
| ③ 人工标注加密 | 脚本 | `dataenhance/create_more_pairs.py` | `dataenhance/create_more_pairs_config.yaml` | `src/pigN/` 的人工标注 → `src/enhanced_pigN/`（每帧数千对） |
| ④ 并入源标注目录 | 手工 | 把加密后的标签改为四位帧号（`13.json` → `0013.json`），放入 `src/build/pigN/segmentX/` | — | → `src/build/pigN/segmentX/` |
| ⑤ 伪标签传播 | 脚本（反复运行） | `generate_pseudo_labels.py` | `config.yaml` | `src/photo/` 的图像 + `src/build/` 中已有标注的帧 → `src/build/` 中相邻帧的标签 |
| ⑥ 位姿估计 | 脚本 | `useful_scripts/pose_estimation.py` | `useful_scripts/pose_estimation_config.yaml` | `src/build/` 每帧标签 JSON → `src/poses/pigN/segmentX/*.yaml`（R、t） |

③ 对每个有人工标注的帧做「`solvePnPRansac` 求位姿 → 把整个肝脏点云投影到图像上」，取落在图像内的投影点作为标签，把每帧十个左右的点加密为数千个点，为 ⑤ 提供足够多的源标签。

⑤ 的核心逻辑：对每一对「有标注的帧 → 相邻的无标注帧」，用 DISK 提取特征、LightGlue 匹配两帧；把源帧上的每个标签点吸附到距离最近的匹配关键点，从而得到目标帧上的对应点（2D-3D 对应随之传播）。若对应点不少于 `min_pseudo_labels`（默认 10），则用 `solvePnPRansac` 估计目标帧的位姿，再把整个肝脏点云投影到该帧上，以落在图像内的投影点作为最终伪标签；位姿估计或投影失败、投影点不足时，退回使用匹配得到的标签。每次运行只向相邻帧传播一跳，所以要把 `annotations` 和输出都配到 `src/build/`，反复运行直到整段每一帧都有标签。

辅助脚本：

| 脚本 | 作用 |
|---|---|
| `label_to_mask.py` | 把 labelme 格式的 JSON 标注（多边形 / 矩形）转换为分割 mask PNG，配置见 `mask_config.yaml` |
| `useful_scripts/change_name.py`、`useful_scripts/uniform_name.py` | 把文件名统一为四位数字（如 `9.jpg` → `0009.jpg`） |
| `main.py` | 两张图像 DISK + LightGlue 匹配与可视化的示例 |
| `test_pose.py`、`simple_test.py` | 位姿估计 / 运行环境自测脚本 |
| `benchmark.py` | 上游 LightGlue 的性能基准脚本 |

## 目录结构

```
LightGlue/
├── lightglue/                   # 上游 LightGlue 推理代码
├── Schema/                      # 标签 JSON 格式定义（ManualAnnotation.json / MeshVisiblePoints.json）
├── normalize/                   # ① 点云归一化
├── dataenhance/                 # ③ 人工标注加密
├── useful_scripts/              # ⑥ 位姿估计、文件重命名工具（④）
├── Docs/                        # 按模块拆分的详细文档
├── assets/                      # 上游 README 用图
├── src/                         # 数据目录（已 gitignore，需本地准备）
├── generate_pseudo_labels.py    # ⑤ 伪标签传播主脚本
├── config.yaml                  # ⑤ 的配置
├── label_to_mask.py             # labelme 标注 → mask
├── mask_config.yaml             # label_to_mask 的配置
├── main.py / test_pose.py / simple_test.py / benchmark.py
├── PROJECT_OVERVIEW.md          # 流程与使用指南
├── PROJECT_MODULES_OVERVIEW.md  # 模块功能说明
└── 项目说明文档.md               # 数据关系、内参、归一化与关键参数
```

## 数据说明

`src/` 整体被 `.gitignore` 忽略，图像、网格、标注与位姿文件都需要在本地准备。更详细的说明见 [项目说明文档.md](项目说明文档.md)。

| 路径 | 内容 |
|---|---|
| `src/photo/N_liver/segmentX/*.jpg` | 内镜图像，按猪编号（1～10）和视频分段组织；处理时统一缩放到 225×400（高×宽） |
| `src/Nth_obj_files/*.obj` | 每头猪各器官的原始网格：肝脏、门静脉、肝静脉、胆囊、下腔静脉等 |
| `src/Nth_norm/*.obj`、`bbox_params.yaml` | ① 归一化到 [-1, 1] 的网格及包围盒参数；标签中的 `3d` 坐标都在这个坐标系下 |
| `src/pigN/segmentX/*.json` | ② 少量帧的人工标注（ManualAnnotation 格式，每帧十个左右的点） |
| `src/enhanced_pigN/segmentX/*.json` | ③ 的输出：人工标注经位姿估计 + 点云投影加密后的标签（每帧数千个点），需经 ④ 改名并入 `src/build/` |
| `src/build/pigN/segmentX/*.json` | ⑤ 伪标签传播的源标注目录兼输出目录：④ 并入的加密标注 + ⑤ 传播生成的伪标签，最终每帧一个 JSON（每帧数千个点）；位姿估计默认从这里读取 |
| `src/pseudo_labels/` | `generate_pseudo_labels.py` 配置文件里的默认输出目录；实际流程中把输出配到 `src/build/`（见 ⑤），此目录为空 |
| `src/poses/pigN/segmentX/*.yaml` | ⑥ 每帧相机位姿（旋转矩阵 R、平移向量 t） |
| `src/CAM_K.yaml` | 相机内参 `fx, fy, cx, cy`；所有图像共用一组，畸变按 0 处理 |

几条约定：

- **obj 是统一的 3D 参照，photo 是各视角的 2D 观测，pose 描述每个视角相对 obj 的位置**，内参负责 2D↔3D 的投影换算。
- 点云归一化：对同一头猪目录下的所有 OBJ 取**共同包围盒**，以包围盒中心为原点，把最长边等比缩放到 `target_range`（默认 [-1, 1]），各器官之间的相对位置保持不变。
- 标签中的 `2d` 为归一化坐标 [0, 1]，图像尺寸统一取 `config.yaml` 的 `resize_size`，不读标注文件里的尺寸。

## 环境安装

- Python 3.11 及以上（`requirements.txt` 中的固定版本要求 3.11+；仓库自带的 `.venv` 为 Python 3.13）
- 依赖固定在 `requirements.txt`（PyTorch 2.10，CUDA 13.0 构建）；没有 GPU 时 `device: auto` 会回退到 CPU

```bash
# 方式一：uv（仓库含 uv.lock）
uv sync

# 方式二：pip
python -m pip install -e .
```

## 使用方法

按「处理流程」的顺序执行，下面以 pig10 的 segment2 为例。

1. **准备数据**：把内镜图像放到 `src/photo/10_liver/segment2/`，器官网格放到 `src/10th_obj_files/`，并确认 `src/CAM_K.yaml` 存在。
2. **① 归一化点云**（已有 `src/10th_norm/` 时可跳过）：把 `normalize/normalize_point_cloud_config.yaml` 的 `input_dir` / `output_dir` 设为 `../src/10th_obj_files` / `../src/10th_norm`，然后运行
   ```bash
   python normalize/normalize_point_cloud.py
   ```
3. **② 人工标注**：在分段里挑少量帧，为每帧标注约 10 对「图像像素 ↔ 肝网格顶点」，按 `Schema/ManualAnnotation.json` 的格式保存为 `src/pig10/segment2/<帧号>.json`（`2d` 为归一化坐标，`3d` 为归一化点云坐标）。
4. **③ 加密人工标注**：把 `dataenhance/create_more_pairs_config.yaml` 的 `input_root` / `output_root` 设为 `../src/pig10` / `../src/enhanced_pig10`，`point_cloud_path` 指向归一化后的肝脏点云，然后运行
   ```bash
   python dataenhance/create_more_pairs.py
   ```
5. **④ 并入源标注目录**：把 `src/enhanced_pig10/segment2/` 中的 JSON 复制到 `src/build/pig10/segment2/`，再把文件名统一为四位帧号（`13.json` → `0013.json`）：
   ```bash
   python useful_scripts/uniform_name.py -i src/build/pig10/segment2
   ```
6. **⑤ 伪标签传播**：在 `config.yaml` 中把 `directories` 设为
   ```yaml
   - images: "photo/10_liver/segment2"
     annotations: "build/pig10/segment2"
     output: "pig10/segment2"
   ```
   并把 `output_dir` 设为 `"src/build"`（与 `annotations` 同一目录），然后在**仓库根目录**反复运行
   ```bash
   python generate_pseudo_labels.py
   ```
   每次运行向已有标注的两侧各推进一帧，日志末尾会打印 `Annotation coverage`；重复运行直到覆盖率达到 100%。
7. **⑥ 位姿估计**：把 `useful_scripts/pose_estimation_config.yaml` 的 `input_dir` / `output_dir` 设为 `../src/build/pig10/segment2` / `../src/poses/pig10/segment2`，然后运行
   ```bash
   python useful_scripts/pose_estimation.py
   ```

`generate_pseudo_labels.py` 的路径都相对于当前工作目录，必须在仓库根目录运行；其余脚本从自身所在目录解析配置文件中的相对路径。

## 配置参数（`config.yaml`）

| 参数 | 默认值 | 说明 |
|---|---|---|
| `device` | `auto` | 运行设备：`auto` / `cuda` / `cpu` |
| `resize_size` | `[225, 400]` | 图像统一缩放尺寸（高, 宽），也是 2D 归一化的基准 |
| `filter_threshold` | `0.1` | LightGlue 内部匹配过滤阈值，越大越严格 |
| `score_threshold` | `0.6` | 匹配分数的二次过滤阈值，`0` 表示不再过滤 |
| `min_pseudo_labels` | `10` | 保存一帧伪标签所需的最少点数 |
| `max_num_keypoints` | `2048` | 每张图最多提取的特征点数 |
| `point_cloud_path` | `src/10th_norm/Liver.obj` | 用于位姿估计与投影的肝脏点云 |
| `src_dir` / `output_dir` | `src` / `src/pseudo_labels` | 数据根目录 / 输出根目录；伪标签传播时把 `output_dir` 改为 `src/build`（见「使用方法」第 6 步） |
| `annotation_schema` / `output_schema` | `Schema/ManualAnnotation.json` | 输入、输出标签 JSON 的格式定义 |
| `directories` | — | 处理列表，每项包含 `images`（图像目录）、`annotations`（源标注目录）、`output`（输出子目录），分别相对 `src_dir` / `output_dir` |

其他配置文件：

- `useful_scripts/pose_estimation_config.yaml`：`input_dir`、`output_dir`、`intrinsics_path`、`schema_path`、`image_size`
- `dataenhance/create_more_pairs_config.yaml`：`input_root`、`output_root`、`intrinsics_path`、`window_size`、`min_points`、`point_cloud_path`
- `normalize/normalize_point_cloud_config.yaml`：`input_dir`、`output_dir`、`normalize_method`、`target_range`

## 输出格式

标签 JSON（`Schema/ManualAnnotation.json`，数组）：

```json
[
  { "2d": [0.0049, 0.0415], "3d": [-0.0742, -0.5961, 0.6807], "name": "0000.jpg", "id": 1 }
]
```

位姿 YAML（与 `src/example.yaml` 同格式）：

```yaml
R:
- 0.91849038 0.14467998 -0.36802600
- -0.22916040 0.95320551 -0.19719223
- 0.32227464 0.26545615 0.90866501
t:
- -0.39138924
- 0.27032119
- 2.94892946
```

## 注意事项

- **三处图像尺寸必须一致**：`config.yaml` 的 `resize_size`（高×宽 = 225×400）、`pose_estimation_config.yaml` 的 `image_size`（400×225）、`create_more_pairs_config.yaml` 的 `window_size`（400×225）。内参 `cx=200, cy=112.5` 也是按 400×225 给出的。
- **伪标签每次运行只向相邻帧传播一步**：每帧最多与前一张、后一张各配一对，同一次运行内不会迭代扩散。因此要把 `output_dir` 配到 `src/build`（与 `annotations` 同一目录）反复运行，每次向已有标注的两侧各推进一帧，直到日志中的 `Annotation coverage` 达到 100%。
- 位姿估计要求每帧至少 4 个 2D-3D 对应点；伪标签少于 `min_pseudo_labels` 的帧不会被保存。
- 2D 归一化约定：点云投影路径和位姿估计按 `x / 宽`、`y / 高`；特征匹配传播路径按 `x / (宽 - 1)`、`y / (高 - 1)`，两者相差不超过 1 个像素。

## 文档

- [项目说明文档.md](项目说明文档.md)：photo / obj / pose 三类数据的关系、内参、归一化与关键参数
- [PROJECT_OVERVIEW.md](PROJECT_OVERVIEW.md)：流程与使用指南
- [PROJECT_MODULES_OVERVIEW.md](PROJECT_MODULES_OVERVIEW.md)：各模块功能说明
- [Docs/](Docs/README.md)：按模块拆分的详细文档（核心算法、伪标签生成、位姿估计、数据增强、点云归一化、Schema、配置文件）

文档中提到的默认值以各 YAML 配置文件中的实际值为准。

## 关于 LightGlue

LightGlue 是一个轻量级的深度特征匹配网络，由 ETH Zurich CVG 的 Philipp Lindenberger、Paul-Edouard Sarlin 和 Marc Pollefeys 提出（ICCV 2023）：[论文](https://arxiv.org/abs/2306.13643) · [Colab](https://colab.research.google.com/github/cvg/LightGlue/blob/main/demo.ipynb) · [🤗 Demo](https://huggingface.co/spaces/ETH-CVG/LightGlue) · [Poster](https://psarlin.com/doc/LightGlue_ICCV2023_poster_compressed.pdf) · [⚙️ 训练代码](https://github.com/cvg/glue-factory)。它输入两张图像各自的关键点和描述子，输出对应点的索引；通过自适应地裁剪网络宽度（逐层剪枝关键点）和深度（提前停止），在简单图像对上速度很快，在困难图像对上也能保持精度。

<p align="center">
  <img src="assets/easy_hard.jpg" alt="example" width=80%>
  <br>
  <em>对简单图像对（上）快速收敛，对困难图像对（下）保留更多计算量。</em>
</p>

本项目用到的接口：

```python
from lightglue import LightGlue, DISK
from lightglue.utils import load_image, rbd

extractor = DISK(max_num_keypoints=2048).eval().cuda()
matcher = LightGlue(features='disk', filter_threshold=0.1).eval().cuda()

image0 = load_image('path/to/image_0.jpg', resize=(225, 400)).cuda()  # (3, H, W)，取值 [0, 1]
image1 = load_image('path/to/image_1.jpg', resize=(225, 400)).cuda()

feats0 = extractor.extract(image0)
feats1 = extractor.extract(image1)
matches01 = matcher({'image0': feats0, 'image1': feats1})
feats0, feats1, matches01 = [rbd(x) for x in [feats0, feats1, matches01]]  # 去掉 batch 维度

matches = matches01['matches']              # 对应点索引，形状 (K, 2)
points0 = feats0['keypoints'][matches[..., 0]]  # 图像 0 中的坐标，形状 (K, 2)
points1 = feats1['keypoints'][matches[..., 1]]  # 图像 1 中的坐标，形状 (K, 2)
```

可选参数：

- `n_layers`：自注意力 + 交叉注意力的层数，默认 9，层数越少越快但精度越低。
- `depth_confidence`：提前停止的阈值，默认 0.95，设为 -1 关闭。
- `width_confidence`：关键点剪枝的阈值，默认 0.99，设为 -1 关闭。
- `filter_threshold`：匹配置信度阈值，默认 0.1，调大可得到更少但更可靠的匹配。
- `flash`：FlashAttention，`torch >= 2.0` 时自动启用。

追求最高精度时可以关闭自适应机制并使用全部关键点：`DISK(max_num_keypoints=None)` 配合 `LightGlue(features='disk', depth_confidence=-1, width_confidence=-1)`。

上游公布的基准（RTX 3080）：1024 个关键点约 150 FPS，4096 个关键点约 50 FPS；CPU（i7 10700K）上 512 个关键点约 20 FPS。可在自己的机器上用 `python benchmark.py --device cuda` 复现。

<p align="center">
  <img src="assets/benchmark.png" alt="benchmark" width=80%>
</p>

相关资源：[hloc 视觉定位工具箱](https://github.com/cvg/Hierarchical-Localization/) · [LightGlue-ONNX](https://github.com/fabio-sim/LightGlue-ONNX) · [kornia 中的 LightGlue 实现](https://kornia.readthedocs.io/en/latest/feature.html#kornia.feature.LightGlue) · [Image Matching WebUI](https://github.com/Vincentqyw/image-matching-webui)

## 引用

如果 LightGlue 或本项目对你的工作有帮助，请考虑引用：

```txt
@inproceedings{lindenberger2023lightglue,
  author    = {Philipp Lindenberger and
               Paul-Edouard Sarlin and
               Marc Pollefeys},
  title     = {{LightGlue: Local Feature Matching at Light Speed}},
  booktitle = {ICCV},
  year      = {2023}
}
```

## 许可证

LightGlue 的代码与预训练权重以 [Apache-2.0 许可证](./LICENSE) 发布。[DISK](https://github.com/cvlab-epfl/disk) 同为 Apache-2.0；[SuperPoint](https://github.com/magicleap/SuperPointPretrainedNetwork/blob/master/LICENSE) 使用限制性许可证，包括其预训练权重和本仓库中的 [推理文件](./lightglue/superpoint.py)；[ALIKED](https://github.com/Shiaoming/ALIKED) 为 BSD-3-Clause 许可证。
