# G03 开发与验证记录

- 2026-12-12：按「版本锁定 + 局部编辑 + 零漂移回贴 + 契约校验」重写 Skill 包。
- 脚本：`gkcore.py`（共享工具）、`inspect_g03.py`、`plan_g03.py`、`edit_g03.py`、`verify_g03.py`、`write_g03.py`、`selftest_g03.py`。
- 验证运行：`python3 scripts/selftest_g03.py` → 3/3 通过：
  - case A（单轮改色 + 保护区）：`verify PASS`，`protected_mae = 0.0`，`drift_ratio = 0.0`。
  - case B（v1 → v2_bad(rejected) → v2 继承）：锁定 v2 且 SHA-256 匹配，`inherited_edits` 非空，复检 `PASS`。
  - case C（reference.png 替换图例）：素材识别与贴合成功，保护区零改动。
- 已知限制：未在真实生图模型/VLM 环境下跑过全链路；材质与形状重绘依赖 `--mode auto` 的确定性近似，复杂遮挡场景需结合模型输出复核。
- 文件均为 UTF-8 文本，无二进制、无凭证。
