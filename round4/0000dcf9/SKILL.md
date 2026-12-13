---
name: scientific-figure-local-edit-protect
description: >-
  Perform surgical local edits (color, material, shape, legend/asset replacement)
  on scientific figures with strict base-version locking, multi-round edit
  inheritance, and zero-drift protected-region verification. Produces figure.png,
  before_after.png, changes.md, and a contract-valid result.json.
---

# 科研绘图 G03｜局部修改与连续版本保护

本 Skill 引导 AI 按一个可复核的 5 步闭环完成科研插图的局部修改：先锁定指定底图版本并计算 SHA-256，再只改动目标区域，用羽化回贴保证保护区像素零漂移，最后生成修改前后对照图、修改记录与契约校验后的 `result.json`。

所有辅助脚本位于 `/skills/weekly-skill/scripts/`（或本文件同目录的 `scripts/`），只依赖 Python 标准库 + `PIL` + `numpy`，不使用 `cv2`，不访问网络。

## 第 0 步（必须）— 先读取全部输入与运行环境资源

在做任何编辑之前，先读完：

1. `/input/task.md` — 要改哪个对象/区域、怎么改、哪些区域不能动、指定用哪一版底图。
2. `/input/case.json` — `case_id`、`input_files`、`output_root`（通常是 `/app/output`）以及 `output_contract`（本案例要求的结果文件与 `result.json` 字段）。
3. `/input/versions.json` — 版本历史、前几轮已确认的修改、指定底图版本（schema 可能是 `versions`/`history`/`rounds`/`chain` 列表，或 `selected_version`/`base_version`/`target_base`/`active_version` 指针）。
4. `/input/capability_scope.json` — 允许的操作范围（成组文字与双语排版属于 G04，不在本题范围）。
5. `environment/resources.yaml`（如存在）— 运行环境声明的生图/图像编辑 API 与 VLM 检查工具。存在生图工具时优先用它产出候选图；不存在时用确定性 PIL 编辑兜底。

## 不可违反的规则

- **先锁版本**：必须锁定 `/input/versions.json` 与 `task.md` 指定（或最后确认）的底图，记录路径与 SHA-256。不允许从更早的未确认版本开始，也不允许丢掉前几轮已确认的修改。
- **保护区零漂移（强制自动修复）**：只有目标对象/区域可以变化。若保护区的 `protected_drift_ratio > 0.005`、`protected_mae > 1.5` 或 `protected_local_peak_mae > 12.0`，必须立即用 `edit_g03.py` 的羽化合成把编辑结果回贴到锁定底图上（保护区像素 100% 不变），再重新 `verify_g03.py`。
- **科学诚实**：不捏造底图与参考素材中不存在的实验细节；无法确认的项写入 `uncertainties`，状态如实写 `partial`。
- **遵守 `output_contract`**：必须在 `/app/output/` 下生成真实文件（`figure.png`、`before_after.png`、`changes.md`，以及包含 `case_id` 与契约字段的 `result.json`）。
- **预算**：最多 64 次模型请求、900 秒。脚本化流程应在 1–2 分钟内完成；生图模型最多调用 1 次，失败就走确定性兜底。

---

## 5 步闭环

### 第 1 步 — 读输入、锁底图、发现资源

```bash
python3 /skills/weekly-skill/scripts/inspect_g03.py \
  --input-dir /input --out /app/work/inspect_report.json
```

检查 `inspect_report.json`：

- `version_lock.locked_base` / `version_id` / `sha256` / `selection_reason` 是否正确；`task.md` 显式点名的版本是否被选中。
- `version_lock.inherited_edits`：需要完整保留的前几轮修改清单。
- `reference_assets`：替换素材（如 `reference.png`），不能把它误当底图。
- `resource_tools`：环境声明的生图/VLM 工具。

若确认底图选错，可用 `plan_g03.py --base-version v2` 覆盖。

### 第 2 步 — 生成锁定编辑计划与精确提示词

```bash
python3 /skills/weekly-skill/scripts/plan_g03.py \
  --input-dir /input --inspect-report /app/work/inspect_report.json \
  --out /app/work/edit_plan.json --prompt-out /app/work/local_edit_prompt.txt \
  [--target-bbox x0,y0,x1,y1 ...] [--edits-json /app/work/edits.json]
```

`edit_plan.json` 包含：`locked_base`（path/sha256）、`targets`（每个目标的 bbox、颜色、素材、操作类型）、`protect_bboxes`、`feather`、`prompt`。

规则来源优先级：`/input/case.json` 中的显式编辑记录 > `--edits-json` > `--target-bbox` > `task.md` 推断。版本选择冲突与羽化参数见 `references/RULES.md`。

### 第 3 步 — 执行局部编辑并零漂移回贴

有生图/图像编辑模型时（`resources.yaml` 声明）：

1. 以锁定底图为画布、`local_edit_prompt.txt` 为提示，生成候选图，保存为 `/app/work/raw_model_edit.png`。
2. 用同一底图做羽化回贴，确保只有目标 bbox 被替换：

```bash
python3 /skills/weekly-skill/scripts/edit_g03.py --mode feather_composite \
  --edit-plan /app/work/edit_plan.json --edited /app/work/raw_model_edit.png \
  --out-dir /app/output --work /app/work \
  --bbox <x0,y0,x1,y1> --feather 8 --report-out /app/work/compose_report.json
```

没有可用生图工具时，用确定性兜底（颜色替换 / 素材贴图 / 材质近似）自动完成同样的编辑与回贴：

```bash
python3 /skills/weekly-skill/scripts/edit_g03.py --mode auto \
  --edit-plan /app/work/edit_plan.json --out-dir /app/output --work /app/work \
  --report-out /app/work/compose_report.json
```

### 第 4 步 — 定量审计、前后对照与 VLM 复核

```bash
python3 /skills/weekly-skill/scripts/verify_g03.py \
  --base <locked_base> --edited /app/output/figure.png \
  --edit-plan /app/work/edit_plan.json \
  --comparison-out /app/output/before_after.png \
  --out /app/work/verify_report.json
```

判定标准：

- 锁定底图 SHA-256 一致；尺寸与纵横比不变；边框像素不变。
- 每个目标 bbox 的 `changed_ratio >= 0.005`（确实改了）。
- 保护区（显式 bbox 或目标之外的补集）：`protected_mae <= 1.5`、`protected_drift_ratio <= 0.005`、`protected_local_peak_mae <= 12.0`、`protected_ssim_like` 接近 1.0。
- `before_after.png` 为三联图（Before / After / Diff highlight，红框标注修改区、绿框标注保护区）。

`verify_report.json` 的 `status` 为 `FAIL` 时：按 `problems` 逐项修复（多为保护区漂移），重跑第 3 步羽化回贴与第 4 步复检。若环境声明了 VLM 工具，用它对 `figure.png` 与 `before_after.png` 复核目标修改、边界融合与保护区，并把结论传给第 5 步。

### 第 5 步 — 写出 changes.md 与契约校验后的 result.json

```bash
python3 /skills/weekly-skill/scripts/write_g03.py \
  --case-json /input/case.json --edit-plan /app/work/edit_plan.json \
  --verify-report /app/work/verify_report.json --compose-report /app/work/compose_report.json \
  --out-dir /app/output [--vlm-notes "..."]
```

确认命令 exit code 为 0，且：

- `/app/output/figure.png`、`/app/output/before_after.png`、`/app/output/changes.md` 均存在且非空。
- `/app/output/result.json` 含 `case_id` 与 `output_contract` 要求的全部字段；无法确认的项写入 `uncertainties`。

## 换案例复用

换新案例时只读新的 `/input`，按同样 5 步执行：脚本通过 `inspect_report.json` 自动适配不同的 `versions.json` schema 与 bbox 写法；多轮案例通过 `parent` 链自动继承前轮修改；替换素材通过 `reference_assets` 识别。不要改脚本里的阈值，除非案例契约明确要求。

## 自测

```bash
python3 /skills/weekly-skill/scripts/selftest_g03.py
```

自测覆盖：单轮颜色修改 + 保护区零漂移、多轮版本继承（含 rejected 分支）、参考素材替换。任何用例失败都会以非零码退出。
