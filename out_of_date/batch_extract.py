"""
批量提取模板 - 多进程并行版本
"""

import os
import json
from pathlib import Path
from multiprocessing import Pool, cpu_count
from template_extractor import TemplateExtractor

def find_images(base_dir, limit=None):
    """递归查找所有子目录中的图片"""
    image_extensions = {'.jpg', '.jpeg', '.png'}
    images = []
    
    for root, dirs, files in os.walk(base_dir):
        for file in files:
            if Path(file).suffix.lower() in image_extensions:
                images.append(os.path.join(root, file))
                if limit and len(images) >= limit:
                    return images
    
    return images

def extract_single_image(args):
    """提取单张图片的template"""
    image_path, output_dir = args
    
    try:
        image_name = Path(image_path).stem
        output_path = os.path.join(output_dir, f"{image_name}.json")
        
        # 检查是否已经处理过
        if os.path.exists(output_path):
            print(f"⏭️  跳过（已存在）: {Path(image_path).name}")
            return (image_path, output_path, True)
        
        print(f"🔄 处理: {Path(image_path).name}")
        
        # 创建extractor
        extractor = TemplateExtractor()
        
        # 提取template
        template = extractor.extract_template(image_path, verbose=False)
        
        if template:
            # 过滤小元素
            template = filter_small_elements(template)
            
            # 最后步骤：验证和修正布局
            print(f"🔍 验证布局: {image_name}")
            template = verify_layout(extractor, image_path, template)
            
            # 保存结果
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(template, f, indent=2, ensure_ascii=False)
            
            print(f"✅ 完成: {image_name}")
            return (image_path, output_path, True)
        else:
            print(f"❌ 失败: {Path(image_path).name}")
            return (image_path, None, False)
            
    except Exception as e:
        print(f"❌ 错误 {Path(image_path).name}: {e}")
        return (image_path, None, False)

def filter_small_elements(template):
    """过滤掉占比太小的元素和footer等"""
    if not template or 'root' not in template:
        return template
    
    root = template['root']
    total_height = root.get('height', 1000)
    
    # 过滤children
    def should_keep(node):
        node_id = node.get('id', '').lower()
        node_type = node.get('type', '')
        node_height = node.get('height', 0)
        node_content = str(node.get('content', '')).lower()
        
        # 忽略纯footer文字（source/note类型），但保留footer group中的IMAGE和有价值的DESCRIPTION
        if 'footer' in node_id:
            # Footer中的IMAGE和DESCRIPTION保留
            if node_type in ['IMAGE', 'GROUP']:
                return True
            # Footer中的纯source/note文字过滤
            ratio = node_height / total_height
            if ratio < 0.06:
                return False
        
        # 忽略annotation相关
        if 'annotation' in node_id or 'annotation' in node_content:
            return False
        
        if node_height and total_height:
            ratio = node_height / total_height
            # TEXT和IMAGE元素即使小也保留
            if ratio < 0.06:
                return False
        
        return True
    
    def filter_node(node):
        """递归过滤节点"""
        if not isinstance(node, dict):
            return node
        
        # 如果有children，先过滤children
        if 'children' in node and node['children']:
            filtered_children = []
            for child in node['children']:
                if should_keep(child):
                    filtered_children.append(filter_node(child))
            node['children'] = filtered_children
            
            # 删除只有一个子元素的GROUP节点（将子元素提升）
            if node.get('type') == 'GROUP' and len(filtered_children) == 1:
                return filtered_children[0]
        
        return node
    
    template['root'] = filter_node(root)
    return template

def verify_layout(extractor, image_path, template):
    """
    最后步骤：验证和修正布局
    使用LLM重新检查所有GROUP节点的FLOW/NON_FLOW分类
    """
    if not template or 'root' not in template:
        return template
    
    # 编码图片
    import base64
    with open(image_path, 'rb') as f:
        image_data = f.read()
    image_base64 = base64.b64encode(image_data).decode('utf-8')
    
    # 收集所有GROUP节点信息
    groups_info = collect_groups_with_children(template['root'])
    
    if not groups_info:
        return template
    
    prompt = f"""**FINAL VERIFICATION**: Review and correct the layout classification (FLOW vs NON_FLOW) for each GROUP node.

Current template structure:
{json.dumps(template, indent=2)}

**CRITICAL: Bounding Box Overlap Definition**:
Two elements A and B have overlapping bounding boxes if and only if:
- Their X intervals overlap: (Ax1, Ax2) ∩ (Bx1, Bx2) ≠ ∅
  AND
- Their Y intervals overlap: (Ay1, Ay2) ∩ (By1, By2) ≠ ∅

**STRICT RULES**:
1. **NON_FLOW**: If ANY two children in a GROUP have overlapping bounding boxes → MUST be NON_FLOW
2. **FLOW**: If NO children have overlapping bounding boxes → can be FLOW
3. Check each GROUP node's children carefully

**Examples**:
- FLOW: Title (y:0-100) stacked above Chart (y:120-600) → no Y overlap ✓
- NON_FLOW: Title (y:50-100) overlays Chart (y:0-600) → Y overlap exists ✗
- FLOW: Logo (x:0-200) next to Text (x:220-500) → no X overlap ✓
- NON_FLOW: Logo (x:0-200) overlaps Text (x:100-500) → X overlap exists ✗

GROUP nodes to verify:
{json.dumps(groups_info, indent=2)}

Return JSON with corrections (only include nodes that need changes):
{{
  "corrections": [
    {{
      "node_id": "group_id",
      "current_layout": "FLOW|NON_FLOW",
      "corrected_layout": "FLOW|NON_FLOW",
      "reason": "Children A and B have bounding box overlap: X intervals (x1,x2) and (x3,x4) overlap, Y intervals (y1,y2) and (y3,y4) overlap",
      "children_with_overlap": ["child1_id", "child2_id"]
    }}
  ]
}}

If all layouts are correct, return {{"corrections": []}}
"""
    
    try:
        result = extractor._query_mllm(prompt, image_base64)
        
        if result and result.get('corrections'):
            corrections = result['corrections']
            print(f"  ⚠️  发现 {len(corrections)} 处需要修正")
            
            # 应用修正
            for correction in corrections:
                node_id = correction.get('node_id')
                corrected_layout = correction.get('corrected_layout')
                reason = correction.get('reason', '')
                
                print(f"    - 修正 {node_id}: {correction.get('current_layout')} → {corrected_layout}")
                print(f"      原因: {reason}")
                
                # 更新布局类型
                update_node_layout_in_template(template['root'], node_id, corrected_layout)
                
                # 如果改为NON_FLOW，需要移除direction
                if corrected_layout == 'NON_FLOW':
                    ensure_non_flow_cleaned(template['root'], node_id)
        else:
            print(f"  ✓ 布局验证通过")
    
    except Exception as e:
        print(f"  ⚠️  布局验证出错: {e}")
    
    return template

def collect_groups_with_children(node, groups=None):
    """收集所有GROUP节点及其子元素的bounding box信息"""
    if groups is None:
        groups = []
    
    if node.get('type') == 'GROUP':
        children_info = []
        for child in node.get('children', []):
            child_info = {
                'id': child.get('id'),
                'type': child.get('type'),
            }
            # 收集位置和尺寸信息
            if 'width' in child:
                child_info['width'] = child['width']
            if 'height' in child:
                child_info['height'] = child['height']
            children_info.append(child_info)
        
        groups.append({
            'id': node.get('id'),
            'layout': node.get('layout'),
            'direction': node.get('direction'),
            'children': children_info
        })
    
    for child in node.get('children', []):
        if isinstance(child, dict):
            collect_groups_with_children(child, groups)
    
    return groups

def update_node_layout_in_template(node, node_id, new_layout):
    """更新节点的layout类型"""
    if node.get('id') == node_id:
        node['layout'] = new_layout
        
        # 如果改为FLOW，确保有direction
        if new_layout == 'FLOW' and 'direction' not in node:
            node['direction'] = 'COLUMN'
        
        # 如果改为NON_FLOW，移除direction
        if new_layout == 'NON_FLOW' and 'direction' in node:
            del node['direction']
        
        return True
    
    for child in node.get('children', []):
        if isinstance(child, dict):
            if update_node_layout_in_template(child, node_id, new_layout):
                return True
    
    return False

def ensure_non_flow_cleaned(node, node_id):
    """确保NON_FLOW节点没有direction和spacing属性"""
    if node.get('id') == node_id:
        if 'direction' in node:
            del node['direction']
        if 'spacing' in node:
            del node['spacing']
        return True
    
    for child in node.get('children', []):
        if isinstance(child, dict):
            if ensure_non_flow_cleaned(child, node_id):
                return True
    
    return False

def main():
    # 配置
    images_dir = '/Users/lizhen/project/scene_graph_extraction/images'
    output_dir = '/Users/lizhen/project/scene_graph_extraction/extracted'
    limit = None  # 处理所有图片
    
    # 创建输出目录
    os.makedirs(output_dir, exist_ok=True)
    
    # 查找图片
    print(f"🔍 在 {images_dir} 中查找图片...")
    image_paths = find_images(images_dir, limit=limit)
    print(f"📸 找到 {len(image_paths)} 张图片")
    
    if not image_paths:
        print("❌ 未找到图片")
        return
    
    # 准备参数
    args_list = [(img, output_dir) for img in image_paths]
    
    # 多进程处理
    num_processes = 10
    print(f"🚀 使用 {num_processes} 个进程并行处理...\n")
    
    with Pool(processes=num_processes) as pool:
        results = pool.map(extract_single_image, args_list)
    
    # 统计结果
    success_count = sum(1 for _, _, success in results if success)
    print(f"\n✨ 处理完成: {success_count}/{len(image_paths)} 成功")
    
    # 生成viewer配置
    viewer_data = []
    for image_path, json_path, success in results:
        if success:
            image_name = Path(image_path).stem
            viewer_data.append({
                'id': len(viewer_data) + 1,
                'name': image_name,
                'image': f'/images/{Path(image_path).name}',
                'json': f'/{image_name}.json'
            })
    
    # 保存viewer配置
    config_path = os.path.join(output_dir, 'viewer_config.json')
    with open(config_path, 'w', encoding='utf-8') as f:
        json.dump(viewer_data, f, indent=2)
    
    print(f"📋 Viewer配置已保存: {config_path}")
    
    # 复制文件到viewer/public
    viewer_public = '/Users/lizhen/project/scene_graph_extraction/viewer/public'
    os.makedirs(viewer_public, exist_ok=True)
    
    import shutil
    for image_path, json_path, success in results:
        if success:
            # 复制图片
            dest_image = os.path.join(viewer_public, 'images', Path(image_path).name)
            os.makedirs(os.path.dirname(dest_image), exist_ok=True)
            shutil.copy(image_path, dest_image)
            
            # 复制JSON
            dest_json = os.path.join(viewer_public, Path(json_path).name)
            shutil.copy(json_path, dest_json)
    
    # 更新viewer配置
    viewer_config_path = os.path.join(viewer_public, 'slides.json')
    with open(viewer_config_path, 'w', encoding='utf-8') as f:
        json.dump(viewer_data, f, indent=2)
    
    print(f"✅ 文件已复制到 viewer/public/")

if __name__ == '__main__':
    main()

