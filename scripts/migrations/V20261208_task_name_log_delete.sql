-- =====================================================================
-- 迁移脚本：任务名称 + 任务日志逻辑删除
-- 说明：
--   1) file_process_task 增加 task_name（任务名称，默认文件名+时间戳）
--   2) file_process_log 增加 is_deleted（逻辑删除）
-- 执行：docker exec -i mysql sh -c 'mysql -uroot -p123456 --default-character-set=utf8mb4 kg_rag' < V20261208_task_name_log_delete.sql
-- =====================================================================
SET NAMES utf8mb4;

ALTER TABLE file_process_task
    ADD COLUMN task_name VARCHAR(255) DEFAULT NULL COMMENT '任务名称（默认文件名+时间戳）' AFTER task_type;

ALTER TABLE file_process_log
    ADD COLUMN is_deleted INT NOT NULL DEFAULT 0 COMMENT '逻辑删除标记 0-正常 1-已删除' AFTER create_at;
