-- SmartAsk 初始化数据：意图分类 / 默认 Schema
-- 执行（务必显式 utf8mb4 防中文乱码）：
--   docker exec -i mysql sh -c 'mysql -uroot -p123456 --default-character-set=utf8mb4 kg_rag' < seed_data.sql

-- ============ 意图分类 ============
INSERT INTO qa_intent_category (intent_code, intent_name, sort, status, description) VALUES
('fault_emergency', '故障应急', 1, 1, '故障应急处置知识查询'),
('components', '部件结构', 2, 1, '部件结构与组成查询'),
('maintenance_operation', '检修运用知识', 3, 1, '检修规程与运用规则查询'),
('management_process', '管理流程知识', 4, 1, '管理制度与流程查询'),
('system_operation', '信息化系统操作知识', 5, 1, '信息化系统操作指导'),
('component_operating', '设备工装操作知识', 6, 1, '设备工装操作指导'),
('chitchat', '普通问答', 7, 1, '闲聊与通用问答');

-- ============ 默认 Schema：实体类型 ============
INSERT INTO graph_entity_type (type_name, type_code, description, status) VALUES
('失效模式（故障现象）', 'FAILURE_MODE', '故障现象实体', 1),
('故障原因', 'FAULT_CAUSE', '故障原因实体', 1),
('故障原理逻辑', 'FAULT_LOGIC', '故障原理与逻辑实体', 1),
('故障处置思路与措施', 'FAULT_MEASURE', '故障处置措施实体', 1),
('故障分类', 'FAULT_CATEGORY', '故障分类实体', 1),
('相关案例', 'RELATED_CASE', '相关案例实体', 1),
('故障代码', 'FAULT_CODE', '故障代码实体', 1),
('检查方式', 'CHECK_METHOD', '检查方式实体', 1),
('检查项点', 'CHECK_ITEM', '检查项点实体', 1),
('检修修程', 'MAINTENANCE_LEVEL', '检修修程实体', 1),
('设备工装操作', 'EQUIPMENT_OPERATION', '设备工装操作实体', 1),
('管理规范', 'MANAGEMENT_RULE', '管理规范实体', 1),
('通知', 'NOTICE', '通知实体', 1),
('相关附件', 'RELATED_ATTACHMENT', '相关附件实体', 1),
('责任部门', 'RESPONSIBLE_DEPT', '责任部门实体', 1),
('业务板块', 'BUSINESS_BOARD', '业务板块实体', 1),
('信息化系统操作', 'SYSTEM_OPERATION', '信息化系统操作实体', 1),
('图片', 'IMAGE', '图片实体', 1);

-- ============ 默认 Schema：关系类型 ============
INSERT INTO graph_relation_type (relation_name, relation_code, from_type, to_type, description, status) VALUES
('故障原因', 'HAS_CAUSE', '失效模式（故障现象）', '故障原因', '失效模式导致故障原因', 1),
('故障报出逻辑', 'REPORT_LOGIC', '失效模式（故障现象）', '故障原理逻辑', '失效模式的报出逻辑', 1),
('故障排查思路', 'TROUBLESHOOT', '故障原理逻辑', '故障原因', '故障排查思路', 1),
('定位原因', 'LOCATE_CAUSE', '故障处置思路与措施', '故障原因', '定位故障原因', 1),
('处置思路', 'HANDLE_MEASURE', '故障原因', '故障处置思路与措施', '故障处置思路', 1),
('伴随故障现象', 'CO_OCCUR', '失效模式（故障现象）', '失效模式（故障现象）', '伴随故障现象', 1),
('所属分类', 'BELONG_CATEGORY', '失效模式（故障现象）', '故障分类', '所属故障分类', 1),
('关联故障', 'RELATED_FAULT', '故障代码', '失效模式（故障现象）', '故障代码关联故障', 1),
('相关案例', 'RELATED_CASE', '', '相关案例', '相关案例关联', 1),
('检查方式', 'CHECK_METHOD', '检修修程', '检查方式', '检修修程的检查方式', 1),
('检查项点', 'CHECK_ITEM', '检查方式', '检查项点', '检查方式的项点', 1),
('部门', 'RESPONSIBLE_DEPT', '', '责任部门', '责任部门关联', 1),
('业务板块', 'BUSINESS_BOARD', '', '业务板块', '业务板块关联', 1),
('相关附件', 'RELATED_ATTACHMENT', '', '相关附件', '相关附件关联', 1),
('结构原理图片', 'STRUCTURE_IMAGE', '故障原理逻辑', '图片', '结构原理图片', 1),
('逻辑原理图片', 'LOGIC_IMAGE', '故障原理逻辑', '图片', '逻辑原理图片', 1),
('检查图片', 'CHECK_IMAGE', '检查项点', '图片', '检查图片', 1);