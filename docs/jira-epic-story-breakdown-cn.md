# Jira 任务拆解（Epic / Story）

## Epic 1：知识接入与治理
### Story 1.1 文档上传与解析
- As 管理员, I want 上传PDF/Word并自动解析, so that 知识可结构化入库。
- 验收：可解析目录/段落，失败有重试日志。

### Story 1.2 审核发布流
- As 医学审核员, I want 审核问答与文档版本, so that 上线内容可控。
- 验收：支持通过/驳回/补证据，保留审计轨迹。

## Epic 2：检索与问答体验
### Story 2.1 混合检索服务
- As 医护用户, I want 向量+关键词联合召回, so that 提升命中率。
- 验收：Recall@10 达到目标阈值。

### Story 2.2 引用可追溯问答
- As 医护用户, I want 每个结论有引用, so that 可快速核对依据。
- 验收：答案页面显示引用片段、来源、版本和日期。

### Story 2.3 高风险提示
- As 医护用户, I want 高风险问题出现安全提示, so that 降低误用风险。
- 验收：剂量/禁忌/急救关键词触发强提醒。

## Epic 3：反馈与运营
### Story 3.1 反馈工单流转
- As 用户, I want 标记答案问题, so that 团队可持续优化。
- 验收：反馈可追踪状态（新建/处理中/已解决）。

### Story 3.2 指标看板
- As 运营负责人, I want 查看使用与质量指标, so that 指导优化优先级。
- 验收：展示DAU、命中率、负反馈率、科室活跃度。

## Epic 4：稳定性与安全
### Story 4.1 审计日志
- As 安全管理员, I want 问答全链路可追溯, so that 满足合规审计。
- 验收：可按用户、时间、问题ID检索。

### Story 4.2 权限与脱敏
- As 平台管理员, I want 角色权限和脱敏策略, so that 控制数据暴露。
- 验收：按角色访问控制生效，敏感字段默认脱敏。

---

## 建议标签与看板泳道
- 标签：`mvp-must` `medical-risk` `review-needed` `pilot-dept-internal`
- 泳道：`To Do` → `In Progress` → `Medical Review` → `UAT` → `Done`
