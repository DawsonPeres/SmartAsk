-- =====================================================================
-- 迁移脚本：文件处理任务日志表
-- 说明：新增 file_process_log 表，记录切分/抽取任务各阶段执行日志。
-- 执行：docker exec -i mysql sh -c 'mysql -uroot -p123456 --default-character-set=utf8mb4 kg_rag' < V20261207_file_process_log.sql
-- =====================================================================
SET NAMES utf8mb4;

CREATE TABLE IF NOT EXISTS `file_process_log` (
    `log_id`    VARCHAR(64)  NOT NULL COMMENT '日志ID（字符串主键）',
    `task_id`   VARCHAR(64)  NOT NULL COMMENT '关联处理任务ID',
    `file_id`   VARCHAR(64)  DEFAULT NULL COMMENT '关联文件ID',
    `stage`     VARCHAR(32)  DEFAULT NULL COMMENT '阶段 preprocess/cut/extract/organize/import/embed_upload',
    `level`     VARCHAR(16)  NOT NULL DEFAULT 'info' COMMENT '级别 info/warning/error',
    `message`   TEXT         DEFAULT NULL COMMENT '日志内容',
    `create_at` DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    PRIMARY KEY (`log_id`),
    KEY `idx_process_log_task` (`task_id`),
    KEY `idx_process_log_file` (`file_id`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci COMMENT = '文件处理任务日志';
