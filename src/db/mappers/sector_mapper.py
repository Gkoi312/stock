from typing import List, Optional
from sqlalchemy.orm import Session
from src.db.models.sector import Sector, StockSectorMapping


class SectorMapper:

    def get_by_num(self, session: Session, sector_num: int) -> Optional[Sector]:
        return session.query(Sector).filter_by(sector_num=sector_num).first()

    def get_by_code(self, session: Session, sector_code: str) -> Optional[Sector]:
        return session.query(Sector).filter_by(sector_code=sector_code).first()

    def get_by_name(self, session: Session, sector_name: str) -> Optional[Sector]:
        return session.query(Sector).filter_by(sector_name=sector_name).first()

    def get_all(self, session: Session) -> List[Sector]:
        return session.query(Sector).order_by(Sector.sector_name).all()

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
