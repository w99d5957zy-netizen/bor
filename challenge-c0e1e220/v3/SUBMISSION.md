# 可复核的组间差异

## 好任务

一个检验结果常常脱离了最关键的上下文。删掉哪些行、两组相减的方向、同一受试者是否重复、效应与区间是否针对同一参数，都会改变结论。作品聚焦连续指标的组间差异，目标是让复核者能用记录编号重建统计分母，并从同一次计算查到效应、区间和适用条件。

## 好作品

先读 SKILL.md，按真实字典配置 plan.json，使用 Python 3.10+、NumPy 和 SciPy 1.16+。本目录执行以下示例。

```sh
python analyze.py example.csv plan.json demo
python selftest.py
```

支持 CSV 或只读 SQLite。先记录排除原因，保留分布极端值供复核，配对按标识对齐。对各组给出描述和诊断。均值路线按设计计算差异、效应、标准误、自由度和区间，多组用统一的比较族。结果从原始记录到 audit.json、included.csv、analysis.json 和图逐层可回查。检验与区间要指向相同的估计对象。复杂相关设计和未知单位不自动处理。

## 好效果

本地合成示例 11 行，8 行纳入，等值重复、缺失、无效各 1 行。按 B 减 A 比较，均值差 2 mm，95% 区间约为 −0.234 至 4.234 mm。方向为正但区间包含零，资料也不足以判断实际重要性。

selftest.py 用手算值检查样本去向和数值。相同数据的 SQLite 和 CSV 分析 JSON 一致；打乱配对顺序、引入未配对记录、冲突键、常数组及异常值均按预期处理。三个独立组产生三项比较，秩检验另验 U 值。这些是本地接口测试，正式案例和基础 Agent 增益由平台独立评测。

## 第二版的独立复核

先执行 python -B selftest.py，再用 python -B analyze.py example.csv plan.json demo2 以及 python -B audit.py check example.csv plan.json demo2。示例输出 demo2/analysis.json 中 flow 可还原各组分母，interpretations 指定比较方向、区间对象、假设警告、留一法稳定性和实际意义。可选 CSV 与数据库比对接口见入口。依赖测试版本为 NumPy 2.3.5、SciPy 1.16.3，跨版本宜用数值容差复核，逐文件回放要求相同环境。若环境缺少新版 Welch ANOVA，按入口公式实现并交叉校验。日志由调用端保存，源数据只读并通过哈希关联。

新增测试用独立枚举校验配对差 [0,1,−1,2,2,3]，去掉零差后平均秩为 1.5、1.5、3.5、3.5、5，32 种符号分配中 6 种绝对秩和差达到 12，双侧 p=0.1875，秩二列相关为 0.8。检验脚本还覆盖恒定单组、零差退化、真零误标、数据库单值差异及结果改动后重算摘要。测试只说明功能和数值行为，不能替代真实工单判断。

### 同源性检查

若同时有 CSV 和 SQLite，先查表结构、主外键和列对照，用 audit.py match 比对相同口径和量纲的字段。以下为合成接口示例，map.json 的 columns 键是 CSV 原列，db 是库列，kind 取 text 或 decimal。指定所有分析列、真实键和会影响去重的辅助列。

```json
{"table":"measurements","columns":{"id":{"db":"id","kind":"text","unit":"ID","ref":"example.csv header"},"arm":{"db":"arm","kind":"text","unit":"category","ref":"plan.json groups"},"response":{"db":"response","kind":"decimal","unit":"mm","missing":["NA"],"ref":"plan.json unit"}}}
```

执行 python3 -B "$S/audit.py" match source.csv data.db map.json parity.json。按选定列的值和出现次数核对，不依赖行序。matched 是本次读取行号对，重复行之间不能证明实体对应。检查 unmatched 原始内容、字段类型、主键与版本，定位差异再按指定权威来源分析。空集、查询失败或不一致返回非零，查询失败保存标准错误、表名、SQL 与退出码。无 ID 时先按全部可比列核对重数，工单确认每行代表不同单位才可派生行号用于追踪，特征相同不等于重复实体。映射不自动换算单位或清洗非法码，须单独审计。


### 结论回填与可移植性

新增 summary.txt 从实际 analysis.json 回读，边界、方向、条件与校正结果同源。需按任务语言和精度改写，保留全精度 JSON。多组 Welch 使用显式公式，支持 equal_var 时再用 SciPy 复算。独立组并列小样本采用绝对中心化 U 的条件双侧概率。自测两组 [1,1] 和 [2,3] 的 6 种分配中有 2 种同样或更极端，结果为 1/3。仅适用于零假设下独立观测可交换且合并值有变化的情形。
