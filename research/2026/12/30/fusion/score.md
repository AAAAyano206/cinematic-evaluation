# 四秒双车不变量与反弹评分

**Top1 通过本脚本的事件顺序、旧伤和倒扣承重检查，输出 review。Matched1 因连续倒扣承重末段缺失输出 reject，并记录轮墩尖峰和顶载中断。** 评分使用已存运动包和 Top1 参考，覆盖数值载荷与位姿。柔性表面、帧间几何和最终原速主镜按本轮其他证据验收。[评分脚本](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-fusion/score.py) · [Top1 运动包](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/solver/top1/motion.npz) · [Matched1 运动包](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/solver/matched1/motion.npz)

## 原档回归

P 为 120 Hz 零基物理输出窗，位姿取窗首，载荷取随后半开窗，速度取窗末。

| 检查 | Top1 | Matched1 |
| --- | --- | --- |
| A 车首侧碰／绊轮／顶载 | P109／182／339（0.9083／1.5167／2.8250 s） | P109／182／372（0.9083／1.5167／3.1000 s） |
| 轮墩综合峰值 | 1,317.224 kN，P196 | **23,976.987 kN，P197，18.20 倍**，唯一超出参考筛查线的窗口为 [P197,P198) |
| A 顶载窗口／冲量 | [P339,P480)，18,159.048 N·s | [P372,P409)，8,189.459 N·s |
| A 持续倒扣承重末段 | P341–479，净位移 **22.10257 m**，末帧顶轴角 **178.79°** | 只在 [P392,P398) 达到倒扣角度，持续承重末段 **0 m**，末帧 **167.84°**，仍以 **16.75 m/s** 平移 |
| A P177 后旧门伤 | **9.95248 mm**，波动 **0 mm** | **9.93317 mm**，波动 **0 mm** |
| A 首顶载后的上扬 | 窗末最大 **+0.624 m/s**，P350，期间顶载连续 | 窗末最大 **+1.758 m/s**，P403。**[P409,P449)** 顶载已失且仍上扬，P409 为 **+1.632 m/s**，片尾前未恢复顶载 |

Matched1 的 [P409,P416) 与 [P429,P449) 有正壳体载荷。[P416,P429) 的顶载与壳体载荷均为零。该诊断依据两条已导出的载荷通道和窗末速度，轮端支撑及整车几何离地须用其他证据。两条 A 门伤都只在 P111–114 增长，前窗均有侧碰载荷。B 保持直立，B 门伤字段未导出。[峰值及力矩复核](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/traction-audit.md) · [字段导出](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-coupled/code/model.py#L69-L85)

## 评分口径与复跑

- 事件取正载窗，检查先侧碰、再绊轮、后顶载。核对双车车间峰值与冲量、A 载荷和 teacher 投影列，以及顶载占空、车级冲量和节点冲量。旧伤检查 P177 之后门伤波动和前窗侧碰载荷。永久顶框用同节点前窗载荷检查增长与回退。
- 倒扣承重末段要求相邻帧顶轴角均 ≥175°，且中间窗每子步均有顶载，沿用平面净位移 **17.088894 m** 的工程线。反弹读数逐项记录上扬、顶载脱离、后续再承力和壳体载荷。顶载中断与上扬按同一窗口核对。
- 尖峰筛查把各通道最大力与 Top1 相比，超过 **1.15 倍**的窗口列为诊断。该倍率沿用旧跨频峰差量级，用于标记本轮参考外的数值突变。轮墩峰值包含罚接触力及约束冲量除实际子步时长，现有通道无法分解两项。几何、画面及整体验收保留既有门禁。[倒扣定义](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-reframe/gate/check.py#L66) · [接触门禁](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/gates.md) · [合成峰值实现](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-coupled/code/layer128.cpp#L400-L415)

~~~sh
python3 -B research/2026-12-30-fusion/score.py \
  research/2026-12-30-contact/solver/top1/motion.npz
python3 -B research/2026-12-30-fusion/score.py \
  research/2026-12-30-contact/solver/matched1/motion.npz
~~~

脚本接收一个 480 帧、120 Hz Coupled 运动包，输出单个 JSON 对象。可用 --hz 给脱离求解档的运动包指定积分率，可用 --reference 更换尖峰参考。缺少占空、积分率或永久量时，JSON 记录缺证。成功读档时由 decision 区分 review、reject、incomplete，格式错误返回退出码 2。此次仅从归档评分。
