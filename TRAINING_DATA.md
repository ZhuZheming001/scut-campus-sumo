# 两周活动流训练数据

本轮目标：两个独立种子，各18700个固定身份，连续14个不同日期（2026-11-16至29日）。按日运行、逐日验证和备份，原住址、私家自行车身份与停放场所跨日延续；第二周重新分配每周两晚课，日常行为独立随机，不复制七日输出。

SUMO 1.28.0。生产行人模式为 `nonInteracting`，保留实际路网上的路线、步行速度、原生自行车、串行人员活动链和校门等待。路线按有限绕行、个人天桥偏好和计划负载随机选择。用餐的排队为到达时刻相关的经验曲线，不是已测量的服务能力。路宽、物理避让、建筑容量和排队参数尚未实测；不能把输出称为真实校园测量或已校准的拥堵预测。

## 文件

每个日包包含：

- `study_config.json`：日期、种子、模型选择和前一天私家自行车停放状态。
- `output/activity_plan.json`：全体身份、活动计划、课程和用餐选择。
- `output/run_01/training_points_5min.csv.gz`：全人口、所有采集点、连续补零的5分钟时序；日期、星期、分钟、坐标、到达/离开/经过、桶末在场人数。`synthetic=1`。
- `point_events.csv.gz` 与 `junction_events.csv.gz`：原生1秒FCD逐帧提取的全人口事件，可重新汇总到其他时间粒度。点事件不是原始物联网传感器读数。
- `journey_ledger.csv.gz`：实际旅程的起讫、长度、群体和交通方式。
- `tripinfo.xml.gz`、`person_routes.xml.gz`：SUMO实际阶段记录。
- `trajectories.xml.gz`、`replay_data.json.gz`：固定300人抽样回放，坐标最多每10秒或换边时保存。全体FCD逐秒流式处理后不保存巨大XML，完整采集点事件仍保留。
- `run_report.json`、`validation_details.json`：完成率、行程重叠、课程迟到、用餐窗口等校验。只有通过校验的日期才进入下一日和最终备份确认。

出校期间和通勤者在校外的时段不计入校内点位在场人数。经纬度8位为数值输出精度，不代表0.1米实测准确度。

## 明天的训练顺序

先比较按星期/时刻的历史均值与持续值，再做小型GRU和LSTM。按日期顺序分训练/验证/测试，归一化只在训练集拟合，禁止随机打散窗口造成泄漏；第二组种子用于检查模型是否只适应一组随机轨迹。可先用前10天训练、2天验证、2天测试，再审视样本是否足够。合成数据适合打通管线，最终需要真实计数验证与校准，不能用同一规则生成的数据证明真实预测精度。

## 备份与关机

`src/run_days.py` 逐日生成压缩包和SHA-256清单。Mac端 `src/backup_campaign.py` 下载并逐包核验，确认14天均通过且每天计划不重复，再执行该仿真服务器 `shutdown -h +1`。不操作华园问问App服务器，不删除云盘或释放实例。SSH关机是否停止计费取决于云平台。

## Linux运行环境复现

生产测试使用隔离安装的SUMO1.28，保留系统自带1.18。Ubuntu24.04可在工程目录中安装：

```sh
TWIN_RUNTIME="$PWD/.local/runtime"
python3 -m pip install --target "$TWIN_RUNTIME" eclipse-sumo==1.28.0 traci==1.28.0
export PYTHONPATH="$TWIN_RUNTIME"
export SUMO_HOME="$TWIN_RUNTIME/sumo"
export PATH="$SUMO_HOME/bin:$PATH"
sumo --version
```

安装方式参考[SUMO官方说明](https://eclipse.dev/sumo/docs/Downloads.html)。GUI本身只需Python标准库：`python3 launch_gui.py --study /path/to/twin-14d-preview`；完整回放目录包含data.js和按日加载的days文件夹，两者需要一起保留。
