from datetime import date, timedelta

from sqlalchemy import delete, literal, select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from config import DAYS, MODEL
from database.models import Cache, Delivery, History, Repo, Report, User, utc


class Store:
    """每次调用单独管理事务，外部 HTTP 请求期间不占连接。"""

    def __init__(self, db: AsyncEngine):
        self.session = async_sessionmaker(db, expire_on_commit=False)

    async def upsert(self, table, **values) -> int:
        async with self.session.begin() as s:
            stmt = insert(table).values(**values)
            # INSERT 与 UPDATE 两条路径都返回真实主键。
            stmt = stmt.on_conflict_do_update(set_={**values, "updated_at": utc()})
            return (await s.execute(stmt.returning(table.id))).scalar_one()

    async def subscribe(self, uid: int, chat: int, on: bool) -> None:
        await self.upsert(User, telegram_id=uid, chat_id=chat, subscribed=on)

    async def users(self, after: int) -> list:
        async with self.session() as s:
            return list(
                await s.scalars(
                    select(User)
                    .where(User.subscribed, User.id > after)
                    .order_by(User.id)
                    .limit(50)
                )
            )

    async def repo(self, r: dict) -> int:
        return await self.upsert(
            Repo,
            full_name=r["full_name"],
            url=r["url"],
            language=r.get("programming_language"),
            description=r.get("description"),
            stars=r.get("total_stars"),
            forks=r.get("forks"),
        )

    async def cache(self, rid: int, data: dict) -> None:
        async with self.session.begin() as s:
            values = {
                "repository_id": rid,
                "model": MODEL,
                "analysis_json": data,
                "created_at": utc(),
                "expires_at": utc() + timedelta(days=3),
            }
            await s.execute(
                insert(Cache)
                .values(**values)
                .on_conflict_do_update(
                    index_elements=[Cache.repository_id, Cache.model], set_=values
                )
            )

    async def get(self, rid: int) -> dict | None:
        async with self.session() as s:
            return await s.scalar(
                select(Cache.analysis_json).where(
                    Cache.repository_id == rid,
                    Cache.model == MODEL,
                    Cache.expires_at > utc(),
                )
            )

    async def recent(self, day: date) -> set:
        async with self.session() as s:
            return set(
                await s.scalars(
                    select(Repo.full_name)
                    .join(History)
                    .where(
                        History.report_date >= day - timedelta(days=DAYS),
                        History.report_date < day,
                    )
                    .distinct()
                )
            )

    async def save(self, day: date, rows: list) -> None:
        async with self.session.begin() as s:
            s.add(Report(report_date=day, report_json=rows))

    async def replace_report(self, day: date, rows: list) -> None:
        """仅更新日报内容，保留主键、创建时间及独立的投递记录。"""
        async with self.session.begin() as s:
            result = await s.execute(
                update(Report).where(Report.report_date == day).values(report_json=rows)
            )
            if result.rowcount != 1:
                raise LookupError("待修复的日报不存在")

    async def report(self, day: date) -> list | None:
        async with self.session() as s:
            return await s.scalar(
                select(Report.report_json).where(Report.report_date == day)
            )

    async def claim(self, uid: int, day: date, slot: int) -> bool:
        """在一条写语句里确认订阅、领取槽位，依靠唯一约束解决并发竞争。"""
        async with self.session.begin() as s:
            eligible = select(
                User.id, literal(day), literal(slot), literal("sending"), literal(utc())
            ).where(User.id == uid, User.subscribed)
            stmt = (
                insert(Delivery)
                .from_select(
                    ["user_id", "report_date", "slot", "status", "updated_at"], eligible
                )
                .on_conflict_do_nothing(
                    index_elements=["user_id", "report_date", "slot"]
                )
            )
            return await s.scalar(stmt.returning(Delivery.id)) is not None

    async def finish(
        self, uid: int, day: date, slot: int, rid: int | None, status: str
    ) -> None:
        async with self.session.begin() as s:
            # 只允许从 sending 进入终态，重复回执不会写第二条历史。
            stmt = (
                update(Delivery)
                .where(
                    Delivery.user_id == uid,
                    Delivery.report_date == day,
                    Delivery.slot == slot,
                    Delivery.status == "sending",
                )
                .values(status=status)
                .returning(Delivery.id)
            )
            if await s.scalar(stmt) is None:
                return
            if status == "blocked":
                (await s.get(User, uid)).subscribed = False
            if status == "sent" and rid:
                s.add(History(user_id=uid, report_date=day, repository_id=rid))

    async def cleanup(self) -> None:
        async with self.session.begin() as s:
            await s.execute(delete(Cache).where(Cache.expires_at <= utc()))
