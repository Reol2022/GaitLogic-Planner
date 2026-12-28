# GaitLogic RAG 2.0 知识来源与授权清单

> 对应语料清单：`knowledge/manifests/corpus-v2.json`（`root_hash: a7f526077e8cdad6655492f8467bc3171630e71124dcb54d4b32132dcdefc126`）  
> 冻结基线清单：`knowledge/manifests/corpus-v1.json`（保留原样未修改）  
> 权威来源注册表：[`knowledge/sources/training-sources.yaml`](../../knowledge/sources/training-sources.yaml)

## 1. 统计概览（51 来源 / 43 可入库 / 83 文档 / 118 知识卡）

| 核验状态 | 数量 | 入库权限 | 说明 |
|---|---:|---|---|
| `VERIFIED_INGESTIBLE` | **43** | `ALLOWED_FULL_TEXT` (1) / `ALLOWED_SUMMARY_ONLY` (42) | 31 项被至少 1 篇文档作为主来源引用、41 项被至少 1 张知识卡引用（10 项仅卡片引用）、2 项（`iaaf-2019-nutrition-athletics`、`issn-2018-sports-nutrition-review`）仅在综合文档正文引用尚未单独建卡 |
| `METADATA_ONLY_REGISTERED` | **6** | `METADATA_ONLY` | 商业训练专著，仅登记书目元数据（ISBN/作者/年份），**禁止全文入库与再分发** |
| `PENDING_LEGAL_SOURCE` | **2** | `METADATA_ONLY` | 稀缺官方教练手册或待整合公开文章，待人工提供合法原始资料 |
| **合计** | **51** | — | — |

### 知识卡分层审核状态（明确区分自动校验与人工专业审核）

| 状态 | `verification_stage` | 数量 | `human_expert_reviewed` | 说明 |
|---|---|---:|---|---|
| `VERIFIED` | `AUTO_PRIMARY_SOURCE_MATCHED` | **63** | `false` | 具可核验 DOI/PMID 原始文献支撑；仅 2 张 Foster (2001) 公式卡标记 `allow_deterministic_rule: true` |
| `SECONDARY_REFERENCE` | `SECONDARY_SUMMARY_ONLY` | **50** | `false` | 历史 v1 摘要/书目总结（默认不作为权威主证据进入运行时检索，需显式开启） |
| `CANDIDATE_UNREVIEWED` | `AUTO_STRUCTURAL_ONLY` | **5** | `false` | 因底层依赖商业专著/待合法资料降级（`phys-tinman-cv-practice`、`sys-hansons-cumulative-fatigue`、`sys-traditional-32km-long-run`、`sys-marathon-long-run-tradeoff`、`sys-adaptive-hudson-magness`），运行时严格阻断 |
| **合计** | — | **118** | **0 / 118 人工审核** | 本轮未执行人工运动科学专家审核 |

## 2. 已核验可入库核心来源（节选与分类）

- **原创与既有 Daniels 摘要（5 项）**：`gaitlogic-original-training-principles`、`daniels-running-formula-summary`（4th Ed）、`daniels-running-formula-3rd-edition-cn-summary`（3rd Ed CN）、`public-endurance-guidance-summary`、`running-strength-consensus-summary`。
- **生理与阈值（3 项）**：Joyner & Coyle (2008, `10.1113/jphysiol.2007.143834`)、Faude et al. (2009, `10.2165/00007256-200939060-00003`)、Jones et al. (2010, `10.1249/MSS.0b013e3181d9cf7f`)。
- **训练强度分布与精英体系（6 项）**：Seiler (2010, `10.1123/ijspp.5.3.276`)、Stoggl & Sperlich (2014, `10.3389/fphys.2014.00033`)、Kenneally et al. (2018, `10.1123/ijspp.2017-0327`)、Casado et al. (2022, `10.1123/ijspp.2021-0435`)、Casado et al. (2023, `10.3390/ijerph20053782`)、Haugen et al. (2022, `10.1186/s40798-022-00438-7`)、Tjelta (2016, `10.1177/1747954115624813`)。
- **间歇、负荷与损伤（7 项）**：Billat (2001 I/II)、Foster et al. (2001)、Soligard et al. (2016 IOC)、Gabbett (2016)、Impellizzeri et al. (2020)、Nielsen et al. (2014)、Videbaek et al. (2015)。
- **恢复、比赛策略与减量（7 项）**：Meeusen et al. (2013 ECSS/ACSM)、Plews et al. (2013)、Buchheit (2014)、Saw et al. (2016)、Abbiss & Laursen (2008)、Mujika & Padilla (2003)、Bosquet et al. (2007)。
- **跑步经济性、力量、营养、环境与特殊人群（11 项）**：Barnes & Kilding (2015)、Blagrove et al. (2018)、ACSM/AND/DC (2016)、IAAF (2019)、ISSN (2018)、Jeukendrup (2014)、ACSM Sawka (2007)、Racinais et al. (2015)、ACSM Castellani (2006)、Levine & Stray-Gundersen (1997)、IOC Mountjoy REDs (2023)、McNulty et al. (2020)、Tanaka & Seals (2008)。

完整 DOI/PMID/PMCID/License 字段以 `knowledge/sources/training-sources.yaml` 为唯一权威源。

## 3. 尚缺失/仅登记元数据资料（开源与版权边界）

| source_id | 书名/来源 | 状态 | 说明 |
|---|---|---|---|
| `pfitzinger-advanced-marathoning-meta` | *Advanced Marathoning* (ISBN 978-0736074605) | `METADATA_ONLY_REGISTERED` | 商业书籍，未入库全文 |
| `hansons-marathon-method-meta` | *Hansons Marathon Method* (ISBN 978-1937715489) | `METADATA_ONLY_REGISTERED` | 商业书籍，未入库全文 |
| `lydiard-running-with-lydiard-meta` | *Running with Lydiard* (ISBN 978-1841260266) | `METADATA_ONLY_REGISTERED` | 商业书籍，核心原理已由 Tjelta 2016 等综述支撑 |
| `magness-science-of-running-meta` | *The Science of Running* (ISBN 978-0615942940) | `METADATA_ONLY_REGISTERED` | 商业书籍，未入库全文 |
| `hudson-fitzgerald-run-faster-meta` | *Run Faster from the 5K to the Marathon* (ISBN 978-0767928229) | `METADATA_ONLY_REGISTERED` | 商业书籍，未入库全文 |
| `fitzgerald-80-20-running-meta` | *80/20 Running* (ISBN 978-0451470881) | `METADATA_ONLY_REGISTERED` | 商业书籍，底层极化证据已由 Seiler 2010 / Stoggl 2014 支撑 |
| `arcelli-canova-marathon-iaaf-meta` | *Marathon Training: A Scientific Approach* (1999) | `PENDING_LEGAL_SOURCE` | 官方稀缺手册（无 ISBN），待合法渠道补充 |
| `tinman-critical-velocity-note` | Critical Velocity — Tom Schwartz | `PENDING_LEGAL_SOURCE` | 公开教练评论集，生理边界已由 Jones et al. 2010 支撑 |

## 4. 严禁入仓内容

- 商业书籍受限全文与不允许再分发的论文 PDF 全文；
- 私有受限语料派生索引；
- 真实用户训练/聊天/恢复数据及 Runner Memory；
- API 密钥、数据库凭据与生产部署配置。
