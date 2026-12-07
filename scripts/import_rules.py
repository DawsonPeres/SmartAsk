"""抽取规则 xlsx 导入命令行脚本。

用法：
    python scripts/import_rules.py --xlsx /path/to/典型故障案例抽取规则-精简版.xlsx [--overwrite]

说明：
- 调 RuleService.import_from_xlsx 完成导入（解析「案例规则」「安监报规则」两个 sheet，
  模板编码分别为 case_rule_template / safety_supervision_rule_template，不存在自动创建）。
- --overwrite：已存在模板时更新匹配行（默认开启，与接口一致）；
  传 --no-overwrite 则跳过已存在的规则行。
- 默认 xlsx 路径可通过环境变量 RULE_XLSX_PATH 或命令行 --xlsx 指定；缺省时打印用法。
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

# 保证脚本在任意工作目录下都能导入项目包（SmartAsk 项目根）
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from app.core.logging import configure_logging, get_logger  # noqa: E402
from app.services.rule_service import RuleService  # noqa: E402

logger = get_logger("import_rules")

_DEFAULT_XLSX = os.environ.get("RULE_XLSX_PATH", "")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """解析命令行参数。"""
    parser = argparse.ArgumentParser(
        description="从 xlsx 导入抽取规则（案例规则/安监报规则两个 sheet）",
    )
    parser.add_argument(
        "--xlsx",
        type=str,
        default=_DEFAULT_XLSX,
        help="xlsx 规则文件路径（默认取环境变量 RULE_XLSX_PATH，缺省时提示用法）",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        default=True,
        help="已存在模板时更新匹配行（默认开启）",
    )
    parser.add_argument(
        "--no-overwrite",
        action="store_false",
        dest="overwrite",
        help="跳过已存在的规则行（与 --overwrite 互斥）",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """脚本入口。返回 0 成功 / 1 失败。"""
    args = parse_args(argv)
    configure_logging(level=os.environ.get("LOG_LEVEL", "INFO"))

    xlsx_path = (args.xlsx or "").strip()
    if not xlsx_path:
        print("缺少 xlsx 路径，用法：")
        print("  python scripts/import_rules.py --xlsx /path/to/典型故障案例抽取规则-精简版.xlsx [--overwrite]")
        print("  # 或通过环境变量 RULE_XLSX_PATH 指定默认路径")
        return 1

    if not os.path.isfile(xlsx_path):
        logger.error("xlsx 文件不存在: %s", xlsx_path)
        return 1

    logger.info(
        "开始导入抽取规则: path=%s overwrite=%s",
        xlsx_path, args.overwrite,
    )
    try:
        result = RuleService().import_from_xlsx(
            xlsx_path=xlsx_path,
            overwrite=args.overwrite,
        )
    except Exception as exc:  # noqa: BLE001
        logger.error("导入失败: %s", exc)
        return 1

    template_code = result.get("template_code", "")
    imported_count = result.get("imported_count", 0)
    skipped_count = result.get("skipped_count", 0)
    print(
        f"导入完成: template_code={template_code} imported_count={imported_count} skipped_count={skipped_count}"
    )
    for code in _iter_template_codes(template_code):
        print(f"  - 模板 {code}: 导入 {imported_count} 条，跳过 {skipped_count} 条")
    return 0


def _iter_template_codes(template_code: str) -> list[str]:
    """将导入结果中的模板编码展开为列表（单值或逗号分隔）。"""
    if not template_code:
        return []
    codes = [c.strip() for c in template_code.split(",") if c.strip()]
    return codes or [template_code]


if __name__ == "__main__":
    raise SystemExit(main())
