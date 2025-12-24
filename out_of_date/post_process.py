"""
后处理提取的模板结果
1. 过滤掉area < 5000的text元素
2. 删除只有一个children的group节点
"""

import json
import os
import copy
from pathlib import Path


def get_element_area(element):
    """计算元素的面积"""
    width = element.get('width', 0)
    height = element.get('height', 0)
    return width * height


def should_keep_element(element):
    """判断元素是否应该保留"""
    element_type = element.get('type')
    content = element.get('content', '')
    
    if element_type == 'TEXT' and 'Source:' in content:
        return False
    
    return True


def remove_single_child_groups(node):
    """递归删除只有一个子元素的GROUP节点"""
    if not isinstance(node, dict):
        return node
    
    # 先递归处理子节点
    if 'children' in node and node['children']:
        processed_children = []
        for child in node['children']:
            processed_child = remove_single_child_groups(child)
            if processed_child is not None:
                processed_children.append(processed_child)
        node['children'] = processed_children
    
    # 如果是GROUP且只有一个子元素，提升子元素
    if node.get('type') == 'GROUP' and len(node.get('children', [])) == 1:
        return node['children'][0]
    
    return node


def filter_small_text_elements(node, depth=0):
    """递归过滤小的TEXT元素"""
    if not isinstance(node, dict):
        return node
    
    # 先检查当前节点本身是否应该保留（但不应用于root节点）
    if node.get('type') != 'GROUP' and not should_keep_element(node):
        print(f"  {'  ' * depth}🗑️  过滤掉: {node.get('id')} (type={node.get('type')}, content={node.get('content', '')[:50]}...)")
        return None
    
    # 处理children
    if 'children' in node and node['children']:
        filtered_children = []
        for child in node['children']:
            # 递归处理子节点
            processed_child = filter_small_text_elements(child, depth + 1)
            if processed_child is not None:
                filtered_children.append(processed_child)
        node['children'] = filtered_children
    
    return node


def post_process_template(template):
    """后处理单个模板"""
    if not template or 'root' not in template:
        return template
    
    # Step 1: 过滤小TEXT元素
    template['root'] = filter_small_text_elements(template['root'])
    
    # Step 2: 删除单子元素GROUP
    template['root'] = remove_single_child_groups(template['root'])
    
    return template


def process_all_templates(extracted_dir):
    """处理所有模板文件"""
    files_processed = 0
    files_modified = 0
    
    for filename in os.listdir(extracted_dir):
        if not filename.endswith('.json') or filename in ['viewer_config.json', 'classification.json']:
            continue
        
        filepath = os.path.join(extracted_dir, filename)
        
        try:
            # 读取原始文件
            with open(filepath, 'r', encoding='utf-8') as f:
                original_template = json.load(f)
            
            # 深拷贝以便比较
            original_copy = copy.deepcopy(original_template)
            
            # 后处理
            processed_template = post_process_template(original_template)
            
            # 比较是否有变化
            original_json = json.dumps(original_copy, sort_keys=True)
            processed_json = json.dumps(processed_template, sort_keys=True)
            
            if original_json != processed_json:
                # 保存修改后的文件
                with open(filepath, 'w', encoding='utf-8') as f:
                    json.dump(processed_template, f, indent=2, ensure_ascii=False)
                
                print(f"✏️  修改: {filename}")
                files_modified += 1
            else:
                print(f"⏭️  无变化: {filename}")
            
            files_processed += 1
            
        except Exception as e:
            print(f"❌ 错误 {filename}: {e}")
    
    return files_processed, files_modified


def main():
    extracted_dir = '/Users/lizhen/project/scene_graph_extraction/extracted'
    
    print("🔧 开始后处理模板...")
    print("=" * 60)
    print()
    
    files_processed, files_modified = process_all_templates(extracted_dir)
    
    print()
    print("=" * 60)
    print(f"✅ 处理完成:")
    print(f"  - 总文件数: {files_processed}")
    print(f"  - 修改文件数: {files_modified}")
    print(f"  - 未变化: {files_processed - files_modified}")


if __name__ == '__main__':
    main()

