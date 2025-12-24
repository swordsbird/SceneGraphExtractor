"""
分析和聚合提取的模板结构
按照tree同构性对信息图表进行分类
"""

import json
import os
from pathlib import Path
from collections import defaultdict


def get_tree_signature(node, depth=0):
    """
    获取节点的结构签名
    
    对于GROUP节点:
    - FLOW: 包含alignment属性，格式为 flow(alignment)
    - NON_FLOW: 包含overlapConstraints的type属性，格式为 non-flow(constraint_type)
    
    签名格式：type[:layout](attr)([child1_sig, child2_sig, ...])
    """
    if not isinstance(node, dict):
        return ""
    
    node_type = node.get('type', 'unknown')
    
    # 构建基础签名
    if node_type == 'GROUP':
        layout = node.get('layout', 'unknown').lower()
        
        if layout == 'flow':
            # FLOW布局：包含alignment
            alignment = node.get('alignment', 'unknown').lower()
            sig = f"flow({alignment})"
        elif layout == 'non_flow':
            # NON_FLOW布局：提取overlapConstraints的type
            overlap_constraints = node.get('overlapConstraints', [])
            
            if overlap_constraints and len(overlap_constraints) > 0:
                # 收集所有constraint的type并排序
                constraint_types = sorted(set(
                    c.get('type', 'unknown').lower().replace('_', ' ')
                    for c in overlap_constraints
                ))
                constraint_str = ','.join(constraint_types)
            else:
                constraint_str = 'no constraint'
            
            sig = f"non-flow({constraint_str})"
        else:
            sig = f"group({layout})"
    else:
        sig = node_type.lower()
    
    # 递归处理子节点
    children = node.get('children', [])
    if children:
        child_sigs = []
        for child in children:
            child_sig = get_tree_signature(child, depth + 1)
            if child_sig:
                child_sigs.append(child_sig)
        
        if child_sigs:
            # 排序子节点签名以处理顺序变化（同构但顺序不同）
            child_sigs.sort()
            sig += f"[{','.join(child_sigs)}]"
    
    return sig


def analyze_templates(extracted_dir):
    """
    分析所有提取的模板，按同构性分类
    """
    # 收集所有模板
    templates = {}
    
    for file in os.listdir(extracted_dir):
        if not file.endswith('.json') or file == 'viewer_config.json':
            continue
        
        file_path = os.path.join(extracted_dir, file)
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            if 'root' in data:
                templates[file] = data
        except Exception as e:
            print(f"⚠️  跳过 {file}: {e}")
    
    print(f"📊 共加载 {len(templates)} 个模板\n")
    
    # 计算每个模板的结构签名
    signature_groups = defaultdict(list)
    
    for filename, template in templates.items():
        signature = get_tree_signature(template['root'])
        signature_groups[signature].append({
            'filename': filename,
            'template': template
        })
    
    # 按组大小排序
    sorted_groups = sorted(
        signature_groups.items(),
        key=lambda x: len(x[1]),
        reverse=True
    )
    
    print(f"🎯 发现 {len(sorted_groups)} 种不同的模板结构\n")
    
    # 打印分类结果
    for idx, (signature, items) in enumerate(sorted_groups, 1):
        print(f"类别 {idx} - 共 {len(items)} 个模板")
        print(f"  结构签名: {signature}")
        print(f"  包含文件:")
        for item in items[:5]:  # 只显示前5个
            print(f"    - {item['filename']}")
        if len(items) > 5:
            print(f"    ... 还有 {len(items) - 5} 个")
        print()
    
    # 生成分类结果JSON
    classification_result = []
    
    for idx, (signature, items) in enumerate(sorted_groups, 1):
        category = {
            'id': idx,
            'signature': signature,
            'count': len(items),
            'templates': []
        }
        
        for item in items:
            filename_stem = Path(item['filename']).stem
            category['templates'].append({
                'filename': item['filename'],
                'name': filename_stem,
                'image': f'/images/{filename_stem}.png' if os.path.exists(f"{extracted_dir}/../viewer/public/images/{filename_stem}.png") else f'/images/{filename_stem}.jpg',
                'json': f'/{item["filename"]}'
            })
        
        classification_result.append(category)
    
    return classification_result


def main():
    extracted_dir = '/Users/lizhen/project/scene_graph_extraction/extracted'
    
    # 分析模板
    classification = analyze_templates(extracted_dir)
    
    # 保存分类结果
    output_path = os.path.join(extracted_dir, 'classification.json')
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(classification, f, indent=2, ensure_ascii=False)
    
    print(f"✅ 分类结果已保存到: {output_path}")
    
    # 复制到viewer/public
    viewer_output = '/Users/lizhen/project/scene_graph_extraction/viewer/public/classification.json'
    with open(viewer_output, 'w', encoding='utf-8') as f:
        json.dump(classification, f, indent=2, ensure_ascii=False)
    
    print(f"✅ 已复制到: {viewer_output}")


if __name__ == '__main__':
    main()

