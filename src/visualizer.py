# src/visualizer.py
import logging
import matplotlib.pyplot as plt
import pandas as pd
from io import BytesIO

logger = logging.getLogger(__name__)


def create_stock_chart(stock_code: str, stock_name: str, historical_data: pd.DataFrame) -> BytesIO:
    """创建股票走势图表"""
    try:
        try:
            plt.rcParams['font.sans-serif'] = ['Heiti TC']
            plt.rcParams['axes.unicode_minus'] = False
        except Exception as e:
            logger.warning(f"设置字体失败: {e}, 可能无法正确显示中文。")
        plt.style.use('seaborn-v0_8-darkgrid')
        fig, axes = plt.subplots(3, 1, figsize=(12, 10), gridspec_kw={'height_ratios': [3, 1, 1]})

        ax1 = axes[0]
        if 'close' in historical_data.columns:
            ax1.plot(historical_data.index, historical_data['close'], label='收盘价', linewidth=2, color='#1f77b4')

        for period, color in [(5, '#ff7f0e'), (10, '#2ca02c'), (20, '#d62728')]:
            ma_key = f'ma{period}'
            if ma_key in historical_data.columns:
                ax1.plot(historical_data.index, historical_data[ma_key], label=f'MA{period}', linewidth=1, color=color, alpha=0.7)

        ax1.set_title(f'{stock_name} ({stock_code}) 价格走势', fontsize=14, fontweight='bold')
        ax1.set_ylabel('价格 (元)', fontsize=10)
        ax1.legend(loc='upper left', fontsize=9)
        ax1.grid(True, alpha=0.3)

        ax2 = axes[1]
        if 'volume' in historical_data.columns:
            ax2.bar(historical_data.index, historical_data['volume'], color='skyblue', alpha=0.7)
            ax2.set_ylabel('成交量', fontsize=10)
            ax2.grid(True, alpha=0.3)

        ax3 = axes[2]
        if 'rsi' in historical_data.columns:
            ax3.plot(historical_data.index, historical_data['rsi'], label='RSI', linewidth=1.5, color='#9467bd')
            ax3.axhline(y=70, color='r', linestyle='--', alpha=0.5, label='超买线')
            ax3.axhline(y=30, color='g', linestyle='--', alpha=0.5, label='超卖线')
            ax3.axhline(y=50, color='gray', linestyle='-', alpha=0.3)
            ax3.set_ylabel('RSI', fontsize=10)
            ax3.set_xlabel('日期', fontsize=10)
            ax3.legend(loc='upper left', fontsize=8)
            ax3.set_ylim(0, 100)
            ax3.grid(True, alpha=0.3)

        plt.tight_layout()

        img_buffer = BytesIO()
        plt.savefig(img_buffer, format='png', dpi=100, bbox_inches='tight')
        img_buffer.seek(0)
        plt.close(fig)

        return img_buffer

    except Exception as e:
        logger.error(f"创建图表失败: {e}")
        return None


def create_technical_chart(indicators_df: pd.DataFrame, stock_name: str) -> BytesIO:
    """创建技术指标图表"""
    try:
        try:
            plt.rcParams['font.sans-serif'] = ['Heiti TC']
            plt.rcParams['axes.unicode_minus'] = False
        except Exception as e:
            logger.warning(f"设置字体失败: {e}, 可能无法正确显示中文。")
        fig, axes = plt.subplots(2, 2, figsize=(12, 8))
        fig.suptitle(f'{stock_name} 技术指标分析', fontsize=14, fontweight='bold')

        ax1 = axes[0, 0]
        if 'macd' in indicators_df.columns and 'macd_signal' in indicators_df.columns:
            ax1.plot(indicators_df.index, indicators_df['macd'], label='MACD', linewidth=1.5, color='blue')
            ax1.plot(indicators_df.index, indicators_df['macd_signal'], label='Signal', linewidth=1.5, color='red')
            if 'macd_hist' in indicators_df.columns:
                ax1.bar(indicators_df.index, indicators_df['macd_hist'],
                        color=['green' if x >= 0 else 'red' for x in indicators_df['macd_hist']], alpha=0.5)
            ax1.set_title('MACD指标')
            ax1.legend(fontsize=8)
            ax1.grid(True, alpha=0.3)

        ax2 = axes[0, 1]
        if all(col in indicators_df.columns for col in ['boll_upper', 'boll_middle', 'boll_lower']):
            ax2.plot(indicators_df.index, indicators_df['boll_upper'], label='上轨', linewidth=1, color='red', alpha=0.7)
            ax2.plot(indicators_df.index, indicators_df['boll_middle'], label='中轨', linewidth=1.5, color='blue')
            ax2.plot(indicators_df.index, indicators_df['boll_lower'], label='下轨', linewidth=1, color='green', alpha=0.7)
            if 'close' in indicators_df.columns:
                ax2.fill_between(indicators_df.index, indicators_df['boll_upper'], indicators_df['boll_lower'],
                                 alpha=0.1, color='gray')
            ax2.set_title('布林带')
            ax2.legend(fontsize=8)
            ax2.grid(True, alpha=0.3)

        ax3 = axes[1, 0]
        if 'rsi' in indicators_df.columns:
            ax3.plot(indicators_df.index, indicators_df['rsi'], label='RSI', linewidth=1.5, color='purple')
            ax3.axhline(y=70, color='r', linestyle='--', alpha=0.5)
            ax3.axhline(y=30, color='g', linestyle='--', alpha=0.5)
            ax3.axhline(y=50, color='gray', linestyle='-', alpha=0.3)
            ax3.set_ylim(0, 100)
            ax3.set_title('RSI相对强弱指数')
            ax3.legend(fontsize=8)
            ax3.grid(True, alpha=0.3)

        ax4 = axes[1, 1]
        if 'volume' in indicators_df.columns:
            ax4.bar(indicators_df.index, indicators_df['volume'], color='skyblue', alpha=0.7)
            if 'vol_ma5' in indicators_df.columns:
                ax4.plot(indicators_df.index, indicators_df['vol_ma5'], label='5日均量', linewidth=1.5, color='red')
            ax4.set_title('成交量分析')
            ax4.legend(fontsize=8)
            ax4.grid(True, alpha=0.3)

        plt.tight_layout()

        img_buffer = BytesIO()
        plt.savefig(img_buffer, format='png', dpi=100, bbox_inches='tight')
        img_buffer.seek(0)
        plt.close(fig)

        return img_buffer

    except Exception as e:
        logger.error(f"创建技术指标图表失败: {e}")
        return None
