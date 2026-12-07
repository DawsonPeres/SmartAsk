"""系统常量：文件状态机/审核状态/意图/WS 消息类型/阶段枚举。"""
from __future__ import annotations

from enum import Enum


# ===================== 文件状态机 =====================
class FileStatus(str, Enum):
    UPLOADING = "uploading"      # 上传中
    SLICING = "slicing"          # 切分中
    EXTRACTING = "extracting"    # 抽取中
    IMPORTING = "importing"      # 入图中
    DONE = "done"                # 完成
    FAILED = "failed"            # 失败


# ===================== 审核状态 =====================
class ReviewStatus(str, Enum):
    PENDING = "pending"       # 待审核
    APPROVED = "approved"     # 已通过
    REJECTED = "rejected"     # 已拒绝


# ===================== 文档类型 =====================
class FileType(str, Enum):
    DOCX = "docx"
    PDF = "pdf"
    IMAGE = "image"


# ===================== 知识类型 =====================
class KnowledgeType(str, Enum):
    FAULT_EMERGENCY = "fault_emergency"        # 故障应急
    MAINTENANCE = "maintenance"                # 检修运用
    MANAGEMENT = "management"                  # 管理流程
    SYSTEM_OPERATION = "system_operation"      # 信息化系统操作
    EQUIPMENT_OPERATION = "equipment_operation"  # 设备工装操作


# ===================== 意图枚举 =====================
class IntentCode(str, Enum):
    FAULT_EMERGENCY = "fault_emergency"        # 故障应急
    COMPONENTS = "components"                  # 部件结构
    MAINTENANCE_OPERATION = "maintenance_operation"  # 检修运用
    MANAGEMENT_PROCESS = "management_process"  # 管理流程
    SYSTEM_OPERATION = "system_operation"      # 信息化系统操作
    COMPONENT_OPERATING = "component_operating"  # 设备工装操作
    CHITCHAT = "chitchat"                      # 普通问答


# ===================== 问答推理阶段 =====================
class QaStage(str, Enum):
    INTENT_RECOGNITION = "intent_recognition"   # 意图识别
    ENTITY_ALIGNMENT = "entity_alignment"       # 实体对齐
    KNOWLEDGE_ACQUIRE = "knowledge_acquire"     # 知识获取
    DOC_EXTRACT = "doc_extract"                 # 文档提取
    SUMMARY_OUTPUT = "summary_output"           # 汇总输出


# ===================== WS 消息类型 =====================
WS_CLIENT_TYPES = ["chat_send", "chat_stop", "intent_confirm", "entity_confirm"]
WS_SERVER_TYPES = [
    "connect_success",
    "intent_recognition_status",
    "entity_alignment_status",
    "knowledge_acquire_status",
    "doc_extract_status",
    "summary_output_status",
    "thinking_finished",
    "answer_stream",
    "wait_answer",
    "skip_output",
    "error",
    "finished",
]


# ===================== Redis key 前缀 =====================
REDIS_KEY = {
    "thinking_detail": "qa:thinking:detail:{message_id}",
    "thinking_status": "qa:thinking:status:{conversation_id}",
    "idempotent": "qa:request:idempotent:{request_id}",
    "task_queue": "smartask:task:queue",
    "schema_cache": "smartask:schema:{concept}",
    "file_status": "smartask:file:status:{file_id}",
}