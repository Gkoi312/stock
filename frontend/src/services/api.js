import axios from 'axios'

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://8.130.20.115:5000/api'

const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
})

// 请求拦截器，添加 JWT Token
api.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('token')
    if (token) {
      config.headers['x-access-token'] = token
    }
    return config
  },
  (error) => {
    return Promise.reject(error)
  }
)

// 响应拦截器，处理全局错误
api.interceptors.response.use(
  (response) => {
    return response
  },
  (error) => {
    if (error.response && (error.response.status === 401 || error.response.status === 403)) {
      // Token 过期或无效，清除本地存储的token并重定向到登录页
      localStorage.removeItem('token')
      window.location.href = '/login'
    }
    return Promise.reject(error)
  }
)

export const registerUser = (username, password) => api.post('/register', { username, password })
export const loginUser = (username, password) => api.post('/login', { username, password })

export const getMonitoredStocks = () => api.get('/stocks')
export const addMonitoredStock = (stockCode, stockName) => api.post('/stocks', { stock_code: stockCode, stock_name: stockName })
export const deleteMonitoredStock = (stockCode) => api.delete(`/stocks/${stockCode}`)
export const getLatestAnalysis = () => api.get('/analysis/latest')

export default api
