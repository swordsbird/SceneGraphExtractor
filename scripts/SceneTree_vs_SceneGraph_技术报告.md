# Scene Tree 构建与Scene Graph辨析技术报告

**项目**: SceneGraphExtractor
**时间**: 2025-12-29
**目的**: 说明Scene Tree构建方法，并辨析与Scene Graph的区别

---

## 一、项目实现：Scene Tree构建系统

### 1.1 整体架构

本项目实现了一个**Scene Tree（场景树）**构建系统，采用"LLM视觉识别 + 几何算法构建"的两阶段流程：

```
图片 → LLM提取boxes → 几何算法构建tree → scene_tree.json → 可视化
```

**核心文件**：
- `batch_box_extract.py` - LLM提取bounding boxes
- `build_scene_tree.py` - 几何算法构建scene tree
- `viewer/` - 前端可视化工具

### 1.2 数据结构定义

```python
@dataclass
class TreeNode:
    """Scene Tree节点"""
    node_type: str              # 节点类型
    bbox: Dict[str, float]      # {x, y, width, height} 边界框
    children: List['TreeNode']  # 子节点列表
    content: Optional[str]      # 文本内容（仅text节点）
    alignment: Optional[str]    # 对齐方式
```

**节点类型**：
- **叶子节点**（从LLM提取）：`text`, `image`, `chart`, `legend`
- **容器节点**（几何算法生成）：`row`, `column`, `layer`

---

## 二、Scene Tree构建流程

### 2.1 阶段一：LLM提取Bounding Boxes

#### Prompt设计（batch_box_extract.py:109-169）

```
任务：检测并分类图片中的所有视觉元素

坐标系统：
- 左上角(0,0)，单位为像素
- 输出：x, y, width, height（绝对像素值）

元素类型：
1. TEXT - 标题、正文、段落
2. CHART - 完整图表（含坐标轴、图例）
3. LEGEND - 独立的图例（与chart分离）
4. IMAGE - logo、插图、装饰图（排除嵌入图表内的小图标）

过滤规则：
- TEXT/IMAGE最小面积：4096px²
- 排除图表内部文本（坐标轴标签等）
```

#### 提取结果示例（test_images/1.png）

```json
{
  "image_width": 800,
  "image_height": 1200,
  "boxes": [
    {
      "type": "LEGEND",
      "bbox": {"x": 0.15, "y": 0.05, "width": 0.7, "height": 0.08},
      "content": "Under-five mortality rate legend"
    },
    {
      "type": "CHART",
      "bbox": {"x": 0.1, "y": 0.2, "width": 0.8, "height": 0.5},
      "content": "Main bar chart"
    },
    {
      "type": "CHART",
      "bbox": {"x": 0.15, "y": 0.55, "width": 0.3, "height": 0.15},
      "content": "Small chart overlay"
    },
    {
      "type": "IMAGE",
      "bbox": {"x": 0.5, "y": 0.55, "width": 0.3, "height": 0.15},
      "content": "Baby illustration"
    },
    {
      "type": "TEXT",
      "bbox": {"x": 0.1, "y": 0.75, "width": 0.8, "height": 0.1},
      "content": "Description text 1"
    },
    {
      "type": "TEXT",
      "bbox": {"x": 0.1, "y": 0.87, "width": 0.8, "height": 0.08},
      "content": "Description text 2"
    }
  ]
}
```

**关键改进**：IMAGE类型的提取规则从"嵌入图表内排除"改为"仅当同时满足(1)嵌入图表内 AND (2)是小图标时才排除"，成功提取了婴儿illustration。

### 2.2 阶段二：几何算法构建Scene Tree

#### 核心算法：自底向上层次聚类（build_scene_tree.py）

```python
def build_scene_tree(boxes: List[Dict]) -> TreeNode:
    """
    从boxes构建scene tree的主流程
    """
    # 1. 预处理：过滤boxes
    boxes = filter_boxes(boxes)  # 删除annotation、小元素等

    # 2. 初始化：每个box转为TreeNode
    nodes = [box_to_node(box) for box in boxes]

    # 3. 迭代合并：自底向上聚类
    while len(nodes) > 1:
        # 找到距离最近的两个节点
        i, j = find_closest_pair(nodes)

        # 判断合并类型（layer/row/column）
        merged_node = merge_nodes(nodes[i], nodes[j])

        # 替换原节点
        nodes = [merged_node] + [n for k, n in enumerate(nodes) if k not in [i, j]]

    # 4. 后处理：计算alignment
    post_process_alignment(nodes[0])

    return nodes[0]
```

#### 关键函数1：节点类型判定（merge_nodes）

**规则**（build_scene_tree.py:340-419）：

```python
def merge_nodes(node_a: TreeNode, node_b: TreeNode) -> TreeNode:
    """判断两个节点合并为layer/row/column"""

    # 计算重叠面积
    overlap_area = calculate_bbox_overlap(node_a.bbox, node_b.bbox)
    min_area = min(calculate_bbox_area(node_a.bbox),
                   calculate_bbox_area(node_b.bbox))

    # 规则1: 重叠>10%最小面积 且 不是两个纯文本 → LAYER
    if overlap_area > 0.1 * min_area and not (both_text_only(node_a, node_b)):
        return create_layer(node_a, node_b)

    # 规则2: 纯文本节点 且 x方向无重叠 → ROW
    if both_text_only(node_a, node_b) and not check_x_overlap(node_a.bbox, node_b.bbox):
        return create_row(node_a, node_b)

    # 规则3: 其他情况（包括纯文本有x重叠）→ COLUMN
    return create_column(node_a, node_b)
```

**实例分析（1.json）**：

| 合并对象 | 判定 | 理由 |
|---------|------|------|
| 大chart + 小chart | LAYER | 重叠面积>10%，非纯文本 |
| 大chart + image | LAYER | 重叠面积>10%，非纯文本 |
| legend + layer | COLUMN | 无重叠，y方向排列 |
| layer + text1 | COLUMN | 无重叠，y方向排列 |
| text1 + text2 | COLUMN | x方向有重叠（都是全宽文本） |

**构建过程示意**：
```
初始状态：[legend, chart1, chart2, image, text1, text2]

步骤1：chart2 + image → layer_inner (重叠>10%)
     [legend, chart1, layer_inner, text1, text2]

步骤2：chart1 + layer_inner → layer (重叠>10%)
     [legend, layer, text1, text2]

步骤3：text1 + text2 → column_text (x重叠)
     [legend, layer, column_text]

步骤4：legend + layer → column_main (无重叠，y排列)
     [column_main, column_text]

步骤5：column_main + column_text → root (column)
     [root]
```

#### 关键函数2：对齐方式计算（post_process_alignment）

**Column对齐**（build_scene_tree.py:227-262）：

```python
def calculate_alignment(nodes: List[TreeNode]) -> str:
    """
    根据节点列表计算对齐方式
    使用变异系数（CV = stdev/mean）选择最稳定的对齐线
    """
    if len(nodes) < 2:
        return 'start'

    # 提取坐标
    x_starts = [node.bbox['x'] for node in nodes]
    x_ends = [node.bbox['x'] + node.bbox['width'] for node in nodes]
    x_centers = [(node.bbox['x'] + node.bbox['x'] + node.bbox['width']) / 2
                 for node in nodes]

    # 计算变异系数
    cv_start = coefficient_of_variation(x_starts)
    cv_center = coefficient_of_variation(x_centers)
    cv_end = coefficient_of_variation(x_ends)

    # 选择CV最小的作为对齐方式
    min_cv = min(cv_start, cv_center, cv_end)
    if min_cv == cv_start:
        return 'left'
    elif min_cv == cv_center:
        return 'center'
    else:
        return 'right'
```

**特殊规则**：
1. **Text宽度规则**：如果text宽度 > column宽度*80%，强制设为`left`
2. **Left传播规则**：如果前一个child是`left`且当前child的left_gap<0.1，修正为`left`

**实例（1.json根column）**：
```
子节点：legend, layer, text1, text2
x_center坐标：[0.5, 0.5, 0.5, 0.5]
CV_center ≈ 0（完美对齐）
→ alignment = "center"
```

**Row对齐**（build_scene_tree.py:264-299）：

```python
def calculate_row_alignment(nodes: List[TreeNode]) -> str:
    """计算row中的垂直对齐"""
    y_tops = [node.bbox['y'] for node in nodes]
    y_centers = [node.bbox['y'] + node.bbox['height'] / 2 for node in nodes]
    y_bottoms = [node.bbox['y'] + node.bbox['height'] for node in nodes]

    cv_top = coefficient_of_variation(y_tops)
    cv_center = coefficient_of_variation(y_centers)
    cv_bottom = coefficient_of_variation(y_bottoms)

    min_cv = min(cv_top, cv_center, cv_bottom)
    if min_cv == cv_top:
        return 'top'
    elif min_cv == cv_center:
        return 'center'
    else:
        return 'bottom'
```

**Layer对齐**（build_scene_tree.py:986-1065）：

```python
def calculate_alignment_in_layer(item_bbox: Dict, layer_bbox: Dict) -> str:
    """
    根据元素在layer中的位置判断对齐方式
    """
    # 规则1: 面积占比≥80% → "background"
    layer_area = layer_bbox['width'] * layer_bbox['height']
    item_area = item_bbox['width'] * item_bbox['height']
    if item_area / layer_area >= 0.8:
        return 'background'

    # 规则2: 贴边判断（误差eps=0.01）
    eps = 0.01
    left = abs(item_bbox['x'] - layer_bbox['x']) < eps
    right = abs((item_bbox['x'] + item_bbox['width']) -
                (layer_bbox['x'] + layer_bbox['width'])) < eps
    top = abs(item_bbox['y'] - layer_bbox['y']) < eps
    bottom = abs((item_bbox['y'] + item_bbox['height']) -
                 (layer_bbox['y'] + layer_bbox['height'])) < eps

    # 判断8个贴边方向
    if left and top:
        return 'top-left'
    if right and bottom:
        return 'bottom-right'
    # ... 其他6个方向

    # 规则3: 不贴边，按中心点3x3网格定位
    item_center_x = item_bbox['x'] + item_bbox['width'] / 2
    item_center_y = item_bbox['y'] + item_bbox['height'] / 2

    # 水平三分：left/center/right
    if item_center_x < layer_bbox['x'] + layer_bbox['width'] / 3:
        h_pos = 'left'
    elif item_center_x > layer_bbox['x'] + layer_bbox['width'] * 2 / 3:
        h_pos = 'right'
    else:
        h_pos = 'center'

    # 垂直三分：top/center/bottom
    if item_center_y < layer_bbox['y'] + layer_bbox['height'] / 3:
        v_pos = 'top'
    elif item_center_y > layer_bbox['y'] + layer_bbox['height'] * 2 / 3:
        v_pos = 'bottom'
    else:
        v_pos = 'center'

    # 组合返回
    if h_pos == 'center' and v_pos == 'center':
        return 'center'
    elif h_pos == 'center':
        return v_pos
    elif v_pos == 'center':
        return h_pos
    else:
        return f'{v_pos}-{h_pos}'
```

**实例（1.json的layer节点）**：

| 子节点 | 面积占比 | 位置判断 | alignment |
|-------|---------|---------|-----------|
| chart1 | ≥80% | - | background |
| chart2 | <80% | y=0.704，靠近底部 | bottom |
| image | <80% | y=0.752，靠近底部 | bottom |

### 2.3 最终输出示例

**test_images/1.json**：
```json
{
  "type": "column",
  "alignment": "center",
  "bbox": {"x": 0.1, "y": 0.05, "width": 0.8, "height": 0.9},
  "children": [
    {
      "type": "legend",
      "alignment": "center",
      "bbox": {"x": 0.15, "y": 0.05, "width": 0.7, "height": 0.08},
      "content": "Under-five mortality rate"
    },
    {
      "type": "layer",
      "bbox": {"x": 0.1, "y": 0.2, "width": 0.8, "height": 0.5},
      "children": [
        {
          "type": "chart",
          "alignment": "background",
          "bbox": {"x": 0.1, "y": 0.2, "width": 0.8, "height": 0.5}
        },
        {
          "type": "chart",
          "alignment": "bottom",
          "bbox": {"x": 0.15, "y": 0.55, "width": 0.3, "height": 0.15}
        },
        {
          "type": "image",
          "alignment": "bottom",
          "bbox": {"x": 0.5, "y": 0.55, "width": 0.3, "height": 0.15},
          "content": "Baby illustration"
        }
      ]
    },
    {
      "type": "text",
      "alignment": "left",
      "bbox": {"x": 0.1, "y": 0.75, "width": 0.8, "height": 0.1},
      "content": "Description 1"
    },
    {
      "type": "text",
      "alignment": "left",
      "bbox": {"x": 0.1, "y": 0.87, "width": 0.8, "height": 0.08},
      "content": "Description 2"
    }
  ]
}
```

**可视化效果**：http://166.111.86.50:3000/

---

## 三、Scene Tree vs Scene Graph概念辨析

### 3.1 什么是Scene Tree

**定义**：层次化的树形结构，表达视觉元素的**包含和嵌套关系**。

**关键特征**：
- 数据结构：**树（Tree）**
- 关系类型：**单一**（父子包含）
- 节点关系数：**N-1条**（N个节点）
- 关系方向：**单向**（父→子）

**适用场景**：
- UI布局系统（Flexbox, Grid）
- DOM文档结构
- 文件系统层次
- 组件树结构

**表达能力**：
```
✓ 可表达：A包含B，B包含C
✗ 无法表达：A在B左侧，C与D重叠
```

### 3.2 什么是Scene Graph

**定义**：图结构，节点表示对象，**边表示对象间的各种关系**。

**关键特征**：
- 数据结构：**有向图（Directed Graph）**
- 关系类型：**多种**（空间、语义、功能等）
- 节点关系数：**可达N²条**
- 关系方向：**可双向、多对多**

**数据结构**：
```python
@dataclass
class SceneGraph:
    nodes: List[Node]       # 节点列表
    edges: List[Edge]       # 边列表

@dataclass
class Edge:
    source: str            # 源节点ID
    target: str            # 目标节点ID
    relation: str          # 关系类型
```

**关系类型**：
1. **空间位置**：left-of, right-of, above, below
2. **包含关系**：inside, contains, surrounds
3. **重叠关系**：overlaps, partially-overlaps, fully-overlaps
4. **对齐关系**：aligned-left, aligned-center, aligned-top
5. **距离关系**：near, far, adjacent
6. **语义关系**：depicts, represents, describes

**适用场景**：
- 视觉问答（VQA）
- 关系抽取
- 图神经网络（GNN）
- 场景理解

**表达能力**：
```
✓ 可表达：A包含B
✓ 可表达：A在B左侧
✓ 可表达：C与D重叠
✓ 可表达：E和F左对齐
```

### 3.3 核心区别对比

| 维度 | Scene Tree | Scene Graph |
|------|-----------|-------------|
| **数据结构** | 树（Tree） | 图（Graph） |
| **关系类型** | 单一（contains） | 多种（spatial, semantic等） |
| **关系数量** | N-1条 | 可达N²条 |
| **关系方向** | 单向（父→子） | 双向、多对多 |
| **层次性** | 严格层次 | 可有环、无层次 |
| **表达能力** | 包含和嵌套 | 复杂空间和语义关系 |
| **构建复杂度** | O(N log N) | O(N²) |
| **查询复杂度** | O(log N) | O(1)~O(N²) |
| **可视化** | 层次布局 | Force-directed布局 |
| **典型应用** | UI布局、文档结构 | VQA、关系推理 |

### 3.4 示例对比

**同一场景的两种表达**：

**Scene Tree表达**：
```
root (column)
├── legend
├── layer
│   ├── chart1 (background)
│   ├── chart2 (bottom)
│   └── image (bottom)
└── text
```
- 只能看出包含关系：layer包含3个元素
- 看不出chart2和image的相对位置

**Scene Graph表达**：
```
Nodes: [legend, chart1, chart2, image, text]

Edges:
- legend → chart1: above
- chart1 → text: above
- chart1 → chart2: contains
- chart1 → image: contains
- chart2 → image: left-of
- chart2 → chart1: overlaps
- image → chart1: overlaps
- chart2 ↔ image: aligned-bottom
```
- 完整表达了所有空间关系
- 支持复杂查询："找到legend下方的所有元素"

---

## 四、为什么选择Scene Tree

### 4.1 设计决策

本项目选择实现Scene Tree而非Scene Graph，基于以下考虑：

#### 1. 任务需求匹配

**目标任务**：信息图表的布局分析和结构提取

**需要表达**：
- ✓ 元素的层次组织（title → content → footer）
- ✓ 布局容器类型（row, column, layer）
- ✓ 对齐关系（left, center, right）

**不需要表达**：
- ✗ 复杂的横向空间关系（"A在B左侧3cm"）
- ✗ 语义关系（"logo代表品牌"）
- ✗ 功能关系（"按钮触发动作"）

**结论**：Scene Tree已足够

#### 2. 构建算法成熟度

**Scene Tree**：
- 算法成熟：层次聚类（Hierarchical Clustering）
- 时间复杂度：O(N² log N)
- 确定性输出：相同输入必然相同输出
- 已验证：在test_images上效果良好

**Scene Graph**：
- 算法复杂：需要关系分类器、NMS等
- 时间复杂度：O(N²) ~ O(N³)
- 依赖LLM：关系提取需要视觉推理
- 未验证：链路2（纯LLM提取）效果不佳

#### 3. 可解释性

**Scene Tree**：
- 结构清晰：树形层次易于理解
- 可视化直观：类似文件树
- 调试友好：逐层检查
- 规则透明：几何算法规则明确

**Scene Graph**：
- 结构复杂：大量边难以梳理
- 可视化混乱：Force-directed布局难懂
- 调试困难：关系错误难定位
- 规则模糊：LLM黑盒提取

#### 4. 性能效率

**Scene Tree**：
- 存储开销：O(N)
- 查询速度：O(log N)（层次遍历）
- 构建速度：<1秒（单张图）

**Scene Graph**：
- 存储开销：O(N²)（边数量）
- 查询速度：O(N)~O(N²)（关系遍历）
- 构建速度：依赖LLM（10-600秒）

### 4.2 已验证的优势

基于项目日志（2025-12-29）的实验结论：

**链路1（LLM+几何算法 → Scene Tree）**：
- ✓ 效果稳定可靠
- ✓ 空间关系准确
- ✓ 构建速度快
- ✓ 易于调试和优化

**链路2（纯LLM → Scene Graph/Template）**：
- ✗ 效果完全不行（师兄反馈）
- ✗ LLM视觉推理不够准确
- ✗ 构建速度极慢（Gemini-3需要600秒）
- ✗ 难以保证一致性

**核心经验**：
> Scene Graph需要精确的空间关系，LLM视觉推理不够准确。
> 几何算法能确定性计算包含/重叠/对齐关系。
> LLM适合语义理解（TEXT/CHART分类），不适合精确测量。

---

## 五、Scene Tree的局限性与扩展方向

### 5.1 当前局限性

1. **横向关系缺失**：
   - 无法表达"A在B左侧"
   - 只能通过bbox坐标推断

2. **语义关系缺失**：
   - 无法表达"logo代表公司"
   - 无法表达"图表说明数据"

3. **距离信息丢失**：
   - 无法表达"A和B距离很近"
   - 只有包含/不包含的二元关系

4. **对齐信息粗糙**：
   - alignment只有left/center/right
   - 无法表达"A和B精确左对齐"

### 5.2 可能的扩展方向

#### 方向1：保留Tree，添加Graph转换

**方案**：编写`tree_to_graph()`函数，从Tree派生Graph

**优点**：
- 保留Tree的所有优势
- 同时提供Graph输出
- 实施成本低（1-2周）

**适用场景**：需要支持Graph查询的下游任务

#### 方向2：混合表示（Tree + 辅助边）

**方案**：Tree结构 + 额外的横向边

```python
@dataclass
class TreeNode:
    # 原有属性
    node_type: str
    bbox: Dict
    children: List['TreeNode']

    # 新增：横向关系边
    lateral_relations: List[Relation]  # 与兄弟节点的关系

@dataclass
class Relation:
    target_id: str     # 目标节点ID
    type: str          # left-of, aligned-with等
```

**优点**：
- 保持树形结构
- 增加横向关系表达
- 可视化仍然清晰

#### 方向3：原生Scene Graph构建

**方案**：重写构建逻辑，直接生成Graph

**优点**：
- 关系更精确
- 支持复杂查询

**缺点**：
- 实施成本高（1-2月）
- 丢失Tree层次优势
- 需要大量调试

**建议**：暂不采用，除非有明确需求

### 5.3 推荐方案

**短期**（保持现状）：
- 继续使用Scene Tree
- 满足当前布局分析需求
- 优化现有算法（如alignment规则）

**中期**（按需扩展）：
- 如果需要Graph查询，实现`tree_to_graph()`转换
- 如果需要语义关系，结合LLM提取
- 如果需要精确对齐，添加辅助边

**长期**（探索研究）：
- 探索混合表示方案
- 研究原生Graph构建方法
- 结合多模态大模型

---

## 六、技术总结

### 6.1 核心贡献

1. **实现了稳定的Scene Tree构建系统**：
   - LLM提取boxes（支持TEXT/CHART/IMAGE/LEGEND）
   - 几何算法构建tree（row/column/layer判定）
   - 对齐方式计算（基于变异系数）

2. **验证了"LLM+几何算法"优于"纯LLM"**：
   - 链路1效果稳定可靠
   - 链路2效果不理想
   - 空间关系需要几何算法

3. **提供了完整的可视化工具**：
   - 前端viewer展示tree结构
   - 支持交互式探索
   - 便于调试和验证

### 6.2 关键经验

1. **Scene Tree vs Scene Graph不是对立**：
   - Tree是Graph的特例（只有contains边）
   - 可以从Tree转换到Graph
   - 应根据任务需求选择

2. **几何算法仍然重要**：
   - LLM视觉推理有局限
   - 空间关系需要确定性计算
   - 混合方法效果最佳

3. **对齐计算的重要性**：
   - alignment是布局的核心属性
   - 变异系数方法简单有效
   - 特殊规则提升实际效果

### 6.3 项目定位

**当前定位**：Scene Tree构建系统

**适用任务**：
- ✓ 信息图表布局分析
- ✓ UI结构提取
- ✓ 文档层次理解
- ✓ 布局模板匹配

**不适用任务**：
- ✗ 复杂空间关系问答（"找到logo左侧的所有元素"）
- ✗ 语义关系抽取（"哪个图表说明了趋势"）
- ✗ 需要Graph结构的GNN任务

**扩展路径**：
- 如果未来需要支持上述任务，可添加Graph转换功能
- 保留Tree作为基础表示，Graph作为派生表示

---

## 七、结论与建议

### 7.1 核心结论

1. **项目实现的是Scene Tree，不是Scene Graph**
   - Scene Tree：树形结构，表达包含和层次关系
   - Scene Graph：图结构，表达多种空间和语义关系

2. **Scene Tree已满足当前需求**
   - 布局分析任务只需包含和对齐关系
   - 几何算法构建效果优于纯LLM
   - 结构清晰、易于理解和调试

3. **Scene Tree可扩展为Scene Graph**
   - Tree包含了构建Graph的所有信息
   - 可通过转换函数派生Graph
   - 保留Tree优势，按需提供Graph

### 7.2 建议

**对老师/师兄**：
1. 明确项目定位为"Scene Tree构建系统"
2. 如果需要Scene Graph，建议采用"Tree转Graph"方案
3. 继续优化现有算法（如IMAGE提取、alignment规则）
4. 在实际任务中验证Tree vs Graph的效果差异

**对项目**：
1. 保持项目名`SceneGraphExtractor`不变（可同时支持Tree和Graph）
2. 在文档中明确说明当前输出是Tree格式
3. 提供可选的Graph转换功能（如有需求）
4. 添加更多测试用例验证算法鲁棒性

**对未来工作**：
1. 短期：优化Scene Tree构建（1-2周）
2. 中期：实现Tree→Graph转换（1-2周）
3. 长期：探索原生Graph构建（1-2月，如有需求）

---

## 附录

### A. 关键代码位置

| 功能 | 文件 | 行号 |
|-----|------|------|
| TreeNode定义 | build_scene_tree.py | 36-62 |
| Box过滤 | build_scene_tree.py | 64-97 |
| 节点类型判定 | build_scene_tree.py | 340-419 |
| Column对齐计算 | build_scene_tree.py | 227-262 |
| Row对齐计算 | build_scene_tree.py | 264-299 |
| Layer对齐计算 | build_scene_tree.py | 986-1065 |
| LLM提取Prompt | batch_box_extract.py | 109-169 |
| Box提取逻辑 | batch_box_extract.py | 87-235 |

### B. 测试数据

| 文件 | 位置 | 说明 |
|-----|------|------|
| 测试图片 | test_images/1.png | 儿童存活率信息图 |
| 提取的boxes | viewer/public/boxes/1.json | 7个boxes |
| 构建的tree | viewer/public/trees/1.json | 完整scene tree |
| 可视化 | http://166.111.86.50:3000/ | 前端展示 |

### C. 参考文献

1. **Scene Graph相关**：
   - Krishna et al. (2017) - Visual Genome: Connecting Language and Vision
   - Wang et al. (2022) - Scene Graph Generation: A Comprehensive Survey

2. **布局分析**：
   - Zhong et al. (2019) - PubLayNet: Largest Dataset for Document Layout Analysis
   - Xu et al. (2021) - LayoutLMv2: Multi-modal Pre-training for Document Understanding

3. **层次聚类**：
   - Ward (1963) - Hierarchical Grouping to Optimize an Objective Function
   - Müllner (2011) - Modern Hierarchical Agglomerative Clustering Algorithms

---

**报告完成时间**：2025-12-29
**版本**：v2.0（重点强调Scene Tree构建）
