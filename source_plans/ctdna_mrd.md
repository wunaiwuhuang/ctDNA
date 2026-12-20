# 肺癌术后 ctDNA-MRD 低丰度变异参数化模拟与判读基准：轻量化生信入门完整研究计划

---

## 目录

1. [课题背景、学长深度点评与破局策略](#1-课题背景学长深度点评与破局策略)
2. [轻量化计算环境配置与 50 GB 存储精算](#2-轻量化计算环境配置与-50-gb-存储精算)
3. [公开真实先验数据精确获取地址与预处理SOP](#3-公开真实先验数据精确获取地址与预处理-sop)
4. [四层参数化模拟器：完整数学推导与统计细节](#4-四层参数化模拟器完整数学推导与统计细节)
5. [五种拟对比判读模型的严谨数学定义与算法改进](#5-五种拟对比判读模型的严谨数学定义与算法改进)
6. [标准化基准评测体系、LoD95 拟合与假阴性归因](#6-标准化基准评测体系lod95-拟合与假阴性归因)
7. [核心实验矩阵设计（三大科学问题求解方案）](#7-核心实验矩阵设计三大科学问题求解方案)
8. [模块化软件工程架构与核心配置文件模板](#8-模块化软件工程架构与核心配置文件模板)
9. [八周手把手执行路线图与每周验收标准](#9-八周手把手执行路线图与每周验收标准)
10. [常见踩坑预警与质量控制清单（QC Checklist）](#10-常见踩坑预警与质量控制清单qc-checklist)
11. [核心参考文献（附方法学对标价值说明）](#11-核心参考文献附方法学对标价值说明)

---

## 1. 课题背景、学长深度点评与破局策略

### 1.1 临床与方法学痛点
非小细胞肺癌（NSCLC）根治性切除术后，外周血循环肿瘤 DNA（ctDNA）是监测分子残留病灶（Molecular Residual Disease, MRD）、提前数月预警影像学复发的核心生物标志物。然而，术后早期外周血中肿瘤负荷极低，肿瘤分数（Tumor Fraction, $TF$）往往处于 $10^{-6}$ 至 $10^{-4}$（即百万分之一到万分之一）的极限区间。当前领域内存在三大核心方法学瓶颈：
1. **检出限（LoD）缺乏跨平台可比性**：不同商业公司与学术文献采用的采血量、捕获效率、测序深度、追踪位点数（Panel Size）以及特异性卡控标准各异，导致各自宣称的 LoD 无法在同一数学基准下横向对比。
2. **克隆性造血（CHIP）过滤收益缺乏定量测算**：老年肺癌患者外周血白细胞常携带克隆性造血体细胞突变。临床上常通过配对测序外周血白细胞（WBC）将其作为背景剔除，但当白细胞测序深度不足或采用无白细胞对照方案时，漏检 CHIP 对不同统计判读模型的假阳性冲击及敏感性折损鲜有定量评估。
3. **阴性结果无法区分物理采样失败与算法漏检**：临床报告给出一个“MRD 阴性”结果时，无法回答究竟是这管血里压根没有抽到任何肿瘤 DNA 分子（物理/生物学采样极限），还是管子里其实有肿瘤分子但被背景噪声淹没从而被算法错判（生信判读极限）。

### 1.2 对原提案的系统性点评与优化建议
原提案提出的“四层参数化模拟器 + 四类判读模型对比 + 假阴性来源归因”框架**非常成熟且切中要害**，非常适合作为生物信息学计算方法学入门课题。在具体落地并满足 **总存储 < 50 GB、单机轻量化运行** 的约束下，必须做好以下四项关键方法学修正：

1. **彻底绕开 FASTQ/BAM 序列级模拟，确立“计数级蒙特卡洛（Count-level Monte Carlo）”范式**：
   千万不要使用 `wgsim`、`ART` 或 `BamSurgeon` 生成模拟测序读数再去跑 `BWA + GATK/Mutect2 + fgbio`。一套深度为 $30,000\times$ 的靶向测序 FASTQ/BAM 动辄数十 GB，不仅瞬间撑爆 50 GB 硬盘，还会让新手把 90% 的时间浪费在编译报错和跑流程等待上。在 UMI（唯一分子标签）去重纠错之后，MRD 判读的本质是一个**离散分子计数矩阵的概率推断问题**。直接对“单倍体基因组等效物（hGE）$\rightarrow$ 去重分子家族深度（Unique Molecular Depth）$\rightarrow$ 突变分子读数”进行参数化概率抽样，可将全部数据压缩至 **1~2 GB 以内**，普通笔记本电脑几分钟内即可完成数万例虚拟患者的模拟。
2. **显式区分 Tumor-informed（肿瘤知情）与 Tumor-naive（肿瘤未知）两种临床路径**：
   - 在 **Tumor-informed** 策略（如 Signatera、MRDetect、PhasED-Seq）中，追踪位点集 $K$ 来自患者自身原发肿瘤组织全外显子/大 Panel 测序（通常组织 VAF $> 5\%\text{--}10\%$ 且扣除了配对正常对照），此时追踪列表几乎不会混入高频 CHIP，主要挑战是**极低频下的物理采样零概率与测序背景错误**，但仍可能存在组织测序时未完全扣除的低频浸润白细胞 CHIP（极低概率混入）。
   - 在 **Tumor-naive / 固定 Panel** 策略（如 CAPP-Seq 固定肺癌驱动与热点 Panel）或**无配对白细胞对照**策略中，候选追踪位点覆盖常见突变基因（如 *TP53*, *KRAS*, *EGFR* 等，其中 *TP53* 同时也是高频 CHIP 基因），此时 **CHIP 混杂是假阳性的头号元凶**。
   - **优化方案**：在模拟器顶层设计模式开关 `tracking_mode ∈ {tumor_informed, fixed_panel}`，让两种真实临床场景在框架内得到自洽体现。
3. **引入背景噪声的“过离散（Overdispersion）”与改进版稳健似然比（Trimmed-LLR）**：
   真实二代测序背景错误并非理想均一的泊松分布，不同基因组位点的局部序列上下文（三核苷酸上下文）及批次效应会导致错误率波动（即 Beta-Binomial 过离散特征）。同时，标准的多变异联合似然比模型（Joint LLR）在面对单个漏检高频 CHIP 位点时极其脆弱，建议在模型对比中增加一个**截尾/稳健联合似然比模型（Trimmed Joint LLR 或含 CHIP 混合项的边际似然比）**，与机器学习模型形成极具深度的学术对照。
4. **严格防范 XGBoost 在合成数据上的特征泄露与过拟合**：
   不同患者的追踪位点数 $K$ 可能不同，且位点排列顺序没有生物学意义（满足置换不变性 Permutation Invariance）。因此**绝不能将位点 1、位点 2……的原始读数直接平铺作为列特征输入 XGBoost**，而必须提取**样本级聚合统计特征（Sample-level Summary Statistics）**，并严格按照独立的虚拟患者队列划分训练集、验证集与测试集。

---

## 2. 轻量化计算环境配置与 50 GB 存储精算

### 2.1 硬件要求
- **CPU**：任意现代 4 核及以上处理器（Intel i5 / AMD Ryzen 5 / Apple M1 及以上均可，全程无需 GPU）。
- **内存**：$\ge 8\text{ GB}$ RAM（推荐 $16\text{ GB}$）。
- **硬盘可用空间**：实际总占用 $< 6\text{ GB}$，远低于 $50\text{ GB}$ 预算上限。

### 2.2 软件环境一键配置（`environment.yml`）
使用 `Miniforge` 或 `Miniconda` 创建纯净环境，所有依赖均为纯 Python 成熟科学计算包，零编译烦恼：

```yaml
name: ctdna_mrd_sim
channels:
  - conda-forge
  - defaults
dependencies:
  - python=3.11
  - numpy>=1.26
  - scipy>=1.12
  - pandas>=2.2
  - pyarrow>=15.0        # 用于高效读写高压缩比 Parquet 数据表
  - statsmodels>=0.14    # 用于 Probit 回归计算 LoD95 及其 95% 置信区间
  - scikit-learn>=1.4    # 用于交叉验证、ROC/PR 评估指标与逻辑回归基线
  - xgboost>=2.0         # 核心梯度提升树模型
  - shap>=0.45           # 用于解释 XGBoost 特征贡献，验证是否学到抗 CHIP 规律
  - pyyaml>=6.0          # 实验参数配置文件解析
  - tqdm>=4.66           # 蒙特卡洛仿真进度条
  - pytest>=8.0          # 模拟器数学性质单元测试
  - jupyterlab>=4.1      # 交互式探索与结果复盘
```

安装命令：
```bash
conda env create -f environment.yml
conda activate ctdna_mrd_sim
```

### 2.3 存储空间逐项精算表

| 模块分类 | 具体内容与存储格式 | 预计文件大小 | 预算上限 |
| :--- | :--- | :---: | :---: |
| **软件运行环境** | Conda 虚拟环境及全部 Python 依赖库 | $\sim 2.2\text{ GB}$ | $4.0\text{ GB}$ |
| **原始公开先验数据** | cBioPortal 肺癌与克隆性造血队列 `.tar.gz` 解压文本表（仅保留 MAF 与临床表） | $\sim 350\text{ MB}$ | $1.5\text{ GB}$ |
| **清洗后先验参数表** | 提取后的肺癌突变频谱、96 三核苷酸错误率矩阵、CHIP VAF 分布参数表（CSV/JSON） | $< 10\text{ MB}$ | $0.1\text{ GB}$ |
| **模拟基准数据矩阵** | 涵盖多梯度 $TF$、多深度、多 CHIP 漏检率的百万级位点计数表（采用 `Parquet` 压缩存储） | $\sim 1.2\text{ GB}$ | $5.0\text{ GB}$ |
| **模型与结果产出** | 训练好的 XGBoost 模型权重、Bootstrap 评估汇总表、结题 Markdown 报告与代码库 | $< 200\text{ MB}$ | $1.0\text{ GB}$ |
| **总计** | **全流程端到端总占用** | **$\approx 4.0\text{ GB}$** | **$\ll 50\text{ GB}$** |

---

## 3. 公开真实先验数据精确获取地址与预处理 SOP

本课题**不需要申请任何受控访问权限（无需 dbGaP / EGA 审批）**，全部使用国际权威肿瘤基因组门户 **cBioPortal DataHub** 完全公开的脱敏体细胞突变注释表（MAF 格式），用完即可删除冗余文件。

### 3.1 真实数据源清单与直接下载命令

在项目根目录下新建 `data/raw/`，直接在终端执行以下命令下载三个核心公开数据集（总下载量不到 $250\text{ MB}$）：

#### 数据源 1：TCGA 肺腺癌与肺鳞癌泛癌种标准队列（提取 Tumor-informed 全外显子追踪位点先验）
- **数据集名称**：Lung Adenocarcinoma & Lung Squamous Cell Carcinoma (TCGA, PanCancer Atlas, *Cell* 2018)
- **样本规模**：LUAD（566 例）+ LUSC（487 例），合计 $> 1,000$ 例真实早期/可手术非小细胞肺癌全外显子体细胞突变谱。
- **官方直链下载命令**：
  ```bash
  mkdir -p data/raw && cd data/raw

  # 下载 TCGA-LUAD PanCancer Atlas 数据包 (~60 MB)
  curl -L -O https://datahub.assets.cbioportal.org/luad_tcga_pan_can_atlas_2018.tar.gz
  tar -xzf luad_tcga_pan_can_atlas_2018.tar.gz luad_tcga_pan_can_atlas_2018/data_mutations.txt luad_tcga_pan_can_atlas_2018/data_clinical_sample.txt

  # 下载 TCGA-LUSC PanCancer Atlas 数据包 (~55 MB)
  curl -L -O https://datahub.assets.cbioportal.org/lusc_tcga_pan_can_atlas_2018.tar.gz
  tar -xzf lusc_tcga_pan_can_atlas_2018.tar.gz lusc_tcga_pan_can_atlas_2018/data_mutations.txt lusc_tcga_pan_can_atlas_2018/data_clinical_sample.txt
  ```

#### 数据源 2：MSK-IMPACT 非小细胞肺癌大队列（提取靶向 Panel 热点突变与驱动基因分布）
- **数据集名称**：Non-Small Cell Lung Cancer (MSK, *Cancer Cell* 2017 / *JCO* 2018) 或泛癌种 MSK-IMPACT 2017 队列中的 NSCLC 子集。
- **用途**：用于构建 `fixed_panel`（Tumor-naive 固定 Panel 模式）下的高频候选检测位点分布。
- **官方直链下载命令**：
  ```bash
  # 下载 MSK-IMPACT 2017 临床测序公开数据包 (~45 MB)
  curl -L -O https://datahub.assets.cbioportal.org/msk_impact_2017.tar.gz
  tar -xzf msk_impact_2017.tar.gz msk_impact_2017/data_mutations.txt msk_impact_2017/data_clinical_sample.txt
  ```

#### 数据源 3：MSK 克隆性造血（CHIP）真实临床队列（提取真实 CHIP 基因频谱与 VAF 分布）
- **数据集名称**：Clonal Hematopoiesis in Cancer Patients (Bolton et al., *Nature Genetics* 2020, MSK-CH 公开队列) 或纪念斯隆凯特琳 cfDNA-WBC 配对研究（Razavi et al., *Nature Medicine* 2019）。
- **官方直链下载命令**：
  ```bash
  # 若 cBioPortal DataHub 包含 bolton_2020 队列可直接拉取，或通过 cBioPortal Web 界面：
  # 访问 https://www.cbioportal.org/datasets 搜索 "Lung" 或 "Razavi" (msk_ch_2020 / cfDNA_msk_2019) 点击下载图标
  curl -L -O https://datahub.assets.cbioportal.org/msk_ch_2020.tar.gz
  ```
  *备选轻量化方案*：若网络下载受限，可直接采用 Razavi et al. (*Nature Medicine* 2019, Supplementary Table) 与 Newman et al. (*Nature Biotechnology* 2016) 发表的解析统计参数构建内置先验字典（下文第 3.3 节已给出完整内置数值基准表，确保零外部依赖也能 100% 运行）。

> **省空间技巧**：解压提取出 `data_mutations.txt` 和 `data_clinical_sample.txt` 后，立即运行 `rm -f data/raw/*.tar.gz` 删除压缩包，本地仅占用不到 $180\text{ MB}$。

### 3.2 原始 MAF 表格清洗与先验提取 SOP（`01_build_priors.py` 规范）

引导新手编写 Python 脚本读取 `data_mutations.txt`（标准制表符分隔 MAF 文件），执行以下严谨的数据清洗步骤：

1. **变异类型过滤**：
   - 仅保留单核苷酸变异（SNV）：筛选列 `Variant_Type == "SNP"`（在 MAF 规范中体细胞单碱基替换标记为 SNP）。暂时排除 Indel，因为 Indel 的测序背景错误模型受同聚物滑移（Homopolymer Slippage）支配，与 SNV 碱基替换机制不同，聚焦 SNV 能使数学模型最纯净自洽。
   - 过滤低质量测序假象：确保肿瘤组织支持读数 `t_alt_count >= 5` 且总深度 `(t_ref_count + t_alt_count) >= 30`，组织 `VAF = t_alt_count / (t_ref_count + t_alt_count) >= 0.05`。
2. **提取经验分布 1：单患者可追踪 SNV 数量分布 $P(K_{\text{avail}})$**：
   - 按 `Tumor_Sample_Barcode` 分组计数，统计真实 NSCLC 患者每个外显子组携带的体细胞 SNV 数量分布（真实中位数通常在 $150\text{--}250$ 个左右，吸烟患者可达 $>500$ 个，不吸烟肺腺癌患者约 $20\text{--}60$ 个）。这决定了定制化 MRD Panel（通常挑选 $16\text{--}50$ 个主干突变）在真实临床中的位点可用性。
3. **提取经验分布 2：6 类核心碱基替换通道与三核苷酸上下文比例**：
   - 将所有突变按嘧啶为基准折叠为 6 种标准单碱基替换通道（Pyrimidine-centered 6-class substitution）：
     $$
     \mathcal{C}_6 = \{ C>A,\; C>G,\; C>T,\; T>A,\; T>C,\; T>G \}
     $$
     （注：例如 $G>T$ 在互补链上等价于 $C>A$，但在双链/单链不对称氧化损伤如 8-oxoG 中，$G>T$ 与 $C>A$ 在正负链上的测序前损伤率有细微差异；入门阶段采用 6 通道或若 MAF 中含 `CONTEXT` / `HGVSc` 侧翼序列则提取 96 通道三核苷酸上下文）。
   - 统计肺癌特征谱：新手将会亲眼从数据中看到，肺癌（尤其吸烟相关 LUAD/LUSC）中 **$C>A$（即 $G>T$）颠换占比极高（约 $30\%\text{--}45\%$）**，其次为 $C>T$ 转换（CpG 脱氨基相关）。
4. **提取经验分布 3：肿瘤克隆分数代理权重 $c_i$**：
   - 在缺乏复杂拷贝数纯度拟合（如 ABSOLUTE/PyClone）的轻量化场景下，对同一患者内的突变按组织观测 $\text{VAF}_{\text{tissue}, i}$ 归一化估计相对克隆乘数：主干杂合突变在二倍体纯肿瘤中的理论等位基因比例为 $0.5$。为简化且保持数学严谨，可将入选定制 Panel 的主干突变（排名前 $K$ 的高 VAF 位点）设定为：80% 为主干克隆突变（$c_i = 0.5$），20% 为亚克隆突变（$c_i \sim \text{Uniform}(0.10, 0.35)$）。

### 3.3 测序背景错误率与 CHIP 内置基准参数表

参考 **iDES CAPP-Seq (Newman et al., *Nat Biotechnol* 2016)** 与 **Duplex Sequencing (Kennedy et al., *Nat Protoc* 2014)** 的实测数据，不同碱基替换通道在 UMI 一致性纠错后的残余背景错误率具有显著异质性（单位：每个去重分子每个位点的错误概率）：

| 突变通道（嘧啶基准） | 主要生化错误来源 | Simplex UMI 纠错后基准错误率 $\bar{e}_c$ | Duplex UMI（双链一致性）基准错误率 $\bar{e}_c$ |
| :---: | :--- | :---: | :---: |
| **$C>A$ ($G>T$)** | DNA 提取/杂交加热过程中的鸟嘌呤氧化损伤（8-oxo-dG） | $8.0 \times 10^{-5}$ | $3.0 \times 10^{-6}$ |
| **$C>T$ ($G>A$)** | 胞嘧啶/5-甲基胞嘧啶热诱导脱氨基反应 | $6.0 \times 10^{-5}$ | $2.5 \times 10^{-6}$ |
| **$T>C$ ($A>G$)** | 高保真聚合酶扩增转换偏向 | $2.5 \times 10^{-5}$ | $1.0 \times 10^{-6}$ |
| **$C>G$ ($G>C$)** | 聚合酶颠换错误与簇读取串扰 | $1.0 \times 10^{-5}$ | $5.0 \times 10^{-7}$ |
| **$T>A$ ($A>T$)** | 聚合酶颠换错误 | $8.0 \times 10^{-6}$ | $4.0 \times 10^{-7}$ |
| **$T>G$ ($A>C$)** | 测序仪光学通道串扰/扩增错误 | $1.2 \times 10^{-5}$ | $5.0 \times 10^{-7}$ |

*注*：这一生物学巧合非常关键——**肺癌最富集的真实体细胞突变 $C>A$ ($G>T$)，恰好也是游离 DNA 体外氧化损伤背景错误率最高的通道**！模拟器纳入这一真实先验后，就能完美复现临床 ctDNA 检测中最棘手的信噪比博弈。

**CHIP 先验基准参数（参考 Razavi et al., 2019 & Bolton et al., 2020）**：
- **人群携带与位点碰撞率**：在 60–75 岁 NSCLC 术后人群中，若采用 **固定肺癌热点/驱动 Panel（$K=50\text{--}200$ 个位点/区域，含 *TP53*, *KRAS*, *GNAS*, *JAK2* 等重叠区域）**，单个患者样本携带至少 1 个落在监控区域内的 CHIP 突变的概率约为 $P_{\text{sample\_chip}} = 0.25\text{--}0.35$（折算到单候选位点碰撞率 $p_{\text{chip}} \approx 1 - (1 - P_{\text{sample\_chip}})^{1/K}$）；而在严格的 **Tumor-informed（组织先验已做正常对照扣除）** 模式下，$p_{\text{chip}}$ 极低（可设为 $0\text{--}0.001$，仅代表组织活检混入微量血液白细胞导致的漏网之鱼）。
- **CHIP 真实血浆 VAF 分布**：绝大多数 CHIP 克隆处于低丰度长尾分布，采用对数正态分布截断在 $[0.0005, 0.15]$ 之间抽样：
  $$
  \log_{10}(f_{\text{chip}}) \sim \mathcal{N}(\mu = -2.3,\; \sigma = 0.55) \quad (\text{对应中位 VAF } \approx 0.5\%,\; \text{常见范围 } 0.05\%\text{--}5\%)
  $$

---

## 4. 四层参数化模拟器：完整数学推导与统计细节

对每一个虚拟患者样本 $s \in \{1, 2, \dots, N_{\text{sim}}\}$，给定预设真实肿瘤分数 $TF^{(s)} \ge 0$（阴性对照样本 $TF^{(s)} = 0$）以及追踪位点数 $K$（位点索引 $i \in \{1, \dots, K\}$），按以下四层严格执行向量化随机模拟：

### 第一层：外周血游离 DNA 生物学分子池（Biological cfDNA Pool）

1. **采血体积与总单倍体基因组等效物（hGE）**：
   设采集全血分离得到血浆体积为 $V_{\text{plasma}}$（标准一管 Streck 采血管约得 $4.0\text{--}5.0\text{ mL}$ 血浆；两管约 $8.0\text{--}10.0\text{ mL}$）。健康人及术后无宏观病灶肺癌患者每毫升血浆 cfDNA 浓度中位数约为 $5\text{--}10\text{ ng/mL}$，而 $1\text{ ng}$ 人类二倍体基因组 DNA 约等于 $303$ 个单倍体基因组拷贝（$\text{hGE}$，因为单倍体基因组质量 $\approx 3.3\text{ pg}$）。
   为模拟患者间生理波动（如术后慢性炎症导致总 cfDNA 升高从而稀释 ctDNA 比例），设每毫升血浆 hGE 浓度 $C_{\text{hGE}}$ 服从对数正态分布：
   $$
   \ln(C_{\text{hGE}}) \sim \mathcal{N}\left(\ln(2000),\; 0.35^2\right) \quad (\text{中位数 } 2000\text{ hGE/mL，约合 } 6.6\text{ ng/mL})
   $$
   则该管血浆样本中的原始 cfDNA 总单倍体分子池大小为：
   $$
   N_{\text{pool}} = \text{Round}\left(V_{\text{plasma}} \cdot C_{\text{hGE}}\right)
   $$
   （例如 $4\text{ mL}$ 血浆对应中位原始分子池 $N_{\text{pool}} \approx 8,000\text{ hGE}$）。

2. **每位点生物学真实突变频率设定**：
   对每个追踪位点 $i \in \{1, \dots, K\}$：
   - 从肺癌经验突变谱中依概率抽取其突变通道 $c(i) \in \mathcal{C}_6$，以及克隆乘数 $c_i \in (0, 1]$（主干杂合突变 $c_i = 0.5$）。
   - 该位点真实的肿瘤源性突变等位基因频率为：
     $$
     f_{i, \text{tumor}} = TF^{(s)} \cdot c_i
     $$
   - 独立抽样该位点是否发生 CHIP 碰撞：$I_{i, \text{chip}} \sim \text{Bernoulli}(p_{\text{chip}})$。若 $I_{i, \text{chip}} = 1$，从截断对数正态分布抽取其血浆真实丰度 $f_{i, \text{chip}} \in [5\times 10^{-4}, 0.15]$；否则 $f_{i, \text{chip}} = 0$。

### 第二层：分子提取、文库构建与杂交捕获回收（Molecular Sampling & Conversion）

1. **端到端分子转化回收率 $\eta$ 与探针捕获均一性 $w_i$**：
   原始血浆中的 $N_{\text{pool}}$ 个 cfDNA 片段在经历磁珠/柱提取、末端修复加 A、UMI 接头连接（Ligation 效率通常为瓶颈，约 $30\%\text{--}60\%$）、杂交捕获与双链一致性组装（Duplex 要求正负两条互补链同时被捕获并扩增，有效回收率通常在 $\eta \approx 0.15\text{--}0.35$；Simplex 回收率可达 $\eta \approx 0.40\text{--}0.65$）后，只有一部分能存活为测序数据中的唯一去重分子家族（Unique UMI Molecular Families）。
   同时，不同基因组区域的 GC 含量和探针亲和力不同，引入均值为 $1$ 的 Gamma 分布刻画位点间有效深度波动：
   $$
   w_i \sim \text{Gamma}\left(\alpha_{\text{depth}},\; \text{scale} = \frac{1}{\alpha_{\text{depth}}}\right) \quad (\text{默认 } \alpha_{\text{depth}} = 10.0,\; \text{对应位点间深度 CV } \approx 31.6\%)
   $$
   若测序原始总数据量充足（饱和测序），位点 $i$ 最终获得的有效去重分子测序深度 $D_i$ 服从二项/泊松采样（当引入未饱和测序因子 $s_{\text{seq}} \in (0, 1]$ 时，$\eta_{\text{eff}} = \eta \cdot s_{\text{seq}}$）：
   $$
   D_i \sim \text{Poisson}\left(N_{\text{pool}} \cdot \eta_{\text{eff}} \cdot w_i\right)
   $$
   （例如 $N_{\text{pool}} = 8,000$，$\eta_{\text{eff}} = 0.40$ 时，位点平均有效去重分子深度 $\bar{D} \approx 3,200\times$，这与临床顶级液态活检产品在 $4\text{--}5\text{ mL}$ 血浆下的真实去重深度高度一致！）

2. **真实生物突变分子的离散采样**：
   在有效去重深度 $D_i$ 中，真正物理捕获到的肿瘤源性突变分子数 $m_{i, \text{tumor}}$、CHIP 源性突变分子数 $m_{i, \text{chip}}$ 与野生型分子数 $D_{i, \text{wt}}$ 服从多项分布 $\text{Multinomial}(D_i;\; [f_{i, \text{tumor}},\; f_{i, \text{chip}},\; 1 - f_{i, \text{tumor}} - f_{i, \text{chip}}])$（在低频下可高精度解耦为独立二项分布）：
   $$
   m_{i, \text{tumor}} \sim \text{Binomial}\left(D_i,\; f_{i, \text{tumor}}\right)
   $$
   $$
   m_{i, \text{chip}} \sim \text{Binomial}\left(D_i - m_{i, \text{tumor}},\; \frac{f_{i, \text{chip}}}{1 - f_{i, \text{tumor}}}\right)
   $$
   $$
   D_{i, \text{wt}} = D_i - m_{i, \text{tumor}} - m_{i, \text{chip}}
   $$

3. **定义全样本真实肿瘤分子捕获总数（核心归因真值）**：
   $$
   M_{\text{tumor}}^{(s)} = \sum_{i=1}^{K} m_{i, \text{tumor}}
   $$
   - 若 $TF^{(s)} > 0$ 且 $M_{\text{tumor}}^{(s)} = 0$：标记样本物理真值状态为 `PHYSICAL_ZERO`（管中无任何肿瘤 DNA 分子进入最终有效文库）。
   - 若 $TF^{(s)} > 0$ 且 $M_{\text{tumor}}^{(s)} \ge 1$：标记样本物理真值状态为 `MOLECULE_PRESENT`（管中至少捕获到了 1 个真实肿瘤分子）。

### 第三层：过离散测序背景噪声、UMI 纠错与白细胞配对过滤（Error & WBC Filtering）

1. **Beta-Binomial（或 Gamma-Poisson）过离散背景错误生成**：
   为了避免理想均一错误率让统计模型表现得不切实际地完美，位点 $i$ 的实际背景错误率 $e_i$ 围绕其所属突变通道的先验均值 $\bar{e}_{c(i)}$ 产生局部波动。采用均值参数化的 Beta 分布（等价于对二项抽样引入过离散系数 $\phi_{\text{err}}$，设浓度参数 $\kappa_{\text{err}} = 5.0\text{--}20.0$，值越小代表位点间错误率异质性越强）：
   $$
   e_i \sim \text{Beta}\left(\alpha_i = \kappa_{\text{err}} \bar{e}_{c(i)},\; \beta_i = \kappa_{\text{err}} (1 - \bar{e}_{c(i)})\right)
   $$
   随后从野生型分子 $D_{i, \text{wt}}$ 中抽样产生假阳性背景错误分子数：
   $$
   m_{i, \text{err}} \sim \text{Binomial}\left(D_{i, \text{wt}},\; e_i\right)
   $$
   *注*：下游判读算法**并不知道**单次抽样真实的潜变量 $e_i$，算法只能获知由外部健康人参考基线面板（Panel of Normals, PoN）估计出的通道先验均值 $\hat{e}_i = \bar{e}_{c(i)}$（还可以进一步测试当 PoN 估计存在偏差时的鲁棒性）。这一设定真实还原了生信算法面临的“未知局部噪声波动”。

2. **配对白细胞（WBC）过滤与漏检模型（两种可选精细度）**：
   - **模式 1（直接参数化漏检率，对应原提案输入参数）**：直接给定过滤漏检率 $\beta_{\text{escape}} \in [0, 1]$，抽样保留指示变量 $Z_{i, \text{escape}} \sim \text{Bernoulli}(\beta_{\text{escape}})$，残余 CHIP 分子数为：
     $$
     m_{i, \text{chip}}^{\text{res}} = Z_{i, \text{escape}} \cdot m_{i, \text{chip}}
     $$
   - **模式 2（机制化白细胞测序深度模拟，强烈推荐作为进阶亮点）**：为什么白细胞对照会漏检 CHIP？因为临床为了省钱，白细胞对照的去重测序深度 $D_{\text{wbc}}$ 往往远低于血浆（例如血浆测 $3,500\times$，白细胞仅测 $500\times$ 或 $1,000\times$）。直接模拟白细胞中观测到的突变读数：
     $$
     n_{i, \text{wbc}} \sim \text{Binomial}\left(D_{\text{wbc}},\; f_{i, \text{chip}}\right)
     $$
     若白细胞过滤规则为“当 $n_{i, \text{wbc}} \ge 2$（或白细胞 VAF 显著高于背景）时将该位点作为 CHIP 剔除”，则当低频 CHIP（例如 $f_{i, \text{chip}} = 0.15\%$）在 $500\times$ 白细胞测序中恰好只抽到 $0$ 或 $1$ 条读数（概率高达 $1 - [1 - e^{-0.75}(1 + 0.75)] \approx 82.7\%$）时，就会自然发生**白细胞漏检逃逸**！这种机制化建模能直接给出“白细胞应该测多深才划算”的定量指导建议。代码中可同时支持这两种模式（通过参数 `wbc_filter_mode: "parametric" | "mechanistic"` 切换）。

3. **汇总生成下游盲测观测矩阵**：
   若某位点在白细胞对照中被识别为 CHIP 并剔除，则将其从该样本的有效追踪集合中移除（或置权重为 0）；对于保留的所有追踪位点，下游判读器仅能看到三元组观测集合：
   $$
   \mathcal{D}_{\text{obs}}^{(s)} = \left\{ \left(D_i,\; n_i,\; \hat{e}_i,\; c_i\right) \right\}_{i=1}^{K_{\text{valid}}}, \quad \text{其中 } n_i = m_{i, \text{tumor}} + m_{i, \text{chip}}^{\text{res}} + m_{i, \text{err}}
   $$

### 第四层：样本级变异判读与阳性/阴性决策层（Sample-level Decision）

判读模型接收 $\mathcal{D}_{\text{obs}}^{(s)}$，输出一个实数连续风险评分 $S^{(s)} \in \mathbb{R}$。随后根据在阴性对照校准集（$TF = 0$）上预先锁定的样本级特异性阈值 $\tau_{\alpha}$（例如确保样本级假阳性率 $\text{FPR} = \alpha = 1\%$），输出二分类判定结果：
$$
\hat{Y}^{(s)} = \mathbb{I}\left(S^{(s)} > \tau_{\alpha}\right) \in \{0, 1\}
$$

---

## 5. 五种拟对比判读模型的严谨数学定义与算法改进

在原提案四种模型的基础上，我们补充了针对 CHIP 干扰极具方法学意义的**模型 C-Robust（截尾稳健联合似然比模型）**，构成完整的五模型评测矩阵。

> **【公平对比铁律：统一阴性校准机制】**
> 许多文献对比方法时不统一假阳性率（例如 A 方法 FPR 是 0.5%，B 方法 FPR 是 8%，然后宣称 B 方法敏感性更高，这是严重的统计学谬误）。在本基准框架中，**必须先生成一组独立的校准阴性队列（Calibration Null Cohort，例如 $N_{\text{cal}} = 10,000$ 例 $TF=0$ 样本），计算每个模型在该队列上的得分分布，取 $(1 - \alpha)$ 分位数（如 $99\%$ 分位数对应 $\text{FPR} = 1\%$）作为该模型的刚性判定阈值 $\tau_{\alpha}$**。对于离散跳变型得分（如模型 A），通过网格搜索位点阈值使经验 $\text{FPR}$ 最接近且不超过 $\alpha$。

### 模型 A：单变异固定阈值与多重检验规则（Single-locus Rule）
这是早期临床液体活检最常用的直观规则（例如：“单位点至少支持 $\ge n_{\min}$ 个去重突变分子，且位点二项检验显著，全样本至少检出 $\ge r$ 个阳性位点”）。
1. 对每个位点 $i$ 计算零假设下的右侧精确二项检验 $p$ 值（使用 `scipy.stats.binom.sf(n_i - 1, D_i, e_hat_i)`，数值精度远高于手动求和）：
   $$
   p_i = \mathbb{P}\left(X \ge n_i \mid X \sim \text{Binomial}(D_i, \hat{e}_i)\right)
   $$
2. 设定硬读数门槛 $n_{\min} \in \{2, 3\}$，定义位点经过 Bonferroni 校正后的显著性得分 $s_i = -\log_{10}(K \cdot p_i) \cdot \mathbb{I}(n_i \ge n_{\min})$。
3. 若要求至少 $r$ 个位点阳性（例如临床常用的 $r=2$，Signatera 经典规则为“至少 2 个位点阳性”），则样本级连续排序得分可直接取**所有位点得分中的第 $r$ 大值（$r$-th order statistic）** $S_{\text{A}}^{(r)} = s_{(K - r + 1)}$：只要第 $r$ 大的位点得分超过校准阈值 $\tau_{\alpha}$，就等价于至少有 $r$ 个位点同时达标！这一数学技巧将离散的“至少 $r$ 个位点”规则完美转化为可精确校准任意 $\text{FPR}$ 的连续评分函数。

### 模型 B：多位点联合汇总泊松检验（Aggregated Multi-locus Count Test）
将患者全部 $K$ 个追踪位点视为一个“超级合并位点（Meta-locus）”，汇聚所有位点上的微弱信号：
$$
N_{\text{obs}} = \sum_{i=1}^{K} n_i, \quad \Lambda_0 = \sum_{i=1}^{K} D_i \hat{e}_i
$$
在无肿瘤且无残余 CHIP 的零假设下，独立泊松随机变量之和严格服从参数为 $\Lambda_0$ 的泊松分布。使用对数生存函数 `scipy.stats.poisson.logsf(N_obs - 1, Lambda_0)` 避免极小 $p$ 值浮点数下溢（Underflow），定义样本连续得分为：
$$
S_{\text{B}} = -\ln \mathbb{P}\left(X \ge N_{\text{obs}} \mid X \sim \text{Poisson}(\Lambda_0)\right)
$$
*(注：当 $N_{\text{obs}} = 0$ 时，$S_{\text{B}} = 0$)*。

### 模型 C：多变异联合对数似然比模型（Joint Log-Likelihood Ratio, Standard LLR）
在候选样本肿瘤分数 $\theta \in [0, 1)$ 下，位点 $i$ 的期望突变分子数为 $\lambda_i(\theta) = D_i (\theta c_i + \hat{e}_i)$。忽略与参数 $\theta$ 无关的阶乘常数项 $-\ln(n_i!)$，全样本对数似然函数及其关于 $\theta$ 的一阶导数（Score Function）分别为：
$$
\ell(\theta) = \sum_{i=1}^{K} \left[ n_i \ln\left(D_i (\theta c_i + \hat{e}_i)\right) - D_i (\theta c_i + \hat{e}_i) \right]
$$
$$
\frac{\partial \ell(\theta)}{\partial \theta} = \sum_{i=1}^{K} \left( \frac{n_i c_i}{\theta c_i + \hat{e}_i} - D_i c_i \right)
$$
**极速数值求解技巧**：
- 首先检查边界条件：计算在 $\theta = 0$ 处的一阶导数 $\left.\frac{\partial \ell}{\partial \theta}\right|_{\theta=0} = \sum_{i=1}^{K} c_i \left(\frac{n_i}{\hat{e}_i} - D_i\right)$。由于 $\ell(\theta)$ 是关于 $\theta$ 的**严格凹函数**（二阶导数 $\frac{\partial^2 \ell}{\partial \theta^2} = -\sum \frac{n_i c_i^2}{(\theta c_i + \hat{e}_i)^2} \le 0$ 恒成立），若 $\left.\frac{\partial \ell}{\partial \theta}\right|_{\theta=0} \le 0$，则全局最大值必在边界 $\hat{\theta}_{\text{MLE}} = 0$，此时直接返回 $S_{\text{LLR}} = 0$，无需启动优化器（这可以跳过 $>90\%$ 的阴性样本优化计算，速度提升 10 倍）！
- 若 $\left.\frac{\partial \ell}{\partial \theta}\right|_{\theta=0} > 0$，调用 `scipy.optimize.brentq` 对一阶导数求根（或 `minimize_scalar(..., bounds=(0, 0.5), method='bounded')`），可在亚毫秒内求得精确全局最优解 $\hat{\theta}_{\text{MLE}}$，输出似然比统计量：
  $$
  S_{\text{C}} = 2 \left[ \ell(\hat{\theta}_{\text{MLE}}) - \ell(0) \right] = 2 \sum_{i=1}^{K} \left[ n_i \ln\left(1 + \frac{\hat{\theta}_{\text{MLE}} c_i}{\hat{e}_i}\right) - D_i \hat{\theta}_{\text{MLE}} c_i \right]
  $$

### 模型 C-Robust（新增方法学亮点）：抗 CHIP 离群截尾联合似然比（Trimmed / Outlier-filtered Joint LLR）
**为什么需要它？** 假设某无肿瘤复发患者（$TF=0$）有 $K=20$ 个追踪位点，其中 19 个位点 $n_i = 0$，但第 1 个位点混入了一个漏检 CHIP（$f_{\text{chip}} = 1\%$，在 $3,000\times$ 深度下产生了 $n_1 = 30$ 个突变分子）。标准模型 B 和模型 C 会被这单个位点的 $30$ 个分子彻底误导，算出来极高的显著性得分，造成严重假阳性。
**优雅的统计学修正**：真实的术后极低频 MRD 在多位点间服从同源成比例的泊松抽样，不可能出现“1 个位点 VAF 高达 $1\%$，而其余 19 个主干位点在 $3,000\times$ 深度下全为 0（其同源概率为 $e^{-19 \times 3000 \times 0.01} = e^{-570} \approx 0$）”的极端失衡现象！
因此在追踪位点数 $K \ge 5$ 时，定义**离群一致性检验与单侧上截尾似然比（Top-1 Trimmed LLR）**：
将所有位点按单点似然贡献或观测信噪比排序，剔除突变读数最高的前 $m_{\text{trim}}$ 个位点（通常当 $K \ge 8$ 时取 $m_{\text{trim}} = 1$，或剔除相对于全样本均值偏离超过泊松 $p < 10^{-4}$ 的孤立离群位点），在剩余 $K - m_{\text{trim}}$ 个位点上重新计算联合似然比 $S_{\text{C-Robust}}$。新手可以通过对比模型 C 与模型 C-Robust，非常直观地体验生信算法设计中“稳健统计学（Robust Statistics）”的威力。

### 模型 D：样本级置换不变特征工程与机器学习分类器（XGBoost）
为确保机器学习适用于任意追踪位点数 $K$ 且具备生物学可解释性，针对每个样本 $\mathcal{D}_{\text{obs}}^{(s)}$ 构造以下 **12 个精确定义的样本级特征**（当 $K < 3$ 时部分离散度特征记为 0）：

1. **`feat_01_total_alt`**：总观测突变分子数 $N_{\text{obs}} = \sum_{i=1}^K n_i$。
2. **`feat_02_expected_bg`**：总期望背景噪声分子数 $\Lambda_0 = \sum_{i=1}^K D_i \hat{e}_i$。
3. **`feat_03_agg_snr`**：汇总泊松对数显著性得分 $S_{\text{B}}$。
4. **`feat_04_llr_full`**：全位点联合似然比统计量 $S_{\text{C}}$。
5. **`feat_05_theta_mle`**：最大似然估计肿瘤分数 $\hat{\theta}_{\text{MLE}}$。
6. **`feat_06_llr_trimmed`**：剔除最高突变计数位点后的残余联合似然比 $S_{\text{C-Robust}}$（极强的抗单点 CHIP 特征）。
7. **`feat_07_pos_breadth_ge1`**：观测到至少 1 个突变分子（$n_i \ge 1$）的位点占比 $\frac{1}{K} \sum_{i=1}^K \mathbb{I}(n_i \ge 1)$（信号覆盖广度）。
8. **`feat_08_pos_breadth_ge2`**：观测到至少 2 个突变分子（$n_i \ge 2$）的位点占比 $\frac{1}{K} \sum_{i=1}^K \mathbb{I}(n_i \ge 2)$。
9. **`feat_09_max_locus_share`**：单一位点最大分子数占全样本总突变分子数的比例：
   $$
   R_{\max} = \frac{\max_{1 \le i \le K} n_i}{\max\left(1,\; \sum_{i=1}^K n_i\right)}
   $$
   （若存在单个高频漏检 CHIP，往往 $N_{\text{obs}}$ 很大且 $R_{\max} \to 1.0$；而真实多位点 MRD 的 $R_{\max}$ 则随位点数分散下降）。
10. **`feat_10_vaf_gini`**：位点观测频率 $v_i = n_i / D_i$ 的基尼不平等系数（Gini Coefficient）：
    $$
    G = \frac{\sum_{i=1}^{K} \sum_{j=1}^{K} |v_i - v_j|}{2 K \sum_{i=1}^{K} v_i + \epsilon} \quad (\epsilon = 10^{-12})
    $$
11. **`feat_11_gof_dispersion`**：在估计值 $\hat{\theta}_{\text{MLE}}$ 下的多位点拟合优度皮尔逊卡方离散统计量（Goodness-of-Fit Chi-square over degrees of freedom）：
    $$
    \chi^2_{\text{GoF}} = \frac{1}{\max(1, K - 1)} \sum_{i=1}^{K} \frac{\left(n_i - D_i(\hat{\theta}_{\text{MLE}} c_i + \hat{e}_i)\right)^2}{D_i(\hat{\theta}_{\text{MLE}} c_i + \hat{e}_i)}
    $$
    **生物学物理意义**：如果信号来自真实的系统性肿瘤 ctDNA，各追踪位点的读数应与各自深度和克隆权重成比例，$\chi^2_{\text{GoF}} \approx 1$；如果信号来自某一个孤立的漏检 CHIP 位点，该位点严重偏离全局均值，会导致 $\chi^2_{\text{GoF}}$ 急剧飙升（$\gg 5$）！
12. **`feat_12_total_hge_screened`**：全样本累计有效筛查单倍体基因组总深度 $\log_{10}\left(\sum_{i=1}^K D_i\right)$。

**XGBoost 训练与严格防泄露协议**：
- **独立训练集构建**：专门随机生成一组与最终评测完全隔离的训练数据集（例如 $20,000$ 例样本：$10,000$ 例阴性样本 $TF=0$ 且包含真实比例的残余 CHIP；$10,000$ 例阳性样本，其 $TF$ 在 $[10^{-6}, 10^{-2}]$ 对数均匀采样且同样伴随随机残余 CHIP）。
- **正则化超参数约束**（防止树模型死记硬背模拟网格数值）：
  `XGBClassifier(n_estimators=150, max_depth=3, learning_rate=0.05, subsample=0.8, colsample_bytree=0.8, min_child_weight=10, eval_metric='logloss', random_state=42)`。
- **校准阶段**：将训练好的 XGBoost 在独立的 $10,000$ 例校准阴性集（Calibration Null Cohort）上预测阳性概率 $S_{\text{D}} = P_{\text{xgb}}(Y=1 \mid \mathbf{x})$，同样取 $99\%$ 分位数锁定 $\text{FPR} = 1\%$ 的决策阈值，确保与统计模型站在完全相同的起跑线上接受最终测试集盲测！

---

## 6. 标准化基准评测体系、$\text{LoD}_{95}$ 拟合与假阴性归因

### 6.1 Probit 回归计算 95% 检出限（$\text{LoD}_{95}$）标准流程
临床体外诊断（IVD）行业标准（CLSI EP17-A2 指南）规定，定性分子检测的检出限（LoD）定义为在给定假阳性率控制下，能够以 **$95\%$ 的概率检出阳性**的最低分析物浓度（即 $\text{LoD}_{95}$）。

具体计算步骤（在 `src/evaluation.py` 中实现）：
1. 在测试集上设置 12 个对数密集梯度的预设肿瘤分数：
   $$
   TF \in \{10^{-6},\; 2\times 10^{-6},\; 5\times 10^{-6},\; 10^{-5},\; 2\times 10^{-5},\; 3.5\times 10^{-5},\; 5\times 10^{-5},\; 7.5\times 10^{-5},\; 10^{-4},\; 2\times 10^{-4},\; 5\times 10^{-4},\; 10^{-3}\}
   $$
   每个梯度独立模拟 $N_{\text{rep}} = 1,000$ 个虚拟患者样本。
2. 对每个浓度梯度 $g$（排除 $TF=0$），记录某模型判定为阳性的样本数 $k_g$ 与总样本数 $N_g$，自变量取 $x_g = \log_{10}(TF_g)$。
3. 使用 `statsmodels.api.GLM` 拟合二项分布 Probit 广义线性模型：
   $$
   \Phi^{-1}\left(\mathbb{P}(\hat{Y} = 1 \mid x)\right) = \beta_0 + \beta_1 x
   $$
   其中 $\Phi^{-1}(\cdot)$ 为标准正态分布的分位数函数。
4. 令检出率等于 $0.95$，对应标准正态分位数 $z_{0.95} = \Phi^{-1}(0.95) \approx 1.644854$，反解对数检出限并还原至原始尺度：
   $$
   \log_{10}(\text{LoD}_{95}) = \frac{1.644854 - \hat{\beta}_0}{\hat{\beta}_1}, \quad \text{LoD}_{95} = 10^{\frac{1.644854 - \hat{\beta}_0}{\hat{\beta}_1}}
   $$
5. 通过非参数 Bootstrap（对每个浓度梯度的样本有放回重抽样 $B = 500$ 次重复拟合）输出 $\text{LoD}_{95}$ 的 $95\%$ 置信区间 $[\text{LoD}_{95, \text{lower}},\; \text{LoD}_{95, \text{upper}}]$。

### 6.2 假阴性（FN）来源的精确双层归因与理论物理下界

对任意给定阳性梯度 $TF > 0$ 下的 $N_{\text{pos}}$ 个真实阳性测试样本，基于第二层记录的真实捕获肿瘤分子总数 $M_{\text{tumor}}^{(s)} = \sum_{i=1}^K m_{i, \text{tumor}}^{(s)}$，每个样本最终必然落入以下 $2 \times 2$ 列联表中的四个互斥单元格之一：

| 底层物理分子状态 \ 算法判定结果 | 算法判定阴性 ($\hat{Y} = 0$) | 算法判定阳性 ($\hat{Y} = 1$) | 行合计（物理边界） |
| :--- | :--- | :--- | :--- |
| **物理零分子** ($M_{\text{tumor}} = 0$) | **$N_{\text{FN, phys}}$（物理采样失败假阴性）** | $N_{\text{lucky\_FP}}$（纯由噪声/CHIP 碰巧触发的伪检出，$\approx \text{FPR} \cdot N_{M=0}$） | $N_{M=0}$ |
| **物理有分子** ($M_{\text{tumor}} \ge 1$) | **$N_{\text{FN, algo}}$（算法判读漏检假阴性）** | **$N_{\text{TP, true}}$（由真实肿瘤信号驱动的真检出）** | $N_{M \ge 1}$ |

由此导出三个核心归因指标：
1. **总假阴性率（Total FNR）**：
   $$
   \text{FNR}_{\text{total}} = \frac{N_{\text{FN, phys}} + N_{\text{FN, algo}}}{N_{\text{pos}}}
   $$
2. **分子采样失败贡献率（Physical Sampling FNR）** 及理论解析对照值：
   $$
   \text{FNR}_{\text{phys}} = \frac{N_{\text{FN, phys}}}{N_{\text{pos}}} \approx (1 - \alpha) \cdot \exp\left(- \bar{D} \cdot K \cdot TF \cdot \bar{c}\right)
   $$
   （该理论指数公式可直接用来对模拟器的正确性做解析校验！）
3. **算法判读漏检贡献率（Algorithmic Calling FNR）** 及**有分子条件检出率（Conditional Sensitivity given Molecule Present）**：
   $$
   \text{FNR}_{\text{algo}} = \frac{N_{\text{FN, algo}}}{N_{\text{pos}}}, \qquad \text{Sens}_{\text{cond}} = \frac{N_{\text{TP, true}}}{N_{M \ge 1}}
   $$
   `Sens_cond` 是剥离了采血量物理限制后，**纯粹衡量生信算法本身从背景噪声中抢救微弱真实信号能力**的黄金指标！

---

## 7. 核心实验矩阵设计（三大科学问题求解方案）

为保证结题报告逻辑严密、结论扎实，规划以下三组正交控制变量基准实验：

### 实验一：Tumor-informed 标准基准下的 $\text{LoD}_{95}$ 决定因素拆解
- **控制设定**：`tracking_mode = "tumor_informed"`，无 CHIP 混杂（$p_{\text{chip}} = 0$），目标样本级 $\text{FPR} = 1\%$。
- **自变量网格**：
  - 追踪位点数 $K \in \{1,\; 5,\; 16,\; 32,\; 64\}$（分别对标 ddPCR 单点检测、小热点组合、Signatera 16 位点定制 Panel、扩展定制 Panel）。
  - 采血与建库规格：
    - 常规单管 + Simplex UMI（$4\text{ mL}$ 血浆，$\bar{D} \approx 3,000\times$，Simplex 错误率谱）；
    - 常规单管 + Duplex UMI（$4\text{ mL}$ 血浆，$\bar{D} \approx 2,000\times$，Duplex 超低错误率谱）；
    - 双管高投入 + Duplex UMI（$10\text{ mL}$ 血浆，$\bar{D} \approx 5,000\times$，Duplex 超低错误率谱）。
- **产出表格**：不同 $(K, \text{采血纠错方案})$ 组合下五种判读模型的 $\text{LoD}_{95}$ 汇总对比大表。

### 实验二：跨越四个数量级 $TF$ 的假阴性双层归因相变分析
- **控制设定**：固定典型术后监测参数（$K = 20$，$\bar{D} = 3,000\times$，Simplex 与 Duplex 两种背景错误率），跨越 $TF \in [10^{-6}, 10^{-3}]$。
- **核心分析**：在每个 $TF$ 梯度上计算 $\text{FNR}_{\text{phys}}$ 与 $\text{FNR}_{\text{algo}}$ 占总假阴性的相对比例：
  $$
  \text{Share}_{\text{phys}}(TF) = \frac{\text{FNR}_{\text{phys}}(TF)}{\text{FNR}_{\text{total}}(TF)}, \qquad \text{Share}_{\text{algo}}(TF) = \frac{\text{FNR}_{\text{algo}}(TF)}{\text{FNR}_{\text{total}}(TF)}
  $$
- **产出洞察**：精确找出“物理采样主导区”向“算法信噪比主导区”切换的**相变临界肿瘤分数 $TF^*$**，定量证明在 $TF < 10^{-5}$ 时升级生信算法为何无效，而在 $TF \in [2\times 10^{-5}, 2\times 10^{-4}]$ 区间内为何算法与 UMI 纠错升级能带来质的飞跃。

### 实验三：固定 Panel / 不完全白细胞过滤下的 CHIP 干扰与过滤真实收益定量评估
- **控制设定**：`tracking_mode = "fixed_panel"`，$K = 30$，样本级 CHIP 携带率 $P_{\text{sample\_chip}} = 30\%$（即约三成患者存在至少 1 个落在检测范围内的 CHIP 克隆）。
- **自变量网格**：
  - 参数化白细胞过滤漏检率 $\beta_{\text{escape}} \in \{0\%,\; 5\%,\; 15\%,\; 30\%,\; 50\%,\; 100\%\}$（或机制化白细胞测序深度 $D_{\text{wbc}} \in \{\infty,\; 2000\times,\; 1000\times,\; 500\times,\; 200\times,\; 0\times\}$）。
- **双重评估视角**：
  1. **未校准冲击测试（Uncalibrated Specificity Shock）**：假设实验室错误地使用无 CHIP 理想基线标定的阈值去判读真实临床含漏检 CHIP 的患者样本，各模型的实际假阳性率 $\text{Actual FPR}$ 会从名义上的 $1\%$ 恶化暴增到多少？（预期标准模型 B 和 C 在 $\beta_{\text{escape}} = 100\%$ 时实际 FPR 会飙升至 $\sim 25\%\text{--}30\%$！）
  2. **重校准敏感性代价（Recalibrated Sensitivity Penalty）**：若在含相同漏检率 CHIP 的真实阴性队列上重新校准阈值以严格守住 $\text{FPR} = 1\%$，对比五种模型的 $\text{LoD}_{95}$ 变化。定量展示为什么标准汇总模型为了迁就 CHIP 假阳性不得不把阈值抬得极高从而导致 $\text{LoD}_{95}$ 严重退化，而 **模型 C-Robust（截尾似然比）** 与 **模型 D（融合离散度特征的 XGBoost）** 能够精准剥离单点 CHIP 假象，在无需高深度白细胞测序的情况下保住绝大部分检出敏感性！

---

## 8. 模块化软件工程架构与核心配置文件模板

### 8.1 项目完整代码树

```text
ctdna-mrd-benchmark/
├── README.md                       # 课题背景、一键安装与全实验复现手册
├── environment.yml                 # Conda 环境定义文件
├── configs/
│   └── benchmark_config.yaml       # 全局生物学参数、实验网格与随机种子配置
├── data/
│   ├── raw/                        # 临时存放 cBioPortal 下载的 MAF 文件（加入 .gitignore）
│   ├── priors/                     # 清洗产出的轻量级先验表（随代码库版本控制）
│   │   ├── nsclc_mut_spectrum.csv  # 肺癌 6 通道突变比例与每样本 SNV 数量分布
│   │   └── error_chip_priors.json  # Simplex/Duplex 错误率与 CHIP VAF 分布参数
│   └── results/                    # 实验产出的 Parquet 中间表与最终 Markdown/CSV 统计表
├── src/
│   ├── __init__.py
│   ├── priors.py                   # MAF 文件清洗、突变频谱提取与先验参数加载器
│   ├── simulator.py                # 四层参数化蒙特卡洛模拟器核心类 (CTDNASimulator)
│   ├── features.py                 # 12 维样本级置换不变聚合特征提取模块
│   ├── models/
│   │   ├── __init__.py
│   │   ├── base.py                 # 统一判读器抽象基类（含 fit_threshold 阴性校准接口）
│   │   ├── single_locus.py         # 模型 A：单变异独立二项检验与第 r 顺序统计量评分
│   │   ├── agg_poisson.py          # 模型 B：多位点汇总泊松对数生存得分
│   │   ├── joint_llr.py            # 模型 C & C-Robust：标准与截尾多变异联合似然比模型
│   │   └── ml_xgboost.py           # 模型 D：XGBoost 分类器训练、预测与 SHAP 重要性导出
│   └── evaluation.py               # Probit LoD95 拟合、Bootstrap 置信区间、FN 双层归因
├── scripts/
│   ├── 01_prepare_priors.py        # 步骤 1：从原始 MAF 生成 data/priors/
│   ├── 02_run_exp1_lod.py          # 步骤 2：运行实验一（位点数、血量与 UMI 模式的 LoD95 基准）
│   ├── 03_run_exp2_fn_attrib.py    # 步骤 3：运行实验二（假阴性物理 vs 算法双层归因分析）
│   └── 04_run_exp3_chip.py         # 步骤 4：运行实验三（CHIP 过滤漏检冲击与稳健模型收益评估）
└── tests/
    └── test_simulator_math.py      # 单元测试：校验泊松零概率解析解、TF=0 下 FPR 校准准确性
```

### 8.2 核心参数配置文件模板（`configs/benchmark_config.yaml`）

将所有生物学假设外置到 YAML 文件中，禁止在代码里写死“魔法数字（Magic Numbers）”：

```yaml
global:
  random_seed: 202604
  target_fpr: 0.01                  # 统一标定样本级假阳性率 1%
  n_calibration_null: 10000         # 阈值标定用独立阴性样本数
  n_eval_per_grid: 1000             # 每个测试参数点模拟样本数
  bootstrap_iters: 500              # LoD95 置信区间重抽样次数

biological_pool:
  plasma_volume_ml: 4.0             # 默认单管血浆体积 (mL)
  hge_per_ml_median: 2000.0         # 每毫升血浆中位单倍体基因组数 (~6.6 ng/mL)
  hge_per_ml_log_sd: 0.35           # 患者间 cfDNA 浓度对数标准差
  clonal_fraction_prob: 0.80        # 主干克隆突变占比 (c_i = 0.5)
  subclonal_c_range: [0.10, 0.35]   # 亚克隆突变 c_i 均匀分布区间

molecular_sampling:
  conversion_efficiency_simplex: 0.45
  conversion_efficiency_duplex: 0.25
  locus_depth_gamma_shape: 10.0     # 位点间捕获深度均一性参数

error_and_chip:
  error_overdispersion_kappa: 10.0  # Beta-Binomial 位点错误率过离散浓度参数
  simplex_error_rates:
    "C>A": 8.0e-5
    "C>T": 6.0e-5
    "T>C": 2.5e-5
    "T>G": 1.2e-5
    "C>G": 1.0e-5
    "T>A": 8.0e-6
  duplex_error_rates:
    "C>A": 3.0e-6
    "C>T": 2.5e-6
    "T>C": 1.0e-6
    "T>G": 5.0e-7
    "C>G": 5.0e-7
    "T>A": 4.0e-7
  chip_sample_prevalence_fixed_panel: 0.30
  chip_sample_prevalence_tumor_informed: 0.005
  chip_log10_vaf_mean: -2.30        # 中位 CHIP VAF ~ 0.5%
  chip_log10_vaf_sd: 0.55
  chip_vaf_bounds: [5.0e-4, 0.15]

tf_evaluation_grid:
  - 0.0
  - 1.0e-6
  - 2.0e-6
  - 5.0e-6
  - 1.0e-5
  - 2.0e-5
  - 3.5e-5
  - 5.0e-5
  - 7.5e-5
  - 1.0e-4
  - 2.0e-4
  - 5.0e-4
  - 1.0e-3
```

---

## 9. 八周手把手执行路线图与每周验收标准

作为带教计划，每周设定清晰的**可交付代码产物（Deliverable）**与**自检数学校验点（Sanity Check）**，学长每周只需花 20~30 分钟核对校验点即可掌控进度：

### 第 1 周：领域文献精读、环境部署与真实肺癌突变先验提取
- **学习任务**：阅读 Newman et al. (2016 iDES)、Zviran et al. (2020 MRDetect) 与 Razavi et al. (2019 CHIP) 三篇奠基性文献的核心方法部分，彻底搞懂 `hGE`、`UMI Duplex`、`Tumor Fraction` 与 `VAF` 的换算关系（例如二倍体杂合主干突变满足 $\text{Expected VAF} = 0.5 \times TF$）。
- **编程任务**：配置 Conda 环境；下载 TCGA-LUAD/LUSC 与 MSK-IMPACT 的 `data_mutations.txt`；完成 `src/priors.py` 与 `scripts/01_prepare_priors.py`。
- **第 1 周验收标准**：成功生成 `nsclc_mut_spectrum.csv`，汇报 TCGA 肺腺癌与肺鳞癌各自的中位 SNV 数，并验证提取出的 6 通道突变比例之和严格等于 $1.0$（且 $C>A$ 通道占比在 $30\%$ 以上）。

### 第 2 周：四层模拟器（第一、二层物理采样）编码与解析理论对标
- **编程任务**：实现 `src/simulator.py` 的第一层（分子池生成）与第二层（分子转化与肿瘤分子二项/泊松抽样），暂将错误率与 CHIP 设为 0。使用 NumPy 二维数组 `(n_samples, K)` 进行向量化抽样，避免写低效的 Python 双重 `for` 循环。
- **第 2 周验收标准（关键数学校验）**：固定常数深度 $D_i = 3000$，$K = 20$，$c_i = 0.5$，模拟 $10,000$ 例 $TF = 5 \times 10^{-5}$ 的样本。此时理论总期望肿瘤分子数为 $\lambda = 3000 \times 20 \times 5\times 10^{-5} \times 0.5 = 1.5$，理论物理零分子概率为 $e^{-1.5} \approx 22.31\%$。检查模拟器输出的 `PHYSICAL_ZERO` 样本比例是否在 $22.31\% \pm 0.8\%$ 以内。若吻合，说明底层采样引擎数学无误！

### 第 3 周：四层模拟器（第三层过离散噪声与 CHIP/WBC 过滤模块）完善及单元测试
- **编程任务**：补齐第三层 Beta-Binomial 局部异质性错误生成与 CHIP 注入/白细胞过滤模块（同时实现参数化 $\beta_{\text{escape}}$ 与机制化 $D_{\text{wbc}}$ 两种过滤方式）；编写 `tests/test_simulator_math.py` 并通过 `pytest`。
- **第 3 周验收标准**：
  1. $10,000$ 个样本（$K=30$）的全流程模拟耗时控制在 **3 秒以内**，内存峰值 $< 500\text{ MB}$。
  2. 检查输出数据结构中严格满足恒等式 `n_obs == m_tumor + m_chip_res + m_err`，无任何 `NaN` 或负数，且固定 `random_seed` 两次运行结果字节级完全一致。

### 第 4 周：统一校准基类开发与传统统计模型（模型 A、模型 B）实现
- **编程任务**：编写抽象基类 `BaseMRDCaller`（统一封装 `score(dataset)`、`fit_threshold(null_dataset, target_fpr=0.01)` 和 `predict(dataset)` 接口）；实现 `SingleLocusCaller`（测试 $r=1$ 和 $r=2$ 两种临床常用规则）与 `AggregatedPoissonCaller`。
- **第 4 周验收标准**：在一组全新的独立测试阴性队列（$5,000$ 例 $TF=0$ 样本）上，验证校准后的模型 A 与模型 B 实测假阳性率均稳定落在 $0.7\% \text{--} 1.3\%$ 预期二项置信区间内。

### 第 5 周：多变异联合似然比模型（模型 C 与抗 CHIP 稳健版 C-Robust）推导与实现
- **编程任务**：编写 `JointLLRCaller` 与 `TrimmedJointLLRCaller`，利用一阶导数符号预判与 `scipy.optimize` 有界寻优求解 $\hat{\theta}_{\text{MLE}}$。
- **第 5 周验收标准**：
  1. 检验无 CHIP 条件下估计值 $\hat{\theta}_{\text{MLE}}$ 在 $TF \in \{10^{-4}, 10^{-3}, 10^{-2}\}$ 下的无偏性（样本均值应非常接近真实预设 $TF$）。
  2. 构造一个人工极端测试用例：$K=20$，前 19 个位点 $n_i=0$，第 20 个位点注入 $n_{20}=40$（模拟单个漏检 CHIP），验证标准模型 C 给出极高分误判阳性，而模型 C-Robust 得分归零正确判阴。

### 第 6 周：12 维聚合特征工程、XGBoost 模型开发与可解释性分析（模型 D）
- **编程任务**：完成 `src/features.py` 中的 12 个置换不变统计特征计算（重点检查基尼系数与 $\chi^2_{\text{GoF}}$ 在全 0 读数样本下的除零保护逻辑）；构建独立训练队列训练 `XGBoostCaller`，输出特征重要性与 SHAP 值统计表。
- **第 6 周验收标准**：检查训练集与独立验证集的 AUC 差距（$\Delta \text{AUC} < 0.01$ 证明无过拟合）；查看特征重要性排名前五的特征，验证在含 CHIP 训练场景下，`feat_06_llr_trimmed`、`feat_11_gof_dispersion` 或 `feat_09_max_locus_share` 是否成功进入核心高权重特征之列。

### 第 7 周：Probit $\text{LoD}_{95}$ 评测管线联调与三大核心实验批量运行
- **编程任务**：完成 `src/evaluation.py`（Probit GLM 拟合、Bootstrap 置信区间与假阴性双层归因）；编写并运行 `02_run_exp1_lod.py`、`03_run_exp2_fn_attrib.py`、`04_run_exp3_chip.py`，将全部统计结果保存为整洁的 CSV 与 Markdown 汇总表。
- **第 7 周验收标准**：检查磁盘总占用（确认 $< 5\text{ GB}$）；核查所有 Probit 回归模型的收敛状态，确保极端参数组合（如 $K=1$ 无法在测试区间内达到 $95\%$ 检出时）具备合理的边界标记（如标记为 `> 1.0e-3`）而不抛出崩溃异常。

### 第 8 周：结果深度复盘、学术级方法学报告撰写与代码开源归档
- **收尾任务**：整理代码注释与 `README.md`；按照标准计算生物学方法学论文格式（Abstract, Introduction, Mathematical Formulation, Simulation Benchmark Design, Results, Discussion, Reproducibility）撰写完整结题报告。
- **第 8 周最终交付物**：
  1. 一键可复现、带单元测试的纯净 GitHub/GitLab 代码仓库；
  2. 三大核心实验的完整定量基准对比表；
  3. 一份逻辑自洽、可直接用于课题组汇报甚至扩展投递生物信息学方法学期刊（如 *Bioinformatics*, *Briefings in Bioinformatics*, *NAR Genomics and Bioinformatics*）的研究报告初稿。

---

## 10. 常见踩坑预警与质量控制清单（QC Checklist）

新手在编写统计模拟代码时极易掉入以下五个隐蔽陷阱，带教时请重点把关：

1. **浮点数下溢陷阱（Floating-point Underflow）**：
   当某位点出现较高突变读数（如漏检 CHIP $n_i = 25$，期望背景 $D_i \hat{e}_i = 0.01$）时，常规生存函数 `1.0 - cdf(24)` 会因为 `cdf(24)` 在双精度浮点数中等于 `1.0000000000000000` 而算出 `p_val = 0.0`，进而取对数时报错 `-inf`！
   - **正确写法**：全程调用 SciPy 专用的对数生存函数 `scipy.stats.poisson.logsf(k - 1, mu)` 和 `scipy.stats.binom.logsf(k - 1, n, p)`，直接在对数域运算。
2. **全零样本边界除零异常（Zero-division Edge Cases）**：
   在极低 $TF$ 或阴性对照队列中，大量样本所有追踪位点的突变计数全为 0（即 $\forall i, n_i = 0$）。在计算基尼系数、`max_locus_share` 和 $\chi^2_{\text{GoF}}$ 时，必须显式判断 `if total_alt == 0:` 并赋予合理的物理默认值（如离散度设为 `0.0`），严禁产生 `NaN` 污染下游树模型。
3. **误用同一批阴性样本既做阈值校准又算测试集 FPR**：
   必须生成**两批完全独立随机种子**的 $TF=0$ 样本：第一批（Calibration Set）专门用于确定阈值 $\tau_{\alpha}$；第二批（Test Null Set）用于客观报告该阈值在未知阴性样本上的实际假阳性率 $\text{Empirical FPR}$。
4. **混淆单倍体等价物（hGE）、VAF 与肿瘤分数（TF）的 2 倍关系**：
   在二倍体正常细胞背景与二倍体纯杂合体细胞突变（1 条突变等位基因 + 1 条野生型等位基因，克隆乘数 $c_i = 0.5$）假设下，当肿瘤分数 $TF = 0.01$（即 $1\%$ 的游离 DNA 来自肿瘤细胞）时，该杂合突变位点的期望等位基因频率 $\text{VAF} = 0.5 \times 0.01 = 0.005$（即 $0.5\%$）。只有纯合突变或伴随杂合性缺失（CN-LOH）时才有 $c_i = 1.0$。务必在代码中保持 $f_{i,\text{tumor}} = TF \cdot c_i$ 定义前后完全统一。
5. **Probit 回归在全 0% 或全 100% 梯度过多时的完全分离（Complete Separation）数值不稳**：
   拟合 Probit 曲线求 $\text{LoD}_{95}$ 时，应截取检出率处于 $(0.01, 0.999)$ 过渡区间及其紧邻边界的有效浓度梯度点进行拟合，能显著提升 GLM 最大似然收敛的稳定性。

---

## 11. 核心参考文献（附方法学对标价值说明）

以下 10 篇经典文献构成了本课题完整的生物学先验与统计学理论基石：

1. **Newman, A. M. et al.** Integrated digital error suppression for improved detection of circulating tumor DNA. *Nature Biotechnology* **34**, 547–555 (2016).
   - *对标价值*：提出了经典的 **iDES CAPP-Seq** 框架，系统测定了游离 DNA 体外鸟嘌呤氧化损伤（$G>T$ / $C>A$）等 12 类碱基替换背景错误谱，是本计划第三层异质性背景错误率参数的直接来源。
2. **Abbosh, C. et al.** Phylogenetic ctDNA analysis depicts early-stage lung cancer evolution. *Nature* **545**, 446–451 (2017) & **Abbosh, C. et al.** Tracking early lung cancer metastatic dissemination in TRACERx using ctDNA. *Nature* **616**, 553–562 (2023).
   - *对标价值*：**TRACERx 肺癌术后 MRD 里程碑研究**，确立了 NSCLC 术后 Tumor-informed 多位点定制追踪的临床基准、术后极低 ctDNA 丰度分布特征及物理采血量限制。
3. **Zviran, A. et al.** Genome-wide cell-free DNA mutational integration enables ultra-sensitive cancer monitoring. *Nature Medicine* **26**, 1114–1124 (2020).
   - *对标价值*：提出了 **MRDetect** 核心数学思想——当单管血浆去重深度受限于几千个基因组拷贝时，通过增加追踪突变位点广度（Site Integration）而非单纯堆叠单点测序深度来突破检出限，完美印证本课题实验一与实验二的数学规律。
4. **Razavi, P. et al.** High-intensity sequencing reveals the sources of plasma circulating cell-free DNA variants. *Nature Medicine* **25**, 1928–1937 (2019).
   - *对标价值*：通过对肿瘤组织、血浆 cfDNA 与配对白细胞进行超深度测序，证明了血浆中绝大多数低频体细胞突变实际上源于**克隆性造血（CHIP）**（包括 *TP53* 等肿瘤重叠基因），是本课题 CHIP 混杂与白细胞配对过滤建模的核心临床依据。
5. **Bolton, K. L. et al.** Cancer therapy shapes the fitness landscape of clonal hematopoiesis. *Nature Genetics* **52**, 1219–1226 (2020).
   - *对标价值*：大规模刻画了实体瘤患者中 CHIP 的基因分布（*DNMT3A*, *TET2*, *PPM1D*, *TP53* 等）与克隆丰度先验（MSK-CH 公开队列数据源）。
6. **Kurtz, D. M. et al.** Enhanced detection of minimal residual disease by targeted sequencing of phased variants in circulating tumor DNA. *Nature Biotechnology* **39**, 1537–1547 (2021).
   - *对标价值*：提出了 **PhasED-Seq**，深入剖析了 Duplex UMI 的分子回收率折损与超低背景错误率之间的权衡（即本计划第二层 $\eta$ 与第三层 $e_i$ 的经典工程博弈）。
7. **Chaudhuri, A. A. et al.** Early detection of molecular residual disease in localized lung cancer by circulating tumor DNA profiling. *Cancer Discovery* **7**, 1394–1403 (2017).
   - *对标价值*：肺癌根治性治疗后早期 MRD 时间窗临床队列数据参考，定义了术后分子残留病灶的临床效应规模。
8. **Kennedy, S. R. et al.** Detecting ultralow-frequency mutations by Duplex Sequencing. *Nature Protocols* **9**, 2586–2606 (2014).
   - *对标价值*：双链分子标签（Duplex UMI）一致性纠错的理论错误率下界（$< 10^{-6}$）与建库转化效率基准文献。
9. **Wan, J. C. M. et al.** ctDNA monitoring using patient-specific sequencing and integration of variant reads. *Science Translational Medicine* **12**, eaaz8084 (2020).
   - *对标价值*：提出了 **INVAR**（Integration of Variant Reads）似然整合框架，按照位点特异性背景错误率与肿瘤组织克隆先验进行加权联合似然比检验，与本计划中的**模型 C（Joint LLR）**直接对应。
10. **CLSI (Clinical and Laboratory Standards Institute).** *Evaluation of Detection Capability for Clinical Laboratory Measurement Procedures; Approved Guideline—Second Edition (EP17-A2).* Wayne, PA: CLSI (2012).
    - *对标价值*：分子诊断检出限（LoB / LoD）测算的国际权威统计准则，确立了基于假阳性率标定与 **Probit 回归计算 $\text{LoD}_{95}$** 的行业金标准方法。