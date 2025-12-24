"""
批量提取Bounding Boxes - 专注于box提取，不识别group
提取类型：text / chart / legend / image
"""

import os
import json
import base64
from pathlib import Path
from multiprocessing import Pool, cpu_count
from template_extractor import TemplateExtractor

def find_images(base_dir, limit=None):
    """查找当前目录下的所有图片"""
    image_extensions = {'.jpg', '.jpeg', '.png'}
    images = []
    for file in os.listdir(base_dir):
        full_path = os.path.join(base_dir, file)
        if os.path.isfile(full_path) and Path(file).suffix.lower() in image_extensions:
            images.append(full_path)
            if limit and len(images) >= limit:
                return images
    return images

def extract_single_image(args):
    """提取单张图片的bounding boxes，失败时重试最多3次"""
    image_path, output_dir = args
    max_retries = 3
    
    try:
        image_name = Path(image_path).stem
        output_path = os.path.join(output_dir, f"{image_name}.json")
        
        # 检查是否已经处理过
        if os.path.exists(output_path):
            print(f"⏭️  跳过（已存在）: {Path(image_path).name}")
            return (image_path, output_path, True, 'existing')
        
        # 检查图片高度
        from PIL import Image
        img = Image.open(image_path)
        if img.height > 2000 or img.height < 400:
            print(f"⏭️  跳过（高度{img.height}>2000）: {Path(image_path).name}")
            return (image_path, None, True, 'skipped')
        
        print(f"🔄 处理: {Path(image_path).name}")
        
        # 创建extractor
        extractor = TemplateExtractor()
        
        # 尝试提取，失败时重试
        boxes = None
        for attempt in range(max_retries):
            try:
                boxes = extract_bounding_boxes(extractor, image_path, verbose=False)
                if boxes:
                    break  # 成功，退出重试循环
                else:
                    if attempt < max_retries - 1:
                        print(f"  ⚠️  尝试 {attempt + 1}/{max_retries} 失败，重试...")
            except Exception as e:
                if attempt < max_retries - 1:
                    print(f"  ⚠️  尝试 {attempt + 1}/{max_retries} 出错: {e}，重试...")
                else:
                    raise  # 最后一次尝试失败，抛出异常
        
        if boxes:
            # 保存结果
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(boxes, f, indent=2, ensure_ascii=False)
            
            print(f"✅ 完成: {image_name} - {len(boxes['boxes'])} boxes")
            # 新增bug调试：如果boxes为0，打印过滤前的boxes
            if len(boxes.get('boxes', [])) == 0 and 'raw_boxes' in boxes:
                print(f"⚠️  {image_name} 过滤前 box 数量: {len(boxes['raw_boxes'])}")
                for b in boxes['raw_boxes']:
                    print(json.dumps(b, ensure_ascii=False))
            return (image_path, output_path, True, 'success')
        else:
            print(f"❌ 失败: {Path(image_path).name} (尝试了{max_retries}次)")
            return (image_path, None, False, 'failed')
            
    except Exception as e:
        print(f"❌ 错误 {Path(image_path).name}: {e}")
        return (image_path, None, False, 'error')

def extract_bounding_boxes(extractor, image_path, verbose=False):
    """
    提取bounding boxes
    类型：text / chart / legend / image / annotation
    坐标使用整数像素坐标，在Python中normalize到0-1范围
    """
    # 编码图片
    with open(image_path, 'rb') as f:
        image_data = f.read()
    image_base64 = base64.b64encode(image_data).decode('utf-8')
    
    # 获取图片尺寸
    from PIL import Image
    img = Image.open(image_path)
    img_width, img_height = img.size
    
    # height超过2000的直接跳过
    if img_height > 2000:
        if verbose:
            print(f"  跳过: 图片高度 {img_height} > 2000")
        return None
    
    prompt = f"""You are an expert Layout Analysis engine specialized in extracting precise bounding boxes from infographics. 

**Task**: Detect and classify all visual elements in the provided image. Return the result in strict JSON format.

**Image Context**: 
- Dimensions: {img_width} (Width) x {img_height} (Height) pixels.
- Coordinate System: (0,0) is the top-left pixel. (x, y) refers to the top-left corner of a box.

**Critical Bounding Box Rules**:
1. **TIGHTNESS**: Boxes must encompass ONLY the visible pixels of the content (ink/pixels). Exclude external padding, margins, or whitespace.
2. **FORMAT**: Output `x`, `y`, `width`, `height` in absolute pixels. 
   - `x`: Horizontal distance from the left edge.
   - `y`: Vertical distance from the top edge.
   - `width`: Total pixel span from left to right edge of the content.
   - `height`: Total pixel span from top to bottom edge of the content.
3. **CALCULATION**: Ensure `x + width <= {img_width}` and `y + height <= {img_height}`.

**Category Definitions**:
1. **TEXT**: Visible typographic content.
   - *Include*: Titles, subtitles, body text, paragraphs.
   - *Exclude*: Text embedded *inside* charts (like axis labels, data values) -> put these in CHART.
   - *Filter*: Ignore tiny text artifacts (Minimum area 4096 px².).
   
2. **CHART**: Data visualization zones.
   - *Include*: The full extent of Bar/Line/Pie charts, axes, tick marks, and internal legends.
   - *Boundary*: The box should cover the chart graphics AND its labels.
   
3. **LEGEND**: Standalone keys/legends.
   - *Condition*: Only if physically separated from the Chart box.
   
4. **IMAGE**: Non-text visuals.
   - *Types*: "icon", "photo", "illustration", "logo".
   - *Exclude*: Image embedded *inside* charts (like attribute icons) -> put these in CHART.
   - *Filter*: Ignore background colors/shapes. Minimum area 4096 px².
   
5. **ANNOTATION**: Supplemental text/markers.
   - *Include*: Callouts, arrows, connectors, or text overlaying other elements. Minimum area 4096 px².

**Output JSON Schema**:
{{
  "image_width": {img_width},
  "image_height": {img_height},
  "boxes": [
    {{
      "type": "TEXT", // One of: TEXT, CHART, LEGEND, IMAGE, ANNOTATION
      "bbox": {{
        "x": int,      // Top-left X pixel
        "y": int,      // Top-left Y pixel
        "width": int,  // Pixel width
        "height": int  // Pixel height
      }},
      "content": "string summary", 
      "image_type": "string" // Only for IMAGE type
    }}
  ]
}}

**Constraint**: Return ONLY valid JSON. No markdown formatting.

Analyze the infographic now."""
    
    try:
        result = extractor._query_mllm(prompt, image_base64)
        
        if result and 'boxes' in result:
            # 验证和转换boxes
            raw_boxes_list = result['boxes']
            filtered_boxes = []
            for box in raw_boxes_list:
                bbox = box.get('bbox', {})
                box_type = box.get('type')
                
                # 验证bbox完整性
                if not all(k in bbox for k in ['x', 'y', 'width', 'height']):
                    continue

                # 获取整数坐标
                x_pixel = float(bbox['x'])
                y_pixel = float(bbox['y'])
                w_pixel = float(bbox['width'])
                h_pixel = float(bbox['height'])
                
                # IMAGE类型面积过滤：64x64以下
                if box_type == 'IMAGE':
                    pixel_area = w_pixel * h_pixel
                    if pixel_area < 64 * 64:
                        if verbose:
                            print(f"  过滤小图片: {w_pixel:.0f}x{h_pixel:.0f}, area={pixel_area:.0f} < 4096")
                        continue
                
                # 转换为0-1范围的相对坐标
                bbox['x'] = x_pixel / img_width
                bbox['y'] = y_pixel / img_height
                bbox['width'] = w_pixel / img_width
                bbox['height'] = h_pixel / img_height
                    
                # 确保坐标在0-1范围内
                bbox['x'] = max(0.0, min(1.0, bbox['x']))
                bbox['y'] = max(0.0, min(1.0, bbox['y']))
                bbox['width'] = max(0.0, min(1.0 - bbox['x'], bbox['width']))
                bbox['height'] = max(0.0, min(1.0 - bbox['y'], bbox['height']))
                
                # 格式化为三位小数
                bbox['x'] = round(bbox['x'], 3)
                bbox['y'] = round(bbox['y'], 3)
                bbox['width'] = round(bbox['width'], 3)
                bbox['height'] = round(bbox['height'], 3)
                
                filtered_boxes.append(box)
            
            result['boxes'] = filtered_boxes
            # 保存原始boxes到结果，供外层debug用
            result['raw_boxes'] = raw_boxes_list
            
            if verbose:
                print(f"  提取了 {len(filtered_boxes)} 个boxes")
                for box in filtered_boxes:
                    print(f"    - {box['type']}: {box.get('content', '')[:50]}")
            
            return result
        else:
            return None
    
    except Exception as e:
        print(f"  提取错误: {e}")
        return None

def main():
    # 配置
    images_dir = '/Users/lizhen/project/scene_graph_extraction/images'
    output_dir = '/Users/lizhen/project/scene_graph_extraction/extracted_boxes'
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
    success_count = sum(1 for _, _, success, status in results if success and status == 'success')
    skipped_count = sum(1 for _, _, success, status in results if status == 'skipped')
    existing_count = sum(1 for _, _, success, status in results if status == 'existing')
    failed_count = sum(1 for _, _, success, status in results if not success)
    
    print(f"\n✨ 处理完成:")
    print(f"  成功: {success_count}")
    print(f"  跳过（高度>2000）: {skipped_count}")
    print(f"  已存在: {existing_count}")
    print(f"  失败: {failed_count}")
    print(f"  总计: {len(image_paths)}")
    
    # 生成viewer配置
    viewer_data = []
    skipped_low_boxes = 0
    for image_path, json_path, success, status in results:
        if success and status in ['success', 'existing'] and json_path:
            # 检查boxes数量
            try:
                with open(json_path, 'r', encoding='utf-8') as f:
                    box_data = json.load(f)
                    box_count = len(box_data.get('boxes', []))
                    
                    # boxes数量<=1的跳过
                    if box_count <= 1:
                        skipped_low_boxes += 1
                        continue
            except Exception as e:
                print(f"  警告：无法读取 {json_path}: {e}")
                continue
            
            image_name = Path(image_path).stem
            # 图片直接存储在/images/目录下，没有子目录
            viewer_data.append({
                'id': image_name,
                'name': image_name,
                'image': f'/images/{image_name}{Path(image_path).suffix}',
                'json': f'/boxes/{image_name}.json'
            })
    
    print(f"  跳过（boxes<=1）: {skipped_low_boxes}")
    print(f"  有效数据: {len(viewer_data)}")
    
    # 复制文件到viewer/public
    viewer_public = '/Users/lizhen/project/scene_graph_extraction/viewer/public'
    boxes_dir = os.path.join(viewer_public, 'boxes')
    os.makedirs(boxes_dir, exist_ok=True)
    
    import shutil
    for image_path, json_path, success, status in results:
        if success and json_path and os.path.exists(json_path):
            # 复制JSON到boxes目录
            dest_json = os.path.join(boxes_dir, Path(json_path).name)
            shutil.copy(json_path, dest_json)
    
    # 保存boxes配置
    boxes_config_path = os.path.join(viewer_public, 'boxes_data.json')
    with open(boxes_config_path, 'w', encoding='utf-8') as f:
        json.dump(viewer_data, f, indent=2)
    
    print(f"✅ Boxes数据已保存到 viewer/public/boxes/")
    print(f"✅ 配置文件: {boxes_config_path}")

if __name__ == '__main__':
    main()
