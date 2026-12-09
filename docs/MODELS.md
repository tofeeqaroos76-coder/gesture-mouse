# 模型与事件层

MediaPipe Hand Landmarker 是外部预训练组件，输出21个关键点及估计的世界坐标，不是物理深度传感器。其权重通过官方地址下载，不随Git仓库上传。

| 本项目分类器 | 结构 | 文件 |
|---|---|---|
| 基础接触 | 72维局部距离 → 线性输出（73参数） | `app/learned_click/experiment-02/combined-linear/model.npz` |
| 二维接触修正 | 36 → 32 → 16 → 1 | `app/double_validation/contact-04/mlp-36/model.npz` |
| 二维+估计三维修正 | 72 → 32 → 16 → 1 | `app/double_validation/contact-04/mlp-72/model.npz` |
| 拇指手形 | 210维两两距离 → 64 → 32 → 1 | `app/thumb_scroll/experiment-01/model.npz` |
| V手形 | 210 → 48 → 16 → 1 | `app/v29_validation/models-02/v.npz` |
| 双手逐手接触 | 72 → 32 → 16 → 1 | `app/v29_validation/models-02/zoom.npz` |

非线性头使用ReLU隐藏层与Sigmoid输出。分类分数未校准为物理接触概率。
最终点击不是一帧分类直接触发：分类器提供接触证据，状态机负责稳定状态、按下/松开配对、连续捏住不连点、拖动与追踪中断释放。双击的真实系统效果由两次鼠标按下/松开及Windows设置共同决定。

六份权重共141097字节，运行加载器含SHA256核对；`docs/PACKAGE_MANIFEST.json`额外记录发布文件校验值。不会因缺失权重悄悄改用其他分类器。

2026-12-09更新只同步点击输出锁定及验证材料，不训练或替换上述模型。左键按住但尚未确认拖动时，`app/native_control.py`抑制指针移动；进入拖动后恢复。模型判断、事件配对和系统输出是三个不同层级，相关证据见[验证说明](VALIDATION.md)。
