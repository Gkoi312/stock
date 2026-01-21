# src/technical_analysis.py
import logging
import pandas as pd
import numpy as np
import traceback

logger = logging.getLogger(__name__)


class TechnicalAnalyzer:
    """技术指标分析器"""

    def calculate_all(self, df: pd.DataFrame) -> pd.DataFrame:
        """计算所有技术指标"""
        if df.empty or len(df) < 20:
            logger.warning(f"数据量不足: {len(df)}个数据点，无法计算完整指标")
            return df

        result_df = df.copy()

        try:
            required_cols = ['open', 'high', 'low', 'close', 'volume']
            for col in required_cols:
                if col in result_df.columns:
                    result_df[col] = result_df[col].astype(float)
                else:
                    logger.error(f"数据中缺少'{col}'列")
                    return result_df

            result_df['ma5'] = result_df['close'].rolling(window=5, min_periods=1).mean()
            result_df['ma10'] = result_df['close'].rolling(window=10, min_periods=1).mean()
            result_df['ma20'] = result_df['close'].rolling(window=20, min_periods=1).mean()
            result_df['ma60'] = result_df['close'].rolling(window=60, min_periods=1).mean()

            result_df['ema12'] = result_df['close'].ewm(span=12, adjust=False, min_periods=1).mean()
            result_df['ema26'] = result_df['close'].ewm(span=26, adjust=False, min_periods=1).mean()

            result_df['macd'] = result_df['ema12'] - result_df['ema26']
            result_df['macd_signal'] = result_df['macd'].ewm(span=9, adjust=False, min_periods=1).mean()
            result_df['macd_hist'] = result_df['macd'] - result_df['macd_signal']

            result_df['rsi'] = self._calculate_rsi(result_df['close'], 14)

            result_df['boll_middle'] = result_df['close'].rolling(window=20, min_periods=1).mean()
            bb_std = result_df['close'].rolling(window=20, min_periods=1).std(ddof=0)
            result_df['boll_upper'] = result_df['boll_middle'] + 2 * bb_std
            result_df['boll_lower'] = result_df['boll_middle'] - 2 * bb_std

            with np.errstate(divide='ignore', invalid='ignore'):
                result_df['bb_position'] = (result_df['close'] - result_df['boll_lower']) / \
                                           (result_df['boll_upper'] - result_df['boll_lower'])
            result_df['bb_position'] = result_df['bb_position'].clip(0, 1)

            if all(col in result_df.columns for col in ['high', 'low', 'close']):
                result_df['atr'] = self._calculate_atr(result_df['high'], result_df['low'], result_df['close'], 14)
            else:
                result_df['atr'] = np.nan

            if 'volume' in result_df.columns:
                result_df['vol_ma5'] = result_df['volume'].rolling(window=5, min_periods=1).mean()

            logger.info(f"成功计算技术指标，数据量: {len(result_df)}，非空值统计:")
            for col in ['ma5', 'ma10', 'ma20', 'rsi', 'macd', 'boll_upper', 'atr']:
                if col in result_df.columns:
                    non_null = result_df[col].notna().sum()
                    logger.info(f"  {col}: {non_null}/{len(result_df)} 非空值")

        except Exception as e:
            logger.error(f"计算技术指标时出错: {e}")
            logger.error(traceback.format_exc())

        return result_df

    def _calculate_rsi(self, prices: pd.Series, period: int = 14) -> pd.Series:
        """计算RSI"""
        if len(prices) < period + 1:
            logger.warning(f"数据长度({len(prices)})不足计算RSI({period})，返回NaN")
            return pd.Series([np.nan] * len(prices), index=prices.index)

        try:
            prices = prices.astype(float)
            delta = prices.diff()
            gain = (delta.where(delta > 0, 0)).rolling(window=period, min_periods=1).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(window=period, min_periods=1).mean()

            with np.errstate(divide='ignore', invalid='ignore'):
                rs = gain / loss
                rsi = 100 - (100 / (1 + rs))

            rsi = rsi.fillna(50)
            rsi = rsi.clip(0, 100)

            return rsi
        except Exception as e:
            logger.error(f"计算RSI时出错: {e}")
            return pd.Series([np.nan] * len(prices), index=prices.index)

    def _calculate_atr(self, high: pd.Series, low: pd.Series,
                       close: pd.Series, period: int = 14) -> pd.Series:
        """计算ATR"""
        if len(high) < period + 1:
            logger.warning(f"数据长度({len(high)})不足计算ATR({period})，返回NaN")
            return pd.Series([np.nan] * len(high), index=high.index)

        try:
            high = high.astype(float)
            low = low.astype(float)
            close = close.astype(float)

            tr1 = high - low
            tr2 = abs(high - close.shift())
            tr3 = abs(low - close.shift())
            tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
            atr = tr.rolling(window=period, min_periods=1).mean()
            return atr
        except Exception as e:
            logger.error(f"计算ATR时出错: {e}")
            return pd.Series([np.nan] * len(high), index=high.index)
