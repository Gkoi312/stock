import React, { useState, useEffect } from 'react'
import { Table, Button, Space, Form, Input, Popconfirm, message, Typography } from 'antd'
import { PlusOutlined, DeleteOutlined, ExclamationCircleOutlined } from '@ant-design/icons'
import { getMonitoredStocks, addMonitoredStock, deleteMonitoredStock } from '../services/api'

const { Title } = Typography

const StockManagement = () => {
  const [stocks, setStocks] = useState([])
  const [loading, setLoading] = useState(false)
  const [form] = Form.useForm()

  useEffect(() => {
    fetchStocks()
  }, [])

  const fetchStocks = async () => {
    setLoading(true)
    try {
      const response = await getMonitoredStocks()
      setStocks(response.data)
    } catch (error) {
      message.error('获取股票列表失败')
      console.error('Error fetching stocks:', error)
    } finally {
      setLoading(false)
    }
  }

  const onAddStock = async (values) => {
    setLoading(true)
    try {
      await addMonitoredStock(values.stockCode, values.stockName)
      message.success('股票添加成功')
      form.resetFields()
      fetchStocks() // 重新获取股票列表
    } catch (error) {
      message.error(error.response?.data?.msg || '添加股票失败')
      console.error('Error adding stock:', error)
    } finally {
      setLoading(false)
    }
  }

  const onDeleteStock = async (stockCode) => {
    setLoading(true)
    try {
      await deleteMonitoredStock(stockCode)
      message.success('股票已从监控列表中移除')
      fetchStocks() // 重新获取股票列表
    } catch (error) {
      message.error(error.response?.data?.msg || '移除股票失败')
      console.error('Error deleting stock:', error)
    } finally {
      setLoading(false)
    }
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
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      render: (status) => (status === 'active' ? '监控中' : '已停止'),
    },
    {
      title: '更新时间',
      dataIndex: 'updated_at',
      key: 'updated_at',
      sorter: (a, b) => new Date(a.updated_at) - new Date(b.updated_at),
    },
    {
      title: '操作',
      key: 'action',
      render: (_, record) => (
        <Space size="middle">
          <Popconfirm
            title="确定要移除这只股票吗？"
            icon={<ExclamationCircleOutlined style={{ color: 'red' }} />}
            onConfirm={() => onDeleteStock(record.stock_code)}
            okText="是"
            cancelText="否"
            disabled={record.status === 'inactive'} // 如果已是inactive，则禁用删除
          >
            <Button danger icon={<DeleteOutlined />} disabled={record.status === 'inactive'}>
              移除
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ]

  return (
    <div>
      <Title level={3}>股票管理</Title>
      <Card style={{ marginBottom: 20 }}>
        <Form form={form} layout="inline" onFinish={onAddStock}>
          <Form.Item
            name="stockCode"
            rules={[{ required: true, message: '请输入股票代码' }]}
          >
            <Input placeholder="股票代码 (e.g., 600000)" />
          </Form.Item>
          <Form.Item
            name="stockName"
          >
            <Input placeholder="股票名称 (可选)" />
          </Form.Item>
          <Form.Item>
            <Button type="primary" htmlType="submit" loading={loading} icon={<PlusOutlined />}>
              添加股票
            </Button>
          </Form.Item>
        </Form>
      </Card>

      <Table
        columns={columns}
        dataSource={stocks}
        rowKey="stock_code"
        loading={loading}
        pagination={{
          pageSizeOptions: ['10', '20', '50'],
          showSizeChanger: true,
          showTotal: (total) => `共 ${total} 条`,
        }}
      />
    </div>
  )
}

export default StockManagement
