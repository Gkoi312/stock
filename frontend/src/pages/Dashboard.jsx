import React, { useState, useEffect } from 'react'
import { Table, Tag, Space, message, Typography, Input, Button, Modal, Form, Popconfirm, Grid, Spin, Tooltip } from 'antd'
import { PlusOutlined, DeleteOutlined, SearchOutlined, HistoryOutlined, LineChartOutlined } from '@ant-design/icons'
import { getLatestAnalysis, addMonitoredStock, deleteMonitoredStock, getStockDailyAnalysis } from '../services/api'
import KlineChart from '../components/KlineChart'
import { io } from 'socket.io-client'

const { Title } = Typography
const { Search } = Input
const { useBreakpoint } = Grid
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:5000/api'
const SOCKET_IO_URL = API_BASE_URL.replace('/api', '')

// ===== 历史子表 =====
const HistorySubTable = ({ data, loading }) => {
  const screens = useBreakpoint()

  const renderSignalTag = (signal) => {
    let color = 'default'
    if (signal === 'STRONG_BUY' || signal === 'BUY') color = 'green'
    else if (signal === 'STRONG_SELL' || signal === 'SELL') color = 'red'
    else if (signal === 'HOLD') color = 'blue'
    return <Tag color={color}>{signal}</Tag>
  }

  const renderRiskTag = (level) => {
    let color = 'default'
    if (level === '高') color = 'red'
    else if (level === '中') color = 'gold'
    else if (level === '低') color = 'green'
    return <Tag color={color}>{level}</Tag>
  }

  const columns = [
    {
      title: '交易日',
      dataIndex: 'trade_date',
      key: 'trade_date',
    },
    {
      title: '收盘价',
      dataIndex: 'price',
      key: 'price',
      render: (v) => v != null ? `¥${Number(v).toFixed(2)}` : '-',
    },
    {
      title: '涨跌幅',
      dataIndex: 'change_pct',
      key: 'change_pct',
      render: (v) => {
        if (v == null) return '-'
        const color = v > 0 ? '#cf1322' : v < 0 ? '#3f8600' : '#666'
        const prefix = v > 0 ? '+' : ''
        return <span style={{ color }}>{prefix}{Number(v).toFixed(2)}%</span>
      },
    },
    {
      title: '技术评分',
      dataIndex: 'tech_score',
      key: 'tech_score',
      responsive: ['sm'],
      render: (score) => score != null
        ? <Tag color={score >= 70 ? 'green' : score >= 40 ? 'gold' : 'red'}>{score}</Tag>
        : '-',
    },
    {
      title: '交易信号',
      dataIndex: 'signall',
      key: 'signall',
      render: (v) => v ? renderSignalTag(v) : '-',
    },
    {
      title: '风险等级',
      dataIndex: 'risk_level',
      key: 'risk_level',
      responsive: ['sm'],
      render: (v) => v ? renderRiskTag(v) : '-',
    },
    {
      title: '分析时间',
      dataIndex: 'timestamp',
      key: 'timestamp',
      responsive: ['lg'],
    },
  ]

  if (loading) {
    return (
      <div style={{ textAlign: 'center', padding: '24px 0' }}>
        <Spin tip="加载历史数据..." />
      </div>
    )
  }

  if (!data || data.length === 0) {
    return (
      <div style={{ textAlign: 'center', padding: '16px 0', color: '#999' }}>
        暂无历史分析数据
      </div>
    )
  }

  return (
    <div style={{ margin: screens.xs ? '0' : '0 48px', background: '#fafafa', borderRadius: 8, padding: '12px 0' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '0 16px 8px', color: '#555', fontSize: 13 }}>
        <HistoryOutlined />
        <span>过去 5 个交易日分析记录</span>
      </div>
      <Table
        dataSource={data}
        columns={columns}
        rowKey="trade_date"
        pagination={false}
        size="small"
        scroll={{ x: 'max-content' }}
        style={{ background: 'transparent' }}
      />
    </div>
  )
}

// ===== 主组件 =====
const Dashboard = () => {
  const [analysisData, setAnalysisData] = useState([])
  const [filteredData, setFilteredData] = useState([])
  const [loading, setLoading] = useState(false)
  const [searchText, setSearchText] = useState('')
  const [isModalVisible, setIsModalVisible] = useState(false)
  const [form] = Form.useForm()
  const screens = useBreakpoint()

  // 历史数据缓存与加载状态
  const [historyCache, setHistoryCache] = useState({})
  const [historyLoading, setHistoryLoading] = useState({})
  const [expandedRowKeys, setExpandedRowKeys] = useState([])
  const [klineStock, setKlineStock] = useState(null)

  useEffect(() => {
    fetchLatestAnalysis()

    const socket = io(SOCKET_IO_URL)

    socket.on('connect', () => {
      console.log('Connected to Socket.IO')
      message.success('已连接到实时数据流')
    })

    socket.on('analysis_update', (data) => {
      console.log('Received real-time analysis update:', data)
      setAnalysisData(data.data)
      setFilteredData(data.data.filter(item =>
        item.stock_code.includes(searchText) || item.stock_name.includes(searchText)
      ))
      message.info('实时分析数据已更新！')
    })

    socket.on('analysis_result', (notification) => {
      console.log('📡 收到后台更新通知:', notification)
      message.success('数据更新')
      fetchLatestAnalysis()
    })

    socket.on('disconnect', () => {
      console.log('Disconnected from Socket.IO')
      message.warning('已断开与实时数据流的连接')
    })

    socket.on('connect_error', (error) => {
      console.error('Socket.IO connection error:', error)
      message.error('实时数据连接失败')
    })

    return () => {
      socket.disconnect()
    }
  }, [])

  const fetchLatestAnalysis = async () => {
    setLoading(true)
    try {
      const response = await getLatestAnalysis()
      setAnalysisData(response.data)
      setFilteredData(response.data.filter(item =>
        item.stock_code.includes(searchText) || item.stock_name.includes(searchText)
      ))
    } catch (error) {
      message.error('获取最新分析数据失败')
      console.error('Error fetching latest analysis:', error)
    } finally {
      setLoading(false)
    }
  }

  const fetchDailyHistory = async (stockCode) => {
    if (historyCache[stockCode]) return // 已缓存，跳过请求
    setHistoryLoading(prev => ({ ...prev, [stockCode]: true }))
    try {
      const res = await getStockDailyAnalysis(stockCode, 5)
      setHistoryCache(prev => ({ ...prev, [stockCode]: res.data }))
    } catch (error) {
      message.error(`获取 ${stockCode} 历史分析失败`)
      console.error('Error fetching daily history:', error)
      // 存入空数组防止重复请求
      setHistoryCache(prev => ({ ...prev, [stockCode]: [] }))
    } finally {
      setHistoryLoading(prev => ({ ...prev, [stockCode]: false }))
    }
  }

  const handleSearch = (value) => {
    setSearchText(value)
    const filtered = analysisData.filter(item =>
      item.stock_code.includes(value) || item.stock_name.includes(value) || (item.sector_names || '').includes(value)
    )
    setFilteredData(filtered)
  }

  const showAddStockModal = () => {
    setIsModalVisible(true)
  }

  const handleAddStock = async (values) => {
    setLoading(true)
    try {
      await addMonitoredStock(values.stock_code, values.stock_name)
      message.success('股票添加成功')
      setIsModalVisible(false)
      form.resetFields()
      fetchLatestAnalysis()
    } catch (error) {
      message.error('添加股票失败')
      console.error('Error adding stock:', error)
    } finally {
      setLoading(false)
    }
  }

  const handleDeleteStock = async (stockCode) => {
    setLoading(true)
    try {
      await deleteMonitoredStock(stockCode)
      message.success('股票删除成功')
      fetchLatestAnalysis()
    } catch (error) {
      message.error('删除股票失败')
      console.error('Error deleting stock:', error)
    } finally {
      setLoading(false)
    }
  }

  const handleModalCancel = () => {
    setIsModalVisible(false)
    form.resetFields()
  }

  const columns = [
    {
      title: '股票代码',
      dataIndex: 'stock_code',
      key: 'stock_code',
      sorter: (a, b) => a.stock_code.localeCompare(b.stock_code),
    },
    {
      title: '股票名称',
      dataIndex: 'stock_name',
      key: 'stock_name',
      sorter: (a, b) => a.stock_name.localeCompare(b.stock_name),
      render: (name, record) => (
        <Tooltip title="查看K线图">
          <span
            style={{ color: '#1677ff', cursor: 'pointer' }}
            onClick={() => setKlineStock(record)}
          >
            <LineChartOutlined style={{ marginRight: 4 }} />{name}
          </span>
        </Tooltip>
      ),
    },
    {
      title: '所属板块',
      dataIndex: 'sector_names',
      key: 'sector_names',
      responsive: ['md'],
      render: (names) => {
        if (!names) return <span style={{ color: '#bbb' }}>-</span>
        return names.split(',').map(n => (
          <Tag key={n} color="geekblue" style={{ marginBottom: 2 }}>{n}</Tag>
        ))
      },
    },
    {
      title: '当前价格',
      dataIndex: 'price',
      key: 'price',
      render: (text) => `¥${text?.toFixed(2)}`,
      sorter: (a, b) => a.price - b.price,
    },
    {
      title: '涨跌幅',
      dataIndex: 'change_pct',
      key: 'change_pct',
      render: (text) => {
        const color = text > 0 ? '#cf1322' : text < 0 ? '#3f8600' : '#666'
        const prefix = text > 0 ? '+' : ''
        return <span style={{ color }}>{prefix}{text?.toFixed(2)}%</span>
      },
      sorter: (a, b) => a.change_pct - b.change_pct,
    },
    {
      title: '技术评分',
      dataIndex: 'tech_score',
      key: 'tech_score',
      responsive: ['md'],
      render: (score) => <Tag color={score >= 70 ? 'green' : score >= 40 ? 'gold' : 'red'}>{score}</Tag>,
      sorter: (a, b) => a.tech_score - b.tech_score,
    },
    {
      title: '交易信号',
      dataIndex: 'signall',
      key: 'signall',
      render: (signal, record) => {
        let color = 'default'
        if (signal === 'STRONG_BUY' || signal === 'BUY') color = 'green'
        else if (signal === 'STRONG_SELL' || signal === 'SELL') color = 'red'
        else if (signal === 'HOLD') color = 'blue'
        const isExpanded = expandedRowKeys.includes(record.stock_code)
        return (
          <Space size={6}>
            <Tag color={color}>{signal}</Tag>
            <Tooltip title="历史分析结果查看">
              <HistoryOutlined
                style={{
                  color: isExpanded ? '#1677ff' : '#91caff',
                  fontSize: 15,
                  cursor: 'pointer',
                  transition: 'color 0.2s',
                }}
                onClick={() => {
                  if (isExpanded) {
                    setExpandedRowKeys(prev => prev.filter(k => k !== record.stock_code))
                  } else {
                    fetchDailyHistory(record.stock_code)
                    setExpandedRowKeys(prev => [...prev, record.stock_code])
                  }
                }}
              />
            </Tooltip>
          </Space>
        )
      },
      sorter: (a, b) => (a.signall || '').localeCompare(b.signall || ''),
    },
    {
      title: '风险等级',
      dataIndex: 'risk_level',
      key: 'risk_level',
      responsive: ['sm'],
      render: (level) => {
        let color = 'default'
        if (level === '高') color = 'red'
        else if (level === '中') color = 'gold'
        else if (level === '低') color = 'green'
        return <Tag color={color}>{level}</Tag>
      },
      sorter: (a, b) => (a.risk_level || '').localeCompare(b.risk_level || ''),
    },
    {
      title: '更新时间',
      dataIndex: 'timestamp',
      key: 'timestamp',
      responsive: ['lg'],
      sorter: (a, b) => new Date(a.timestamp) - new Date(b.timestamp),
    },
    {
      title: '操作',
      key: 'action',
      render: (_, record) => (
        <Space size="middle">
          <Popconfirm
            title="确定要删除这只股票吗?"
            onConfirm={() => handleDeleteStock(record.stock_code)}
            okText="是"
            cancelText="否"
          >
            <Button
              icon={<DeleteOutlined />}
              danger
              size={screens.xs ? 'small' : 'middle'}
            >
              {!screens.xs && '删除'}
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ]

  return (
    <div>
      <Title level={3}>仪表盘 - 实时分析数据</Title>
      <div style={{ marginBottom: 16, display: 'flex', flexWrap: 'wrap', gap: 8, justifyContent: 'space-between' }}>
        <Search
          placeholder="搜索股票代码或名称或所属板块名称"
          allowClear
          enterButton={<Button icon={<SearchOutlined />} />}
          onSearch={handleSearch}
          style={{ width: screens.xs ? '100%' : 300 }}
        />
        <Button
          type="primary"
          icon={<PlusOutlined />}
          onClick={showAddStockModal}
          style={screens.xs ? { width: '100%' } : {}}
        >
          添加股票
        </Button>
      </div>
      <Table
        columns={columns}
        dataSource={filteredData}
        rowKey="stock_code"
        loading={loading}
        scroll={{ x: 'max-content' }}
        expandable={{
          showExpandColumn: false,
          expandedRowKeys,
          expandedRowRender: (record) => (
            <HistorySubTable
              data={historyCache[record.stock_code]}
              loading={!!historyLoading[record.stock_code]}
            />
          ),
        }}
        pagination={{
          pageSizeOptions: ['10', '20', '50'],
          showSizeChanger: true,
          showTotal: (total) => `共 ${total} 条`,
        }}
      />

      <Modal
        open={!!klineStock}
        onCancel={() => setKlineStock(null)}
        footer={null}
        width={860}
        destroyOnClose
      >
        {klineStock && (
          <KlineChart stockCode={klineStock.stock_code} stockName={klineStock.stock_name} />
        )}
      </Modal>

      <Modal
        title="添加新股票"
        open={isModalVisible}
        onCancel={handleModalCancel}
        footer={null}
      >
        <Form
          form={form}
          name="add_stock"
          onFinish={handleAddStock}
          layout="vertical"
        >
          <Form.Item
            name="stock_code"
            label="股票代码"
            rules={[{ required: true, message: '请输入股票代码!' }]}
          >
            <Input placeholder="例如: 600000" />
          </Form.Item>
          <Form.Item
            name="stock_name"
            label="股票名称"
            rules={[{ required: true, message: '请输入股票名称!' }]}
          >
            <Input placeholder="例如: 浦发银行" />
          </Form.Item>
          <Form.Item>
            <Button type="primary" htmlType="submit" loading={loading}>
              提交
            </Button>
            <Button htmlType="button" onClick={handleModalCancel} style={{ marginLeft: 8 }}>
              取消
            </Button>
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}

export default Dashboard
