# 字典与标签中心 · 权限矩阵（S2-TAX-019）

本文件由 `scripts/gen_matrix.py` 从 `app/iam/catalog.py` 生成；迁移种子、接口校验、测试断言引用同一份矩阵，改动请改代码后重新生成，不要手改本文件。

## 一、权限点定义（5 个）

| 权限点 | 名称 | 说明 | 授予角色 |
| --- | --- | --- | --- |
| `taxonomy.read` | 查看字典与标签 | 读取字典/标签词表与详情，用于线索、会员、商机等业务表单的选项 | system_admin（系统管理员）、knowledge_admin（知识管理员）、ops_supervisor（运营主管）、operator（运营）、member_manager（会员经理）、opportunity_manager（商机经理）、staff（普通员工） |
| `taxonomy.propose` | 提议字典与标签 | 提交新增/修改字典项或标签的提案，进入审核队列 | operator（运营）、member_manager（会员经理）、opportunity_manager（商机经理） |
| `taxonomy.review` | 审核提案 | 审批或驳回待审提案；通过后落库为正式词条 | knowledge_admin（知识管理员） |
| `taxonomy.write` | 治理写入 | 直接新增、修改、停用/软删除词条（不经提案） | knowledge_admin（知识管理员）、ops_supervisor（运营主管） |
| `taxonomy.import_init` | 初始导入 | 首次上线时批量导入初始词表；可覆盖同 code 词条 | system_admin（系统管理员） |

## 二、角色 × 权限点矩阵

| 角色 | 角色名 | `taxonomy.read` | `taxonomy.propose` | `taxonomy.review` | `taxonomy.write` | `taxonomy.import_init` |
| --- | --- | --- | --- | --- | --- | --- |
| `system_admin` | 系统管理员 | ✅ | — | — | — | ✅ |
| `knowledge_admin` | 知识管理员 | ✅ | — | ✅ | ✅ | — |
| `ops_supervisor` | 运营主管 | ✅ | — | — | ✅ | — |
| `operator` | 运营 | ✅ | ✅ | — | — | — |
| `member_manager` | 会员经理 | ✅ | ✅ | — | — | — |
| `opportunity_manager` | 商机经理 | ✅ | ✅ | — | — | — |
| `staff` | 普通员工 | ✅ | — | — | — | — |

## 三、关键接口与所需权限点

| 接口 | 方法与路径 | 权限点 | 无权限时 |
| --- | --- | --- | --- |
| 词条列表（`read_list`） | `GET /api/v1/taxonomy/terms` | `taxonomy.read` | 403 `forbidden` |
| 词条详情（`read_detail`） | `GET /api/v1/taxonomy/terms/{term_id}` | `taxonomy.read` | 403 `forbidden` |
| 提交提案（`propose`） | `POST /api/v1/taxonomy/proposals` | `taxonomy.propose` | 403 `forbidden` |
| 审核提案（`review`） | `POST /api/v1/taxonomy/proposals/{proposal_id}/review` | `taxonomy.review` | 403 `forbidden` |
| 新增词条（`write_create`） | `POST /api/v1/taxonomy/terms` | `taxonomy.write` | 403 `forbidden` |
| 修改词条（`write_update`） | `PATCH /api/v1/taxonomy/terms/{term_id}` | `taxonomy.write` | 403 `forbidden` |
| 软删除词条（`write_delete`） | `DELETE /api/v1/taxonomy/terms/{term_id}` | `taxonomy.write` | 403 `forbidden` |
| 初始导入（`import_init`） | `POST /api/v1/taxonomy/import/init` | `taxonomy.import_init` | 403 `forbidden` |

## 四、执行口径

1. 鉴权顺序：Bearer 令牌 → 身份（user_id/role/org_id）→ 角色权限点 → 资源；缺令牌或令牌失效 401，角色缺权限点 403，跨组织或已软删除 404（403 先于 404，不泄漏资源是否存在）。
2. 默认拒绝：令牌里的角色若不在 `iam_role` 中，其权限集为空，任何接口都返回 403 并留痕，不会因为「未登记」而被放行。
3. 数据范围：本单所有角色均为 org 范围（`data_scope=org`）；跨组织读写一律 404。更细的 site 级范围由 S2-IAM 提供，本单不重复实现。
4. 拒绝留痕：`taxonomy_audit_log` 记录 actor/role/权限点/方法/路径/decision，被拒绝的写请求也会留 `decision=deny` 行，便于审计与追责。
5. 测试：`python -m pytest tests/test_permission_matrix.py` 覆盖 7 角色 × 8 接口 全部 56 个组合；`tests/test_write_permission_403.py` 覆盖验收第 3 条。
