import React, { useState, useEffect } from 'react'
import { Button, Card, Form, Input, InputNumber, Table, Popconfirm, message, Modal, Select } from 'antd'
import { PlusOutlined, DeleteOutlined, EditOutlined } from '@ant-design/icons'

const API = import.meta.env.VITE_API_BASE_URL || 'http://localhost:5000/api'

export default function PortfolioPage() {
  const [portfolios, setPortfolios] = useState([])
  const [selectedAccount, setSelectedAccount] = useState(null)
  const [newAccountModal, setNewAccountModal] = useState(false)
  const [holdingModal, setHoldingModal] = useState(false)
  const [fundsModal, setFundsModal] = useState(false)
  const [form] = Form.useForm()
  const [holdingForm] = Form.useForm()
  const [fundsForm] = Form.useForm()
  const token = localStorage.getItem('token')
  const headers = { 'Content-Type': 'application/json', 'x-access-token': token }

  useEffect(() => { loadPortfolios() }, [])

  async function loadPortfolios() {
    try {
      const res = await fetch(`${API}/portfolio`, { headers })
      const data = await res.json()
      const list = Array.isArray(data) ? data : []
      setPortfolios(list)
      if (list.length > 0 && !selectedAccount) setSelectedAccount(list[0].account_id)
    } catch (e) {
      message.error('加载账户失败')
    }
  }

  const currentPortfolio = portfolios.find(p => p.account_id === selectedAccount)

  async function createAccount(values) {
    await fetch(`${API}/portfolio`, {
      method: 'POST', headers,
      body: JSON.stringify(values),
    })
    message.success('账户创建成功')
    setNewAccountModal(false)
    form.resetFields()
    loadPortfolios()
  }

  async function updateFunds(values) {
    await fetch(`${API}/portfolio/${selectedAccount}/funds`, {
      method: 'PUT', headers,
      body: JSON.stringify(values),
    })
    message.success('资金更新成功')
    setFundsModal(false)
    loadPortfolios()
  }

  async function upsertHolding(values) {
    await fetch(`${API}/portfolio/${selectedAccount}/holdings`, {
      method: 'POST', headers,
      body: JSON.stringify(values),
    })
    message.success('持仓保存成功')
    setHoldingModal(false)
    holdingForm.resetFields()
    loadPortfolios()
  }

  async function deleteHolding(stock_code) {
    await fetch(`${API}/portfolio/${selectedAccount}/holdings/${stock_code}`, {
      method: 'DELETE', headers,
    })
    message.success('已删除')
    loadPortfolios()
  }

  const holdingColumns = [
    { title: '股票代码', dataIndex: 'stock_code', width: 100 },
    { title: '股票名称', dataIndex: 'stock_name', width: 120 },
    { title: '成本价', dataIndex: 'cost_price', width: 100, render: v => `¥${v}` },
    { title: '持股数量', dataIndex: 'quantity', width: 100 },
    { title: '建仓日期', dataIndex: 'purchase_date', width: 120 },
    {
      title: 'T+1状态', dataIndex: 'is_tradable', width: 100,
      render: v => v
        ? <span style={{ color: '#52c41a' }}>✅ 可交易</span>
        : <span style={{ color: '#ff4d4f' }}>⛔ 今日不可卖</span>
    },
    {
      title: '操作', width: 80,
      render: (_, row) => (
        <Popconfirm title="确认删除？" onConfirm={() => deleteHolding(row.stock_code)}>
          <Button type="link" danger icon={<DeleteOutlined />} size="small" />
        </Popconfirm>
      ),
    },
  ]

  return (
    <div style={{ padding: 24 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 16 }}>
        <span style={{ fontWeight: 600, fontSize: 16 }}>持仓管理</span>
        <Select
          style={{ width: 180 }}
          placeholder="选择账户"
          value={selectedAccount}
          onChange={setSelectedAccount}
          options={portfolios.map(p => ({ value: p.account_id, label: p.account_name }))}
        />
        <Button icon={<PlusOutlined />} onClick={() => setNewAccountModal(true)}>新建账户</Button>
      </div>

      {currentPortfolio && (
        <Card
          title={`账户：${currentPortfolio.account_name}`}
          extra={
            <div style={{ display: 'flex', gap: 8 }}>
              <Button size="small" icon={<EditOutlined />} onClick={() => {
                fundsForm.setFieldsValue({ available_funds: currentPortfolio.available_funds })
                setFundsModal(true)
              }}>
                可用资金：¥{currentPortfolio.available_funds?.toLocaleString()}
              </Button>
              <Button size="small" type="primary" icon={<PlusOutlined />} onClick={() => setHoldingModal(true)}>
                添加持仓
              </Button>
            </div>
          }
        >
          <Table
            dataSource={currentPortfolio.holdings}
            columns={holdingColumns}
            rowKey="stock_code"
            size="small"
            pagination={false}
          />
        </Card>
      )}

      {/* 新建账户 */}
      <Modal title="新建股票账户" open={newAccountModal} onCancel={() => setNewAccountModal(false)} footer={null}>
        <Form form={form} onFinish={createAccount} layout="vertical">
          <Form.Item name="account_name" label="账户名称" rules={[{ required: true }]}>
            <Input placeholder="如：招商证券主账户" />
          </Form.Item>
          <Form.Item name="available_funds" label="可用资金（元）" rules={[{ required: true }]}>
            <InputNumber style={{ width: '100%' }} min={0} placeholder="50000" />
          </Form.Item>
          <Button type="primary" htmlType="submit" block>创建</Button>
        </Form>
      </Modal>

      {/* 更新资金 */}
      <Modal title="更新可用资金" open={fundsModal} onCancel={() => setFundsModal(false)} footer={null}>
        <Form form={fundsForm} onFinish={updateFunds} layout="vertical">
          <Form.Item name="available_funds" label="可用资金（元）" rules={[{ required: true }]}>
            <InputNumber style={{ width: '100%' }} min={0} />
          </Form.Item>
          <Button type="primary" htmlType="submit" block>更新</Button>
        </Form>
      </Modal>

      {/* 添加持仓 */}
      <Modal title="添加 / 更新持仓" open={holdingModal} onCancel={() => setHoldingModal(false)} footer={null}>
        <Form form={holdingForm} onFinish={upsertHolding} layout="vertical">
          <Form.Item name="stock_code" label="股票代码" rules={[{ required: true, pattern: /^\d{6}$/, message: '请输入6位股票代码' }]}>
            <Input maxLength={6} placeholder="000001" />
          </Form.Item>
          <Form.Item name="stock_name" label="股票名称" rules={[{ required: true }]}>
            <Input placeholder="平安银行" />
          </Form.Item>
          <Form.Item name="cost_price" label="成本价（元）" rules={[{ required: true }]}>
            <InputNumber style={{ width: '100%' }} min={0.01} step={0.01} />
          </Form.Item>
          <Form.Item name="quantity" label="持股数量（股）" rules={[{ required: true }]}>
            <InputNumber style={{ width: '100%' }} min={100} step={100} />
          </Form.Item>
          <Form.Item name="purchase_date" label="建仓日期" rules={[{ required: true, pattern: /^\d{4}-\d{2}-\d{2}$/, message: '格式：YYYY-MM-DD' }]}>
            <Input placeholder="2025-01-01" maxLength={10} />
          </Form.Item>
          <Button type="primary" htmlType="submit" block>保存</Button>
        </Form>
      </Modal>
    </div>
  )
}
