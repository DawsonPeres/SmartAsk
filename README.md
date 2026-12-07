# SmartAsk 智能问答与知识图谱平台

独立的智能问答与知识图谱平台，实现从文件管理到知识问答的完整闭环：

文件维护（MinIO+MySQL）→ 切分/抽取/整理 → 审核/关系维护 → CSV 导出 → 入 Neo4j → 问答/检索/答案生成/知识展示 → Neo4j Schema 维护。

## 技术栈

- FastAPI + Pydantic v2：HTTP API + WebSocket
- LangGraph：问答 7 节点工作流（intent_recognize → entity_extract → kg_retrieve → vector_retrieve → rerank → context_build → generate）+ 中断/恢复
- LangChain：LLM 编排（意图识别/实体抽取/答案生成/摘要）
- MySQL 8（SQLAlchemy 2）：业务数据
- Redis 7：思考过程/任务队列/Schema 缓存/会话状态
- MinIO：原文件/图片/切分块
- Milvus 2.4：文档向量检索
- Neo4j：知识图谱存储/子图查询/Schema 维护
- MinerU：文档解析与版面重建

## 目录结构

```text
SmartAsk/
├── app/
│   ├── main.py            # FastAPI 入口
│   ├── api/               # 接口层（路由薄层）
│   │   └── routes/        # 业务域路由
│   ├── core/              # 基础设施（config/exceptions/logging/constants/response）
│   ├── models/            # ORM 数据模型
│   ├── schemas/           # Pydantic 请求/响应
│   ├── services/          # 业务逻辑层
│   ├── connectors/        # 外部系统适配层
│   ├── workers/           # 后台异步任务
│   └── utils/             # 通用工具
├── scripts/               # 运维脚本
└── tests/                 # 测试
```

## 快速启动

```bash
# 使用 conda 环境 kg_rag_neo4j（Python 3.11.18，已装 langextract 1.7.2）
conda activate kg_rag_neo4j
pip install -r requirements.txt
pip install pymilvus          # 若未装
cp .env.example .env          # 按环境修改
# 初始化数据库（显式 utf8mb4 防中文乱码）：
docker exec -i mysql sh -c 'mysql -uroot -p123456 --default-character-set=utf8mb4 kg_rag' < scripts/init_db.sql
docker exec -i mysql sh -c 'mysql -uroot -p123456 --default-character-set=utf8mb4 kg_rag' < scripts/seed_data.sql
python scripts/run.py          # 启动服务
```

## 外部依赖

| 服务 | 地址 | 账号 | 说明 |
|---|---|---|---|
| MySQL | | | 库 kg_rag |
| Redis | | - | |
| MinIO（大数据平台） | | | bucket: cheliangpython |
| Neo4j | |  | |
| Milvus |  | - | |
| MinerU | | - | 解析服务（file_parse 同步/tasks 异步） |
| LLM | | sk-xxx | Qwen 兼容接口 |