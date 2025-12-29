"""
Template Extraction System
从信息图表中提取template结构的multi-step pipeline

遵循template.ebnf规范，专注于提取最少的核心元素：
- TEXT: 连续文本区域作为整体
- CHART: 完整图表作为单个元素
- IMAGE: 与图表无关的主题图像
- GroupNode: 组织元素的FLOW/NON_FLOW布局
"""

import json
import base64
import requests
from typing import Dict, List, Optional, Tuple
from pathlib import Path

try:
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL
except ImportError:
    print("⚠️  警告: config.py 未找到，请从 config.example.py 复制并配置")
    LLM_API_KEY = None
    LLM_BASE_URL = 'https://aihubmix.com/gemini'
    LLM_MODEL = 'gemini-3-flash-preview'


class TemplateExtractor:
    """
    使用MLLM (gemini-3.0-pro) 从信息图表中抽取template结构
    
    抽取流程:
    1. Theme Extraction (Colors + Style)
    2. Element Tree Extraction (识别TEXT/CHART/IMAGE及其GroupNode组织)
    3. Constraint Extraction (NON_FLOW布局中的元素间约束)
    4. Template Assembly (组装完整template)
    
    核心原则:
    - 最小化元素数量
    - 连续文本作为整体TEXT
    - 完整图表作为单个CHART
    - 专注FLOW/NON_FLOW布局关系
    """
    
    def __init__(self, api_key=None, base_url=None, model=None):
        """
        初始化Template Extractor
        
        Args:
            api_key: API密钥 (default uses config.py)
            base_url: API基础URL (Google Gemini endpoint)
            model: 模型名称
        """
        self.api_key = api_key or LLM_API_KEY
        self.base_url = base_url or LLM_BASE_URL or 'https://aihubmix.com/gemini'
        self.model = model or LLM_MODEL or 'gemini-3-flash-preview'
        
    def extract_template(self, image_path: str, verbose: bool = True) -> Optional[Dict]:
        """
        完整的template抽取pipeline
        
        Args:
            image_path: 信息图表图片路径
            verbose: 是否打印详细信息
            
        Returns:
            抽取的template字典
        """
        if verbose:
            print(f"🚀 开始抽取template: {image_path}\n")
        
        # 编码图片
        image_base64 = self._encode_image(image_path)
        if not image_base64:
            print("❌ 图片编码失败")
            return None
        
        # Step 1: 抽取Theme (Colors + Typography)
        if verbose:
            print("📊 Step 1: 抽取Theme...")
        theme = self._extract_theme(image_base64, verbose=verbose)
        if not theme:
            print("❌ Theme抽取失败")
            return None
        
        # Step 2: 抽取Element Tree (包含约束)
        if verbose:
            print("\n🌲 Step 2: 抽取Element Tree (包含约束)...")
        element_tree = self._extract_element_tree(image_base64, theme, verbose=verbose)
        if not element_tree:
            print("❌ Element Tree抽取失败")
            return None
        
        # Step 3: 组装Template
        if verbose:
            print("\n✨ Step 3: 组装Template...")
        template = self._assemble_template(theme, element_tree)
        
        if verbose:
            print("\n✅ Template抽取完成!")
            print("\n📋 Template摘要:")
            print(f"  - Theme colors: {len(template.get('theme', {}).get('colors', {}))}")
            print(f"  - Theme style: {template.get('theme', {}).get('style', 'N/A')}")
            root = template.get('root', {})
            type_counts = self._count_element_types(root)
            print(f"  - TEXT元素: {type_counts.get('TEXT', 0)}")
            print(f"  - CHART元素: {type_counts.get('CHART', 0)}")
            print(f"  - IMAGE元素: {type_counts.get('IMAGE', 0)}")
            print(f"  - GROUP节点: {type_counts.get('GROUP', 0)}")
        
        return template
    
    def _extract_theme(self, image_base64: str, verbose: bool = False) -> Optional[Dict]:
        """
        Step 1: 抽取Theme (Colors + Style)
        
        Focus: 提取核心配色方案，element-level而非pixel-level
        """
        prompt = """Analyze this infographic and extract the **theme** (colors and style keywords).

Focus on **element-level design** and extract MINIMAL description.

Return JSON in this EXACT format (following template.ebnf):
{
  "colors": {
    "primary": "#hex",
    "secondary": "#hex",
    "accent": "#hex",
    "background": "#hex",
    "text": "#hex"
  },
  "style": "modern|minimal|corporate|playful|technical|..."
}

**STRICT RULES:**
- Extract ONLY the dominant colors used for major elements
- Use hex codes when clear, otherwise best approximation
- Style should be 1-3 keywords describing overall aesthetic
- Keep it minimal - focus on what matters for layout
"""
        
        result = self._query_mllm(prompt, image_base64)
        
        if result and verbose:
            colors = result.get('colors', {})
            style = result.get('style', 'N/A')
            print(f"  ✓ Colors: {len(colors)} defined")
            print(f"  ✓ Style: {style}")
        
        return result
    
    def _extract_element_tree(self, image_base64: str, theme: Dict, verbose: bool = False) -> Optional[Dict]:
        """
        Step 2: 抽取Element Tree
        
        Focus: 识别最少元素 - 只关注TEXT/CHART/IMAGE三类，以及它们的GroupNode组织
        """
        prompt = f"""Analyze this infographic and extract the **minimal element tree structure**.

Theme context (for reference):
{json.dumps(theme, indent=2)}

**CRITICAL: Extract as FEW elements as possible. Focus ONLY on these 3 types:**

1. **TEXT** - Continuous text regions as ONE text element
   - Merge adjacent/related text blocks into single TEXT element
   - Include role: TITLE, DESCRIPTION, or CAPTION
   - Include representative content (summary, not full text)
   - Required: id, type, content, role
   - Optional: color, maxLines

2. **CHART** - Entire chart as ONE chart element  
   - Treat the whole chart (including axes, legend, data) as single CHART element
   - Do NOT extract internal chart components separately
   - Required: id, type, width, height

3. **IMAGE** - Thematic images
   - Extract standalone decorative/thematic images (logos, illustrations, icons)
   - Include company logos, brand marks, decorative graphics
   - Include large illustrative images (e.g., product images, concept illustrations)
   - Ignore chart-internal tiny graphics/markers only
   - Required: id, type, src (use descriptive name like "company_logo.png", "train_illustration.png")
   - Optional: width, height, fit, radius

**Organize elements using GroupNode:**

**FLOW layout** (bounding boxes DO NOT overlap):
- Elements arranged in strict order with fixed spacing
- Similar to Figma's auto layout
- Examples:
  * Title stacked vertically above chart (COLUMN direction)
  * Multiple title lines arranged vertically (COLUMN direction)
  * Horizontal row of charts (ROW direction)
  * Grid of elements (GRID direction)
- direction: ROW (horizontal), COLUMN (vertical), GRID, CIRCULAR, IRREGULAR
- Must have "direction" property

**NON_FLOW layout** (bounding boxes CAN overlap):
- Elements can overlap or be positioned in z-layers
- Examples:
  * Title text placed inside empty space of a chart
  * Image overlaid on top of background
  * Watermark floating over content
- Requires overlapConstraints and/or positionalConstraints

**REQUIRED ATTRIBUTES:**
- ALL elements MUST have: id, type, x, y, width, height
- TEXT elements MUST also have: alignment (START|CENTER|END)
- GROUP elements MUST have: layout, alignment (for FLOW) OR positionalConstraints (for NON_FLOW)
- For FLOW GROUP: must include "direction"
- Optional: spacing, padding, color

Return JSON in this EXACT format (following template.ebnf):
{{
  "root": {{
    "id": "root",
    "type": "GROUP",
    "layout": "FLOW",
    "alignment": "CENTER",
    "x": 0,
    "y": 0,
    "width": number,
    "height": number,
    "direction": "COLUMN",
    "spacing": number (optional),
    "padding": number (optional),
    "children": [
      {{
        "id": "text_1",
        "type": "TEXT",
        "content": "Summary of text content",
        "role": "TITLE",
        "alignment": "CENTER",
        "x": number,
        "y": number,
        "width": number,
        "height": number,
        "color": "#hex (optional)",
        "maxLines": number (optional)
      }},
      {{
        "id": "chart_1", 
        "type": "CHART",
        "x": number,
        "y": number,
        "width": number,
        "height": number
      }},
      {{
        "id": "image_1",
        "type": "IMAGE",
        "src": "descriptive_name.png",
        "x": number,
        "y": number,
        "width": number,
        "height": number
      }},
      {{
        "id": "group_1",
        "type": "GROUP",
        "layout": "NON_FLOW",
        "positionalConstraints": "CENTER|TOP-BOTTOM|LEFT-RIGHT|OTHER",
        "x": number,
        "y": number,
        "width": number,
        "height": number,
        "padding": number (optional),
        "children": [...],
        "overlapConstraints": [
          {{
            "sourceId": "child_id",
            "targetId": "child_id",
            "type": "NON_OVERLAP|PARTIALLY_OVERLAP|FULLY_OVERLAP"
          }}
        ]
      }}
    ]
  }}
}}

**STRICT RULES:**
- **ALL elements MUST have x, y, width, height**
- **ALL TEXT elements MUST have alignment: START, CENTER, or END**
- Minimize element count - merge text regions, treat charts as single units
- **Merge continuous multi-line text into ONE TEXT element**
- Use descriptive IDs (text_title, chart_bar, image_logo, group_header, etc.)
- NO other element types (no SHAPE, ICON, SPACER, annotation, footer, etc.)
- NO empty GROUP nodes
- NO GROUP with only 1 child (flatten it)
- **Skip small/minor elements**: Ignore elements that occupy <8% of total height (except TEXT and IMAGE)
- **Skip footer/annotation/watermark text elements**
- **DO extract IMAGE elements**: logos, brand marks, illustrations, product images, etc.
- **Correctly distinguish FLOW vs NON_FLOW**:
  - FLOW: element bounding boxes do NOT overlap, regular arrangement
  - NON_FLOW: element bounding boxes overlap, need z-order/positional constraints
- **For NON_FLOW groups**: specify positionalConstraints as one of:
  - CENTER: elements centered relative to each other
  - TOP-BOTTOM: elements arranged vertically (top to bottom)
  - LEFT-RIGHT: elements arranged horizontally (left to right)
  - OTHER: complex or irregular positioning
- Provide actual numeric dimensions where possible
- For IMAGE: always provide src attribute with descriptive filename
"""
        
        result = self._query_mllm(prompt, image_base64)
        
        if result and verbose:
            root = result.get('root', {})
            children_count = len(root.get('children', []))
            print(f"  ✓ Root type: {root.get('type', 'N/A')}, Layout: {root.get('layout', 'N/A')}")
            print(f"  ✓ Direct children: {children_count}")
            print(f"  ✓ Total elements: {self._count_elements(root)}")
            
            # 统计元素类型
            type_counts = self._count_element_types(root)
            print(f"  ✓ Element types: TEXT={type_counts.get('TEXT', 0)}, CHART={type_counts.get('CHART', 0)}, IMAGE={type_counts.get('IMAGE', 0)}, GROUP={type_counts.get('GROUP', 0)}")
        
        return result
    
    def _extract_constraints(self, image_base64: str, element_tree: Dict, verbose: bool = False) -> Optional[Dict]:
        """
        Step 3: 抽取NON_FLOW GroupNode中的Constraints
        
        Focus: 只提取NON_FLOW布局中元素间的必要约束（overlap和positional）
        NON_FLOW的定义：元素的bounding box存在重合区域
        """
        # 收集NON_FLOW节点及其子元素
        non_flow_groups = self._collect_non_flow_groups(element_tree.get('root', {}))
        
        if not non_flow_groups:
            if verbose:
                print("  ✓ 无NON_FLOW布局，跳过约束提取")
            return {'overlapConstraints': [], 'positionalConstraints': []}
        
        prompt = f"""Analyze the **constraints** between elements in NON_FLOW layout groups.

**IMPORTANT**: NON_FLOW layout means elements' bounding boxes OVERLAP or have Z-layer relationships.

Element tree context:
{json.dumps(element_tree, indent=2)}

NON_FLOW groups to analyze:
{json.dumps(non_flow_groups, indent=2)}

Extract **essential constraints** ONLY for elements within NON_FLOW groups.

Return JSON in this EXACT format (following template.ebnf):
{{
  "overlapConstraints": [
    {{
      "sourceId": "element_id",
      "targetId": "element_id",
      "type": "FULLY_OVERLAP|NON_OVERLAP|PARTIALLY_OVERLAP",
      "minDistance": number (optional, for NON_OVERLAP),
      "overlapPercentage": number (optional, for PARTIALLY_OVERLAP, 0-100)
    }}
  ],
  "positionalConstraints": [
    {{
      "sourceId": "element_id",
      "targetId": "element_id",
      "position": "TOP_LEFT|TOP_CENTER|TOP_RIGHT|CENTER_LEFT|CENTER|CENTER_RIGHT|BOTTOM_LEFT|BOTTOM_CENTER|BOTTOM_RIGHT"
    }}
  ]
}}

**STRICT RULES:**
- ONLY extract constraints for elements within the SAME NON_FLOW group
- NON_FLOW = bounding box overlap exists (元素重叠、层叠)
- FLOW = NO bounding box overlap (规律排列的元素不需要constraints)
- Focus on z-order, overlap relationships, relative positioning
- Avoid redundant constraints
- Empty arrays are OK if no meaningful constraints exist
"""
        
        result = self._query_mllm(prompt, image_base64)
        
        if result and verbose:
            overlap = len(result.get('overlapConstraints', []))
            positional = len(result.get('positionalConstraints', []))
            print(f"  ✓ Overlap: {overlap}, Positional: {positional}")
        
        return result
    
    def _verify_and_correct_layout(self, image_base64: str, element_tree: Dict, constraints: Dict, verbose: bool = False) -> Dict:
        """
        Step 3.5: 验证和修正布局类型和约束
        
        检查FLOW/NON_FLOW分类是否正确，以及约束是否合理
        """
        # 收集所有GROUP节点
        groups = self._collect_all_groups(element_tree.get('root', {}))
        
        if not groups:
            if verbose:
                print("  ✓ 无需验证（无GROUP节点）")
            return element_tree
        
        prompt = f"""Review and correct the layout classification and constraints in this template structure.

Current element tree:
{json.dumps(element_tree, indent=2)}

Current constraints:
{json.dumps(constraints, indent=2)}

**Your task**: Verify each GROUP node's layout type (FLOW vs NON_FLOW) and check constraints.

**FLOW layout criteria**:
- Children's bounding boxes do NOT overlap
- Elements arranged in regular order (row/column/grid)
- Examples: title above chart, side-by-side charts, vertical text stack

**NON_FLOW layout criteria**:
- Children's bounding boxes DO overlap or layer on top of each other
- Examples: text overlaid on chart, image on background, watermark over content

Return JSON with corrections:
{{
  "corrections": [
    {{
      "node_id": "group_id",
      "current_layout": "FLOW|NON_FLOW",
      "corrected_layout": "FLOW|NON_FLOW",
      "reason": "explanation",
      "add_constraints": [
        {{
          "sourceId": "...",
          "targetId": "...",
          "type": "...",
          ...
        }}
      ],
      "remove_constraints": ["constraint_description"]
    }}
  ]
}}

**Guidelines**:
- Only include corrections if there's an actual error
- Provide clear reasoning for each correction
- If everything is correct, return {{"corrections": []}}
- Be conservative - only correct obvious mistakes
"""
        
        result = self._query_mllm(prompt, image_base64)
        
        if result and result.get('corrections'):
            corrections = result['corrections']
            if verbose:
                print(f"  ✓ 发现 {len(corrections)} 处需要修正")
            
            # 应用修正
            for correction in corrections:
                node_id = correction.get('node_id')
                corrected_layout = correction.get('corrected_layout')
                reason = correction.get('reason', '')
                
                if verbose:
                    print(f"    - 修正 {node_id}: {correction.get('current_layout')} → {corrected_layout}")
                    print(f"      原因: {reason}")
                
                # 更新布局类型
                self._update_node_layout(element_tree['root'], node_id, corrected_layout)
                
                # 添加新约束
                if correction.get('add_constraints'):
                    for constraint in correction['add_constraints']:
                        constraint_type = constraint.get('type', '')
                        if 'OVERLAP' in constraint_type:
                            if 'overlapConstraints' not in constraints:
                                constraints['overlapConstraints'] = []
                            constraints['overlapConstraints'].append(constraint)
                        else:
                            if 'positionalConstraints' not in constraints:
                                constraints['positionalConstraints'] = []
                            constraints['positionalConstraints'].append(constraint)
        else:
            if verbose:
                print("  ✓ 布局分类正确，无需修正")
        
        return element_tree
    
    def _collect_all_groups(self, node: Dict) -> List[Dict]:
        """递归收集所有GROUP节点"""
        groups = []
        
        if node.get('type') == 'GROUP':
            groups.append({
                'id': node.get('id'),
                'layout': node.get('layout'),
                'children_ids': [child.get('id') for child in node.get('children', []) if child.get('id')]
            })
        
        for child in node.get('children', []):
            if isinstance(child, dict):
                groups.extend(self._collect_all_groups(child))
        
        return groups
    
    def _update_node_layout(self, node: Dict, node_id: str, new_layout: str) -> bool:
        """递归更新节点的layout类型"""
        if node.get('id') == node_id:
            node['layout'] = new_layout
            
            # 如果改为FLOW，确保有direction
            if new_layout == 'FLOW' and 'direction' not in node:
                node['direction'] = 'COLUMN'  # 默认
            
            # 如果改为NON_FLOW，移除direction
            if new_layout == 'NON_FLOW' and 'direction' in node:
                del node['direction']
            
            return True
        
        for child in node.get('children', []):
            if isinstance(child, dict):
                if self._update_node_layout(child, node_id, new_layout):
                    return True
        
        return False
    
    def _assemble_template(self, theme: Dict, element_tree: Dict) -> Dict:
        """
        Step 3: 组装完整Template
        
        元素树已经包含了所有必要信息（包括约束）
        """
        template = {
            'theme': theme,
            'root': element_tree.get('root', {})
        }
        
        return template
    
    def _inject_constraints_to_non_flow_groups(self, node: Dict, constraints: Dict):
        """
        递归地将constraints注入到NON_FLOW GroupNode中
        """
        if node.get('type') == 'GROUP' and node.get('layout') == 'NON_FLOW':
            # 找到属于这个NON_FLOW group的constraints
            children_ids = {child.get('id') for child in node.get('children', [])}
            
            # 筛选relevant constraints
            overlap = [c for c in constraints.get('overlapConstraints', [])
                      if c.get('sourceId') in children_ids and c.get('targetId') in children_ids]
            positional = [c for c in constraints.get('positionalConstraints', [])
                         if c.get('sourceId') in children_ids and c.get('targetId') in children_ids]
            
            if overlap:
                node['overlapConstraints'] = overlap
            if positional:
                node['positionalConstraints'] = positional
        
        # 递归处理children
        for child in node.get('children', []):
            if isinstance(child, dict):
                self._inject_constraints_to_non_flow_groups(child, constraints)
    
    def _count_elements(self, node: Dict) -> int:
        """递归计数元素"""
        count = 1
        for child in node.get('children', []):
            if isinstance(child, dict):
                count += self._count_elements(child)
        return count
    
    def _count_element_types(self, node: Dict) -> Dict[str, int]:
        """递归统计各类元素数量"""
        counts = {}
        node_type = node.get('type')
        if node_type:
            counts[node_type] = counts.get(node_type, 0) + 1
        
        for child in node.get('children', []):
            if isinstance(child, dict):
                child_counts = self._count_element_types(child)
                for type_name, count in child_counts.items():
                    counts[type_name] = counts.get(type_name, 0) + count
        
        return counts
    
    def _collect_non_flow_groups(self, node: Dict) -> List[Dict]:
        """递归收集所有NON_FLOW GroupNode及其子元素"""
        groups = []
        
        if node.get('type') == 'GROUP' and node.get('layout') == 'NON_FLOW':
            groups.append({
                'id': node.get('id'),
                'children_ids': [child.get('id') for child in node.get('children', []) if child.get('id')]
            })
        
        for child in node.get('children', []):
            if isinstance(child, dict):
                groups.extend(self._collect_non_flow_groups(child))
        
        return groups
    
    def _collect_element_ids(self, node: Dict) -> List[str]:
        """递归收集所有元素ID"""
        ids = []
        if 'id' in node:
            ids.append(node['id'])
        for child in node.get('children', []):
            if isinstance(child, dict):
                ids.extend(self._collect_element_ids(child))
        return ids
    
    def _encode_image(self, image_path: str) -> Optional[str]:
        """编码图片为base64"""
        try:
            path = Path(image_path)
            if not path.exists():
                print(f"❌ 图片不存在: {image_path}")
                return None
            
            with open(path, 'rb') as f:
                image_data = f.read()
            
            return base64.b64encode(image_data).decode('utf-8')
        except Exception as e:
            print(f"❌ 图片编码错误: {e}")
            return None
    
    def _query_mllm(self, prompt: str, image_base64: str) -> Optional[Dict]:
        """
        查询MLLM API (使用OpenAI格式)

        Args:
            prompt: 文本提示
            image_base64: base64编码的图片

        Returns:
            解析后的JSON响应
        """
        try:
            headers = {
                'Authorization': f'Bearer {self.api_key}',
                'Content-Type': 'application/json'
            }

            data = {
                'model': self.model,
                'messages': [
                    {
                        'role': 'system',
                        'content': 'You are an expert in design analysis and template extraction. Always return valid JSON only, without markdown formatting or extra text.'
                    },
                    {
                        'role': 'user',
                        'content': [
                            {
                                'type': 'text',
                                'text': prompt
                            },
                            {
                                'type': 'image_url',
                                'image_url': {
                                    'url': f'data:image/jpeg;base64,{image_base64}'
                                }
                            }
                        ]
                    }
                ],
                'temperature': 0.2
            }

            response = requests.post(
                f'{self.base_url}/chat/completions',
                headers=headers,
                json=data,
                timeout=600
            )
            response.raise_for_status()

            result = response.json()
            content = result['choices'][0]['message']['content'].strip()

            # 清理可能的markdown代码块
            if content.startswith('```'):
                lines = content.split('\n')
                content = '\n'.join(lines[1:-1] if lines[-1].strip() == '```' else lines[1:])
                content = content.replace('```json', '').replace('```', '').strip()

            # 解析JSON
            return json.loads(content)

        except json.JSONDecodeError as e:
            print(f"❌ MLLM响应不是有效的JSON: {e}")
            print(f"   Response: {content[:300] if 'content' in locals() else 'N/A'}")
            return None
        except requests.exceptions.RequestException as e:
            print(f"❌ MLLM查询错误: {e}")
            if hasattr(e, 'response') and e.response is not None:
                print(f"   Response: {e.response.text[:300]}")
            return None
        except Exception as e:
            print(f"❌ MLLM查询错误: {e}")
            return None
    
    def save_template(self, template: Dict, output_path: str):
        """保存template到JSON文件"""
        try:
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(template, f, indent=2, ensure_ascii=False)
            print(f"✅ Template已保存到: {output_path}")
        except Exception as e:
            print(f"❌ 保存template失败: {e}")


def main():
    """测试示例"""
    import sys
    
    if len(sys.argv) < 2:
        print("用法: python template_extractor.py <image_path> [output_path]")
        sys.exit(1)
    
    image_path = sys.argv[1]
    output_path = sys.argv[2] if len(sys.argv) > 2 else "extracted_template.json"
    
    # 创建extractor
    extractor = TemplateExtractor()
    
    # 抽取template
    template = extractor.extract_template(image_path, verbose=True)
    
    if template:
        # 保存结果
        extractor.save_template(template, output_path)
        
        # 打印摘要
        print("\n📋 Template摘要:")
        root = template.get('root', {})
        type_counts = extractor._count_element_types(root)
        print(f"  - Theme colors: {len(template.get('theme', {}).get('colors', {}))}")
        print(f"  - Theme style: {template.get('theme', {}).get('style', 'N/A')}")
        print(f"  - TEXT元素: {type_counts.get('TEXT', 0)}")
        print(f"  - CHART元素: {type_counts.get('CHART', 0)}")
        print(f"  - IMAGE元素: {type_counts.get('IMAGE', 0)}")
        print(f"  - GROUP节点: {type_counts.get('GROUP', 0)}")
        print(f"  - 总元素数: {extractor._count_elements(root)}")
    else:
        print("\n❌ Template抽取失败")
        sys.exit(1)


if __name__ == '__main__':
    main()

