import React, { useState, useEffect, useMemo } from 'react'
import { Table, Button, Space, Form, Input, Popconfirm, message, Typography, Card, Grid, Tag, Modal, Select, Divider } from 'antd'
import { PlusOutlined, DeleteOutlined, ExclamationCircleOutlined, EditOutlined, SearchOutlined } from '@ant-design/icons'
import { getMonitoredStocks, addMonitoredStock, deleteMonitoredStock, updateStockSector, getAllSectors } from '../services/api'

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
  const [selectedSectors, setSelectedSectors] = useState([])
  const [sectorOptions, setSectorOptions] = useState([])
  const [sectorLoading, setSectorLoading] = useState(false)
  const [newSectorName, setNewSectorName] = useState('')
  const [sectorSearch, setSectorSearch] = useState('')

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

  const openSectorModal = async (record) => {
    setSectorModal({ open: true, record })
    // 预选当前已有板块
    const current = record.sector_names
      ? record.sector_names.split(',').map(s => s.trim()).filter(Boolean)
      : []
    setSelectedSectors(current)
    // 拉取全量板块列表，value 用 sector_num，label 显示 sector_name
    try {
      const res = await getAllSectors()
      const opts = res.data.map(s => ({ label: s.sector_name, value: s.sector_num, name: s.sector_name }))
      setSectorOptions(opts)
      // 预选：把当前 sector_name 换成对应的 sector_num
      const nameToNum = Object.fromEntries(opts.map(o => [o.name, o.value]))
      const currentNums = current.map(n => nameToNum[n]).filter(Boolean)
      setSelectedSectors(currentNums)
    } catch {
      message.error('获取板块列表失败')
    }
  }

  const onSectorSave = async () => {
    if (!sectorModal.record) return
    setSectorLoading(true)
    try {
      // 把选中的 num 映射成 [{sector_num, sector_name}] 发给后端
      const numToOption = Object.fromEntries(sectorOptions.map(o => [o.value, o]))
      const payload = selectedSectors.map(num => ({
        sector_num: num,
        sector_name: numToOption[num]?.name ?? String(num),
      }))
      await updateStockSector(sectorModal.record.stock_code, payload)
      message.success('板块更新成功')
      setSectorModal({ open: false, record: null })
      setSectorSearch('')
      fetchStocks()
    } catch (error) {
      message.error(error.response?.data?.msg || '板块更新失败')
    } finally {
      setSectorLoading(false)
    }
  }

  const handleAddNewSector = () => {
    const name = newSectorName.trim()
    if (!name) return
    const existOpt = sectorOptions.find(o => o.name === name)
    let id
    if (existOpt) {
      id = existOpt.value
    } else {
      id = -(Date.now())
      setSectorOptions(prev => [...prev, { label: name, value: id, name }])
    }
    if (!selectedSectors.includes(id)) {
      setSelectedSectors(prev => [...prev, id])
    }
    setNewSectorName('')
    setSectorSearch('')  // 清空搜索，确保新板块能正常显示为 tag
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
        onCancel={() => { setSectorModal({ open: false, record: null }); setSectorSearch('') }}
        confirmLoading={sectorLoading}
        okText="保存"
        cancelText="取消"
      >
        <Select
          mode="multiple"
          allowClear
          style={{ width: '100%' }}
          placeholder="请选择板块"
          value={selectedSectors}
          onChange={setSelectedSectors}
          options={sectorOptions.filter(o =>
            o.label.toLowerCase().includes(sectorSearch.toLowerCase())
          )}
          dropdownRender={(menu) => (
            <>
              <div style={{ padding: '6px 8px' }}>
                <Input
                  prefix={<SearchOutlined style={{ color: '#bbb' }} />}
                  placeholder="搜索板块"
                  value={sectorSearch}
                  onChange={e => setSectorSearch(e.target.value)}
                  allowClear
                  onMouseDown={e => e.stopPropagation()}
                  onKeyDown={e => e.stopPropagation()}
                />
              </div>
              <Divider style={{ margin: '4px 0' }} />
              {menu}
              <Divider style={{ margin: '4px 0' }} />
              <div style={{ padding: '4px 8px', display: 'flex', gap: 6, alignItems: 'center' }}>
                <Input
                  size="small"
                  placeholder="没有合适板块？输入新板块名"
                  value={newSectorName}
                  onChange={e => setNewSectorName(e.target.value)}
                  onPressEnter={handleAddNewSector}
                  onMouseDown={e => e.stopPropagation()}
                  onKeyDown={e => e.stopPropagation()}
                  style={{ flex: 1 }}
                />
                <Button
                  size="small"
                  type="link"
                  icon={<PlusOutlined />}
                  onClick={handleAddNewSector}
                  onMouseDown={e => e.stopPropagation()}
                  disabled={!newSectorName.trim()}
                >
                  添加
                </Button>
              </div>
            </>
          )}
        />
      </Modal>
    </div>
  )
}

export default StockManagement
