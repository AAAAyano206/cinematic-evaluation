# 四秒顶框标定的独立否决

逐题检查亲代关系、样本数、错误重算、最差题及命中退步、固定回归和共同祖先移植对照。任一半组失败就退回。

[四秒顶框标定的独立否决](https://github.com/AAAAyano206/epic-scene-replication/tree/main/research/2026-12-29-recursion)　第四代 25/32 题误差在 1 mm 内，固定回归 29/32。递归改进未获支持，P1 不放行。

执行 `python3 -B check/test_gate.py`。8 项标准库测试覆盖真实败例、合成正例、少算试题、删除强对照、亲代越级、重复、篡改和尾部退步。此处只复核算术，封存、抽题与程序输出另见主仓。

同一四秒模拟，开发 588 次物理调用，留出 448 次，分别用时 8.57、13.32 秒。A0 设计执行，程序自动返工，A5 独立复算，未训练视频模型。向新工况外推时，第四代平均误差 0.9372 mm，第一代 0.7181 mm。删掉候选库继承后两组均值更低。可重开条件为改变候选选择依据并事先封存新留出。跨模板待验证。

[开发记录](results/development.json) · [盲测](results/test.json) · [拒绝项](results/verification.json) · [预登记](https://github.com/AAAAyano206/epic-scene-replication/tree/main/research/2026-12-29-recursion/plan.md)
