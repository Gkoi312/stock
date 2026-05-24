import React, { useState, useEffect, useRef } from 'react';
import { Row, Col, Card, Tag, Table, Typography, Divider, Badge, Spin, Button, Modal, Select, Pagination } from 'antd';
import {
  ArrowUpOutlined, ArrowDownOutlined, MinusOutlined,
  FireOutlined, RobotOutlined, WalletOutlined, FundOutlined, ThunderboltOutlined,
} from '@ant-design/icons';
import ReactMarkdown from 'react-markdown';
import { getMarketIndices, getMarketNews, getPortfolios, getDailyPicks } from '../services/api';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:5000/api';

const { Title, Text } = Typography;


// ── 工具组件 ──────────────────────────────────────────────────────────────────

const ChangeText = ({ val, suffix = '' }) => {
  if (val > 0) return <span style={{ color: '#f5222d' }}><ArrowUpOutlined /> +{val}{suffix}</span>;
  if (val < 0) return <span style={{ color: '#52c41a' }}><ArrowDownOutlined /> {val}{suffix}</span>;
  return <span style={{ color: '#888' }}><MinusOutlined /> {val}{suffix}</span>;
};

const RecTag = ({ rec }) => {
  const map = { '买入': 'success', '观望': 'warning', '卖出': 'error' };
  return <Tag color={map[rec] || 'default'}>{rec}</Tag>;
};

// ── 大盘指数 ──────────────────────────────────────────────────────────────────

const IndexPanel = ({ data, loading }) => (
  <Spin spinning={loading}>
    <Row gutter={[12, 12]}>
      {data.map(idx => {
        const up = idx.pct_change >= 0;
        return (
          <Col xs={12} sm={12} md={6} key={idx.index_code}>
            <Card
              size="small"
              style={{
                borderTop: `3px solid ${up ? '#f5222d' : '#52c41a'}`,
                borderRadius: 8,
              }}
              styles={{ body: { padding: '12px 16px' } }}
            >
              <div style={{ fontSize: 12, color: '#888', marginBottom: 4 }}>{idx.index_name}</div>
              <div style={{ fontSize: 22, fontWeight: 700, color: up ? '#f5222d' : '#52c41a' }}>
                {Number(idx.current).toLocaleString()}
              </div>
              <div style={{ marginTop: 4, fontSize: 13 }}>
                <ChangeText val={Number(idx.change_val).toFixed(2)} /> &nbsp;
                <ChangeText val={Number(idx.pct_change).toFixed(2)} suffix="%" />
              </div>
            </Card>
          </Col>
        );
      })}
    </Row>
  </Spin>
);

// ── 热点新闻 ──────────────────────────────────────────────────────────────────

const PAGE_SIZE = 5;

const NewsItem = ({ n }) => {
  const [expanded, setExpanded] = useState(false);
  return (
    <div style={{ display: 'flex', alignItems: 'flex-start', gap: 8, padding: '10px 0' }}>
      <Text type="secondary" style={{ fontSize: 12, minWidth: 36, paddingTop: 2 }}>{n.pub_time || ''}</Text>
      <div style={{ flex: 1 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 2 }}>
          <Tag style={{ margin: 0, fontSize: 11 }}>{n.source}</Tag>
          {n.is_hot && <Badge status="processing" text={<span style={{ fontSize: 11, color: '#fa8c16' }}>热</span>} />}
        </div>
        <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 8 }}>
          <Text style={{ fontSize: 13, lineHeight: '1.5', flex: 1 }}>{n.title}</Text>
          {n.content && (
            <Text
              type="secondary"
              style={{ fontSize: 11, cursor: 'pointer', whiteSpace: 'nowrap', marginTop: 2 }}
              onClick={() => setExpanded(v => !v)}
            >
              {expanded ? '收起' : '展开'}
            </Text>
          )}
        </div>
        {expanded && n.content && (
          <div style={{
            marginTop: 6,
            fontSize: 12,
            color: '#555',
            lineHeight: '1.7',
            background: '#f6f8fa',
            borderRadius: 6,
            padding: '8px 10px',
          }}>
            {n.content}
          </div>
        )}
      </div>
    </div>
  );
};

const NewsPanel = ({ data, loading }) => {
  const [page, setPage] = useState(1);
  const pageData = data.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  return (
    <Card
      title={<span><FireOutlined style={{ color: '#fa8c16', marginRight: 6 }} />热点新闻</span>}
      size="small"
      style={{ height: '100%' }}
      styles={{ body: { padding: '0 16px' } }}
    >
      <Spin spinning={loading}>
        {data.length === 0 && !loading && (
          <div style={{ padding: '16px 0', color: '#888', textAlign: 'center' }}>暂无新闻</div>
        )}
        {pageData.map((n, i) => (
          <div key={n.id || i}>
            <NewsItem n={n} />
            {i < pageData.length - 1 && <Divider style={{ margin: 0 }} />}
          </div>
        ))}
        {data.length > PAGE_SIZE && (
          <div style={{ textAlign: 'center', padding: '12px 0 4px' }}>
            <Pagination
              current={page}
              pageSize={PAGE_SIZE}
              total={data.length}
              onChange={setPage}
              size="small"
              showSizeChanger={false}
            />
          </div>
        )}
      </Spin>
    </Card>
  );
};

// ── AI 荐股 ───────────────────────────────────────────────────────────────────

const AiStockPanel = ({ data, loading }) => (
  <Card
    title={<span><RobotOutlined style={{ color: '#1677ff', marginRight: 6 }} />AI 荐股</span>}
    size="small"
    style={{ height: '100%' }}
    styles={{ body: { padding: '0 12px' } }}
  >
    <Spin spinning={loading}>
      {data.length === 0 && !loading && (
        <div style={{ padding: '16px 0', color: '#888', textAlign: 'center' }}>暂无荐股数据</div>
      )}
      {data.map((s, i) => (
        <div key={`${s.stock_code}-${i}`}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '10px 0' }}>
            <div>
              <div style={{ fontWeight: 600, fontSize: 14 }}>
                {s.stock_name}
                <Text type="secondary" style={{ fontSize: 12, marginLeft: 6 }}>{s.stock_code}</Text>
              </div>
              <div style={{ fontSize: 12, color: '#888', marginTop: 2 }}>{s.reason}</div>
            </div>
            <div style={{ textAlign: 'right' }}>
              <Text type="secondary" style={{ fontSize: 11 }}>{s.pick_date}</Text>
            </div>
          </div>
          {i < data.length - 1 && <Divider style={{ margin: 0 }} />}
        </div>
      ))}
    </Spin>
  </Card>
);

// ── 持仓面板 ──────────────────────────────────────────────────────────────────

const PortfolioPanel = ({ data, loading }) => {
  const [modalOpen, setModalOpen] = useState(false);
  const [streaming, setStreaming] = useState(false);
  const [analysisText, setAnalysisText] = useState('');
  const [selectedAccount, setSelectedAccount] = useState(null);
  const esRef = useRef(null);
  const bufferRef = useRef('');   // token 缓冲，避免每个 token 触发一次 re-render
  const rafRef = useRef(null);
  const bottomRef = useRef(null);

  const totalFunds = data.reduce((s, p) => s + Number(p.available_funds || 0), 0);

  const allHoldings = data.flatMap(p =>
    (p.holdings || []).map(h => ({
      ...h,
      key: `${p.account_id}-${h.stock_code}`,
      account_name: p.account_name,
    }))
  );

  const accountOptions = data.map(p => ({
    value: p.account_id,
    label: p.account_name || p.account_id,
  }));

  const flushBuffer = () => {
    if (bufferRef.current) {
      const chunk = bufferRef.current;
      bufferRef.current = '';
      setAnalysisText(prev => prev + chunk);
    }
    rafRef.current = null;
  };

  const runAnalysis = () => {
    const accountId = selectedAccount || data[0]?.account_id;
    if (!accountId) return;
    const token = localStorage.getItem('token');
    bufferRef.current = '';
    setAnalysisText('');
    setStreaming(true);
    if (esRef.current) esRef.current.close();

    const es = new EventSource(
      `${API_BASE_URL}/advisor/stream?account_id=${accountId}&model=deepseek-v4-pro&token=${token}`
    );
    esRef.current = es;

    es.onmessage = (e) => {
      const event = JSON.parse(e.data);
      if (event.type === 'token') {
        bufferRef.current += event.content;
        if (!rafRef.current) {
          rafRef.current = requestAnimationFrame(flushBuffer);
        }
      } else if (event.type === 'done' || event.type === 'error') {
        if (rafRef.current) { cancelAnimationFrame(rafRef.current); rafRef.current = null; }
        if (bufferRef.current) { setAnalysisText(prev => prev + bufferRef.current); bufferRef.current = ''; }
        if (event.type === 'error') setAnalysisText(prev => prev + `\n\n错误：${event.content}`);
        setStreaming(false);
        es.close();
      }
    };
    es.onerror = () => {
      if (rafRef.current) { cancelAnimationFrame(rafRef.current); rafRef.current = null; }
      setStreaming(false);
      es.close();
    };
  };

  // 自动滚动到底部
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [analysisText]);

  const openModal = () => {
    setAnalysisText('');
    setModalOpen(true);
  };

  const closeModal = () => {
    setModalOpen(false);
    setStreaming(false);
    if (rafRef.current) { cancelAnimationFrame(rafRef.current); rafRef.current = null; }
    if (esRef.current) { esRef.current.close(); esRef.current = null; }
  };

  const columns = [
    { title: '股票', key: 'name', render: (_, r) => <span><b>{r.stock_name}</b> <Text type="secondary" style={{ fontSize: 12 }}>{r.stock_code}</Text></span> },
    { title: '持仓', dataIndex: 'quantity', align: 'right', render: v => `${v}股` },
    { title: '成本', dataIndex: 'cost_price', align: 'right', render: v => `¥${Number(v).toFixed(2)}` },
    { title: '账户', dataIndex: 'account_name', align: 'right' },
  ];

  return (
    <>
      <Card
        title={<span><WalletOutlined style={{ color: '#722ed1', marginRight: 6 }} />持仓面板</span>}
        size="small"
        extra={
          <span style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
            <span style={{ fontSize: 13 }}>
              可用资金&nbsp;
              <b style={{ color: '#1677ff' }}>¥{totalFunds.toLocaleString('zh-CN', { minimumFractionDigits: 2 })}</b>
            </span>
            <Button
              type="primary"
              size="small"
              icon={<ThunderboltOutlined />}
              disabled={data.length === 0}
              onClick={openModal}
            >
              持仓分析
            </Button>
          </span>
        }
      >
        <Spin spinning={loading}>
          <Table
            dataSource={allHoldings}
            columns={columns}
            pagination={false}
            size="small"
            scroll={{ x: 'max-content' }}
            locale={{ emptyText: '暂无持仓数据' }}
          />
        </Spin>
      </Card>

      <Modal
        title={<span><ThunderboltOutlined style={{ color: '#1677ff', marginRight: 6 }} />AI 持仓分析</span>}
        open={modalOpen}
        onCancel={closeModal}
        footer={null}
        width={680}
        destroyOnClose
      >
        {accountOptions.length > 1 && (
          <Select
            style={{ width: '100%', marginBottom: 12 }}
            placeholder="选择账户"
            options={accountOptions}
            value={selectedAccount}
            onChange={setSelectedAccount}
          />
        )}
        <Button
          type="primary"
          icon={<ThunderboltOutlined />}
          loading={streaming}
          onClick={runAnalysis}
          style={{ marginBottom: 16 }}
          block
        >
          {streaming ? '分析中...' : '开始分析'}
        </Button>
        {analysisText && (
          <div style={{
            background: '#f6f8fa',
            borderRadius: 8,
            padding: '12px 16px',
            maxHeight: 440,
            overflowY: 'auto',
          }}>
            <div className="md-content">
              <ReactMarkdown>{analysisText + (streaming ? ' ▌' : '')}</ReactMarkdown>
            </div>
            <div ref={bottomRef} />
          </div>
        )}
      </Modal>
    </>
  );
};

// ── 主页 ──────────────────────────────────────────────────────────────────────

const HomePage = () => {
  const [indices, setIndices] = useState([]);
  const [indicesLoading, setIndicesLoading] = useState(true);
  const [news, setNews] = useState([]);
  const [newsLoading, setNewsLoading] = useState(true);
  const [picks, setPicks] = useState([]);
  const [picksLoading, setPicksLoading] = useState(true);
  const [portfolios, setPortfolios] = useState([]);
  const [portfolioLoading, setPortfolioLoading] = useState(true);

  useEffect(() => {
    getMarketIndices()
      .then(res => setIndices(res.data || []))
      .catch(() => setIndices([]))
      .finally(() => setIndicesLoading(false));

    getMarketNews(20)
      .then(res => setNews(res.data || []))
      .catch(() => setNews([]))
      .finally(() => setNewsLoading(false));

    getDailyPicks(3)
      .then(res => setPicks(res.data || []))
      .catch(() => setPicks([]))
      .finally(() => setPicksLoading(false));

    getPortfolios()
      .then(res => setPortfolios(res.data || []))
      .catch(() => setPortfolios([]))
      .finally(() => setPortfolioLoading(false));
  }, []);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      {/* 大盘指数 */}
      <div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 10 }}>
          <FundOutlined style={{ color: '#1677ff' }} />
          <Title level={5} style={{ margin: 0 }}>大盘指数</Title>
        </div>
        <IndexPanel data={indices} loading={indicesLoading} />
      </div>

      {/* 热点新闻 + AI 荐股 */}
      <Row gutter={16}>
        <Col xs={24} lg={15}><NewsPanel data={news} loading={newsLoading} /></Col>
        <Col xs={24} lg={9} style={{ marginTop: window.innerWidth < 992 ? 16 : 0 }}>
          <AiStockPanel data={picks} loading={picksLoading} />
        </Col>
      </Row>

      {/* 持仓面板 */}
      <PortfolioPanel data={portfolios} loading={portfolioLoading} />
    </div>
  );
};

export default HomePage;
