import React, { useState, useEffect } from 'react'
import './BoundingBoxViewer.css'

function BoundingBoxViewer() {
  const [boxesData, setBoxesData] = useState([])
  const [selectedItem, setSelectedItem] = useState(null)
  const [showSceneTree, setShowSceneTree] = useState(true)
  const [showGroupBoxes, setShowGroupBoxes] = useState(true)
  const [hoveredBoxIndex, setHoveredBoxIndex] = useState(null)
  const [hoveredTreeNode, setHoveredTreeNode] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    loadBoxesData()
  }, [])

  const loadBoxesData = async () => {
    try {
      const response = await fetch('/boxes_data.json')
      const data = await response.json()
      
      // 加载每个item的box数据和scene tree数据
      for (const item of data) {
        try {
          const res = await fetch(item.json)
          const boxData = await res.json()
          
          // boxes已经是相对坐标（0-1范围），直接使用
          // 不需要进行额外的坐标换算
          
          item.boxData = boxData
          
          // 尝试加载scene tree数据
          try {
            const sceneTreePath = item.json.replace('/boxes/', '/scene_trees/')
            const treeRes = await fetch(sceneTreePath)
            const treeData = await treeRes.json()
            item.sceneTree = treeData
            console.log(`Loaded scene tree for ${item.id}`)
          } catch (treeError) {
            console.log(`No scene tree for ${item.json}`, treeError)
          }
        } catch (error) {
          console.error(`Failed to load ${item.json}:`, error)
        }
      }
      
      setBoxesData(data)
      if (data.length > 0) {
        setSelectedItem(data[0])
      }
      setLoading(false)
    } catch (error) {
      console.error('Failed to load boxes data:', error)
      setLoading(false)
    }
  }

  const toggleBoxType = (type) => {
    // Removed - no longer needed since we only show scene tree nodes
  }

  // Collect leaf nodes from scene tree
  const collectLeafNodes = (node) => {
    if (!node) return []
    
    const leafTypes = ['text', 'image', 'chart', 'legend']
    if (leafTypes.includes(node.type)) {
      return [node]
    }
    
    if (node.children && node.children.length > 0) {
      return node.children.flatMap(child => collectLeafNodes(child))
    }
    
    return []
  }

  const getBoxColor = (type) => {
    const colors = {
      TEXT: '#3b82f6',      // blue
      CHART: '#10b981',     // green
      LEGEND: '#f59e0b',    // orange
      IMAGE: '#8b5cf6',     // purple
      // Scene tree node colors (lowercase for tree nodes)
      text: '#3b82f6',      // blue
      chart: '#10b981',     // green
      image: '#8b5cf6',     // purple
      legend: '#f59e0b',    // orange
      row: '#06b6d4',       // cyan
      column: '#f97316',    // orange-red
      layer: '#ef4444'      // red
    }
    return colors[type] || '#666'
  }

  const getBoxStats = (sceneTree) => {
    if (!sceneTree || !sceneTree.scene_tree) return {}
    
    const leafNodes = collectLeafNodes(sceneTree.scene_tree)
    const stats = { text: 0, chart: 0, legend: 0, image: 0 }
    leafNodes.forEach(node => {
      if (stats.hasOwnProperty(node.type)) {
        stats[node.type]++
      }
    })
    return stats
  }

  if (loading) {
    return (
      <div className="loading-container">
        <div className="loading-spinner"></div>
        <p>加载Bounding Box数据中...</p>
      </div>
    )
  }

  if (!boxesData.length) {
    return (
      <div className="empty-container">
        <p>未找到Bounding Box数据</p>
      </div>
    )
  }

  const stats = selectedItem?.sceneTree ? getBoxStats(selectedItem.sceneTree) : {}

  return (
    <div className="bbox-viewer">
      <div className="bbox-header">
        <h2>Scene Tree 视图</h2>
        <div className="bbox-stats">
          <span className="stat-item">
            共 {boxesData.length} 张图片
          </span>
          {selectedItem && selectedItem.sceneTree && (
            <>
              <span className="stat-item">
                TEXT: {stats.text || 0}
              </span>
              <span className="stat-item">
                CHART: {stats.chart || 0}
              </span>
              <span className="stat-item">
                LEGEND: {stats.legend || 0}
              </span>
              <span className="stat-item">
                IMAGE: {stats.image || 0}
              </span>
            </>
          )}
        </div>
      </div>

      <div className="bbox-content">
        {/* 左侧列表 */}
        <div className="bbox-list">
          <div className="list-header">
            <h3>图片列表</h3>
          </div>
          <div className="list-scroll">
            {boxesData.map((item, idx) => {
              const itemStats = item.sceneTree ? getBoxStats(item.sceneTree) : {}
              const totalBoxes = Object.values(itemStats).reduce((a, b) => a + b, 0)
              
              return (
                <div
                  key={item.id}
                  className={`list-item ${selectedItem?.id === item.id ? 'active' : ''}`}
                  onClick={() => setSelectedItem(item)}
                >
                  <div className="list-item-thumb">
                    <img 
                      src={item.image} 
                      alt={item.name}
                      onError={(e) => e.target.style.display = 'none'}
                    />
                  </div>
                  <div className="list-item-info">
                    <div className="list-item-name">{item.name}</div>
                    <div className="list-item-count">{totalBoxes} boxes</div>
                  </div>
                </div>
              )
            })}
          </div>
        </div>

        {/* 右侧展示区 */}
        <div className="bbox-display">
          {selectedItem && (
            <>
              <div className="display-header">
                <h3>{selectedItem.name}</h3>
                <div className="control-row">
                  {selectedItem.sceneTree && (
                    <div className="scene-tree-controls">
                      <label className="filter-checkbox">
                        <input
                          type="checkbox"
                          checked={showGroupBoxes}
                          onChange={() => setShowGroupBoxes(!showGroupBoxes)}
                        />
                        <span className="type-label">显示层级边框</span>
                      </label>
                      <label className="filter-checkbox">
                      <input
                        type="checkbox"
                          checked={showSceneTree}
                          onChange={() => setShowSceneTree(!showSceneTree)}
                      />
                        <span className="type-label">显示树结构</span>
                    </label>
                    </div>
                  )}
                </div>
              </div>

              <div className="display-main">
                {/* 左侧：图片和boxes */}
                <div className="display-canvas">
                  <ImageWithBoxes
                    imageSrc={selectedItem.image}
                    boxData={selectedItem.boxData}
                    sceneTree={selectedItem.sceneTree}
                    getBoxColor={getBoxColor}
                    showGroupBoxes={showGroupBoxes}
                    hoveredBoxIndex={hoveredBoxIndex}
                    hoveredTreeNode={hoveredTreeNode}
                    onBoxHover={setHoveredBoxIndex}
                    onTreeNodeHover={setHoveredTreeNode}
                  />
                </div>

                {/* 右侧：Scene Tree */}
                <div className="boxes-list">
                  {selectedItem.sceneTree ? (
                    <>
                      <h4>Scene Tree 结构</h4>
                  <div className="boxes-scroll">
                        <SceneTreeViewer 
                          treeData={selectedItem.sceneTree}
                          getBoxColor={getBoxColor}
                          hoveredNode={hoveredTreeNode}
                          onNodeHover={setHoveredTreeNode}
                        />
                            </div>
                    </>
                  ) : (
                    <div className="no-data">无Scene Tree数据</div>
                            )}
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  )
}

// Scene Tree 可视化组件
function SceneTreeViewer({ treeData, getBoxColor, hoveredNode, onNodeHover }) {
  if (!treeData || !treeData.scene_tree) {
    return <div className="no-data">无Scene Tree数据</div>
  }

  // Alignment缩写映射
  const getAlignmentShort = (alignment) => {
    if (!alignment) return ''
    
    const alignmentMap = {
      // Row/Column alignments
      'top': 'T',
      'bottom': 'B',
      'left': 'L',
      'right': 'R',
      'center': 'C',
      // Text alignments
      'start': 'START',
      'end': 'END',
      // Layer alignments
      'background': 'BG',
      'top-left': 'TL',
      'top-right': 'TR',
      'bottom-left': 'BL',
      'bottom-right': 'BR'
    }
    
    return alignmentMap[alignment.toLowerCase()] || alignment.toUpperCase()
  }

  const renderTreeNode = (node, depth = 0, path = '0') => {
    const nodeColor = getBoxColor(node.type)
    const isHovered = hoveredNode === path
    
    // 构建节点显示文本
    let displayText = node.type.toUpperCase()
    if (node.alignment) {
      displayText += ` (${getAlignmentShort(node.alignment)})`
    }
    if (node.children) {
      displayText += ` [${node.children.length}]`
    }
    if (node.content) {
      displayText += `: ${node.content.substring(0, 40)}${node.content.length > 40 ? '...' : ''}`
    }
    
    return (
      <div key={path} className="tree-node-item" style={{ marginLeft: `${depth * 16}px` }}>
        <div 
          className={`tree-node-compact ${isHovered ? 'hovered' : ''}`}
          style={{ 
            backgroundColor: nodeColor,
            opacity: isHovered ? 1 : 0.9
          }}
          onMouseEnter={() => onNodeHover(path)}
          onMouseLeave={() => onNodeHover(null)}
        >
          {displayText}
        </div>
        {node.children && node.children.map((child, idx) => 
          renderTreeNode(child, depth + 1, `${path}-${idx}`)
        )}
      </div>
    )
  }

  return (
    <div className="scene-tree-container">
      {renderTreeNode(treeData.scene_tree)}
    </div>
  )
}

// 图片和Boxes绘制组件
function ImageWithBoxes({ 
  imageSrc, 
  boxData, 
  sceneTree, 
  selectedTypes, 
  getBoxColor, 
  showGroupBoxes,
  hoveredBoxIndex, 
  hoveredTreeNode,
  onBoxHover,
  onTreeNodeHover 
}) {
  const [imageSize, setImageSize] = useState({ width: 0, height: 0 })
  const [scale, setScale] = useState(1)

  useEffect(() => {
    const img = new Image()
    img.onload = () => {
      setImageSize({ width: img.width, height: img.height })
      
      // 计算缩放比例以适应容器
      const container = document.querySelector('.display-canvas')
      if (container) {
        const containerWidth = container.clientWidth - 40
        const containerHeight = container.clientHeight - 40
        const scaleX = containerWidth / img.width
        const scaleY = containerHeight / img.height
        setScale(Math.min(scaleX, scaleY, 1))
      }
    }
    img.src = imageSrc
  }, [imageSrc])

  if (!sceneTree || !sceneTree.scene_tree) {
    return <div className="no-data">无Scene Tree数据</div>
  }

  // 收集scene tree中的所有leaf nodes
  const collectLeafNodes = (node, path = '0', nodes = []) => {
    if (!node) return nodes
    
    const leafTypes = ['text', 'image', 'chart', 'legend']
    if (leafTypes.includes(node.type)) {
      nodes.push({ ...node, path })
      return nodes
    }
    
    if (node.children) {
      node.children.forEach((child, idx) => {
        collectLeafNodes(child, `${path}-${idx}`, nodes)
      })
    }
    return nodes
  }

  const displayWidth = imageSize.width * scale
  const displayHeight = imageSize.height * scale

  // 收集scene tree中的所有group节点
  const collectGroupNodes = (node, path = '0', nodes = []) => {
    if (!node) return nodes
    
    if (node.type === 'row' || node.type === 'column' || node.type === 'layer') {
      nodes.push({ ...node, path })
    }
    if (node.children) {
      node.children.forEach((child, idx) => {
        collectGroupNodes(child, `${path}-${idx}`, nodes)
      })
    }
    return nodes
  }

  const groupNodes = collectGroupNodes(sceneTree.scene_tree)
  const leafNodes = collectLeafNodes(sceneTree.scene_tree)

  return (
    <div className="image-with-boxes" style={{ width: displayWidth, height: displayHeight }}>
      <img 
        src={imageSrc} 
        alt="Infographic"
        style={{ width: displayWidth, height: displayHeight }}
      />
      <svg 
        className="boxes-overlay"
        width={displayWidth}
        height={displayHeight}
        viewBox={`0 0 ${imageSize.width} ${imageSize.height}`}
      >
        {/* 绘制scene tree的group节点边框 */}
        {showGroupBoxes && groupNodes.map((node, idx) => {
          const color = getBoxColor(node.type)
          const x = node.bbox.x * imageSize.width
          const y = node.bbox.y * imageSize.height
          const width = node.bbox.width * imageSize.width
          const height = node.bbox.height * imageSize.height
            
          const isHovered = hoveredTreeNode === node.path
            
            return (
              <g 
              key={`group-${idx}`}
              onMouseEnter={() => onTreeNodeHover(node.path)}
              onMouseLeave={() => onTreeNodeHover(null)}
                style={{ cursor: 'pointer' }}
              >
                <rect
                  x={x}
                  y={y}
                  width={width}
                  height={height}
                  fill="none"
                stroke={color}
                strokeWidth={isHovered ? "5" : "3"}
                strokeDasharray="10,5"
                opacity={isHovered ? "1" : "0.6"}
              />
              {/* 标签 */}
              <rect
                x={x + 3}
                y={y + height - 32}
                width={node.type.length * 11 + 16}
                height="26"
                fill={color}
                opacity="0.9"
                rx="4"
              />
              <text
                x={x + 11}
                y={y + height - 11}
                fill="white"
                fontSize="16"
                fontWeight="bold"
              >
                {node.type.toUpperCase()}
              </text>
            </g>
          )
        })}
        
        {/* 绘制scene tree leaf nodes */}
        {leafNodes.map((node, idx) => {
          const color = getBoxColor(node.type)
          const x = node.bbox.x * imageSize.width
          const y = node.bbox.y * imageSize.height
          const width = node.bbox.width * imageSize.width
          const height = node.bbox.height * imageSize.height
          
          const isHovered = hoveredTreeNode === node.path
          
          return (
            <g 
              key={`leaf-${idx}`}
              onMouseEnter={() => onTreeNodeHover(node.path)}
              onMouseLeave={() => onTreeNodeHover(null)}
              style={{ cursor: 'pointer' }}
            >
              <rect
                x={x}
                y={y}
                width={width}
                height={height}
                fill={isHovered ? color : "none"}
                fillOpacity={isHovered ? "0.3" : "0"}
                  stroke={color}
                  strokeWidth={isHovered ? "5" : "3"}
                  opacity={isHovered ? "1" : "0.8"}
                />
                {/* 标签背景 */}
                <rect
                x={x + 3}
                y={y + 3}
                width={node.type.length * 12 + 16}
                height="28"
                  fill={color}
                opacity="0.95"
                rx="4"
                />
                {/* 标签文字 */}
                <text
                x={x + 11}
                y={y + 23}
                  fill="white"
                fontSize="18"
                  fontWeight="bold"
                >
                {node.type.toUpperCase()}
                </text>
              </g>
            )
          })}
      </svg>
    </div>
  )
}

export default BoundingBoxViewer

