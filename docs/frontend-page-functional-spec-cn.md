# 前端页面功能设计（基于当前后端能力）

> 版本：v1（2026-03-31）  
> 目标：将现有后端 API 能力映射为可交付的前端页面与交互功能，支持医院试点联调。

---

## 1. 信息架构（页面级）

1. 登录与权限入口
2. 医护工作台（首页）
3. 智能问答页
4. 文档中心（上传/列表/详情）
5. 审核工作台（单审/批量）
6. 反馈中心（日志/状态流转）
7. 审计与追踪中心
8. 指标看板
9. 系统运维中心（完整性、依赖、打包、周报、进度）

---

## 2. 角色与页面权限（RBAC）

- **admin**：可访问全部页面，包含 reset/system 配置、打包、完整性检查。
- **reviewer**：可访问审核、审计、统计与周报页面，不可执行 admin 专属系统操作。
- **uploader**：可访问上传和文档相关页面，不可访问审计/系统管理页面。

前端需在路由层与按钮层同时做权限控制（隐藏 + 禁用 + 错误提示）。

---

## 3. 页面功能明细

## 3.1 登录与权限入口
- 输入：`x-api-key`（必填），`x-role`（admin/reviewer/uploader）。
- 行为：
  - 本地保存会话（仅会话级，建议不落永久存储）。
  - 启动后先调用 `/healthz` 展示服务可用性。

## 3.2 医护工作台（首页）
- 组件：
  - 服务状态卡（health/healthz）
  - 今日问答量/反馈量（来自 metrics）
  - 快捷入口（问答、上传、审核、审计、系统）
- 目标：让用户 1 屏内进入高频动作。

## 3.3 智能问答页
- 输入区：
  - query 文本
  - user_role（doctor/nurse/pharmacist/admin）
  - 可选 source 过滤
- 输出区：
  - answer
  - risk_level（高亮）
  - citations（source/version/effective_date）
  - trace_id（可复制）
- 操作：
  - 一键提交反馈（inaccurate/outdated/no_citation）
  - 跳转“追踪详情”页查看 trace 对应审计记录

## 3.4 文档中心
- 上传页：
  - 文件（pdf/doc/docx/txt）
  - source/version/effective_date
  - 返回 doc_id、chunk_count
- 列表页：
  - 状态筛选（pending/approved/archived 等）
  - source 筛选 + 分页
- 详情页：
  - 展示单文档元数据与状态
  - 管理动作（archive/delete，按权限）

## 3.5 审核工作台
- 单条审核：
  - approve/reject/request_evidence/rollback
- 批量审核：
  - 批量 doc_ids + action + reviewer
- 审核统计：
  - action/status 分布
  - 指定 target_id 历史审核流水

## 3.6 反馈中心
- 反馈日志页：
  - 按 trace_id / feedback_type 查询
  - 分页展示（非 admin 默认 comment 脱敏）
- 状态流转：
  - open/in_progress/resolved/rejected
  - 变更后即时刷新统计

## 3.7 审计与追踪中心
- 审计列表：
  - action/time 分页过滤
  - 快速跳转到 trace 详情
- 查询追踪：
  - risk_level/source 过滤
  - trace 维度详情展示

## 3.8 指标看板
- 概览指标：
  - hit_rate / citation_rate / negative_feedback_rate / p95_latency_ms / WAU
- 趋势与分布：
  - metrics trend（action 分布）
  - query risk/source 分布
  - reviews/docs/feedback 统计

## 3.9 系统运维中心（admin）
- 配置与依赖：
  - system/config、system/dependencies
- 完整性检查：
  - system/integrity（status、checked_at、issues）
- 打包：
  - system/package（format/exclude）
  - system/package/preview（files/total_bytes/sample）
- 周报：
  - reports/weekly（json/markdown，days/now）
- 进度：
  - system/backlog（DONE/PARTIAL/TODO、completion_rate）

---

## 4. 前端交互与状态规范

- 统一状态：loading / success / empty / error。
- 所有分页接口使用统一分页组件（limit/offset）。
- 所有“高风险提示”统一红色告警条。
- 所有“不可执行动作”显示权限原因（403 语义化提示）。

---

## 5. 建议的前端迭代顺序（2~3 周）

1. **P0（第1周）**：登录、问答页、反馈弹窗、文档上传与列表。
2. **P1（第2周）**：审核工作台、审计中心、指标概览。
3. **P2（第3周）**：系统运维中心（完整性/打包/周报/进度）。

---

## 6. 验收建议

- 功能验收：按本文件页面 checklist 打勾。
- 权限验收：admin/reviewer/uploader 三角色全链路冒烟。
- 数据验收：页面关键指标与 API 返回值一致（抽样核对）。

