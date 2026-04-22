import React, { useState, useEffect, useMemo } from 'react'
import { Table, Button, Space, Form, Input, Popconfirm, message, Typography, Card, Grid, Tag, Modal } from 'antd'
import { PlusOutlined, DeleteOutlined, ExclamationCircleOutlined, EditOutlined, SearchOutlined } from '@ant-design/icons'
import { getMonitoredStocks, addMonitoredStock, deleteMonitoredStock, updateStockSector } from '../services/api'

const { Title } = Typography
const { useBreakpoint } = Grid

const StockManagement = () => {
  const [stocks, setStocks] = useState([])
  const [loading, setLoading] = useState(false)
  const [searchText, setSearchText] = useState('')

  const filteredStocks = useMemo(() => {
    const v = searchText.trim()
    if (!v) return stocks
    return stocks.filter(s =>
      (s.stock_code || '').includes(v) || (s.stock_name || '').includes(v)
    )
  }, [stocks, searchText])
  const [form] = Form.useForm()
  const screens = useBreakpoint()

  // 编辑板块弹窗状态
  const [sectorModal, setSectorModal] = useState({ open: false, record: null })
  const [sectorInput, setSectorInput] = useState('')
  const [sectorLoading, setSectorLoading] = useState(false)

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
      fetchStocks()
    } catch (error) {
      message.error(error.response?.data?.msg || '添加股票失败')
    } finally {
      setLoading(false)
    }
  }

  const onDeleteStock = async (stockCode) => {
    setLoading(true)
    try {
      await deleteMonitoredStock(stockCode)
      message.success('股票已从监控列表中移除')
      fetchStocks()
    } catch (error) {
      message.error(error.response?.data?.msg || '移除股票失败')
    } finally {
      setLoading(false)
    }
  }

  const openSectorModal = (record) => {
    setSectorModal({ open: true, record })
    setSectorInput(record.sector_names || '')
  }

  const onSectorSave = async () => {
    if (!sectorModal.record) return
    setSectorLoading(true)
    try {
      await updateStockSector(sectorModal.record.stock_code, sectorInput.trim())
      message.success('板块更新成功')
      setSectorModal({ open: false, record: null })
      fetchStocks()
    } catch (error) {
      message.error(error.response?.data?.msg || '板块更新失败')
    } finally {
      setSectorLoading(false)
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
      title: '所属板块',
      dataIndex: 'sector_names',
      key: 'sector_names',
      render: (names, record) => (
        <Space size={4} wrap>
          {names
            ? names.split(',').map(n => <Tag key={n} color="geekblue">{n}</Tag>)
            : <span style={{ color: '#bbb' }}>未设置</span>}
          <Button
            type="link"
            size="small"
            icon={<EditOutlined />}
            onClick={() => openSectorModal(record)}
            style={{ padding: 0 }}
          />
        </Space>
      ),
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
      responsive: ['md'],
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
            disabled={record.status === 'inactive'}
          >
            <Button
              danger
              icon={<DeleteOutlined />}
              disabled={record.status === 'inactive'}
              size={screens.xs ? 'small' : 'middle'}
            >
              {!screens.xs && '移除'}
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
        <Form
          form={form}
          layout={screens.xs ? 'vertical' : 'inline'}
          onFinish={onAddStock}
        >
          <Form.Item
            name="stockCode"
            rules={[{ required: true, message: '请输入股票代码' }]}
            style={screens.xs ? { marginBottom: 12 } : {}}
          >
            <Input placeholder="股票代码 (e.g., 600000)" />
          </Form.Item>
          <Form.Item
            name="stockName"
            style={screens.xs ? { marginBottom: 12 } : {}}
          >
            <Input placeholder="股票名称 (可选)" />
          </Form.Item>
          <Form.Item style={screens.xs ? { marginBottom: 0 } : {}}>
            <Button
              type="primary"
              htmlType="submit"
              loading={loading}
              icon={<PlusOutlined />}
              block={screens.xs}
            >
              添加股票
            </Button>
          </Form.Item>
        </Form>
      </Card>

      <div style={{ marginBottom: 12 }}>
        <Input.Search
          placeholder="按股票代码或名称搜索"
          allowClear
          value={searchText}
          onChange={e => setSearchText(e.target.value)}
          onSearch={v => setSearchText(v)}
          style={{ width: screens.xs ? '100%' : 280 }}
        />
      </div>

      <Table
        columns={columns}
        dataSource={filteredStocks}
        rowKey="stock_code"
        loading={loading}
        scroll={{ x: 'max-content' }}
        pagination={{
          pageSizeOptions: ['10', '20', '50'],
          showSizeChanger: true,
          showTotal: (total) => `共 ${total} 条`,
        }}
      />

      <Modal
        title={`编辑板块 — ${sectorModal.record?.stock_name || ''} (${sectorModal.record?.stock_code || ''})`}
        open={sectorModal.open}
        onOk={onSectorSave}
        onCancel={() => setSectorModal({ open: false, record: null })}
        confirmLoading={sectorLoading}
        okText="保存"
        cancelText="取消"
      >
        <Input
          placeholder="输入板块名称，如：银行、新能源、半导体"
          value={sectorInput}
          onChange={e => setSectorInput(e.target.value)}
          onPressEnter={onSectorSave}
        />
      </Modal>
    </div>
  )
}

export default StockManagement
