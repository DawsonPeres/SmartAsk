"""SmartAsk Neo4j Schema 迁移器：V 前缀脚本按序执行 + MigrationLog 记录 + 干跑模式。"""
from __future__ import annotations

import argparse
import glob
import logging
import os
import re
from pathlib import Path

from app.connectors.neo4j import Neo4jClient
from app.core.config import settings
from app.core.logging import configure_logging, get_logger

logger = get_logger("migrate")

_MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
_LOG_LABEL = "MigrationLog"


def _list_scripts(directory: Path) -> list[Path]:
    """列出 V 前缀迁移脚本，按版本号排序。"""
    if not directory.is_dir():
        return []
    scripts = [p for p in directory.glob("V*.cypher") if p.is_file()]
    scripts.sort(key=lambda p: p.name)
    return scripts


def _applied_versions(client: Neo4jClient) -> set[str]:
    """查询已执行的迁移版本。"""
    try:
        result = client.execute_read(
            f"MATCH (m:{_LOG_LABEL}) RETURN m.version AS version", {}
        )
        return {record.get("version") for record in (result or []) if record.get("version")}
    except Exception:
        return set()


def _record_version(client: Neo4jClient, version: str) -> None:
    """记录已执行版本。"""
    client.execute_write(
        f"MERGE (m:{_LOG_LABEL} {{version: $version}}) SET m.applied_at = $now",
        {"version": version, "now": "timestamp()"},
    )


def run_migrations(dry_run: bool = False, directory: Path | None = None) -> int:
    """执行全部未应用的迁移脚本。返回执行的脚本数。"""
    migrations_dir = directory or _MIGRATIONS_DIR
    scripts = _list_scripts(migrations_dir)
    if not scripts:
        logger.info("无迁移脚本: %s", migrations_dir)
        return 0

    client = Neo4jClient()
    if not client.verify_connectivity():
        logger.error("Neo4j 不可用，迁移中止")
        raise SystemExit(1)

    applied = _applied_versions(client)
    executed = 0
    for script in scripts:
        version = script.stem  # V001__init_baseline → V001__init_baseline
        if version in applied:
            logger.info("跳过已应用: %s", version)
            continue
        content = script.read_text(encoding="utf-8")
        if dry_run:
            logger.info("[干跑] 将执行 %s (%d bytes)", version, len(content))
            executed += 1
            continue
        logger.info("执行迁移 %s", version)
        try:
            client.execute_write(content, {})
            _record_version(client, version)
            executed += 1
        except Exception as exc:
            logger.error("迁移 %s 失败: %s", version, exc)
            raise
    return executed


def main() -> None:
    parser = argparse.ArgumentParser(description="SmartAsk Neo4j Schema 迁移器")
    parser.add_argument("--dry", action="store_true", help="干跑：只校验不执行")
    parser.add_argument("--dir", type=str, default=None, help="迁移脚本目录（默认 scripts/migrations）")
    args = parser.parse_args()
    configure_logging(settings.log_level)
    directory = Path(args.dir) if args.dir else _MIGRATIONS_DIR
    count = run_migrations(dry_run=args.dry, directory=directory)
    logger.info("迁移完成: %d 个脚本%s", count, "（干跑）" if args.dry else "")


if __name__ == "__main__":
    main()