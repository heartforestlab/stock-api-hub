# stock-api-hub

**A 股公开数据接口统一封装库** — 一套模型，调用东方财富 / 腾讯 / 新浪 / 网易 / 同花顺 / 雪球多家数据源。

[![Stars](https://img.shields.io/github/stars/heartforestlab/stock-api-hub?style=social)](https://github.com/heartforestlab/stock-api-hub/stargazers)
[![Forks](https://img.shields.io/github/forks/heartforestlab/stock-api-hub?style=social)](https://github.com/heartforestlab/stock-api-hub/network/members)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776ab?logo=python)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](./LICENSE)
[![Requests](https://img.shields.io/badge/dependencies-requests-orange)](./requirements.txt)

> 🌟 **如果这个项目帮你省下了翻文档、调接口的时间，请在右上角点一个 Star ⭐️ 吧！** 你的每一个 Star，都是我持续维护接口、跟进上游变更的最大动力。

> 📄 **转载 / 引用 / 二次开发请注明出处**：原作者 [@heartforestlab](https://github.com/heartforestlab)，原仓库 [github.com/heartforestlab/stock-api-hub](https://github.com/heartforestlab/stock-api-hub)，并保留版权与免责声明。详见文末「版权、署名与转载规范」。数据版权归各平台所有。

> ⚠️ **免责声明**：本库封装的是各网站网页/App 前端使用的**公开异步接口**，并非官方开放 API，与这些平台无关联或授权。接口无 SLA，可能随时变更、限频或失效。仅供个人学习与技术研究，**不构成投资建议**。商用/实盘请采购持牌商业数据源。

---

## 为什么用它

不同平台的行情接口在**代码格式、字段编号、编码、数值单位**上差异巨大：

- 东财 `secid=1.600519`、`stock/get` 现价是 `f43`，`clist/get` 现价却是 `f2`
- 腾讯返回 GBK 文本 `v_sh600519="1~贵州茅台~..."` 按 `~` 索引取值
- 新浪快照成交量的单位是**股**，腾讯是**手**，东财 K 线也是**手**
- 雪球所有接口必须带 `xq_a_token` cookie

`stock-api-hub` 屏蔽这些差异，统一输出 `Quote` / `Bar` / `CapitalFlow` 数据模型，并提供**自动降级**：主源失败自动切换备用源。

## 特性

- ✅ **统一数据模型**：`Quote`（快照）、`Bar`（K线）、`CapitalFlow`（资金流），统一单位与字段名
- ✅ **自动降级**：行情默认按 东财 → 腾讯 → 新浪 → 网易 依次尝试
- ✅ **代码规范化**：`600519` / `sh600519` / `SH.600519` 自动识别并转换为各平台格式
- ✅ **内置防护**：TTL 缓存、最小请求间隔（防风控）、超时与重试
- ✅ **覆盖多源**：实时快照、K线、分时、资金流、榜单、涨停池、龙虎榜、财报、复权因子
- ✅ **纯标准库 + requests**：无重型依赖，Python 3.10+ 可用

## 安装

```bash
pip install -r requirements.txt
```

或（作为包安装）：

```bash
pip install .
```

## 快速开始

```python
from stockapi import StockAPI

api = StockAPI()

# 实时快照：自动按 东财→腾讯→新浪→网易 降级
q = api.quote("600519")
print(q.name, q.price, q.pct_chg, q.provider)

# 日线 K 线：统一为 Bar 对象（volume=股, amount=元）
bars = api.kline("600519", limit=60)
print(bars[-1].as_dict())
```

## 单独使用某个平台

```python
from stockapi import EastMoneyProvider, TencentProvider, XueqiuProvider

em = EastMoneyProvider()
print(em.quote("sh600519").price)            # 东财快照
print(em.capital_flow("600519").as_dict())   # 资金流
print(em.dragon_tiger("2026-11-27"))         # 龙虎榜

tx = TencentProvider()
print(tx.kline("sh600519", period="week"))   # 腾讯周线

xq = XueqiuProvider()                        # 自动获取匿名 token
print(xq.quote("600519").price)
```

更多示例见 [`examples/`](./examples/)。

## 支持的平台与数据

| 平台 | 快照 | K线 | 分时 | 资金流 | 榜单/财报 | 鉴权 |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| 东方财富 | ✅ | ✅ | ✅ | ✅ | 板块/涨停池/龙虎榜/财报 | 免 token，按 IP 限流 |
| 腾讯财经 | ✅五档 | ✅复权 | ✅ | ✅简版 | 榜单 | 完全免 token/cookie，GBK |
| 新浪财经 | ✅五档 | ✅ | ✅ | ✅日序列 | 复权因子 | 需 Referer，GBK |
| 网易财经 | ✅五档 | ✅CSV全量 | — | ⚠️当日 | — | 免 token，GBK CSV |
| 同花顺 | — | ✅ | — | — | 人气榜/涨停原因 | 需 Referer+Cookie，限频严 |
| 雪球 | ✅ | ✅ | ✅ | ✅ | 财报/热帖 | **需 xq_a_token**（自动获取） |

完整接口清单（URL / 参数 / 字段 / 单位换算 / 陷阱）见 [`docs/数据源清单.md`](./docs/数据源清单.md)。

## 统一数据模型

所有 provider 返回相同结构，字段口径统一：

```python
Quote(
    symbol="sh600519", name="贵州茅台",
    price=1500.0, prev_close=1490.0, open=..., high=..., low=...,
    change=10.0, pct_chg=0.67,
    volume=...,   # 统一为「股」
    amount=...,   # 统一为「元」
    turnover=..., timestamp=..., provider="eastmoney",
)
```

每个模型都保留 `raw` 字段存放上游原始返回，便于核对与回溯。

## 代码格式

库内部统一使用 `sh600519` 形式，各平台转换自动完成：

| 输入写法 | 内部格式 | 东财 secid | 腾讯 | 同花顺 | 雪球 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `600519` / `sh600519` / `SH.600519` | `sh600519` | `1.600519` | `sh600519` | `hs_600519` | `SH600519` |

## 测试

```bash
# 离线单元测试（代码规范化、数据模型）
pytest tests/test_symbols.py tests/test_models.py -v

# 真实接口连通性测试（需联网，失败自动跳过）
pytest tests/test_providers_live.py -v -s
```

> 连通性测试访问真实公开接口，可能因网络、风控或接口变更而失败，仅用于人工核对接口是否仍可用，不作为 CI 强校验。

## 项目结构

```
stock-api-hub/
├── stockapi/
│   ├── __init__.py          # StockAPI 统一门面（自动降级）
│   ├── models.py            # Quote / Bar / CapitalFlow 数据模型
│   ├── exceptions.py        # 异常定义
│   ├── providers/           # 各平台接口封装
│   │   ├── eastmoney.py
│   │   ├── tencent.py
│   │   ├── sina.py
│   │   ├── netease.py
│   │   ├── ths.py
│   │   └── xueqiu.py
│   └── utils/               # HTTP 会话、缓存、限频、代码规范化
├── examples/                # 使用示例
├── tests/                   # 单元测试 + 连通性测试
├── docs/数据源清单.md        # 完整接口清单（含其他平台附录）
├── assets/                  # 打赏收款码（微信 / 支付宝）
└── README.md
```

## 工程实践说明

- **缓存**：`TTLCache` 线程安全内存缓存，避免重复请求
- **限频**：`RateLimiter` 保证最小请求间隔，降低触发平台风控概率
- **重试**：`requests` + `urllib3 Retry`，对 429/5xx 指数退避
- **校验**：各 provider 对返回字段做基本校验，异常统一抛 `ParseError`
- **降级**：`StockAPI.quote()` / `.kline()` 自动遍历数据源，返回首个成功结果

## 合规与风险

1. 所有接口均为**网页前端公开接口，非官方开放 API，无 SLA**。
2. 请遵守目标平台的服务条款与 robots 规则，控制请求频率，勿高频抓取。
3. 数据可能有延迟、缺失或错误，本库不做实时性/准确性保证。
4. 仅供个人研究学习，**严禁商用与实盘决策**。
5. 商用请使用持牌数据源：东财 Choice、同花顺 iFinD、Wind、交易所 Level-2 授权数据等。

## 贡献

欢迎提交 Issue 和 PR：

- 修复失效接口 / 补充字段解析
- 新增平台 provider（可参考现有实现）
- 完善文档与测试

提交前请确保离线单元测试通过。

---

## ⭐ 欢迎 Star 与交流共建

开源不易，如果 `stock-api-hub` 帮你少踩了几个接口的坑、少写几十行解析代码：

- 动动手指点个 **Star ⭐️**，让更多人看到它：[github.com/heartforestlab/stock-api-hub](https://github.com/heartforestlab/stock-api-hub)
- 有新的数据源、接口修复建议，欢迎提 [Issue](https://github.com/heartforestlab/stock-api-hub/issues) 或 PR，一起把接口清单维护得更全、更稳
- 也欢迎在 GitHub 上 Follow 我，后续会持续跟进上游接口变更

你的每一个 Star、每一次反馈，都是我继续维护下去的理由。🙏

## ☕ 请我喝杯咖啡

如果这个项目确实帮到了你，想请作者喝杯咖啡，可以扫码支持一下：

<table>
  <tr>
    <td align="center">
      <img src="./assets/wechat_pay.jpg" alt="微信收款码" width="220" /><br />
      <sub><b>微信</b></sub>
    </td>
    <td align="center">
      <img src="./assets/alipay.jpg" alt="支付宝收款码" width="220" /><br />
      <sub><b>支付宝</b></sub>
    </td>
  </tr>
</table>

> 打赏完全自愿，不影响任何功能使用。你的鼓励会化作我更新接口、修复问题、补充新平台的动力。再次感谢！☕️

---

## 版权、署名与转载规范

### 1. 版权归属

- 本项目的**源代码、文档、接口封装逻辑**版权归作者 **heartforestlab** 所有，自 2026 年起生效。
- 本项目的**代码**采用 [MIT License](./LICENSE) 授权。MIT 属于宽松许可，允许使用、复制、修改、合并、发布、分发、再许可及出售副本，但**必须保留原始版权声明与许可文本**。
- 本项目封装的**第三方数据接口**（东方财富、腾讯财经、新浪财经、网易财经、同花顺、雪球等）所返回的行情、财务、资讯等数据的**知识产权归各平台所有**。本项目仅对公开接口做技术封装，**不拥有、不复制、不转售**任何原始数据，也**不代表**与上述平台存在任何授权、合作、关联或背书关系。
- 文中出现的平台名称、商标、标识归各自权利人所有，此处仅作技术说明性引用。

### 2. 转载、引用与二次开发要求

欢迎大家在遵守以下规范的前提下转载、引用或基于此项目二次开发：

1. **保留署名与出处**：以任何形式（文章、教程、博客、视频、代码仓库、衍生作品等）转载或引用本项目内容时，请**显著标注原作者 [@heartforestlab](https://github.com/heartforestlab)**，并**注明原始仓库出处**：`https://github.com/heartforestlab/stock-api-hub`。
2. **保留版权声明**：不得删除、篡改本项目的版权声明、免责声明与 LICENSE 文件；分发或衍生作品须附带这些声明。
3. **衍生作品标注**：基于本项目修改、二次开发或再发布的项目，请在 README 或显著位置说明"基于 stock-api-hub 修改/衍生"，并保留原仓库链接。
4. **禁止冒充**：不得以本项目名义对外提供收费服务，不得声称本项目获得任何数据平台的官方授权。
5. **数据合规**：本项目数据来自公开接口，使用者须自行遵守目标平台的服务条款与 robots 规则；**商用、实盘或高频场景请采购具备数据授权的商业数据源**（东财 Choice、同花顺 iFinD、Wind、交易所 Level-2 等），本项目不承担相关合规责任。

> 上述第 1–4 项署名要求是作者对项目署名与出处的**明确请求与约定**。由于代码采用 MIT 宽松许可，这些条款在法律性质上属于署名约定而非对 MIT 授权的限制；作者恳请每位使用者自觉遵守，以尊重开源劳动成果。

### 3. 免责声明

- 本项目仅供**个人学习与技术研究**使用，**不构成任何投资建议**。
- 数据来自公开接口，可能存在延迟、缺失或错误，本项目**不做实时性、完整性、准确性保证**。
- 因使用或无法使用本项目所产生的一切直接或间接后果，由使用者自行承担。

---

## License

- **代码许可**：[MIT License](./LICENSE) © 2026 heartforestlab
- **数据版权**：各行情平台所有，详见上文「版权归属」
- 转载与引用请遵循上文「转载、引用与二次开发要求」。
