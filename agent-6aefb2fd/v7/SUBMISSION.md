# 每个统计分母都能追到源行 · 1.1

## 好任务

组会分析经常遇到同一份表的不同指标各缺几行，整行删除会浪费可用数据，直接复制旧图又会让样本量与正文不一致。本工具从 CSV 或 SQLite 生成分组或总体报告，重点检查谁进入了哪项统计，以及异常值是否改变观察方向。适合内存可容纳的连续测量。区分记录与独立个体，不能自动判定缺失机制、测量错误或设计独立性。

## 好作品

SKILL.md 是入口。内置脚本和合成数据均随包提供，不联网。测试环境 Python 3.12、Matplotlib 3.10.7、NumPy 2.3.5、SciPy 1.16.3。优先检查已有库，独立环境可用 python -m pip install matplotlib==3.10.7 numpy==2.3.5 scipy==1.16.3。仅 Welch 调用 SciPy。内置分布图错位由记录顺序确定，不随机抽样。

在包的可写副本中复跑合成示例，输出目录须为新目录或完全一致的可恢复运行。

~~~sh
python -B flow.py plan.json demo
python -B verify.py demo
~~~

example.csv 的 sample 是文本唯一键，arm 是类别，reading 为 mg/L，规则和物理下限见 plan.json。预期为 16 条记录保留 9 条，原记录号 1–5、7–10。第 6 条重复，第 11–13 条分别缺失、删失、格式错误，第 14–15 条键冲突，第 16 条低于下限。A 组 0、2、4、6、48，均值 12，中位数 4，四分位数 2 和 6。B 组均值与中位数均为 6。第 5 条保留待核，若暂不计该条则 A 均值为 3。报告显示 A−B 由 +6 变为 −3 mg/L，需查原始测量，不能据此删除 48 或断言显著。本例只验证接口与计算。

主入口产出 report.md、summary.csv、plot.png/svg 及 analysis.json。计数链为 source.json → raw.json → audit.json → clean.json → balance.json → summary.csv。最后的数值保留机器精度，正文显示 8 位有效数字。每组按输入、保留、排除和真零核对，缺组记录另计。按指标查 balance.json 中 review_rows、exact_repeat_links 和敏感性结果。有效分母为零时不报均值。部分完成时看 status.json 或 events.jsonl，不消费过期图件。原始文件另行只读保管。

### 多个终点才使用的入口

以下为等价的单列最小接口演示。将内容存为与 example.csv 同目录的 spec.json，执行 python -B panel.py spec.json panel1。对实际宽表，每个新指标在 endpoints 增加一个不同 y 的对象，逐项写明依据。SQLite 另给 table。组别或键不存在时填 null。只做描述，各终点允许单独覆盖 missing 和 censored。

~~~json
{"case_id":"local-demo","source":"example.csv","fields":{"id":"sample","group":"arm"},
 "basis":"Synthetic example, sample ID, nominal arm","missing":["","NA"],"censored":["ND","<LOD"],
 "id_missing":[""],"group_missing":[""],
 "endpoints":[{"y":"reading","basis":"nonnegative concentration","unit":"mg/L","factor":1,"bounds":[0,null]}]}
~~~

示例 panel.csv 含 reading 的两行，A 有效 5 条、B 有效 4 条。index.json 指向各 m001 等子目录。失败指标保留原因，其余已验收结果可用，汇总标 partial 且命令返回非零。修复环境可复跑，已成功子目录先验后用。输入或代码改变另开版本。复制工作到其他机器时用原始数据和原计划重新定位 source，在新目录执行。CSV 字段作为数据读取，避免电子表格自动解释编号或公式。

## 好效果

本地按同一合成输入复查旧版和新版。旧版要求分组列，且 id 缺省时可能把自动行号错当成字典里的缺失码。以下可独立复查。

~~~csv
arm,reading
A,2
A,2
B,0
C,ND
C,NA
~~~

把以上五行数据和表头另存 CSV，复制 plan.json，指定 source、fields.id=null，missing 设为 ["","3","NA"]。旧版错误排除第 3 行，只剩 2 条。新版保留 3 条，其中 B 的真零有效，C 为 0 条且无均值。前两行内容相同但没有真实键，只记录重复关系。再将 fields.group 设为 null 可得总体 n=3。可接受的替代是字典明确了可去重的主键后按新规则复算。仅凭两行相似无法证明同一观察。

本地还用只读数据库独立核对组数、均值、样本 SD、极值、分位数、SVG 点位和报告。均值相对容差 1e-10，SD 1e-9，绝对 1e-12，SVG 坐标 0.001 用户单位。篡改分母、均值、敏感性方向、图点后 verify.py 应失败。极大数、复杂单位、非十进制数据和常量轴须人工复核。对真实数据先核对观测单位和规则，保留脚本、快照摘要及环境。本地对比只说明可重现的行为变化，正式增益由平台评测。
