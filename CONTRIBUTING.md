# 参与开发

## 分支

日常开发提交到 `dev`，经 Pull Request 合入 `main`。`main` 受保护：必须经 PR 合入、仅允许 merge commit，且 CI 须通过。

## 提交信息

提交信息遵循 [Conventional Commits 1.0.0](https://www.conventionalcommits.org/zh-hans/v1.0.0/)，使用英文书写：

```
<type>[(<scope>)][!]: <description>

[body]

[footer]
```

- `description` 使用祈使句，首字母小写，结尾不加句号，例如 `fix: retry when the slide background cannot be decoded`。
- `scope` 可选，用于标明影响范围，例如 `fix(deps): ...`。
- `body` 可选，用一两句说明关键取舍或数据，不展开叙述。

`type` 取以下之一：

| type | 用途 |
|---|---|
| `feat` | 新增或改变对外功能 |
| `fix` | 修复缺陷 |
| `perf` | 性能改进 |
| `refactor` | 不改变行为的代码重构 |
| `docs` | 仅文档与注释 |
| `test` | 仅测试 |
| `build` | 构建、依赖与版本号 |
| `ci` | CI 配置 |
| `chore` | 不属于以上各类的维护事项 |
| `revert` | 撤销先前的提交 |

破坏性变更须在 `type`（或 `scope`）后加 `!`，并在 footer 中以 `BREAKING CHANGE: <说明>` 写明调用方需要做的调整。

## 提交前检查

提交前须通过 lint 与测试（需要 maturin 与 mypy，见 README 的「开发与验证」一节）：

```bash
make lint
make test
```

## 版本与发布

版本号遵循语义化版本。在 1.0.0 之前，破坏性变更递增次版本号，其余变更递增修订号。

版本号以 `Cargo.toml` 为准，修改后须同步 `Cargo.lock`，并确认 lock 的变化仅限本包版本这一行。版本更新合入 `main` 后，在 `main` 上打与之相同的 `vX.Y.Z` tag，即触发构建并发布到 PyPI。
