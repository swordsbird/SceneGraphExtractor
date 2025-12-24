"""
Template Validator
验证抽取的template是否符合EBNF定义的规范
"""

import json
from typing import Dict, List, Tuple, Optional


class TemplateValidator:
    """验证template结构的合法性"""
    
    VALID_COLOR_SCHEMES = ['MONOCHROMATIC', 'ANALOGOUS', 'COMPLEMENTARY', 'TRIADIC', 'CUSTOM']
    VALID_NODE_TYPES = ['GROUP', 'STACK', 'TEXT', 'IMAGE', 'CHART', 'SHAPE']
    VALID_DIRECTIONS = ['ROW', 'COLUMN']
    VALID_ALIGNMENTS_MAIN = ['START', 'CENTER', 'END', 'SPACE_BETWEEN', 'SPACE_AROUND']
    VALID_ALIGNMENTS_CROSS = ['START', 'CENTER', 'END', 'STRETCH']
    VALID_POSITION_ALIGNS = [
        'TOP_LEFT', 'TOP_CENTER', 'TOP_RIGHT',
        'CENTER_LEFT', 'CENTER', 'CENTER_RIGHT',
        'BOTTOM_LEFT', 'BOTTOM_CENTER', 'BOTTOM_RIGHT'
    ]
    VALID_TEXT_ROLES = ['TITLE_PRIMARY', 'TITLE_NUMBER', 'TITLE_CONTEXT', 'SUBTITLE', 'CAPTION', 'BODY']
    VALID_TEXT_ALIGNS = ['LEFT', 'CENTER', 'RIGHT', 'JUSTIFY']
    VALID_IMAGE_FITS = ['COVER', 'CONTAIN', 'FILL']
    VALID_CHART_TYPES = ['BAR', 'LINE', 'PIE', 'DONUT', 'AREA', 'SCATTER', 'OTHER']
    VALID_SHAPE_TYPES = ['RECT', 'CIRCLE', 'ELLIPSE', 'LINE', 'PATH', 'POLYGON']
    VALID_OVERLAP_TYPES = ['FULLY_INSIDE', 'NON_OVERLAP', 'PARTIALLY_OVERLAP']
    VALID_ALIGNMENT_TYPES = ['TOP', 'BOTTOM', 'LEFT', 'RIGHT', 'CENTER_HORIZONTAL', 'CENTER_VERTICAL']
    
    def __init__(self):
        self.errors: List[str] = []
        self.warnings: List[str] = []
    
    def validate(self, template: Dict, strict: bool = False) -> Tuple[bool, List[str], List[str]]:
        """
        验证template
        
        Args:
            template: 要验证的template字典
            strict: 是否启用严格模式（检查所有可选字段）
            
        Returns:
            (is_valid, errors, warnings)
        """
        self.errors = []
        self.warnings = []
        self.strict = strict
        
        # 验证顶层结构
        if 'theme' not in template:
            self.errors.append("缺少必需的 'theme' 字段")
        else:
            self._validate_theme(template['theme'])
        
        if 'root' not in template:
            self.errors.append("缺少必需的 'root' 字段")
        else:
            self._validate_node(template['root'], is_root=True)
        
        is_valid = len(self.errors) == 0
        return is_valid, self.errors, self.warnings
    
    def _validate_theme(self, theme: Dict):
        """验证Theme"""
        # 验证Colors
        if 'colors' in theme:
            colors = theme['colors']
            
            if 'scheme' in colors:
                if colors['scheme'] not in self.VALID_COLOR_SCHEMES:
                    self.errors.append(f"无效的color scheme: {colors['scheme']}")
            elif self.strict:
                self.warnings.append("Colors中缺少 'scheme' 字段")
            
            # 验证语义化颜色
            semantic_colors = ['background', 'foreground', 'primary', 'secondary', 'accent']
            for color_key in semantic_colors:
                if color_key in colors:
                    if not isinstance(colors[color_key], str):
                        self.errors.append(f"颜色值 '{color_key}' 应该是字符串")
        elif self.strict:
            self.warnings.append("Theme中缺少 'colors' 字段")
        
        # 验证Typography
        if 'typography' in theme:
            typography = theme['typography']
            
            if not isinstance(typography, dict):
                self.errors.append("Typography应该是一个字典")
            else:
                for typo_name, typo_style in typography.items():
                    self._validate_typography_style(typo_name, typo_style)
        elif self.strict:
            self.warnings.append("Theme中缺少 'typography' 字段")
    
    def _validate_typography_style(self, name: str, style: Dict):
        """验证Typography样式"""
        if 'font' not in style:
            self.errors.append(f"Typography '{name}' 缺少 'font' 字段")
        elif not isinstance(style['font'], str):
            self.errors.append(f"Typography '{name}' 的 'font' 应该是字符串")
        
        if 'size' not in style:
            self.errors.append(f"Typography '{name}' 缺少 'size' 字段")
        elif not isinstance(style['size'], (int, float)):
            self.errors.append(f"Typography '{name}' 的 'size' 应该是数字")
        
        if 'weight' in style and not isinstance(style['weight'], str):
            self.errors.append(f"Typography '{name}' 的 'weight' 应该是字符串")
        
        if 'lineHeight' in style and not isinstance(style['lineHeight'], (int, float)):
            self.errors.append(f"Typography '{name}' 的 'lineHeight' 应该是数字")
    
    def _validate_node(self, node: Dict, is_root: bool = False, parent_type: str = None):
        """验证Node"""
        # 验证必需字段
        if 'id' not in node:
            self.errors.append(f"Node缺少 'id' 字段")
        
        if 'type' not in node:
            self.errors.append(f"Node '{node.get('id', 'unknown')}' 缺少 'type' 字段")
            return
        
        node_type = node['type']
        if node_type not in self.VALID_NODE_TYPES:
            self.errors.append(f"无效的node type: {node_type}")
            return
        
        # 验证dimension
        self._validate_dimension(node, 'width')
        self._validate_dimension(node, 'height')
        
        # 根据类型验证
        if node_type == 'GROUP':
            self._validate_group(node)
        elif node_type == 'STACK':
            self._validate_stack(node)
        elif node_type == 'TEXT':
            self._validate_text(node)
        elif node_type == 'IMAGE':
            self._validate_image(node)
        elif node_type == 'CHART':
            self._validate_chart(node)
        elif node_type == 'SHAPE':
            self._validate_shape(node)
    
    def _validate_dimension(self, node: Dict, key: str):
        """验证dimension字段"""
        if key in node:
            value = node[key]
            # 可以是数字、"AUTO"、"FILL"、或百分比字符串
            if isinstance(value, str):
                if value not in ['AUTO', 'FILL'] and not value.endswith('%'):
                    self.errors.append(f"Node '{node.get('id')}' 的 '{key}' 值无效: {value}")
            elif not isinstance(value, (int, float)):
                self.errors.append(f"Node '{node.get('id')}' 的 '{key}' 应该是数字或 AUTO/FILL")
    
    def _validate_group(self, node: Dict):
        """验证GROUP节点"""
        if 'direction' not in node:
            self.errors.append(f"GROUP '{node.get('id')}' 缺少 'direction' 字段")
        elif node['direction'] not in self.VALID_DIRECTIONS:
            self.errors.append(f"GROUP '{node.get('id')}' 的 direction 无效: {node['direction']}")
        
        if 'alignment' in node:
            alignment = node['alignment']
            if not isinstance(alignment, dict):
                self.errors.append(f"GROUP '{node.get('id')}' 的 alignment 应该是字典")
            else:
                if 'main' in alignment and alignment['main'] not in self.VALID_ALIGNMENTS_MAIN:
                    self.errors.append(f"GROUP '{node.get('id')}' 的 main alignment 无效: {alignment['main']}")
                if 'cross' in alignment and alignment['cross'] not in self.VALID_ALIGNMENTS_CROSS:
                    self.errors.append(f"GROUP '{node.get('id')}' 的 cross alignment 无效: {alignment['cross']}")
        
        if 'children' not in node:
            self.errors.append(f"GROUP '{node.get('id')}' 缺少 'children' 字段")
        else:
            if not isinstance(node['children'], list):
                self.errors.append(f"GROUP '{node.get('id')}' 的 children 应该是数组")
            else:
                for child in node['children']:
                    self._validate_node(child, parent_type='GROUP')
    
    def _validate_stack(self, node: Dict):
        """验证STACK节点"""
        if 'alignment' in node:
            if node['alignment'] not in self.VALID_POSITION_ALIGNS:
                self.errors.append(f"STACK '{node.get('id')}' 的 alignment 无效: {node['alignment']}")
        
        if 'children' not in node:
            self.errors.append(f"STACK '{node.get('id')}' 缺少 'children' 字段")
        else:
            if not isinstance(node['children'], list):
                self.errors.append(f"STACK '{node.get('id')}' 的 children 应该是数组")
            else:
                child_ids = [c.get('id') for c in node['children'] if isinstance(c, dict)]
                
                # 验证constraints
                if 'overlapConstraints' in node:
                    self._validate_constraints(node['overlapConstraints'], 'overlap', child_ids, node.get('id'))
                if 'alignmentConstraints' in node:
                    self._validate_constraints(node['alignmentConstraints'], 'alignment', child_ids, node.get('id'))
                if 'positionalConstraints' in node:
                    self._validate_constraints(node['positionalConstraints'], 'positional', child_ids, node.get('id'))
                
                for child in node['children']:
                    self._validate_node(child, parent_type='STACK')
    
    def _validate_constraints(self, constraints: List[Dict], constraint_type: str, valid_ids: List[str], stack_id: str):
        """验证constraints"""
        for i, constraint in enumerate(constraints):
            if 'sourceId' not in constraint:
                self.errors.append(f"STACK '{stack_id}' 的 {constraint_type} constraint #{i} 缺少 'sourceId'")
            elif constraint['sourceId'] not in valid_ids:
                self.errors.append(f"STACK '{stack_id}' 的 {constraint_type} constraint #{i} 引用了无效的 sourceId: {constraint['sourceId']}")
            
            if 'targetId' not in constraint:
                self.errors.append(f"STACK '{stack_id}' 的 {constraint_type} constraint #{i} 缺少 'targetId'")
            elif constraint['targetId'] not in valid_ids:
                self.errors.append(f"STACK '{stack_id}' 的 {constraint_type} constraint #{i} 引用了无效的 targetId: {constraint['targetId']}")
            
            if constraint_type == 'overlap':
                if 'type' not in constraint:
                    self.errors.append(f"Overlap constraint #{i} 缺少 'type'")
                elif constraint['type'] not in self.VALID_OVERLAP_TYPES:
                    self.errors.append(f"Overlap constraint #{i} 的 type 无效: {constraint['type']}")
            
            elif constraint_type == 'alignment':
                if 'type' not in constraint:
                    self.errors.append(f"Alignment constraint #{i} 缺少 'type'")
                elif constraint['type'] not in self.VALID_ALIGNMENT_TYPES:
                    self.errors.append(f"Alignment constraint #{i} 的 type 无效: {constraint['type']}")
            
            elif constraint_type == 'positional':
                if 'position' not in constraint:
                    self.errors.append(f"Positional constraint #{i} 缺少 'position'")
                elif constraint['position'] not in self.VALID_POSITION_ALIGNS:
                    self.errors.append(f"Positional constraint #{i} 的 position 无效: {constraint['position']}")
    
    def _validate_text(self, node: Dict):
        """验证TEXT节点"""
        if 'content' not in node:
            self.errors.append(f"TEXT '{node.get('id')}' 缺少 'content' 字段")
        
        if 'role' not in node:
            self.errors.append(f"TEXT '{node.get('id')}' 缺少 'role' 字段")
        elif node['role'] not in self.VALID_TEXT_ROLES:
            self.errors.append(f"TEXT '{node.get('id')}' 的 role 无效: {node['role']}")
        
        if 'align' in node and node['align'] not in self.VALID_TEXT_ALIGNS:
            self.errors.append(f"TEXT '{node.get('id')}' 的 align 无效: {node['align']}")
    
    def _validate_image(self, node: Dict):
        """验证IMAGE节点"""
        if 'src' not in node:
            self.errors.append(f"IMAGE '{node.get('id')}' 缺少 'src' 字段")
        
        if 'fit' in node and node['fit'] not in self.VALID_IMAGE_FITS:
            self.errors.append(f"IMAGE '{node.get('id')}' 的 fit 无效: {node['fit']}")
    
    def _validate_chart(self, node: Dict):
        """验证CHART节点"""
        if 'width' not in node:
            self.errors.append(f"CHART '{node.get('id')}' 缺少 'width' 字段")
        if 'height' not in node:
            self.errors.append(f"CHART '{node.get('id')}' 缺少 'height' 字段")
        
        if 'chartType' in node and node['chartType'] not in self.VALID_CHART_TYPES:
            self.errors.append(f"CHART '{node.get('id')}' 的 chartType 无效: {node['chartType']}")
    
    def _validate_shape(self, node: Dict):
        """验证SHAPE节点"""
        if 'shapeType' not in node:
            self.errors.append(f"SHAPE '{node.get('id')}' 缺少 'shapeType' 字段")
        elif node['shapeType'] not in self.VALID_SHAPE_TYPES:
            self.errors.append(f"SHAPE '{node.get('id')}' 的 shapeType 无效: {node['shapeType']}")


def validate_template_file(file_path: str, strict: bool = False) -> bool:
    """
    验证template文件
    
    Args:
        file_path: template JSON文件路径
        strict: 是否启用严格模式
        
    Returns:
        是否验证通过
    """
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            template = json.load(f)
    except FileNotFoundError:
        print(f"❌ 文件不存在: {file_path}")
        return False
    except json.JSONDecodeError as e:
        print(f"❌ JSON解析错误: {e}")
        return False
    
    validator = TemplateValidator()
    is_valid, errors, warnings = validator.validate(template, strict=strict)
    
    print(f"\n{'='*60}")
    print(f"验证结果: {'✅ 通过' if is_valid else '❌ 失败'}")
    print(f"{'='*60}")
    
    if errors:
        print(f"\n❌ 错误 ({len(errors)}):")
        for i, error in enumerate(errors, 1):
            print(f"  {i}. {error}")
    
    if warnings:
        print(f"\n⚠️  警告 ({len(warnings)}):")
        for i, warning in enumerate(warnings, 1):
            print(f"  {i}. {warning}")
    
    if is_valid and not warnings:
        print("\n✨ Template结构完全正确!")
    
    return is_valid


if __name__ == '__main__':
    import sys
    
    if len(sys.argv) < 2:
        print("用法: python template_validator.py <template.json> [--strict]")
        sys.exit(1)
    
    file_path = sys.argv[1]
    strict = '--strict' in sys.argv
    
    success = validate_template_file(file_path, strict=strict)
    sys.exit(0 if success else 1)

