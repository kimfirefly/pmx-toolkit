# pmx-toolkit（中文说明）

一个零第三方运行时依赖的纯 Python PMX 容器解析与几何测量工具包，支持确定性截面求交、边界闭环提取、弧长重采样、骨骼/材质归一化摘要与稳健的曲线汇总。

- **零第三方运行时依赖**：仅使用 Python 标准库（`struct`、`math`、`json`、`bisect`、`dataclasses` 等）。
- **只读且不带资产**：不修改、不导出模型；仓库内**不含**任何 `.pmx` 模型文件、贴图或真实模型派生数据。
- **纯 Python 数据结构**：顶点坐标、三角面与截面线段均以普通 list/tuple 表示，无需 NumPy。

## 功能特性

- **PMX 2.0/2.1 二进制解析（文件头到骨骼段）**
  - 校验 magic `PMX `、头长度字节（`8`）、文本编码标志（UTF-16-LE 或 UTF-8）与索引字节宽度（`1`/`2`/`4`）。
  - 解析模型名/备注、顶点（BDEF1、BDEF2、BDEF4、SDEF、QDEF 权重类型与附加 UV）、面索引、贴图路径、材质（含 toon/sphere/备注字段与各材质三角区间）与骨骼（尾部骨骼或偏移、继承、固定轴/局部轴、外部父骨骼键、IK 链与连杆角度限制）。
  - 返回 `PMXModel`（含 `vertices`、`faces`、`textures`、`materials`、`bones`、`height` 属性与 `material_vertices(index)`）。
  - 遇到错误 magic、文件截断、负长度/负计数、面索引数非 3 的倍数、顶点索引越界、材质三角总数不一致或未知权重类型时，抛出带明确信息的 `PMXError`（继承自 `ValueError`）。
- **网格切片与文件工具**（`pmx_toolkit.geometry`）
  - `mesh_view(model, names)` 按材质名提取三角面并重映射为紧凑局部顶点索引。
  - `resolve_reference(path, root)` 限定解析结果必须位于指定根目录内且后缀为 `.pmx`；`sha256(path)` 流式计算文件摘要。
- **截面与轮廓内核**（`pmx_toolkit.section`）
  - `triangle_plane(positions, faces, axis, value)` 返回三角网格与坐标平面的交线段列表 `(p0, p1)`（共面三角形跳过）。
  - `boundary_loops(faces)` 提取简单边界闭环，遇到分叉或非流形边界抛出 `ValueError`。
  - `resample_closed(points, count)` 按弧长均匀重采样闭环，统一起点至最大 X 位置并规范为 XY 平面逆时针方向。
  - `p95` / `percentile` 使用线性插值分位数（与常见默认分位数定义一致）。
- **身体、骨架与面部归一化摘要**
  - `body_metrics(model, bone_names=None)` 计算骨骼点对三维距离（肩、腰、站姿足距、上臂、前臂、大腿、小腿）与网格总高之比，以及躯干主导骨骼顶点 Z 向跨度与肩骨距之比；缺失骨骼返回 `value: None` 且 `confidence: "unavailable"`，不做相邻部位猜测。
  - `rig_metrics(model, joints=None, radius_ratio=0.03)` 汇总顶点权重类型占比，以及子骨骼头点 `radius_ratio * H` 半径内的归一化位置、邻域顶点占比与最大权重均值（属于邻域统计量，不是蒙皮质量评分）。
  - `face_geometry` / `material_review` 基于可配置的显式材质名集合计算面部皮肤、眼白、虹膜、高光、睫毛包围盒比例。默认骨骼与材质名遵循通用 MMD 命名习惯，均可传入自定义映射覆盖为英文或其他命名。
- **曲线聚合**（`pmx_toolkit.aggregate.aggregate`）
  - 对调用方提供的曲线记录（含 `horizontal` 行的 `v`、`t`、`x`、`front_z` 与可选 `lid_edge` 左右曲线）在公共插值 `v` 网格上计算中位数曲线与四分位区间（`[p25, p75]`）。
  - 支持 `group` 与 `status` 过滤；`min_samples` 同时作用于总有效样本数、单 `v` 点有效样本数与 `lid_edge` 有效曲线数；`lid_edge` 接受任意公共点数 `N >= 1`；纯函数，不自行写文件。

## 安装与使用

要求 Python 3.10+，无需安装第三方库。可直接在仓库根目录运行，或在自有虚拟环境中执行 `python -m pip install -e .`。

### 库 API

```python
from pmx_toolkit import (
    parse_pmx, body_metrics, rig_metrics, face_geometry,
    mesh_view, triangle_plane, resample_closed, aggregate,
)

model = parse_pmx("path/to/model.pmx")
print(model.name, len(model.vertices), model.height)

body = body_metrics(model)
rig = rig_metrics(model)
face = face_geometry(model, material_classes={"face_skin": {"face"}})

positions, faces = mesh_view(model, {"face"})
segments = triangle_plane(positions, faces, axis=1, value=1.2)
```

### 命令行（子命令形式）

```bash
python -B -m pmx_toolkit info path/to/model.pmx
python -B -m pmx_toolkit metrics path/to/model.pmx --group body
python -B -m pmx_toolkit section path/to/model.pmx --axis 1 --value 1.2 --material face
python -B -m pmx_toolkit aggregate records.json --group sample_set --min-samples 3 --output out.json
```

`aggregate` 不加 `--output` 时输出到标准输出。

## 测试

在仓库根目录运行：

```bash
python -B -m unittest discover -s tests -v
```

共 26 个测试，0 skipped。测试使用 `tests/_synth.py` 纯代码拼装符合 PMX 2.0 结构的二进制夹具，临时 `.pmx` 只写入 `tempfile.TemporaryDirectory()` 并在测试后自动清理，不在仓库内留下生成物。

### CI 模板

`ci/test.yml` 是 GitHub Actions 模板（Python 3.10–3.13 矩阵、`permissions: contents: read`、运行上述 `unittest` 命令）。文件放在 `ci/` 下因此不会自动生效；如需启用，请复制到你自己仓库的 `.github/workflows/` 目录中。

## 相对原脚本的修 bug 与通用化明细

- **解耦与去 NumPy**：去掉跨目录 `sys.path` 注入和隐式兄弟模块导入，内置边界检查的 `ByteReader` 与公共几何函数；全部数值算法改为纯 Python 实现。
- **解析健壮性**：补齐负文本长度、非法索引宽度、面索引非 3 倍数、顶点索引越界、材质区间越界与材质三角数不一致的显式检查，统一抛出 `PMXError`。
- **空网格与退化几何修复**：原 `height` 在空顶点列表上会对 `max()` 抛错（现返回 `0.0`）；原 `rig_metrics` 在空网格 `min(axis=0)` 崩溃、高度为 0 时除零（现已优雅处理）；修复了重构中关节邻域距离计算的坐标索引笔误。
- **消除静默默认行为**：材质面片切片改为显式边界校验而非静默截断；`vertices_for` 对跨材质共享顶点去重。
- **参数化命名与诚实口径**：骨骼对、关节对、面部材质类别均可由参数注入；骨距明确为三维欧氏距离，`stance_width_over_H` 明确为足根站姿宽度。
- **聚合通用化**：去掉硬编码分组名、硬编码最小样本数 3、`lid_edge` 必须 128 点的限制、取未排序首行 `t` 的逻辑、硬编码身份偏移参数与自动写 JSON 文件副作用；改为纯函数 `aggregate` 并输出通用 schema `curve-aggregate/v1`。

## 测试口径与已知边界

- **仅用合成夹具验证**：全部自动化测试只针对代码合成的最小 PMX 2.0 文件与解析几何真值（已知尺寸/周长的长方体截面、精确正方形重采样、已知三维坐标的骨骼与纯代码曲线记录）。**未对任何商业模型做测试**，本包也**不附带任何模型资产或真实模型测量结果**。
- **float32 存储精度**：PMX 顶点坐标与权重在磁盘上以 `float32` 保存，因此从二进制读回后的几何断言误差容差设为 `< 1e-5`（视坐标量级通常在 `1e-6` 至 `1e-5` 之间）。
- **解析范围**：解析到骨骼段结束为止，后续 morph、显示枠、刚体、关节、软体及贴图像素内容不做解析；非法字节序列文本以替换字符解码。
- **截面与重采样约定**：`triangle_plane` 仅支持坐标轴对齐平面且跳过共面三角形，返回线段无序；求周长可直接对线段长度求和，若需有序闭环需调用方自行串联。`resample_closed` 的起点与环绕方向以 XY 投影判定，非 XY 平面（如水平 Y 截面）请先投影到 XY 再调用。
- **语义匹配限制**：面部与骨骼摘要依赖名称匹配，结果标记 `pending_manual_review`，不等于人工视觉复核；左右划分默认以 `x < center_x` / `x >= center_x`（`center_x=0.0`）为界，假设整体横向近似居中。

## 许可证与模型版权

代码采用 MIT 许可证（见 `LICENSE`）。

- 使用者自备的 PMX 模型文件，其版权归各自模型作者所有，并受其各自配布条款约束；使用者需自行遵守模型作者的使用规定。
- 本包不含任何第三方模型文件、贴图、截图或模型派生测量数据集。
- PMX 格式归其原始规范作者所有；本实现为独立编写的解析器，与 PMX 格式作者无隶属或背书关系。
