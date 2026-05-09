from contextlib import contextmanager
from typing import Generator

from sqlalchemy import create_engine as _create_engine
from sqlalchemy.orm import sessionmaker, Session

_engine = None
_SessionLocal = None


def init_engine(config: dict):
    """用 MYSQL_CONFIG 初始化引擎，应用启动时调用一次。"""
    global _engine, _SessionLocal
    url = (
        f"mysql+mysqlconnector://{config['user']}:{config['password']}"
        f"@{config['host']}:{config.get('port', 3306)}/{config['database']}"
        f"?charset=utf8mb4"
    )
    _engine = _create_engine(
        url,
        pool_size=config.get('pool_size', 10),
        max_overflow=5,
        pool_pre_ping=True,
        echo=False,
    )
    _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


@contextmanager
def get_db_session() -> Generator[Session, None, None]:
    """
    用法：
        with get_db_session() as session:
            session.add(obj)
        # 正常退出自动 commit，异常自动 rollback，连接归还连接池
    """
    if _SessionLocal is None:
        raise RuntimeError("请先调用 init_engine(config)")
    session: Session = _SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_engine():
    return _engine
