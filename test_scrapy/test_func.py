import pytest 
import sys
import os
from pathlib import Path

# 添加项目根目录到 Python 路径
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from generate_pseudo_labels import get_image_pairs


def test_get_image_pairs_empty():
    """测试空列表情况"""
    result = get_image_pairs([])
    assert len(result) == 0


def test_get_image_pairs_single():
    """测试只有一张图片的情况"""
    image_paths = [Path("image1.jpg")]
    result = get_image_pairs(image_paths)
    assert len(result) == 0


def test_get_image_pairs_two():
    """测试有两张图片的情况"""
    image_paths = [Path("image1.jpg"), Path("image2.jpg")]
    result = get_image_pairs(image_paths)
    assert len(result) == 2
    # 检查生成的配对
    assert (image_paths[0], image_paths[1], "next_1") in result
    assert (image_paths[1], image_paths[0], "prev_1") in result


def test_get_image_pairs_multiple():
    """测试有多张图片的情况"""
    image_paths = [Path(f"image{i}.jpg") for i in range(1, 6)]
    result = get_image_pairs(image_paths)
    
    # 每个图片最多生成2对，5张图片应该生成 4*2 = 8 对
    assert len(result) == 8
    
    # 检查第一张图片只能生成next配对
    assert any(pair[0] == image_paths[0] and pair[1] == image_paths[1] and pair[2] == "next_1" for pair in result)
    assert not any(pair[0] == image_paths[0] and "prev" in pair[2] for pair in result)
    
    # 检查最后一张图片只能生成prev配对
    assert any(pair[0] == image_paths[4] and pair[1] == image_paths[3] and pair[2] == "prev_1" for pair in result)
    assert not any(pair[0] == image_paths[4] and "next" in pair[2] for pair in result)


def test_get_image_pairs_max_distance():
    """测试最大距离限制"""
    image_paths = [Path(f"image{i}.jpg") for i in range(1, 15)]  # 14张图片
    result = get_image_pairs(image_paths)
    
    # 检查是否生成了距离为10的配对
    assert any("next_10" in pair[2] for pair in result)
    # 检查是否没有生成距离超过10的配对
    assert not any("next_11" in pair[2] for pair in result)
    assert not any("prev_11" in pair[2] for pair in result)


def test_get_image_pairs_max_pairs():
    """测试每次最多生成两对的限制"""
    image_paths = [Path(f"image{i}.jpg") for i in range(1, 20)]  # 19张图片
    result = get_image_pairs(image_paths)
    
    # 统计每个源图片生成的配对数量
    source_count = {}
    for pair in result:
        source = str(pair[0])
        if source not in source_count:
            source_count[source] = 0
        source_count[source] += 1
    
    # 检查每个源图片最多生成2对
    for count in source_count.values():
        assert count <= 2
    
    # 检查中间的图片确实生成了2对
    middle_image = str(image_paths[10])
    assert source_count.get(middle_image, 0) == 2
