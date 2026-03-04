CREATE TABLE `market_analysis_reports` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `market_summary` TEXT NOT NULL COMMENT '近期热点新闻对投资的分析建议(300字左右)',
    `hot_topics` JSON COMMENT '当时的机会题材快照',
    `bad_topics` JSON COMMENT '当时的风险题材快照',
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '分析时间',
    INDEX `idx_created_at` (`created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `stock_analysis_details` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `report_id` INT NOT NULL COMMENT '关联的主报告ID',
    `stock_code` VARCHAR(20) NOT NULL COMMENT '股票代码',
    `stock_name` VARCHAR(50) NOT NULL COMMENT '股票名称',
    `price` DECIMAL(10, 2) COMMENT '分析时价格',
    `recommendation` ENUM('买入', '观望', '卖出') NOT NULL COMMENT '投资建议',
    `tp` DECIMAL(10, 2) DEFAULT NULL COMMENT '止盈点 (Take Profit)',
    `sl` DECIMAL(10, 2) DEFAULT NULL COMMENT '止损点 (Stop Loss)',
    `reason` TEXT COMMENT '推荐理由',
    
    -- 索引优化
    INDEX `idx_report_id` (`report_id`),
    INDEX `idx_stock_code` (`stock_code`),
    CONSTRAINT `fk_report` FOREIGN KEY (`report_id`) REFERENCES `market_analysis_reports` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 新增：独立个股分析结果表
CREATE TABLE `individual_stock_ai_analysis` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `stock_code` VARCHAR(20) NOT NULL COMMENT '股票代码',
    `stock_name` VARCHAR(50) NOT NULL COMMENT '股票名称',
    `price` DECIMAL(10, 2) COMMENT '当前价格',
    `recommendation` ENUM('买入', '观望', '卖出') NOT NULL COMMENT '建议',
    `tp` DECIMAL(10, 2) DEFAULT NULL COMMENT '止盈位',
    `sl` DECIMAL(10, 2) DEFAULT NULL COMMENT '止损位',
    `reason` TEXT COMMENT '理由',
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX `idx_stock_code` (`stock_code`),
    INDEX `idx_created_at` (`created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
