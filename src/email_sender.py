# src/email_sender.py
import logging
import smtplib
from datetime import datetime, timedelta
from email.mime.application import MIMEApplication
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from io import BytesIO
from typing import Dict
import pandas as pd

logger = logging.getLogger(__name__)


def generate_html_report(analysis_results: Dict, config: Dict) -> str:
        """生成HTML格式的报告"""

        # 生成汇总表格HTML
        summary_table = '''
        <table border="1" style="border-collapse: collapse; width: 100%; margin: 15px 0;">
            <tr style="background-color: #4CAF50; color: white;">
                <th style="padding: 10px;">股票</th>
                <th style="padding: 10px;">当前价</th>
                <th style="padding: 10px;">涨跌幅</th>
                <th style="padding: 10px;">技术评分</th>
                <th style="padding: 10px;">交易信号</th>
                <th style="padding: 10px;">风险等级</th>
                <th style="padding: 10px;">关键指标</th>
            </tr>
        '''

        for code, result in analysis_results.items():
            if 'error' in result:
                continue

            stock_info = result['stock_info']
            technical = result['technical']

            # 根据信号设置颜色
            signal_color = {
                'STRONG_BUY': '#00FF00',
                'BUY': '#90EE90',
                'HOLD': '#FFFF00',
                'SELL': '#FFA500',
                'STRONG_SELL': '#FF0000'
            }.get(technical['signall'], '#CCCCCC')

            # 根据风险设置颜色
            risk_color = {
                '低': '#00FF00',
                '中': '#FFFF00',
                '高': '#FF0000'
            }.get(technical['risk_level'], '#CCCCCC')

            # 关键指标
            indicators = technical['indicators']
            key_metrics = f"RSI: {indicators.get('rsi', 0):.1f}<br>MA5: {indicators.get('ma5', 0):.2f}<br>MACD: {indicators.get('macd', 0):.4f}<br>VOLUME: {indicators.get('volume', 0)}"
            summary_table += f'''
            <tr>
                <td style="padding: 8px;"><b>{stock_info['name']}</b><br>({code})</td>
                <td style="padding: 8px;">¥{stock_info['price']:.2f}</td>
                <td style="padding: 8px; color: {'red' if stock_info['change_pct'] < 0 else 'green'}">
                    {stock_info['change_pct']:+.2f}%
                </td>
                <td style="padding: 8px;">{technical['score']:.1f}/100</td>
                <td style="padding: 8px; background-color: {signal_color};">
                    {technical['signall']}
                </td>
                <td style="padding: 8px; background-color: {risk_color};">
                    {technical['risk_level']}
                </td>
                <td style="padding: 8px; font-size: 12px;">{key_metrics}</td>
            </tr>
            '''

        summary_table += '</table>'

        # 生成完整HTML报告
        current_time = datetime.now().strftime('%Y年%m月%d日 %H:%M:%S')

        html_content = f'''
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <title>A股量化分析报告 (MySQL版)</title>
            <style>
                body {{
                    font-family: 'Microsoft YaHei', Arial, sans-serif;
                    line-height: 1.6;
                    color: #333;
                    max-width: 1200px;
                    margin: 0 auto;
                    padding: 20px;
                }}
                .header {{
                    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                    color: white;
                    padding: 30px;
                    border-radius: 10px;
                    margin-bottom: 30px;
                    text-align: center;
                }}
                .summary {{
                    background-color: #f8f9fa;
                    padding: 20px;
                    border-radius: 8px;
                    margin: 20px 0;
                }}
                .signal-box {{
                    padding: 15px;
                    margin: 10px 0;
                    border-left: 5px solid;
                    border-radius: 5px;
                }}
                .buy-signal {{ border-color: #28a745; background-color: #d4edda; }}
                .sell-signal {{ border-color: #dc3545; background-color: #f8d7da; }}
                .hold-signal {{ border-color: #ffc107; background-color: #fff3cd; }}
                .chart-container {{
                    margin: 20px 0;
                    text-align: center;
                }}
                .chart-container img {{
                    max-width: 100%;
                    border-radius: 8px;
                    box-shadow: 0 4px 6px rgba(0,0,0,0.1);
                }}
                .footer {{
                    margin-top: 40px;
                    padding-top: 20px;
                    border-top: 1px solid #eee;
                    color: #666;
                    font-size: 12px;
                    text-align: center;
                }}
                table {{
                    width: 100%;
                    margin: 20px 0;
                    box-shadow: 0 2px 4px rgba(0,0,0,0.1);
                }}
                th {{
                    background-color: #4CAF50;
                    color: white;
                    padding: 12px;
                    text-align: left;
                }}
                td {{
                    padding: 10px;
                    border-bottom: 1px solid #ddd;
                }}
                tr:hover {{ background-color: #f5f5f5; }}
            </style>
        </head>
        <body>
            <div class="header">
                <h1>📈 A股量化分析报告</h1>
                <p>生成时间: {current_time} | 分析股票: {len(analysis_results)} 只</p>
            </div>

            <div class="summary">
                <h2>📊 分析概览</h2>
                {summary_table}
            </div>

            <div class="signal-summary">
                <h2>🚨 重要信号提醒</h2>
        '''

        # 添加重要信号
        strong_signals = []
        for code, result in analysis_results.items():
            if 'error' in result:
                continue

            technical = result['technical']
            if technical['signall'] in ['STRONG_BUY', 'STRONG_SELL']:
                stock_info = result['stock_info']
                signal_class = 'buy-signal' if technical['signall'] == 'STRONG_BUY' else 'sell-signal'

                html_content += f'''
                <div class="signal-box {signal_class}">
                    <h3>{stock_info['name']} ({code}) - {technical['signall']}</h3>
                    <p>价格: ¥{stock_info['price']:.2f} | 评分: {technical['score']:.1f}/100</p>
                    <p>风险等级: {technical['risk_level']} | 建议: {'<b>强烈买入</b>' if technical['signall'] == 'STRONG_BUY' else '<b>强烈卖出</b>'}</p>
                </div>
                '''

        html_content += '''
            </div>

            <div class="chart-container">
                <h2>📈 技术分析图表</h2>
                <p>以下是系统生成的技术分析图表，包含价格走势、成交量和技术指标</p>
                <!-- 图表将通过附件形式添加 -->
                <p style="color: #666; font-style: italic;">图表已作为附件添加到邮件中</p>
            </div>

            <div class="footer">
                <p>📋 报告说明:</p>
                <ul style="list-style: none; padding: 0; text-align: left; display: inline-block;">
                    <li>• 本报告由量化分析系统自动生成</li>
                    <li>• 技术评分范围: 0-100分，越高表示技术面越强</li>
                    <li>• 交易信号: STRONG_BUY(≥80), BUY(70-79), HOLD(40-69), SELL(20-39), STRONG_SELL(≤19)</li>
                    <li>• 风险提示: 股市有风险，投资需谨慎。本报告仅供参考，不构成投资建议。</li>
                </ul>
                <p style="margin-top: 20px;">系统版本: v4.0|下次分析: ''' + \
                        (datetime.now() + timedelta(minutes=config.get('analysis_interval', 30))).strftime(
                            '%H:%M') + \
                        '''</p>
                    </div>
                </body>
                </html>
                '''

        return html_content


def send_email_report(email_config: Dict, analysis_results: Dict, charts: Dict = None):
    """发送邮件报告"""
    if not email_config:
        logger.warning("未配置邮箱，跳过邮件发送")
        return False

    try:
        msg = MIMEMultipart()
        msg['From'] = email_config['from_addr']
        msg['To'] = email_config['to_addr']
        msg['Subject'] = f"A股量化分析报告 {datetime.now().strftime('%m-%d %H:%M')}"

        html_content = generate_html_report(analysis_results, email_config)
        msg.attach(MIMEText(html_content, 'html', 'utf-8'))

        if charts:
            for chart_name, chart_buffer in charts.items():
                if chart_buffer:
                    image = MIMEImage(chart_buffer.getvalue())
                    image.add_header('Content-Disposition', 'attachment', filename=f'{chart_name}.png')
                    image.add_header('Content-ID', f'<{chart_name}>')
                    msg.attach(image)
        try:
            data_rows = []
            for code, result in analysis_results.items():
                if 'error' in result:
                    continue
                stock_info = result['stock_info']
                technical = result['technical']
                data_rows.append({
                    '股票代码': code, '股票名称': stock_info['name'], '当前价格': stock_info['price'],
                    '涨跌幅%': stock_info['change_pct'], '技术评分': technical['score'],
                    '交易信号': technical['signall'], '风险等级': technical['risk_level'],
                    'RSI': technical['indicators'].get('rsi', 0), 'MA5': technical['indicators'].get('ma5', 0),
                    'MACD': technical['indicators'].get('macd', 0)
                })

            if data_rows:
                df = pd.DataFrame(data_rows)
                csv_buffer = BytesIO()
                df.to_csv(csv_buffer, index=False, encoding='utf-8-sig')
                csv_buffer.seek(0)
                csv_attachment = MIMEApplication(csv_buffer.getvalue())
                csv_attachment.add_header('Content-Disposition', 'attachment',
                                          filename=f'quant_data_{datetime.now().strftime("%Y%m%d_%H%M")}.csv')
                msg.attach(csv_attachment)
        except Exception as e:
            logger.error(f"生成数据附件失败: {e}")

        smtp = smtplib.SMTP_SSL(email_config['smtp_server'], email_config['smtp_port'])
        smtp.login(email_config['from_addr'], email_config['password'])
        smtp.send_message(msg)
        smtp.quit()
        logger.info(f"邮件发送成功: {email_config['to_addr']}")
        return True

    except Exception as e:
        logger.error(f"邮件发送失败: {e}")
        return False
