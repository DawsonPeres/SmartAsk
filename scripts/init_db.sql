-- =====================================================================
-- SmartAsk 智能问答与知识图谱平台 - 数据库初始化脚本
-- 数据库: kg_rag   字符集: utf8mb4   排序规则: utf8mb4_unicode_ci
-- 引擎: InnoDB
-- 覆盖: 知识库/文件/目录/切片/抽取/图谱Schema/问答会话/消息/溯源/意图/审计日志
-- =====================================================================

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

-- 目标库: kg_rag（已存在，直接建表；执行务必显式 utf8mb4 防中文乱码）：
--   docker exec -i mysql sh -c 'mysql -uroot -p123456 --default-character-set=utf8mb4 kg_rag' < init_db.sql

-- ---------------------------------------------------------------------
-- 1. 知识库
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `knowledge_base` (
    `id`          BIGINT       NOT NULL AUTO_INCREMENT COMMENT '主键ID',
    `name`        VARCHAR(255) NOT NULL COMMENT '知识库名称',
    `description` VARCHAR(1024) DEFAULT NULL COMMENT '知识库描述',
    `status`      INT          NOT NULL DEFAULT 1 COMMENT '状态 1-启用 0-停用',
    `create_by`   BIGINT       DEFAULT NULL COMMENT '创建人ID',
    `create_at`   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `update_by`   BIGINT       DEFAULT NULL COMMENT '更新人ID',
    `update_at`   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    `is_deleted`  INT          NOT NULL DEFAULT 0 COMMENT '逻辑删除标记 0-正常 1-已删除',
    PRIMARY KEY (`id`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci COMMENT = '知识库';

-- ---------------------------------------------------------------------
-- 2. 知识标签
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `knowledge_tag` (
    `id`           BIGINT       NOT NULL AUTO_INCREMENT COMMENT '主键ID',
    `knowledge_id` BIGINT       NOT NULL COMMENT '所属知识库ID',
    `name`         VARCHAR(255) NOT NULL COMMENT '标签名称',
    `status`       INT          NOT NULL DEFAULT 1 COMMENT '状态 1-启用 0-停用',
    `create_by`    BIGINT       DEFAULT NULL COMMENT '创建人ID',
    `create_at`    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `update_by`    BIGINT       DEFAULT NULL COMMENT '更新人ID',
    `update_at`    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    `is_deleted`   INT          NOT NULL DEFAULT 0 COMMENT '逻辑删除标记 0-正常 1-已删除',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_knowledge_tag` (`knowledge_id`, `name`),
    KEY `idx_knowledge_tag_knowledge` (`knowledge_id`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci COMMENT = '知识标签';

-- ---------------------------------------------------------------------
-- 3. 知识标签-文件关联
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `knowledge_tag_file` (
    `id`         BIGINT      NOT NULL AUTO_INCREMENT COMMENT '主键ID',
    `tag_id`     BIGINT      NOT NULL COMMENT '标签ID',
    `file_id`    VARCHAR(64) NOT NULL COMMENT '文件ID',
    `create_by`  BIGINT      DEFAULT NULL COMMENT '创建人ID',
    `create_at`  DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `update_by`  BIGINT      DEFAULT NULL COMMENT '更新人ID',
    `update_at`  DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    `is_deleted` INT         NOT NULL DEFAULT 0 COMMENT '逻辑删除标记 0-正常 1-已删除',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_knowledge_tag_file` (`tag_id`, `file_id`),
    KEY `idx_kg_tag_file_file` (`file_id`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci COMMENT = '知识标签-文件关联';

-- ---------------------------------------------------------------------
-- 4. 文件信息
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `file_info` (
    `file_id`         VARCHAR(64)   NOT NULL COMMENT '文件ID（字符串主键）',
    `directory_id`    VARCHAR(64)   DEFAULT NULL COMMENT '所属目录ID',
    `file_name`       VARCHAR(255)  NOT NULL COMMENT '存储文件名',
    `original_name`   VARCHAR(255)  NOT NULL COMMENT '原始文件名',
    `file_size`       BIGINT        NOT NULL DEFAULT 0 COMMENT '文件大小（字节）',
    `file_type`       VARCHAR(32)   NOT NULL COMMENT '文件类型 docx/pdf/image',
    `file_md5`        VARCHAR(64)   DEFAULT NULL COMMENT '文件MD5',
    `file_path`       VARCHAR(1024) DEFAULT NULL COMMENT '文件存储路径',
    `file_url`        VARCHAR(1024) DEFAULT NULL COMMENT '文件访问URL',
    `knowledge_id`    BIGINT        DEFAULT NULL COMMENT '所属知识库ID',
    `entity_id`       VARCHAR(64)   DEFAULT NULL COMMENT '抽取实体ID（FileExtractionEntity.entity_id）',
    `action`          INT           NOT NULL DEFAULT 2 COMMENT '处理动作 0-入图 1-入库 2-普通',
    `status`          VARCHAR(32)   NOT NULL DEFAULT 'uploading' COMMENT '文件状态 uploading/slicing/extracting/importing/done/failed',
    `full_summary`    TEXT          COMMENT '全文摘要',
    `reason`          TEXT          COMMENT '状态原因/失败原因',
    `extract_category` VARCHAR(128) DEFAULT NULL COMMENT '抽取分类',
    `split_category`  VARCHAR(128) DEFAULT NULL COMMENT '切分分类',
    `custom_tags`     JSON          COMMENT '自定义标签（JSON）',
    `create_by`       BIGINT        DEFAULT NULL COMMENT '创建人ID',
    `create_at`       DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `update_by`       BIGINT        DEFAULT NULL COMMENT '更新人ID',
    `update_at`       DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    `is_deleted`      INT           NOT NULL DEFAULT 0 COMMENT '逻辑删除标记 0-正常 1-已删除',
    PRIMARY KEY (`file_id`),
    KEY `idx_file_info_directory` (`directory_id`),
    KEY `idx_file_info_knowledge` (`knowledge_id`),
    KEY `idx_file_info_status` (`status`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci COMMENT = '文件信息';

-- ---------------------------------------------------------------------
-- 5. 目录
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `directory` (
    `directory_id` VARCHAR(64)  NOT NULL COMMENT '目录ID（字符串主键）',
    `name`         VARCHAR(255) NOT NULL COMMENT '目录名称',
    `parent_id`    VARCHAR(64)  DEFAULT NULL COMMENT '父目录ID',
    `create_by`    BIGINT       DEFAULT NULL COMMENT '创建人ID',
    `create_at`    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `update_by`    BIGINT       DEFAULT NULL COMMENT '更新人ID',
    `update_at`    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    `is_deleted`   INT          NOT NULL DEFAULT 0 COMMENT '逻辑删除标记 0-正常 1-已删除',
    PRIMARY KEY (`directory_id`),
    KEY `idx_directory_parent` (`parent_id`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci COMMENT = '文件目录';

-- ---------------------------------------------------------------------
-- 6. 文件切片
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `file_slice` (
    `slice_id`      VARCHAR(64) NOT NULL COMMENT '切片ID（字符串主键）',
    `file_id`       VARCHAR(64) NOT NULL COMMENT '所属文件ID',
    `chunk_index`   INT         NOT NULL COMMENT '切片序号',
    `chunk_content` TEXT        NOT NULL COMMENT '切片内容',
    `page_number`   INT         DEFAULT NULL COMMENT '页码',
    `summary`       TEXT        COMMENT '切片摘要',
    `keywords`      JSON        COMMENT '关键词（JSON）',
    `chunk_location` JSON       COMMENT '切片位置信息（JSON）',
    `chunk_vector`  JSON        COMMENT '切片向量（JSON）',
    `review_status` VARCHAR(32) NOT NULL DEFAULT 'pending' COMMENT '审核状态 pending/approved/rejected',
    `reject_reason` TEXT        COMMENT '驳回原因',
    `create_at`     DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `update_at`     DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    PRIMARY KEY (`slice_id`),
    KEY `idx_file_slice_file_chunk` (`file_id`, `chunk_index`),
    KEY `idx_file_slice_review` (`review_status`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci COMMENT = '文件切片';

-- ---------------------------------------------------------------------
-- 7. 抽取实体
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `file_extraction_entity` (
    `entity_id`     VARCHAR(64)  NOT NULL COMMENT '实体ID（字符串主键）',
    `file_id`       VARCHAR(64)  NOT NULL COMMENT '所属文件ID',
    `concept_id`    VARCHAR(64)  DEFAULT NULL COMMENT '所属概念ID（FileExtractionConcept.concept_id）',
    `entity_name`   VARCHAR(255) NOT NULL COMMENT '实体名称',
    `tag`           VARCHAR(128) DEFAULT NULL COMMENT '实体标签',
    `disambiguation` VARCHAR(255) DEFAULT NULL COMMENT '实体消歧项（继承自任务）',
    `synonyms`      JSON         COMMENT '同义词（JSON）',
    `description`   TEXT         COMMENT '实体描述',
    `img_url`       VARCHAR(1024) DEFAULT NULL COMMENT '图片URL',
    `video_url`     VARCHAR(1024) DEFAULT NULL COMMENT '视频URL',
    `fragment`      TEXT         COMMENT '片段/证据文本',
    `conflict_status` VARCHAR(32) DEFAULT 'none' COMMENT '冲突状态 none/conflict/merged/deleted',
    `conflict_with`   VARCHAR(255) DEFAULT NULL COMMENT '冲突的已有实体名',
    `review_status` VARCHAR(32)  NOT NULL DEFAULT 'pending' COMMENT '审核状态 pending/approved/rejected',
    `reject_reason` TEXT         COMMENT '驳回原因',
    `create_at`     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `update_at`     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    PRIMARY KEY (`entity_id`),
    KEY `idx_ext_entity_file` (`file_id`),
    KEY `idx_ext_entity_concept` (`concept_id`),
    KEY `idx_ext_entity_review` (`review_status`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci COMMENT = '抽取实体';

-- ---------------------------------------------------------------------
-- 8. 抽取属性
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `file_extraction_attribute` (
    `id`              BIGINT      NOT NULL AUTO_INCREMENT COMMENT '主键ID',
    `entity_id`       VARCHAR(64) NOT NULL COMMENT '所属实体ID',
    `attr_name`       VARCHAR(128) NOT NULL COMMENT '属性名',
    `attr_type`       VARCHAR(64)  DEFAULT NULL COMMENT '属性类型',
    `attr_value`      TEXT        NOT NULL COMMENT '属性值',
    `source_chunk_id` VARCHAR(64) DEFAULT NULL COMMENT '来源切片ID',
    `review_status`   VARCHAR(32) NOT NULL DEFAULT 'pending' COMMENT '审核状态 pending/approved/rejected',
    `reject_reason`   TEXT        COMMENT '驳回原因',
    PRIMARY KEY (`id`),
    KEY `idx_ext_attr_entity` (`entity_id`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci COMMENT = '抽取实体属性';

-- ---------------------------------------------------------------------
-- 9. 抽取关系
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `file_extraction_relation` (
    `relation_id`      VARCHAR(64)  NOT NULL COMMENT '关系ID（字符串主键）',
    `file_id`          VARCHAR(64)  NOT NULL COMMENT '所属文件ID',
    `relation_from`    VARCHAR(64)  NOT NULL COMMENT '源实体ID',
    `relation_from_name` VARCHAR(255) DEFAULT NULL COMMENT '源实体名称',
    `relation_to`      VARCHAR(64)  NOT NULL COMMENT '目标实体ID',
    `relation_to_name` VARCHAR(255) DEFAULT NULL COMMENT '目标实体名称',
    `relation_type`    VARCHAR(128) DEFAULT NULL COMMENT '关系类型',
    `relation_name`    VARCHAR(255) DEFAULT NULL COMMENT '关系名称',
    `source_chunk_id`  VARCHAR(64)  DEFAULT NULL COMMENT '来源切片ID',
    `review_status`    VARCHAR(32)  NOT NULL DEFAULT 'pending' COMMENT '审核状态 pending/approved/rejected',
    `reject_reason`    TEXT         COMMENT '驳回原因',
    `create_at`        DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `update_at`        DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    PRIMARY KEY (`relation_id`),
    KEY `idx_ext_relation_file` (`file_id`),
    KEY `idx_ext_relation_from` (`relation_from`),
    KEY `idx_ext_relation_to` (`relation_to`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci COMMENT = '抽取实体关系';

-- ---------------------------------------------------------------------
-- 10. 抽取概念
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `file_extraction_concept` (
    `concept_id`        VARCHAR(64)  NOT NULL COMMENT '概念ID（字符串主键）',
    `concept_name`      VARCHAR(255) NOT NULL COMMENT '概念名称',
    `parent_concept_id` VARCHAR(64)  DEFAULT NULL COMMENT '父概念ID',
    `description`       TEXT         COMMENT '概念描述',
    `create_at`         DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `update_at`         DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    PRIMARY KEY (`concept_id`),
    KEY `idx_ext_concept_parent` (`parent_concept_id`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci COMMENT = '抽取概念';

-- ---------------------------------------------------------------------
-- 11. 抽取图片
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `file_extraction_image` (
    `id`         BIGINT       NOT NULL AUTO_INCREMENT COMMENT '主键ID',
    `file_id`    VARCHAR(64)  NOT NULL COMMENT '所属文件ID',
    `entity_id`  VARCHAR(64)  DEFAULT NULL COMMENT '所属实体ID',
    `image_url`  VARCHAR(1024) NOT NULL COMMENT '图片URL',
    `create_at`  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    PRIMARY KEY (`id`),
    KEY `idx_ext_image_file` (`file_id`),
    KEY `idx_ext_image_entity` (`entity_id`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci COMMENT = '抽取图片';

-- ---------------------------------------------------------------------
-- 12. 抽取表格
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `file_extraction_table` (
    `id`            BIGINT      NOT NULL AUTO_INCREMENT COMMENT '主键ID',
    `file_id`       VARCHAR(64) NOT NULL COMMENT '所属文件ID',
    `chunk_id`      VARCHAR(64) DEFAULT NULL COMMENT '所属切片ID',
    `table_content` JSON        COMMENT '表格内容（JSON）',
    `create_at`     DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    PRIMARY KEY (`id`),
    KEY `idx_ext_table_file` (`file_id`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci COMMENT = '抽取表格';

-- ---------------------------------------------------------------------
-- 13. 图谱实体类型
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `graph_entity_type` (
    `id`          BIGINT       NOT NULL AUTO_INCREMENT COMMENT '主键ID',
    `type_name`   VARCHAR(128) NOT NULL COMMENT '实体类型名称',
    `type_code`   VARCHAR(64)  NOT NULL COMMENT '实体类型编码（唯一）',
    `description` VARCHAR(1024) DEFAULT NULL COMMENT '类型描述',
    `attributes`  JSON         COMMENT '属性定义（JSON）',
    `status`      INT          NOT NULL DEFAULT 1 COMMENT '状态 1-启用 0-停用',
    `create_by`   BIGINT       DEFAULT NULL COMMENT '创建人ID',
    `create_at`   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `update_by`   BIGINT       DEFAULT NULL COMMENT '更新人ID',
    `update_at`   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    `is_deleted`  INT          NOT NULL DEFAULT 0 COMMENT '逻辑删除标记 0-正常 1-已删除',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_graph_entity_type_code` (`type_code`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci COMMENT = '图谱实体类型';

-- ---------------------------------------------------------------------
-- 14. 图谱关系类型
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `graph_relation_type` (
    `id`            BIGINT       NOT NULL AUTO_INCREMENT COMMENT '主键ID',
    `relation_name` VARCHAR(128) NOT NULL COMMENT '关系名称',
    `relation_code` VARCHAR(64)  NOT NULL COMMENT '关系编码（唯一）',
    `from_type`     VARCHAR(64)  NOT NULL COMMENT '源实体类型编码',
    `to_type`       VARCHAR(64)  NOT NULL COMMENT '目标实体类型编码',
    `description`   VARCHAR(1024) DEFAULT NULL COMMENT '关系描述',
    `status`        INT          NOT NULL DEFAULT 1 COMMENT '状态 1-启用 0-停用',
    `create_by`     BIGINT       DEFAULT NULL COMMENT '创建人ID',
    `create_at`     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `update_by`     BIGINT       DEFAULT NULL COMMENT '更新人ID',
    `update_at`     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    `is_deleted`    INT          NOT NULL DEFAULT 0 COMMENT '逻辑删除标记 0-正常 1-已删除',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_graph_relation_type_code` (`relation_code`),
    KEY `idx_graph_relation_from_to` (`from_type`, `to_type`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci COMMENT = '图谱关系类型';

-- ---------------------------------------------------------------------
-- 15. 图谱Schema映射
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `graph_schema_mapping` (
    `id`             BIGINT       NOT NULL AUTO_INCREMENT COMMENT '主键ID',
    `source_table`   VARCHAR(128) NOT NULL COMMENT '源数据表',
    `source_field`   VARCHAR(128) NOT NULL COMMENT '源字段',
    `target_concept` VARCHAR(128) DEFAULT NULL COMMENT '目标概念',
    `target_property` VARCHAR(128) DEFAULT NULL COMMENT '目标属性',
    `mapping_rule`   JSON         COMMENT '映射规则（JSON）',
    `create_by`      BIGINT       DEFAULT NULL COMMENT '创建人ID',
    `create_at`      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `update_by`      BIGINT       DEFAULT NULL COMMENT '更新人ID',
    `update_at`      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    `is_deleted`     INT          NOT NULL DEFAULT 0 COMMENT '逻辑删除标记 0-正常 1-已删除',
    PRIMARY KEY (`id`),
    KEY `idx_graph_mapping_source` (`source_table`, `source_field`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci COMMENT = '图谱Schema映射';

-- ---------------------------------------------------------------------
-- 16. 问答会话
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `qa_conversation` (
    `conversation_id`       VARCHAR(64) NOT NULL COMMENT '会话ID（字符串主键）',
    `user_id`               BIGINT      DEFAULT NULL COMMENT '用户ID',
    `title`                 VARCHAR(255) DEFAULT NULL COMMENT '会话标题',
    `knowledge_id`          BIGINT      DEFAULT NULL COMMENT '所属知识库ID',
    `conversation_summary`  TEXT        COMMENT '会话摘要',
    `summary_status`        INT         NOT NULL DEFAULT 3 COMMENT '摘要状态 1-生成中 2-生成成功 3-未生成',
    `summary_generate_time` DATETIME    DEFAULT NULL COMMENT '摘要生成时间',
    `status`                INT         NOT NULL DEFAULT 1 COMMENT '会话状态 1-正常 0-关闭',
    `last_message_time`     DATETIME    DEFAULT NULL COMMENT '最后消息时间',
    `message_count`         INT         NOT NULL DEFAULT 0 COMMENT '消息数量',
    `create_time`           DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `update_time`           DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    `is_deleted`            INT         NOT NULL DEFAULT 0 COMMENT '逻辑删除标记 0-正常 1-已删除',
    PRIMARY KEY (`conversation_id`),
    KEY `idx_qa_conversation_user` (`user_id`),
    KEY `idx_qa_conversation_knowledge` (`knowledge_id`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci COMMENT = '问答会话';

-- ---------------------------------------------------------------------
-- 17. 问答消息
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `qa_message` (
    `message_id`      VARCHAR(64)  NOT NULL COMMENT '消息ID（字符串主键）',
    `conversation_id` VARCHAR(64)  NOT NULL COMMENT '所属会话ID',
    `role`            VARCHAR(32)  NOT NULL COMMENT '角色 user/assistant/system',
    `content`         TEXT        NOT NULL COMMENT '消息内容',
    `knowledge_id`    INT         DEFAULT NULL COMMENT '所属知识库ID',
    `intent_code`     VARCHAR(64) DEFAULT NULL COMMENT '意图编码（IntentCode）',
    `status`          INT         NOT NULL DEFAULT 1 COMMENT '消息状态 1-正常 0-失败',
    `sequence`        INT         DEFAULT NULL COMMENT '会话内消息序号',
    `error_code`      VARCHAR(64) DEFAULT NULL COMMENT '错误编码',
    `error_msg`       TEXT        COMMENT '错误信息',
    `create_time`     DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `update_time`     DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    `is_deleted`      INT         NOT NULL DEFAULT 0 COMMENT '逻辑删除标记 0-正常 1-已删除',
    PRIMARY KEY (`message_id`),
    KEY `idx_qa_message_conversation` (`conversation_id`),
    KEY `idx_qa_message_intent` (`intent_code`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci COMMENT = '问答消息';

-- ---------------------------------------------------------------------
-- 18. 问答消息知识来源
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `qa_message_knowledge_source` (
    `id`              BIGINT       NOT NULL AUTO_INCREMENT COMMENT '主键ID',
    `message_id`      VARCHAR(64)  NOT NULL COMMENT '所属消息ID',
    `knowledge_id`    BIGINT       DEFAULT NULL COMMENT '知识库ID',
    `doc_id`          VARCHAR(64)  DEFAULT NULL COMMENT '文档ID',
    `doc_title`       VARCHAR(255) DEFAULT NULL COMMENT '文档标题',
    `similarity`      DECIMAL(5,4) DEFAULT NULL COMMENT '相似度',
    `content_snippet` TEXT         COMMENT '内容片段',
    `create_time`     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    PRIMARY KEY (`id`),
    KEY `idx_qa_knowledge_source_message` (`message_id`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci COMMENT = '问答消息知识来源';

-- ---------------------------------------------------------------------
-- 19. 意图分类
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `qa_intent_category` (
    `intent_code`  VARCHAR(64)  NOT NULL COMMENT '意图编码（字符串主键）',
    `intent_name`  VARCHAR(128) NOT NULL COMMENT '意图名称',
    `sort`         INT          DEFAULT NULL COMMENT '排序值',
    `status`       INT          NOT NULL DEFAULT 1 COMMENT '状态 1-启用 0-停用',
    `description`  VARCHAR(1024) DEFAULT NULL COMMENT '意图描述',
    `create_time`  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `update_time`  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    PRIMARY KEY (`intent_code`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci COMMENT = '意图分类';

-- ---------------------------------------------------------------------
-- 20. 操作审计日志
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `audit_log` (
    `id`              BIGINT       NOT NULL AUTO_INCREMENT COMMENT '主键ID',
    `user_id`         BIGINT       DEFAULT NULL COMMENT '用户ID',
    `conversation_id` VARCHAR(64)  DEFAULT NULL COMMENT '会话ID',
    `action`          VARCHAR(128) DEFAULT NULL COMMENT '操作动作',
    `detail`          TEXT         COMMENT '操作详情',
    `ip`              VARCHAR(64)  DEFAULT NULL COMMENT '操作IP',
    `create_time`     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    PRIMARY KEY (`id`),
    KEY `idx_audit_log_user` (`user_id`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci COMMENT = '操作审计日志';

SET FOREIGN_KEY_CHECKS = 1;


-- ============ 图谱迁移日志表（第 21 张，V 前缀迁移脚本执行历史） ============
CREATE TABLE IF NOT EXISTS `graph_migration_log` (
    `id`             BIGINT       NOT NULL AUTO_INCREMENT COMMENT '主键ID',
    `script_name`    VARCHAR(255) NOT NULL COMMENT '迁移脚本名（V 前缀）',
    `version`        VARCHAR(64)  NOT NULL COMMENT '版本号',
    `status`         VARCHAR(32)  NOT NULL DEFAULT 'applied' COMMENT '状态 applied/failed',
    `script_content` TEXT         COMMENT '脚本内容',
    `error_msg`      TEXT         COMMENT '失败原因',
    `applied_at`     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '执行时间',
    `create_by`      BIGINT       DEFAULT NULL COMMENT '操作人ID',
    PRIMARY KEY (`id`),
    KEY `idx_migration_script` (`script_name`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci COMMENT = '图谱 Schema 迁移日志';
-- 完成：共 23 张表

-- ============ 抽取规则配置（规则模板 + 规则明细） ============
CREATE TABLE IF NOT EXISTS `extract_rule_template` (
    `template_code` VARCHAR(64)   NOT NULL COMMENT '模板编码（主键）',
    `template_name` VARCHAR(128)  NOT NULL COMMENT '模板名称',
    `rule_category` VARCHAR(16)   NOT NULL DEFAULT 'extract' COMMENT '规则类别 extract-抽取规则 cut-切分规则',
    `description`   TEXT          COMMENT '模板说明',
    `status`        INT           NOT NULL DEFAULT 1 COMMENT '状态 1-启用 0-停用',
    `version`       INT           NOT NULL DEFAULT 1 COMMENT '版本号',
    `id`            BIGINT        DEFAULT NULL COMMENT '冗余自增ID（非主键）',
    `create_by`     BIGINT        DEFAULT NULL COMMENT '创建人ID',
    `create_at`     DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `update_by`     BIGINT        DEFAULT NULL COMMENT '更新人ID',
    `update_at`     DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    `is_deleted`    INT           NOT NULL DEFAULT 0 COMMENT '逻辑删除标记 0-正常 1-已删除',
    PRIMARY KEY (`template_code`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci COMMENT = '抽取规则模板';

CREATE TABLE IF NOT EXISTS `extract_rule_item` (
    `id`              BIGINT       NOT NULL AUTO_INCREMENT COMMENT '主键ID',
    `template_code`   VARCHAR(64)  NOT NULL COMMENT '所属模板编码',
    `link_code`       VARCHAR(64)  DEFAULT NULL COMMENT '所属schema链路编码',
    `link_name`       VARCHAR(255) DEFAULT NULL COMMENT 'schema链路名称',
    `entity_type`     VARCHAR(128) NOT NULL COMMENT '抽取要素（实体类型名称）',
    `entity_type_code` VARCHAR(64) DEFAULT NULL COMMENT '关联schema实体类型编码',
    `attr_name`       VARCHAR(128) DEFAULT NULL COMMENT '属性名（为空表示实体本身级规则）',
    `rule_text`       TEXT         COMMENT '抽取规则（regex-正则/prompt-提示词/image-图片说明）',
    `new_rule_text`   TEXT         COMMENT '新的抽取规则',
    `supplement_rule` TEXT         COMMENT '补充抽取规则',
    `process_mode`    VARCHAR(64)  DEFAULT NULL COMMENT '处理方式（兼容旧字段）',
    `rule_type`       VARCHAR(32)  DEFAULT 'prompt' COMMENT '规则类型 regex-正则匹配 prompt-模型提示词 image-图片',
    `sample_text`     TEXT         COMMENT '案例文本/抽取样例',
    `sort_order`      INT          NOT NULL DEFAULT 0 COMMENT '排序号',
    `status`          INT          NOT NULL DEFAULT 1 COMMENT '状态 1-启用 0-停用',
    `create_by`       BIGINT       DEFAULT NULL COMMENT '创建人ID',
    `create_at`       DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `update_by`       BIGINT       DEFAULT NULL COMMENT '更新人ID',
    `update_at`       DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    `is_deleted`      INT          NOT NULL DEFAULT 0 COMMENT '逻辑删除标记 0-正常 1-已删除',
    PRIMARY KEY (`id`),
    KEY `idx_rule_template_code` (`template_code`),
    KEY `idx_extract_rule_item_link` (`link_code`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci COMMENT = '抽取规则明细';
-- ---------------------------------------------------------------------
-- 文件处理任务（切分/抽取双线中间模块）
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `file_process_task` (
    `task_id`         VARCHAR(64)  NOT NULL COMMENT '任务ID（字符串主键）',
    `task_type`       VARCHAR(16)  NOT NULL COMMENT '线类型 cut-切分线 extract-抽取线',
    `task_name`       VARCHAR(255) DEFAULT NULL COMMENT '任务名称（默认文件名+时间戳）',
    `disambiguation`  VARCHAR(255) DEFAULT NULL COMMENT '消歧项（抽取任务创建时必填）',
    `file_id`         VARCHAR(64)  NOT NULL COMMENT '关联文件ID',
    `plan_id`         VARCHAR(64)  DEFAULT NULL COMMENT '流水线计划ID（同一文件同批任务共享）',
    `seq`             INT          DEFAULT 1 COMMENT '流水线内序号',
    `next_task_id`    VARCHAR(64)  DEFAULT NULL COMMENT '流水线下一任务ID（当前完成且通过后自动创建）',
    `link_code`       VARCHAR(64)  DEFAULT NULL COMMENT '关联schema链路编码（抽取线必填）',
    `link_name`       VARCHAR(255) DEFAULT NULL COMMENT '链路名称快照（主链路）',
    `link_codes`      JSON         DEFAULT NULL COMMENT '链路编码列表（可多选）',
    `concepts`        JSON         DEFAULT NULL COMMENT '链路概念编码列表快照',
    `split_rule`      VARCHAR(32)  DEFAULT 'auto' COMMENT '切分规则 h1/h2/auto/regex',
    `split_template`  VARCHAR(64)  DEFAULT NULL COMMENT '切分规则模板编码（rule_category=cut）',
    `extract_template` VARCHAR(64) DEFAULT NULL COMMENT '抽取规则模板编码（抽取线必填）',
    `status`          VARCHAR(32)  NOT NULL DEFAULT 'pending' COMMENT '任务状态 pending/processing/done/failed/stopped',
    `stage`           VARCHAR(32)  DEFAULT NULL COMMENT '当前阶段 parse/cut/extract/review',
    `progress`        JSON         DEFAULT NULL COMMENT '各阶段进度百分比',
    `error_msg`       TEXT         DEFAULT NULL COMMENT '失败原因',
    `summary`         TEXT         DEFAULT NULL COMMENT '任务文件摘要',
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

-- ---------------------------------------------------------------------
-- 文件处理任务日志
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `file_process_log` (
    `log_id`    VARCHAR(64)  NOT NULL COMMENT '日志ID（字符串主键）',
    `task_id`   VARCHAR(64)  NOT NULL COMMENT '关联处理任务ID',
    `file_id`   VARCHAR(64)  DEFAULT NULL COMMENT '关联文件ID',
    `stage`     VARCHAR(32)  DEFAULT NULL COMMENT '阶段 preprocess/cut/extract/organize/import/embed_upload',
    `level`     VARCHAR(16)  NOT NULL DEFAULT 'info' COMMENT '级别 info/warning/error',
    `message`   TEXT         DEFAULT NULL COMMENT '日志内容',
    `create_at` DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    `is_deleted` INT         NOT NULL DEFAULT 0 COMMENT '逻辑删除标记 0-正常 1-已删除',
    PRIMARY KEY (`log_id`),
    KEY `idx_process_log_task` (`task_id`),
    KEY `idx_process_log_file` (`file_id`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci COMMENT = '文件处理任务日志';
