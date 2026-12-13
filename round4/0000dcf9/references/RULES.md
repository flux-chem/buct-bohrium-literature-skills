# G03 规则与参数参考

## 1. 底图版本选择决策树

1. `/input/case.json` 或 `versions.json` 中有显式指针（`selected_version` / `base_version` / `target_base` / `active_version` / `base_image`）→ 用它指向的版本。
2. 否则 `task.md` 显式点名 `v2` / `current.png` 等 → 取该版本。
3. 否则取 `versions.json` 列表中**最后一个确认版本**（`status` 为 `confirmed` / `approved` / `active` / `current`；跳过 `rejected` / `superseded` / `draft`）。
4. 否则按文件名找 `current.png` / `base.png` / `source.png`。
5. 最后才取第一个非替换素材的图片。

`reference.png`、`*_ref.*`、文件名含「替换/素材」的图片是替换素材，绝不能当底图。

## 2. 保护区指标与阈值

| 指标 | 阈值 | 含义 |
|---|---|---|
| `protected_mae` | ≤ 1.5 | 保护区内平均绝对误差 |
| `protected_drift_ratio` | ≤ 0.005 | 保护区中被改动像素的比例 |
| `protected_local_peak_mae` | ≤ 12.0 | 16×16 滑动窗口内的峰值误差（防局部篡改） |
| `protected_ssim_like` | 接近 1.0 | 1 - MAE/255 的结构相似度近似 |
| 目标改动率 | ≥ 0.005 | 目标 bbox 内至少 0.5% 像素变化 |
| 边框 MAE | ≤ 2.0 | 2px 边框像素必须一致 |

保护区来源：`task.md` 中与「保护/不能动/保持原样」同行的 `[x0,y0,x1,y1]`；或 `case.json` 的 `protected_regions` / `protect`；都没有时，用「目标 bbox 之外的补集」做隐式保护（最严格）。

## 3. 四类场景提示词模板

**颜色/材质修改**
> Edit only the object inside bbox {bbox} of the locked base image. Change its color to {color} (or material to {material}) without changing its silhouette, position or any pixels outside the bbox. Keep brightness/shading consistent with the base.

**形状修改**
> Reshape only the target object inside bbox {bbox}; preserve its anchor point and surrounding elements. Everything outside the bbox must stay bit-identical.

**替换素材/图例**
> Replace the content of bbox {bbox} with the provided reference asset, scaled to fit the bbox and centered; do not alter any other region.

**多轮连续修改**
> The locked base is version {version_id} (sha256 {sha}). Keep every previously confirmed edit: {inherited}. Only apply the current target change inside bbox {bbox}.

有生图模型时把上述模板与 `locked_base`、保护区一起写进 `local_edit_prompt.txt`；没有模型时 `edit_g03.py --mode auto` 用确定性算法执行同样的目标。

## 4. 羽化参数

- 默认 `feather = 8` px；小目标（<40px）用 3–4px，大区域（>400px）用 10–12px。
- 保护区紧贴目标时，把保护框传给 `--protect-bbox`，回贴时这些像素 alpha=0。
- 羽化后必须重跑 `verify_g03.py`；若仍出现局部峰值漂移，把保护框向目标方向扩 2–4px。

## 5. 失败处理

- `base_sha256_mismatch`：说明拿错了底图，回第 1 步重新选版本。
- `size_mismatch` / `aspect_ratio_changed`：候选图被缩放或补边；用 `edit_g03.py --mode feather_composite` 以锁定底图尺寸回贴。
- `target_not_changed`：目标选择错误或生图没改动该区域；检查 bbox 与 `--target-bbox`。
- `protected_region_drift_detected` / `protected_local_peak_drift_detected`：禁止整体重绘；只允许目标 bbox 内的候选图回贴到锁定底图。
- 多次修复仍失败：如实交付已达成的部分，`status` 写 `partial`，在 `uncertainties` 写明残项。
