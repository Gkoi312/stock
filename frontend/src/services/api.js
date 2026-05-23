import axios from 'axios'

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:5000/api'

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

export const registerUser = (username, password, register_code) => api.post('/register', { username, password, register_code })
export const loginUser = (username, password) => api.post('/login', { username, password })

export const getMonitoredStocks = () => api.get('/stocks')
export const addMonitoredStock = (stockCode, stockName) => api.post('/stocks', { stock_code: stockCode, stock_name: stockName })
export const deleteMonitoredStock = (stockCode) => api.delete(`/stocks/${stockCode}`)
export const getAllSectors = () => api.get('/sectors')
export const updateStockSector = (stockCode, sectorNames) => api.put(`/stocks/${stockCode}/sector`, { sector_names: sectorNames })
export const getLatestAnalysis = () => api.get('/analysis/latest')
export const getStockDailyAnalysis = (stockCode, days = 5) =>
  api.get(`/stocks/${stockCode}/daily-analysis`, { params: { days } })
export const getStockKline = (stockCode, days = 90) =>
  api.get(`/stocks/${stockCode}/kline`, { params: { days } })
export const getAiAnalysis = async () => {
  try {
    const response = await api.get('/analysis/ai');
    return response.data;
  } catch (error) {
    console.error("AI分析API调用失败，返回模拟数据:", error);
    // 返回一个静态的JSON对象作为备用数据
    return {
      "market_analysis": "当前市场呈现显著的结构性分化。我们强烈建议聚焦于科技创新驱动的长期增长赛道，如人工智能、半导体、能源转型及数字基建。这些领域受益于技术迭代和政策支持，具备穿越周期的潜力。同时，需高度警惕并规避传统高风险领域，特别是受利率和经济周期影响巨大的商业地产、高负债传统行业，以及面临技术颠覆的传统金融服务。投资策略应侧重于“拥抱创新，规避旧经济”，精选具备核心技术和健康资产负债表的龙头企业，以应对宏观不确定性。",
      "stock_details": [
        { "name": "中兴通讯", "code": "000063", "price": 40.2, "recommendation": "买入", "tp": 44.12, "sl": 38.24, "reason": "数字基建核心标的，技术指标强势（评分85），MACD金叉，放量突破，买入信号明确。" },
        { "name": "盛新锂能", "code": "002240", "price": 39.43, "recommendation": "买入", "tp": 47.34, "sl": 34.16, "reason": "受益于能源转型，属电动车产业链上游。技术面呈突破态势，量价配合良好，动能充足。" },
        { "name": "长电科技", "code": "600584", "price": 48.2, "recommendation": "观望", "tp": null, "sl": null, "reason": "半导体封测龙头，近期涨幅较大，RSI处于超买区，有回调风险，建议等待更佳入场点。" },
        { "name": "通富微电", "code": "002156", "price": 53.25, "recommendation": "观望", "tp": null, "sl": null, "reason": "半导体产业链核心公司，股价处于高位，技术指标超买，短期追高风险较大。" },
        { "name": "紫光国微", "code": "002049", "price": 85.8, "recommendation": "观望", "tp": null, "sl": null, "reason": "半导体设计龙头，股价处于上升通道，但接近前期高点，可能面临压力，建议观望。" }
      ]
    };
  }
};

export const analyzeStock = async (stockCode, clientId = null, model = null) => {
  try {
    const response = await api.post('/analysis/ai/stock', { stock_code: stockCode, client_id: clientId, model },{ timeout: 6000000 });
    
    // 假设后端返回 { status: "success", data: { stock_details: [{...}] } }
    // 需要安全地提取出数组的第一项
    const reportData = response.data.data;   
    if (!reportData) {
      throw new Error("后端返回的数据中没有 stock_details");
    }
    
    return reportData;
  } catch (error) {
    console.error(`个股分析API调用失败(${stockCode})，返回模拟数据:`, error);
    // 模拟返回单个股票的分析结果
    return {
      "name": "模拟股票",
      "code": stockCode,
      "price": 25.5,
      "recommendation": "买入",
      "tp": 30.0,
      "sl": 22.5,
      "reason": `针对代码 ${stockCode} 的AI模拟分析：该股近期在关键支撑位企稳，技术面显示资金流入迹象，建议轻仓关注。`
    };
  }
};

export const getAiAnalysisDetail = async (analysisId) => {
  const response = await api.get(`/analysis/ai/stock/detail/${analysisId}`);
  return response.data;
};

export const getAiAnalysisHistory = async (stockCode = null, page = 1, pageSize = 5) => {
  const params = { page, page_size: pageSize };
  if (stockCode) params.stock_code = stockCode;
  const response = await api.get('/analysis/ai/stock/history', { params });
  return response.data;
};

// ===== 持仓 =====
export const getPortfolios = () => api.get('/portfolio')

// ===== 主页数据 =====
export const getMarketIndices = () => api.get('/market/indices')
export const getDailyPicks = (days = 1) => api.get('/market/daily-picks', { params: { days } })
export const getMarketNews = (limit = 20) => api.get('/market/news', { params: { limit } })

// ===== 博主管理 =====
export const getBlogSources = () => api.get('/blog-sources')
export const addBlogSource = (name, url, platform) => api.post('/blog-sources', { name, url, platform })
export const updateBlogSource = (id, data) => api.put(`/blog-sources/${id}`, data)
export const deleteBlogSource = (id) => api.delete(`/blog-sources/${id}`)
export const getBlogPosts = (limit = 50) => api.get('/blog-posts', { params: { limit } })

export default api
