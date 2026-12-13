# 示例：单轮局部改色 + 保护区零漂移

## 输入

```
/input/case.json      # case_id = G03-A，output_contract = {status, notes}
/input/task.md        # 「把图中的红色圆形改成蓝色。保护区域 [620,420,780,580] 的绿色方块保持原样。」
/input/versions.json  # versions: [{version_id: v1, path: current.png, status: confirmed}]
/input/current.png    # 800x600，红色圆形 + 右下绿色方块
```

## 执行

```bash
python3 /skills/weekly-skill/scripts/inspect_g03.py \
  --input-dir /input --out /app/work/inspect_report.json
# -> locked_base = /input/current.png, version_id = v1

python3 /skills/weekly-skill/scripts/plan_g03.py \
  --input-dir /input --inspect-report /app/work/inspect_report.json \
  --out /app/work/edit_plan.json --prompt-out /app/work/local_edit_prompt.txt
# -> targets[0] = recolor, src_color 红色, dst_color 蓝色, protect_bboxes [[620,420,780,580]]

python3 /skills/weekly-skill/scripts/edit_g03.py --mode auto \
  --edit-plan /app/work/edit_plan.json --out-dir /app/output --work /app/work \
  --report-out /app/work/compose_report.json
# -> /app/output/figure.png，目标 bbox 内颜色由红变蓝，保护区未动

python3 /skills/weekly-skill/scripts/verify_g03.py \
  --base /input/current.png --edited /app/output/figure.png \
  --edit-plan /app/work/edit_plan.json \
  --comparison-out /app/output/before_after.png --out /app/work/verify_report.json
# -> status PASS, protected_mae = 0.0, drift_ratio = 0.0

python3 /skills/weekly-skill/scripts/write_g03.py \
  --case-json /input/case.json --edit-plan /app/work/edit_plan.json \
  --verify-report /app/work/verify_report.json --compose-report /app/work/compose_report.json \
  --out-dir /app/output
# -> changes.md + result.json（case_id = G03-A）
```

## 输出

- `figure.png`：红色圆形变为蓝色，绿色方块与背景逐像素不变。
- `before_after.png`：Before / After / Diff 三联图，红框为目标区、绿框为保护区。
- `changes.md`：记录 `v1` 底图、SHA-256、本轮修改与保护区指标。
- `result.json`：`{case_id: "G03-A", status: "OK", protected_mae: 0.0, ...}`。

## 注意

- `task.md` 里「保护区域 [..]」的坐标会被识别为保护框，不会被误当目标框。
- 若目标没有给 bbox，脚本按 `task.md` 中的源颜色在图中定位红色像素簇并取包围盒，再外扩 4px。
