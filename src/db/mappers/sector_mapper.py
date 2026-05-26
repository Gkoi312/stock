from typing import Dict, List, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session
from src.db.models.sector import Sector, StockSectorMapping
from src.db.models.stock import TechnicalIndicator


class SectorMapper:

    def get_by_num(self, session: Session, sector_num: int) -> Optional[Sector]:
        return session.query(Sector).filter_by(sector_num=sector_num).first()

    def get_by_code(self, session: Session, sector_code: str) -> Optional[Sector]:
        return session.query(Sector).filter_by(sector_code=sector_code).first()

    def get_by_name(self, session: Session, sector_name: str) -> Optional[Sector]:
        return session.query(Sector).filter_by(sector_name=sector_name).first()

    def get_all(self, session: Session) -> List[Sector]:
        return session.query(Sector).order_by(Sector.sector_name).all()

    def get_all_sector_names(self, session: Session) -> List[str]:
        rows = session.query(Sector.sector_name).order_by(Sector.sector_name).all()
        return [r.sector_name for r in rows]

    def insert(self, session: Session, sector: Sector) -> Sector:
        session.add(sector)
        session.flush()
        return sector

    def get_stocks_by_sector_num(self, session: Session, sector_num: int) -> List[StockSectorMapping]:
        return (
            session.query(StockSectorMapping)
            .filter_by(sector_num=sector_num)
            .all()
        )

    def get_sectors_by_stock_code(self, session: Session, stock_code: str) -> List[StockSectorMapping]:
        return (
            session.query(StockSectorMapping)
            .filter_by(stock_code=stock_code)
            .all()
        )

    def insert_mapping(self, session: Session, mapping: StockSectorMapping) -> StockSectorMapping:
        session.add(mapping)
        session.flush()
        return mapping

    def delete_mapping(self, session: Session, stock_code: str, sector_num: int) -> int:
        return (
            session.query(StockSectorMapping)
            .filter_by(stock_code=stock_code, sector_num=sector_num)
            .delete()
        )

    def delete_all_by_stock(self, session: Session, stock_code: str) -> int:
        return (
            session.query(StockSectorMapping)
            .filter_by(stock_code=stock_code)
            .delete()
        )

    def insert_batch(self, session: Session, mappings: List[StockSectorMapping]) -> None:
        session.add_all(mappings)
        session.flush()

    def get_top_stocks_by_concepts(
        self, session: Session, concepts: List[str], top_n: int = 3
    ) -> List[Dict]:
        """
        根据模糊概念列表匹配板块，返回每个板块成交量最高的 top_n 只股票。
        返回格式: [{sector_name, stock_code, stock_name, latest_volume}, ...]
        """
        latest_date_sq = (
            session.query(
                TechnicalIndicator.stock_code,
                func.max(TechnicalIndicator.calc_date).label("max_date"),
            )
            .group_by(TechnicalIndicator.stock_code)
            .subquery()
        )

        results = []
        seen: set = set()

        for concept in concepts:
            rows = (
                session.query(
                    StockSectorMapping.sector_name,
                    StockSectorMapping.stock_code,
                    StockSectorMapping.stock_name,
                    func.coalesce(TechnicalIndicator.volume, 0).label("latest_volume"),
                )
                .outerjoin(
                    latest_date_sq,
                    StockSectorMapping.stock_code == latest_date_sq.c.stock_code,
                )
                .outerjoin(
                    TechnicalIndicator,
                    (TechnicalIndicator.stock_code == StockSectorMapping.stock_code)
                    & (TechnicalIndicator.calc_date == latest_date_sq.c.max_date),
                )
                .filter(StockSectorMapping.sector_name.like(f"%{concept}%"))
                .order_by(
                    StockSectorMapping.sector_name,
                    func.coalesce(TechnicalIndicator.volume, 0).desc(),
                )
                .all()
            )

            sector_counts: Dict[str, int] = {}
            for row in rows:
                key = (row.sector_name, row.stock_code)
                if key in seen:
                    continue
                if sector_counts.get(row.sector_name, 0) >= top_n:
                    continue
                sector_counts[row.sector_name] = sector_counts.get(row.sector_name, 0) + 1
                seen.add(key)
                results.append({
                    "sector_name": row.sector_name,
                    "stock_code": row.stock_code,
                    "stock_name": row.stock_name,
                    "latest_volume": int(row.latest_volume),
                })

        return results
