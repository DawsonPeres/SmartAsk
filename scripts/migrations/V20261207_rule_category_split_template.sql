-- =====================================================================
-- 迁移脚本：规则类别区分 + 切分规则模板 + 处理任务切分模板字段
-- 说明：
--   1) extract_rule_template 增加 rule_category（extract-抽取 / cut-切分）
--   2) file_process_task 增加 split_template（切分规则模板编码）
-- 执行：docker exec -i mysql sh -c 'mysql -uroot -p123456 --default-character-set=utf8mb4 kg_rag' < V20261207_rule_category_split_template.sql
-- =====================================================================
SET NAMES utf8mb4;

ALTER TABLE extract_rule_template
    ADD COLUMN rule_category VARCHAR(16) NOT NULL DEFAULT 'extract' COMMENT '规则类别 extract-抽取规则 cut-切分规则' AFTER template_name;

ALTER TABLE file_process_task
    ADD COLUMN split_template VARCHAR(64) DEFAULT NULL COMMENT '切分规则模板编码（rule_category=cut）' AFTER split_rule;

ALTER TABLE file_process_task
    ADD COLUMN link_codes JSON DEFAULT NULL COMMENT '链路编码列表（可多选）' AFTER link_name;
