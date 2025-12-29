# Scene Tree vs Scene Graph 技术报告

**项目**: SceneGraphExtractor
**时间**: 2025-12-29
**目的**: 澄清当前实现的数据结构类型，并提出Scene Graph转换方案

---

## 一、项目现状分析

### 1.1 当前实现：Scene Tree

本项目虽然命名为`SceneGraphExtractor`，但实际实现的是**Scene Tree（场景树）**结构，而非**Scene Graph（场景图）**。

**核心文件**：
- `build_scene_tree.py` - 从boxes构建场景树
- `batch_build_scene_tree.py` - 批量构建场景树

**数据结构**：
```python
@dataclass
class TreeNode:
    node_type: str              # 'text', 'image', 'chart', 'row', 'column', 'layer'
    bbox: Dict[str, float]      # {x, y, width, height}
    children: List['TreeNode']  # 子节点列表
    content: Optional[str]      # 文本内容（仅text节点）
    alignment: Optional[str]    # 对齐方式
```

**关系表达**：
- 仅支持**父子包含关系**（parent-child containment）
- 树形层次结构，单一方向（父→子）

### 1.2 输出示例（test_images/1.json）

```json
{
  "type": "column",
  "alignment": "center",
  "bbox": {...},
  "children": [
    {
      "type": "legend",
      "alignment": "center",
      "bbox": {...}
    },
    {
      "type": "layer",
      "bbox": {...},
      "children": [
        {"type": "chart", "alignment": "background", "bbox": {...}},
        {"type": "chart", "alignment": "bottom", "bbox": {...}},
        {"type": "image", "alignment": "bottom", "bbox": {...}}
      ]
    },
    {"type": "text", "alignment": "left", "bbox": {...}},
    {"type": "text", "alignment": "left", "bbox": {...}}
  ]
}
```

**特点**：
- 只能表达"A包含B"
- 无法表达"A在B左侧"、"C与D重叠"等横向关系

---

## 二、概念辨析

### 2.1 Scene Tree（场景树）

**定义**：层次化的树形结构，表达元素的包含和嵌套关系。

**特点**：
- 数据结构：树（Tree）
- 节点关系：父子包含
- 关系方向：单向（父→子）
- 适用场景：UI布局、DOM结构、文档层次

**示例**：
```
root (column)
├── legend
├── layer
│   ├── chart1 (background)
│   ├── chart2 (bottom)
│   └── image (bottom)
├── text1
└── text2
```

### 2.2 Scene Graph（场景图）

**定义**：图结构，节点表示对象，边表示对象间的各种关系。

**特点**：
- 数据结构：有向图（Directed Graph）
- 节点关系：多种类型的边
- 关系方向：可双向、多对多
- 适用场景：视觉推理、关系抽取、图像理解

**关系类型**：
1. **空间位置关系**：left-of, right-of, above, below
2. **包含关系**：inside, contains, surrounds
3. **重叠关系**：overlaps, partially-overlaps, fully-overlaps
4. **对齐关系**：aligned-left, aligned-center, aligned-right, aligned-top, aligned-bottom
5. **距离关系**：near, far, adjacent

**数据结构**：
```python
@dataclass
class SceneGraph:
    nodes: List[Node]       # 节点列表
    edges: List[Edge]       # 边列表

@dataclass
class Node:
    id: str                 # 唯一标识
    type: str              # text/image/chart/legend
    bbox: Dict             # 边界框
    content: Optional[str] # 文本内容
    attributes: Dict       # 其他属性

@dataclass
class Edge:
    source: str            # 源节点ID
    target: str            # 目标节点ID
    relation: str          # 关系类型
    confidence: float      # 置信度（可选）
```

### 2.3 核心区别对比

| 维度 | Scene Tree | Scene Graph |
|------|-----------|-------------|
| **数据结构** | 树（Tree） | 图（Graph） |
| **节点关系** | 仅父子包含 | 多种关系类型 |
| **关系数量** | N-1条（N个节点） | 可达N²条 |
| **表达能力** | 层次结构 | 复杂空间关系 |
| **典型应用** | UI布局、文档结构 | 视觉推理、关系问答 |
| **查询复杂度** | O(log N) ~ O(N) | O(1) ~ O(N²) |

---

##三、从Scene Tree到Scene Graph的转换方案

### 3.1 核心观察

**关键发现**：Scene Tree已经包含了构建Scene Graph所需的**全部信息**！

1. **bbox坐标** → 可计算空间位置关系
2. **parent-child结构** → 直接转为"contains"边
3. **row/column/layer类型** → 蕴含特定关系模式
4. **alignment属性** → 可推导对齐关系

**结论**：只需编写转换函数，无需重新提取数据。

### 3.2 转换规则

#### 规则1：父子关系 → contains边

```python
# Tree结构
parent: TreeNode
  └── child: TreeNode

# Graph边
Edge(source=parent.id, target=child.id, relation="contains")
```

#### 规则2：row中的兄弟节点 → left-of/right-of边

```python
# Tree结构
row: TreeNode
  ├── child_a
  ├── child_b
  └── child_c

# Graph边（按x坐标排序后）
Edge(source=child_a.id, target=child_b.id, relation="left-of")
Edge(source=child_b.id, target=child_c.id, relation="left-of")
```

#### 规则3：column中的兄弟节点 → above/below边

```python
# Tree结构
column: TreeNode
  ├── child_a
  ├── child_b
  └── child_c

# Graph边（按y坐标排序后）
Edge(source=child_a.id, target=child_b.id, relation="above")
Edge(source=child_b.id, target=child_c.id, relation="above")
```

#### 规则4：layer中的兄弟节点 → overlaps/inside边

```python
# Tree结构
layer: TreeNode
  ├── background_chart (alignment="background")
  ├── small_chart (alignment="bottom")
  └── image (alignment="bottom")

# Graph边
Edge(source=background_chart.id, target=small_chart.id, relation="contains")
Edge(source=background_chart.id, target=image.id, relation="contains")
Edge(source=small_chart.id, target=image.id, relation="overlaps")  # 可选
```

#### 规则5：alignment属性 → aligned-*边

```python
# Tree中的alignment
column: TreeNode (alignment="center")
  ├── child_a (alignment="center")
  ├── child_b (alignment="center")
  └── child_c (alignment="left")

# Graph边
Edge(source=child_a.id, target=child_b.id, relation="aligned-center")
```

### 3.3 转换算法伪代码

```python
def tree_to_graph(root: TreeNode) -> SceneGraph:
    """将Scene Tree转换为Scene Graph"""
    nodes = []
    edges = []

    def traverse(node: TreeNode, parent_id: str = None):
        # 1. 创建节点
        node_id = generate_id(node)
        nodes.append(Node(
            id=node_id,
            type=node.node_type,
            bbox=node.bbox,
            content=node.content
        ))

        # 2. 添加父子边（contains关系）
        if parent_id:
            edges.append(Edge(
                source=parent_id,
                target=node_id,
                relation="contains"
            ))

        # 3. 处理children之间的关系
        if node.children:
            if node.node_type == "row":
                add_horizontal_relations(node.children, edges)
            elif node.node_type == "column":
                add_vertical_relations(node.children, edges)
            elif node.node_type == "layer":
                add_overlap_relations(node.children, edges)

            # 4. 添加对齐关系
            add_alignment_relations(node.children, edges)

            # 5. 递归处理children
            for child in node.children:
                traverse(child, node_id)

    traverse(root)
    return SceneGraph(nodes=nodes, edges=edges)

def add_horizontal_relations(children: List[TreeNode], edges: List[Edge]):
    """添加水平位置关系（left-of/right-of）"""
    sorted_children = sorted(children, key=lambda n: n.bbox['x'])
    for i in range(len(sorted_children) - 1):
        edges.append(Edge(
            source=get_id(sorted_children[i]),
            target=get_id(sorted_children[i+1]),
            relation="left-of"
        ))

def add_vertical_relations(children: List[TreeNode], edges: List[Edge]):
    """添加垂直位置关系（above/below）"""
    sorted_children = sorted(children, key=lambda n: n.bbox['y'])
    for i in range(len(sorted_children) - 1):
        edges.append(Edge(
            source=get_id(sorted_children[i]),
            target=get_id(sorted_children[i+1]),
            relation="above"
        ))

def add_overlap_relations(children: List[TreeNode], edges: List[Edge]):
    """添加重叠关系（overlaps/inside）"""
    # 找background元素
    background = [c for c in children if getattr(c, 'alignment', None) == 'background']
    others = [c for c in children if getattr(c, 'alignment', None) != 'background']

    # background包含其他元素
    if background:
        bg = background[0]
        for other in others:
            edges.append(Edge(
                source=get_id(bg),
                target=get_id(other),
                relation="contains"
            ))

    # 计算其他元素之间的重叠
    for i, c1 in enumerate(others):
        for c2 in others[i+1:]:
            if calculate_overlap(c1.bbox, c2.bbox) > 0:
                edges.append(Edge(
                    source=get_id(c1),
                    target=get_id(c2),
                    relation="overlaps"
                ))

def add_alignment_relations(children: List[TreeNode], edges: List[Edge]):
    """添加对齐关系"""
    # 按alignment分组
    alignment_groups = {}
    for child in children:
        align = getattr(child, 'alignment', None)
        if align:
            if align not in alignment_groups:
                alignment_groups[align] = []
            alignment_groups[align].append(child)

    # 为同一对齐组的元素添加aligned-*边
    for align, group in alignment_groups.items():
        if len(group) >= 2:
            for i in range(len(group) - 1):
                edges.append(Edge(
                    source=get_id(group[i]),
                    target=get_id(group[i+1]),
                    relation=f"aligned-{align}"
                ))
```

### 3.4 转换示例

**输入（Scene Tree）**：
```json
{
  "type": "column",
  "children": [
    {"id": "legend_1", "type": "legend"},
    {
      "type": "layer",
      "children": [
        {"id": "chart_1", "type": "chart", "alignment": "background"},
        {"id": "chart_2", "type": "chart", "alignment": "bottom"},
        {"id": "image_1", "type": "image", "alignment": "bottom"}
      ]
    },
    {"id": "text_1", "type": "text"},
    {"id": "text_2", "type": "text"}
  ]
}
```

**输出（Scene Graph）**：
```json
{
  "nodes": [
    {"id": "legend_1", "type": "legend", "bbox": {...}},
    {"id": "chart_1", "type": "chart", "bbox": {...}},
    {"id": "chart_2", "type": "chart", "bbox": {...}},
    {"id": "image_1", "type": "image", "bbox": {...}},
    {"id": "text_1", "type": "text", "bbox": {...}},
    {"id": "text_2", "type": "text", "bbox": {...}}
  ],
  "edges": [
    {"source": "legend_1", "target": "chart_1", "relation": "above"},
    {"source": "chart_1", "target": "text_1", "relation": "above"},
    {"source": "text_1", "target": "text_2", "relation": "above"},
    {"source": "chart_1", "target": "chart_2", "relation": "contains"},
    {"source": "chart_1", "target": "image_1", "relation": "contains"},
    {"source": "chart_2", "target": "image_1", "relation": "overlaps"},
    {"source": "chart_2", "target": "image_1", "relation": "left-of"}
  ]
}
```

---

## 四、实施方案

### 4.1 方案选择

#### 方案A：仅转换输出格式（推荐）
**描述**：保留Scene Tree构建逻辑，添加`tree_to_graph()`转换函数。

**优点**：
- 实施简单，风险低
- 保留原有Tree结构的优势（层次清晰、易于可视化）
- 可同时输出Tree和Graph两种格式
- 不影响现有代码

**缺点**：
- Graph是从Tree派生的，不是原生构建

**实施步骤**：
1. 创建`scene_graph.py`，定义`Node`、`Edge`、`SceneGraph`类
2. 实现`tree_to_graph(root: TreeNode) -> SceneGraph`函数
3. 在`build_scene_tree.py`中添加可选的graph输出
4. 更新viewer支持graph可视化（可选）

#### 方案B：原生构建Scene Graph
**描述**：重写构建逻辑，直接从boxes生成Scene Graph。

**优点**：
- Graph是原生构建的，关系更精确
- 可提取更复杂的关系（如distance、semantic relations）

**缺点**：
- 实施复杂，工作量大
- 需要重新设计算法
- 丢失Tree结构的层次化优势

**建议**：暂不采用，除非有明确的原生Graph需求。

### 4.2 推荐实施路径（方案A）

#### 阶段1：基础转换（1-2天）
1. 创建`scene_graph.py`模块
2. 实现基础关系转换：
   - contains（父子关系）
   - left-of / right-of（row）
   - above / below（column）
   - overlaps / inside（layer）
3. 编写单元测试

#### 阶段2：关系增强（2-3天）
1. 添加对齐关系（aligned-*）
2. 添加距离计算（near/far）
3. 优化重叠关系判断（partially-overlaps vs fully-overlaps）
4. 添加置信度计算（可选）

#### 阶段3：可视化与验证（1-2天）
1. 更新viewer支持graph显示
2. 在test_images/1.json上验证转换正确性
3. 编写转换报告

### 4.3 代码结构

```
SceneGraphExtractor/
├── build_scene_tree.py       # 现有Tree构建逻辑
├── scene_graph.py             # 新增：Graph数据结构与转换
├── batch_build_scene_graph.py # 新增：批量转换为Graph
├── viewer/
│   ├── src/
│   │   ├── components/
│   │   │   ├── SceneTreeViewer.jsx    # 现有Tree可视化
│   │   │   └── SceneGraphViewer.jsx   # 新增Graph可视化
└── scripts/
    └── convert_tree_to_graph.py  # 批量转换脚本
```

---

## 五、技术建议

### 5.1 保留Scene Tree的理由

**建议**：不要完全抛弃Scene Tree，而是**同时支持Tree和Graph两种输出**。

**理由**：
1. **Tree的优势**：
   - 层次清晰，易于理解和可视化
   - 构建算法成熟稳定（已验证）
   - 适合表达UI布局结构
   - 查询效率高（O(log N)）

2. **Graph的优势**：
   - 关系表达完整
   - 支持复杂查询（如"找到legend左侧的所有元素"）
   - 适合视觉推理任务
   - 便于机器学习模型输入

3. **实践案例**：
   - DOM树（Tree）+ CSS关系（Graph）
   - 文件系统（Tree）+ 软链接（Graph）
   - UI组件树（Tree）+ 事件流（Graph）

### 5.2 命名建议

**问题**：项目名`SceneGraphExtractor`与实际实现`Scene Tree`不符。

**方案**：
- **方案1**：改名为`SceneTreeExtractor`（不推荐，改动大）
- **方案2**：保持项目名不变，添加Graph转换功能使之名副其实（推荐）
- **方案3**：在文档中明确说明"支持Tree和Graph两种输出格式"

### 5.3 应用场景分析

| 任务类型 | 推荐格式 | 理由 |
|---------|---------|------|
| **UI布局生成** | Scene Tree | 层次结构直接对应flex/grid布局 |
| **视觉问答（VQA）** | Scene Graph | 需要查询空间关系（"what is left of X?"） |
| **布局分析** | Scene Tree | 专注于包含和嵌套关系 |
| **关系抽取** | Scene Graph | 提取多种关系类型 |
| **模板匹配** | Scene Tree | 树形模式匹配更高效 |
| **图神经网络（GNN）** | Scene Graph | GNN输入需要图结构 |

---

## 六、结论与建议

### 6.1 核心结论

1. **当前实现**：项目实际构建的是Scene Tree，而非Scene Graph。
2. **转换可行性**：Scene Tree包含构建Scene Graph的所有必要信息，转换成本低。
3. **最佳方案**：保留Tree构建逻辑，添加Graph转换功能，同时支持两种输出。

### 6.2 行动建议

**短期（1-2周）**：
1. 实现`tree_to_graph()`转换函数
2. 在test_images上验证转换正确性
3. 更新文档，明确Tree和Graph的区别

**中期（1-2月）**：
1. 批量转换已有数据
2. 开发Graph可视化工具
3. 对比Tree和Graph在不同任务上的效果

**长期（3-6月）**：
1. 探索原生Graph构建方法（如果需要）
2. 结合LLM提取语义关系（如"depicts", "represents"）
3. 应用于下游任务（VQA、布局生成等）

### 6.3 待讨论问题

1. **关系类型定义**：需要支持哪些关系类型？是否需要语义关系？
2. **置信度计算**：是否为每条边添加置信度？如何计算？
3. **Graph可视化**：使用force-directed layout还是保持Tree的层次布局？
4. **性能优化**：大规模数据（>100个节点）的Graph构建效率？

---

## 附录

### A. 参考文献

1. **Scene Graph相关**：
   - Visual Genome: Connecting Language and Vision Using Crowdsourced Dense Image Annotations (Krishna et al., 2017)
   - Scene Graph Generation: A Comprehensive Survey (Wang et al., 2022)

2. **空间关系**：
   - RCC-8 (Region Connection Calculus)
   - Allen's Interval Algebra

3. **布局分析**：
   - LayoutLMv3: Pre-training for Document AI with Unified Text and Image Masking

### B. 术语对照表

| 英文 | 中文 | 说明 |
|------|------|------|
| Scene Tree | 场景树 | 层次化树形结构 |
| Scene Graph | 场景图 | 图结构，节点+边 |
| Node | 节点 | 表示对象/元素 |
| Edge | 边 | 表示关系 |
| Relation | 关系 | 边的类型 |
| Containment | 包含关系 | A包含B |
| Spatial Relation | 空间关系 | left-of, above等 |
| Alignment | 对齐 | 元素间的对齐方式 |
| Overlap | 重叠 | 元素间的重叠 |

### C. 联系方式

如有问题或建议，请联系项目维护者。

---

**报告完成时间**：2025-12-29
**版本**：v1.0
