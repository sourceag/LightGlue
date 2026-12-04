import os
import re
from pathlib import Path

# ==================== 配置 ====================
INPUT_DIR = "../src/photo/10_liver/segment2"
# ============================================


def extract_four_digits(filename: str) -> str:
    """
    从文件名中提取数字，并格式化为四位数字（保留前导0）。
    
    Args:
        filename: 原始文件名
        
    Returns:
        格式化后的四位数字字符串
    """
    # 提取所有数字
    numbers = re.findall(r'\d+', filename)
    
    if not numbers:
        return None
    
    # 将所有数字连接起来
    all_digits = ''.join(numbers)
    
    # 取最后四位，如果不足四位则保留全部并前补0
    if len(all_digits) >= 4:
        result = all_digits[-4:]
    else:
        result = all_digits.zfill(4)
    
    return result

def rename_files_in_directory(input_dir: Path):
    """
    重命名目录中的所有文件，只保留四位数字。
    
    Args:
        input_dir: 输入目录路径
    """
    if not input_dir.exists():
        print(f"错误：输入目录不存在: {input_dir}")
        return
    
    # 获取所有文件（不包括子目录）
    files = [f for f in input_dir.iterdir() if f.is_file()]
    
    if not files:
        print(f"目录中没有文件: {input_dir}")
        return
    
    print(f"找到 {len(files)} 个文件")
    print(f"开始处理...")
    
    renamed_count = 0
    skipped_count = 0
    
    for file_path in files:
        # 跳过配置文件本身
        if file_path.name == 'change_name_config.yaml':
            continue
        
        # 提取四位数字
        new_name = extract_four_digits(file_path.stem)
        
        if new_name is None:
            print(f"跳过（无数字）: {file_path.name}")
            skipped_count += 1
            continue
        
        # 构建新文件名（保留原扩展名）
        new_filename = new_name + file_path.suffix
        new_path = file_path.parent / new_filename
        
        # 如果新文件名已存在，添加数字后缀避免冲突
        counter = 1
        original_new_path = new_path
        while new_path.exists() and new_path != file_path:
            new_filename = f"{new_name}_{counter}{file_path.suffix}"
            new_path = file_path.parent / new_filename
            counter += 1
        
        # 重命名文件
        try:
            file_path.rename(new_path)
            print(f"重命名: {file_path.name} -> {new_path.name}")
            renamed_count += 1
        except Exception as e:
            print(f"重命名失败 {file_path.name}: {e}")
            skipped_count += 1
    
    print(f"\n处理完成:")
    print(f"  成功重命名: {renamed_count} 个文件")
    print(f"  跳过/失败: {skipped_count} 个文件")

def main():
    """
    主函数
    """
    script_dir = Path(__file__).parent
    
    # 解析输入目录（支持相对路径，相对于脚本目录）
    input_dir = (script_dir / INPUT_DIR).resolve()
    
    print(f"输入目录: {input_dir}")
    
    # 开始重命名
    rename_files_in_directory(input_dir)

if __name__ == '__main__':
    main()
