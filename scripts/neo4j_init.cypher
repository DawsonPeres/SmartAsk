// SmartAsk Neo4j 初始化 DDL：约束 / 索引 / 基线 Schema
// 执行方式：cypher-shell -a bolt://127.0.0.1:7687 -u neo4j -p xxx < neo4j_init.cypher

// ============ 1. 唯一性约束（公共基标签 KgmsEntity 承载跨类型全局唯一） ============
CREATE CONSTRAINT entity_canonical_key_unique IF NOT EXISTS
FOR (n:KgmsEntity) REQUIRE n.canonical_key IS UNIQUE;

CREATE CONSTRAINT doc_id_unique IF NOT EXISTS
FOR (d:Document) REQUIRE d.doc_id IS UNIQUE;

CREATE CONSTRAINT slice_id_unique IF NOT EXISTS
FOR (s:Slice) REQUIRE s.slice_id IS UNIQUE;

// ============ 2. 存在性约束（溯源必填） ============
CREATE CONSTRAINT slice_must_have_source IF NOT EXISTS
FOR (s:Slice) REQUIRE s.source_chunk_id IS NOT NULL;

// ============ 3. 中文全文索引（显式 cjk analyzer） ============
CREATE FULLTEXT INDEX entity_fulltext IF NOT EXISTS
FOR (n:KgmsEntity) ON EACH [n.name, n.aliases]
OPTIONS { indexConfig: { `fulltext.analyzer`: 'cjk' } };

// ============ 4. 可选向量索引（二期启用） ============
// CREATE VECTOR INDEX entity_vector IF NOT EXISTS
// FOR (n:KgmsEntity) ON (n.embedding)
// OPTIONS { indexConfig: { `vector.dimensions`: 1024, `vector.similarity_function`: 'cosine' } };

// ============ 5. 基线 Schema（示例：故障知识域） ============
// 实体类型：失效模式（故障现象）/ 故障原因 / 故障原理逻辑 / 故障处置思路与措施 / 故障分类 / 相关案例 / 故障代码 / 检查方式 / 检查项点 / 检修修程 / 设备工装操作 / 管理规范 / 通知 / 相关附件 / 责任部门 / 业务板块 / 信息化系统操作 / 图片
// 关系类型（统一 :REL + rel_type 属性）：故障原因 / 故障报出逻辑 / 故障排查思路 / 定位原因 / 处置思路 / 伴随故障现象 / 所属分类 / 父制度（上位制度） / 父业务板块 / 检查方式 / 相关案例 / 关联故障 / 关联 / 检查项点 / 部门 / 业务板块 / 相关附件 / 结构原理图片 / 逻辑原理图片 / 检查图片

// 溯源链：(:Entity)-[:BELONGS_TO]->(:Slice)-[:PART_OF]->(:Document)