# R112 · 固定相机的机坪车身点位复算

[主仓观测、输入和逐点结果](https://github.com/AAAAyano206/epic-scene-replication/tree/main/research/2026-12-28-rig112/landmarks)

给定 R110 固定相机，在 R111 G 的左侧三图中拿掉一个角的二维读点，用其余两角定位，再投到目标角。03 的左前轮心、前门把手、B 柱上端分别偏 **38.9、29.6、34.6 原图像素**。固定相机计算的偏差涉及车身多个位置。三次目标计算都沿用先前的相机设计，未重新拟合。目标角参与过旧版生成，属于本次计算留点。

`check-landmarks.py` 验证六个输入散列和尺寸，检查点位坐标，复算相机自检、每点位移及 ±3 px 的读点扰动敏感性。胎底和外镜尖跟随视角移动，在输出中标注为 `view_dependent`。01、05 轮心被遮挡，06 右侧轮面只有单角可用。误差由输入点位、相机参数及同角生成画面共同决定，不能唯一反推三维结构或成因。

Python 3.12、NumPy 2.5.5、Pillow 13.0.0。将两个仓库相邻检出，从专项仓根目录运行以下命令，输出路径可替换。

```bash
python r112/check-landmarks.py ../epic-scene-replication r112-local.json
```
