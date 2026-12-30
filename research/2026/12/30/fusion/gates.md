# Fusion 同四秒整合验收标准

**待验问题。** 以 Contact 的 [Top1 运动包](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/solver/top1/motion.npz)与[配置](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/solver/top1/solve.json)为物理父版，能否在同一条连续四秒候选上保住两车接触、翻滚与承重滑行，解决承力面和显示表面的冲突，并在原速主镜读出侧碰、绊轮、落顶压溃和滑移？本文件规定验收口径。Fusion 的候选结果待按此登记。七角色继续同四秒，由 A0 协调。L4 不作镜头返工前置。 [Contact 原门槛](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/gates.md) · [原轮总结](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/README.md)

## 继承四个对照的用途

| 对照 | 保留的证据 | 待解的限制 |
| --- | --- | --- |
| **Top／Top1，物理父版** | Top 相对 Near 只移动顶框切向反力的垂向力臂。四档首侧碰、首轮墩载、首顶载均为 **P109／P182／P339**，从 **P341** 连续倒扣承重至片尾，净位移 **22.10184–22.10257 m**，八轮刚性轮辋帧首净空成立。 | Top1 实际光栅化前可见上舱采样中心最低约 **−29.58 mm**。旧 16 节点见证在 Top 四档为 **−37.17 至 −36.56 mm**，旧胎面重建在 Top1 仍有 **44.72 mm** 入地及 **5.98 mm** 入墩。现用显示轮面的采样中心会经渲染侧形变归零，受力面与显示面尚未闭合，连续表面、帧间和实车材料均待验证。 [四档独立复核](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/traction-audit.md) · [Top 显示表面](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/top/surface.npy) · [实际渲染收据](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/top/render.json) |
| **Near，同输入运动对照** | 使用可见上舱点的近邻支承，四档首事件窗同 Top，连续承重净滑移 **22.10186–22.10259 m**。在指定上舱采样上，逐帧最低点与独立凸包高度吻合。 | 采样外壳和支承包络仍会一起穿地，最低约 **−29.58 mm**。严格对照用于查力臂更改前后的差异。Near／Hazard 共享解和相机，P196 的强色差只覆盖投影约 **1.6%**，表明短墩显著性、遮挡和真实支点须分别判断。 [Near 回归](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/near-rates.json) · [支承与扫描独立比较](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/signed.json) · [短墩可见性](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/visibility.md) |
| **Full，摄影与动作基准** | 保留湿路反射、水雾、两车身份及倒扣滑移。历史 F042–043 最能辨认短墩端面与前轮下缘，随后可见抬轮。 | 侧碰受击面与车顶残形未判清，历史摄影片的轮墩遮挡帧也不能充当 Top 的受力时刻。 [Full 原速](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-reframe/full/normal.mp4) · [上轮基准逐时码](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-retake/baseline.md) |
| **Focus，生成短墩对照** | Focus 来自 Near 的轨迹和机位，保留普通混凝土短块。历史盲审 B 在 **F038–040** 可辨端面，**F041–042** 遮断，**F043** 再见，随后抬轮。 | 绊阻面、侧碰和顶框残形仍不可判。Stripe 的高对比涂装在生成后变成长隔离带，属短墩形态否决。历史两批各 **0/4**，复用样片和匿名片目分母按原档保留。 [Focus 原速](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/focus/normal.mp4) · [第二批判词](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/blind2.md) · [封存后映射](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/key2.json) |

## 固定输入、版本与时钟

- 同一动作、两车身份、短墩几何、路面、四秒长度和 Top1 驾驶输入固定。登记同一候选的父运动包、约束内核、车辆与障碍几何、材质、摄影机、生成条件及最终媒体摘要。单对只改变一个可归因变量。只改相机时同轨迹，改物理时先与同输入 Top1／Near 比较，改生成条件时用同相机、同噪声、同首尾参考的同期空操作作对照。改驾驶、几何与机位同时发生的结果只提供组合证据。 [Contact 固定输入反例](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/traction-audit.md) · [Focus 涂装对照](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/sensitivity.json)
- **P 是零基 120 Hz 输出帧，姿态取窗首，载荷属于随后半开窗。** F 采用最终影片的实际显示时间戳。同零点且每五帧抽取一帧的 24 fps 引导才有 P=5F。保留原始帧映射、零点、原速、原帧序慢放及同步检查机位。同一候选的主镜连续 **4.000 秒**，变速、插帧、后贴与跨镜拼接无法作为补证。 [帧义与跨源时差](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-retake/physics.md) · [Contact 快慢片校验](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/pairs.json)

## 物理通过条件

| 项目 | 同一候选必须提供的证据 |
| --- | --- |
| **四档受力与轨迹回归** | 用固定配置复算 **4,800／9,600／19,200／38,400 Hz**。逐档记录侧碰、轮墩与顶载的起始窗、部件、法向、位姿反应、占空、冲量和极值。固定输入主对照复核 Top／Near 的 **P109／182／339**，时窗移动或改变驾驶输入的试验单列，不能用宽松的历史回归掩盖接触事件移位。保持车间反向作用、B 直立和原轮心工程界线。分别登记轮墩胎面罚力、约束冲量、窗内综合峰值，若历史档无法拆分则明确缺测，禁止把冲量除子步长的合成尖峰记作实车载荷。 [继承的数值检查](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-reframe/gate/check.py) · [Top 与 Matched 峰值口径](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/traction-audit.md) |
| **刚性与柔性表面** | 两车八轮的刚性轮辋、柔性胎面、蓝车承力顶框、同刻变形后显示上舱分别报世界坐标有符号间隙、最坏部件及最坏帧。用候选实际导出的坐标，验证路面、有限短墩和承重点，并对首载和最大重叠窗口补查子步或帧间。接触态允许有证据的弹塑性贴合。能独立复现的承力面与实际显示表面穿入均退回。采样中心、凸包、旧 16 节点、碰撞代理和连续显示表面分列。容差在看候选前按测量与复算误差冻结，覆盖或分辨率不够时记不可判。 [Contact 实体门槛](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/gates.md) · [原轮采样边界](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/README.md#为什么不能只看求解器) |
| **损伤与连续承重** | 顶框在有对应顶载后发生局部压缩，卸载后同部件残形能跟踪。车间接触点和法向与 A 左后门的车身局部形变锚点对应，无新增载荷时保持旧伤，复核基线 P177 后冻结。按旧口径逐档计算顶轴 **≥175°**、每子步有顶载的连续末段，净位移底线 **17.08889 m**。保住父版表现另沿用 Contact 返工筛选的 **0.10 m** 容许损失，对同频 Top 的约 **22.10 m** 逐档比较。列出改后净位移、起止窗及末态速度。 [门伤坐标复核](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/door.md) · [承重定义与父版数据](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/traction-audit.md) · [原轮滑移损失筛选](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/search.py#L22) |

几何修正要宣称进入动力学，必须回读实际施力点、方向、力矩与下一状态，并用同初态开关对照证明轨迹反馈。光栅化前只移动表面中心的结果可记显示几何改善，其物理反馈另验。双车、四档和对象间的缺证逐项记录。 [显示形变与受力的区别](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/README.md#为什么不能只看求解器)

## 可见性与最终原速判定

1. **先证实配准和可见性。** 从同一候选的运动与相机导出接触前后、首反应与末段的同步检查画面，记录侧碰相邻面、固定短墩端面、对应胎缘和轮心、顶框未压缩与受压轮廓及后续残形。控制端和最终画面要能在未参与拟合的帧定位同一部件，报告遮挡、相对时间和可见点残差。车体侧别沿车坐标定义，近侧画面前轮与实际承力轮分别登记。正时、错时和零干预用同一对象核对，若时移后未重投影，结论限于错位诊断。条纹、色差、目标行写入和局部像素差仅供定位。 [部件导出及其限制](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/parts.md) · [短墩遮挡复核](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/visibility.md)
2. **再审同一条最终成片。** A5 收匿名原速、同帧慢放及同步补证，先完整看原速并复述事件，再逐帧写证据。首错、最后可见分离、接触候选、最早明确反应、遮挡窗和残形都记帧／时码。首侧碰约 **0.88 s**、轮墩 **F035–045**、顶框与滑移 **F060–095** 是 24 fps 历史巡检窗，候选按实见时间记账。抽帧可以定位异常，实时原速观感在仅有抽帧时记不可判。补证机位的实体可见性单立一栏。 [Fusion 匿名审片预登记](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-fusion/criteria.md) · [Contact 审片方法](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/criteria.md)
3. **原速主镜须共同成立。** 湿路摄影与两车身份达到 Full 对照水平。可辨银车前角接近蓝车受击侧及接触后的反应。固定短墩形态达到 Focus 的端面可辨性，并能跟读同一胎缘绊阻、抬轮、起翻的顺序。能定位同一顶边或顶柱的首触、受压与后续残形，蓝车保持倒扣并相对固定地标持续滑移，银车直立脱离。仍在滑动的末帧符合四秒范围。火星、软影和反光只能辅助定位。任一关键动作靠物理曲线、插入另一机位或台词猜出，主镜记不可判。 [历史逐帧反例](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/blind2.md) · [项目联合验收](https://github.com/AAAAyano206/epic-scene-replication/blob/main/docs/08-后续研究方向.md#联合验收)

## 独立判决与封存

**同一候选需同时通过四档物理与几何、部件可见性与配准、最终原速主镜的独立审片。** 每项标 **通过／否决／不可判**。缺档、遮挡或不能关联到同一版本，记不可判并保留留在四秒的结论。物理最优片、摄影最好片和短墩最清楚片各留在自己的对照栏，合格秒数按实际通过的同一候选登记。

A1 独立复算物理与几何，A5 封存匿名判词和散列后再解盲，A6 核对父子版本、证据与拒绝记录，A0 依据冻结门槛裁定。记录所有提交、技败、内容失败、重试、耗时、完整分母和复用片，区分自动校验、独立模型审片与真人签收。只归档可公开的相对路径、媒体和摘要。范围限同一双车四秒，**跨模板待验证**。本镜头联合过门的判定与正式阶段放行各按其原有项目要求登记。 [原轮责任与门禁](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/gates.md#联合判决) · [项目阶段裁定](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-world/status.json)
