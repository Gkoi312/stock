import React, { useState, useRef, useEffect, useCallback } from 'react'
import { Input, Button, Select, Space, Typography, Spin, Collapse, Tag, Tooltip, List, Divider, Badge } from 'antd'
import {
  SendOutlined, RobotOutlined, UserOutlined, DeleteOutlined,
  BulbOutlined, ToolOutlined, PlusOutlined, MessageOutlined,
  MenuFoldOutlined, MenuUnfoldOutlined, ThunderboltOutlined,
} from '@ant-design/icons'
import ReactMarkdown from 'react-markdown'

const { Title, Text } = Typography
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:5000/api'

const MODEL_OPTIONS = [
  { value: 'deepseek-v4-flash-1m', label: 'DeepSeek V4 Flash 1M' },
  { value: 'deepseek', label: 'DeepSeek' },
  { value: 'deepseek-v4', label: 'DeepSeek V4' },
]

// ── 思考过程折叠块 ───────────────────────────────────────────────
const ThinkingBlock = ({ content }) => {
  if (!content) return null
  return (
    <Collapse
      size="small"
      style={{ marginBottom: 8, background: '#fafafa', border: '1px solid #f0f0f0' }}
      items={[{
        key: '1',
        label: (
          <Space>
            <BulbOutlined style={{ color: '#faad14' }} />
            <Text type="secondary" style={{ fontSize: 12 }}>思考过程</Text>
          </Space>
        ),
        children: (
          <Text type="secondary" style={{ fontSize: 12, whiteSpace: 'pre-wrap', lineHeight: 1.6 }}>
            {content}
          </Text>
        ),
      }]}
    />
  )
}

// ── 工具调用标签 ──────────────────────────────────────────────────
const ToolCallTags = ({ calls }) => {
  if (!calls || calls.length === 0) return null
  return (
    <div style={{ marginBottom: 6, display: 'flex', flexWrap: 'wrap', gap: 4 }}>
      {calls.map((c, i) => (
        <Tag key={i} icon={<ToolOutlined />} color="purple" style={{ fontSize: 11, margin: 0 }}>
          {c}
        </Tag>
      ))}
    </div>
  )
}

// ── 单条消息气泡 ──────────────────────────────────────────────────
const MessageBubble = ({ msg }) => {
  const isUser = msg.role === 'user'
  return (
    <div style={{
      display: 'flex',
      justifyContent: isUser ? 'flex-end' : 'flex-start',
      marginBottom: 16,
      alignItems: 'flex-start',
      gap: 8,
    }}>
      {!isUser && (
        <div style={{
          width: 32, height: 32, borderRadius: '50%',
          background: '#722ed1', display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0,
        }}>
          <RobotOutlined style={{ color: '#fff', fontSize: 16 }} />
        </div>
      )}
      <div style={{ maxWidth: '75%' }}>
        {!isUser && <ToolCallTags calls={msg.toolCalls} />}
        {!isUser && <ThinkingBlock content={msg.thinking} />}
        <div style={{
          padding: '10px 14px',
          borderRadius: isUser ? '12px 2px 12px 12px' : '2px 12px 12px 12px',
          background: isUser ? '#1677ff' : '#fff',
          color: isUser ? '#fff' : '#000',
          boxShadow: '0 1px 4px rgba(0,0,0,0.08)',
          lineHeight: 1.7,
        }}>
          {isUser ? (
            <span style={{ whiteSpace: 'pre-wrap' }}>{msg.content}</span>
          ) : (
            <ReactMarkdown
              components={{
                p: ({ children }) => <p style={{ margin: '4px 0' }}>{children}</p>,
                code: ({ children }) => (
                  <code style={{ background: '#f5f5f5', padding: '1px 4px', borderRadius: 3, fontSize: 13 }}>
                    {children}
                  </code>
                ),
              }}
            >
              {msg.content || (msg.streaming ? '▍' : '')}
            </ReactMarkdown>
          )}
        </div>
      </div>
      {isUser && (
        <div style={{
          width: 32, height: 32, borderRadius: '50%',
          background: '#1677ff', display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0,
        }}>
          <UserOutlined style={{ color: '#fff', fontSize: 16 }} />
        </div>
      )}
    </div>
  )
}

const CHAT_MODE_OPTIONS = [
  { value: 'chat', label: '普通对话' },
  { value: 'advisor', label: '✦ 操作建议' },
]

// ── 主页面 ────────────────────────────────────────────────────────
const ChatPage = () => {
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [model, setModel] = useState('deepseek-v4-flash-1m')
  const [chatMode, setChatMode] = useState('chat')
  const [portfolios, setPortfolios] = useState([])
  const [selectedAccount, setSelectedAccount] = useState(null)
  const [streaming, setStreaming] = useState(false)

  // session 状态
  const [sessions, setSessions] = useState([])        // 用户的 session 列表
  const [activeSession, setActiveSession] = useState(null)  // 当前选中的 session_id
  const sessionIdRef = useRef(null)
  const [sidebarCollapsed, setSidebarCollapsed] = useState(true)

  const bottomRef = useRef(null)
  const abortRef = useRef(null)

  const token = localStorage.getItem('token')
  const authHeaders = { 'Content-Type': 'application/json', 'x-access-token': token }

  // ── 滚动到底部 ──
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  // ── 加载持仓账户列表 ──
  useEffect(() => {
    if (chatMode === 'advisor') {
      fetch(`${API_BASE_URL}/portfolio`, { headers: authHeaders })
        .then(r => r.json())
        .then(data => {
          setPortfolios(data)
          if (data.length > 0) setSelectedAccount(prev => prev || data[0].account_id)
        })
        .catch(() => {})
    }
  }, [chatMode])

  // ── 加载 session 列表 ──
  const loadSessions = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE_URL}/chat/sessions`, { headers: authHeaders })
      if (res.ok) {
        const data = await res.json()
        setSessions(data)
      }
    } catch (_) {}
  }, [])

  useEffect(() => { loadSessions() }, [loadSessions])

  // ── 切换到某个 session ──
  const switchSession = async (sessionId) => {
    if (streaming) return
    setActiveSession(sessionId)
    sessionIdRef.current = sessionId
    setMessages([])
    try {
      const res = await fetch(`${API_BASE_URL}/chat/sessions/${sessionId}/messages`, { headers: authHeaders })
      if (res.ok) {
        const rows = await res.json()
        setMessages(rows.map(r => ({ role: r.role, content: r.content, toolCalls: [], thinking: '' })))
      }
    } catch (_) {}
  }

  // ── 新建 session ──
  const newSession = () => {
    if (streaming) return
    setActiveSession(null)
    sessionIdRef.current = null
    setMessages([])
  }

  // ── 发送消息 ──
  const runAdvisor = async () => {
    if (streaming || !selectedAccount) return
    setStreaming(true)
    const assistantMsg = { role: 'assistant', content: '', thinking: '', toolCalls: [], streaming: true }
    setMessages(prev => [...prev, assistantMsg])

    const url = `${API_BASE_URL}/advisor/stream?account_id=${selectedAccount}&model=${model}`
    const es = new EventSource(url + `&token=${token}`)

    es.onmessage = (e) => {
      const event = JSON.parse(e.data)
      if (event.type === 'status' || event.type === 'executing' || event.type === 'replan') {
        setMessages(prev => {
          const msgs = [...prev]
          const last = { ...msgs[msgs.length - 1] }
          last.toolCalls = [...(last.toolCalls || []), event.content]
          msgs[msgs.length - 1] = last
          return msgs
        })
      } else if (event.type === 'token') {
        setMessages(prev => {
          const msgs = [...prev]
          const last = { ...msgs[msgs.length - 1] }
          last.content += event.content
          msgs[msgs.length - 1] = last
          return msgs
        })
      } else if (event.type === 'done' || event.type === 'error') {
        setMessages(prev => {
          const msgs = [...prev]
          const last = { ...msgs[msgs.length - 1] }
          last.streaming = false
          if (event.type === 'error') last.content = `错误：${event.content}`
          msgs[msgs.length - 1] = last
          return msgs
        })
        setStreaming(false)
        es.close()
      }
    }
    es.onerror = () => { setStreaming(false); es.close() }
  }

  const sendMessage = async () => {
    if (chatMode === 'advisor') { runAdvisor(); return }
    const text = input.trim()
    if (!text || streaming) return

    setInput('')
    const userMsg = { role: 'user', content: text }
    const assistantMsg = { role: 'assistant', content: '', thinking: '', toolCalls: [], streaming: true }

    setMessages(prev => [...prev, userMsg, assistantMsg])
    setStreaming(true)

    const controller = new AbortController()
    abortRef.current = controller

    try {
      const resp = await fetch(`${API_BASE_URL}/chat`, {
        method: 'POST',
        headers: authHeaders,
        body: JSON.stringify({ message: text, session_id: sessionIdRef.current, model }),
        signal: controller.signal,
      })

      const reader = resp.body.getReader()
      const decoder = new TextDecoder()
      let thinkingBuf = ''
      let contentBuf = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        const lines = decoder.decode(value).split('\n')
        for (const line of lines) {
          if (!line.startsWith('data: ')) continue
          try {
            const chunk = JSON.parse(line.slice(6))
            if (chunk.type === 'session_id') {
              const sid = chunk.content
              sessionIdRef.current = sid
              setActiveSession(sid)
            } else if (chunk.type === 'tool_call') {
              setMessages(prev => {
                const next = [...prev]
                const last = next[next.length - 1]
                next[next.length - 1] = { ...last, toolCalls: [...(last.toolCalls || []), chunk.content] }
                return next
              })
            } else if (chunk.type === 'thinking') {
              thinkingBuf = chunk.content
              setMessages(prev => {
                const next = [...prev]
                next[next.length - 1] = { ...next[next.length - 1], thinking: thinkingBuf }
                return next
              })
            } else if (chunk.type === 'token') {
              contentBuf += chunk.content
              setMessages(prev => {
                const next = [...prev]
                next[next.length - 1] = { ...next[next.length - 1], content: contentBuf }
                return next
              })
            } else if (chunk.type === 'done') {
              setMessages(prev => {
                const next = [...prev]
                next[next.length - 1] = { ...next[next.length - 1], streaming: false }
                return next
              })
              // 刷新侧边栏（首次消息后 session 标题会更新）
              loadSessions()
            } else if (chunk.type === 'error') {
              setMessages(prev => {
                const next = [...prev]
                next[next.length - 1] = { ...next[next.length - 1], content: `错误：${chunk.content}`, streaming: false }
                return next
              })
            }
          } catch (_) {}
        }
      }
    } catch (e) {
      if (e.name !== 'AbortError') {
        setMessages(prev => {
          const next = [...prev]
          next[next.length - 1] = { ...next[next.length - 1], content: '请求失败，请重试', streaming: false }
          return next
        })
      }
    } finally {
      setStreaming(false)
    }
  }

  // ── 删除 session ──
  const deleteSession = async (sessionId, e) => {
    e.stopPropagation()
    await fetch(`${API_BASE_URL}/chat/session?session_id=${sessionId}`, {
      method: 'DELETE',
      headers: authHeaders,
    }).catch(() => {})
    if (activeSession === sessionId) newSession()
    loadSessions()
  }

  return (
    <div style={{ display: 'flex', height: 'calc(100vh - 120px)', gap: 12 }}>

      {/* ── 左侧 session 列表 ── */}
      <div style={{
        width: sidebarCollapsed ? 40 : 220,
        flexShrink: 0,
        display: 'flex',
        flexDirection: 'column',
        background: '#fff',
        borderRadius: 12,
        padding: sidebarCollapsed ? '12px 4px' : '12px 8px',
        boxShadow: '0 1px 4px rgba(0,0,0,0.06)',
        transition: 'width 0.2s, padding 0.2s',
        overflow: 'hidden',
      }}>
        {/* 折叠按钮 */}
        <Tooltip title={sidebarCollapsed ? '展开对话记录' : '收起对话记录'} placement="right">
          <Button
            type="text"
            icon={sidebarCollapsed ? <MenuUnfoldOutlined /> : <MenuFoldOutlined />}
            onClick={() => setSidebarCollapsed(v => !v)}
            style={{ marginBottom: sidebarCollapsed ? 0 : 6, alignSelf: sidebarCollapsed ? 'center' : 'flex-end' }}
          />
        </Tooltip>

        {!sidebarCollapsed && (
          <>
            <Button
              type="dashed"
              icon={<PlusOutlined />}
              block
              onClick={newSession}
              disabled={streaming}
              style={{ marginBottom: 10 }}
            >
              新建对话
            </Button>
            <Divider style={{ margin: '4px 0 8px' }} />
            <div style={{ flex: 1, overflowY: 'auto' }}>
              {sessions.length === 0 && (
                <Text type="secondary" style={{ fontSize: 12, padding: '8px 4px', display: 'block' }}>
                  暂无对话记录
                </Text>
              )}
              {sessions.map(s => (
                <div
                  key={s.id}
                  onClick={() => switchSession(s.id)}
                  style={{
                    display: 'flex', alignItems: 'center', justifyContent: 'space-between',
                    padding: '8px 10px', borderRadius: 8, cursor: 'pointer', marginBottom: 2,
                    background: activeSession === s.id ? '#f0e6ff' : 'transparent',
                    transition: 'background 0.15s',
                  }}
                  onMouseEnter={e => { if (activeSession !== s.id) e.currentTarget.style.background = '#f5f5f5' }}
                  onMouseLeave={e => { if (activeSession !== s.id) e.currentTarget.style.background = 'transparent' }}
                >
                  <Space size={6} style={{ flex: 1, minWidth: 0 }}>
                    <MessageOutlined style={{ color: activeSession === s.id ? '#722ed1' : '#aaa', flexShrink: 0 }} />
                    <Text
                      ellipsis
                      style={{ fontSize: 13, color: activeSession === s.id ? '#722ed1' : '#333', maxWidth: 130 }}
                    >
                      {s.title}
                    </Text>
                  </Space>
                  <Tooltip title="删除">
                    <Button
                      type="text"
                      size="small"
                      icon={<DeleteOutlined style={{ fontSize: 11 }} />}
                      onClick={(e) => deleteSession(s.id, e)}
                      style={{ flexShrink: 0, color: '#ccc' }}
                    />
                  </Tooltip>
                </div>
              ))}
            </div>
          </>
        )}
      </div>

      {/* ── 右侧对话区 ── */}
      <div style={{ flex: 1, display: 'flex', flexDirection: 'column', minWidth: 0 }}>
        {/* 顶栏 */}
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 16, flexWrap: 'wrap', gap: 8 }}>
          <Title level={3} style={{ margin: 0 }}>
            <Space><RobotOutlined style={{ color: '#722ed1' }} />AI 投资助手</Space>
          </Title>
          <Space wrap>
            {/* 模式切换 */}
            <Select
              value={chatMode}
              onChange={v => { setChatMode(v); setMessages([]) }}
              options={CHAT_MODE_OPTIONS}
              disabled={streaming}
              style={{ width: 140 }}
            />
            {/* 操作建议模式下的账户选择 */}
            {chatMode === 'advisor' && (
              <Select
                value={selectedAccount}
                onChange={setSelectedAccount}
                options={portfolios.map(p => ({ value: p.account_id, label: p.account_name }))}
                placeholder="选择账户"
                disabled={streaming}
                style={{ width: 160 }}
              />
            )}
            <Text type="secondary" style={{ fontSize: 12 }}>模型：</Text>
            <Select
              value={model}
              onChange={setModel}
              options={MODEL_OPTIONS}
              disabled={streaming}
              style={{ width: 160 }}
            />
          </Space>
        </div>

        {/* 消息列表 */}
        <div style={{
          flex: 1, overflowY: 'auto', padding: '16px 4px',
          background: '#f5f7fa', borderRadius: 12,
        }}>
          {messages.length === 0 && (
            <div style={{ textAlign: 'center', marginTop: 80, color: '#aaa' }}>
              <RobotOutlined style={{ fontSize: 48, marginBottom: 12 }} />
              {chatMode === 'advisor' ? (
                <>
                  <div>选择账户后点击「生成建议」</div>
                  <div style={{ fontSize: 12, marginTop: 4 }}>AI 将自动分析持仓，给出具体操作指令</div>
                </>
              ) : (
                <div style={{ maxWidth: 420, margin: '0 auto', textAlign: 'left' }}>
                  <div style={{ textAlign: 'center', fontSize: 15, color: '#555', marginBottom: 16 }}>
                    您好，我是<strong>全来投资分析机器人</strong>，您可以问我：
                  </div>
                  {[
                    '半导体板块最近怎么样？',
                    '中兴通讯股票怎么样？',
                    '近期科技圈有无大的利好新闻？',
                  ].map((q, i) => (
                    <div
                      key={i}
                      onClick={() => { setInput(q) }}
                      style={{
                        padding: '10px 14px', marginBottom: 8, borderRadius: 8,
                        background: '#fff', border: '1px solid #e8e8e8',
                        cursor: 'pointer', fontSize: 13, color: '#333',
                        transition: 'border-color 0.2s, box-shadow 0.2s',
                      }}
                      onMouseEnter={e => { e.currentTarget.style.borderColor = '#722ed1'; e.currentTarget.style.boxShadow = '0 2px 8px rgba(114,46,209,0.1)' }}
                      onMouseLeave={e => { e.currentTarget.style.borderColor = '#e8e8e8'; e.currentTarget.style.boxShadow = 'none' }}
                    >
                      {i + 1}. {q}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
          <div style={{ padding: '0 12px' }}>
            {messages.map((msg, i) => <MessageBubble key={i} msg={msg} />)}
          </div>
          <div ref={bottomRef} />
        </div>

        {/* 输入区 */}
        {chatMode === 'advisor' ? (
          <div style={{ marginTop: 12, textAlign: 'center' }}>
            <Button
              type="primary"
              size="large"
              icon={streaming ? <Spin size="small" /> : <ThunderboltOutlined />}
              onClick={runAdvisor}
              disabled={streaming || !selectedAccount}
              style={{ borderRadius: 8, minWidth: 160, background: streaming ? undefined : '#722ed1', borderColor: streaming ? undefined : '#722ed1' }}
            >
              {streaming ? '分析中...' : '生成操作建议'}
            </Button>
            {!selectedAccount && (
              <div style={{ marginTop: 6, fontSize: 12, color: '#ff4d4f' }}>请先选择账户</div>
            )}
          </div>
        ) : (
          <div style={{ marginTop: 12, display: 'flex', gap: 8 }}>
            <Input.TextArea
              value={input}
              onChange={e => setInput(e.target.value)}
              onKeyDown={e => {
                if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                  e.preventDefault()
                  sendMessage()
                }
              }}
              placeholder="输入问题，Enter 发送，Shift+Enter 换行"
              autoSize={{ minRows: 1, maxRows: 4 }}
              disabled={streaming}
              style={{ borderRadius: 8 }}
            />
            <Button
              type="primary"
              icon={streaming ? <Spin size="small" /> : <SendOutlined />}
              onClick={sendMessage}
              disabled={!input.trim() || streaming}
              style={{ height: 'auto', borderRadius: 8, minWidth: 52 }}
            />
          </div>
        )}
      </div>
    </div>
  )
}

export default ChatPage
