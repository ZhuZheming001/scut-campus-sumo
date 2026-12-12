# 第三食堂入口与天桥步行路径比较

华南理工大学大学城校区 · 朱柘名、赵粟 · 2026 年 12 月

这里保存一项总平面设计实验。研究生宿舍二期按满住情景接入校园，第三食堂分别从地面、斜坡二层或东侧步道接入。研究问题是，增开一条路会让谁少走路，能否同时降低坡底和邻口在午餐高峰的通过量？

**先看结果**　下载 [compare.html](compare.html) 后在本地浏览器打开。无需网络或安装依赖。可切换两组需求、三种三饭分配概率、道路长度和五分钟时段。它读的是实跑的汇总值，不是实时计算。原模型的 [线上回放](https://huayuan.zheming.cloud/twin) 是历史样本，未替换为这批情景。

![补绘未来校区](maps/future.png)

橙色表示估算建筑轮廓及新增路径。底图由小组基于 [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright) 补绘。规划图仅作为几何与功能依据。所有人均为仿真个体，数据不包含实测个人轨迹。

## 运行记录

[第一组原网 SUMO 控制台输出](rep01/console.txt) 与 [第二组原网 SUMO 控制台输出](rep02/console.txt) 来自原网复核。已省略含本机绝对路径的加载行。实际运行时长和吞吐量取决于电脑，复现实验时只对比行程与计数。其余情景均保留了 SUMO 的 XML 输出。在本目录中可执行 python3 verify.py 检查数据与代码。

## 1　对照与主要发现

A 为接入前，B 同时改变人口、路网和就餐目的地。A 与 B 只能说明组合变化。C 在 B 上增加二层侧接，D 在 B 上另加东侧步道。C 与 D 各自对 B 做同人、同起终点、同出发时刻、同步速的配对实验。两个候选方案同时开放待实跑。

下表来自 [第一组](rep01/metrics.csv) 的模拟周一。B、C、D 对每趟食堂步行行程以 40% 的概率分配三饭，实际都是 6,238 趟。路口数值为 11:30 至 13:00 各点最高五分钟的通过人次，两个路口不得相加。

|方案|午餐步行趟数|坡底 I109|邻口 I048|东岔 I028|平均秒数|
|---|---:|---:|---:|---:|---:|
|A 原网|12,367|3,419|981|944|478.849|
|B 地面入口|15,630|4,004|3,867|2,520|428.245|
|C 二层侧接|15,630|4,004|3,867|2,520|425.524|
|D 东侧步道|15,630|4,004|2,156|2,520|427.997|

- C 中 546 趟绕开坡底和邻口。使用者平均少走 96.36 米，节省 77.89 秒，全体平均节省 2.721 秒。它们最晚 11:57 出发，I109 午间累计人次由 7,117 降到 6,571，12:15 至 12:20 的峰值没有改变。
- D 中 3,308 趟使用东侧步道。使用者平均只少走 0.4 米。把该边的有效长度从 83.55 米改到 84.55 米，选择量变为零，邻口峰值回到 3,867。1 米是扰动测试，不代表现场测量精度。
- [第二组](rep02/metrics.csv) 中 C 有 561 趟使用侧路，平均省 77.19 秒，坡底仍为 4,113。D 的步道选择量在加长 1 米后从 3,322 降为零。
- 建议优先现场核对斜坡标高、坡度、门前净宽和无障碍衔接。东侧走法需实走并记录转弯、遮阳和停等。两处路口需分向同步计数，另测排队长度和人车冲突。

## 2　怎么复算

建议使用 Python 3.11 以上、SUMO 1.28.0。在仓库根目录运行以下命令。脚本仅使用 Python 标准库和 SUMO 命令行，串行运行。不会改原网或下载数据。

```bash
cd studies/third-canteen-2026
sumo --version
python3 reproduce.py
```

脚本自动识别仓库根目录的 scut_campus_ped.net.xml。若只下载了本目录，仍可复算未来 30 组结果，A 用存档。需要原网时将环境变量 S 设为仓库绝对路径。所有临时文件写入被忽略的 runs 目录，可重新运行。不要同时启动两份。最终逐行核对 metrics、paired、robustness 和每个 flow。完整仓库模式下，两组各 16 个情景均已复算一致。

单独查看第一组 C 的实际输入可以运行下面的命令。原始网络 B、C、D 共用，候选通路由 Python 的路径生成过程启用，故须使用各自的路线文件。

```bash
sumo -n model/combined.net.xml -r rep01/C40/walk.rou.xml.gz --begin 41400 \
  --seed 20261116 --pedestrian.model nonInteracting --no-step-log \
  --tripinfo-output /tmp/third-canteen-info.xml.gz --personroute-output /tmp/third-canteen-track.xml.gz \
  --vehroute-output /tmp/third-canteen-veh.xml --vehroute-output.exit-times --precision 3
```

## 3　数据和方法

- 基线源自本仓库 1c318f0 的 18,700 人 × 14 天 × 2 组。28 个历史模拟日和网络摘要已校验，5,216,457 个任务。取 20 个工作日样本的 12:15–12:20，I109 全部通过记录中约 67.5% 为步行去一、二饭。历史总量不能直接与本研究子样本比较。
- 取 2026-11-16 同一模拟周一的两组需求，种子分别为 20261116、20261117。筛选 11:30 ≤ 出发时刻 < 13:00、lunch_canteen、walk、原目的地 B031/B032。排除骑行、取外卖、返程及 staff_lunch。A 逐趟复跑时间与存档完全相同，分别为 12,367 和 12,339 趟。
- 二期 2,324 间按每间 2 人满住，假设新增 4,648 人，设计总人口 23,348。固定抽样种子 4650，从原 E 区 6,000 个模型人中无放回抽取匹配日程，保留时刻和速度。仅把从 E1–E3 出发的对应行程移到二期六个代理起点，其他同学按原日程在教学楼、运动场等地出发。新增午餐步行 3,263 / 3,307 趟，其中从二期直接出发 245 / 259 趟。并未重跑 23,348 人全天。
- 三饭分配在既有食堂步行子样本内按行程编号固定散列，20%、40%、60% 是概率假设。保留原起终点的旧行程沿用原路。改变端点的行程以 Dijkstra 累加可步行边长度，选择最短可用入口路线。SUMO 按给定路径和速度推进。A 与 B 使用不同路网，B/C/D 使用同一合并网络与同一需求摘要。时间包含走到统一食堂内部代理点所用时间。
- 从 personroute 的相邻边共享节点及前一条边 exitTimes 推得通过时刻。按自然钟每 300 秒分箱，统计 11:30–13:00，步行耗时则跟踪至完成。分箱起点改变会改变峰值。人次是通过事件，绝非人数密度。nonInteracting 不模拟行人推挤或排队，不可据此判定通行能力。
- 每组原网一次、B/C/D × 3 个概率、D 有效长度 −5、+1、+5、+15 米、C 有效长度 +10、+25 米，共 16 次。扰动只改变指定 lane 的长度和相应选路代价，不改变平面形状。0.082% 是两组历史 14 天总任务量的相对差，不能套给单点峰值或步行时间。本研究只有两个需求样本，不作显著性推断。

## 4　地图、配置及文件

|路径|说明|
|---|---|
|[model](model)|WGS84 的 plan.geojson 与 plan-overlay.osm、局部米制 geometry.json、SUMO 增量节点、边、合并网及长度扰动网。OSM 仅是方案覆盖层，禁止上传公共地图。|
|[maps](maps)|可编辑 SVG 和 PNG，old 为现状，future 为未来，B、C、D 为各入口。CD 仅作两个位置索引。|
|[history](history)|28 个历史模拟日基线、校验摘要、分时读数和工作日诊断。|
|[rep01](rep01) 与 [rep02](rep02)|输入、统计、逐趟差值、情景目录。每个情景含 flow、edge、journeys、SUMO 行程输入和两种 XML 输出。XML 已移除生成环境注释并压缩。|
|[pipeline](pipeline)|测绘、原始存档提取、生成路线、仿真、汇总、绘图及交互页源码。reproduce.py 可跳过大体量私有原始存档。|

总图按 1787 × 1212 像素局部量点。以可辨识建筑中心作控制点，survey.py 分区做相似变换并反转纵轴，land.py 人工平移校正后得到米制节点。以网络 UTM 49N 和 netOffset 反算经纬度。西栋、东栋和宿舍六处体量为估计轮廓，控制点残差 RMS 分别约 13.4、31.8 米，不等于某条步道的实测误差。主要接点为 I109、I048、I028。侧接边为 sideOpen、access2，东侧为 eastWalk，坡道视作连续道路，新增宽度字段为技术占位。

原项目 study_config.json 的 meals.lunch.canteen 仍为 0.7，canteen_windows.lunch 为 11:30–13:00。第三食堂分配概率的分母是已选食堂的步行者。原 src/build_demand.py 把一饭、二饭以及 E1–E3 的选择写在生成器内，attraction_weights 没有第三食堂开关。本次用独立脚本在行程层操作，未改动原配置。若做全天版，需要新增二期单独的人口与住所分配，联动 design_population、sample_population、population、build_demand.py 的规模校验、目的地列表、building_access.json 和点位校验。全天版待实跑。

需要从完整存档重建时，令 S 指向仓库根目录，R 指向含 rep01/day_01.tar.gz 等 28 包的本地备份目录，另备 NumPy、netconvert 与 Node sharp。进入 pipeline 后创建 inputs、build，依次运行 baseline.py、detailed.py、rerun.py、land.py、trial.py、robust.py、second.py。绘图依次运行 maps.py 和 node maps.cjs。仅刷新交互页时从本目录运行 python3 pipeline/compare.py。Mac 的 env.sh 仅作为此次环境示例。

## 5　资料依据

- [一站式中心设计总平面](https://ghzyj.gz.gov.cn/attachment/7/7784/7784180/10181207.pdf) 与 [工程规划许可](https://ghzyj.gz.gov.cn/attachment/7/7828/7828943/10304351.pdf)
- [宿舍二期批后公布](https://ghzyj.gz.gov.cn/ywpd/cxgh/ghxkgsgb/phgbnew/gbt/content/post_10553283.html) 与 [华工开工公告](https://xxgk.scut.edu.cn/2025/1201/c96a48541/page.htm)
- [Krajzewicz 等，2002，SUMO 原始论文](https://elib.dlr.de/6661/)、[Alvarez Lopez 等，2018，ITSC](https://doi.org/10.1109/ITSC.2018.8569938)、[SUMO 行人模型说明](https://sumo.dlr.de/docs/Simulation/Pedestrians.html)
