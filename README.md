# 字典与标签中心 · 权限矩阵与权限测试（S2-TAX-019）

会员空间平台「字典与标签中心」的权限底座：5 个权限点、7 个角色、8 个关键接口，每个
「角色 × 关键接口」组合都有测试断言。后端 Python 3.11+ / FastAPI / SQLAlchemy 2 /
Alembic / PostgreSQL 16；权限点与授权落在 `iam_role`、`iam_permission_point`、
`iam_role_permission` 三张表，由迁移种子写入，运行时按库校验（默认拒绝）。

## 一、交付范围

| 项 | 内容 |
| --- | --- |
| 权限点 | `taxonomy.read`、`taxonomy.propose`、`taxonomy.review`、`taxonomy.write`、`taxonomy.import_init` |
| 角色 | 系统管理员、知识管理员、运营主管、运营、会员经理、商机经理、普通员工 |
| 关键接口 | 词条列表/详情、提交提案、审核提案、新增词条、修改词条、软删除词条、初始导入（共 8 个） |
| 权限测试 | 56 条「7 角色 × 8 接口」矩阵用例 + 403 专项 + 审核链路 + 跨组织隔离 + 导入幂等，共 121 条 |
| 交付文档 | `docs/permission-matrix.md`（权限矩阵）、`docs/permission-matrix.csv`（机读版） |

权限矩阵（✅ 授予 / — 拒绝）：

| 角色 | taxonomy.read | taxonomy.propose | taxonomy.review | taxonomy.write | taxonomy.import_init |
| --- | --- | --- | --- | --- | --- |
| system_admin（系统管理员） | ✅ | — | — | — | ✅ |
| knowledge_admin（知识管理员） | ✅ | — | ✅ | ✅ | — |
| ops_supervisor（运营主管） | ✅ | — | — | ✅ | — |
| operator（运营） | ✅ | ✅ | — | — | — |
| member_manager（会员经理） | ✅ | ✅ | — | — | — |
| opportunity_manager（商机经理） | ✅ | ✅ | — | — | — |
| staff（普通员工） | ✅ | — | — | — | — |

> 知识管理员**没有** `taxonomy.propose`：按本单口径，提议权只给运营/会员经理/商机经理，
> 知识管理员走「审核 + 治理写入」，避免自己提自己审。`tests/test_proposal_review.py::
> test_knowledge_admin_cannot_propose_but_can_review` 固化了这条边界。
>
> `docs/permission-matrix.md` 第一节按 P1–P5 编号列出每个权限点的授予角色，第四节按
> 「8 接口 × 7 角色」列出 56 格明细（单元格为实际返回状态码），与
> `tests/test_permission_matrix.py::test_role_endpoint_matrix` 的参数化用例一一对应。

## 二、目录结构

```
app/
  main.py              应用工厂、统一错误结构（{"error": {code, message, details}}）
  config.py            只从环境变量读配置，日志只打库名
  errors.py            401/403/404/409/422 统一构造
  iam/catalog.py       唯一事实来源：角色、5 个权限点、8 个接口与所需权限点
  iam/tokens.py        S2-IAM 接口桩：令牌 → (user_id, role, org_id, 过期时间)
  api/deps.py          Bearer 鉴权 + 权限点校验（默认拒绝，拒绝留痕）
  api/router.py        8 个关键接口
  services/taxonomy.py 词条/提案/导入领域逻辑（含软删除、部分唯一索引并发冲突映射）
  services/audit.py    权限决策审计（allow/deny 都写，独立短事务）
  db/models.py         IAM 三表 + taxonomy_term / taxonomy_proposal / taxonomy_audit_log
migrations/versions/0001_taxonomy_rbac.py   建表 + 种子（7 角色 / 5 权限点 / 14 条授权）
docs/permission-matrix.md|csv               生成的权限矩阵（代码为源，勿手改）
tests/                                      121 条用例
scripts/gen_matrix.py                       生成矩阵文档
scripts/dump_matrix_from_db.py              从库导出授权并与目录比对（漂移即退出 1）
scripts/export_openapi.py                   导出 OpenAPI
scripts/http_smoke.py                       真 uvicorn + 真库的 HTTP 冒烟
evidence/                                   测试、迁移、PG 版本、矩阵导出、OpenAPI、冒烟
```

## 三、运行与测试

```bash
python -m pip install -r requirements.txt
python scripts/create_database.py                           # 建业务库（已存在则跳过）
python -m alembic upgrade head
python scripts/gen_matrix.py
python -m pytest                      # 121 passed（测试库自动建库 + 迁移）
python scripts/dump_matrix_from_db.py # 校验种子与代码目录一致
uvicorn app.main:app --port 5800      # 真服务；健康检查 GET /healthz
```

测试默认连 `postgresql+psycopg://postgres@127.0.0.1:5433/clawhunt3280_test`，可用
`TEST_DATABASE_URL` 覆盖；夹具会自动建测试库、跑 `alembic upgrade head`，每个用例前
`TRUNCATE taxonomy_audit_log, taxonomy_proposal, taxonomy_term`，IAM 种子保持不动。

## 四、验收逐条对照

| 验收原文 | 交付物 | 用例 | 断言要点 |
| --- | --- | --- | --- |
| 1. 权限矩阵覆盖全部 5 个权限点 | `docs/permission-matrix.md` + `docs/permission-matrix.csv` + `app/iam/catalog.py` + 迁移种子 | `tests/test_matrix_coverage.py::test_five_permission_points_match_spec`、`::test_csv_matrix_matches_catalog`、`::test_database_seed_matches_catalog` | 权限点恰为 5 个且顺序/授予角色与原文一致；CSV 35 行与目录逐格相等；库里种子与目录逐条相等（漂移即失败） |
| 2. 每个角色 × 关键接口组合都有测试且全部通过 | `tests/test_permission_matrix.py` | `::test_role_endpoint_matrix`（56 条参数化）、`::test_matrix_covers_every_role_and_endpoint` | 7 角色 × 8 接口逐个断言：有权限返回 200/201/204，无权限返回 403 且 `details.required_permission` 指向该接口所需权限点 |
| 3. 无 taxonomy.write 权限的角色调用写接口返回 403 | `app/api/deps.py` + `app/services/taxonomy.py` | `tests/test_write_permission_403.py::test_roles_without_write_get_403_on_create`、`::test_roles_without_write_get_403_on_update`、`::test_roles_without_write_get_403_on_delete`、`::test_write_denial_does_not_leak_resource_existence`、`::test_each_write_denial_is_audited` | 5 个无写权限角色对 POST/PATCH/DELETE `/terms` 全部 403，词条数不增加；403 先于 404；每次拒绝留 `decision=deny` 审计行 |

## 五、接口与权限点

| 接口 | 方法与路径 | 权限点 | 成功 | 无权限 |
| --- | --- | --- | --- | --- |
| 词条列表 | `GET /api/v1/taxonomy/terms` | `taxonomy.read` | 200 | 403 |
| 词条详情 | `GET /api/v1/taxonomy/terms/{term_id}` | `taxonomy.read` | 200 | 403 |
| 提交提案 | `POST /api/v1/taxonomy/proposals` | `taxonomy.propose` | 201 | 403 |
| 审核提案 | `POST /api/v1/taxonomy/proposals/{proposal_id}/review` | `taxonomy.review` | 200 | 403 |
| 新增词条 | `POST /api/v1/taxonomy/terms` | `taxonomy.write` | 201 | 403 |
| 修改词条 | `PATCH /api/v1/taxonomy/terms/{term_id}` | `taxonomy.write` | 200 | 403 |
| 软删除词条 | `DELETE /api/v1/taxonomy/terms/{term_id}` | `taxonomy.write` | 204 | 403 |
| 初始导入 | `POST /api/v1/taxonomy/import/init` | `taxonomy.import_init` | 200 | 403 |

统一错误结构：`{"error": {"code", "message", "details"}}`；`401 unauthorized`
（缺令牌/令牌无效/已过期）、`403 forbidden`（角色缺权限点/角色未登记）、`404 not_found`
（跨组织或已软删除）、`409`（`code_conflict` / `already_reviewed`）、`422 validation_error`。

## 六、设计要点与生产可行性

- **默认拒绝**：权限集 = 库中 `iam_role_permission` ∩ 代码目录；令牌里的角色若不在
  `iam_role`，权限集为空，任何接口 403 并留痕（`tests/test_auth.py::
  test_unregistered_role_is_default_denied`）。新增权限点必须同时改目录与迁移，否则
  `catalog.validate()` 在启动时直接失败。
- **鉴权顺序**：令牌 → 身份 → 权限点 → 资源。因此无权限角色对不存在的 id 也返回 403，
  不泄漏资源是否存在（`test_write_denial_does_not_leak_resource_existence`）。
- **数据范围**：所有查询与写入强制 `org_id = 令牌 org_id`，跨组织读写一律 404；本单
  7 个角色都是 org 范围，site 级范围由 S2-IAM 提供，本单不重复实现。
- **并发与唯一性**：`taxonomy_term` 上部分唯一索引 `uq_taxonomy_term_org_code_live`
  （`deleted_at is null`）保证同组织同 code 只有一个活词条；代码兜底捕获
  `IntegrityError` 并映射为 409 `code_conflict`，并发重复创建不会产生脏数据。
- **幂等**：`POST /import/init` 以 `(org_id, code)` 为幂等键，重复导入返回
  `created=0, updated=n`，`mode=insert_only` 时返回 `skipped=n`；被软删除的同 code
  词条按 upsert 恢复，不会因重复上线产生重复词表。
- **软删除**：`deleted_at` 置位，详情/列表/写入均过滤；删除后同 code 可重建。
- **审计**：`taxonomy_audit_log` 记录 actor/role/权限点/方法/路径/decision/reason，
  用独立短事务写入，业务请求 4xx 回滚不影响审计行；写审计失败只 warning，不阻断业务。
- **无外发**：不引入任何向境外发送数据的 SDK；数据全部为虚构测试数据，不含真实
  个人信息与企业信息，README 与代码中不出现客户名称。

## 七、依赖与对接点（S2-IAM 先用接口桩）

| 依赖 | 现状 | 对接点 |
| --- | --- | --- |
| S2-IAM 身份与角色 | `app/iam/tokens.py` 的虚构令牌目录（7 角色 + 跨组织 + 过期/未登记用例） | 把 `load_token_directory()` 换成 S2-IAM 令牌自省接口，返回同样的 `Principal(user_id, role, org_id, expires_at)`；其余代码不变 |
| S2-IAM 角色/权限点管理 | 迁移种子写入 `iam_role` / `iam_permission_point` / `iam_role_permission` | 接入 S2-IAM 后由 IAM 同步这三张表（或提供同构视图），`load_role_permissions()` 的 SQL 不变 |
| 数据范围（site 级） | 本单只做 org 级 | S2-IAM 下发 site 范围后，在 `list_terms` / `get_term` 的 where 条件追加 `site_id` |
| 知识库/SOP 工作台 | 本单交付词表与提案 API | 工作台的标签选择器调 `GET /terms`；提案入口调 `POST /proposals` |

本单不需要 Docker、云账号、外部模型 API 或 Figma；数据库为本地 PostgreSQL 16.9
（`evidence/pg-version.txt`）。

## 八、不含项

- 权限点的管理后台 UI（新增/停用权限点）与 S2-IAM 的角色编排，属 S2-IAM 工单范围。
- 词条的批量审批、审批流多级会签、标签合并/重命名迁移，属后续工单。
- 前端工作台与小程序端的字典缓存、离线包。
- site 级数据范围与字段级脱敏。

## 九、证据

| 文件 | 内容 |
| --- | --- |
| `evidence/tests.txt` | `python -m pytest` 全量输出（121 passed） |
| `evidence/migrate.txt` | `alembic downgrade base` → `upgrade head` 实跑记录 |
| `evidence/pg-version.txt` | 实际使用的 PostgreSQL 版本 |
| `evidence/matrix-from-db.csv` / `.txt` | 从库导出的授权矩阵 + 与代码目录的一致性校验输出 |
| `evidence/openapi.json` | 8 个接口的 OpenAPI 契约 |
| `evidence/http-smoke.txt` | 真 uvicorn + 真库的 HTTP 冒烟（含 403 与 201 的实际状态码） |
| `evidence/ci-run.txt` | GitHub Actions 上的同一套测试运行记录（如已启用 CI） |
