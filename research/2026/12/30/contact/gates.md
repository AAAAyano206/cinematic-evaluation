# 同四秒接触返工验收标准

**待验问题。** 沿用 Cushion 的两车、短墩和四秒动作，候选能否在保住轮辋净空、旧伤和稳定倒扣滑行的同时，消除可复核的胎面和顶框穿入，并让独立审片者从同一条原速主镜跟读侧碰、绊轮、落顶压溃和滑行？本文件规定判据，尚未对 Contact 候选作判定。A0 汇总放行，L4 不作本轮前置。正式阶段沿用项目门禁。 [Cushion 预登记](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-coupled/plan.md) · [Retake 总结](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-retake/README.md) · [正式门禁](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-world/status.json)

## 上轮证据与边界

| 证据 | 已证实 | 仍然退回的原因 |
| --- | --- | --- |
| **Cushion 动力学与几何** | 4,800、9,600、19,200、38,400 Hz 四档保持刚性轮辋帧首净空、A 车门旧伤冻结及 **22.10050–22.10091 m** 倒扣承重净位移。仅关闭顶框屈服的同初态对照在顶载后出现姿态分离，支持模型内的运动反馈。 | 柔性胎面 A 左前 P189 入墩约 **5.98 mm**，A 右后 P194 入地约 **44.72 mm**，顶框 P343 低于路面约 **37.14–38.02 mm**。更硬的地面设置可减小重叠，却曾让稳定滑行掉到工程下限以下。载荷和变形材料缺实车标定。 [四档独立复核](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-coupled/audit/cushion-review.md) · [屈服对照](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-coupled/evidence/roof-return.json) · [Landing 拒绝](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-coupled/evidence/landing.json) |
| **生成控制与配准** | Retake 复算了 Cushion 物理记录与 Full 帧时钟，以及 Pressure 的实际轮心和顶框投影。 | Full 清楚的轮墩遮挡 **F042** 比 Cushion 首轮墩载 **P182** 晚约 **233 ms**。两者是不同观测，差值只用于定位。历史轮心和顶框首组锚点又分别晚于本身首载约 **108 ms** 和 **50 ms**。正时与错时局部写入及像素差不能确认同一构件被正确控制。 [Retake 配准复算](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-retake/physics.md) |
| **最终画面** | Full 保留湿路摄影、两车身份、翻滚及连续倒扣滑移。Retake 的 Arc 使近地过渡更容易追踪。 | Coupled 第四批 **0/4**，Retake 两批各 **0/4**，两批重复一个样片。侧碰面受遮挡，独立短墩与胎面作用点难持续辨认，顶框首触、局部受压和残形未共同可见。部分报告只有静音抽帧和逐帧证据，不能据此补记实时原速观感或真人签收。 [Coupled 匿名判词](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-coupled/review/blind4.md) · [Retake 第一批](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-retake/blind1.md) · [第二批](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-retake/blind2.md) |

## 一、冻结对照和证据时钟

- 以 **Cushion** 为物理父版，**Full** 为摄影参照，Retake 中同轨迹机位和原有空操作用作对应环节的诊断。每对明示唯一主要变量。证实物理反馈用同初态、同驾驶、同地形、同输出规则的开关对照。证实生成控制用同期无干预／正时配对，固定相机、视频条件、起止外观、提示、模型、种子与初始噪声。若用错时对照归因，须按偏移时刻重新投影同一部件并说明遮挡，固定屏幕坐标的错时版本只作诊断。 [Coupled 单变量设计](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-coupled/plan.md) · [Retake 错时记录](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-retake/README.md#第六轮--顶框局部干预和错时对照)
- 主镜是同一段连续 **4.000 秒**。记录资产、求解配置、运动包、相机、条件图、模型输入与最终输出的版本和 SHA-256，保留原速、同帧慢放、同步检查机位及失败片。禁止用拼镜、插帧、变速或后贴掩盖接触。物理零基 P 帧是 120 Hz 的帧首状态，载荷属于随后区间 `[P/120,(P+1)/120)`。仅在零点一致且从 120 Hz 均匀采到 24 fps 时，Fⱼ 对应 P₅ⱼ。其余版本按实际显示时间戳对齐。旧帧号是复查入口，候选以实测事件位置记录。 [时码和窗义](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-retake/physics.md#时钟和对照帧) · [共用实验标准](https://github.com/AAAAyano206/epic-scene-replication/blob/main/docs/03-实验设计与验收标准.md)

## 二、物理与共享几何

| 检查 | 通过所需证据 | 否决或不可判 |
| --- | --- | --- |
| **四档回归及受力顺序** | 同配置复算 **4,800／9,600／19,200／38,400 Hz**。四档记录接触点及部件、法向、峰值、冲量、占空和姿态响应，保留先侧碰、再绊轮、后顶载的因果。沿用 Register／Reframe 已登记的跨频、载荷/冲量一致性和轮心工程界线，列各档与最坏配对。 [继承检查](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-reframe/gate/check.py) · [四档复核口径](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-coupled/audit/cushion-review.md) | 任一档丢失或反转主要事件，或出现重复施力、硬冲量异常、支撑中断、数值退步触发冻结阈值。仅前三档或历史运动闸门 `failed=[]` 记为部分证据。 |
| **同一接触面与可见表面** | 对两车八轮分别查刚性轮辋与柔性胎面，对变形后顶框查接地面。用同一时刻及世界坐标比较实际接触代理、未变形和显示变形表面，轮墩用有限墩体。逐帧记录有符号间隙、最坏帧/部件，并在首载、最深候选和卸载窗口补查子步或帧间。允许有支撑的贴合与弹塑性变形。量测容差依几何分辨率与复算差异预先记账。 [实体否决](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-coupled/evidence/contact-geometry.json) · [轮辋闸门](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-coupled/audit/combined.py) | 任一档存在可复核的刚性轮辋穿入、可见胎面入地/入墩或变形后顶框穿地。帧间或未采表面若覆盖不足，记录不可判。内核罚接触的支撑量、轮辋净空和渲染表面各自记录。 |
| **受载压溃、旧伤和滑行** | 顶载前无新增顶压残形，受载后对应节点发生弹性/塑性变化，卸载保留局部残形。无新增同部位载荷时 A 门伤在车身坐标中保持，复核原基准的 P177 后冻结区段。B 持续直立。按原口径逐档计算连续倒扣末段，顶轴 **≥175°**、逐子步有顶载且净位移 **≥17.08889 m**。另列 Cushion 约 **22.10 m** 的相对变化及末态速度。 [承重定义](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-reframe/gate/check.py) · [Cushion 余损和净滑移](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-coupled/audit/cushion-review.md) | 先变形后受力、无新载荷增伤、部件脱离后仍跟错对象、B 翻倒、漂浮、二次翻起或低于工程下限。末帧仍滑行符合四秒动作设定。材料真实性保留单独未标定状态。 |

## 三、同机位配准与生成控制

- **配准通过。** 主镜和检查机位由同一运动包及同一时钟导出。给出短墩两端面、A 四轮轮心及可见胎缘、侧碰相邻面和同名顶框构件的部件标识、可见性、深度、未压缩及受载轮廓叠图。至少覆盖接触前、首反应及后续残形，在独立于拟合的帧上记录时差、可见点残差及不可见原因。历史轮心位移输入不能替代胎面和墩端面。承重点被挡时可用同步独立机位验证几何，主镜的原速读感仍单列。 [控制输入及欠覆盖](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-retake/physics.md#投影与可用范围) · [原项目结构与像素要求](https://github.com/AAAAyano206/epic-scene-replication/blob/main/docs/08-后续研究方向.md#联合验收)
- **控制验因。** 若要声称某个控制带来改善，用同期配对显示同一部件在正确事件窗发生可追踪变化，并检查前缀、非目标区域、时移与遮挡。只有控制写入次数、局部像素差或引导图命中，记为技术执行。轨迹正确但生成物体未锁定、控制错落到别的部件，或未参与拟合的证据只剩遮挡，退回配准。 [Retake 正时和错时反例](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-retake/README.md#第六轮--顶框局部干预和错时对照) · [Coupled 定位反例](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-coupled/review/pressure-local.json)

## 四、最终四秒画面与独立判定

A5 收匿名编号、完整原速、同帧慢放及同步补证机位。**先看原速、独立复述事件，再看慢放定位首帧。** 逐项标记 **通过／否决／不可判**，记最后清楚的分离帧、接触或近地候选、最早明确反应、遮挡窗及可追踪残形。抽帧审片须注明覆盖，实时观感无法判断时保留不可判。冻结盲评和散列后解盲，再查同一事件范围的相对退步。 [本轮匿名预登记](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/criteria.md) · [Retake 匿名预登记](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-retake/criteria.md)

| 项目 | 原速主镜必须读出的证据 |
| --- | --- |
| **全片摄影和身份** | 湿路、车身反射、玻璃、轮速与水雾同处一套摄影空间。A 蓝车与 B 银车身份连续，B 直立脱离。无增车、瞬移、明显互穿、非预期切镜或关键遮挡。可见座舱按驾驶员、方向盘、驾驶席和中控相对位置检查。 |
| **侧碰** | 以 0.88 秒附近为起查窗，连续读出银车前角、蓝车受击侧与随后运动反应。车体投影重叠只作定位。受击对象或关键相邻面一直看不清，记不可判。 |
| **绊轮** | 以 24 fps 的 **F035–045** 为起查窗，辨出同一独立短墩端面、可见轮胎接近及绊阻，继而轮心抬升和车身起翻。短墩变长条或随车移动、先翻后绊、轮组错位、只看见遮挡而无可辨因果，均无法通过。旧物理左前胎面穿入、画面近侧前轮与实际承力轮的身份分别核对。 |
| **落顶、压溃与长滑** | 从 **F060–095** 对同一地标追踪车顶首触、局部受压、后续同部位残形和倒扣滑行。火花、软影、倒影与水雾仅作线索。可见顶框贴近同一路面、四轮离地、蓝车持续相对地标移动且银车保持直立。四秒结束时仍滑行可通过。 |

## 联合判决

**同一候选的物理与共享几何、配准、原速主镜和独立审片全部过门，才算本轮双车四秒联合通过。** 任一关键项否决、不可判或缺证据，保留四秒并回到首个断点。仿真通过只记物理通过，正交见证只补其可见项，生成回执只记技术完成。禁止取不同候选的最好特征合成一条通过记录。若只有轮端或顶框单项改善，写明范围并保留失败片和可比对照。旧自动检查和独立模型审片的结论分别登记，真人与用户验收以实际证据为准。未做独立模板检验时写 **跨模板待验证**。本轮两车短墩合格也只覆盖该动作，正式 P8 的双索、金库及相邻镜界仍按原门禁处理。 [项目联合验收](https://github.com/AAAAyano206/epic-scene-replication/blob/main/docs/08-后续研究方向.md#联合验收) · [正式阶段独立复核](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-refit/verification/stages.md)

每个候选最少登记父版与唯一变量、运动包/相机/输出摘要、四档结果、三个接触的首帧时码、同帧对照、盲审判词、失败和重试、合格秒数及各复核者类型。A1 对接物理复算，A5 封存独立判词，A6 核对出处与版本，A0 记录联合决策。 [七角色与四秒分工](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-retake/journey.md#rsi-与七角色回归)
