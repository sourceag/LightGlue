import os
import re
import argparse

def rename_numeric_files(input_dir):
    """
    将输入目录中的数字文件名重命名为4位数字格式（如 0.yaml -> 0000.yaml, 10.yaml -> 0010.yaml）

    Args:
        input_dir (str): 输入目录路径
    """
    # 获取目录中所有文件
    files = [f for f in os.listdir(input_dir) if os.path.isfile(os.path.join(input_dir, f))]

    print(f"在目录 '{input_dir}' 中找到 {len(files)} 个文件")
    
    renamed_count = 0

    # 处理每个文件
    for old_filename in files:
        # 分离文件名和扩展名
        name_part, ext = os.path.splitext(old_filename)
        
        # 检查文件名是否是纯数字
        if name_part.isdigit():
            # 将数字转换为4位格式
            num = int(name_part)
            new_name_part = f"{num:04d}"
            
            # 如果数字部分已经符合4位格式，则跳过
            if new_name_part != name_part:
                new_filename = new_name_part + ext
                
                # 构建完整的旧路径和新路径
                old_path = os.path.join(input_dir, old_filename)
                new_path = os.path.join(input_dir, new_filename)
                
                # 重命名文件
                os.rename(old_path, new_path)
                print(f"重命名: {old_filename} -> {new_filename}")
                renamed_count += 1
        else:
            # 尝试查找文件名中的数字部分（如果文件名包含数字但不是纯数字）
            # 使用正则表达式查找数字
            digits = re.findall(r'\d+', name_part)
            if digits:
                # 取最后一个数字进行转换（通常是最有意义的部分）
                last_number = digits[-1]
                num = int(last_number)
                new_number = f"{num:04d}"
                
                # 替换文件名中的原始数字
                new_name_part = name_part.replace(last_number, new_number, 1)
                
                # 避免重复重命名的情况
                if new_name_part != name_part:
                    new_filename = new_name_part + ext
                    
                    # 构建完整的旧路径和新路径
                    old_path = os.path.join(input_dir, old_filename)
                    new_path = os.path.join(input_dir, new_filename)
                    
                    # 重命名文件
                    os.rename(old_path, new_path)
                    print(f"重命名: {old_filename} -> {new_filename}")
                    renamed_count += 1
    
    print(f"完成! 共重命名了 {renamed_count} 个文件.")

def main():
    parser = argparse.ArgumentParser(description="将目录中的数字文件名重命名为4位数字格式")
    parser.add_argument("--input_dir", "-i", type=str, required=True,
                        help="输入目录路径")

    args = parser.parse_args()

    if not os.path.isdir(args.input_dir):
        print(f"错误: 目录 '{args.input_dir}' 不存在!")
        return

    rename_numeric_files(args.input_dir)

if __name__ == "__main__":
    main()