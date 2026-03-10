import React, { useState, useEffect } from 'react'
import { Table, Tag, Space, message, Typography, Input, Button, Modal, Form, Popconfirm } from 'antd'
import { PlusOutlined, DeleteOutlined, SearchOutlined } from '@ant-design/icons'
import { getLatestAnalysis, addMonitoredStock, deleteMonitoredStock } from '../services/api'
import { io } from 'socket.io-client'

const { Title } = Typography
const { Search } = Input
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://8.130.20.115:5000/api'
const SOCKET_IO_URL = API_BASE_URL.replace('/api', '')

const Dashboard = () => {
  const [analysisData, setAnalysisData] = useState([])
  const [filteredData, setFilteredData] = useState([])
  const [loading, setLoading] = useState(false)
  const [searchText, setSearchText] = useState('')
  const [isModalVisible, setIsModalVisible] = useState(false)
  const [form] = Form.useForm()

  useEffect(() => {
    fetchLatestAnalysis()

    const socket = io(SOCKET_IO_URL)

    socket.on('connect', () => {
      console.log('Connected to Socket.IO')
      message.success('已连接到实时数据流')
    })

    socket.on('analysis_update', (data) => {
      console.log('Received real-time analysis update:', data);
      setAnalysisData(data.data);
      setFilteredData(data.data.filter(item =>
        item.stock_code.includes(searchText) || item.stock_name.includes(searchText)
      ));
      message.info('实时分析数据已更新！');
    });

    // 3. 修正事件名: 必须和后端一致 ('analysis_result')
    socket.on('analysis_result', (notification) => {
      console.log('📡 收到后台更新通知:', notification);
      message.success('数据更新');
      
      // 4. 关键修改: 收到通知后，主动去拉取最新的 API 数据
      // 而不是直接使用 socket 发来的简单通知消息
      fetchLatestAnalysis(); 
    });

    socket.on('disconnect', () => {
      console.log('Disconnected from Socket.IO')
      message.warning('已断开与实时数据流的连接');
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

  const handleSearch = (value) => {
    setSearchText(value)
    const filtered = analysisData.filter(item =>
      item.stock_code.includes(value) || item.stock_name.includes(value)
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
      fetchLatestAnalysis() // Refresh data after adding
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
      fetchLatestAnalysis() // Refresh data after deleting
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
        const color = text > 0 ? 'green' : text < 0 ? 'red' : 'default'
        return <span style={{ color }}>{text?.toFixed(2)}%</span>
      },
      sorter: (a, b) => a.change_pct - b.change_pct,
    },
    {
      title: '技术评分',
      dataIndex: 'tech_score',
      key: 'tech_score',
      render: (score) => <Tag color={score >= 70 ? 'green' : score >= 40 ? 'gold' : 'red'}>{score}</Tag>,
      sorter: (a, b) => a.tech_score - b.tech_score,
    },
    {
      title: '交易信号',
      dataIndex: 'signall',
      key: 'signall',
      render: (signal) => {
        let color = 'default'
        if (signal === 'STRONG_BUY' || signal === 'BUY') {
          color = 'green'
        } else if (signal === 'STRONG_SELL' || signal === 'SELL') {
          color = 'red'
        } else if (signal === 'HOLD') {
          color = 'blue'
        }
        return <Tag color={color}>{signal}</Tag>
      },
      sorter: (a, b) => a.signall.localeCompare(b.signall),
    },
    {
      title: '风险等级',
      dataIndex: 'risk_level',
      key: 'risk_level',
      render: (level) => {
        let color = 'default'
        if (level === '高') {
          color = 'red'
        } else if (level === '中') {
          color = 'gold'
        } else if (level === '低') {
          color = 'green'
        }
        return <Tag color={color}>{level}</Tag>
      },
      sorter: (a, b) => a.risk_level.localeCompare(b.risk_level),
    },
    {
      title: '更新时间',
      dataIndex: 'timestamp',
      key: 'timestamp',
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
            <Button icon={<DeleteOutlined />} danger>删除</Button>
          </Popconfirm>
        </Space>
      ),
    },
  ]

  return (
    <div>
      <Title level={3}>仪表盘 - 实时分析数据</Title>
      <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'space-between' }}>
        <Search
          placeholder="搜索股票代码或名称"
          allowClear
          enterButton={<Button icon={<SearchOutlined />} />}
          onSearch={handleSearch}
          style={{ width: 300 }}
        />
        <Button type="primary" icon={<PlusOutlined />} onClick={showAddStockModal}>
          添加股票
        </Button>
      </div>
      <Table
        columns={columns}
        dataSource={filteredData}
        rowKey="stock_code"
        loading={loading}
        pagination={{
          pageSizeOptions: ['10', '20', '50'],
          showSizeChanger: true,
          showTotal: (total) => `共 ${total} 条`,
        }}
      />

      <Modal
        title="添加新股票"
        visible={isModalVisible}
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
