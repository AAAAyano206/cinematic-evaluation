# Cushion 两车接触与倒扣位移独立复核

**Cushion 仍触发几何否决。** 4,800 Hz 档复现 A 右后胎面入地 **44.72 mm**、A 左前胎面入墩 **5.98 mm**、A 顶框低于路面 **38.02 mm**。逐车独立统计还得到 B 左前胎面最深入地 **0.372 mm**。A 车旧门伤在 P177 后保持 **9.952 mm**，连续倒扣承重段净位移 **22.10091 m**。[独立审计脚本](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/audit.py) · [Cushion 运动包](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-coupled/cushion/motion.npz) · [历史几何否决](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-coupled/evidence/contact-geometry.json)

## 4,800 Hz 基线实跑

数值为有符号间隙，单位 mm。负值为帧首采样点穿入，约零的轮墩值在 **0.0001 mm** 数值容差内。P 为从零计数的 120 Hz 物理输出帧。

| 车辆与车轮 | 胎面到水平路面，最小值及帧 | 胎面到有限短墩，最小值及帧 |
| --- | ---: | ---: |
| A 左前 | −0.064，P187 | **−5.980，P189** |
| A 右前 | −0.048，P044 | ≈0，P183 |
| A 左后 | −0.068，P187 | +242.270，P204 |
| A 右后 | **−44.720，P194** | ≈0，P196 |
| B 左前 | **−0.372，P237** | +1,478.109，P205 |
| B 右前 | −0.068，P241 | +477.220，P205 |
| B 左后 | −0.279，P234 | +1,523.537，P218 |
| B 右后 | −0.077，P225 | +525.506，P218 |

- **轮胎。** A 车在 P189 有 1 个离散输出帧出现胎面入墩。B 车四轮均未出现胎面入墩。路面负间隙窗口按车聚合，A 为 **[P000,P199)**，B 为 **[P090,P480)**。这两个窗口包含亚毫米的采样重叠，报告保留其量级。A 右后最大入地出现在 **1.6167 s**。胎面判据沿用该档的旧显示胎面，轮辋净空另由已有刚性检查确认。[刚性与柔性证据](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-coupled/audit/cushion-review.md)
- **顶框。** A 节点 **11** 在 **P343（2.8583 s）** 最低，为 **−38.017 mm**，世界坐标约 **(89.8122, −3.2704, −0.0380) m**。A 的最低节点为负的窗口是 **[P340,P480)**。B 的最低点为 **+1,258.180 mm**，在 P233 节点 14。
- **旧伤。** A 车门伤仅在 **P111–114** 增长，每次对应上一帧载荷窗的正侧碰载荷，P177 至 P479 波动 **0 mm**。A 顶框永久量在 **P342–349** 增长，每次均有同节点前窗受载，且未回退，末态峰值 **93.832 mm**。B 顶框永久量为零。B 门伤未导出，输出保留未判。
- **倒扣滑行。** 顶轴倾角至少 **175°** 且逐子步均有顶载的连续末段，从 **P341（2.8417 s）** 到最后保存的位姿 **P479**。A 平面净位移 **22.10091276 m**，折线里程 **22.10092287 m**，跨 **1.150 s** 的已存位姿。净位移超过现有 **17.08889 m** 工程线。B 的最大顶轴倾角 **3.835°**，没有倒扣末段。最后载荷窗延续至 4.000 s，位移计算止于 P479，未外推 P480。[旧承重定义](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-reframe/gate/check.py) · [本轮物理门禁](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/gates.md)

## 口径、复跑和验真

独立用 NumPy 重建两车帧首姿态、各自四轮轮心、每轮 **96×5** 个胎面点和各自 **16** 个顶框节点。胎面先施加归档显示模型的路面及路墩有限变形，再对 z=0 路面和有限斜短墩六个归一化面重算间隙。短墩值是采样点的最大面残差再取最小，正值在墩角附近只作面余量。顶框优先读同帧 surface，旧包若有 roof 时序则用上一窗末量还原。旧伤变化也以结束于该帧的上一载荷窗核对。[胎面见证几何](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-coupled/witness/witness.py) · [运动包出口和窗口字段](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-coupled/code/model.py)

~~~sh
python3 -B research/2026-12-30-contact/audit.py \
  research/2026-12-29-coupled/cushion/motion.npz
~~~

输入可为任一路径下采用 Coupled 字段布局的运动包。默认使用 Cushion 的轮胎和短墩几何以及已存 16 节点扫描。异几何包可用记录的墩角、平移和高度或显式参数，若扫描不同，用 --scan 指定。屋顶载荷占空所需的积分频率读运动包或同目录 solve.json，单独移动运动包时可传 --hz。缺匹配的时钟或同帧顶框证据会在 JSON 中明示。成功读取后由 JSON 的 decision 区分 reject、incomplete、review，退出码 2 表示无效输入。输出不写文件。

已将 Cushion 的三项全局几何最小值和帧／部件逐一对回原锁，数值差低于 **10⁻⁸ mm**。同族 9,600／19,200／38,400 Hz 三档均复算为几何否决，倒扣净位移范围 **22.10050–22.10091 m**。还读取了本轮 trial-control 和 trial-road 两个已存运动包，两者均返回合规 JSON 和几何否决。无效文件及无效时钟均返回 JSON 错误。本次覆盖的是帧首采样点和记录的窗口载荷，帧间、连续实体表面、采用其他胎面变形模型的渲染以及画面判词需用对应证据核验。[Retake 时钟配准](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-retake/physics.md)
