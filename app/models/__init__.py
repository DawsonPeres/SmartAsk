"""ORM 数据模型统一导出。

所有模型从 app.models 导入，避免直接依赖具体模块路径。
"""
from __future__ import annotations

from app.models.base import BaseEntity
from app.models.conversation import QaConversation
from app.models.directory import Directory
from app.models.extraction import (
    FileExtractionAttribute,
    FileExtractionConcept,
    FileExtractionEntity,
    FileExtractionImage,
    FileExtractionRelation,
    FileExtractionTable,
)
from app.models.extract_rule import ExtractRuleItem, ExtractRuleTemplate
from app.models.file_info import FileInfo
from app.models.file_process_log import FileProcessLog
from app.models.file_process_task import FileProcessTask
from app.models.file_slice import FileSlice
from app.models.graph_schema import GraphEntityType, GraphRelationType, GraphSchemaLink, GraphSchemaMapping
from app.models.intent import QaIntentCategory
from app.models.knowledge import KnowledgeBase, KnowledgeTag, KnowledgeTagFile
from app.models.knowledge_source import QaMessageKnowledgeSource
from app.models.migration_log import MigrationLog
from app.models.message import QaMessage
from app.models.audit_log import AuditLog

__all__ = [
    'BaseEntity',
    'KnowledgeBase',
    'KnowledgeTag',
    'KnowledgeTagFile',
    'FileInfo',
    'FileProcessTask',
    'FileProcessLog',
    'Directory',
    'FileSlice',
    'FileExtractionEntity',
    'FileExtractionAttribute',
    'FileExtractionRelation',
    'FileExtractionConcept',
    'FileExtractionImage',
    'FileExtractionTable',
    'GraphEntityType',
    'GraphRelationType',
    'GraphSchemaMapping',
    'GraphSchemaLink',
    'QaConversation',
    'QaMessage',
    'QaMessageKnowledgeSource',
    'QaIntentCategory',
    'AuditLog',
    'MigrationLog',
    'ExtractRuleTemplate',
    'ExtractRuleItem',
]