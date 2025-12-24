import React, { useEffect, useRef } from 'react'
import * as d3 from 'd3'
import './TemplateTree.css'

function TemplateTree({ data }) {
  const svgRef = useRef(null)
  const containerRef = useRef(null)

  useEffect(() => {
    if (!data || !data.root) return

    // 清空之前的内容
    d3.select(svgRef.current).selectAll('*').remove()

    // 转换数据为D3层级结构
    const root = d3.hierarchy(convertToHierarchy(data.root))

    const width = containerRef.current.clientWidth
    const height = Math.max(800, root.descendants().length * 50)

    // 创建树布局
    const treeLayout = d3.tree()
      .size([height - 100, width - 300])
      .separation((a, b) => (a.parent === b.parent ? 1 : 1.2))

    treeLayout(root)

    // 创建SVG
    const svg = d3.select(svgRef.current)
      .attr('width', width)
      .attr('height', height)

    const g = svg.append('g')
      .attr('transform', 'translate(150, 50)')

    // 添加缩放功能
    const zoom = d3.zoom()
      .scaleExtent([0.3, 3])
      .on('zoom', (event) => {
        g.attr('transform', event.transform)
      })

    svg.call(zoom)

    // 绘制连接线
    g.selectAll('.link')
      .data(root.links())
      .join('path')
      .attr('class', 'link')
      .attr('d', d3.linkHorizontal()
        .x(d => d.y)
        .y(d => d.x))
      .attr('fill', 'none')
      .attr('stroke', '#555')
      .attr('stroke-width', 2)

    // 绘制节点
    const node = g.selectAll('.node')
      .data(root.descendants())
      .join('g')
      .attr('class', 'node')
      .attr('transform', d => `translate(${d.y},${d.x})`)

    // 节点圆圈
    node.append('circle')
      .attr('r', 6)
      .attr('fill', d => getNodeColor(d.data.type))
      .attr('stroke', '#fff')
      .attr('stroke-width', 2)

    // 节点标签
    node.append('text')
      .attr('dy', '0.31em')
      .attr('x', d => d.children ? -12 : 12)
      .attr('text-anchor', d => d.children ? 'end' : 'start')
      .text(d => getNodeLabel(d.data))
      .attr('font-size', '12px')
      .attr('fill', '#fff')
      .clone(true).lower()
      .attr('stroke', '#1a1a1a')
      .attr('stroke-width', 3)

    // 添加悬停提示
    node.append('title')
      .text(d => getNodeTooltip(d.data))

  }, [data])

  return (
    <div ref={containerRef} className="tree-visualization">
      <svg ref={svgRef}></svg>
    </div>
  )
}

// 转换数据为层级结构
function convertToHierarchy(node) {
  const result = {
    ...node,
    children: node.children ? node.children.map(convertToHierarchy) : undefined
  }
  return result
}

// 根据类型获取节点颜色
function getNodeColor(type) {
  const colors = {
    'GROUP': '#4a9eff',
    'TEXT': '#50c878',
    'CHART': '#ff6b6b',
    'IMAGE': '#ffd93d',
  }
  return colors[type] || '#888'
}

// 获取节点标签
function getNodeLabel(node) {
  const { type, id, layout, role } = node
  
  if (type === 'GROUP') {
    return `${id} [${layout}]`
  } else if (type === 'TEXT') {
    return `${id} (${role})`
  } else {
    return id
  }
}

// 获取节点提示信息
function getNodeTooltip(node) {
  const lines = [`Type: ${node.type}`, `ID: ${node.id}`]
  
  if (node.layout) lines.push(`Layout: ${node.layout}`)
  if (node.direction) lines.push(`Direction: ${node.direction}`)
  if (node.alignment) lines.push(`Alignment: ${node.alignment}`)
  if (node.role) lines.push(`Role: ${node.role}`)
  if (node.content) lines.push(`Content: ${node.content.substring(0, 50)}...`)
  if (node.width) lines.push(`Width: ${node.width}`)
  if (node.height) lines.push(`Height: ${node.height}`)
  if (node.spacing) lines.push(`Spacing: ${node.spacing}`)
  if (node.padding) lines.push(`Padding: ${node.padding}`)
  
  // 约束信息
  if (node.overlapConstraints && node.overlapConstraints.length > 0) {
    lines.push(`\nOverlap Constraints: ${node.overlapConstraints.length}`)
  }
  if (node.positionalConstraints && node.positionalConstraints.length > 0) {
    lines.push(`Positional Constraints: ${node.positionalConstraints.length}`)
  }
  
  return lines.join('\n')
}

export default TemplateTree

