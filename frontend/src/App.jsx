import React from 'react'
import { BrowserRouter as Router, Routes, Route, Navigate, Link, useLocation } from 'react-router-dom'
import LoginForm from './components/LoginForm'
import RegisterForm from './components/RegisterForm'
import Dashboard from './pages/Dashboard'
import StockManagement from './pages/StockManagement'
import AiAnalysisDashboard from './pages/AiAnalysisDashboard'
import BlogSources from './pages/BlogSources'
import { Layout, Menu, theme } from 'antd'
import {
  DashboardOutlined,
  StockOutlined,
  LogoutOutlined,
  BulbOutlined,
  ReadOutlined,
} from '@ant-design/icons'

const { Header, Content, Footer, Sider } = Layout

const ProtectedRoute = ({ children }) => {
  const token = localStorage.getItem('token')
  if (!token) {
    return <Navigate to="/login" replace />
  }
  return children
}

const MainLayout = () => {
  const { token: { colorBgContainer, borderRadiusLG } } = theme.useToken()
  const location = useLocation()
  
  // 根据当前路径决定哪个菜单项高亮
  const getSelectedKey = () => {
    const path = location.pathname
    if (path.startsWith('/dashboard')) return ['1']
    if (path.startsWith('/stocks')) return ['2']
    if (path.startsWith('/ai-analysis')) return ['3']
    if (path.startsWith('/blog-sources')) return ['4']
    return ['1']
  }

  const handleLogout = () => {
    localStorage.removeItem('token')
    window.location.href = '/login'
  }

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Sider collapsible>
        <div className="demo-logo-vertical" style={{ height: '32px', margin: '16px', background: 'rgba(255, 255, 255, 0.2)', borderRadius: '6px' }} />
        <Menu theme="dark" selectedKeys={getSelectedKey()} mode="inline">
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
          <Menu.Item key="5" icon={<LogoutOutlined />} onClick={handleLogout}>
            退出登录
          </Menu.Item>
        </Menu>
      </Sider>
      <Layout>
        <Header style={{ padding: 0, background: colorBgContainer }} />
        <Content style={{ margin: '0 16px' }}>
          <div
            style={{
              padding: 24,
              minHeight: 360,
              background: colorBgContainer,
              borderRadius: borderRadiusLG,
              marginTop: 16
            }}
          >
            <Routes>
              <Route path="/dashboard" element={<Dashboard />} />
              <Route path="/stocks" element={<StockManagement />} />
              <Route path="/ai-analysis" element={<AiAnalysisDashboard />} />
              <Route path="/blog-sources" element={<BlogSources />} />
              <Route path="*" element={<Navigate to="/dashboard" replace />} />
            </Routes>
          </div>
        </Content>
        <Footer style={{ textAlign: 'center' }}>
          A股量化分析系统 ©{new Date().getFullYear()}
        </Footer>
      </Layout>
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
