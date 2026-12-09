# 训练来源归档（不是开箱即跑的数据包）

本目录保留最终分类器相关训练源代码，供检查数据组织、结构、损失、优化器与选模。数据未公开，因此本仓库支持部署与合成测试，不承诺克隆后直接重训出全部权重。

| 训练源 | 对应结果 | 原训练设置 |
|---|---|---|
| `learned_click/train.py` | 基础接触线性头（也记录MLP对照） | protocol=2，seed42，300轮，AdamW，源/类别均衡BCE，验证选模 |
| `double_validation/train_contact.py` | 36维/72维修正头 | `--out contact-04 --hard-gaps`，seed42，400轮，均衡BCE，验证选模 |
| `thumb_scroll/train.py` | 拇指头 | seed42，具体训练/选模设置见源代码和聚合报告 |
| `train_v29.py` | V形与双手逐手接触 | seed42，300轮，来源/类别加权BCE；没有独立跨人测试 |

原数据层包含：公开数据筛选/关键点缓存、逐帧人工审核标签、个人 `numeric.jsonl`、会话/动作块信息。代码保留当时相对路径和数据选择逻辑；归档目录的位置不是原执行目录。重训必须另外取得有权使用的输入，按原项目相对布局恢复，并将输出设置为新目录，不能覆盖现有发布权重。

特征定义在仓库 `app/learned_click/features.py` 和 `app/thumb_scroll/features.py`。聚合损失及验证报告在 `research/reports/training/`；不包含逐帧预测、个人图片和骨架。`docs/SOURCE_MANIFEST.json`保存打包前源文件哈希，发布适配后的哈希见 `docs/PACKAGE_MANIFEST.json`。基础训练代码仅将一个无关的实验元数据字段改为中性的 `external_classifier_weights`，不改训练计算。

数据划分须如实理解：接触修正的个人部分使用同会话动作周期划分，长按和拖动块不用于该修正头拟合；V/缩放使用部分人工审核帧拟合，其余同会话块做开发检查。公共数据划分、个人开发验证、最终实时任务的评价不是同一种指标，不混报。
