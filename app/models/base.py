"""公共实体基类（mixin）：审计字段 + 逻辑删除标记。

- BaseEntity: id 主键 + 审计字段 + 逻辑删除标记（适用于自增主键表）
- AuditEntity: 仅审计字段 + 逻辑删除标记（适用于字符串主键表，如 directory/file_info）
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Integer, text
from sqlalchemy.orm import Mapped, mapped_column


class AuditEntity:
    """公共审计字段 mixin（不含 id 主键）。

    供字符串主键的业务模型继承（如 directory、file_info），
    仅提供 create_by/create_at/update_by/update_at/is_deleted。
    """

    create_by: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
        comment="创建人ID",
    )
    create_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
        comment="创建时间",
    )
    update_by: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
        comment="更新人ID",
    )
    update_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
        comment="更新时间",
    )
    is_deleted: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
        comment="逻辑删除标记 0-正常 1-已删除",
    )


class BaseEntity(AuditEntity):
    """公共实体 mixin，被业务模型继承。

    - id: BigInteger 自增主键
    - create_by/update_by: 创建人/更新人 ID（BigInteger，可空）
    - create_at/update_at: 创建/更新时间（DEFAULT CURRENT_TIMESTAMP / ON UPDATE）
    - is_deleted: 逻辑删除标记（0-正常，1-已删除）
    """

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
        comment="主键ID",
    )
