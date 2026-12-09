# 技术来源与数据使用

- **Google MediaPipe Hand Landmarker**：预训练手部检测、关键点与跟踪；本项目没有训练或宣称拥有该预训练模型。[官方文档](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker/python)。下载地址固定在 `tools/download_landmarker.py`，文件校验值同时保留。使用须遵循上游条款。
- **HaGRID**：训练拇指与V手形时使用所选公开手形/骨架，数据源与切分依据见训练记录。[官方仓库](https://github.com/hukenovs/hagrid)。本仓库不重发原始图片、标注包或完整派生样本。
- **Jester**：接触分类器使用选取的视频帧及进一步审核的接触标签；原动作类别不能直接当成逐帧接触真值。[官方数据页及研究许可](https://www.qualcomm.com/developer/software/jester-dataset)。不随仓库再分发原视频或逐帧素材；后续公开派生数据/商业使用需另行核查许可。
- **个人采集**：用于交互适配及开发检查。个人画面、骨架轨迹、逐帧审核素材不在发布包内；同会话验证不能代替跨人、跨会话独立测试。
- **NumPy、OpenCV、Pillow、Python/Tk**：数值推理、摄像头、图像和界面；训练归档使用PyTorch。这些依赖保留各自许可。

自训练轻量头与应用代码并不意味着整个视觉系统从零训练。课程说明应区分预训练感知、分类器训练、事件规则与系统集成。未选择统一覆盖所有数据、模型和依赖的许可证；需按上游许可和课程用途分别处理。
