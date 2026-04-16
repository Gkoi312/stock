import React, { useState } from 'react'
import { Form, Input, Button, Card, Typography, message } from 'antd'
import { UserOutlined, LockOutlined } from '@ant-design/icons'
import { loginUser } from '../services/api'
import { useNavigate } from 'react-router-dom'

const { Title } = Typography

const LoginForm = () => {
  const [loading, setLoading] = useState(false)
  const navigate = useNavigate()

  const onFinish = async (values) => {
    setLoading(true)
    try {
      const response = await loginUser(values.username, values.password)
      localStorage.setItem('token', response.data.token)
      message.success('登录成功！')
      navigate('/dashboard') // 登录成功后跳转到仪表盘
    } catch (error) {
      console.error('Login failed:', error)
      message.error(error.response?.data?.msg || '登录失败，请检查用户名或密码。')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div style={{
      display: 'flex',
      justifyContent: 'center',
      alignItems: 'center',
      minHeight: '100vh',
      background: 'linear-gradient(to right, #6a11cb 0%, #2575fc 100%)',
    }}>
      <Card style={{ width: '100%', maxWidth: 400, borderRadius: 8, margin: '0 16px' }}>
        <div style={{ textAlign: 'center', marginBottom: 24 }}>
          <Title level={2}>A股量化分析系统</Title>
        </div>
        <Form
          name="login"
          initialValues={{
            remember: true,
          }}
          onFinish={onFinish}
        >
          <Form.Item
            name="username"
            rules={[
              {
                required: true,
                message: '请输入用户名！',
              },
            ]}
          >
            <Input prefix={<UserOutlined />} placeholder="用户名" />
          </Form.Item>

          <Form.Item
            name="password"
            rules={[
              {
                required: true,
                message: '请输入密码！',
              },
            ]}
          >
            <Input.Password
              prefix={<LockOutlined />}
              placeholder="密码"
            />
          </Form.Item>

          <Form.Item>
            <Button type="primary" htmlType="submit" loading={loading} block>
              登录
            </Button>
          </Form.Item>
        </Form>
        <div style={{ textAlign: 'center' }}>
            还没有账号？ <a onClick={() => navigate('/register')}>立即注册</a>
        </div>
      </Card>
    </div>
  )
}

export default LoginForm
