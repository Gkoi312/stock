import ssl as _ssl
import urllib3 as _urllib3
from urllib3.util import ssl_ as _urllib3_ssl

# OpenSSL 3.6+ strict TLS EOF fix: patch urllib3's context factory (used by requests/akshare)
_orig_urllib3_ctx = _urllib3_ssl.create_urllib3_context
def _patched_urllib3_ctx(*args, **kwargs):
    ctx = _orig_urllib3_ctx(*args, **kwargs)
    ctx.options |= getattr(_ssl, 'OP_IGNORE_UNEXPECTED_EOF', 0x80)
    return ctx
_urllib3_ssl.create_urllib3_context = _patched_urllib3_ctx
_urllib3.disable_warnings(_urllib3.exceptions.InsecureRequestWarning)

import os
import datetime
import jwt
from functools import wraps
from flask import Flask, request, jsonify, g
from flask_cors import CORS
from flask_bcrypt import Bcrypt
from flask_socketio import SocketIO
import asyncio
import logging
import json
from apscheduler.schedulers.background import BackgroundScheduler

# Import from src and config directories
from src.database import MySQLDatabase
from src.db.engine import init_engine
from src.application.stock_application import stock_app
from src.scheduler import QuantScheduler
#from config.mysql_config import MYSQL_CONFIG
#from config.email_config import get_qq_email_config

from config.mysql_config import MYSQL_CONFIG
from config.email_config import EMAIL_CONFIG
from config.scheduler_config import SCHEDULER_CONFIG
from config.register_config import REGISTER_CODE
from config.redis_config import REDIS_CONFIG
from src.cache.redis_client import init_redis
from src.scheduler import QuantScheduler
from src.agents.run_stock_agent import run_agent_logic
from src.blogs.scheduler import BlogScheduler
# ===== Logging Configuration =====
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger('FlaskAPI')

# ===== Flask App Initialization =====
app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'your_default_secret_key')

# --- Extensions Initialization ---
CORS(app, resources={r"/api/*": {"origins": "*"}})
bcrypt = Bcrypt(app)
socketio = SocketIO(app, cors_allowed_origins="*",async_mode='threading')

# --- Database Connection ---
db = None
quant_scheduler = None
try:
    db = MySQLDatabase(MYSQL_CONFIG)
    init_engine(MYSQL_CONFIG)
    logger.info("Database connection pool initialized successfully.")
except Exception as e:
    logger.error(f"Database connection failed: {e}", exc_info=True)

init_redis(REDIS_CONFIG)

# ===== Background Tasks =====
def run_scheduled_analysis():
    """Wrapper for the background analysis task"""
    with app.app_context():
        logger.info("APScheduler: Executing scheduled analysis task...")
        if quant_scheduler:
            all_results = quant_scheduler.run_analysis_task()
            if all_results:
                latest_results = db.get_latest_analysis_results()
                # 主动刷新缓存
                from src.cache.redis_client import get_redis
                import json as _json
                r = get_redis()
                if r and latest_results:
                    r.setex(LATEST_ANALYSIS_CACHE_KEY, 5 * 60, _json.dumps(latest_results, ensure_ascii=False))
                if quant_scheduler.socketio:
                    logger.info("Pushing latest analysis results via Socket.IO...")
                    quant_scheduler.socketio.emit('analysis_update', {'data': latest_results})
        else:
            logger.warning("APScheduler: Analysis scheduler not initialized, skipping task.")

# ===== User and Authentication =====

def create_user(username, password):
    """Create a new user and store them in the database"""
    if not db:
        return None, "Database connection is not available."
    
    password_hash = bcrypt.generate_password_hash(password).decode('utf-8')
    query = "INSERT INTO users (username, password_hash) VALUES (%s, %s)"
    try:
        db.execute_update(query, (username, password_hash))
        return True, "User created successfully."
    except Exception as e:
        logger.error(f"Failed to create user: {e}")
        if 'UNIQUE constraint failed' in str(e) or 'Duplicate entry' in str(e):
            return None, "Username already exists."
        return None, "Failed to create user."

def get_user_by_username(username):
    """Get user information from the database by username"""
    if not db:
        return None
    
    query = "SELECT * FROM users WHERE username = %s"
    try:
        user = db.execute_query(query, (username,), fetch_one=True)
        return user
    except Exception as e:
        logger.error(f"Failed to query user: {e}")
        return None

def token_required(f):
    """JWT Token validation decorator — 解析后将 user_id 写入 g.user_id"""
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.headers.get('x-access-token')

        if not token:
            return jsonify({'msg': 'Token is missing!'}), 401

        try:
            data = jwt.decode(token, app.config['SECRET_KEY'], algorithms=["HS256"])
            g.user_id = data['user_id']
        except jwt.ExpiredSignatureError:
            return jsonify({'msg': 'Token has expired!'}), 401
        except jwt.InvalidTokenError:
            return jsonify({'msg': 'Token is invalid!'}), 401

        return f(*args, **kwargs)
    return decorated

# ===== API Routes =====

@app.route('/api/register', methods=['POST'])
def register():
    """User registration endpoint"""
    data = request.get_json()
    if not data or not data.get('username') or not data.get('password'):
        return jsonify({"msg": "Missing username or password"}), 400

    if data.get('register_code') != REGISTER_CODE:
        return jsonify({"msg": "注册码不正确"}), 403

    username = data['username']
    password = data['password']

    success, message = create_user(username, password)

    if success:
        return jsonify({"msg": message}), 201
    else:
        return jsonify({"msg": message}), 409

@app.route('/api/login', methods=['POST'])
def login():
    """User login endpoint"""
    data = request.get_json()
    if not data or not data.get('username') or not data.get('password'):
        return jsonify({"msg": "Missing username or password"}), 400

    username = data['username']
    password = data['password']
    
    user = get_user_by_username(username)
    
    if user and bcrypt.check_password_hash(user['password_hash'], password):
        try:
            token = jwt.encode({
                'user_id': user['id'],
                'exp': datetime.datetime.utcnow() + datetime.timedelta(hours=24)
            }, app.config['SECRET_KEY'], algorithm="HS256")
            
            return jsonify({'token': token}), 200
        except Exception as e:
            logger.error(f"Failed to generate token: {e}")
            return jsonify({"msg": "Internal server error creating token"}), 500
    else:
        return jsonify({"msg": "Invalid credentials"}), 401

# ===== Stock Management API =====

def get_all_monitored_stocks_from_db():
    """Get all monitored stocks from the database"""
    if not db:
        return []
    try:
        query = "SELECT stock_code, stock_name, status, updated_at FROM monitored_stocks ORDER BY stock_code"
        stocks = db.execute_query(query)
        for stock in stocks:
            stock['updated_at'] = stock['updated_at'].strftime('%Y-%m-%d %H:%M:%S') if stock.get('updated_at') else None

        if stocks:
            codes = [s['stock_code'] for s in stocks]
            placeholders = ','.join(['%s'] * len(codes))
            sector_rows = db.execute_query(
                f"SELECT stock_code, GROUP_CONCAT(sector_name SEPARATOR ',') AS sector_names "
                f"FROM stock_sector_mapping WHERE stock_code IN ({placeholders}) GROUP BY stock_code",
                tuple(codes)
            )
            sector_map = {r['stock_code']: r['sector_names'] for r in sector_rows}
            for stock in stocks:
                stock['sector_names'] = sector_map.get(stock['stock_code'], '')

        return stocks
    except Exception as e:
        logger.error(f"Failed to get stock list: {e}")
        return []

def _make_permissive_session():
    """创建跳过 OpenSSL 3.6 TLS 限制的 requests Session。"""
    import ssl
    import requests as _requests
    from requests.adapters import HTTPAdapter
    from urllib3.util.ssl_ import create_urllib3_context

    class _PermissiveSSLAdapter(HTTPAdapter):
        def init_poolmanager(self, *args, **kwargs):
            ctx = create_urllib3_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            # OP_IGNORE_UNEXPECTED_EOF = 0x80, fixes OpenSSL 3.6 strict TLS EOF rejection
            ctx.options |= getattr(ssl, 'OP_IGNORE_UNEXPECTED_EOF', 0x80)
            kwargs['ssl_context'] = ctx
            super().init_poolmanager(*args, **kwargs)

    session = _requests.Session()
    session.mount("https://", _PermissiveSSLAdapter())
    session.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"})
    return session


def _fetch_sector_and_analyse(stock_code: str, stock_name: str):
    """后台线程：获取板块信息写库，再触发量化分析。"""
    from src.data_fetcher import get_stock_sector_2

    # 1. 获取板块信息
    try:
        session = _make_permissive_session()
        sector = get_stock_sector_2(stock_code, session)
        if sector:
            db.insert_stock_sector_mappings_batch([{
                "stock_code": stock_code,
                "stock_name": sector.get("stock_name", stock_name),
                "sector_code": sector["sector_code"],
                "sector_name": sector["sector_name"],
                "is_core_member": False,
            }])
            logger.info(f"板块写入成功: {stock_code} -> {sector['sector_name']}")
        else:
            logger.warning(f"未获取到板块信息: {stock_code}")
    except Exception as e:
        logger.error(f"板块获取失败 [{stock_code}]: {e}")

    # 2. 触发量化分析
    try:
        import requests as _req
        resp = _req.post(
            'http://localhost:5001/api/analyze-stock',
            json={'stock_code': stock_code},
            timeout=5,
        )
        logger.info(f"量化分析已触发: {stock_code} -> {resp.json().get('msg')}")
    except Exception as e:
        logger.error(f"量化分析触发失败 [{stock_code}]: {e}")


def add_stock_to_db(stock_code, stock_name):
    """Add or update a stock in the database"""
    if not db:
        return False, "Database not connected."
    try:
        query = """
            INSERT INTO monitored_stocks (stock_code, stock_name, status)
            VALUES (%s, %s, 'active')
            ON DUPLICATE KEY UPDATE stock_name = VALUES(stock_name), status = 'active'
        """
        db.execute_update(query, (stock_code, stock_name))
        sql = """
            INSERT INTO analysis_results (stock_code, stock_name, timestamp)
            VALUES (%s, %s, NOW())
        """
        db.execute_update(sql, (stock_code, stock_name))

        # 后台异步：获取板块 + 触发量化分析
        import threading
        threading.Thread(
            target=_fetch_sector_and_analyse,
            args=(stock_code, stock_name),
            daemon=True,
        ).start()

        return True, "Stock added/updated successfully."
    except Exception as e:
        logger.error(f"Failed to add stock: {e}")
        return False, "Failed to add stock."

def deactivate_stock_in_db(stock_code):
    """Soft delete a stock in the database"""
    if not db:
        return False, "Database not connected."
    try:
        query = "UPDATE monitored_stocks SET status = 'inactive' WHERE stock_code = %s"
        rows_affected = db.execute_update(query, (stock_code,))
        if rows_affected > 0:
            return True, "Stock deactivated."
        return False, "Stock not found."
    except Exception as e:
        logger.error(f"Failed to deactivate stock: {e}")
        return False, "Failed to deactivate stock."

@app.route('/api/stocks', methods=['GET'])
@token_required
def get_monitored_stocks():
    """Get all monitored stocks"""
    stocks = get_all_monitored_stocks_from_db()
    return jsonify(stocks), 200

@app.route('/api/stocks', methods=['POST'])
@token_required
def add_stock():
    """Add a new monitored stock"""
    data = request.get_json()
    if not data or not data.get('stock_code'):
        return jsonify({"msg": "Stock code is required."}), 400
    
    stock_code = data['stock_code']
    stock_name = data.get('stock_name', '')
    
    success, message = add_stock_to_db(stock_code, stock_name)
    
    if success:
        return jsonify({"msg": message}), 201
    else:
        return jsonify({"msg": message}), 500

@app.route('/api/stocks/<string:stock_code>', methods=['DELETE'])
@token_required
def delete_stock(stock_code):
    """Soft delete a monitored stock"""
    success, message = deactivate_stock_in_db(stock_code)
    if success:
        return jsonify({"msg": message}), 200
    else:
        return jsonify({"msg": message}), 404

@app.route('/api/stocks/<string:stock_code>/kline', methods=['GET'])
@token_required
def get_stock_kline(stock_code):
    days = request.args.get('days', 90, type=int)
    data = db.get_stock_indicators_history_list(stock_code, days)
    return jsonify(data), 200


@app.route('/api/sectors', methods=['GET'])
@token_required
def get_all_sectors():
    return jsonify(stock_app.query_all_sectors()), 200


@app.route('/api/stocks/<string:stock_code>/sector', methods=['PUT'])
@token_required
def update_stock_sector(stock_code):
    data = request.get_json() or {}
    items = data.get('sector_names') or []
    stocks = db.execute_query("SELECT stock_name FROM monitored_stocks WHERE stock_code = %s", (stock_code,))
    stock_name = stocks[0]['stock_name'] if stocks else ''
    try:
        stock_app.update_stock_sectors(stock_code, stock_name, items)
        return jsonify({"msg": "板块更新成功"}), 200
    except Exception as e:
        logger.error(f"板块更新失败 [{stock_code}]: {e}")
        return jsonify({"msg": "板块更新失败"}), 500


LATEST_ANALYSIS_CACHE_KEY = "latest_analysis_results"

@app.route('/api/analysis/latest', methods=['GET'])
@token_required
def get_latest_analysis():
    """Get the latest analysis data for all monitored stocks"""
    if not db:
        return jsonify({"msg": "Database connection is not available."}), 500

    from src.cache.redis_client import get_redis
    import json as _json
    r = get_redis()

    if r:
        cached = r.get(LATEST_ANALYSIS_CACHE_KEY)
        if cached:
            return jsonify(_json.loads(cached)), 200

    results = db.get_latest_analysis_results()

    if r and results:
        import datetime as _dt
        def _default(o):
            if isinstance(o, (_dt.datetime, _dt.date)):
                return o.isoformat()
            raise TypeError(f"Object of type {type(o).__name__} is not JSON serializable")
        r.setex(LATEST_ANALYSIS_CACHE_KEY, 5 * 60, _json.dumps(results, ensure_ascii=False, default=_default))

    return jsonify(results), 200

#/analysis/ai/stock 调取run_stock_agent.py 获取到final_report 
@app.route('/api/analysis/ai/stock',methods=['POST'])
@token_required
def api_get_stock_report():
    """获取个股 AI 分析报告"""
    data = request.get_json()
    
    # 1. 参数校验
    if not data or not data.get('stock_code'):
        return jsonify({"status": "error", "msg": "Stock code is required."}), 400
    
    stock_code = data['stock_code']
    client_id = data.get('client_id')  # 可选的客户端ID，用于定向推送
    model = data.get('model')          # 可选的模型选择，如 'doubao', 'deepseek', 'gemini'
    
    def emit_progress(event, payload):
        if client_id:
            socketio.emit(event, payload, room=client_id)
        else:
            socketio.emit(event, payload)

    try:
        # 2. 异步逻辑处理 (确保 run_agent_logic 内部没有阻塞)
        # 传入 emit_callback 以支持流式进度推送
        final_report, analysis_context = asyncio.run(
            run_agent_logic(stock_code, emit_callback=emit_progress, model=model)
        )

        # 3. 解析 JSON (增加异常处理，防止 agent 返回的不是合法 JSON 字符串)
        if isinstance(final_report, str):
            report_data = json.loads(final_report)
        else:
            report_data = final_report

        # 4. 安全提取数据 (防止 stock_details 为空或不存在导致的 IndexError)
        stock_details = report_data.get("stock_details", [])
        if not stock_details:
            return jsonify({
                "status": "error",
                "msg": f"No analysis data found for {stock_code}"
            }), 404

        # 5. 保存分析结果 + 过程详情到数据库
        if db:
            try:
                analysis_id = db.save_individual_stock_analysis(stock_details[0])
                if analysis_id:
                    db.save_ai_analysis_detail(analysis_id, stock_code, analysis_context)
            except Exception as save_err:
                print(f"Warning: 保存分析结果失败: {save_err}")

        # 6. 返回规范的响应结构
        return jsonify({
            "status": "success",
            "data": stock_details[0]  # 只提取数组第一项
        }), 200
    except Exception as e:
        # 打印具体的错误日志，方便在控制台查看究竟是哪里崩了
        print(f"Error during AI analysis: {str(e)}")
        return jsonify({"status": "error", "msg": str(e)}), 500
@app.route('/api/analysis/ai', methods=['GET']) # 对应前端的 getAiAnalysis
@token_required
def get_total_market_analysis():
    # 这里可以跑一个总览逻辑，或者先返回你代码里那段模拟数据
    return jsonify({
        "market_analysis": "AI 实时分析：当前市场处于...",
        "stock_details": [] # 数据库里的核心股列表
    })


@app.route('/api/analysis/ai/stock/history', methods=['GET'])
@token_required
def get_ai_analysis_history():
    """分页获取 AI 个股分析历史记录"""
    if not db:
        return jsonify({"msg": "Database connection is not available."}), 500
    stock_code = request.args.get('stock_code') or None
    page = request.args.get('page', 1, type=int)
    page_size = request.args.get('page_size', 5, type=int)
    result = db.get_ai_analysis_history(stock_code=stock_code, page=page, page_size=page_size)
    return jsonify(result), 200

@app.route('/api/analysis/ai/stock/detail/<int:analysis_id>', methods=['GET'])
@token_required
def get_ai_analysis_detail(analysis_id):
    """根据 analysis_id 获取 AI 分析过程详情"""
    if not db:
        return jsonify({"msg": "Database connection is not available."}), 500
    detail = db.get_ai_analysis_detail(analysis_id)
    if not detail:
        return jsonify({"status": "error", "msg": "详情不存在"}), 404
    return jsonify({"status": "success", "data": detail}), 200

@app.route('/api/stocks/<string:stock_code>/daily-analysis', methods=['GET'])
@token_required
def get_stock_daily_analysis(stock_code):
    """获取某只股票过去 N 个交易日每天最后一条分析记录"""
    if not db:
        return jsonify({"msg": "Database connection is not available."}), 500
    days = request.args.get('days', 5, type=int)
    results = db.get_stock_daily_analysis(stock_code, days)
    return jsonify(results), 200

## 用于回调的接口
@app.route('/api/internal/notify-analysis-complete',methods=['POST'])
def notify_analysis_complete():
    data = "suceess"
    logger.info("收到后台分析的通知,正在通过Socket推送给前端")
    try:
        socketio.emit('analysis_result', data,namespace='/')
        logger.info("发送成功")
        return jsonify({"msg":"Push successful"}),200
    except Exception as e :
        logger.error(f"push failed 推送失败:{e}")
        import traceback
        logger.error(traceback.format_exc())
        return jsonify({"msg":"Push failed"}),500


@app.route('/api/internal/alert', methods=['POST'])
def internal_alert():
    """通用告警接口：接收各服务的告警通知并发送邮件"""
    import smtplib
    from email.mime.multipart import MIMEMultipart
    from email.mime.text import MIMEText
    from datetime import datetime

    data = request.get_json(silent=True) or {}
    service = data.get("service", "未知服务")
    content = data.get("content", "")

    if not content:
        return jsonify({"msg": "content required"}), 400

    html = f"""
    <html><body style="font-family:Arial,sans-serif;max-width:600px;margin:auto;padding:20px;">
    <h2 style="color:#c0392b;">⚠️ 系统告警</h2><hr/>
    <p><strong>来源服务：</strong>{service}</p>
    <p><strong>告警时间：</strong>{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
    <hr/>
    <pre style="background:#f8f8f8;padding:12px;border-radius:4px;white-space:pre-wrap;">{content}</pre>
    </body></html>
    """
    cfg = EMAIL_CONFIG
    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"⚠️ [{service}] 告警通知"
    msg["From"] = cfg["from_addr"]
    msg["To"] = cfg["to_addr"]
    msg.attach(MIMEText(html, "html", "utf-8"))
    try:
        with smtplib.SMTP_SSL(cfg["smtp_server"], cfg["smtp_port"]) as server:
            server.login(cfg["from_addr"], cfg["password"])
            to_list = [a.strip() for a in cfg["to_addr"].split(",")]
            server.sendmail(cfg["from_addr"], to_list, msg.as_string())
        logger.info(f"告警邮件已发送：{service}")
        return jsonify({"msg": "ok"}), 200
    except Exception as e:
        logger.error(f"告警邮件发送失败: {e}")
        return jsonify({"msg": str(e)}), 500


@app.route('/api/internal/blog-done', methods=['POST'])
def blog_done():
    """接收 blog_server 的分析完成通知，发送摘要邮件"""
    import smtplib
    from email.mime.multipart import MIMEMultipart
    from email.mime.text import MIMEText
    from datetime import datetime

    data = request.get_json(silent=True) or {}
    html = data.get("html", "")
    post_count = data.get("post_count", 0)

    if not html:
        return jsonify({"msg": "no content"}), 400

    cfg = EMAIL_CONFIG
    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"📰 金融博主操作指南 - {datetime.now().strftime('%Y-%m-%d %H:%M')}"
    msg["From"] = cfg["from_addr"]
    msg["To"] = cfg["to_addr"]
    msg.attach(MIMEText(html, "html", "utf-8"))

    try:
        with smtplib.SMTP_SSL(cfg["smtp_server"], cfg["smtp_port"]) as server:
            server.login(cfg["from_addr"], cfg["password"])
            to_list = [a.strip() for a in cfg["to_addr"].split(",")]
            server.sendmail(cfg["from_addr"], to_list, msg.as_string())
        logger.info(f"博主摘要邮件发送成功（{post_count} 篇）")
        return jsonify({"msg": "ok"}), 200
    except Exception as e:
        logger.error(f"博主摘要邮件发送失败: {e}")
        return jsonify({"msg": str(e)}), 500



# ===== Chat Agent API =====

@app.route('/api/chat/sessions', methods=['GET'])
@token_required
def list_chat_sessions():
    """返回当前用户的所有对话列表"""
    from src.application.chat.chat_application import chat_app
    return jsonify(chat_app.list_sessions(g.user_id)), 200


@app.route('/api/chat/sessions/<session_id>/messages', methods=['GET'])
@token_required
def get_session_messages(session_id):
    """返回指定 session 的完整消息历史"""
    from src.application.chat.chat_application import chat_app
    msgs = chat_app.get_session_messages(session_id, g.user_id)
    if msgs is None:
        return jsonify({'msg': 'Not found'}), 404
    return jsonify(msgs), 200


@app.route('/api/chat', methods=['POST'])
@token_required
def chat():
    """流式对话接口，SSE 格式返回"""
    from flask import Response, stream_with_context
    import json as _json
    from src.agents.chat.agent import chat_stream

    data = request.get_json()
    if not data or not data.get('message'):
        return jsonify({'msg': 'message is required'}), 400

    message = data['message'].strip()
    session_id = data.get('session_id')
    model = data.get('model', 'doubao')
    user_id = g.user_id

    def generate():
        for chunk in chat_stream(message, session_id, model, db, user_id):
            yield f"data: {_json.dumps(chunk, ensure_ascii=False)}\n\n"

    return Response(
        stream_with_context(generate()),
        mimetype='text/event-stream',
        headers={
            'Cache-Control': 'no-cache',
            'X-Accel-Buffering': 'no',
        }
    )


@app.route('/api/chat/session', methods=['DELETE'])
@token_required
def clear_chat_session():
    """删除指定 session（含消息记录）"""
    from src.agents.chat.agent import clear_session
    from src.application.chat.chat_application import chat_app
    session_id = request.args.get('session_id')
    if session_id:
        chat_app.delete_session(session_id, g.user_id)
    return jsonify({'msg': 'ok'}), 200


# ===== 持仓管理 API =====

@app.route('/api/portfolio', methods=['GET'])
@token_required
def list_portfolios():
    from src.application.portfolio.portfolio_application import portfolio_app
    return jsonify(portfolio_app.list_by_user(g.user_id)), 200


@app.route('/api/portfolio', methods=['POST'])
@token_required
def create_portfolio():
    from src.application.portfolio.portfolio_application import portfolio_app
    data = request.get_json() or {}
    account_name = data.get('account_name', '我的账户')
    available_funds = float(data.get('available_funds', 0))
    result = portfolio_app.create(g.user_id, account_name, available_funds)
    return jsonify(result), 201


@app.route('/api/portfolio/<account_id>/funds', methods=['PUT'])
@token_required
def update_funds(account_id):
    from src.application.portfolio.portfolio_application import portfolio_app
    data = request.get_json() or {}
    available_funds = float(data.get('available_funds', 0))
    ok = portfolio_app.update_funds(account_id, g.user_id, available_funds)
    return (jsonify({'msg': 'ok'}), 200) if ok else (jsonify({'msg': '账户不存在'}), 404)


@app.route('/api/portfolio/<account_id>/holdings', methods=['POST'])
@token_required
def upsert_holding(account_id):
    from datetime import date as date_type
    from src.application.portfolio.portfolio_application import portfolio_app
    data = request.get_json() or {}
    try:
        purchase_date = date_type.fromisoformat(data['purchase_date'])
        ok = portfolio_app.upsert_holding(
            account_id=account_id,
            user_id=g.user_id,
            stock_code=data['stock_code'],
            stock_name=data['stock_name'],
            cost_price=float(data['cost_price']),
            quantity=int(data['quantity']),
            purchase_date=purchase_date,
        )
        return (jsonify({'msg': 'ok'}), 200) if ok else (jsonify({'msg': '账户不存在'}), 404)
    except (KeyError, ValueError) as e:
        return jsonify({'msg': f'参数错误: {e}'}), 400


@app.route('/api/portfolio/<account_id>/holdings/<stock_code>', methods=['DELETE'])
@token_required
def delete_holding(account_id, stock_code):
    from src.application.portfolio.portfolio_application import portfolio_app
    ok = portfolio_app.delete_holding(account_id, g.user_id, stock_code)
    return (jsonify({'msg': 'ok'}), 200) if ok else (jsonify({'msg': '不存在'}), 404)


@app.route('/api/portfolio/<account_id>', methods=['DELETE'])
@token_required
def delete_portfolio(account_id):
    from src.application.portfolio.portfolio_application import portfolio_app
    ok = portfolio_app.delete(account_id, g.user_id)
    return (jsonify({'msg': 'ok'}), 200) if ok else (jsonify({'msg': '不存在'}), 404)


# ===== 操作建议 API =====

@app.route('/api/advisor/stream', methods=['GET'])
def advisor_stream():
    from src.agents.advisor.advisor import advisor_stream as _stream
    # EventSource 无法设置 header，token 从 query string 取
    token = request.headers.get('x-access-token') or request.args.get('token')
    if not token:
        return jsonify({'msg': 'Token is missing!'}), 401
    try:
        data = jwt.decode(token, app.config['SECRET_KEY'], algorithms=["HS256"])
        user_id = data['user_id']
    except jwt.ExpiredSignatureError:
        return jsonify({'msg': 'Token has expired!'}), 401
    except jwt.InvalidTokenError:
        return jsonify({'msg': 'Token is invalid!'}), 401

    account_id = request.args.get('account_id')
    model = request.args.get('model', 'deepseek-v4')
    if not account_id:
        return jsonify({'msg': 'account_id 必填'}), 400

    def generate():
        import json
        for event in _stream(account_id, user_id, db, model):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return app.response_class(
        generate(),
        mimetype='text/event-stream',
        headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'},
    )


# ===== 博主来源管理 API =====

@app.route('/api/blog-sources', methods=['GET'])
@token_required
def get_blog_sources():
    return jsonify(db.get_all_blog_sources()), 200

@app.route('/api/blog-sources', methods=['POST'])
@token_required
def add_blog_source():
    data = request.get_json()
    if not data or not data.get('url') or not data.get('name'):
        return jsonify({"msg": "name 和 url 为必填项"}), 400
    new_id = db.add_blog_source(data['name'], data['url'], data.get('platform', '其他'))
    return jsonify({"msg": "添加成功", "id": new_id}), 201

@app.route('/api/blog-sources/<int:source_id>', methods=['PUT'])
@token_required
def update_blog_source(source_id):
    data = request.get_json()
    if not data:
        return jsonify({"msg": "请求体为空"}), 400
    db.update_blog_source(
        source_id,
        data.get('name', ''),
        data.get('url', ''),
        data.get('platform', '其他'),
        int(data.get('is_active', 1)),
    )
    return jsonify({"msg": "更新成功"}), 200

@app.route('/api/blog-sources/<int:source_id>', methods=['DELETE'])
@token_required
def delete_blog_source(source_id):
    db.delete_blog_source(source_id)
    return jsonify({"msg": "删除成功"}), 200

@app.route('/api/blog-posts', methods=['GET'])
@token_required
def get_blog_posts():
    limit = int(request.args.get('limit', 50))
    posts = db.get_latest_blog_posts(limit)
    for p in posts:
        for key in ('post_date', 'fetched_at'):
            if p.get(key) and hasattr(p[key], 'strftime'):
                p[key] = p[key].strftime('%Y-%m-%d %H:%M:%S')
    return jsonify(posts), 200


# ===== 主页数据 =====

@app.route('/api/market/daily-picks', methods=['GET'])
@token_required
def get_daily_picks():
    from src.application.daily_pick.daily_pick_application import daily_pick_app
    return jsonify(daily_pick_app.get_latest()), 200


@app.route('/api/market/indices', methods=['GET'])
@token_required
def get_market_indices():
    from src.application.market.market_application import get_latest_indices
    return jsonify(get_latest_indices()), 200


@app.route('/api/market/news', methods=['GET'])
@token_required
def get_market_news():
    from src.application.news.news_application import news_app
    limit = min(int(request.args.get('limit', 20)), 50)
    return jsonify(news_app.get_recent(limit=limit)), 200


# ===== Web Server =====
if __name__ == '__main__':
    import threading
    logger.info("Starting Flask server...")
    # 博主分析服务已独立为 blog_server.py，不在此启动
    socketio.run(app, host='0.0.0.0', port=5000, debug=False, allow_unsafe_werkzeug=True)
