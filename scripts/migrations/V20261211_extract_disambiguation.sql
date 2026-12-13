-- =====================================================================
-- 迁移脚本：抽取任务消歧项 + 实体冲突字段
-- 说明：
--   1) file_process_task 增加 disambiguation（消歧项）、summary（文件摘要）
--   2) file_extraction_entity 增加 disambiguation / conflict_status / conflict_with
-- 执行：docker exec -i mysql sh -c 'mysql -uroot -p123456 --default-character-set=utf8mb4 kg_rag' < V20261211_extract_disambiguation.sql
-- =====================================================================
SET NAMES utf8mb4;

ALTER TABLE file_process_task
    ADD COLUMN disambiguation VARCHAR(255) DEFAULT NULL COMMENT '消歧项（抽取任务创建时必填）' AFTER task_name,
    ADD COLUMN summary TEXT DEFAULT NULL COMMENT '任务文件摘要' AFTER error_msg;

ALTER TABLE file_extraction_entity
    ADD COLUMN disambiguation VARCHAR(255) DEFAULT NULL COMMENT '实体消歧项（继承自任务）' AFTER tag,
    ADD COLUMN conflict_status VARCHAR(32) DEFAULT 'none' COMMENT '冲突状态 none/conflict/merged/deleted' AFTER review_status,
    ADD COLUMN conflict_with VARCHAR(255) DEFAULT NULL COMMENT '冲突的已有实体名' AFTER conflict_status;
