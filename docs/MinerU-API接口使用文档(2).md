# MinerU API 接口使用文档

> 适用镜像：`mineru-api:3.4.0-v2`（自包含，MinerU 3.4.0 / API 版本 3.4.5）

## 一、API 接口清单

### 1. 健康检查

**`GET /health`**

查询服务健康状态与运行参数。

```bash
curl http://10.73.61.45:24360/health
```

响应示例：

```json
{
  "status": "healthy",
  "version": "3.4.5",
  "max_concurrent_requests": 4,
  "processing_window_size": 32,
  "queued_tasks": 0,
  "processing_tasks": 0,
  "completed_tasks": 0,
  "failed_tasks": 0
}
```

---

### 2. 同步解析文档（推荐简单场景）

**`POST /file_parse`**

上传文件并**等待解析完成后一次性返回结果**（适合小文件 / 需要立即拿结果）。

```bash
curl -X POST http://10.73.61.45:24360/file_parse \
  -F "files=@/path/to/your.pdf" \
  -F "return_md=true"
```

响应（同步返回最终结果）：

```json
{
  "task_id": "485d46e6-6cac-49f5-a2a0-00ffc9151f72",
  "status": "completed",
  "backend": "hybrid-engine",
  "file_names": ["your"],
  "results": {
    "your": {
      "md_content": "## 解析出的 Markdown 内容..."
    }
  }
}
```

---

### 3. 异步提交解析任务（推荐大批量/长文档）

**`POST /tasks`**

上传文件后**立即返回 `task_id`**，用任务 ID 轮询状态和结果。

```bash
curl -X POST http://10.73.61.45:24360/tasks \
  -F "files=@/path/to/your.pdf" \
  -F "return_md=true"
```

响应（202，立即返回）：

```json
{
  "task_id": "a1b2c3d4-...",
  "status": "pending",
  "status_url": "http://10.73.61.45:24360/tasks/a1b2c3d4-...",
  "result_url": "http://10.73.61.45:24360/tasks/a1b2c3d4-.../result"
}
```

---

### 4. 查询任务状态

**`GET /tasks/{task_id}`**

```bash
curl http://10.73.61.45:24360/tasks/<task_id>
```

响应（`status` 取值：`pending` / `processing` / `completed` / `failed`）：

```json
{
  "task_id": "a1b2c3d4-...",
  "status": "completed",
  "backend": "hybrid-engine",
  "file_names": ["your"],
  "error": null
}
```

---

### 5. 获取任务结果

**`GET /tasks/{task_id}/result`**

```bash
curl http://10.73.61.45:24360/tasks/<task_id>/result
```

- 任务未完成时返回 `202`（`message: "Task result is not ready yet"`）
- 任务失败返回 `409`
- 完成返回 `200` + 解析结果（与 `/file_parse` 同步返回的 `results` 结构一致）

---

### 6. 列出 VLM 模型（OpenAI 兼容）

**`GET /v1/models`**

```bash
curl http://10.73.61.45:24360/v1/models
```

响应列出内置视觉语言模型 `MinerU2.5-Pro-2605-1.2B`。

---

### 7. 视觉问答（OpenAI 兼容 VLM）

**`POST /v1/chat/completions`**

走 OpenAI Chat Completions 协议，输入为图片 + 文本（多模态）：

```bash
curl http://10.73.61.45:24360/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "MinerU2.5-Pro-2605-1.2B",
    "messages": [
      {
        "role": "user",
        "content": [
          {"type": "image_url", "image_url": {"url": "data:image/png;base64,<BASE64>"}},
          {"type": "text", "text": "描述这张图片的内容"}
        ]
      }
    ]
  }'
```

---

## 二、解析接口通用表单参数

`POST /file_parse` 与 `POST /tasks` 共用以下 multipart 表单字段：

| 参数 | 类型 | 默认值 | 说明 |
|---|---|---|---|
| `files` | file[] | **必填** | 上传文件，支持 **PDF / PNG / JPG / JPEG / WEBP / GIF / BMP / TIFF / DOCX / PPTX / XLSX** |
| `backend` | str | `hybrid-engine` | 解析后端，见下方选项 |
| `effort` | str | `medium` | 仅 hybrid 后端生效：`medium`（快）/ `high`（高精度，含图表分析） |
| `parse_method` | str | `auto` | 仅 pipeline/hybrid 生效：`auto` / `txt`（文本提取）/ `ocr`（扫描件） |
| `lang_list` | str[] | `["ch"]` | OCR 语言列表，如 `["ch","en"]` |
| `formula_enable` | bool | `true` | 启用公式识别 |
| `table_enable` | bool | `true` | 启用表格识别 |
| `image_analysis` | bool | `true` | 启用图像/图表分析（VLM/hybrid） |
| `server_url` | str | 无 | 仅 `*-http-client` 后端：OpenAI 兼容服务地址 |
| `return_md` | bool | `true` | 响应中返回 Markdown |
| `return_middle_json` | bool | `false` | 返回中间 JSON |
| `return_model_output` | bool | `false` | 返回模型输出 JSON |
| `return_content_list` | bool | `false` | 返回内容列表 JSON |
| `return_images` | bool | `false` | 返回提取的图片 |
| `response_format_zip` | bool | `false` | 以 ZIP 文件返回结果 |
| `return_original_file` | bool | `false` | ZIP 中包含原始文件（需 `response_format_zip=true`） |
| `client_side_output_generation` | bool | `false` | 延迟到客户端生成最终结果 |
| `start_page_id` | int | `0` | 起始页（从 0 开始） |
| `end_page_id` | int | `99999` | 结束页（从 0 开始） |

### backend 取值说明

| 值 | 说明 |
|---|---|
| `pipeline` | 通用，多语言，无幻觉（ONNX 模型） |
| `vlm-engine` | 高精度，本地算力，仅中英文 |
| `hybrid-engine` | **默认**，本地算力混合解析，多语言 |
| `vlm-http-client` | 远程算力（OpenAI 兼容服务），仅中英文 |
| `hybrid-http-client` | 远程算力 + 少量本地算力，多语言 |

---

## 三、支持的文档格式

| 类别 | 格式 |
|---|---|
| PDF | `.pdf` |
| 图片 | `.png` `.jpg` `.jpeg` `.webp` `.gif` `.bmp` `.tiff` |
| Office | `.docx` `.pptx` `.xlsx` |

> 不支持旧二进制格式 `.doc` / `.ppt` / `.xls`，也不支持 `.txt` / `.md` / `.html` / `.csv` / `.odt` / `.epub`。

---

## 四、完整调用示例

### 示例 A：同步解析 PDF 并拿 Markdown

```bash
curl -X POST http://10.73.61.45:24360/file_parse \
  -F "files=@/root/frontendPkg/platform/build/doc.pdf" \
  -F "return_md=true" \
  -F "backend=hybrid-engine" \
  -F "effort=high"
```

### 示例 B：异步解析（提交 → 轮询 → 取结果）

```bash
# 1. 提交
TASK_ID=$(curl -s -X POST http://10.73.61.45:24360/tasks \
  -F "files=@your.pdf" | python3 -c "import sys,json; print(json.load(sys.stdin)['task_id'])")

# 2. 轮询状态
curl -s http://10.73.61.45:24360/tasks/$TASK_ID

# 3. 状态为 completed 后取结果
curl -s http://10.73.61.45:24360/tasks/$TASK_ID/result
```

### 示例 C：只解析 PDF 第 3~5 页，禁用表格

```bash
curl -X POST http://10.73.61.45:24360/file_parse \
  -F "files=@your.pdf" \
  -F "return_md=true" \
  -F "start_page_id=3" \
  -F "end_page_id=5" \
  -F "table_enable=false"
```

### 示例 D：结果打包成 ZIP 下载

```bash
curl -X POST http://10.73.61.45:24360/file_parse \
  -F "files=@your.pdf" \
  -F "response_format_zip=true" \
  -o result.zip
```

---


---

## 五、排障

```bash
# 容器内看日志
tail -f /var/log/mineru/api.log             # 解析 API 日志
tail -f /var/log/mineru/openai-server.log   # VLM/vLLM 日志
tail -f /var/log/nginx/error.log            # nginx 日志

# 验证
curl http://10.73.61.45:24360/health           # 应返回 healthy
```
