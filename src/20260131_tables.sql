CREATE TABLE IF NOT EXISTS sector_daily_performance (
    id INT AUTO_INCREMENT PRIMARY KEY,
    sector_code VARCHAR(20) NOT NULL COMMENT '板块代码 (如 BK0123)',
    sector_name VARCHAR(50) NOT NULL COMMENT '板块名称 (如 固态电池)',
    trade_date DATE NOT NULL COMMENT '交易日期',
    
    -- 核心行情数据
    open_price DECIMAL(10, 2),
    high_price DECIMAL(10, 2),
    low_price DECIMAL(10, 2),
    close_price DECIMAL(10, 2) COMMENT '板块指数点位',
    change_pct DECIMAL(10, 2) COMMENT '板块涨跌幅 (%)',
    
    -- 量能与资金 (监控重点)
    volume BIGINT COMMENT '成交量',
    amount DECIMAL(20, 2) COMMENT '成交额',
    turnover_rate DECIMAL(10, 2) COMMENT '换手率 (%)',
    net_inflow DECIMAL(20, 2) COMMENT '主力净流入金额',
    
    -- 领涨信息 (快速定位龙头)
    leading_stock_code VARCHAR(20) COMMENT '该板块今日领涨股代码',
    leading_stock_name VARCHAR(50) COMMENT '该板块今日领涨股名称',
    leading_stock_change DECIMAL(10, 2) COMMENT '领涨股涨幅',
    
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    
    -- 索引优化
    UNIQUE KEY uk_sector_date (sector_code, trade_date),
    INDEX idx_trade_date (trade_date),
    INDEX idx_change_pct (change_pct), -- 用于查询今日涨幅榜
    INDEX idx_net_inflow (net_inflow)  -- 用于查询资金流入榜
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='板块每日行情监控表';


CREATE TABLE IF NOT EXISTS stock_sector_mapping (
    id INT AUTO_INCREMENT PRIMARY KEY,
    stock_code VARCHAR(20) NOT NULL COMMENT '股票代码',
    stock_name VARCHAR(50) NOT NULL COMMENT '股票名称',
    sector_code VARCHAR(20) NOT NULL COMMENT '板块代码',
    sector_name VARCHAR(50) NOT NULL COMMENT '板块名称',
    
    -- 可选：权重或相关性
    is_core_member BOOLEAN DEFAULT FALSE COMMENT '是否为该板块的核心成分股/龙头',
    
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    
    -- 索引优化
    UNIQUE KEY uk_stock_sector (stock_code, sector_code), -- 防止重复映射
    INDEX idx_stock_code (stock_code), -- 查股票属于哪些板块
    INDEX idx_sector_code (sector_code) -- 查板块包含哪些股票
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='股票与板块关联表';