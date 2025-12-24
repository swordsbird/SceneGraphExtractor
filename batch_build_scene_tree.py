#!/usr/bin/env python3
"""
批量处理boxes文件，构建scene tree
"""

import os
import json
from pathlib import Path
from build_scene_tree import build_scene_tree


def main():
    input_dir = Path('extracted_boxes')
    output_dir = Path('scene_trees')
    
    # 创建输出目录
    output_dir.mkdir(exist_ok=True)
    
    # 获取所有json文件
    json_files = list(input_dir.glob('*.json'))
    
    print(f"找到 {len(json_files)} 个文件")
    
    success_count = 0
    error_count = 0
    skipped_out_of_bounds = 0

    # 保存 file list 以便后续生成 viewer 配置
    processed_files = []

    for json_file in json_files:
        try:
            # 读取输入文件
            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # 检查是否有box超出范围
            boxes = data.get('boxes', [])
            has_out_of_bounds = False
            for box in boxes:
                bbox = box.get('bbox', {})
                x = bbox.get('x', 0)
                y = bbox.get('y', 0)
                w = bbox.get('width', 0)
                h = bbox.get('height', 0)
                
                if x + w > 1 or y + h > 1:
                    has_out_of_bounds = True
                    break
            
            # 如果有超出范围的box，跳过这个文件
            if has_out_of_bounds:
                skipped_out_of_bounds += 1
                continue
            
            # 构建scene tree
            result = build_scene_tree(data)
            
            # 保存结果
            output_file = output_dir / json_file.name
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(result, f, indent=2, ensure_ascii=False)
            
            success_count += 1
            processed_files.append(json_file)
            
            if success_count % 100 == 0:
                print(f"已处理: {success_count}/{len(json_files)}")
        
        except Exception as e:
            print(f"处理 {json_file.name} 时出错: {e}")
            error_count += 1
    
    print(f"\n处理完成:")
    print(f"  成功: {success_count}")
    print(f"  失败: {error_count}")
    print(f"  跳过（超出范围）: {skipped_out_of_bounds}")
    print(f"  输出目录: {output_dir}")

    # 生成viewer配置（基于extracted_boxes目录下所有JSON）
    viewer_data = []
    skipped_low_boxes = 0
    for json_file in processed_files:
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                box_data = json.load(f)
                box_count = len(box_data.get('boxes', []))
                if box_count <= 1:
                    skipped_low_boxes += 1
                    continue
        except Exception as e:
            print(f"  警告：无法读取 {json_file}: {e}")
            continue

        image_name = json_file.stem
        # 假设源图片是jpg/jpeg/png，优先找同名图片后缀
        images_dir = Path('/Users/lizhen/project/scene_graph_extraction/images')
        for ext in [".jpg", ".jpeg", ".png"]:
            image_path = images_dir / (image_name + ext)
            if image_path.exists():
                image_ext = ext
                break
        else:
            image_ext = ""  # 若无图片则无后缀

        viewer_data.append({
            'id': image_name,
            'name': image_name,
            'image': f'/images/{image_name}{image_ext}',
            'json': f'/boxes/{image_name}.json'
        })
    
    print(f"  跳过（boxes<=1）: {skipped_low_boxes}")
    print(f"  有效数据: {len(viewer_data)}")
    
    # 复制文件到viewer/public
    viewer_public = '/Users/lizhen/project/scene_graph_extraction/viewer/public'
    boxes_dir = os.path.join(viewer_public, 'boxes')
    os.makedirs(boxes_dir, exist_ok=True)
    
    # 保存boxes配置
    boxes_config_path = os.path.join(viewer_public, 'boxes_data.json')
    with open(boxes_config_path, 'w', encoding='utf-8') as f:
        json.dump(viewer_data, f, indent=2, ensure_ascii=False)
    
    print(f"✅ Boxes数据已保存到 viewer/public/boxes/")
    print(f"✅ 配置文件: {boxes_config_path}")


if __name__ == '__main__':
    main()
