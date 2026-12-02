# 二维器械轨迹跟踪中的 RCM 约束与平滑正则化

这是《最优化方法》课程论文的可复现实验代码。项目使用二维、三自由度的刚性器械运动学模型，比较轨迹跟踪、有限 RCM 惩罚、显式 RCM 约束和 RCM 约束加平滑正则化四种方法。

项目面向数值分析与课程实验，不代表具体手术机器人或临床系统，也不包含真实患者数据。

## 项目内容

| 路径 | 说明 |
|---|---|
| `rcm_sim/model.py` | 几何模型、目标函数、解析梯度和约束 |
| `rcm_sim/experiments.py` | 场景生成、四种方法和逐步 SLSQP 求解 |
| `run_experiments.py` | 实验入口、结果导出、完整性检查和图表生成 |
| `tests/` | 模型、导数、约束和结果检查 |
| `docs/` | 模型与实验设计说明 |
| `results/` | 轻量汇总结果和验证记录 |
| `config.json` | 默认实验参数 |

如果需要查看完整离线可视化结果，请在本地运行实验生成 `results/report.html`；该页面读取实验记录，不会在浏览器中重新求解。

## 环境安装

项目使用 Python 3.12 或更新版本。建议创建虚拟环境后安装锁定依赖：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
```

## 重新运行

## 运行实验

```powershell
.\.venv\Scripts\python.exe run_experiments.py
.\.venv\Scripts\python.exe -m pytest -q
```

完整运行包含 4 个场景、4 种方法、5 个噪声种子重复实验和两类权重扫描。默认配置共生成 43 组轨迹，每组包含 200 次逐步优化。

```powershell
.\.venv\Scripts\python.exe run_experiments.py
```

运行测试：

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

快速运行主实验：

```powershell
.\.venv\Scripts\python.exe run_experiments.py --quick --output results_quick
```

使用另一份配置进行实验：

```powershell
.\.venv\Scripts\python.exe run_experiments.py --config config.json --output results_custom
```

在另一台安装了Python 3.12或更新版本的电脑上：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe run_experiments.py
```

依赖锁文件记录本机实际安装版本；`.venv` 是本机环境，不应直接复制到另一台电脑。常用参数说明见模型文档。

## 四种方法

- 仅跟踪：有位置、速度及有效器械段限制，无RCM要求。它用来展示忽略切口会怎样，不是与RCM方法具有相同可行集的公平精度排名。
- RCM惩罚法：对切口偏移加二次惩罚，有限权重允许残差。
- RCM显式约束：使用等式条件约束器械轴线通过切口。
- RCM约束加平滑：在相同显式约束上增加相邻运动增量变化的惩罚。

四方法共用初始姿态、观测序列、采样时间、位置和速度限制、迭代上限、停止容差及基础运动增量权重。仅平滑方法加入平滑项。

## 可复现性与结果边界

项目用于分析几何RCM约束、有限惩罚权重和平滑正则化之间的关系。所有目标和观测都是明确生成的合成数据。能够据此讨论当前模型中的数值行为。

模型不包含具体串联机械臂、关节力矩、组织变形、碰撞、接触力、相机成像或真实患者。因此不能据此推断商业机械臂可执行性、组织受力或临床效果。显示的虚拟平台转角和两轴平移不应称为某款真实机器人的关节。

完整非线性问题通过SLSQP求局部数值解。每步局部求解不等于全局轨迹最优；检查的离散约束也不等于连续时间保证。

默认参数、随机种子和依赖版本会写入结果目录中的 `metadata.json`。程序还会记录源文件哈希、求解失败、约束违反和验证结果。

实验数据是明确生成的合成轨迹与合成定位噪声。结果可用于讨论当前二维模型中的 RCM 约束、罚函数权重和平滑正则化取舍，不能据此推断真实机械臂可执行性、组织受力或临床效果。逐步 SLSQP 求得的是局部数值解，离散约束检查也不等同于连续时间约束证明。

## 与课程论文的关系

本项目用于复现课程论文《二维器械轨迹跟踪中的 RCM 约束与平滑正则化分析》中的模型、实验和结果。论文正文中的数值应与本项目生成的结果文件保持一致。

参考资料与本项目原创实现的关系见 `docs/参考资料.md`。本项目没有声称复现参考论文的完整机器人或控制器。
