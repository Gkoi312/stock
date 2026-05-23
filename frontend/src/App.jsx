import React, { useState } from 'react'
import { BrowserRouter as Router, Routes, Route, Navigate, Link, useLocation } from 'react-router-dom'
import LoginForm from './components/LoginForm'
import RegisterForm from './components/RegisterForm'
import Dashboard from './pages/Dashboard'
import StockManagement from './pages/StockManagement'
import AiAnalysisDashboard from './pages/AiAnalysisDashboard'
import BlogSources from './pages/BlogSources'
import ChatPage from './pages/ChatPage'
import PortfolioPage from './pages/PortfolioPage'
import HomePage from './pages/HomePage'
import { Layout, Menu, theme, Grid, Drawer, Button } from 'antd'
import {
  DashboardOutlined,
  StockOutlined,
  LogoutOutlined,
  HomeOutlined,
  BulbOutlined,
  ReadOutlined,
  MenuOutlined,
  MessageOutlined,
  WalletOutlined,
} from '@ant-design/icons'

const { Header, Content, Footer, Sider } = Layout
const { useBreakpoint } = Grid

const ProtectedRoute = ({ children }) => {
  const token = localStorage.getItem('token')
  if (!token) {
    return <Navigate to="/login" replace />
  }
  return children
}

const NavMenu = ({ onClick }) => {
  const location = useLocation()

  const getSelectedKey = () => {
    const path = location.pathname
    if (path.startsWith('/home')) return ['0']
    if (path.startsWith('/dashboard')) return ['1']
    if (path.startsWith('/stocks')) return ['2']
    if (path.startsWith('/ai-analysis')) return ['3']
    if (path.startsWith('/blog-sources')) return ['4']
    if (path.startsWith('/chat')) return ['5']
    if (path.startsWith('/portfolio')) return ['6']
    return ['0']
  }

  const handleLogout = () => {
    localStorage.removeItem('token')
    window.location.href = '/login'
  }

  return (
    <Menu theme="dark" selectedKeys={getSelectedKey()} mode="inline" onClick={onClick}>
      <Menu.Item key="0" icon={<HomeOutlined />}>
        <Link to="/home">主页</Link>
      </Menu.Item>
      <Menu.Item key="1" icon={<DashboardOutlined />}>
        <Link to="/dashboard">仪表盘</Link>
      </Menu.Item>
      <Menu.Item key="2" icon={<StockOutlined />}>
        <Link to="/stocks">股票管理</Link>
      </Menu.Item>
      <Menu.Item key="3" icon={<BulbOutlined />}>
        <Link to="/ai-analysis">AI分析</Link>
      </Menu.Item>
      <Menu.Item key="4" icon={<ReadOutlined />}>
        <Link to="/blog-sources">博主监控</Link>
      </Menu.Item>
      <Menu.Item key="5" icon={<MessageOutlined />}>
        <Link to="/chat">AI 助手</Link>
      </Menu.Item>
      <Menu.Item key="6" icon={<WalletOutlined />}>
        <Link to="/portfolio">持仓管理</Link>
      </Menu.Item>
      <Menu.Item key="logout" icon={<LogoutOutlined />} onClick={handleLogout}>
        退出登录
      </Menu.Item>
    </Menu>
  )
}

const MainLayout = () => {
  const { token: { colorBgContainer, borderRadiusLG } } = theme.useToken()
  const screens = useBreakpoint()
  const isMobile = !screens.lg
  const [drawerOpen, setDrawerOpen] = useState(false)

  return (
    <Layout style={{ minHeight: '100vh' }}>
      {!isMobile && (
        <Sider collapsible>
          <div style={{ height: '32px', margin: '16px', background: 'rgba(255, 255, 255, 0.2)', borderRadius: '6px' }} />
          <NavMenu />
        </Sider>
      )}

      <Layout>
        <Header style={{ padding: '0 16px', background: colorBgContainer, display: 'flex', alignItems: 'center', gap: 12 }}>
          {isMobile && (
            <>
              <Button
                type="text"
                icon={<MenuOutlined />}
                onClick={() => setDrawerOpen(true)}
              />
              <span style={{ fontWeight: 600, fontSize: 16 }}>A股量化分析</span>
            </>
          )}
        </Header>

        <Content style={{ margin: isMobile ? '0 8px' : '0 16px' }}>
          <div
            style={{
              padding: isMobile ? 12 : 24,
              minHeight: 360,
              background: colorBgContainer,
              borderRadius: borderRadiusLG,
              marginTop: 16,
            }}
          >
            <Routes>
              <Route path="/home" element={<HomePage />} />
              <Route path="/dashboard" element={<Dashboard />} />
              <Route path="/stocks" element={<StockManagement />} />
              <Route path="/ai-analysis" element={<AiAnalysisDashboard />} />
              <Route path="/blog-sources" element={<BlogSources />} />
              <Route path="/chat" element={<ChatPage />} />
              <Route path="/portfolio" element={<PortfolioPage />} />
              <Route path="*" element={<Navigate to="/home" replace />} />
            </Routes>
          </div>
        </Content>

        <Footer style={{ textAlign: 'center', padding: '12px 24px' }}>
          A股量化分析系统 ©{new Date().getFullYear()}
        </Footer>
      </Layout>

      <Drawer
        placement="left"
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        width={220}
        styles={{
          body: { padding: 0, background: '#001529' },
          header: { background: '#001529', borderBottom: '1px solid rgba(255,255,255,0.1)' },
        }}
        title={<span style={{ color: 'rgba(255,255,255,0.85)' }}>导航菜单</span>}
      >
        <NavMenu onClick={() => setDrawerOpen(false)} />
      </Drawer>
    </Layout>
  )
}

function App() {
  return (
    <Router>
      <Routes>
        <Route path="/login" element={<LoginForm />} />
        <Route path="/register" element={<RegisterForm />} />
        <Route
          path="/*"
          element={
            <ProtectedRoute>
              <MainLayout />
            </ProtectedRoute>
          }
        />
      </Routes>
    </Router>
  )
}

export default App
