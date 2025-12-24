# Scene Graph Extraction

从信息图中提取场景图的工具集，使用多模态LLM进行布局分析和层级结构构建。

## 主要脚本

### 1. batch_box_extract.py

批量提取图片的边界框（Bounding Boxes）。

**功能**：
- 使用多模态LLM分析信息图布局
- 提取并分类视觉元素：TEXT、CHART、LEGEND、IMAGE、ANNOTATION
- 返回标准化的边界框坐标（0-1范围）
- 多进程并行处理，支持失败重试

**元素类型**：
- **TEXT**: 标题、副标题、正文段落等文字内容
- **CHART**: 数据可视化区域（包含图表、坐标轴、标签）
- **LEGEND**: 独立的图例说明
- **IMAGE**: 非文字视觉元素（图标、照片、插图、Logo）
- **ANNOTATION**: 补充性文字或标记（标注、箭头、连接线）

**过滤规则**：
- 跳过高度 > 2000 或 < 400 像素的图片
- 过滤面积 < 4096 px² 的小图片
- 自动归一化坐标到 0-1 范围

**使用方法**：
```python
python batch_box_extract.py
```

修改脚本中的配置：
```python
images_dir = '/path/to/images'      # 输入图片目录
output_dir = '/path/to/output'      # 输出JSON目录
num_processes = 10                   # 并行进程数
```

**输出格式**：
```json
{
  "image_width": 1200,
  "image_height": 800,
  "boxes": [
    {
      "type": "TEXT",
      "bbox": {
        "x": 0.123,
        "y": 0.045,
        "width": 0.456,
        "height": 0.078
      },
      "content": "文本内容"
    }
  ]
}
```

---

### 2. batch_build_scene_tree.py

批量处理边界框文件，构建场景树结构。

**功能**：
- 读取 `batch_box_extract.py` 输出的JSON文件
- 调用 `build_scene_tree` 构建层级结构
- 过滤坐标超出范围的异常数据
- 生成viewer配置文件用于可视化

**使用方法**：
```python
python batch_build_scene_tree.py
```

输入输出目录在脚本中配置：
```python
input_dir = Path('extracted_boxes')  # 输入目录（boxes JSON）
output_dir = Path('scene_trees')     # 输出目录（scene tree JSON）
```

**处理流程**：
1. 扫描 `extracted_boxes/` 目录下所有JSON文件
2. 验证边界框坐标有效性（x+width ≤ 1, y+height ≤ 1）
3. 调用 `build_scene_tree` 构建树结构
4. 保存结果到 `scene_trees/` 目录
5. 生成 `viewer/public/boxes_data.json` 配置

---

### 3. build_scene_tree.py

核心算法：从扁平的边界框列表构建层级化的场景树。

**功能**：
- 将扁平的box列表组织为有意义的层级结构
- 识别空间关系：包含、对齐、重叠
- 构建group节点：ROW（横向排列）、COLUMN（纵向排列）、LAYER（重叠层叠）

**算法流程**：

1. **过滤阶段**：
   - 删除 ANNOTATION 类型
   - 删除高度 < 0.02 的 IMAGE/TEXT
   - 删除面积 < 0.008 的元素（LEGEND除外）
   - 删除以"source"开头的内容

2. **合并阶段**：
   - TEXT合并：横向/纵向对齐的文本块合并为 ROW/COLUMN
   - Chart-Legend合并：将Legend合并到相邻的Chart
   - 包含关系：大box包含小box形成父子关系
   - 对齐关系：水平/垂直对齐形成 ROW/COLUMN
   - 重叠关系：空间重叠形成 LAYER

3. **后处理**：
   - 检测文本对齐方式（start/center/end）
   - 展平单子节点的group
   - 转换为JSON格式

**输出节点类型**：
- **text**: 文本叶子节点
- **image**: 图片叶子节点
- **chart**: 图表叶子节点
- **row**: 横向排列的组
- **column**: 纵向排列的组
- **layer**: 重叠层叠的组

**使用方法**（作为模块）：
```python
from build_scene_tree import build_scene_tree

# 读取boxes数据
with open('extracted_boxes/example.json') as f:
    data = json.load(f)

# 构建scene tree
result = build_scene_tree(data)

# 保存结果
with open('output.json', 'w') as f:
    json.dump(result, f, indent=2)
```

**调试模式**：
```python
# 在脚本顶部设置DEBUG = True可查看详细合并过程
DEBUG = True
```

---

## 完整工作流程

```bash
# 1. 提取边界框
python batch_box_extract.py

# 2. 构建场景树
python batch_build_scene_tree.py

# 3. 启动viewer查看结果（需要先安装依赖）
cd viewer
npm install
npm run dev
```

## 项目结构

```
SceneGraphExtraction/
├── batch_box_extract.py      # 批量提取boxes
├── batch_build_scene_tree.py # 批量构建scene tree
├── build_scene_tree.py        # Scene tree构建算法
├── llm_analyzer.py            # LLM分析器
├── template_extractor.py      # 模板提取器（依赖）
├── extracted_boxes/           # boxes输出目录
├── scene_trees/               # scene tree输出目录
├── images/                    # 源图片目录
└── viewer/                    # 可视化工具
    ├── public/
    │   ├── boxes/             # boxes数据（用于viewer）
    │   └── boxes_data.json    # viewer配置文件
    └── src/                   # React前端源码
```

## 依赖

```bash
pip install pillow requests
```

## 配置

在使用前，需要配置LLM API密钥：

```bash
# 1. 复制配置模板
cp config.example.py config.py

# 2. 编辑 config.py，填入您的API密钥
# LLM_API_KEY = 'your-api-key-here'
# LLM_BASE_URL = 'https://aihubmix.com/v1'
# LLM_MODEL = 'deepseek-v3.2'
```

**注意**: `config.py` 已被加入 `.gitignore`，不会被上传到git仓库。

## 注意事项

- 图片高度建议在 400-2000 像素范围内
- 需要配置有效的LLM API密钥
- 批量处理时建议使用多进程加速
- 大规模处理时注意API调用频率限制
