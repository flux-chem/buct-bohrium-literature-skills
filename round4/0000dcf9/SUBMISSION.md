# G03｜局部修改与连续版本保护 — 提交说明

## 好任务

本 Skill 面向科研插图迭代过程中的**局部精准修改与连续多轮版本保护**：

- **适用对象与场景**：科研示意图、机理图、实验装置图中单轮局部修改（换颜色、换材质、换形状、替换图例/素材），以及跨轮连续修改（每轮锁定指定历史底图，并完整继承前几轮已确认的修改）。
- **典型输入与期望产出**：输入为 `/input/case.json`、`/input/task.md`、`/input/versions.json`、`/input/capability_scope.json`、底图与历史版本、可选替换素材，以及 `environment/resources.yaml`；产出为 `/app/output/figure.png`、`/app/output/before_after.png`（Before/After/Diff 三联）、`/app/output/changes.md`（含底图版本、SHA-256、继承清单与保护区指标）与满足 `output_contract` 的 `result.json`。
- **明确不处理**：成组文字排版与中英双语标注切换（属于 G04）；凭空捏造或恢复原图与素材中不存在的实验数据。
- **任务价值**：直接让生图模型改科研插图，很容易出现全局色调漂移、非目标对象被连带改写、多轮迭代中选错底图导致已确认修改丢失。显式版本锁定、继承约束与确定性羽化回贴，能把这类不可控改动画成可复现的局部编辑。

## 好作品

Skill 采用「精炼入口 + 5 个纯 stdlib/PIL/numpy 脚本 + 规则参考」的结构（无 `cv2`、无二进制、无凭证）：

- `SKILL.md`：总控入口。强制第 0 步读全部输入与 `resources.yaml`，串联 5 步闭环，并规定保护区只要超过 `drift_ratio 0.005 / MAE 1.5 / local peak 12.0` 就立即羽化回贴再复检。
- `scripts/inspect_g03.py`：兼容 `versions` / `history` / `rounds` / `chain` 多种 schema，支持 `parent` 链、`selected_version` / `base_version` / `target_base` / `active_version` 指针与 `task.md` 显式点名；排除 `reference.png` 等替换素材误当底图；输出锁定底图、SHA-256、继承修改与资源清单。
- `scripts/plan_g03.py`：输出 `edit_plan.json` 与精确提示词；按 case 显式编辑、`--edits-json`、`--target-bbox`、`task.md` 推断四级优先确定目标、操作类型与保护区。
- `scripts/edit_g03.py`：双模式。`feather_composite` 把生图候选只回贴到目标 bbox（保护框 alpha=0，羽化 8px）；`auto/pil_local_edit` 在无生图工具时做确定性颜色替换、素材贴合与材质近似，并保证保护区像素不动。
- `scripts/verify_g03.py`：零 `cv2` 定量审计（底图 SHA-256、尺寸/纵横比、逐目标改动率、保护区 MAE/漂移率/16×16 局部峰值/SSIM-like、2px 边框一致性），并渲染三联 `before_after.png`（Before / After / Diff highlight，红框修改区、绿框保护区）。
- `scripts/write_g03.py`：生成 `changes.md`，并按 `output_contract` 校验后写出 `result.json`（含 `case_id`、文件路径、保护区指标、`uncertainties`），不会伪造缺失产物。
- `references/RULES.md`：版本选择决策树、保护区阈值、四类场景的提示词模板与羽化参数。
- `scripts/selftest_g03.py`：合成 3 个案例跑完整闭环，任一失败非零退出。

## 好效果

在本地用合成案例执行了完整自动化闭环（`python3 scripts/selftest_g03.py`），全部通过：

1. **单轮颜色修改 + 保护区零漂移**：800×600 底图上红色圆形（bbox 约 330,230–470,370）改为蓝色，右下绿色方块（620,420–780,580）列为保护区。`verify_g03.py` 状态 `PASS`，目标改动率 > 0.5%，保护区 `protected_mae = 0.0`、`drift_ratio = 0.0`，交付三联对照图、`changes.md` 与契约字段完整的 `result.json`。
2. **多轮版本继承（含 rejected 分支）**：`v1` 确认版 → `v2_bad` 被拒 → `v2` 确认版（继承「左下角新增蓝色方块」）。脚本锁定 `v2` 并校验 SHA-256，继承清单非空；编辑后复检 `PASS`，继承修改区域 `protected_mae = 0.0`，说明多轮继承未被覆盖。
3. **替换素材更新图例**：`reference.png` 替换右下角黑色图例块，脚本识别 `reference_assets` 并把素材贴合到目标框，保护大区域零改动。

**已知限制**：合成案例只覆盖颜色替换、素材贴合、多轮继承三类；遇到大范围几何重塑（新增投影、与保护对象强遮挡）或需要真实生图模型的材质/形状重绘时，`auto` 兜底仅做局部色调与素材合成，需结合环境声明的生图模型与 VLM 复核；全部结果以运行时的 `verify_report.json` 为准，未核实项会写入 `uncertainties`。
