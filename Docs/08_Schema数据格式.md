# Schema 数据格式

## 模块概述

`Schema/` 目录定义了项目中使用的数据格式。Schema 文件用于描述 JSON 数据的结构，支持不同格式的标注数据解析。

## 目录结构

```
Schema/
├── ManualAnnotation.json      # 人工标注格式
└── MeshVisiblePoints.json     # 网格可见点格式
```

## 数据格式

### 1. ManualAnnotation.json（人工标注格式）

**格式：** 数组格式

```json
[
  {
    "2d": ["<norm_x>", "<norm_y>"],
    "3d": ["<x>", "<y>", "<z>"],
    "name": "<image_name>",
    "id": "<id>"
  }
]
```

**字段说明：**

| 字段 | 类型 | 说明 | 示例 |
|------|------|------|------|
| `2d` | array[float] | 归一化 2D 坐标 [x, y]，范围 [0, 1] | [0.5, 0.3] |
| `3d` | array[float] | 3D 世界坐标 [x, y, z] | [1.0, 2.0, 3.0] |
| `name` | string | 图像名称 | "image001.jpg" |
| `id` | int | 点 ID | 1 |

**示例：**

```json
[
  {
    "2d": [0.5, 0.3],
    "3d": [1.0, 2.0, 3.0],
    "name": "image001.jpg",
    "id": 1
  },
  {
    "2d": [0.6, 0.4],
    "3d": [2.0, 3.0, 4.0],
    "name": "image001.jpg",
    "id": 2
  }
]
```

### 2. MeshVisiblePoints.json（网格可见点格式）

**格式：** 对象格式

```json
{
  "items": [
    {
      "2d": ["<norm_x>", "<norm_y>"],
      "3d": ["<x>", "<y>", "<z>"],
      "name": "<image_name>",
      "id": "<id>"
    }
  ],
  "metadata": {
    "...": "..."
  }
}
```

**字段说明：**

| 字段 | 类型 | 说明 | 示例 |
|------|------|------|------|
| `items` | array[object] | 标注数据列表 | [...] |
| `metadata` | object | 元数据 | {...} |

**示例：**

```json
{
  "items": [
    {
      "2d": [0.5, 0.3],
      "3d": [1.0, 2.0, 3.0],
      "name": "image001.jpg",
      "id": 1
    },
    {
      "2d": [0.6, 0.4],
      "3d": [2.0, 3.0, 4.0],
      "name": "image001.jpg",
      "id": 2
    }
  ],
  "metadata": {
    "version": "1.0",
    "created": "2024-01-01"
  }
}
```

## Schema 解析

### 1. 自动检测

```python
def parse_schema(schema_data: Union[List[Dict], Dict]) -> Dict[str, Any]:
    """
    自动检测并解析 Schema 格式。
    
    参数:
        schema_data: Schema 数据（数组或对象）
    
    返回:
        {
            'structure': 'array' or 'object',
            'data_path': 'items' or '',
            'fields': {'2d': '2d', '3d': '3d', ...},
            'output_template': {...},
            'default_img_size': [225, 400]
        }
    """
```

**检测逻辑：**

```python
if isinstance(schema_data, list):
    # 数组格式
    structure = 'array'
    data_path = ''
    items = schema_data[0] if schema_data else {}
else:
    # 对象格式
    structure = 'object'
    # 查找包含数组的键
    for key, value in schema_data.items():
        if isinstance(value, list) and len(value) > 0 and isinstance(value[0], dict):
            data_path = key
            items = value[0]
            break
```

### 2. 字段提取

```python
# 提取字段名
fields = {}
for key in items.keys():
    fields[key] = key

# 提取元数据字段
metadata_fields = []
for key in schema_data.keys():
    if key != data_path:
        metadata_fields.append(key)
```

### 3. 输出模板

```python
# 创建输出模板
output_template = schema_data.copy()
output_template[data_path] = []
```

## 使用示例

### 1. 加载 Schema

```python
from pathlib import Path
import json

def load_annotation_schema(schema_path: str) -> Dict[str, Any]:
    """加载并解析标注格式 schema JSON 文件。"""
    schema_file = Path(schema_path)
    if not schema_file.exists():
        raise FileNotFoundError(f"Schema file not found: {schema_path}")
    
    with open(schema_file, 'r', encoding='utf-8') as f:
        schema_data = json.load(f)
    
    schema_info = parse_schema(schema_data)
    return schema_info
```

### 2. 解析数据

```python
def load_annotations(annotation_path: Path, schema: Dict) -> Tuple[Optional[List[Dict]], Optional[Tuple[int, int]], Optional[Dict]]:
    """根据 schema 加载标注文件"""
    if not annotation_path.exists():
        return None, None, None
    
    with open(annotation_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    if schema['structure'] == 'array':
        annotations = data
    else:
        data_path = schema['data_path']
        if data_path:
            annotations = data.get(data_path, [])
        else:
            annotations = []
    
    return annotations, img_size, data
```

### 3. 自动检测并加载

```python
def auto_detect_schema_and_load(annotation_path: Path) -> Tuple[Optional[List[Dict]], Optional[Tuple[int, int]], Optional[Dict], Dict]:
    """自动检测标注文件格式并加载"""
    if not annotation_path.exists():
        return None, None, None, None
    
    with open(annotation_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    # 自动检测数据结构
    if isinstance(data, list):
        # 数组格式 - 使用 OUTPUT_SCHEMA
        used_schema = OUTPUT_SCHEMA
        annotations = data
    else:
        # 对象格式 - 使用 ANNOTATION_SCHEMA
        used_schema = ANNOTATION_SCHEMA
        data_path = used_schema['data_path']
        if data_path:
            annotations = data.get(data_path, [])
        else:
            annotations = []
    
    return annotations, img_size, data, used_schema
```

## 数据转换

### 1. 数组格式 -> 对象格式

```python
def convert_array_to_object(array_data: List[Dict], schema: Dict) -> Dict:
    """将数组格式转换为对象格式"""
    output_template = schema['output_template'].copy()
    output_template[schema['data_path']] = array_data
    return output_template
```

### 2. 对象格式 -> 数组格式

```python
def convert_object_to_array(object_data: Dict, schema: Dict) -> List[Dict]:
    """将对象格式转换为数组格式"""
    data_path = schema['data_path']
    return object_data.get(data_path, [])
```

## 扩展字段

### 1. 像素坐标

```json
{
  "2d": [0.5, 0.3],
  "pixel": [200, 67],
  "3d": [1.0, 2.0, 3.0],
  "name": "image001.jpg",
  "id": 1
}
```

### 2. 顶点索引

```json
{
  "2d": [0.5, 0.3],
  "3d": [1.0, 2.0, 3.0],
  "vertex_idx_liver": 123,
  "vertex_idx_global": 456,
  "patch_idx": 789,
  "name": "image001.jpg",
  "id": 1
}
```

### 3. 置信度

```json
{
  "2d": [0.5, 0.3],
  "3d": [1.0, 2.0, 3.0],
  "confidence": 0.95,
  "name": "image001.jpg",
  "id": 1
}
```

## 验证 Schema

### 1. 字段验证

```python
def validate_schema(schema: Dict) -> bool:
    """验证 Schema 格式是否正确"""
    required_keys = ['structure', 'data_path', 'fields', 'default_img_size']
    for key in required_keys:
        if key not in schema:
            return False
    
    if schema['structure'] not in ['array', 'object']:
        return False
    
    if not isinstance(schema['fields'], dict):
        return False
    
    return True
```

### 2. 数据验证

```python
def validate_annotation(annotation: Dict, schema: Dict) -> bool:
    """验证标注数据是否符合 Schema"""
    fields = schema['fields']
    for field in fields:
        if field not in annotation:
            return False
    return True
```

## 常见格式

### 1. 2D-3D 对应点

```json
[
  {
    "2d": [0.5, 0.3],
    "3d": [1.0, 2.0, 3.0],
    "name": "image001.jpg",
    "id": 1
  }
]
```

### 2. 带元数据的标注

```json
{
  "items": [
    {
      "2d": [0.5, 0.3],
      "3d": [1.0, 2.0, 3.0],
      "name": "image001.jpg",
      "id": 1
    }
  ],
  "metadata": {
    "version": "1.0",
    "created": "2024-01-01",
    "source": "manual_annotation"
  }
}
```

### 3. 带顶点索引的标注

```json
[
  {
    "2d": [0.5, 0.3],
    "3d": [1.0, 2.0, 3.0],
    "vertex_idx_liver": 123,
    "vertex_idx_global": 456,
    "name": "image001.jpg",
    "id": 1
  }
]
```

## 参考文献

- [JSON Schema 规范](https://json-schema.org/)
- [Labelme 文档](https://github.com/labelmeai/labelme)
- [COCO 数据集格式](https://cocodataset.org/#format-data)
