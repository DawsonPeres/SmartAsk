-- =====================================================================
-- 迁移脚本：规则配置模块扩展
-- 说明：extract_rule_item 增加 schema 实体关联与规则类型字段，
--       使规则配置遵循「模板 → schema 实体 → 属性规则（正则/提示词/图片）」模型。
-- 执行：docker exec -i mysql sh -c 'mysql -uroot -p123456 --default-character-set=utf8mb4 kg_rag' < V20261207_extract_rule_link_rule_type.sql
-- =====================================================================
SET NAMES utf8mb4;

ALTER TABLE extract_rule_item
    ADD COLUMN entity_type_code VARCHAR(64) DEFAULT NULL COMMENT '关联schema实体类型编码' AFTER entity_type,
    ADD COLUMN rule_type VARCHAR(32) DEFAULT 'prompt' COMMENT '规则类型 regex-正则匹配 prompt-模型提示词 image-图片' AFTER process_mode;
