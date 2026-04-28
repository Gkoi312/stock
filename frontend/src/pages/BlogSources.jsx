import React, { useState, useEffect } from 'react'
import {
  Table, Button, Space, Form, Input, Select, Modal, Drawer,
  Popconfirm, Switch, message, Typography, Tabs, Tag, Grid
} from 'antd'
import { PlusOutlined, EditOutlined, DeleteOutlined, ReadOutlined } from '@ant-design/icons'
import ReactMarkdown from 'react-markdown'
import {
  getBlogSources, addBlogSource, updateBlogSource,
  deleteBlogSource, getBlogPosts
} from '../services/api'

const { Title } = Typography
const { Option } = Select
const { useBreakpoint } = Grid

const PLATFORMS = ['知乎', '抖音', '小红书', '微博', '微信公众号', '其他']

const BlogSources = () => {
  const [sources, setSources] = useState([])
  const [posts, setPosts] = useState([])
  const [loadingSources, setLoadingSources] = useState(false)
  const [selectedPost, setSelectedPost] = useState(null)
  const [loadingPosts, setLoadingPosts] = useState(false)
  const [modalOpen, setModalOpen] = useState(false)
  const [editingSource, setEditingSource] = useState(null)
  const [form] = Form.useForm()
  const screens = useBreakpoint()

  useEffect(() => {
    fetchSources()
    fetchPosts()
  }, [])

  const fetchSources = async () => {
    setLoadingSources(true)
    try {
      const res = await getBlogSources()
      setSources(res.data)
    } catch {
      message.error('获取博主列表失败')
    } finally {
      setLoadingSources(false)
    }
  }

  const fetchPosts = async () => {
    setLoadingPosts(true)
    try {
      const res = await getBlogPosts(50)
      setPosts(res.data)
    } catch {
      message.error('获取博文列表失败')
    } finally {
      setLoadingPosts(false)
    }
  }

  const openAddModal = () => {
    setEditingSource(null)
    form.resetFields()
    setModalOpen(true)
  }

  const openEditModal = (record) => {
    setEditingSource(record)
    form.setFieldsValue({
      name: record.name,
      url: record.url,
      platform: record.platform,
    })
    setModalOpen(true)
  }

  const handleSubmit = async () => {
    try {
      const values = await form.validateFields()
      if (editingSource) {
        await updateBlogSource(editingSource.id, {
          ...values,
          is_active: editingSource.is_active,
        })
        message.success('更新成功')
      } else {
        await addBlogSource(values.name, values.url, values.platform)
        message.success('添加成功')
      }
      setModalOpen(false)
      fetchSources()
    } catch (err) {
      if (err?.errorFields) return
      message.error('操作失败')
    }
  }

  const handleToggleActive = async (record, checked) => {
    try {
      await updateBlogSource(record.id, {
        name: record.name,
        url: record.url,
        platform: record.platform,
        is_active: checked ? 1 : 0,
      })
      message.success(checked ? '已启用' : '已禁用')
      fetchSources()
    } catch {
      message.error('操作失败')
    }
  }

  const handleDelete = async (id) => {
    try {
      await deleteBlogSource(id)
      message.success('删除成功')
      fetchSources()
    } catch {
      message.error('删除失败')
    }
  }

  const sourceColumns = [
    { title: '博主名称', dataIndex: 'name', key: 'name', width: 140 },
    {
      title: '平台',
      dataIndex: 'platform',
      key: 'platform',
      width: 100,
      render: (v) => <Tag color="blue">{v}</Tag>,
    },
    {
      title: 'RSSHub URL',
      dataIndex: 'url',
      key: 'url',
      ellipsis: true,
      responsive: ['md'],
      render: (v) => <a href={v} target="_blank" rel="noreferrer">{v}</a>,
    },
    {
      title: '启用',
      dataIndex: 'is_active',
      key: 'is_active',
      width: 80,
      render: (v, record) => (
        <Switch
          checked={!!v}
          onChange={(checked) => handleToggleActive(record, checked)}
        />
      ),
    },
    {
      title: '添加时间',
      dataIndex: 'created_at',
      key: 'created_at',
      width: 160,
      responsive: ['lg'],
    },
    {
      title: '操作',
      key: 'action',
      width: 120,
      render: (_, record) => (
        <Space>
          <Button
            size="small"
            icon={<EditOutlined />}
            onClick={() => openEditModal(record)}
          />
          <Popconfirm
            title="确认删除该博主及其所有博文？"
            onConfirm={() => handleDelete(record.id)}
            okText="删除"
            cancelText="取消"
          >
            <Button size="small" danger icon={<DeleteOutlined />} />
          </Popconfirm>
        </Space>
      ),
    },
  ]

  const postColumns = [
    { title: '博主', dataIndex: 'name', key: 'name', width: 120 },
    {
      title: '平台',
      dataIndex: 'platform',
      key: 'platform',
      width: 90,
      responsive: ['sm'],
      render: (v) => <Tag color="blue">{v}</Tag>,
    },
    {
      title: '原文摘要',
      dataIndex: 'content',
      key: 'content',
      ellipsis: true,
      render: (v) => v?.slice(0, 80) + (v?.length > 80 ? '...' : ''),
    },
    {
      title: 'AI 操作指南',
      dataIndex: 'ai_content',
      key: 'ai_content',
      ellipsis: true,
      responsive: ['md'],
      render: (v) => v
        ? <span style={{ color: '#1677ff' }}>{v.slice(0, 100)}...</span>
        : <Tag color="orange">待分析</Tag>,
    },
    {
      title: '博文时间',
      dataIndex: 'post_date',
      key: 'post_date',
      width: 160,
      responsive: ['lg'],
    },
    {
      title: '抓取时间',
      dataIndex: 'fetched_at',
      key: 'fetched_at',
      width: 160,
      responsive: ['xl'],
    },
  ]

  const tabItems = [
    {
      key: '1',
      label: '博主管理',
      children: (
        <>
          <Button
            type="primary"
            icon={<PlusOutlined />}
            onClick={openAddModal}
            style={{ marginBottom: 16 }}
          >
            添加博主
          </Button>
          <Table
            rowKey="id"
            dataSource={sources}
            columns={sourceColumns}
            loading={loadingSources}
            scroll={{ x: 'max-content' }}
            pagination={{ pageSize: 10 }}
          />
        </>
      ),
    },
    {
      key: '2',
      label: '博文 & AI 分析',
      children: (
        <>
          <Button
            onClick={fetchPosts}
            style={{ marginBottom: 16 }}
            icon={<ReadOutlined />}
          >
            刷新
          </Button>
          <Table
            rowKey="id"
            dataSource={posts}
            columns={postColumns}
            loading={loadingPosts}
            scroll={{ x: 'max-content' }}
            pagination={{ pageSize: 10 }}
            onRow={(record) => ({ onClick: () => setSelectedPost(record), style: { cursor: 'pointer' } })}
          />
        </>
      ),
    },
  ]

  return (
    <div>
      <Title level={4} style={{ marginBottom: 16 }}>金融博主监控</Title>
      <Tabs defaultActiveKey="1" items={tabItems} />

      <Drawer
        title={selectedPost ? `${selectedPost.name}（${selectedPost.platform}）` : ''}
        open={!!selectedPost}
        onClose={() => setSelectedPost(null)}
        width={screens.xs ? '100vw' : '80vw'}
        styles={{ body: { padding: '16px 24px' } }}
      >
        {selectedPost && (
          <>
            <div style={{ color: '#888', fontSize: 12, marginBottom: 12 }}>
              博文时间：{selectedPost.post_date} &nbsp;|&nbsp; 抓取时间：{selectedPost.fetched_at}
            </div>
            <div style={{
              display: 'flex',
              flexDirection: screens.md ? 'row' : 'column',
              gap: 16,
              height: screens.md ? 'calc(100vh - 120px)' : 'auto',
            }}>
              <div style={{ flex: 1, display: 'flex', flexDirection: 'column', minWidth: 0 }}>
                <div style={{ fontWeight: 600, marginBottom: 8, color: '#333' }}>原文内容</div>
                <div style={{
                  flex: 1,
                  overflowY: 'auto',
                  padding: 16,
                  background: '#fafafa',
                  borderRadius: 8,
                  border: '1px solid #eee',
                  whiteSpace: 'pre-wrap',
                  lineHeight: 1.8,
                  fontSize: 14,
                  maxHeight: screens.md ? 'none' : '40vh',
                }}>
                  {selectedPost.content || '暂无内容'}
                </div>
              </div>
              {screens.md && <div style={{ width: 1, background: '#eee', flexShrink: 0 }} />}
              <div style={{ flex: 1, display: 'flex', flexDirection: 'column', minWidth: 0 }}>
                <div style={{ fontWeight: 600, marginBottom: 8, color: '#1677ff' }}>AI 操作指南</div>
                {selectedPost.ai_content
                  ? (
                    <div style={{
                      flex: 1,
                      overflowY: 'auto',
                      padding: 16,
                      background: '#f0f8ff',
                      borderRadius: 8,
                      border: '1px solid #bae0ff',
                      lineHeight: 1.8,
                      fontSize: 14,
                      color: '#333',
                      maxHeight: screens.md ? 'none' : '40vh',
                    }}>
                      <ReactMarkdown
                        components={{
                          h1: ({ children }) => <h1 style={{ fontSize: 18, margin: '12px 0 6px' }}>{children}</h1>,
                          h2: ({ children }) => <h2 style={{ fontSize: 16, margin: '10px 0 4px' }}>{children}</h2>,
                          h3: ({ children }) => <h3 style={{ fontSize: 14, margin: '8px 0 4px' }}>{children}</h3>,
                          p: ({ children }) => <p style={{ margin: '4px 0' }}>{children}</p>,
                          strong: ({ children }) => <strong style={{ color: '#1677ff' }}>{children}</strong>,
                          table: ({ children }) => <table style={{ borderCollapse: 'collapse', width: '100%', margin: '8px 0' }}>{children}</table>,
                          th: ({ children }) => <th style={{ border: '1px solid #bae0ff', padding: '4px 8px', background: '#e6f4ff' }}>{children}</th>,
                          td: ({ children }) => <td style={{ border: '1px solid #bae0ff', padding: '4px 8px' }}>{children}</td>,
                          ul: ({ children }) => <ul style={{ paddingLeft: 20, margin: '4px 0' }}>{children}</ul>,
                          ol: ({ children }) => <ol style={{ paddingLeft: 20, margin: '4px 0' }}>{children}</ol>,
                          li: ({ children }) => <li style={{ margin: '2px 0' }}>{children}</li>,
                          code: ({ children }) => <code style={{ background: '#e6f4ff', padding: '1px 4px', borderRadius: 3, fontSize: 12 }}>{children}</code>,
                          hr: () => <hr style={{ border: 'none', borderTop: '1px solid #bae0ff', margin: '10px 0' }} />,
                        }}
                      >
                        {selectedPost.ai_content}
                      </ReactMarkdown>
                    </div>
                  )
                  : <Tag color="orange">待分析</Tag>
                }
              </div>
            </div>
          </>
        )}
      </Drawer>

      <Modal
        title={editingSource ? '编辑博主' : '添加博主'}
        open={modalOpen}
        onOk={handleSubmit}
        onCancel={() => setModalOpen(false)}
        okText="保存"
        cancelText="取消"
      >
        <Form form={form} layout="vertical" style={{ marginTop: 16 }}>
          <Form.Item
            name="name"
            label="博主名称"
            rules={[{ required: true, message: '请输入博主名称' }]}
          >
            <Input placeholder="例如：大V张三" />
          </Form.Item>
          <Form.Item
            name="platform"
            label="平台"
            rules={[{ required: true, message: '请选择平台' }]}
          >
            <Select placeholder="选择平台">
              {PLATFORMS.map((p) => <Option key={p} value={p}>{p}</Option>)}
            </Select>
          </Form.Item>
          <Form.Item
            name="url"
            label="RSSHub URL"
            rules={[
              { required: true, message: '请输入 RSSHub URL' },
              { type: 'url', message: '请输入合法的 URL' },
            ]}
          >
            <Input placeholder="http://rsshub.example.com/zhihu/people/..." />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}

export default BlogSources
