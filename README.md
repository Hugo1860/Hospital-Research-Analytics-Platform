# Healthcare AI Knowledge Engine

面向医院与医疗机构的「AI 医护知识库引擎」产品方案仓库。

## 仓库内容
- `docs/product-design-cn.md`：完整产品设计方案（中文），包含目标用户、核心能力、MVP、技术架构、合规与实施路线。

## 仓库内容扩展

- `docs/implementation-backlog.csv`：可导入任务系统的实施 Backlog（Epic/Story 级）。
- `docs/metric-dashboard-spec-cn.md`：指标看板字段、口径与预警阈值说明。
- `docs/api-contract-openapi.yaml`：MVP 接口 OpenAPI 合同草案。
- `docs/mvp-execution-example-tier3-cn.md`：三甲综合医院 12 周试点执行样例。
- `docs/uat-test-cases-cn.md`：UAT 测试用例与上线阻断标准。
- `docs/mvp-execution-prd-template-cn.md`：MVP执行版PRD模板（可直接评审）。
- `docs/hospital-pitch-deck-outline-cn.md`：院内汇报PPT 15页大纲。
- `docs/jira-epic-story-breakdown-cn.md`：研发任务拆解（Epic/Story）。
- `docs/frontend-page-functional-spec-cn.md`：基于后端能力的前端页面功能设计与迭代顺序。

## 快速定位
如果你是：
- **产品经理**：重点看「产品定位」「功能地图」「MVP」。
- **技术负责人**：重点看「系统架构」「数据与检索流程」「评估与可观测性」。
- **运营/医学团队**：重点看「内容治理」「质控流程」「上线策略」。


## 版本
- 当前文档为 v2 增强版（含交互草图、数据模型、API草案、90天排期与资源估算）。

## 项目进度快照（2026-03-30）
- 基于 `docs/implementation-backlog.csv` 当前状态统计：`DONE=12`、`PARTIAL=0`、`TODO=0`。
- MVP 原型后端（查询/审核/审计/快照/基础治理）已闭环，可用于试点联调与演示。
- 进度口径说明：`DONE` 表示验收标准已在当前仓库实现；`PARTIAL` 表示能力已具备但未完全达到验收标准；`TODO` 表示尚未落地。


## 快速启动（API 原型）
```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```

若安装依赖时出现网络受限（如代理 403），可优先使用镜像或离线 wheel 包：
```bash
# 方案 A：使用企业/区域 PyPI 镜像
pip install -i https://pypi.org/simple -r requirements.txt

# 方案 B：提前下载 wheel 后离线安装
pip download -r requirements.txt -d ./vendor-wheels
pip install --no-index --find-links ./vendor-wheels -r requirements.txt
```
> 建议：在 CI/生产环境固定可访问的 `PIP_INDEX_URL`，避免因临时网络策略导致安装失败。

前端联调页面（原生静态页面）：
```bash
python scripts/serve_frontend.py
# 打开 http://127.0.0.1:5173
```
> 说明：前端「系统完整性」按钮会以 `admin` 角色请求 `/api/v1/system/integrity`，其余按钮默认使用当前配置角色。
> 前端已加入按钮级权限约束：按当前 `role` 自动禁用无权限操作（带 tooltip 提示）。
> 关键交互已统一 loading/processing 反馈（按钮“处理中...”+结果框“加载中...”），便于联调观察请求状态。
> 前端 API 调用默认 10 秒超时保护，超时会返回明确提示（可在调用时传 `timeoutMs` 覆盖）。
> 页面初始化会自动触发一次 `/healthz` 健康检查，减少首次联调操作步骤。
> 新增「医护工作台」区域：支持读取 `/api/v1/metrics/overview` 并提供到问答/文档/审计/运维模块的快捷入口。
> 工作台新增“清空输出”按钮，可一键清理各模块响应面板，便于多轮联调。
> 工作台快捷入口已对齐到对应模块锚点（文档治理/审计查询/系统运维），避免跳转到错误分区。
> 新增「文档治理」区域：支持按状态/source 查询文档，以及提交单条审核动作（前端默认以 reviewer 角色发起审核请求）。
> 文档列表查询已支持 `limit/offset` 输入与前端“上一页/下一页”分页快捷按钮。
> 文档治理新增“重置筛选”按钮，可快速恢复默认分页与筛选参数。
> 文档治理已补充文档详情/归档/删除动作：对应 `/api/v1/docs/{doc_id}`、`/api/v1/docs/{doc_id}/archive`、`DELETE /api/v1/docs/{doc_id}`（删除需 admin 且文档已归档）。
> 前端对文档删除动作增加二次确认，降低误删风险。
> 文档治理已补充批量审核与审核统计：支持 `/api/v1/review/bulk`、`/api/v1/reviews/stats`、`/api/v1/reviews/{target_id}`。
> 新增「问答反馈闭环」区域：支持提交 `/api/v1/feedback`，并按 trace/type 查询 `/api/v1/feedback/logs`（前端默认以 reviewer 角色读取日志）。
> 智能问答支持可选 `source` 过滤输入，并在结果区追加 risk/citations/trace_id 摘要。
> 智能问答支持“复制 trace_id”与“查看轨迹详情”快捷动作，便于从问答结果快速转入追踪排障。
> 新增「问答轨迹审计」区域：支持查询 `/api/v1/query/traces` 列表与 `/api/v1/query/traces/{trace_id}` 详情（前端默认以 reviewer 角色读取审计信息）。
> 新增「系统诊断与进度」区域：支持读取 `/api/v1/system/config`、`/api/v1/system/dependencies`（admin）以及 `/api/v1/system/backlog`（audit）。
> 系统诊断区新增 `/api/v1/admin/reset` 快捷操作（admin，前端二次确认）。
> 新增「系统打包与预览」区域：支持调用 `/api/v1/system/package/preview` 与 `/api/v1/system/package`（admin），可配置 format/exclude/sample_limit。
> 新增「周报与运营指标」区域：支持调用 `/api/v1/reports/weekly`，可配置 `days/format/now`（前端默认以 reviewer 角色读取）。
> 新增「数据快照管理」区域：支持调用 `/api/v1/export/snapshot` 导出快照并粘贴到 `/api/v1/import/snapshot` 回放（admin）。
> 新增「问答统计分析」区域：支持调用 `/api/v1/query/stats`、`/api/v1/query/sources`、`/api/v1/query/risk-levels`（前端默认以 reviewer 角色读取）。
> 新增「指标看板」区域：支持聚合读取 `/api/v1/metrics/overview`、`/api/v1/stats/docs`、`/api/v1/reviews/stats`、`/api/v1/feedback/stats`。
> 新增「反馈处置管理」区域：支持调用 `/api/v1/feedback/status` 更新状态与 `/api/v1/feedback/stats` 查看统计（前端默认以 reviewer 角色操作）。
> 新增「审计日志查询」区域：支持调用 `/api/v1/audit` 并按 `action/limit/offset` 过滤分页（前端默认以 reviewer 角色读取）。
> 审计日志查询已补充“审计上一页/下一页”分页快捷按钮，和 `limit/offset` 输入联动。
> 审计日志查询新增“重置审计筛选”按钮，可快速恢复默认分页与过滤条件。

运行测试：
```bash
pytest -q
```
> 说明：若环境未安装 FastAPI，`tests/test_api.py` 会自动标记为 skipped，仅运行无依赖测试。

CI（GitHub Actions）会在 push / pull request 时自动执行：
- `pytest -q`
- `python -m unittest discover -v`

无依赖单元测试（不依赖 FastAPI 安装）：
```bash
python -m unittest discover -v
```
> 说明：`discover` 会通过 `tests/__init__.py` 的 `load_tests` 仅收集 `tests/test_*_unittest.py`，不会加载 `tests/test_api.py`。

自动生成试点周报（基于 `data/store.json`）：
```bash
python scripts/generate_weekly_report.py --days 7 --output reports/weekly-report.md
```
如需 JSON 指标输出：
```bash
python scripts/generate_weekly_report.py --days 7 --format json --output reports/weekly-report.json
```
如需固定时间窗口锚点（便于复盘/回放）：
```bash
python scripts/generate_weekly_report.py --days 7 --format json --now 2026-03-31T00:00:00+00:00
```
> 说明：若 `--now` 未带时区（naive datetime），脚本默认按 UTC 处理。

项目打包下载（排除 `.git/.venv/__pycache__/.pytest_cache`）：
```bash
python scripts/package_project.py --root . --format tar.gz --output ../Healthcare-AI-Knowledge-Engine-package.tar.gz
python scripts/package_project.py --root . --format zip --output ../Healthcare-AI-Knowledge-Engine-package.zip
python scripts/package_project.py --root . --format tar.gz --output ../Healthcare-AI-Knowledge-Engine-package.tar.gz --checksum-file ../Healthcare-AI-Knowledge-Engine-package.sha256
python scripts/package_project.py --root . --format zip --output ../Healthcare-AI-Knowledge-Engine-lite.zip --exclude README.md --exclude \"docs/*.md\"
python scripts/package_project.py --root . --preview --exclude \"*.md\" --sample-limit 10
python scripts/check_system_integrity.py
python scripts/check_system_integrity.py --output reports/integrity.json
python scripts/check_system_integrity.py --output reports/integrity.json --quiet
python scripts/check_system_integrity.py --indent 0
python scripts/check_system_integrity.py --status-only
python scripts/check_system_integrity.py --severity-only
python scripts/check_system_integrity.py --checks-only
python scripts/check_system_integrity.py --severity-only --quiet
python scripts/check_system_integrity.py --checks-only --output reports/integrity.json --quiet
python scripts/check_system_integrity.py --skip-dependency-check --checks-only
python scripts/check_system_integrity.py --strict
python scripts/check_system_integrity.py --strict --strict-exit-code 5
```

> 提示：`--status-only` / `--severity-only` / `--checks-only` 为互斥参数，不能同时使用。


开发调试接口：`POST /api/v1/admin/reset`（清空内存/持久化仓库数据）。


安全说明：`/api/v1/*` 接口默认需要请求头 `x-api-key`（含 query/feedback/上传/审核/reset 等），密钥来自环境变量 `HEALTHCARE_AI_API_KEY`（默认 `demo-key`，生产环境务必修改）。
可通过环境变量 `ALLOW_DEMO_API_KEY=false` 禁用默认 `demo-key`（若未显式配置 `HEALTHCARE_AI_API_KEY` 且禁用 demo key，接口将返回 503 提示服务配置错误）。

反馈日志接口：`GET /api/v1/feedback/logs?trace_id=trace-x&feedback_type=outdated&limit=100&offset=0`（需 audit 权限，支持按 trace_id/feedback_type 过滤与分页；`feedback_type` 仅支持 `inaccurate/outdated/no_citation`；非 admin 默认对 `comment` 做脱敏显示）。

反馈类型统计：`GET /api/v1/feedback/stats?trace_id=trace-x`（需 audit 权限，支持按 trace 过滤并返回反馈类型聚合计数）。
反馈状态流转：`POST /api/v1/feedback/status`（需 review 权限，支持将同一 `trace_id` 的反馈状态更新为 `open/in_progress/resolved/rejected`；未找到返回 404）。

审计接口：`GET /api/v1/audit`（受 `x-api-key` 保护，默认返回最新 100 条审计日志，并包含 `limit`/`offset` 元信息）。

审计接口支持过滤/分页参数，按最新记录优先返回，例如：`GET /api/v1/audit?action=query&limit=50&offset=100`。

文档查询接口：`GET /api/v1/docs/{doc_id}`（受 `x-api-key` 保护，用于查看单条文档状态）。

知识库快照接口：`GET /api/v1/knowledge`（受 `x-api-key` 保护，返回当前知识条目列表）。

角色权限：通过请求头 `x-role`（`admin`/`reviewer`/`uploader`）做最小 RBAC 控制；例如 `admin` 可执行 reset，`reviewer` 可审核与审计。
文档上传格式：`POST /api/v1/docs/upload` 仅支持 `.pdf/.doc/.docx/.txt` 文件（扩展名大小写不敏感），其他扩展名返回 400；`source` 最长 100 字符、`version` 最长 50 字符（超限返回 422）。
上传切片信息：上传成功响应包含 `chunk_count`，用于展示当前文档的结构化切片数量。

文档列表接口：`GET /api/v1/docs?status=approved&source=护理部SOP&limit=50&offset=0`（受 `x-api-key` + `x-role` 保护，返回 `count/limit/offset/items`）。
审核记录接口：`GET /api/v1/reviews?limit=100&offset=0`（受 `x-api-key` + `x-role` 保护，需 audit 权限，返回 `count/limit/offset/items`）。

按目标查询审核记录：`GET /api/v1/reviews/{target_id}?limit=100&offset=0`（需 audit 权限，返回指定文档/目标的审核记录）。

审核统计接口：`GET /api/v1/reviews/stats`（需 audit 权限，返回按 action/status 聚合计数）。

限流说明：`/api/v1/query` 与 `/api/v1/feedback` 支持按 `x-client-id` 做基础限流（默认公共桶）；`x-client-id` 超过 64 字符将返回 400。

系统配置接口：`GET /api/v1/system/config`（仅 admin，可查看当前限流、角色权限、`store_buckets` 桶内计数及依赖可用性）。
系统能力接口：`GET /api/v1/system/capabilities`（需 `x-api-key`，按当前 `x-role` 返回可用权限与前端推荐页面分区）。
系统完整性检查接口：`GET /api/v1/system/integrity`（仅 admin，返回 `status`、`severity`、`checked_at`、`issues`、`remediations`、`checks`（store/backlog/schema/dependencies 布尔项）以及依赖与关键路径状态）。

依赖诊断接口：`GET /api/v1/system/dependencies`（仅 admin，返回核心依赖安装状态与版本号）。
系统打包接口：`GET /api/v1/system/package?format=zip&exclude=*.txt`（仅 admin，支持 `tar.gz/zip`；可重复 `exclude` 追加 glob 过滤，并返回归档路径、`sha256` 与大小）。
系统打包预览接口：`GET /api/v1/system/package/preview?exclude=*.log&sample_limit=20`（仅 admin，返回预计文件数、总大小与样本清单，不落盘打包文件）。
项目进度接口：`GET /api/v1/system/backlog`（需 audit 权限，返回 backlog 的 `DONE/PARTIAL/TODO` 统计，以及 `completion_rate`、`weighted_progress` 和 `generated_at`）。
周报接口：`GET /api/v1/reports/weekly?days=7&format=json&now=2026-03-31T00:00:00+00:00`（需 audit 权限；`format` 支持 `json/markdown`，`days` 自动限制在 1~90 天且会同时返回 `requested_days` 与实际 `days`，`now` 支持 ISO 锚点用于复盘窗口并会在响应中回显归一化值；调用会写入 `report_weekly` 审计动作）。

问答风险统计：`GET /api/v1/query/stats?source=呼吸内科SOP`（需 audit 权限，支持按 `source` 过滤并返回 `risk_level` 聚合统计）。

问答来源分布：`GET /api/v1/query/sources`（需 audit 权限，返回 query 按来源聚合计数，未指定来源记为 `__default__`）。

问答风险级别目录：`GET /api/v1/query/risk-levels`（需 audit 权限，返回当前审计中出现过的风险级别集合）。

问答轨迹列表：`GET /api/v1/query/traces?limit=100&offset=0&source=呼吸内科SOP&risk_level=high`（需 audit 权限，`risk_level` 仅支持 low/medium/high，返回 trace/risk/source/timestamp 列表）。

问答轨迹详情：`GET /api/v1/query/traces/{trace_id}`（需 audit 权限，返回单条 trace 详情，不存在返回 404）。

问答轨迹统计：`GET /api/v1/query/stats/traces?source=呼吸内科SOP&risk_level=high`（需 audit 权限，返回过滤条件下 trace 总量与最近时间）。

问答支持 source 过滤：`POST /api/v1/query` 里可传 `source` 字段（非空字符串），限制引用来源范围。
引用排序策略：命中多条已审核知识时，优先返回生效日期更新（`effective_date` 更晚）的引用。
关键词召回策略：在未指定 `source` 时，按查询词在 `source+text` 中的命中频次进行打分排序后返回引用。
向量召回策略：同时基于字符 n-gram 相似度计算向量分值，与关键词分值融合用于排序。

问答参数校验：`POST /api/v1/query` 的 `query` 不能为空字符串（空值将返回 422）。
引用对齐保护：当未检索到已审核（approved）引用时，问答将返回“无法提供确定性建议”的安全提示文本。

健康检查扩展：`GET /healthz` 返回存储路径、关键计数（knowledge/audit）、`fastapi/uvicorn` 依赖可用性标记、安全开关（`allow_demo_api_key`）以及运行时 `python_version`。

文档归档接口：`POST /api/v1/docs/{doc_id}/archive`（需 review 权限，归档后不会参与检索引用）。

审计清理接口：`POST /api/v1/audit/purge?keep=1000`（仅 admin，用于审计日志保留策略）。

文档删除接口：`DELETE /api/v1/docs/{doc_id}`（仅 admin，且仅允许删除已归档文档）。

快照导出接口：`GET /api/v1/export/snapshot`（仅 admin，返回当前数据快照统计与最近记录）。

快照导入接口：`POST /api/v1/import/snapshot`（仅 admin，用于恢复/迁移当前存储快照）。

来源统计接口：`GET /api/v1/stats/sources`（需 audit 权限，返回按来源与状态聚合计数）。

文档聚合统计：`GET /api/v1/stats/docs`（需 audit 权限，返回按文档状态与来源聚合计数）。

批量审核接口：`POST /api/v1/review/bulk`（需 review 权限，支持批量 approve/reject/request_evidence/rollback，`doc_ids` 不能为空数组且每个 doc_id 不能为空字符串）。

审核参数校验：`/api/v1/review/approve` 与 `/api/v1/review/bulk` 的 `target_id/reviewer` 等关键字符串字段不能为空（空字符串将返回 422）。

审核动作参数：`/api/v1/review/approve` 请求体必须包含 `action`（`approve`/`reject`/`request_evidence`/`rollback`），缺失将返回 422。

反馈参数校验：`POST /api/v1/feedback` 的 `trace_id` 不能为空字符串（空值将返回 422）。
反馈备注长度：`POST /api/v1/feedback` 的 `comment` 最长 1000 字符，超长将返回 422。

趋势指标接口：`GET /api/v1/metrics/trend?limit=200&action=query`（需 `x-api-key` + audit 权限，支持按 action 过滤审计动作分布；未知 action 将返回 400）。
总览指标接口：`GET /api/v1/metrics/overview` 会返回 `hit_rate/citation_rate/negative_feedback_rate/p95_latency_ms` 以及 `weekly_active_clients` 等运营指标。

审计详情接口：`GET /api/v1/audit/{audit_id}`（需 `x-api-key` + audit 权限，按ID获取单条审计记录；不存在返回404）。

按 trace 查询审计：`GET /api/v1/audit/trace/{trace_id}?limit=100&offset=0`（需 audit 权限，用于关联单次问答链路）。

审计聚合统计：`GET /api/v1/audit/stats`（需 audit 权限，返回按 action/endpoint 聚合计数）。

审计动作目录：`GET /api/v1/audit/actions`（需 audit 权限，返回“系统基线动作 + 当前审计中已出现动作”的合并清单）。
