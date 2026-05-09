from datetime import datetime, timedelta
from typing import List, Optional

from sqlalchemy.orm import Session

from src.db.models.blog import BlogPost, BlogSource


class BlogPostMapper:

    def get_by_id(self, session: Session, post_id: int) -> Optional[BlogPost]:
        return session.query(BlogPost).filter_by(id=post_id).first()

    def update_status(self, session: Session, post_id: int, status: int):
        session.query(BlogPost).filter_by(id=post_id).update({"analysis_status": status})

    def update_ai_content(self, session: Session, post_id: int, ai_content: str):
        """写入分析结果并标记为分析完成（status=2）"""
        session.query(BlogPost).filter_by(id=post_id).update({
            "ai_content": ai_content,
            "analysis_status": 2,
        })

    def get_unanalyzed_recent(self, session: Session, hours: int = 12, stuck_hours: int = 2) -> List[BlogPost]:
        """
        查询过去 N 小时内需要（重新）分析的博文，含博主名。包含：
          - status=0 未分析
          - status=3 分析失败
          - status=1 且超过 stuck_hours 小时未完成（进程崩溃兜底）
        """
        since = datetime.now() - timedelta(hours=hours)
        stuck_before = datetime.now() - timedelta(hours=stuck_hours)
        return (
            session.query(BlogPost)
            .join(BlogPost.source)
            .filter(
                BlogPost.fetched_at >= since,
                (
                    BlogPost.analysis_status.in_([0, 3]) |
                    (
                        (BlogPost.analysis_status == 1) &
                        (BlogPost.fetched_at <= stuck_before)
                    )
                ),
            )
            .all()
        )

    def batch_update_status(self, session: Session, post_ids: List[int], status: int):
        """批量更新状态"""
        session.query(BlogPost).filter(BlogPost.id.in_(post_ids)).update(
            {"analysis_status": status}, synchronize_session=False
        )
