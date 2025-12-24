#!/usr/bin/env python3
"""
从boxes构建scene tree
"""

import json
import math
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field

# 日志开关 - 设置为True时会打印每一步合并的详细信息
DEBUG = False


def debug_log(*args, **kwargs):
    """日志输出函数"""
    if DEBUG:
        print(*args, **kwargs)


def node_summary(node: 'TreeNode') -> str:
    """生成节点的简短描述"""
    bbox = node.bbox
    center_x = bbox['x'] + bbox['width'] / 2
    center_y = bbox['y'] + bbox['height'] / 2
    
    summary = f"{node.node_type.upper()}"
    if node.content:
        content_preview = node.content[:30] + "..." if len(node.content) > 30 else node.content
        summary += f"('{content_preview}')"
    summary += f" @({center_x:.3f},{center_y:.3f})"
    if node.children:
        summary += f" [{len(node.children)}子节点]"
    return summary


@dataclass
class TreeNode:
    """Scene tree节点"""
    node_type: str  # 'text', 'image', 'chart', 'row', 'column', 'layer'
    bbox: Dict[str, float]  # {x, y, width, height}
    children: List['TreeNode'] = field(default_factory=list)
    content: Optional[str] = None
    alignment: Optional[str] = None  # 'start', 'center', 'end' (仅用于text column)
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        result = {
            'type': self.node_type,
            'bbox': self.bbox
        }
        if self.content:
            result['content'] = self.content
        if self.alignment:
            result['alignment'] = self.alignment
        if self.children:
            result['children'] = [child.to_dict() for child in self.children]
        return result
    
    def is_group(self) -> bool:
        """判断是否为group节点"""
        return self.node_type in ['row', 'column', 'layer']


def filter_boxes(boxes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    第一步：删除多余的boxes
    1. annotation类型直接删除
    2. 高度小于0.02的image/text直接删除
    3. w * h < 0.008的元素直接删除（但legend除外）
    4. content以"source"开头的元素直接删除
    """
    filtered = []
    for box in boxes:
        box_type = box.get('type', '').upper()
        
        # 删除annotation
        if box_type == 'ANNOTATION':
            continue
        
        # 删除高度小于0.02的image/text
        height = box['bbox']['height']
        if box_type in ['IMAGE', 'TEXT'] and height < 0.02:
            continue
        
        # 删除面积小于0.008的元素（但legend除外）
        area = box['bbox']['width'] * box['bbox']['height']
        if area < 0.008 and box_type != 'LEGEND':
            continue
        
        # 删除content以"source"开头的元素（不区分大小写）
        content = box.get('content', '')
        if content and content.lower().startswith('source'):
            continue
        
        filtered.append(box)
    
    return filtered


def calculate_bbox_overlap(bbox1: Dict[str, float], bbox2: Dict[str, float]) -> float:
    """计算两个bbox的重叠面积"""
    x1_start = bbox1['x']
    x1_end = bbox1['x'] + bbox1['width']
    y1_start = bbox1['y']
    y1_end = bbox1['y'] + bbox1['height']
    
    x2_start = bbox2['x']
    x2_end = bbox2['x'] + bbox2['width']
    y2_start = bbox2['y']
    y2_end = bbox2['y'] + bbox2['height']
    
    # 计算重叠区域
    x_overlap = max(0, min(x1_end, x2_end) - max(x1_start, x2_start))
    y_overlap = max(0, min(y1_end, y2_end) - max(y1_start, y2_start))
    
    return x_overlap * y_overlap


def calculate_bbox_area(bbox: Dict[str, float]) -> float:
    """计算bbox面积"""
    return bbox['width'] * bbox['height']


def check_y_overlap(bbox1: Dict[str, float], bbox2: Dict[str, float]) -> bool:
    """检查两个bbox的y区间是否重叠"""
    y1_start = bbox1['y']
    y1_end = bbox1['y'] + bbox1['height']
    y2_start = bbox2['y']
    y2_end = bbox2['y'] + bbox2['height']
    
    return not (y1_end <= y2_start or y2_end <= y1_start)


def check_x_overlap(bbox1: Dict[str, float], bbox2: Dict[str, float]) -> bool:
    """检查两个bbox的x区间是否重叠"""
    x1_start = bbox1['x']
    x1_end = bbox1['x'] + bbox1['width']
    x2_start = bbox2['x']
    x2_end = bbox2['x'] + bbox2['width']
    
    return not (x1_end <= x2_start or x2_end <= x1_start)


def calculate_dist_x(bbox1: Dict[str, float], bbox2: Dict[str, float]) -> float:
    """计算x方向的距离"""
    # 计算两个bbox的中心点x坐标
    center1_x = bbox1['x'] + bbox1['width'] / 2
    center2_x = bbox2['x'] + bbox2['width'] / 2
    
    # 计算两个bbox的边界距离
    x1_start = bbox1['x']
    x1_end = bbox1['x'] + bbox1['width']
    x2_start = bbox2['x']
    x2_end = bbox2['x'] + bbox2['width']
    
    # 如果有重叠，距离为0
    if x1_end > x2_start and x2_end > x1_start:
        return 0
    
    # 否则返回最近边界的距离
    return min(abs(x1_start - x2_end), abs(x2_start - x1_end))


def calculate_dist_y(bbox1: Dict[str, float], bbox2: Dict[str, float]) -> float:
    """计算y方向的距离"""
    # 计算两个bbox的中心点y坐标
    center1_y = bbox1['y'] + bbox1['height'] / 2
    center2_y = bbox2['y'] + bbox2['height'] / 2
    
    # 计算两个bbox的边界距离
    y1_start = bbox1['y']
    y1_end = bbox1['y'] + bbox1['height']
    y2_start = bbox2['y']
    y2_end = bbox2['y'] + bbox2['height']
    
    # 如果有重叠，距离为0
    if y1_end > y2_start and y2_end > y1_start:
        return 0
    
    # 否则返回最近边界的距离
    return min(abs(y1_start - y2_end), abs(y2_start - y1_end))


def calculate_distance(node_a: TreeNode, node_b: TreeNode) -> float:
    """
    计算两个节点的距离
    根据节点类型调整权重
    """
    dist_x = calculate_dist_x(node_a.bbox, node_b.bbox)
    dist_y = calculate_dist_y(node_a.bbox, node_b.bbox)
    
    # 根据节点类型确定权重
    if node_a.node_type == 'row' or node_b.node_type == 'row':
        wx, wy = 0.5, 1.0
    elif node_a.node_type == 'column' or node_b.node_type == 'column':
        wx, wy = 1.0, 0.5
    else:
        wx, wy = 1.0, 1.0
    
    return math.sqrt(wx * dist_x ** 2 + wy * dist_y ** 2)


def merge_bbox(bbox1: Dict[str, float], bbox2: Dict[str, float]) -> Dict[str, float]:
    """合并两个bbox，返回包含两者的最小bbox"""
    min_x = min(bbox1['x'], bbox2['x'])
    min_y = min(bbox1['y'], bbox2['y'])
    max_x = max(bbox1['x'] + bbox1['width'], bbox2['x'] + bbox2['width'])
    max_y = max(bbox1['y'] + bbox1['height'], bbox2['y'] + bbox2['height'])
    
    return {
        'x': min_x,
        'y': min_y,
        'width': max_x - min_x,
        'height': max_y - min_y
    }


def is_text_only_group(node: TreeNode) -> bool:
    """判断节点是否只包含text"""
    if node.node_type == 'text':
        return True
    elif node.node_type in ['row', 'column']:
        return all(is_text_only_group(child) for child in node.children)
    return False


def calculate_alignment(nodes: List[TreeNode]) -> str:
    """
    根据节点列表计算对齐方式（用于text column的水平对齐）
    返回 'start', 'center', 或 'end'
    """
    if len(nodes) < 2:
        return 'start'
    
    x_starts = [node.bbox['x'] for node in nodes]
    x_ends = [node.bbox['x'] + node.bbox['width'] for node in nodes]
    x_centers = [(node.bbox['x'] + node.bbox['x'] + node.bbox['width']) / 2 for node in nodes]
    
    # 计算变异系数 (标准差/平均值)
    import statistics
    
    def cv(values):
        if len(values) < 2:
            return 0
        mean = statistics.mean(values)
        if mean == 0:
            return 0
        return statistics.stdev(values) / abs(mean)
    
    cv_start = cv(x_starts)
    cv_center = cv(x_centers)
    cv_end = cv(x_ends)
    
    # 选择变异系数最小的作为对齐方式
    min_cv = min(cv_start, cv_center, cv_end)
    if min_cv == cv_start:
        return 'start'
    elif min_cv == cv_center:
        return 'center'
    else:
        return 'end'


def calculate_row_alignment(nodes: List[TreeNode]) -> str:
    """
    根据row中的节点列表计算垂直对齐方式
    返回 'top', 'center', 或 'bottom'
    """
    if len(nodes) < 2:
        return 'center'
    
    y_tops = [node.bbox['y'] for node in nodes]
    y_bottoms = [node.bbox['y'] + node.bbox['height'] for node in nodes]
    y_centers = [node.bbox['y'] + node.bbox['height'] / 2 for node in nodes]
    
    # 计算变异系数 (标准差/平均值)
    import statistics
    
    def cv(values):
        if len(values) < 2:
            return 0
        mean = statistics.mean(values)
        if mean == 0:
            return 0
        return statistics.stdev(values) / abs(mean)
    
    cv_top = cv(y_tops)
    cv_center = cv(y_centers)
    cv_bottom = cv(y_bottoms)
    
    # 选择变异系数最小的作为对齐方式
    min_cv = min(cv_top, cv_center, cv_bottom)
    
    if min_cv == cv_top:
        return 'top'
    elif min_cv == cv_center:
        return 'center'
    else:
        return 'bottom'


def calculate_column_alignment(nodes: List[TreeNode]) -> str:
    """
    根据column中的节点列表计算水平对齐方式
    返回 'left', 'center', 或 'right'
    """
    if len(nodes) < 2:
        return 'center'
    
    x_lefts = [node.bbox['x'] for node in nodes]
    x_rights = [node.bbox['x'] + node.bbox['width'] for node in nodes]
    x_centers = [node.bbox['x'] + node.bbox['width'] / 2 for node in nodes]
    
    # 计算变异系数 (标准差/平均值)
    import statistics
    
    def cv(values):
        if len(values) < 2:
            return 0
        mean = statistics.mean(values)
        if mean == 0:
            return 0
        return statistics.stdev(values) / abs(mean)
    
    cv_left = cv(x_lefts)
    cv_center = cv(x_centers)
    cv_right = cv(x_rights)
    
    # 选择变异系数最小的作为对齐方式
    min_cv = min(cv_left, cv_center, cv_right)
    
    if min_cv == cv_left:
        return 'left'
    elif min_cv == cv_center:
        return 'center'
    else:
        return 'right'


def merge_nodes(node_a: TreeNode, node_b: TreeNode) -> TreeNode:
    """
    合并两个节点
    根据重叠情况决定创建layer、row还是column
    特殊规则：
    1. 只包含text的group，即使存在overlap，也属于column or row
    2. 如果一个是layer，另一个是row/column，将row/column加入layer
    """
    # 特殊规则：如果一个是layer，另一个是row或column，将row/column加入layer
    if node_a.node_type == 'layer' and node_b.node_type in ['row', 'column']:
        node_a.children.append(node_b)
        node_a.bbox = merge_bbox(node_a.bbox, node_b.bbox)
        return node_a
    elif node_b.node_type == 'layer' and node_a.node_type in ['row', 'column']:
        node_b.children.append(node_a)
        node_b.bbox = merge_bbox(node_a.bbox, node_b.bbox)
        return node_b
    
    # 如果B是group节点，交换A和B（但不包括上面已处理的layer情况）
    if node_b.is_group() and not node_a.is_group():
        node_a, node_b = node_b, node_a
    
    # 检查是否都只包含text
    both_text_only = is_text_only_group(node_a) and is_text_only_group(node_b)
    
    # 计算重叠
    overlap_area = calculate_bbox_overlap(node_a.bbox, node_b.bbox)
    area_a = calculate_bbox_area(node_a.bbox)
    area_b = calculate_bbox_area(node_b.bbox)
    min_area = min(area_a, area_b)
    
    # 判断是否重叠超过10%
    # 但如果都只包含text，则不创建layer，而是创建row/column
    if overlap_area > 0.1 * min_area and not both_text_only:
        # 创建layer或添加到现有layer
        if node_a.node_type == 'layer':
            node_a.children.append(node_b)
            node_a.bbox = merge_bbox(node_a.bbox, node_b.bbox)
            return node_a
        else:
            merged_bbox = merge_bbox(node_a.bbox, node_b.bbox)
            layer_node = TreeNode(
                node_type='layer',
                bbox=merged_bbox,
                children=[node_a, node_b]
            )
            return layer_node
    
    # 特殊规则：对于text-only的节点，只有x坐标没有overlap时才创建row，否则都创建column
    if both_text_only:
        x_overlap = check_x_overlap(node_a.bbox, node_b.bbox)
        
        if not x_overlap:
            # x没有重叠，创建row
            if node_a.node_type == 'row':
                node_a.children.append(node_b)
                node_a.bbox = merge_bbox(node_a.bbox, node_b.bbox)
                # 按box中心x坐标排序
                node_a.children.sort(key=lambda n: n.bbox['x'] + n.bbox['width'] / 2)
                # 计算row的垂直对齐
                node_a.alignment = calculate_row_alignment(node_a.children)
                return node_a
            else:
                merged_bbox = merge_bbox(node_a.bbox, node_b.bbox)
                # 按box中心x坐标排序
                children = sorted([node_a, node_b], key=lambda n: n.bbox['x'] + n.bbox['width'] / 2)
                row_node = TreeNode(
                    node_type='row',
                    bbox=merged_bbox,
                    children=children,
                    alignment=calculate_row_alignment(children)
                )
                return row_node
        else:
            # x有重叠，创建column
            if node_a.node_type == 'column':
                node_a.children.append(node_b)
                node_a.bbox = merge_bbox(node_a.bbox, node_b.bbox)
                # 按box中心y坐标排序
                node_a.children.sort(key=lambda n: n.bbox['y'] + n.bbox['height'] / 2)
                # 如果是text only，使用text对齐；否则使用通用column对齐
                if is_text_only_group(node_a):
                    node_a.alignment = calculate_alignment(node_a.children)
                else:
                    node_a.alignment = calculate_column_alignment(node_a.children)
                return node_a
            else:
                merged_bbox = merge_bbox(node_a.bbox, node_b.bbox)
                # 按box中心y坐标排序
                children = sorted([node_a, node_b], key=lambda n: n.bbox['y'] + n.bbox['height'] / 2)
                column_node = TreeNode(
                    node_type='column',
                    bbox=merged_bbox,
                    children=children
                )
                # 如果是text only，使用text对齐；否则使用通用column对齐
                if is_text_only_group(column_node):
                    column_node.alignment = calculate_alignment(children)
                else:
                    column_node.alignment = calculate_column_alignment(children)
                return column_node
    
    # 判断是否在同一行（y区间重叠）
    elif check_y_overlap(node_a.bbox, node_b.bbox):
        # 情况1：A是row，B是row，创建新row包含所有children
        if node_a.node_type == 'row' and node_b.node_type == 'row':
            merged_bbox = merge_bbox(node_a.bbox, node_b.bbox)
            all_children = node_a.children + node_b.children
            # 按box中心x坐标排序
            all_children.sort(key=lambda n: n.bbox['x'] + n.bbox['width'] / 2)
            row_node = TreeNode(
                node_type='row',
                bbox=merged_bbox,
                children=all_children,
                alignment=calculate_row_alignment(all_children)
            )
            return row_node
        # 情况2：A是row，B不是，将B添加到A的children
        elif node_a.node_type == 'row':
            node_a.children.append(node_b)
            node_a.bbox = merge_bbox(node_a.bbox, node_b.bbox)
            # 按box中心x坐标排序
            node_a.children.sort(key=lambda n: n.bbox['x'] + n.bbox['width'] / 2)
            # 重新计算对齐
            node_a.alignment = calculate_row_alignment(node_a.children)
            return node_a
        # 情况3：B是row，A不是，将A添加到B的children
        elif node_b.node_type == 'row':
            node_b.children.append(node_a)
            node_b.bbox = merge_bbox(node_a.bbox, node_b.bbox)
            # 按box中心x坐标排序
            node_b.children.sort(key=lambda n: n.bbox['x'] + n.bbox['width'] / 2)
            # 重新计算对齐
            node_b.alignment = calculate_row_alignment(node_b.children)
            return node_b
        # 情况4：A、B都不是row，创建新row
        else:
            merged_bbox = merge_bbox(node_a.bbox, node_b.bbox)
            # 按box中心x坐标排序
            children = sorted([node_a, node_b], key=lambda n: n.bbox['x'] + n.bbox['width'] / 2)
            row_node = TreeNode(
                node_type='row',
                bbox=merged_bbox,
                children=children,
                alignment=calculate_row_alignment(children)
            )
            return row_node
    
    # 判断是否在同一列（x区间重叠）
    elif check_x_overlap(node_a.bbox, node_b.bbox):
        # 情况1：A是column，B是column，创建新column包含所有children
        if node_a.node_type == 'column' and node_b.node_type == 'column':
            merged_bbox = merge_bbox(node_a.bbox, node_b.bbox)
            all_children = node_a.children + node_b.children
            # 按box中心y坐标排序
            all_children.sort(key=lambda n: n.bbox['y'] + n.bbox['height'] / 2)
            column_node = TreeNode(
                node_type='column',
                bbox=merged_bbox,
                children=all_children
            )
            # 如果是text column，计算alignment
            if is_text_only_group(column_node):
                column_node.alignment = calculate_alignment(all_children)
            else:
                column_node.alignment = calculate_column_alignment(all_children)
            return column_node
        # 情况2：A是column，B不是，将B添加到A的children
        elif node_a.node_type == 'column':
            node_a.children.append(node_b)
            node_a.bbox = merge_bbox(node_a.bbox, node_b.bbox)
            # 按box中心y坐标排序
            node_a.children.sort(key=lambda n: n.bbox['y'] + n.bbox['height'] / 2)
            # 如果是text column，计算alignment
            if is_text_only_group(node_a):
                node_a.alignment = calculate_alignment(node_a.children)
            else:
                node_a.alignment = calculate_column_alignment(node_a.children)
            return node_a
        # 情况3：B是column，A不是，将A添加到B的children
        elif node_b.node_type == 'column':
            node_b.children.append(node_a)
            node_b.bbox = merge_bbox(node_a.bbox, node_b.bbox)
            # 按box中心y坐标排序
            node_b.children.sort(key=lambda n: n.bbox['y'] + n.bbox['height'] / 2)
            # 如果是text column，计算alignment
            if is_text_only_group(node_b):
                node_b.alignment = calculate_alignment(node_b.children)
            else:
                node_b.alignment = calculate_column_alignment(node_b.children)
            return node_b
        # 情况4：A、B都不是column，创建新column
        else:
            merged_bbox = merge_bbox(node_a.bbox, node_b.bbox)
            # 按box中心y坐标排序
            children = sorted([node_a, node_b], key=lambda n: n.bbox['y'] + n.bbox['height'] / 2)
            column_node = TreeNode(
                node_type='column',
                bbox=merged_bbox,
                children=children
            )
            # 如果是text column，计算alignment
            if is_text_only_group(column_node):
                column_node.alignment = calculate_alignment(children)
            else:
                column_node.alignment = calculate_column_alignment(children)
            return column_node
    
    # 都不满足，创建layer
    else:
        merged_bbox = merge_bbox(node_a.bbox, node_b.bbox)
        layer_node = TreeNode(
            node_type='layer',
            bbox=merged_bbox,
            children=[node_a, node_b]
        )
        return layer_node


def is_same_category(node_a: TreeNode, node_b: TreeNode) -> bool:
    """
    判断两个节点是否同类
    同类定义：
    1. 都是text/image/chart
    2. 或者都是row，且row的所有children是同一类型
    3. 或者都是column，且column的所有children是同一类型
    """
    # 基本类型
    basic_types = {'text', 'image', 'chart'}
    
    # 如果都是基本类型
    if node_a.node_type in basic_types and node_b.node_type in basic_types:
        return node_a.node_type == node_b.node_type
    
    # 获取节点的主要内容类型
    def get_main_content_type(node):
        if node.node_type in basic_types:
            return node.node_type
        elif node.node_type in ['row', 'column'] and node.children:
            # 获取children的类型
            child_types = set()
            for child in node.children:
                child_type = get_main_content_type(child)
                if child_type:
                    child_types.add(child_type)
            # 如果所有children是同一类型，返回该类型
            if len(child_types) == 1:
                return list(child_types)[0]
        return None
    
    type_a = get_main_content_type(node_a)
    type_b = get_main_content_type(node_b)
    
    # 如果都是row或都是column，且内容类型相同
    if type_a and type_b and type_a == type_b:
        if node_a.node_type == node_b.node_type and node_a.node_type in ['row', 'column']:
            return True
        # 或者一个是基本类型，另一个是包含该类型的row/column
        if node_a.node_type in basic_types or node_b.node_type in basic_types:
            return True
    
    return False


def build_scene_tree_greedy(items: List[TreeNode]) -> TreeNode:
    """
    第二步：使用贪心算法合并节点
    优先级：
    1. 优先合并y区间重叠>90%且互为最近邻的节点为row
    2. 优先合并x区间重叠>90%且互为最近邻的节点为column
    3. 合并同类节点，如果同类最近距离<0.05则合并
    4. 合并任意最近节点
    """
    step = 0
    debug_log(f"\n{'='*80}")
    debug_log(f"开始贪心合并，初始节点数: {len(items)}")
    debug_log(f"{'='*80}")
    
    while len(items) > 1:
        step += 1
        debug_log(f"\n--- 第 {step} 步合并 (剩余节点: {len(items)}) ---")
        # 打印当前剩余节点信息
        for idx, item in enumerate(items):
            debug_log(f"  [{idx}] {node_summary(item)}")
        
        # 第一步：找到y区间重叠>90%且互为最近邻的节点对，优先合并为row
        found_row_pair = False
        
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                # 计算y区间重叠度
                y_overlap_ratio = calculate_y_overlap_ratio(items[i].bbox, items[j].bbox)
                y_iou = calculate_y_iou(items[i].bbox, items[j].bbox)
                
                if y_overlap_ratio > 0.9 or y_iou > 0.75:
                    dist_ab = calculate_distance(items[i], items[j])
                    
                    # 检查是否存在C在A, B之间
                    is_mutual_nearest = True
                    for k in range(len(items)):
                        if k == i or k == j:
                            continue
                        midx = items[k].bbox['x'] + items[k].bbox['width'] / 2
                        midy = items[k].bbox['y'] + items[k].bbox['height'] / 2
                        left = min(items[i].bbox['x'] + items[i].bbox['width'] / 2, items[j].bbox['x'] + items[j].bbox['width'] / 2)
                        right = max(items[i].bbox['x'], items[j].bbox['x'])
                        top = max(items[i].bbox['y'], items[i].bbox['y'])
                        bottom = min(items[i].bbox['y'] + items[i].bbox['height'], items[i].bbox['y'] + items[j].bbox['height'])
                        
                        if midx > left and midx < right and midy >= top and midy <= bottom:
                            is_mutual_nearest = False
                            break
                    
                    if is_mutual_nearest:
                        # 找到了符合条件的pair，合并为row
                        min_i, min_j = i, j
                        found_row_pair = True
                        debug_log(f"✓ 策略1: Y重叠>90%且互为最近邻 (y_overlap={y_overlap_ratio:.2%}, dist={dist_ab:.4f})")
                        debug_log(f"  节点A: {node_summary(items[i])}")
                        debug_log(f"  节点B: {node_summary(items[j])}")
                        break
            
            if found_row_pair:
                break
        
        if not found_row_pair:
            # 第二步：找到x区间重叠>90%且互为最近邻的节点对，优先合并为column
            found_column_pair = False
            
            for i in range(len(items)):
                for j in range(i + 1, len(items)):
                    # 计算x区间重叠度
                    x_overlap_ratio = calculate_x_overlap_ratio(items[i].bbox, items[j].bbox)
                    x_iou = calculate_x_iou(items[i].bbox, items[j].bbox)
                    
                    if x_overlap_ratio > 0.9 or x_iou > 0.75:
                        # 检查是否互为最近邻
                        dist_ab = calculate_distance(items[i], items[j])
                        
                        # 检查是否存在C使得dist(A,C)<dist(A,B) AND dist(B,C)<dist(A,B)
                        is_mutual_nearest = True
                        for k in range(len(items)):
                            if k == i or k == j:
                                continue
                            midx = items[k].bbox['x'] + items[k].bbox['width'] / 2
                            midy = items[k].bbox['y'] + items[k].bbox['height'] / 2
                            top = min(items[i].bbox['y'] + items[i].bbox['height'] / 2, items[j].bbox['y'] + items[j].bbox['height'] / 2)
                            bottom = max(items[i].bbox['y'], items[j].bbox['y'])
                            left = max(items[i].bbox['x'], items[i].bbox['x'])
                            right = min(items[i].bbox['x'] + items[i].bbox['width'], items[i].bbox['x'] + items[j].bbox['width'])
                            
                            if midx > left and midx < right and midy >= top and midy <= bottom:
                                is_mutual_nearest = False
                                break
                        
                        if is_mutual_nearest:
                            # 找到了符合条件的pair，合并为column
                            min_i, min_j = i, j
                            found_column_pair = True
                            debug_log(f"✓ 策略2: X重叠>90%且互为最近邻 (x_overlap={x_overlap_ratio:.2%}, dist={dist_ab:.4f})")
                            debug_log(f"  节点A: {node_summary(items[i])}")
                            debug_log(f"  节点B: {node_summary(items[j])}")
                            break
                
                if found_column_pair:
                    break
        
        if not found_row_pair and not found_column_pair:
            # 第三步：找到距离最近的同类节点对
            min_same_dist = float('inf')
            min_same_i, min_same_j = -1, -1
            
            for i in range(len(items)):
                for j in range(i + 1, len(items)):
                    if is_same_category(items[i], items[j]):
                        dist = calculate_distance(items[i], items[j])
                        if dist < min_same_dist:
                            min_same_dist = dist
                            min_same_i, min_same_j = i, j
            
            # 如果找到了同类节点对，且距离<0.05，优先合并
            if min_same_i != -1 and min_same_dist < 0.05:
                min_i, min_j = min_same_i, min_same_j
                debug_log(f"✓ 策略3: 同类节点且距离<0.05 (dist={min_same_dist:.4f})")
                debug_log(f"  节点A: {node_summary(items[min_i])}")
                debug_log(f"  节点B: {node_summary(items[min_j])}")
            else:
                # 第四步：找到距离最近的任意节点对
                min_dist = float('inf')
                min_i, min_j = 0, 1
                
                for i in range(len(items)):
                    for j in range(i + 1, len(items)):
                        dist = calculate_distance(items[i], items[j])
                        if dist < min_dist:
                            min_dist = dist
                            min_i, min_j = i, j
                
                debug_log(f"✓ 策略4: 最近的任意节点对 (dist={min_dist:.4f})")
                debug_log(f"  节点A: {node_summary(items[min_i])}")
                debug_log(f"  节点B: {node_summary(items[min_j])}")
        
        # 获取最近的两个节点
        node_a = items[min_i]
        node_b = items[min_j]
        
        # 从items中移除这两个节点
        # 先移除索引大的，避免索引变化
        if min_i > min_j:
            items.pop(min_i)
            items.pop(min_j)
        else:
            items.pop(min_j)
            items.pop(min_i)
        
        # 合并节点
        merged_node = merge_nodes(node_a, node_b)
        
        debug_log(f"  → 合并结果: {node_summary(merged_node)}")
        
        # 添加回items
        items.append(merged_node)
    
    debug_log(f"\n{'='*80}")
    debug_log(f"合并完成！最终节点: {node_summary(items[0])}")
    debug_log(f"{'='*80}\n")
    
    return items[0]


def calculate_y_iou(bbox1: dict, bbox2: dict) -> float:
    """
    计算两个bbox在y方向的IOU（交并比）
    """
    y1_start = bbox1['y']
    y1_end = bbox1['y'] + bbox1['height']
    y2_start = bbox2['y']
    y2_end = bbox2['y'] + bbox2['height']

    # 交集
    overlap_start = max(y1_start, y2_start)
    overlap_end = min(y1_end, y2_end)
    if overlap_end <= overlap_start:
        return 0.0
    intersection = overlap_end - overlap_start

    # 并集
    union = (y1_end - y1_start) + (y2_end - y2_start) - intersection
    if union <= 0:
        return 0.0
    return intersection / union

def calculate_x_iou(bbox1: dict, bbox2: dict) -> float:
    """
    计算两个bbox在x方向的IOU（交并比）
    """
    x1_start = bbox1['x']
    x1_end = bbox1['x'] + bbox1['width']
    x2_start = bbox2['x']
    x2_end = bbox2['x'] + bbox2['width']

    # 交集
    overlap_start = max(x1_start, x2_start)
    overlap_end = min(x1_end, x2_end)
    if overlap_end <= overlap_start:
        return 0.0
    intersection = overlap_end - overlap_start

    # 并集
    union = (x1_end - x1_start) + (x2_end - x2_start) - intersection
    if union <= 0:
        return 0.0
    return intersection / union

def calculate_y_overlap_ratio(bbox1: Dict[str, float], bbox2: Dict[str, float]) -> float:
    """
    计算两个bbox的y区间重合度
    返回重合长度 / 较小区间长度
    """
    y1_start = bbox1['y']
    y1_end = bbox1['y'] + bbox1['height']
    y2_start = bbox2['y']
    y2_end = bbox2['y'] + bbox2['height']
    
    # 计算重合区间
    overlap_start = max(y1_start, y2_start)
    overlap_end = min(y1_end, y2_end)
    
    if overlap_end <= overlap_start:
        return 0.0
    
    overlap_length = overlap_end - overlap_start
    max_height = max(bbox1['height'], bbox2['height'])
    
    if max_height == 0:
        return 0.0
    
    return overlap_length / max_height


def calculate_x_overlap_ratio(bbox1: Dict[str, float], bbox2: Dict[str, float]) -> float:
    """
    计算两个bbox的x区间重合度
    返回重合长度 / 较小区间长度
    """
    x1_start = bbox1['x']
    x1_end = bbox1['x'] + bbox1['width']
    x2_start = bbox2['x']
    x2_end = bbox2['x'] + bbox2['width']
    
    # 计算重合区间
    overlap_start = max(x1_start, x2_start)
    overlap_end = min(x1_end, x2_end)
    
    if overlap_end <= overlap_start:
        return 0.0
    
    overlap_length = overlap_end - overlap_start
    max_width = max(bbox1['width'], bbox2['width'])
    
    if max_width == 0:
        return 0.0
    
    return overlap_length / max_width


def post_process_layers(node: TreeNode) -> None:
    """
    后处理layer节点：
    1. 如果layer中任意两个box的y区间重合度>75%，且不overlap，则合并成row
    2. layer的children按y坐标排序
    """
    # 递归处理所有children
    for child in node.children:
        post_process_layers(child)
    
    # 只处理layer节点
    if node.node_type != 'layer':
        return
    
    # 尝试合并符合条件的children
    merged = True
    while merged and len(node.children) > 1:
        merged = False
        
        for i in range(len(node.children)):
            for j in range(i + 1, len(node.children)):
                child_a = node.children[i]
                child_b = node.children[j]
                
                # 计算y区间重合度
                y_overlap_ratio = calculate_y_overlap_ratio(child_a.bbox, child_b.bbox)
                
                # 计算是否有bbox overlap
                bbox_overlap = calculate_bbox_overlap(child_a.bbox, child_b.bbox)
                
                # 如果y区间重合度>75%，且没有bbox overlap，则合并成row
                if y_overlap_ratio > 0.75 and bbox_overlap == 0:
                    # 创建row节点
                    merged_bbox = merge_bbox(child_a.bbox, child_b.bbox)
                    # 按box中心x坐标排序
                    children = sorted([child_a, child_b], key=lambda n: n.bbox['x'] + n.bbox['width'] / 2)
                    row_node = TreeNode(
                        node_type='row',
                        bbox=merged_bbox,
                        children=children,
                        alignment=calculate_row_alignment(children)
                    )
                    
                    # 从layer中移除这两个children
                    node.children.pop(j)
                    node.children.pop(i)
                    
                    # 添加row节点
                    node.children.append(row_node)
                    
                    merged = True
                    break
            
            if merged:
                break
    
    # layer的children按box中心y坐标排序
    node.children.sort(key=lambda n: n.bbox['y'] + n.bbox['height'] / 2)

def calculate_alignment_in_column(item_bbox: Dict[str, float], column_bbox: Dict[str, float]) -> str:
    """
    根据元素在column中的位置判断水平对齐方式
    返回 'left', 'center', 或 'right'
    """
    eps = 0.1
    item_x1 = item_bbox['x']
    item_x2 = item_bbox['x'] + item_bbox['width']
    column_x1 = column_bbox['x']
    column_x2 = column_bbox['x'] + column_bbox['width']

    left_aligned = abs(item_x1 - column_x1) < eps
    right_aligned = abs(item_x2 - column_x2) < eps

    # 下边界贴边且上边界贴边，则center
    if left_aligned and right_aligned:
        return 'center'

    left_gap = item_x1 - column_x1
    right_gap = column_x2 - item_x2
    mid_delta = abs((item_x2 + item_x1) / 2 - (column_x2 + column_x1) / 2)

    if mid_delta < left_gap and mid_delta < right_gap:
        return 'center'
    elif left_gap < right_gap:
        return 'left'
    else:
        return 'right'


def calculate_alignment_in_row(item_bbox: Dict[str, float], row_bbox: Dict[str, float]) -> str:
    """
    根据元素在row中的位置判断垂直对齐方式
    返回 'top', 'center', 或 'bottom'
    """
    eps = 0.01
    item_y1 = item_bbox['y']
    item_y2 = item_bbox['y'] + item_bbox['height']
    row_y1 = row_bbox['y']
    row_y2 = row_bbox['y'] + row_bbox['height']

    top_aligned = abs(item_y1 - row_y1) < eps
    bottom_aligned = abs(item_y2 - row_y2) < eps

    # 下边界贴边且上边界贴边，则center
    if top_aligned and bottom_aligned:
        return 'center'

    top_gap = item_y1 - row_y1
    bottom_gap = row_y2 - item_y2
    mid_delta = abs((item_y2 + item_y1) / 2 - (row_y2 + row_y1) / 2)

    if mid_delta < top_gap and mid_delta < bottom_gap:
        return 'center'
    elif top_gap < bottom_gap:
        return 'top'
    else:
        return 'bottom'


def calculate_alignment_in_layer(item_bbox: Dict[str, float], layer_bbox: Dict[str, float]) -> str:
    """
    根据元素在layer中的位置判断对齐方式
    返回 'background' 或 9个方位之一
    """
    # 占据80%及以上面积就算background
    layer_area = layer_bbox['width'] * layer_bbox['height']
    item_area = item_bbox['width'] * item_bbox['height']
    if layer_area > 0 and (item_area / layer_area) >= 0.8:
        return 'background'
    # 优先判断是否贴边
    eps = 0.01

    item_x1 = item_bbox['x']
    item_x2 = item_bbox['x'] + item_bbox['width']
    item_y1 = item_bbox['y']
    item_y2 = item_bbox['y'] + item_bbox['height']

    layer_x1 = layer_bbox['x']
    layer_x2 = layer_bbox['x'] + layer_bbox['width']
    layer_y1 = layer_bbox['y']
    layer_y2 = layer_bbox['y'] + layer_bbox['height']

    left = abs(item_x1 - layer_x1) < eps
    right = abs(item_x2 - layer_x2) < eps
    top = abs(item_y1 - layer_y1) < eps
    bottom = abs(item_y2 - layer_y2) < eps

    # 优先判断left/right贴边
    if left and top and not bottom and not right:
        return 'top-left'
    if right and top and not bottom and not left:
        return 'top-right'
    if left and bottom and not top and not right:
        return 'bottom-left'
    if right and bottom and not top and not left:
        return 'bottom-right'
    if left and not top and not bottom:
        return 'left'
    if right and not top and not bottom:
        return 'right'
    if top and not left and not right:
        return 'top'
    if bottom and not left and not right:
        return 'bottom'

    # 若不贴边，按中心点位置三分法
    # 计算元素的中心点
    item_center_x = item_bbox['x'] + item_bbox['width'] / 2
    item_center_y = item_bbox['y'] + item_bbox['height'] / 2

    layer_width = layer_bbox['width']
    layer_height = layer_bbox['height']

    # 水平方向：左/中/右
    if item_center_x < layer_x1 + layer_width / 3:
        h_pos = 'left'
    elif item_center_x > layer_x1 + layer_width * 2 / 3:
        h_pos = 'right'
    else:
        h_pos = 'center'

    # 垂直方向：上/中/下
    if item_center_y < layer_y1 + layer_height / 3:
        v_pos = 'top'
    elif item_center_y > layer_y1 + layer_height * 2 / 3:
        v_pos = 'bottom'
    else:
        v_pos = 'center'

    # 组合位置
    if h_pos == 'center' and v_pos == 'center':
        return 'center'
    elif h_pos == 'center':
        return v_pos  # 'top' or 'bottom'
    elif v_pos == 'center':
        return h_pos  # 'left' or 'right'
    else:
        return f'{v_pos}-{h_pos}'  # 'top-left', 'top-right', 'bottom-left', 'bottom-right'


def apply_column_alignment_rules(node: TreeNode, apply_special_rules: bool = True) -> None:
    """
    为column的children应用alignment规则
    
    参数:
        node: column节点
        apply_special_rules: 是否应用特殊规则（text宽度规则和左对齐传播规则）
    """
    if node.node_type != 'column' or not node.children:
        return
    
    for i, child in enumerate(node.children):
        # 基本alignment计算
        child.alignment = calculate_alignment_in_column(child.bbox, node.bbox)
        
        if apply_special_rules:
            # 特殊规则1：对于text，如果宽度 > column宽度的80%，设置为left
            if child.node_type == 'text':
                text_width = child.bbox['width']
                column_width = node.bbox['width']
                if text_width > column_width * 0.8:
                    if child.alignment != 'left':
                        debug_log(f"    → 修正text alignment: {child.alignment} → left (text_width={text_width:.3f} > column_width*0.8={column_width*0.8:.3f})")
                    child.alignment = 'left'
            
            # 特殊规则2：如果前一个child是left，当前child不是left但left_gap < 0.1，修正为left
            if i > 0:
                prev_child = node.children[i - 1]
                if hasattr(prev_child, 'alignment') and prev_child.alignment == 'left':
                    if child.alignment != 'left':
                        child_x1 = child.bbox['x']
                        column_x1 = node.bbox['x']
                        left_gap = child_x1 - column_x1
                        
                        if left_gap < 0.1:
                            debug_log(f"    → 修正alignment: {child.alignment} → left (前一个child是left且left_gap={left_gap:.3f} < 0.1)")
                            child.alignment = 'left'


def post_process_alignment(node: TreeNode) -> None:
    """
    后处理：为所有节点设置alignment属性
    1. column中的元素：left/center/right
    2. row中的元素：top/center/bottom
    3. layer中的元素：background 或 9个方位
    特殊规则：
    - 对于text，如果text_width > column_width * 0.8，那么alignment = left
    - 对于column，如果前一个child的alignment = left，当前child的alignment != left但是left_gap < 0.1，那么修正其alignment = left
    """
    # 为当前节点的所有children设置alignment
    if node.node_type == 'column' and node.children:
        apply_column_alignment_rules(node, apply_special_rules=True)
        for child in node.children:
            debug_log(f"  Column child {node_summary(child)} alignment={child.alignment}")
    
    elif node.node_type == 'row' and node.children:
        for child in node.children:
            child.alignment = calculate_alignment_in_row(child.bbox, node.bbox)
            debug_log(f"  Row child {node_summary(child)} alignment={child.alignment}")
    
    elif node.node_type == 'layer' and node.children:
        for child in node.children:
            child.alignment = calculate_alignment_in_layer(child.bbox, node.bbox)
            debug_log(f"  Layer child {node_summary(child)} alignment={child.alignment}")
    
    # 递归处理所有children
    for child in node.children:
        post_process_alignment(child)


def merge_consecutive_texts_in_column(node: TreeNode) -> None:
    """
    合并column中连续的、alignment相同的、距离<0.05的text元素
    """
    if node.node_type != 'column' or len(node.children) < 2:
        return
    
    debug_log(f"\n检查column是否需要合并text，当前有{len(node.children)}个子节点")
    
    merged = True
    while merged and len(node.children) >= 2:
        merged = False
        
        for i in range(len(node.children) - 1):
            child_a = node.children[i]
            child_b = node.children[i + 1]
            
            # 检查是否都是text节点
            if child_a.node_type == 'text' and child_b.node_type == 'text':
                # 检查alignment是否相同
                if hasattr(child_a, 'alignment') and hasattr(child_b, 'alignment'):
                    if child_a.alignment == child_b.alignment:
                        # 计算y方向距离
                        y_gap = child_b.bbox['y'] - (child_a.bbox['y'] + child_a.bbox['height'])
                        
                        if y_gap < 0.05:
                            debug_log(f"  → 合并text: {node_summary(child_a)} + {node_summary(child_b)} (y_gap={y_gap:.4f}, alignment={child_a.alignment})")
                            
                            # 合并成新的column
                            merged_bbox = merge_bbox(child_a.bbox, child_b.bbox)
                            
                            new_column = TreeNode(
                                node_type='column',
                                bbox=merged_bbox,
                                children=[child_a, child_b],
                                alignment=child_a.alignment  # 保持原alignment
                            )
                            
                            # 替换这两个节点
                            node.children[i] = new_column
                            node.children.pop(i + 1)
                            
                            merged = True
                            break
        
        if merged:
            # 重新计算所有children的alignment，并应用特殊规则
            apply_column_alignment_rules(node, apply_special_rules=True)


def post_process_merge_texts(node: TreeNode) -> None:
    """
    递归遍历tree，合并column中的连续text
    """
    # 先递归处理所有children
    for child in node.children:
        post_process_merge_texts(child)
    
    # 然后处理当前节点
    if node.node_type == 'column':
        merge_consecutive_texts_in_column(node)


def check_bbox_intersect(bbox1: Dict[str, float], bbox2: Dict[str, float]) -> bool:
    """检查两个bbox是否相交（有overlap）"""
    x1_start = bbox1['x']
    x1_end = bbox1['x'] + bbox1['width']
    y1_start = bbox1['y']
    y1_end = bbox1['y'] + bbox1['height']
    
    x2_start = bbox2['x']
    x2_end = bbox2['x'] + bbox2['width']
    y2_start = bbox2['y']
    y2_end = bbox2['y'] + bbox2['height']
    
    # 如果在x或y方向上完全分离，则不相交
    if x1_end <= x2_start or x2_end <= x1_start:
        return False
    if y1_end <= y2_start or y2_end <= y1_start:
        return False
    
    return True


def divide_and_process(items: List[TreeNode]) -> TreeNode:
    """
    Top-down方法：尝试按y坐标间隙划分行
    如果能够划分，则对每一行递归调用build_scene_tree_greedy，然后构建column
    如果不能划分，则检查是否有背景image，如果有则特殊处理，否则直接调用build_scene_tree_greedy
    """
    n = len(items)
    
    if n == 0:
        raise ValueError("items不能为空")
    
    if n == 1:
        return items[0]
    
    # 按中心点排序，x为第一键，y为第二键
    items_sorted = sorted(items, key=lambda node: (
        node.bbox['y'] + node.bbox['height'] / 2,
        node.bbox['x'] + node.bbox['width'] / 2
    ))
    
    debug_log(f"\n{'='*80}")
    debug_log(f"Top-down divide_and_process: {n}个节点")
    debug_log(f"{'='*80}")
    
    column_items = []
    last = 0
    
    # 尝试按y坐标间隙划分行
    for k in range(n - 1):
        # 计算items[last...k]的最大y2
        max_y2 = max(
            items_sorted[i].bbox['y'] + items_sorted[i].bbox['height']
            for i in range(last, k + 1)
        )
        
        # 计算items[k+1...n-1]的最小y1
        min_y1 = min(
            items_sorted[i].bbox['y']
            for i in range(k + 1, n)
        )
        
        debug_log(f"k={k}: max_y2={max_y2:.4f}, min_y1={min_y1:.4f}, gap={min_y1 - max_y2:.4f}")
        
        # 如果存在明显的y间隙（阈值为0.005）
        if min_y1 >= max_y2 - 0.005:
            # 构建这一行的scene tree
            row_items = items_sorted[last:k + 1]
            debug_log(f"  → 找到行分割点，行包含 {len(row_items)} 个节点")
            
            if len(row_items) == 1:
                node = row_items[0]
            else:
                node = build_scene_tree_greedy(row_items)
            
            column_items.append(node)
            last = k + 1
    
    # 如果没有找到任何分割点
    if last == 0:
        debug_log("  → 没有找到行分割点")
        
        # 检查是否有一个image与所有其他元素相交，且总元素数量>=3
        if n >= 3:
            background_image_idx = -1
            
            for i, node in enumerate(items_sorted):
                if node.node_type == 'image':
                    # 检查这个image是否与所有其他元素相交
                    intersects_all = True
                    for j, other_node in enumerate(items_sorted):
                        if i != j:
                            if not check_bbox_intersect(node.bbox, other_node.bbox):
                                intersects_all = False
                                break
                    
                    if intersects_all:
                        background_image_idx = i
                        debug_log(f"  → 找到背景image: {node_summary(node)}")
                        break
            
            # 如果找到了背景image
            if background_image_idx != -1:
                background_image = items_sorted[background_image_idx]
                
                # 计算所有元素的总bbox
                all_x_min = min(node.bbox['x'] for node in items_sorted)
                all_x_max = max(node.bbox['x'] + node.bbox['width'] for node in items_sorted)
                all_y_min = min(node.bbox['y'] for node in items_sorted)
                all_y_max = max(node.bbox['y'] + node.bbox['height'] for node in items_sorted)
                
                # 修改background_image的bbox
                background_image.bbox = {
                    'x': all_x_min,
                    'y': all_y_min,
                    'width': all_x_max - all_x_min,
                    'height': all_y_max - all_y_min
                }
                
                debug_log(f"  → 修改背景image的bbox为整体范围: x=[{all_x_min:.3f},{all_x_max:.3f}], y=[{all_y_min:.3f},{all_y_max:.3f}]")
                
                # 获取剩余元素（除了background_image）
                remaining_items = [node for i, node in enumerate(items_sorted) if i != background_image_idx]
                
                debug_log(f"  → 递归处理剩余的{len(remaining_items)}个元素")
                
                # 递归处理剩余元素
                remaining_root = divide_and_process(remaining_items)
                
                # 检查remaining_root是否为layer
                if remaining_root.node_type == 'layer':
                    # 将background_image加入layer
                    debug_log(f"  → 剩余元素构成layer，将背景image加入layer")
                    remaining_root.children.insert(0, background_image)  # 插入到最前面作为底层
                    remaining_root.bbox = background_image.bbox  # 更新bbox
                    return remaining_root
                else:
                    # 创建新的layer包含background_image和remaining_root
                    debug_log(f"  → 创建新layer包含背景image和剩余元素")
                    layer_node = TreeNode(
                        node_type='layer',
                        bbox=background_image.bbox,
                        children=[background_image, remaining_root]
                    )
                    return layer_node
        
        # 没有找到背景image，直接使用greedy算法
        debug_log("  → 使用greedy算法")
        return build_scene_tree_greedy(items_sorted)
    
    # 处理最后一组
    if last < n:
        remaining_items = items_sorted[last:]
        debug_log(f"  → 处理最后一行，包含 {len(remaining_items)} 个节点")
        
        if len(remaining_items) == 1:
            node = remaining_items[0]
        else:
            node = build_scene_tree_greedy(remaining_items)
        
        column_items.append(node)
    
    # 构建column节点
    if len(column_items) == 1:
        root = column_items[0]
    else:
        debug_log(f"  → 构建column，包含 {len(column_items)} 行")
        # 合并所有行的bbox
        merged_bbox = column_items[0].bbox
        for item in column_items[1:]:
            merged_bbox = merge_bbox(merged_bbox, item.bbox)
        
        root = TreeNode(
            node_type='column',
            bbox=merged_bbox,
            children=column_items
        )
        
        # 计算column的对齐方式
        if is_text_only_group(root):
            root.alignment = calculate_alignment(column_items)
        else:
            root.alignment = calculate_column_alignment(column_items)
    
    debug_log(f"{'='*80}")
    debug_log(f"Top-down完成，返回: {node_summary(root)}")
    debug_log(f"{'='*80}\n")
    
    return root


def build_scene_tree(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    构建scene tree的主函数
    """
    boxes = data.get('boxes', [])
    
    # 第一步：过滤boxes
    filtered_boxes = filter_boxes(boxes)
    
    # 如果没有剩余的boxes
    if len(filtered_boxes) == 0:
        return {
            'image_width': data.get('image_width'),
            'image_height': data.get('image_height'),
            'scene_tree': {
                'type': 'root',
                'bbox': {'x': 0, 'y': 0, 'width': 1, 'height': 1},
                'children': []
            }
        }
    
    # 第二步：检查并normalize坐标
    # 找到所有boxes的边界
    x_min = min(box['bbox']['x'] for box in filtered_boxes)
    x_max = max(box['bbox']['x'] + box['bbox']['width'] for box in filtered_boxes)
    y_min = min(box['bbox']['y'] for box in filtered_boxes)
    y_max = max(box['bbox']['y'] + box['bbox']['height'] for box in filtered_boxes)
    
    debug_log(f"原始边界: x=[{x_min:.3f}, {x_max:.3f}], y=[{y_min:.3f}, {y_max:.3f}]")
    
    # 判断是否需要normalize
    x_scale = 1.0
    y_scale = 1.0
    
    if x_max < 0.85:
        x_scale = 0.95 / x_max
        debug_log(f"X坐标需要normalize: x_max={x_max:.3f} < 0.85, scale={x_scale:.3f}")
    
    if y_max < 0.85:
        y_scale = 0.95 / y_max
        debug_log(f"Y坐标需要normalize: y_max={y_max:.3f} < 0.85, scale={y_scale:.3f}")
    
    # 应用normalize
    if x_scale != 1.0 or y_scale != 1.0:
        for box in filtered_boxes:
            bbox = box['bbox']
            bbox['x'] = bbox['x'] * x_scale
            bbox['width'] = bbox['width'] * x_scale
            bbox['y'] = bbox['y'] * y_scale
            bbox['height'] = bbox['height'] * y_scale
        
        # 重新计算边界
        x_max_new = max(box['bbox']['x'] + box['bbox']['width'] for box in filtered_boxes)
        y_max_new = max(box['bbox']['y'] + box['bbox']['height'] for box in filtered_boxes)
        debug_log(f"Normalize后边界: x_max={x_max_new:.3f}, y_max={y_max_new:.3f}")
    
    # 转换为TreeNode列表
    items = []
    for box in filtered_boxes:
        node = TreeNode(
            node_type=box.get('type', '').lower(),
            bbox=box['bbox'],
            content=box.get('content')
        )
        items.append(node)
    
    # 第三步：Top-down划分 + 贪心合并
    if len(items) == 1:
        root = items[0]
    else:
        root = divide_and_process(items)
    
    # 第四步：后处理layer节点
    post_process_layers(root)
    
    # 第五步：设置所有节点的alignment属性
    debug_log("\n开始设置alignment属性")
    post_process_alignment(root)
    root.alignment = 'center'
    
    # 第六步：合并column中的连续text
    debug_log("\n开始合并连续text")
    post_process_merge_texts(root)
    
    # 返回结果
    result = {
        'image_width': data.get('image_width'),
        'image_height': data.get('image_height'),
        'scene_tree': root.to_dict()
    }
    
    return result


def main():
    """主函数"""
    import sys
    
    if len(sys.argv) < 2:
        print("用法: python build_scene_tree.py <input_json> [output_json]")
        sys.exit(1)
    
    input_file = sys.argv[1]
    output_file = sys.argv[2] if len(sys.argv) > 2 else None
    
    # 读取输入文件
    with open(input_file, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    # 构建scene tree
    result = build_scene_tree(data)
    
    # 输出结果
    if output_file:
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(result, f, indent=2, ensure_ascii=False)
        print(f"Scene tree已保存到: {output_file}")
    else:
        print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
