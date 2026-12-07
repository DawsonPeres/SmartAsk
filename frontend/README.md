# SmartAsk 前端

SmartAsk 智能问答与知识图谱平台的前端应用（Vue 3 + TypeScript + Vite + Element Plus）。

## 功能模块

| 页面 | 路由 | 说明 |
|---|---|---|
| 工作台 | /dashboard | 统计卡片、最近会话、快捷入口 |
| 文件库 | /files | 目录树 + 文件列表 + 上传/删除/下载 |
| 切分审核 | /cut | 文档切分概览、片段编辑、通过/驳回 |
| 抽取审核 | /extraction | 摘要/实体/关系/冲突、审核、重新抽取、关联实体 |
| 知识图谱 | /graph | G6 力导向图可视化、实体检索、详情展开、**实例关系预览**（按关系类型/实体类型/关键词筛选实例三元组） |
| Schema 管理 | /schema | 实体/关系类型 CRUD、映射规则、迁移、**关系预览**（类型级拓扑图） |
| 规则配置 | /rules | 抽取规则模板与规则项 CRUD、xlsx 导入 |
| 数据导出 | /export | 实体/关系/切片 CSV/JSON 导出 |
| 智能问答 | /chat | WebSocket 流式问答、阶段展示、意图/实体确认、停止 |

## 快速开始

```bash
cd frontend
pnpm install
pnpm dev       # 开发服务器 http://127.0.0.1:5173
pnpm build     # 类型检查 + 生产构建 → dist/
pnpm type-check # 仅类型检查
```

## 后端对接

开发时 Vite 将以下路径代理到后端（见 vite.config.ts，目标 http://127.0.0.1:10086，与后端 .env 的 APP_PORT 一致）：

- `/api`、`/knowledge`、`/microapp`、`/documents`（HTTP）
- `/microapp`（含 WebSocket，ws: true）

后端地址可通过 `.env.development` 的 `VITE_API_BASE` 调整；生产环境由 nginx 反代上述路径即可。

## UI 预览

开发联调阶段基于临时 mock 后端生成的界面截图（位于 `docs/`）：

- `docs/screenshot-dashboard.png`：工作台（统计卡片、快捷入口、最近会话）
- `docs/screenshot-graph.png`：知识图谱页（知识库选择、搜索模式、空状态）

## 无登录说明


本前端不包含登录认证、审计日志与权限管控：

- 不调用 `/api/v1/auth` 系列接口；
- 会话接口不传 user_id（后端默认 0）；
- 无 token 持久化、无路由守卫；
- 菜单与按钮不做角色权限控制。

## WebSocket 问答协议

连接地址：`/microapp/api/qa_agent/v1/chat/ws/{conversation_id}`（经代理转发）。

客户端消息：`chat_send` / `chat_stop` / `intent_confirm` / `entity_confirm`
服务端消息：`connect_success` / `*_status`（意图识别/实体对齐/知识获取/文档提取/汇总输出）/ `thinking_finished` / `answer_stream` / `wait_answer` / `skip_output` / `error` / `finished`

详见 `src/types/chat.ts` 与 `src/ws/chatSocket.ts`。

## 目录结构

```text
frontend/
├── src/
│   ├── api/           # axios 封装 + 各域接口
│   ├── components/    # layout / common / chat / graph 组件
│   ├── composables/   # useChat / usePagination / useFileUpload
│   ├── router/        # 路由表（无守卫）
│   ├── stores/        # Pinia 业务状态
│   ├── types/         # 与后端 Pydantic 模型对齐的 TS 类型
│   ├── utils/         # 格式化 / Markdown 渲染
│   ├── views/         # 页面
│   └── ws/            # WebSocket 封装
├── vite.config.ts     # Vite + 代理配置
└── package.json
```