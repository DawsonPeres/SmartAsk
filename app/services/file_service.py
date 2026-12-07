"""文件业务服务：上传 / MD5 去重 / 状态流转 / 查询 / 删除 / 下载。

所有方法自行通过 ``SessionLocal()`` 获取数据库会话（与 api 层的
``Depends(get_db)`` 解耦），异常统一抛 ``SmartAskError`` 体系。
"""
from __future__ import annotations

import hashlib
import logging
import mimetypes
import os
import tempfile
from typing import Any

from sqlalchemy import func, or_, select

from app.connectors.minio import minio_client
from app.connectors.mysql import SessionLocal
from app.core.constants import FileStatus, FileType
from app.core.exceptions import (
    ErrorCode,
    FileNotFoundError,
    InvalidParamsError,
    SmartAskError,
)
from app.core.logging import get_logger
from app.models.file_info import FileInfo
from app.utils.ids import generate_id

logger: logging.Logger = get_logger("services.file")

# 扩展名 -> 文件类型映射
_EXT_TO_TYPE: dict[str, FileType] = {
    ".docx": FileType.DOCX,
    ".doc": FileType.DOCX,
    ".pdf": FileType.PDF,
    ".png": FileType.IMAGE,
    ".jpg": FileType.IMAGE,
    ".jpeg": FileType.IMAGE,
    ".gif": FileType.IMAGE,
    ".bmp": FileType.IMAGE,
    ".webp": FileType.IMAGE,
}

# 扩展名 -> Content-Type 映射
_EXT_TO_CONTENT_TYPE: dict[str, str] = {
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".doc": "application/msword",
    ".pdf": "application/pdf",
}


def _detect_file_type(original_name: str) -> FileType:
    """根据原始文件名扩展名识别文件类型，不支持则抛 InvalidParamsError。"""
    ext = os.path.splitext(original_name or "")[1].lower()
    file_type = _EXT_TO_TYPE.get(ext)
    if file_type is None:
        raise InvalidParamsError(f"不支持的文件类型: {ext or '（无扩展名）'}")
    return file_type


def _guess_content_type(original_name: str) -> str:
    """根据扩展名推断 Content-Type。"""
    ext = os.path.splitext(original_name or "")[1].lower()
    content_type = _EXT_TO_CONTENT_TYPE.get(ext)
    if content_type:
        return content_type
    return mimetypes.guess_type(original_name or "")[0] or "application/octet-stream"


def _read_upload_bytes(file: Any) -> bytes:
    """从 UploadFile / 类文件对象读取全部字节。"""
    reader = getattr(file, "file", None)
    if reader is not None and hasattr(reader, "read"):
        try:
            return reader.read()
        except Exception as exc:  # noqa: BLE001
            raise InvalidParamsError(f"读取上传文件内容失败: {exc}") from exc
    if hasattr(file, "read"):
        try:
            return file.read()
        except Exception as exc:  # noqa: BLE001
            raise InvalidParamsError(f"读取上传文件内容失败: {exc}") from exc
    raise InvalidParamsError("无法读取上传文件内容（缺少 read 接口）")


def _upload_filename(file: Any) -> str:
    """从 UploadFile / 类文件对象提取原始文件名。"""
    return str(getattr(file, "filename", None) or getattr(file, "name", None) or "unnamed")


def _md5_hex(data: bytes) -> str:
    """计算字节串 MD5 十六进制摘要。"""
    return hashlib.md5(data).hexdigest()


class FileService:
    """文件域业务服务。"""

    def upload(
        self,
        directory_id: str | None,
        file: Any,
        action: int = 2,
        knowledge_id: int | None = None,
        entity_id: str | None = None,
    ) -> FileInfo:
        """上传文件到 MinIO 并落库 FileInfo。

        流程：读取字节 -> MD5 去重 -> 生成 file_id -> 落库（uploading）->
        MinIO 上传 -> 回写 file_url。MinIO 失败时状态置为 failed 并抛异常。
        """
        if file is None:
            raise InvalidParamsError("上传文件不能为空")
        data = _read_upload_bytes(file)
        original_name = _upload_filename(file)
        if not original_name or not data:
            raise InvalidParamsError("上传文件名为空或内容为空")
        file_type = _detect_file_type(original_name)
        file_md5 = _md5_hex(data)
        if self.check_duplicate(file_md5):
            raise SmartAskError(ErrorCode.FILE_EXISTS, f"文件已存在: {original_name}")

        ext = os.path.splitext(original_name)[1].lower()
        file_id = generate_id("file_")
        object_name = f"{file_id}{ext}"
        content_type = _guess_content_type(original_name)

        with SessionLocal() as db:
            record = FileInfo(
                file_id=file_id,
                directory_id=directory_id,
                file_name=object_name,  # 存储文件名（MinIO 对象名）
                original_name=original_name,
                file_size=len(data),
                file_type=file_type,
                file_md5=file_md5,
                file_path=object_name,
                file_url="",
                knowledge_id=knowledge_id,
                entity_id=entity_id,
                action=action,
                status=FileStatus.UPLOADING.value,
            )
            db.add(record)
            db.commit()

        try:
            minio_client.ensure_bucket()
            minio_client.upload_bytes(object_name, data, content_type)
        except SmartAskError as exc:
            with SessionLocal() as db:
                record = db.get(FileInfo, file_id)
                if record is not None:
                    record.status = FileStatus.FAILED.value
                    record.reason = f"MinIO 上传失败: {exc.detail}"
                    db.commit()
            raise SmartAskError(
                ErrorCode.FILE_UPLOAD_FAILED,
                f"文件上传失败: {exc.detail}",
            ) from exc

        with SessionLocal() as db:
            record = db.get(FileInfo, file_id)
            if record is None:
                raise FileNotFoundError(f"文件不存在: {file_id}")
            record.file_url = minio_client.get_presigned_url(object_name)
            db.commit()
            return record

    def check_duplicate(self, file_md5: str) -> bool:
        """按 MD5 检查文件是否已存在（未逻辑删除）。"""
        if not file_md5:
            return False
        with SessionLocal() as db:
            stmt = select(FileInfo.file_id).where(
                FileInfo.file_md5 == file_md5,
                FileInfo.is_deleted == 0,
            )
            return db.execute(stmt).first() is not None

    def update_status(
        self,
        file_id: str,
        status: FileStatus | str,
        reason: str | None = None,
    ) -> FileInfo:
        """更新文件处理状态与原因。"""
        if isinstance(status, str):
            try:
                status = FileStatus(status)
            except ValueError as exc:
                raise InvalidParamsError(f"非法文件状态: {status}") from exc
        with SessionLocal() as db:
            record = db.get(FileInfo, file_id)
            if record is None or record.is_deleted == 1:
                raise FileNotFoundError(f"文件不存在: {file_id}")
            record.status = status.value
            if reason is not None:
                record.reason = reason
            db.commit()
            return record

    def get(self, file_id: str) -> FileInfo:
        """按 ID 获取文件记录，不存在抛 FileNotFoundError。"""
        with SessionLocal() as db:
            record = db.get(FileInfo, file_id)
            if record is None or record.is_deleted == 1:
                raise FileNotFoundError(f"文件不存在: {file_id}")
            return record

    def list(
        self,
        directory_id: str | None = None,
        keyword: str | None = None,
        file_type: str | FileType | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        """分页查询文件列表，返回 {items, total, page, page_size}。"""
        page = max(1, int(page or 1))
        page_size = max(1, min(100, int(page_size or 20)))
        with SessionLocal() as db:
            conditions = [FileInfo.is_deleted == 0]
            if directory_id:
                conditions.append(FileInfo.directory_id == directory_id)
            if keyword:
                kw = f"%{keyword}%"
                conditions.append(
                    or_(FileInfo.original_name.like(kw), FileInfo.file_name.like(kw)),
                )
            if file_type:
                ft = file_type.value if isinstance(file_type, FileType) else file_type
                try:
                    ft = FileType(ft).value
                except ValueError as exc:
                    raise InvalidParamsError(f"非法文件类型: {file_type}") from exc
                conditions.append(FileInfo.file_type == ft)
            total = db.execute(
                select(func.count()).select_from(FileInfo).where(*conditions),
            ).scalar() or 0
            stmt = (
                select(FileInfo)
                .where(*conditions)
                .order_by(FileInfo.create_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            items = list(db.execute(stmt).scalars().all())
        return {"items": items, "total": total, "page": page, "page_size": page_size}

    def delete(self, file_ids: list[str]) -> dict[str, Any]:
        """逻辑删除文件（is_deleted=1），并尽力删除 MinIO 对象。"""
        if not file_ids:
            raise InvalidParamsError("待删除文件 ID 列表不能为空")
        deleted: list[str] = []
        with SessionLocal() as db:
            for file_id in file_ids:
                record = db.get(FileInfo, file_id)
                if record is None or record.is_deleted == 1:
                    continue
                record.is_deleted = 1
                record.status = FileStatus.FAILED.value
                record.reason = "文件已删除"
                deleted.append(file_id)
                # best-effort 删除 MinIO 对象，失败仅记日志不阻断
                try:
                    if record.file_path:
                        minio_client.delete_object(record.file_path)
                except SmartAskError as exc:
                    logger.warning(
                        "删除 MinIO 对象失败（忽略）: file_id=%s detail=%s",
                        file_id,
                        exc.detail,
                    )
            db.commit()
        return {"deleted": deleted, "total": len(deleted)}

    def download(self, file_id: str) -> bytes:
        """从 MinIO 拉取文件原始字节（下载到临时文件后读取）。"""
        record = self.get(file_id)
        object_name = record.file_path or f"{record.file_id}{os.path.splitext(record.original_name or "")[1].lower()}"
        tmp_path = ""
        try:
            with tempfile.NamedTemporaryFile(delete=False) as tmp:
                tmp_path = tmp.name
            minio_client.download_file(object_name, tmp_path)
            with open(tmp_path, "rb") as f:
                return f.read()
        except OSError as exc:
            raise SmartAskError(ErrorCode.INTERNAL_ERROR, f"下载文件失败: {exc}") from exc
        finally:
            if tmp_path:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass