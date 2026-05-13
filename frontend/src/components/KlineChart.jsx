import React, { useState, useEffect } from 'react'
import ReactECharts from 'echarts-for-react'
import { Spin, Switch, Space, Typography, Select } from 'antd'
import { getStockKline } from '../services/api'

const { Text } = Typography

const DAYS_OPTIONS = [
  { label: '30日', value: 30 },
  { label: '60日', value: 60 },
  { label: '90日', value: 90 },
  { label: '180日', value: 180 },
]

const KlineChart = ({ stockCode, stockName }) => {
  const [data, setData] = useState([])
  const [loading, setLoading] = useState(false)
  const [days, setDays] = useState(90)
  const [showMA, setShowMA] = useState(true)
  const [showBoll, setShowBoll] = useState(false)

  useEffect(() => {
    if (!stockCode) return
    setLoading(true)
    getStockKline(stockCode, days)
      .then(res => setData(res.data))
      .catch(() => setData([]))
      .finally(() => setLoading(false))
  }, [stockCode, days])

  const dates = data.map(d => {
    const s = String(d.calc_date)
    return s.slice(0, 10)
  })

  const candlestickData = data.map(d => [
    Number(d.open), Number(d.close), Number(d.low), Number(d.high)
  ])

  const series = [
    {
      name: 'K线',
      type: 'candlestick',
      data: candlestickData,
      itemStyle: {
        color: '#ef5350',
        color0: '#26a69a',
        borderColor: '#ef5350',
        borderColor0: '#26a69a',
      },
    },
  ]

  if (showMA) {
    const maConfigs = [
      { name: 'MA5',  key: 'ma5',  color: '#ff9800' },
      { name: 'MA10', key: 'ma10', color: '#2196f3' },
      { name: 'MA20', key: 'ma20', color: '#9c27b0' },
      { name: 'MA60', key: 'ma60', color: '#4caf50' },
    ]
    maConfigs.forEach(({ name, key, color }) => {
      series.push({
        name,
        type: 'line',
        data: data.map(d => d[key] ? Number(d[key]).toFixed(2) : null),
        smooth: true,
        symbol: 'none',
        lineStyle: { width: 1, color },
        itemStyle: { color },
      })
    })
  }

  if (showBoll) {
    series.push(
      {
        name: '布林上轨',
        type: 'line',
        data: data.map(d => d.boll_upper ? Number(d.boll_upper).toFixed(2) : null),
        smooth: true,
        symbol: 'none',
        lineStyle: { width: 1, color: '#607d8b', type: 'dashed' },
        itemStyle: { color: '#607d8b' },
      },
      {
        name: '布林中轨',
        type: 'line',
        data: data.map(d => d.boll_middle ? Number(d.boll_middle).toFixed(2) : null),
        smooth: true,
        symbol: 'none',
        lineStyle: { width: 1, color: '#607d8b' },
        itemStyle: { color: '#607d8b' },
      },
      {
        name: '布林下轨',
        type: 'line',
        data: data.map(d => d.boll_lower ? Number(d.boll_lower).toFixed(2) : null),
        smooth: true,
        symbol: 'none',
        lineStyle: { width: 1, color: '#607d8b', type: 'dashed' },
        itemStyle: { color: '#607d8b' },
        areaStyle: {
          color: 'rgba(96,125,139,0.05)',
          origin: 'auto',
        },
      }
    )
  }

  const option = {
    animation: false,
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'cross' },
      formatter: (params) => {
        const date = params[0]?.axisValue || ''
        let html = `<div style="font-weight:600;margin-bottom:4px">${date}</div>`
        params.forEach(p => {
          if (p.seriesName === 'K线') {
            const [o, c, l, h] = p.value
            html += `开: ${o}　收: ${c}　低: ${l}　高: ${h}<br/>`
          } else if (p.value != null) {
            html += `<span style="color:${p.color}">●</span> ${p.seriesName}: ${p.value}<br/>`
          }
        })
        return html
      }
    },
    legend: {
      data: series.map(s => s.name),
      bottom: 0,
      textStyle: { fontSize: 11 },
    },
    grid: { left: 60, right: 20, top: 20, bottom: 50 },
    xAxis: {
      type: 'category',
      data: dates,
      axisLabel: {
        fontSize: 11,
        formatter: v => v.slice(5),
      },
      boundaryGap: true,
    },
    yAxis: {
      scale: true,
      splitLine: { lineStyle: { type: 'dashed', color: '#eee' } },
    },
    dataZoom: [
      { type: 'inside', start: 50, end: 100 },
      { type: 'slider', start: 50, end: 100, height: 20, bottom: 30 },
    ],
    series,
  }

  return (
    <div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 16, marginBottom: 12, flexWrap: 'wrap' }}>
        <Text strong>{stockName}（{stockCode}）K线图</Text>
        <Select
          value={days}
          onChange={setDays}
          options={DAYS_OPTIONS}
          size="small"
          style={{ width: 80 }}
        />
        <Space>
          <Text style={{ fontSize: 12 }}>均线</Text>
          <Switch checked={showMA} onChange={setShowMA} size="small" />
        </Space>
        <Space>
          <Text style={{ fontSize: 12 }}>布林带</Text>
          <Switch checked={showBoll} onChange={setShowBoll} size="small" />
        </Space>
      </div>
      {loading ? (
        <div style={{ textAlign: 'center', padding: 40 }}>
          <Spin tip="加载中..." />
        </div>
      ) : (
        <ReactECharts option={option} style={{ height: 420 }} notMerge />
      )}
    </div>
  )
}

export default KlineChart
