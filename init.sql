CREATE TABLE technical_indicators (
      id INT AUTO_INCREMENT PRIMARY KEY,
      stock_code VARCHAR(20) NOT NULL,
      calc_date DATE NOT NULL,
      open DECIMAL(10, 2),
      high DECIMAL(10, 2),
      low DECIMAL(10, 2),
      close DECIMAL(10, 2),
      volume BIGINT,
      ma5 DECIMAL(10, 2),
      ma10 DECIMAL(10, 2),
      ma20 DECIMAL(10, 2),
      ma60 DECIMAL(10, 2),
      rsi DECIMAL(10, 2),
      macd DECIMAL(10, 4),
      macd_signal DECIMAL(10, 4),
      macd_hist DECIMAL(10, 4),
      boll_upper DECIMAL(10, 2),
      boll_middle DECIMAL(10, 2),
      boll_lower DECIMAL(10, 2),
      atr DECIMAL(10, 4),
      created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
      UNIQUE KEY uk_stock_date (stock_code, calc_date)
  ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

  CREATE TABLE IF NOT EXISTS stock_daily_data (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    stock_code VARCHAR(10) NOT NULL,
                    trade_date DATE NOT NULL,
                    open_price DECIMAL(10, 2),
                    high_price DECIMAL(10, 2),
                    low_price DECIMAL(10, 2),
                    close_price DECIMAL(10, 2),
                    volume BIGINT,
                    amount DECIMAL(15, 2),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE KEY uk_stock_date (stock_code, trade_date),
                    INDEX idx_trade_date (trade_date)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE IF NOT EXISTS system_logs (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    log_time DATETIME NOT NULL,
                    level VARCHAR(10),
                    module VARCHAR(50),
                    message TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    INDEX idx_log_time (log_time),
                    INDEX idx_level (level)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS signals_history (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    timestamp DATETIME NOT NULL,
                    stock_code VARCHAR(10) NOT NULL,
                    signal_type VARCHAR(20),
                    signal_strength VARCHAR(10),
                    price DECIMAL(10, 2),
                    reason TEXT,
                    notified BOOLEAN DEFAULT FALSE,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    INDEX idx_stock_code (stock_code),
                    INDEX idx_signal_type (signal_type),
                    INDEX idx_timestamp (timestamp)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS analysis_results (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    timestamp DATETIME NOT NULL,
                    stock_code VARCHAR(10) NOT NULL,
                    stock_name VARCHAR(50) NOT NULL,
                    price DECIMAL(10, 2),
                    change_pct DECIMAL(6, 2),
                    tech_score DECIMAL(5, 1),
                    signall VARCHAR(20),
                    position VARCHAR(50),
                    risk_level VARCHAR(10),
                    indicators_json JSON,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    INDEX idx_stock_code (stock_code),
                    INDEX idx_timestamp (timestamp),
                    INDEX idx_signal (signall)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- New table for monitored stocks
CREATE TABLE IF NOT EXISTS monitored_stocks (
    id INT AUTO_INCREMENT PRIMARY KEY,
    stock_code VARCHAR(10) NOT NULL UNIQUE,
    stock_name VARCHAR(50),
    status ENUM('active', 'inactive') NOT NULL DEFAULT 'active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- New table for users
CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(50) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
