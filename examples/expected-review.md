# 一阶 RC 电路：综合考前急救示例

模式：`rescue`。语言：英文原题配中文讲解。格式：Markdown。

本示例覆盖 `demo-course` 中的四份自编材料：一份讲义、一份 assignment，以及标记为 2024、2025 的两份模拟试卷，共三个试卷大题和一个 assignment 大题。它们不是真实学校的历年资料，以下解法是依据给定模型推导的示例答案，不是官方答案。[src-9b0c7b56ccbb33e0:l3] [src-eb6bc3b936f441e1:l3] [src-429c421f194f4f01:l3] [src-933609b21aec41a0:l3]

本次按“零初值充电 → 非零初值充电 → 放电求时间 → 放电能量”组织。这样既覆盖两份模拟卷的题目，又用 assignment 补充能量计算；没有额外生成模拟测验。

## 题型与材料覆盖

| 题型 | 代表题 | 需要回看的讲义位置 |
| --- | --- | --- |
| 零初值充电、电压与到达比例的时间 | 2024 Q1 | `lecture.md` 第 23、25 行 |
| 非零初值充电、初始电流 | 2025 Q1 | `lecture.md` 第 13、17、35 行 |
| 无源放电、下降到指定电压的时间 | 2025 Q2 | `lecture.md` 第 29、31 行 |
| 放电过程的能量耗散 | Assignment A1 | `lecture.md` 第 37、39 行 |

这些对应关系描述本仓库示例的覆盖情况，不能用于推断真实考试频率、难度或下一次考试题目。模拟卷没有给定分值。[src-429c421f194f4f01:l13] [src-933609b21aec41a0:l19]

## 1. 零初值充电：2024 Q1

**English question**

> An initially uncharged 100 microfarad capacitor is connected at t = 0 to a 5.0 V constant source through a 2.0 kohm resistor. Assume ideal components.
>
> (a) Find the time constant and the capacitor voltage at t = 0.20 s.
>
> (b) Find the time at which the capacitor voltage first reaches 90% of its final value.

来源：`past-paper-2024.md` 第 7、9、11 行。[src-429c421f194f4f01:l7] [src-429c421f194f4f01:l9] [src-429c421f194f4f01:l11]

**中文题意**：一个初始未充电的 $100\,\mu\mathrm{F}$ 电容，经 $2.0\,\mathrm{k}\Omega$ 电阻接到 $5.0\,\mathrm{V}$ 恒压源。求时间常数、$t=0.20\,\mathrm{s}$ 时的电容电压，以及首次达到终值 $90\%$ 的时刻。采用理想元件模型。

### 解法

题目给定初值 $V_0=0$、终值 $V_f=5.0\,\mathrm{V}$。先换算单位，再计算时间常数；讲义定义 $\tau=RC$。[src-9b0c7b56ccbb33e0:l15]

$$
\tau=(2.0\times10^3)(100\times10^{-6})=0.20\,\mathrm{s}.
$$

零初值充电使用 $v_C(t)=V_s(1-e^{-t/\tau})$。[src-9b0c7b56ccbb33e0:l23]

$$
v_C(0.20)=5.0(1-e^{-1})\approx3.16\,\mathrm{V}.
$$

达到 $90\%$ 终值意味着 $v_C=0.90\times5.0=4.50\,\mathrm{V}$。由充电公式推导：

$$
0.90=1-e^{-t/0.20},\qquad
t=-0.20\ln(0.10)\approx0.461\,\mathrm{s}.
$$

### 解完再回看知识

识别线索是 “initially uncharged”：它给出 $V_0=0$，因此可以使用零初值的专用式。$t=\tau$ 时应达到终值约 $63.2\%$，所以 $3.16\,\mathrm{V}$ 与讲义给出的检查点相符；达到 $90\%$ 需要约 $2.303\tau$。[src-9b0c7b56ccbb33e0:l23] [src-9b0c7b56ccbb33e0:l25]

## 2. 非零初值充电：2025 Q1

**English question**

> A 50 microfarad capacitor initially has a voltage of 2.0 V. At t = 0, it is connected to a 10.0 V constant source through a 3.0 kohm resistor. Assume ideal components, with current positive from the source into the capacitor.
>
> (a) Find the time constant and the capacitor voltage at t = 0.30 s.
>
> (b) Find the resistor current immediately after switching.

来源：`past-paper-2025.md` 第 7、9、11 行。[src-933609b21aec41a0:l7] [src-933609b21aec41a0:l9] [src-933609b21aec41a0:l11]

**中文题意**：一个 $50\,\mu\mathrm{F}$ 电容的初始电压为 $2.0\,\mathrm{V}$，经 $3.0\,\mathrm{k}\Omega$ 电阻接到 $10.0\,\mathrm{V}$ 恒压源。求时间常数、$0.30\,\mathrm{s}$ 时电压，以及刚切换后的电阻电流。电流正方向由电源流向电容。

### 解法

题目给定 $V_0=2.0\,\mathrm{V}$、$V_f=10.0\,\mathrm{V}$，不能把初值当作零。由时间常数和一般响应式计算。[src-9b0c7b56ccbb33e0:l15] [src-9b0c7b56ccbb33e0:l17]

$$
\tau=(3.0\times10^3)(50\times10^{-6})=0.150\,\mathrm{s}.
$$

$$
v_C(t)=10.0+(2.0-10.0)e^{-t/0.150}
=10.0-8.0e^{-t/0.150}.
$$

$$
v_C(0.30)=10.0-8.0e^{-2}\approx8.92\,\mathrm{V}.
$$

电容电压在切换瞬间连续，所以 $v_C(0^+)=2.0\,\mathrm{V}$；结合讲义的电流方向和电阻关系：[src-9b0c7b56ccbb33e0:l13] [src-9b0c7b56ccbb33e0:l35]

$$
i(0^+)=\frac{10.0-2.0}{3.0\times10^3}
\approx2.67\,\mathrm{mA}.
$$

### 解完再回看知识

一般式 $v_C(t)=V_f+(V_0-V_f)e^{-t/\tau}$ 同时保留初值和终值。代入 $t=0$ 得到 $V_0$，令 $t\to\infty$ 得到 $V_f$；可以据此检查自己有没有把常数项或指数项符号写错。本题计算值 $8.92\,\mathrm{V}$ 位于 $2.0\,\mathrm{V}$ 与 $10.0\,\mathrm{V}$ 之间。[src-9b0c7b56ccbb33e0:l17] [src-9b0c7b56ccbb33e0:l19]

## 3. 无源放电：2025 Q2

**English question**

> A 100 microfarad capacitor is initially charged to 6.0 V. It is then disconnected from its source and discharged through a 1.0 kohm resistor at t = 0. Assume ideal components.
>
> Find the time required for the capacitor voltage to fall to 1.5 V.

来源：`past-paper-2025.md` 第 15、17 行。[src-933609b21aec41a0:l15] [src-933609b21aec41a0:l17]

**中文题意**：一个初始电压为 $6.0\,\mathrm{V}$ 的 $100\,\mu\mathrm{F}$ 电容，断开电源后经 $1.0\,\mathrm{k}\Omega$ 电阻放电。求电压降到 $1.5\,\mathrm{V}$ 所需时间。

### 解法

“disconnected from its source” 表示采用讲义的无源放电模型，终值为零，$v_C(t)=V_0e^{-t/\tau}$。[src-9b0c7b56ccbb33e0:l29]

$$
\tau=(1.0\times10^3)(100\times10^{-6})=0.100\,\mathrm{s}.
$$

$$
1.5=6.0e^{-t/0.100},\qquad
t=0.100\ln\left(\frac{6.0}{1.5}\right)
\approx0.139\,\mathrm{s}.
$$

### 解完再回看知识

放电求时间可直接用 $t=\tau\ln(V_0/V_{\mathrm{target}})$，适用于 $0<V_{\mathrm{target}}<V_0$。本题目标电压为初值的四分之一，所以结果是 $\tau\ln4>0$。终值零是渐近极限，不应把这类理想指数放电写成在某个有限时刻恰好到零。[src-9b0c7b56ccbb33e0:l31] [src-9b0c7b56ccbb33e0:l19]

## 4. 用 assignment 补充能量：A1

**English question**

> A 200 microfarad capacitor is initially charged to 8.0 V. At t = 0, it is disconnected from the source and discharged through a 1.0 kohm resistor. Assume ideal components.
>
> (a) Determine the time constant and the capacitor voltage at t = 0.40 s.
>
> (b) Determine the energy dissipated in the resistor between t = 0 and t = 0.40 s.

来源：`assignment.md` 第 7、9、11 行。这是 assignment 例题，不是另一道历年真题。[src-eb6bc3b936f441e1:l7] [src-eb6bc3b936f441e1:l9] [src-eb6bc3b936f441e1:l11]

**中文题意**：$200\,\mu\mathrm{F}$ 电容初始电压为 $8.0\,\mathrm{V}$，经 $1.0\,\mathrm{k}\Omega$ 电阻无源放电。求时间常数、$0.40\,\mathrm{s}$ 时的电压，以及这段时间内电阻消耗的能量。

### 解法

先用已讲过的无源响应：[src-9b0c7b56ccbb33e0:l15] [src-9b0c7b56ccbb33e0:l29]

$$
\tau=1000\times200\times10^{-6}=0.200\,\mathrm{s},\qquad
v_C(0.40)=8.0e^{-2}\approx1.083\,\mathrm{V}.
$$

讲义给出电容能量 $E=\tfrac12Cv_C^2$，并说明无源放电的电阻耗散能量等于电容储能的减少量。[src-9b0c7b56ccbb33e0:l37] [src-9b0c7b56ccbb33e0:l39]

$$
E(0)=\frac12(200\times10^{-6})(8.0)^2
=6.40\,\mathrm{mJ}.
$$

$$
E(0.40)=\frac12(200\times10^{-6})(8.0e^{-2})^2
\approx0.1172\,\mathrm{mJ}.
$$

$$
E_{\mathrm{dissipated}}=E(0)-E(0.40)
\approx6.28\,\mathrm{mJ}.
$$

### 解完再回看知识

电压按 $e^{-t/\tau}$ 衰减，能量中有电压的平方，因此储能按 $e^{-2t/\tau}$ 衰减，这是由讲义两个公式组合得到的推论。检查本题时，耗散能量应为正且小于初始储能 $6.40\,\mathrm{mJ}$。[src-9b0c7b56ccbb33e0:l29] [src-9b0c7b56ccbb33e0:l37] [src-9b0c7b56ccbb33e0:l39]

## 来源索引与核验范围

| 来源 ID | 文件 | 本示例引用位置 |
| --- | --- | --- |
| `src-9b0c7b56ccbb33e0` | [lecture.md](demo-course/lecture.md) | 第 3、13、15、17、19、23、25、29、31、35、37、39 行 |
| `src-eb6bc3b936f441e1` | [assignment.md](demo-course/assignment.md) | 第 3、7、9、11 行 |
| `src-429c421f194f4f01` | [past-paper-2024.md](demo-course/past-paper-2024.md) | 第 3、7、9、11、13 行 |
| `src-933609b21aec41a0` | [past-paper-2025.md](demo-course/past-paper-2025.md) | 第 3、7、9、11、15、17、19 行 |

来源 ID 由本地资料盘点模块按课程内相对路径生成，行号对应源 Markdown 文件，不伪装成 PDF 页码。本示例已通过项目 `check` 的来源版本、37 处引用位置与基础公式分隔符检查。参数和计算已对照原文并用数值计算复核；公式采用标准 LaTeX 写法，尚未在目标 Markdown 预览器中完成视觉核验。没有进行真实学校网站下载验证，也未据此声称真实考试覆盖情况。
