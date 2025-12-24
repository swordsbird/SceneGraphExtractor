import React, { useRef, useEffect, useState } from 'react'
import './ImageWithBoundingBoxes.css'

const COLORS = {
  TEXT: '#3498db',      // 蓝色
  CHART: '#e74c3c',     // 红色
  IMAGE: '#2ecc71',     // 绿色
  GROUP: '#f39c12'      // 橙色
}

function ImageWithBoundingBoxes({ imageSrc, templateData }) {
  const containerRef = useRef(null)
  const [scale, setScale] = useState(1)
  const [imageSize, setImageSize] = useState({ width: 0, height: 0 })
  const [hoveredElement, setHoveredElement] = useState(null)
  const [normalizeScale, setNormalizeScale] = useState({ x: 1, y: 1 })

  useEffect(() => {
    if (!imageSrc || !templateData) return

    const img = new Image()
    img.onload = () => {
      setImageSize({ width: img.width, height: img.height })
      
      // 计算归一化缩放因子：将root的坐标系映射到实际图片尺寸
      const rootWidth = templateData.root?.width || img.width
      const rootHeight = templateData.root?.height || img.height
      const scaleX = img.width / rootWidth
      const scaleY = img.height / rootHeight
      setNormalizeScale({ x: scaleX, y: scaleY })
      
      // 计算缩放比例以适应容器
      if (containerRef.current) {
        const containerWidth = containerRef.current.clientWidth - 40
        const containerHeight = containerRef.current.clientHeight - 40
        const displayScaleX = containerWidth / img.width
        const displayScaleY = containerHeight / img.height
        setScale(Math.min(displayScaleX, displayScaleY, 1))
      }
    }
    img.src = imageSrc
  }, [imageSrc, templateData])

  // 收集所有元素的bounding boxes并进行归一化
  const collectBoundingBoxes = (node, boxes = []) => {
    if (!node) return boxes

    if (node.x !== undefined && node.y !== undefined && 
        node.width !== undefined && node.height !== undefined) {
      boxes.push({
        id: node.id,
        type: node.type,
        x: node.x * normalizeScale.x,
        y: node.y * normalizeScale.y,
        width: node.width * normalizeScale.x,
        height: node.height * normalizeScale.y,
        content: node.content || node.src || '',
        layout: node.layout,
        alignment: node.alignment
      })
    }

    if (node.children) {
      node.children.forEach(child => collectBoundingBoxes(child, boxes))
    }

    return boxes
  }

  const boundingBoxes = templateData?.root ? collectBoundingBoxes(templateData.root) : []

  return (
    <div className="image-with-boxes-container" ref={containerRef}>
      <div 
        className="image-wrapper" 
        style={{
          width: imageSize.width * scale,
          height: imageSize.height * scale,
          position: 'relative'
        }}
      >
        <img 
          src={imageSrc} 
          alt="Infographic"
          style={{
            width: '100%',
            height: '100%',
            display: 'block'
          }}
          onError={(e) => {
            e.target.src = 'data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iNDAwIiBoZWlnaHQ9IjQwMCIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj48cmVjdCB3aWR0aD0iNDAwIiBoZWlnaHQ9IjQwMCIgZmlsbD0iIzMzMyIvPjx0ZXh0IHg9IjUwJSIgeT0iNTAlIiBmb250LXNpemU9IjIwIiBmaWxsPSIjNjY2IiB0ZXh0LWFuY2hvcj0ibWlkZGxlIiBkeT0iLjNlbSI+5Zu+54mH5Yqg6L295aSx6LSlPC90ZXh0Pjwvc3ZnPg=='
          }}
        />
        
        {/* 绘制所有bounding boxes */}
        <svg 
          className="bounding-boxes-overlay"
          style={{
            position: 'absolute',
            top: 0,
            left: 0,
            width: '100%',
            height: '100%',
            pointerEvents: 'none'
          }}
          viewBox={`0 0 ${imageSize.width} ${imageSize.height}`}
        >
          {boundingBoxes.map((box, index) => (
            <g key={index}>
              <rect
                x={box.x}
                y={box.y}
                width={box.width}
                height={box.height}
                fill="none"
                stroke={COLORS[box.type] || '#999'}
                strokeWidth={hoveredElement === box.id ? 8 : 4}
                strokeDasharray={box.type === 'GROUP' ? '5,5' : 'none'}
                opacity={hoveredElement === box.id ? 1 : 0.7}
                style={{ pointerEvents: 'all', cursor: 'pointer' }}
                onMouseEnter={() => setHoveredElement(box.id)}
                onMouseLeave={() => setHoveredElement(null)}
              />
              {/* 标签 */}
              {(hoveredElement === box.id || box.type !== 'GROUP') && (
                <>
                  <rect
                    x={box.x}
                    y={box.y - 20}
                    width={Math.max(60, box.id.length * 12)}
                    height={28}
                    fill={COLORS[box.type] || '#999'}
                    opacity={0.9}
                  />
                  <text
                    x={box.x + 4}
                    y={box.y - 7}
                    fontSize="18"
                    fill="white"
                    fontFamily="monospace"
                  >
                    {box.id}
                  </text>
                </>
              )}
            </g>
          ))}
        </svg>
      </div>

      {/* 悬停信息面板 */}
      {hoveredElement && (
        <div className="hover-info-panel">
          {(() => {
            const box = boundingBoxes.find(b => b.id === hoveredElement)
            if (!box) return null
            return (
              <div>
                <div className="info-header">
                  <span className="info-type" style={{ backgroundColor: COLORS[box.type] }}>
                    {box.type}
                  </span>
                  <span className="info-id">{box.id}</span>
                </div>
                <div className="info-details">
                  <div>位置: ({box.x}, {box.y})</div>
                  <div>尺寸: {box.width} × {box.height}</div>
                  {box.layout && <div>布局: {box.layout}</div>}
                  {box.alignment && <div>对齐: {box.alignment}</div>}
                  {box.content && (
                    <div className="info-content">
                      内容: {box.content.substring(0, 50)}
                      {box.content.length > 50 ? '...' : ''}
                    </div>
                  )}
                </div>
              </div>
            )
          })()}
        </div>
      )}

      {/* 图例 */}
      <div className="legend">
        <h4>图例</h4>
        {Object.entries(COLORS).map(([type, color]) => (
          <div key={type} className="legend-item">
            <div 
              className="legend-color" 
              style={{ 
                backgroundColor: color,
                border: type === 'GROUP' ? '2px dashed white' : 'none'
              }}
            />
            <span>{type}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

export default ImageWithBoundingBoxes

