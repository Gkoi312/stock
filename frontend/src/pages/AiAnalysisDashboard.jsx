// /Users/zhangtengda/quanlai/frontend/src/pages/AiAnalysisDashboard.jsx
import React, { useState, useEffect } from 'react';
import { getAiAnalysis, analyzeStock } from '../services/api';
import { Card, Table, Spin, Typography, Tag, Row, Col, Input, Space, message } from 'antd';
import { RiseOutlined, FallOutlined, DashOutlined, BulbOutlined, SearchOutlined } from '@ant-design/icons';

const { Title, Paragraph, Text } = Typography;
const { Search } = Input;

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
  }, []);

  const handleSingleStockSearch = async (value) => {
    if (!value) {
      message.warning('请输入股票代码');
      return;
    }
    try {
      setSearching(true);
      const result = await analyzeStock(value);
      setSingleStockResult(result);
      message.success(`成功获取股票 ${value} 的AI分析结果`);
    } catch (error) {
      message.error('个股分析失败');
    } finally {
      setSearching(false);
    }
  };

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
      // 移除 ellipsis，改用自动换行以显示完整内容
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
              <Search
                placeholder="输入股票代码（如 000001）即刻开启AI智能诊断"
                allowClear
                enterButton="开始分析"
                size="large"
                onSearch={handleSingleStockSearch}
                loading={searching}
              />
              
              {singleStockResult && (
                <div style={{ marginTop: '10px', background: '#fff', padding: '16px', borderRadius: '8px', border: '1px solid #d6e4ff' }}>
                  <Table
                    dataSource={[singleStockResult]}
                    columns={columns}
                    pagination={false}
                    rowKey="code"
                    size="middle"
                  />
                </div>
              )}
            </Space>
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

        {/* 热门个股列表 */}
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
    </div>
  );
};

export default AiAnalysisDashboard;
