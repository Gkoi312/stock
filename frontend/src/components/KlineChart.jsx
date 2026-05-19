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

const fmt = v => v != null ? Number(v).toFixed(2) : null

const KlineChart = ({ stockCode, stockName }) => {
  const [data, setData] = useState([])
  const [loading, setLoading] = useState(false)
  const [days, setDays] = useState(90)
  const [showMA, setShowMA] = useState(true)
  const [showBoll, setShowBoll] = useState(false)
  const [showVol, setShowVol] = useState(true)

  useEffect(() => {
    if (!stockCode) return
    setLoading(true)
    getStockKline(stockCode, days)
      .then(res => setData(res.data))
      .catch(() => setData([]))
      .finally(() => setLoading(false))
  }, [stockCode, days])

  const dates = data.map(d => String(d.calc_date).slice(0, 10))

  const candlestickData = data.map(d => [
    Number(d.open), Number(d.close), Number(d.low), Number(d.high)
  ])

  // 成交量柱子颜色跟随涨跌
  const volumeData = data.map(d => ({
    value: d.volume,
    itemStyle: {
      color: Number(d.close) >= Number(d.open) ? '#ef5350' : '#26a69a',
    },
  }))

  // K线区域占 65%，成交量占 20%，间隔 5%
  const klineGrid  = { left: 60, right: 20, top: 20, bottom: showVol ? '32%' : '15%' }
  const volGrid    = { left: 60, right: 20, top: '72%', bottom: '10%' }

  const klineSeries = [
    {
      name: 'K线',
      type: 'candlestick',
      xAxisIndex: 0,
      yAxisIndex: 0,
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
      klineSeries.push({
        name,
        type: 'line',
        xAxisIndex: 0,
        yAxisIndex: 0,
        data: data.map(d => fmt(d[key])),
        smooth: true,
        symbol: 'none',
        lineStyle: { width: 1, color },
        itemStyle: { color },
      })
    })
  }

  if (showBoll) {
    klineSeries.push(
      {
        name: '布林上轨',
        type: 'line',
        xAxisIndex: 0,
        yAxisIndex: 0,
        data: data.map(d => fmt(d.boll_upper)),
        smooth: true, symbol: 'none',
        lineStyle: { width: 1, color: '#607d8b', type: 'dashed' },
        itemStyle: { color: '#607d8b' },
      },
      {
        name: '布林中轨',
        type: 'line',
        xAxisIndex: 0,
        yAxisIndex: 0,
        data: data.map(d => fmt(d.boll_middle)),
        smooth: true, symbol: 'none',
        lineStyle: { width: 1, color: '#607d8b' },
        itemStyle: { color: '#607d8b' },
      },
      {
        name: '布林下轨',
        type: 'line',
        xAxisIndex: 0,
        yAxisIndex: 0,
        data: data.map(d => fmt(d.boll_lower)),
        smooth: true, symbol: 'none',
        lineStyle: { width: 1, color: '#607d8b', type: 'dashed' },
        itemStyle: { color: '#607d8b' },
        areaStyle: { color: 'rgba(96,125,139,0.05)', origin: 'auto' },
      }
    )
  }

  const volSeries = showVol ? [{
    name: '成交量',
    type: 'bar',
    xAxisIndex: 1,
    yAxisIndex: 1,
    data: volumeData,
    barMaxWidth: 8,
  }] : []

  const allSeriesNames = [...klineSeries.map(s => s.name), ...(showVol ? ['成交量'] : [])]

  const option = {
    animation: false,
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'cross', link: [{ xAxisIndex: 'all' }] },
      formatter: (params) => {
        const date = params[0]?.axisValue || ''
        const idx = params[0]?.dataIndex
        const raw = data[idx] || {}
        let html = `<div style="font-weight:600;margin-bottom:4px">${date}</div>`
        html += `开: ${raw.open ?? '-'}　收: ${raw.close ?? '-'}　低: ${raw.low ?? '-'}　高: ${raw.high ?? '-'}<br/>`
        params.forEach(p => {
          if (p.seriesName === 'K线') return
          if (p.seriesName === '成交量') {
            const vol = raw.volume
            if (vol == null) return
            const w = vol >= 1e8 ? (vol / 1e8).toFixed(2) + '亿' : (vol / 1e4).toFixed(0) + '万'
            html += `<span style="color:${p.color}">●</span> 成交量: ${w}<br/>`
          } else if (p.value != null) {
            html += `<span style="color:${p.color}">●</span> ${p.seriesName}: ${p.value}<br/>`
          }
        })
        return html
      }
    },
    legend: {
      data: allSeriesNames,
      bottom: 0,
      textStyle: { fontSize: 11 },
    },
    axisPointer: { link: [{ xAxisIndex: 'all' }] },
    grid: [klineGrid, ...(showVol ? [volGrid] : [])],
    xAxis: [
      {
        type: 'category',
        data: dates,
        gridIndex: 0,
        axisLabel: { fontSize: 11, formatter: v => v.slice(5) },
        boundaryGap: true,
        axisLine: { onZero: false },
      },
      ...(showVol ? [{
        type: 'category',
        data: dates,
        gridIndex: 1,
        axisLabel: { show: false },
        boundaryGap: true,
        axisLine: { onZero: false },
      }] : []),
    ],
    yAxis: [
      {
        scale: true,
        gridIndex: 0,
        splitLine: { lineStyle: { type: 'dashed', color: '#eee' } },
      },
      ...(showVol ? [{
        scale: true,
        gridIndex: 1,
        splitNumber: 2,
        axisLabel: {
          fontSize: 10,
          formatter: v => v >= 1e8 ? (v / 1e8).toFixed(1) + '亿' : (v / 1e4).toFixed(0) + '万',
        },
        splitLine: { show: false },
      }] : []),
    ],
    dataZoom: [
      { type: 'inside', xAxisIndex: showVol ? [0, 1] : [0], start: 50, end: 100 },
      { type: 'slider',  xAxisIndex: showVol ? [0, 1] : [0], start: 50, end: 100, height: 20, bottom: showVol ? '6%' : 30 },
    ],
    series: [...klineSeries, ...volSeries],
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
        <Space>
          <Text style={{ fontSize: 12 }}>成交量</Text>
          <Switch checked={showVol} onChange={setShowVol} size="small" />
        </Space>
      </div>
      {loading ? (
        <div style={{ textAlign: 'center', padding: 40 }}>
          <Spin tip="加载中..." />
        </div>
      ) : (
        <ReactECharts option={option} style={{ height: 480 }} notMerge />
      )}
    </div>
  )
}

export default KlineChart
