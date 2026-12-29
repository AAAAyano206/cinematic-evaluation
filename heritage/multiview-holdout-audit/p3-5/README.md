# P3.5 · 三机同步

[主仓四秒原速、五倍慢放和逐帧数据](https://github.com/AAAAyano206/epic-scene-replication/tree/main/research/2026-12-28-vector/p3-5) · [运行环境与完整工程](https://github.com/AAAAyano206/epic-scene-replication/tree/main/research/2026-12-28-vector)

此处归档本专项对应的程序、解码实测和六个时刻。复现请在主仓对应位置使用同版脚本与机坪资产。此案例只验证单车在同侧机位的运动，未测跨车型与跨场地迁移。

![四秒时序](strip.jpg)

## P3.6 追加复验

五路前轮、三路后轮在 480 个时刻上的最大累计相位极差为 0.123° 和 0.122°。详见 [结果](cross.json) 和[主仓成片](https://github.com/AAAAyano206/epic-scene-replication/tree/main/research/2026-12-28-vector/p3-6)。本仓的 cross.py 放到主仓该轮 engine 目录重跑，依赖所列影片与投影日志。
