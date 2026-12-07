-- =====================================================================
-- 迁移脚本：文件处理任务中间模块（切分/抽取双线）
-- 说明：新增 file_process_task 表，位于「文件管理」与「切分/抽取审核」之间，
--       支持发起/停止切分、抽取任务，绑定 schema 链路与概念，记录各阶段进度。
-- 执行：docker exec -i mysql sh -c 'mysql -uroot -p123456 --default-character-set=utf8mb4 kg_rag' < V20261207_file_process_task.sql
-- =====================================================================
SET NAMES utf8mb4;

CREATE TABLE IF NOT EXISTS `file_process_task` (
    `task_id`         VARCHAR(64)  NOT NULL COMMENT '任务ID（字符串主键）',
    `task_type`       VARCHAR(16)  NOT NULL COMMENT '线类型 cut-切分线 extract-抽取线',
    `file_id`         VARCHAR(64)  NOT NULL COMMENT '关联文件ID',
    `plan_id`         VARCHAR(64)  DEFAULT NULL COMMENT '流水线计划ID（同一文件同批任务共享）',
    `seq`             INT          DEFAULT 1 COMMENT '流水线内序号',
    `next_task_id`    VARCHAR(64)  DEFAULT NULL COMMENT '流水线下一任务ID（当前完成且通过后自动创建）',
    `link_code`       VARCHAR(64)  DEFAULT NULL COMMENT '关联schema链路编码（抽取线必填）',
    `link_name`       VARCHAR(255) DEFAULT NULL COMMENT '链路名称快照',
    `concepts`        JSON         DEFAULT NULL COMMENT '链路概念编码列表快照',
    `split_rule`      VARCHAR(32)  DEFAULT 'auto' COMMENT '切分规则 h1/h2/auto',
    `extract_template` VARCHAR(64) DEFAULT NULL COMMENT '抽取规则模板编码（抽取线必填）',
    `status`          VARCHAR(32)  NOT NULL DEFAULT 'pending' COMMENT '任务状态 pending/processing/done/failed/stopped',
    `stage`           VARCHAR(32)  DEFAULT NULL COMMENT '当前阶段 parse/cut/extract/review',
    `progress`        JSON         DEFAULT NULL COMMENT '各阶段进度百分比',
    `error_msg`       TEXT         DEFAULT NULL COMMENT '失败原因',
    `started_at`      DATETIME     DEFAULT NULL COMMENT '开始时间',
    `stopped_at`      DATETIME     DEFAULT NULL COMMENT '停止时间',
    `finished_at`     DATETIME     DEFAULT NULL COMMENT '完成时间',
    `create_by`       BIGINT       DEFAULT NULL COMMENT '创建人ID',
    `create_at`       DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `update_by`       BIGINT       DEFAULT NULL COMMENT '更新人ID',
    `update_at`       DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    `is_deleted`      INT          NOT NULL DEFAULT 0 COMMENT '逻辑删除标记 0-正常 1-已删除',
    PRIMARY KEY (`task_id`),
    KEY `idx_process_task_file` (`file_id`),
    KEY `idx_process_task_type` (`task_type`),
    KEY `idx_process_task_status` (`status`),
    KEY `idx_process_task_link` (`link_code`),
    KEY `idx_process_task_plan` (`plan_id`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci COMMENT = '文件处理任务（切分/抽取双线中间模块）';
