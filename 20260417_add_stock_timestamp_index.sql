-- 20260417_add_stock_timestamp_index.sql
-- 为 analysis_results 表添加联合索引，优化 get_stock_daily_analysis 慢查询风险
-- 影响查询：按 stock_code 过滤 + 按 timestamp 排序/分区

ALTER TABLE analysis_results
  ADD INDEX idx_stock_timestamp (stock_code, timestamp);
