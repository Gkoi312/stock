import React from 'react'
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom'
import LoginForm from './components/LoginForm'
import RegisterForm from './components/RegisterForm'
import Dashboard from './pages/Dashboard' // 稍后创建
import StockManagement from './pages/StockManagement' // 稍后创建
import { Layout, Menu, theme } from 'antd'
import { 
  DashboardOutlined, 
  StockOutlined,
  LogoutOutlined,
} from '@ant-design/icons'

const { Header, Content, Footer, Sider } = Layout

const ProtectedRoute = ({ children }) => {
  const token = localStorage.getItem('token')
  if (!token) {
    return <Navigate to="/login" replace />
  }
  return children
}

function App() {
  const { token: { colorBgContainer, borderRadiusLG } } = theme.useToken()

  const handleLogout = () => {
    localStorage.removeItem('token')
    window.location.href = '/login' // 刷新页面跳转到登录页
  }

  return (
    <Router>
      <Routes>
        <Route path="/login" element={<LoginForm />} />
        <Route path="/register" element={<RegisterForm />} />
        <Route
          path="/*"
          element={
            <ProtectedRoute>
              <Layout style={{ minHeight: '100vh' }}>
                <Sider collapsible >
                  <div className="demo-logo-vertical" />
                  <Menu theme="dark" defaultSelectedKeys={['1']} mode="inline">
                    <Menu.Item key="1" icon={<DashboardOutlined />}>
                      <a href="/dashboard">仪表盘</a>
                    </Menu.Item>
                    <Menu.Item key="2" icon={<StockOutlined />}>
                      <a href="/stocks">股票管理</a>
                    </Menu.Item>
                    <Menu.Item key="3" icon={<LogoutOutlined />} onClick={handleLogout}>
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
                        <Route path="*" element={<Navigate to="/dashboard" replace />} />
                      </Routes>
                    </div>
                  </Content>
                  <Footer style={{ textAlign: 'center' }}>
                    A股量化分析系统 ©{new Date().getFullYear()} Created by Gemini
                  </Footer>
                </Layout>
              </Layout>
            </ProtectedRoute>
          }
        />
      </Routes>
    </Router>
  )
}

export default App
