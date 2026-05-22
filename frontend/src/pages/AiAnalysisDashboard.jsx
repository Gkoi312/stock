// /Users/zhangtengda/quanlai/frontend/src/pages/AiAnalysisDashboard.jsx
import React, { useState, useEffect, useRef } from 'react';
import ReactMarkdown from 'react-markdown';
import { getAiAnalysis, analyzeStock, getAiAnalysisHistory, getAiAnalysisDetail } from '../services/api';
import { Card, Table, Spin, Typography, Tag, Row, Col, Input, Space, Select, message, Descriptions, Divider, Timeline, Tooltip, Modal, Tabs, Progress } from 'antd';
import { RiseOutlined, FallOutlined, DashOutlined, BulbOutlined, SearchOutlined, LoadingOutlined, RobotOutlined, HistoryOutlined } from '@ant-design/icons';
import { io } from 'socket.io-client';

const { Title, Paragraph, Text } = Typography;
const { Search } = Input;

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:5000/api'
const SOCKET_IO_URL = API_BASE_URL.replace('/api', '')

// 统一的 Markdown 渲染组件，保持与 antd Typography 风格一致
const MarkdownContent = ({ children, style }) => (
  <div className="md-content" style={{ fontSize: '14px', lineHeight: '1.8', color: '#333', ...style }}>
    <ReactMarkdown>{children || ''}</ReactMarkdown>
  </div>
);

// 尝试从字符串中解析 JSON（兼容 ```json...``` 和裸 JSON）
function tryParseJudgeJson(raw) {
  if (!raw) return null;
  if (typeof raw === 'object') return raw;
  let str = raw.trim();
  const m = str.match(/```(?:json)?\s*([\s\S]*?)```/i);
  if (m) str = m[1].trim();
  const s = str.indexOf('{'), e = str.lastIndexOf('}');
  if (s !== -1 && e !== -1) str = str.slice(s, e + 1);
  try { return JSON.parse(str); } catch { return null; }
}

const VERDICT_MAP = {
  buy:  { label: '做多', color: '#f6ffed', border: '#52c41a', text: '#389e0d', tag: 'success' },
  bull: { label: '做多', color: '#f6ffed', border: '#52c41a', text: '#389e0d', tag: 'success' },
  hold: { label: '观望', color: '#fff7e6', border: '#fa8c16', text: '#d46b08', tag: 'warning' },
  sell: { label: '做空', color: '#fff1f0', border: '#ff4d4f', text: '#cf1322', tag: 'error'  },
  bear: { label: '做空', color: '#fff1f0', border: '#ff4d4f', text: '#cf1322', tag: 'error'  },
};

// 裁判终裁结构化展示组件
const JudgeVerdictCard = ({ raw }) => {
  const data = tryParseJudgeJson(raw);
  if (!data) return <MarkdownContent>{raw || '暂无数据'}</MarkdownContent>;

  const verdictKey = (data.verdict || '').toLowerCase();
  const style = VERDICT_MAP[verdictKey] || VERDICT_MAP.hold;
  const confidence = Math.round((data.confidence || 0) * 100);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
      {/* 顶部：裁决 + 置信度 */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 16, flexWrap: 'wrap',
        background: style.color, border: `1px solid ${style.border}`,
        borderRadius: 8, padding: '12px 16px' }}>
        <div>
          <div style={{ fontSize: 12, color: '#888', marginBottom: 2 }}>裁判裁决</div>
          <Tag color={style.tag} style={{ fontSize: 16, padding: '2px 14px', fontWeight: 700 }}>
            {style.label}
          </Tag>
        </div>
        {data.target_price && (
          <div>
            <div style={{ fontSize: 12, color: '#888', marginBottom: 2 }}>目标价区间</div>
            <span style={{ fontSize: 16, fontWeight: 700, color: style.text }}>
              ¥{data.target_price}
            </span>
          </div>
        )}
        <div style={{ flex: 1, minWidth: 140 }}>
          <div style={{ fontSize: 12, color: '#888', marginBottom: 4 }}>裁判置信度</div>
          <Progress percent={confidence} size="small" strokeColor={style.border}
            format={p => <span style={{ color: style.text, fontWeight: 600 }}>{p}%</span>} />
        </div>
      </div>

      {/* 争议焦点 */}
      {data.key_dispute && (
        <div style={{ background: '#fafafa', borderRadius: 6, padding: '10px 14px',
          borderLeft: '4px solid #d9d9d9' }}>
          <div style={{ fontSize: 12, color: '#888', marginBottom: 4 }}>核心争议焦点</div>
          <MarkdownContent style={{ color: '#555' }}>{data.key_dispute}</MarkdownContent>
        </div>
      )}

      {/* 综合摘要 */}
      {data.summary && (
        <div style={{ background: '#f0f5ff', borderRadius: 6, padding: '10px 14px',
          borderLeft: `4px solid #597ef7` }}>
          <div style={{ fontSize: 12, color: '#888', marginBottom: 4 }}>综合摘要</div>
          <MarkdownContent>{data.summary}</MarkdownContent>
        </div>
      )}

      {/* 详细理由 */}
      {data.reason && (
        <div style={{ background: '#f8f9fa', borderRadius: 6, padding: '10px 14px',
          borderLeft: `4px solid ${style.border}` }}>
          <div style={{ fontSize: 12, color: '#888', marginBottom: 4 }}>详细判决理由</div>
          <MarkdownContent>{data.reason}</MarkdownContent>
        </div>
      )}
    </div>
  );
};

// 根据建议类型返回不同的颜色和图标
const getRecommendationTag = (recommendation) => {
  if (recommendation === '买入') {
    return { color: 'success', icon: <RiseOutlined /> };
  } else if (recommendation === '卖出') {
    return { color: 'error', icon: <FallOutlined /> };
  }
  return { color: 'default', icon: <DashOutlined /> };
};

const AiAnalysisDashboard = () => {
  const [analysisData, setAnalysisData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [singleStockResult, setSingleStockResult] = useState(null);
  const [searching, setSearching] = useState(false);

  const [selectedModel, setSelectedModel] = useState('deepseek-v4-pro');

  // AI 实时反馈相关状态
  const [analysisLogs, setAnalysisLogs] = useState([]);
  const [currentReason, setCurrentReason] = useState("");
  const socketRef = useRef(null);

  // 历史记录状态
  const [historyData, setHistoryData] = useState([]);
  const [historyTotal, setHistoryTotal] = useState(0);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyPage, setHistoryPage] = useState(1);
  const historyInitedRef = useRef(false);

  // 详情弹窗状态
  const [detailVisible, setDetailVisible] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailData, setDetailData] = useState(null);

  useEffect(() => {
    const fetchData = async () => {
      try {
        setLoading(true);
        const data = await getAiAnalysis();
        setAnalysisData(data);
      } catch (error) {
        console.error("获取AI分析数据失败:", error);
      } finally {
        setLoading(false);
      }
    };
    fetchData();

    // 历史记录：主内容加载完成后再触发，避免阻塞首屏
    if (!historyInitedRef.current) {
      historyInitedRef.current = true;
      setTimeout(() => fetchHistory(1), 0);
    }

    // 建立 Socket 连接
    const socket = io(SOCKET_IO_URL);
    socketRef.current = socket;

    socket.on('connect', () => {
      console.log('Connected to Socket.IO');
    });

    socket.on('ai_status', (data) => {
      setAnalysisLogs(prev => [...prev, { time: new Date().toLocaleTimeString(), msg: data.msg }]);
    });

    socket.on('ai_chunk', (data) => {
      setCurrentReason(prev => prev + data.text);
    });

    socket.on('ai_finish', (data) => {
      setSearching(false);
      // 后端返回的是 { result: { stock_details: [{...}] } }
      if (data.result && data.result.stock_details && data.result.stock_details.length > 0) {
        setSingleStockResult(data.result.stock_details[0]);
      } else {
        setSingleStockResult(data.result);
      }
      message.success('AI 分析全链路执行完毕');
    });

    socket.on('ai_error', (data) => {
      setSearching(false);
      message.error(`分析中断: ${data.msg}`);
    });

    return () => {
      socket.disconnect();
    };
  }, []);

  const openDetail = async (analysisId) => {
    setDetailData(null);
    setDetailVisible(true);
    setDetailLoading(true);
    try {
      const res = await getAiAnalysisDetail(analysisId);
      setDetailData(res.data || null);
    } catch (err) {
      message.error('获取详情失败');
    } finally {
      setDetailLoading(false);
    }
  };

  const fetchHistory = async (page = 1) => {
    setHistoryLoading(true);
    try {
      const result = await getAiAnalysisHistory(null, page, 5);
      setHistoryData(result.items || []);
      setHistoryTotal(result.total || 0);
      setHistoryPage(page);
    } catch (err) {
      console.error('获取历史分析记录失败:', err);
    } finally {
      setHistoryLoading(false);
    }
  };

  const handleSingleStockSearch = async (value) => {
    if (!value) {
      message.warning('请输入股票代码');
      return;
    }
    
    // 重置状态
    setAnalysisLogs([{ time: new Date().toLocaleTimeString(), msg: '正在初始化分析引擎...' }]);
    setCurrentReason("");
    setSingleStockResult(null);
    setSearching(true);

    try {
      const clientId = socketRef.current?.id;
      const result = await analyzeStock(value, clientId, selectedModel);
      // HTTP 请求返回的兜底：如果 socket 断开或者没收到 finish
      if (result) {
        setSingleStockResult(result);
        setSearching(false);
      }
    } catch (error) {
      console.error('分析请求发起失败:', error);
      setSearching(false);
      message.error('请求失败，请检查网络');
    }
  };

  // 保留 columns 供底部的“近期重点关注个股”列表使用
  const columns = [
    { title: '股票名称', dataIndex: 'name', key: 'name', width: 150, render: (text, record) => <Text strong>{record.code} {text}</Text> },
    { title: '现价', dataIndex: 'price', key: 'price', width: 100, align: 'center' },
    {
      title: '建议',
      dataIndex: 'recommendation',
      key: 'recommendation',
      width: 100,
      align: 'center',
      render: (text) => {
        const { color, icon } = getRecommendationTag(text);
        return <Tag color={color} icon={icon}>{text}</Tag>;
      }
    },
    { 
      title: '止盈/止损', 
      key: 'tp_sl',
      width: 150,
      align: 'center',
      render: (_, record) => (record.tp && record.sl) ? `${record.tp} / ${record.sl}` : '--'
    },
    { 
      title: '理由', 
      dataIndex: 'reason', 
      key: 'reason',
      render: (text) => <div style={{ whiteSpace: 'normal', wordBreak: 'break-all', textAlign: 'justify' }}>{text}</div>
    },
  ];

  if (loading) {
    return (
      <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '400px' }}>
        <Spin tip="正在加载AI分析数据..." size="large" />
      </div>
    );
  }

  return (
    <div style={{ maxWidth: '1200px', margin: 'auto' }}>
      <Row gutter={[24, 24]}>
        {/* 个股智能分析模块 */}
        <Col span={24}>
          <Card 
            bordered={false} 
            style={{ boxShadow: '0 4px 12px rgba(0,0,0,0.08)', background: '#f0f5ff' }}
            title={<Space><SearchOutlined /> AI 个股深度分析</Space>}
          >
            <Space direction="vertical" style={{ width: '100%' }} size="large">
              <Space wrap>
                <RobotOutlined style={{ color: '#722ed1' }} />
                <span style={{ color: '#555' }}>选择分析模型：</span>
                <Select
                  value={selectedModel}
                  onChange={setSelectedModel}
                  size="large"
                  style={{ width: '100%', maxWidth: 200 }}
                  disabled={searching}
                  options={[
                    { value: 'deepseek-v4-pro', label: 'DeepSeek V4 Pro' },
                    { value: 'doubao', label: '豆包 (Doubao)' },
                    { value: 'deepseek', label: 'DeepSeek V3' },
                  ]}
                />
              </Space>
              <Search
                placeholder="输入股票代码（如 000001）即刻开启AI智能诊断"
                allowClear
                enterButton="开始分析"
                size="large"
                onSearch={handleSingleStockSearch}
                loading={searching}
              />

              {/* 分析完成后的独立分析报告卡片 */}
              {singleStockResult && (
                <div style={{ marginTop: '10px', background: '#fff', padding: '24px', borderRadius: '8px', border: '1px solid #d6e4ff' }}>
                  {/* 报告头部：股票名与标签 */}
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '20px' }}>
                    <Title level={4} style={{ margin: 0 }}>
                      {singleStockResult.name} <Text type="secondary" style={{ fontSize: '16px', fontWeight: 'normal' }}>({singleStockResult.code})</Text>
                    </Title>
                    <Tag 
                      color={getRecommendationTag(singleStockResult.recommendation).color} 
                      icon={getRecommendationTag(singleStockResult.recommendation).icon}
                      style={{ fontSize: '14px', padding: '4px 12px', margin: 0 }}
                    >
                      {singleStockResult.recommendation}
                    </Tag>
                  </div>
                  
                  {/* 核心数据区 */}
                  <Descriptions column={{ xxl: 3, xl: 3, lg: 3, md: 3, sm: 1, xs: 1 }} bordered size="middle">
                    <Descriptions.Item label="当前现价">
                      <Text strong style={{ fontSize: '16px' }}>¥ {singleStockResult.price}</Text>
                    </Descriptions.Item>
                    <Descriptions.Item label="目标止盈价 (TP)">
                      <Text type="danger" strong>{singleStockResult.tp || '--'}</Text>
                    </Descriptions.Item>
                    <Descriptions.Item label="参考止损价 (SL)">
                      <Text type="success" strong>{singleStockResult.sl || '--'}</Text>
                    </Descriptions.Item>
                  </Descriptions>

                  <Divider dashed style={{ margin: '20px 0' }} />
                  
                  {/* 详细分析理由区 */}
                  <div>
                    <Title level={5} style={{ marginBottom: 12, color: '#1890ff' }}>
                      <BulbOutlined style={{ marginRight: 6 }}/> AI 分析最终结论
                    </Title>
                    <div style={{ 
                      backgroundColor: '#f8f9fa', 
                      padding: '16px', 
                      borderRadius: '6px',
                      borderLeft: '4px solid #1890ff'
                    }}>
                      <MarkdownContent style={{ fontSize: '15px' }}>
                        {singleStockResult.reason}
                      </MarkdownContent>
                    </div>
                  </div>
                </div>
              )}

              {/* 实时分析进度时间轴 */}
              {(searching || analysisLogs.length > 1) && (
                <div style={{ marginTop: '20px', padding: '16px', background: '#fff', borderRadius: '8px' }}>
                  <Title level={5} style={{ marginBottom: 16 }}>分析实时进度</Title>
                  <Timeline mode="left">
                    {analysisLogs.map((log, index) => (
                      <Timeline.Item 
                        key={index} 
                        color={index === analysisLogs.length - 1 && searching ? 'blue' : 'green'}
                      >
                        <Text type="secondary" style={{ fontSize: '12px' }}>[{log.time}]</Text> {log.msg}
                      </Timeline.Item>
                    ))}
                    {searching && (
                      <Timeline.Item dot={<LoadingOutlined style={{ fontSize: '16px' }} />} color="blue">
                        AI 正在深度思考中...
                      </Timeline.Item>
                    )}
                  </Timeline>
                </div>
              )}

              {/* 实时流式分析理由 */}
              {currentReason && (
                <Card title="AI 实时推理过程" size="small" style={{ marginTop: '10px' }}>
                  <MarkdownContent style={{ color: '#666' }}>
                    {currentReason}
                  </MarkdownContent>
                </Card>
              )}
            </Space>
          </Card>
        </Col>

        {/* 历史分析记录 */}
        <Col span={24}>
          <Card
            bordered={false}
            style={{ boxShadow: '0 4px 12px rgba(0,0,0,0.05)' }}
            title={<Space><HistoryOutlined /> AI 个股分析历史记录</Space>}
          >
            <Table
              loading={historyLoading}
              dataSource={historyData}
              rowKey="id"
              size="middle"
              scroll={{ x: 'max-content' }}
              pagination={{
                current: historyPage,
                pageSize: 5,
                total: historyTotal,
                showTotal: (total) => `共 ${total} 条`,
                onChange: (page) => fetchHistory(page),
                showSizeChanger: false,
              }}
              columns={[
                {
                  title: '股票',
                  key: 'stock',
                  width: 140,
                  render: (_, r) => <Text strong>{r.stock_code} {r.stock_name}</Text>,
                },
                {
                  title: '现价',
                  dataIndex: 'price',
                  key: 'price',
                  width: 90,
                  align: 'center',
                  render: (v) => v ? `¥${v}` : '--',
                },
                {
                  title: '建议',
                  dataIndex: 'recommendation',
                  key: 'recommendation',
                  width: 90,
                  align: 'center',
                  render: (text) => {
                    const { color, icon } = getRecommendationTag(text);
                    return <Tag color={color} icon={icon}>{text}</Tag>;
                  },
                },
                {
                  title: '止盈 / 止损',
                  key: 'tp_sl',
                  width: 130,
                  align: 'center',
                  render: (_, r) => (r.tp && r.sl) ? `${r.tp} / ${r.sl}` : '--',
                },
                {
                  title: '分析理由',
                  dataIndex: 'reason',
                  key: 'reason',
                  render: (text) => (
                    <Tooltip title={text} overlayStyle={{ maxWidth: 480 }}>
                      <div style={{ maxWidth: 400, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', cursor: 'pointer' }}>
                        {text}
                      </div>
                    </Tooltip>
                  ),
                },
                {
                  title: '分析时间',
                  dataIndex: 'created_at',
                  key: 'created_at',
                  width: 170,
                  align: 'center',
                },
                {
                  title: '操作',
                  key: 'action',
                  width: 90,
                  align: 'center',
                  render: (_, r) => (
                    <a onClick={() => openDetail(r.id)}>查看详情</a>
                  ),
                },
              ]}
            />
          </Card>
        </Col>

        {/* 全局市场分析 */}
        <Col span={24}>
          <Card bordered={false} style={{ boxShadow: '0 4px 12px rgba(0,0,0,0.05)' }}>
            <Title level={3}><BulbOutlined style={{ marginRight: '10px', color: '#faad14' }} />市场大势研判</Title>
            <Paragraph style={{ fontSize: '16px', lineHeight: '1.8', color: '#434343' }}>
              {analysisData?.market_analysis}
            </Paragraph>
          </Card>
        </Col>

        {/* 热门个股列表 (继续使用原来的 Table 渲染) */}
        <Col span={24}>
          <Card bordered={false} style={{ boxShadow: '0 4px 12px rgba(0,0,0,0.05)' }}>
            <Title level={3}>近期重点关注个股</Title>
            <Table
              dataSource={analysisData?.stock_details || []}
              columns={columns}
              rowKey="code"
              pagination={{ pageSize: 5 }}
              scroll={{ x: 'max-content' }}
            />
          </Card>
        </Col>
      </Row>

      {/* AI 分析详情弹窗 */}
      <Modal
        title="AI 分析过程详情"
        open={detailVisible}
        onCancel={() => setDetailVisible(false)}
        footer={null}
        width={800}
        styles={{ body: { maxHeight: '70vh', overflowY: 'auto' } }}
      >
        {detailLoading ? (
          <div style={{ textAlign: 'center', padding: '40px' }}>
            <Spin tip="加载中..." />
          </div>
        ) : detailData ? (
          <Tabs
            defaultActiveKey="news"
            items={[
              {
                key: 'news',
                label: '新闻分析',
                children: (
                  <div style={{ background: '#f8f9fa', padding: '16px', borderRadius: '6px', borderLeft: '4px solid #1890ff' }}>
                    <MarkdownContent>{detailData.news_summary || '暂无数据'}</MarkdownContent>
                  </div>
                ),
              },
              {
                key: 'technical',
                label: '技术面分析',
                children: (
                  <div style={{ background: '#f8f9fa', padding: '16px', borderRadius: '6px', borderLeft: '4px solid #52c41a' }}>
                    <MarkdownContent>{detailData.technical_view || '暂无数据'}</MarkdownContent>
                  </div>
                ),
              },
              {
                key: 'judge',
                label: '裁判终裁',
                children: (
                  <div style={{ background: '#f8f9fa', padding: '16px', borderRadius: '6px', borderLeft: '4px solid #fa8c16' }}>
                    <JudgeVerdictCard raw={detailData.judge_report} />
                  </div>
                ),
              },
            ]}
          />
        ) : (
          <div style={{ textAlign: 'center', padding: '40px', color: '#999' }}>暂无详情数据</div>
        )}
      </Modal>
    </div>
  );
};

export default AiAnalysisDashboard;