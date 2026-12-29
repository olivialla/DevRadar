"""使用 SQLite 在线备份接口，包含仍在 WAL 中的已提交数据。"""

import re
import shutil
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from config import env
from database.connection import database_path


def backup(day: date, *, force: bool = False) -> Path | None:
    """每天保留一个快照。检查成功后原子替换，失败时保留上一份。"""
    keep = int(env("BACKUP_KEEP", "3"))
    if keep < 0:
        raise ValueError("BACKUP_KEEP 不能为负数")
    if not keep and not force:
        return None
    source = database_path()
    folder = source.parent / "backups"
    target = folder / f"{source.name}.{day.isoformat()}.db"
    if not force and target.exists():
        return target
    if not source.is_file():
        raise FileNotFoundError(source)
    folder.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=folder) as temp:
        path = Path(temp) / "snapshot.db"
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src:
            size = (
                src.execute("PRAGMA page_count").fetchone()[0]
                * src.execute("PRAGMA page_size").fetchone()[0]
            )
            if shutil.disk_usage(folder).free < size + 16 * 1024**2:
                raise OSError("磁盘空间不足，跳过备份")
            with closing(sqlite3.connect(path)) as dst:
                src.backup(dst, pages=128)
                if dst.execute("PRAGMA quick_check").fetchone() != ("ok",):
                    raise RuntimeError("备份完整性检查失败")
        path.replace(target)
    if keep:
        pattern = re.compile(re.escape(source.name) + r"\.\d{4}-\d{2}-\d{2}\.db")
        snapshots = sorted(
            p for p in folder.iterdir() if p.is_file() and pattern.fullmatch(p.name)
        )
        for old in snapshots[:-keep]:
            if old != target:
                old.unlink()
    return target
