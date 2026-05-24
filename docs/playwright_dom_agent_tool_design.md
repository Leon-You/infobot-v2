# Playwright 页面探索与抓取 Agent 功能设计

## 目标

设计一个 agent 功能，使 agent 能通过控制和探索浏览器页面，找到用户想要的信息在页面中的具体位置，并形成可复用的 Playwright 自动化抓取脚本。

该文档不是设计一个独立 tool，而是设计一个完整的 agent 能力。底层可以有本地 Playwright 执行能力，例如运行 agent 生成的 probe 脚本，但这只是实现手段。功能最终产出是自动化信息抓取脚本。

## 核心原则

非必要不增加机制，避免系统过度设计。

agent 不应该为每一类信息写固定规则，例如 `extract_price`、`extract_rating`、`extract_author`。真实需求会覆盖商品信息、文章信息、表格字段、下载链接、政策日期、公司地址、招聘薪资等大量不同页面信息，固定规则很难泛化。

更合理的方式是：

1. agent 先明确用户到底要什么信息。
2. agent 通过浏览器探索页面，找到这些信息在页面上的位置。
3. agent 根据已确认的信息位置生成抓取脚本。
4. agent 运行脚本验证结果。
5. 验证正确后保存脚本。

## 功能分阶段

整个功能分成两个大阶段。

第一阶段：明确用户信息需求，并探索页面中信息的具体位置。

第二阶段：基于明确需求和已定位的信息位置，生成、运行、修正并保存 Playwright 抓取脚本。

这两个阶段不是简单的线性流程。第一阶段内部可能交叉进行：agent 先询问用户要抓什么信息，然后探索页面；探索后发现页面上存在多个相似字段或歧义，再继续询问用户具体细节。

例如用户说“抓取商品价格”，agent 探索页面后可能发现：

- 当前售价
- 原价
- 会员价
- 优惠后价格
- 推荐商品价格
- 运费

这时 agent 应该进一步确认用户要哪一个，而不是直接猜一个 selector。

## 第一阶段：明确需求与页面定位

第一阶段的目标是形成一份可执行的定位结论：

```text
用户要抓取哪些字段
每个字段的语义定义是什么
每个字段在页面上的具体位置是什么
每个字段应该使用什么 selector 或定位策略
这些 selector 是否经过验证
```

定位结论先不要过早设计成固定 JSON schema。第一版让 agent 用文字总结即可，重点是把用户需求、页面探索发现、字段位置和验证情况讲清楚。等真实使用中出现稳定复用需求，再考虑结构化 extraction plan。

### 需求澄清

agent 需要先理解用户的目标，包括：

- 页面 URL 或页面集合。
- 要抓取的字段。
- 字段含义，例如“价格”是当前售价、原价还是优惠后价格。
- 是否需要列表、多条记录或单个详情页信息。
- 是否需要点击、滚动、切换 tab、选择地区、登录态等前置操作。
- 输出格式，例如 JSON、CSV、数据库记录或脚本内返回 dict。

如果用户需求已经足够明确，agent 不需要额外提问，应该直接进入页面探索。

如果需求存在歧义，agent 应该提出具体问题。问题应来自页面探索或用户表达中的不确定点，而不是泛泛询问。

### 页面探索

agent 通过 Playwright 控制浏览器页面进行探索。探索可以包括：

- 打开页面。
- 等待页面渲染和网络空闲。
- 关闭弹窗。
- 点击 tab、筛选项、展开按钮。
- 滚动页面触发懒加载。
- 提取可见文本。
- 查看局部 DOM。
- 获取某个节点的 `outerHTML`。
- 验证 selector 匹配数量和文本。
- 截图辅助判断。

探索脚本可以是 agent 动态生成的 probe。probe 的返回形式不应被底层执行能力固定，应该由 agent 根据当前探索目标决定。

探索脚本返回什么信息、使用什么结构，都由 agent 在脚本里根据当前探索目标定义。

如果结构化返回更适合推理，probe 可以返回候选节点列表：

```json
{
  "candidates": [
    {
      "text": "Ships by May 28",
      "selector": "[data-testid='delivery-date']",
      "outerHTML": "<span data-testid=\"delivery-date\">Ships by May 28</span>",
      "visible": true
    }
  ]
}
```

如果 agent 需要更细致的信息，probe 也可以返回 raw HTML、某个节点的 `outerHTML`、页面脚本中的 JSON 状态、完整文本或截图路径。

### Python 与浏览器 JS 的分工

agent 生成的 probe 可以使用 Python Playwright 编排浏览器操作，但 DOM 批量分析应优先放到浏览器 JS 侧完成。

推荐分工：

- Python 侧负责打开页面、点击、输入、等待、滚动、切换 tab、处理弹窗、验证 selector、组织多次探索结果。
- 浏览器 JS 侧负责批量读取 DOM、样式、位置、文本、`outerHTML`、页面状态等信息。

也就是说，Python 是控制面，`page.evaluate` 中执行的 JavaScript 是页面内分析面。

原因是浏览器 JS 可以直接访问真实运行时 DOM：

- `document.querySelectorAll(...)`
- `window.getComputedStyle(el)`
- `el.getBoundingClientRect()`
- `el.innerText`
- `el.outerHTML`
- 页面内 JSON 状态

这样可以避免 Python 侧逐个 locator 调用带来的大量跨进程通信，也能拿到 raw HTML 解析拿不到的运行时信息，例如可见性、布局位置、计算样式和动态渲染后的文本。

### 定位结论

第一阶段结束时，agent 应该用文字总结定位结论。例如：

```text
用户确认要抓取商品当前售价和商家名称。

页面上同时存在当前售价、原价和运费。当前售价位于商品主信息区域，靠近购买按钮，selector 可以使用 [data-testid='sale-price']。我已验证该 selector 在当前页面只匹配一个可见元素，文本样例是 "$89.00"。

商家名称位于商品主信息区域中的商家链接，selector 可以使用 a.seller-name。我已验证该 selector 只匹配一个可见元素，文本样例是 "Acme Store"。

抓取前需要等待页面渲染完成，并在出现 cookie 弹窗时关闭它。
```

这个文字结论是第二阶段生成自动化脚本的输入。

## 第二阶段：生成、验证并保存抓取脚本

第二阶段开始时，agent 已经明确：

- 用户具体要哪些信息。
- 每个信息字段的定义。
- 字段在页面上的具体位置。
- 抓取前需要执行哪些页面操作。

agent 接下来要生成 Playwright 自动化抓取脚本，并通过运行结果验证脚本是否正确。

### 脚本生成

脚本应该包含：

- 打开页面。
- 必要的等待条件。
- 必要的点击、滚动、展开或切换操作。
- 字段 selector。
- 字段提取和清洗逻辑。
- 必要的自检逻辑。
- agent 为验证目的定义的返回内容。

自动化抓取脚本返回什么信息、使用什么结构，也由 agent 在脚本中根据用户需求和验证需要定义。第一版不要求固定输出 schema。

脚本可以优先使用 Python Playwright，便于和当前项目集成。

示例形态：

```python
from playwright.async_api import async_playwright


async def scrape(url: str) -> dict:
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(url, wait_until="domcontentloaded")
        await page.wait_for_load_state("networkidle")

        price_locator = page.locator("[data-testid='sale-price']")
        if await price_locator.count() != 1:
            raise RuntimeError("Expected exactly one current price element")

        seller_locator = page.locator("a.seller-name")
        if await seller_locator.count() != 1:
            raise RuntimeError("Expected exactly one seller element")

        return {
            "current_price": (await price_locator.inner_text()).strip(),
            "seller_name": (await seller_locator.inner_text()).strip(),
        }
```

### 运行验证

agent 生成脚本后，应尝试运行脚本并检查返回结果。

验证重点：

- 脚本是否能成功打开页面。
- 前置操作是否仍然有效。
- 脚本返回的信息是否足以判断抓取结果是否正确。
- agent 从语义上判断返回内容是否符合用户需求。
- 是否误抓了类似字段，例如原价、推荐商品价格、运费等。

如果运行结果不对，agent 应回到脚本或页面定位步骤迭代：

- selector 不稳定：重新探索并替换 selector。
- 返回空值：补充等待、滚动或点击展开逻辑。
- 抓错字段：回到第一阶段确认语义或重新定位。
- 页面结构变化：重新探索页面。

这里的验证不应过早固化成规则系统。脚本可以返回 selector 匹配数量、文本、局部 HTML、截图路径或其他辅助信息；agent 根据这些返回内容进行语义判断。必要的运行错误、空结果、异常退出可以直接作为失败信号，但“结果是否符合用户需求”主要由 agent 结合上下文判断。

### 保存脚本

只有当脚本运行结果符合用户需求后，agent 才保存最终脚本。

保存内容应包括：

- Playwright 抓取脚本。
- 字段定义。
- 页面 URL 或 URL 模式。
- 必要的前置操作说明。
- 最近一次验证样例。
- 已知限制，例如需要登录、地区选择、页面懒加载等。

最终脚本是该功能的主要产出。

## Selector 原则

agent 生成或选择 selector 时，应优先考虑稳定性。

优先级建议：

1. `data-testid`、`data-test`、`data-qa`
2. 稳定的 `id`
3. 合适的 ARIA role/name
4. 语义标签加稳定 class
5. 文本 locator，主要用于验证或兜底
6. XPath 兜底
7. 深层 `nth-child` 只作为最后选择

应该降低这类 selector 的可信度：

- 很长的 hash
- CSS module 或框架生成 class
- 深层 `nth-child`
- 过于通用且匹配很多节点的 class，例如 `.item`、`.content`、`.price`

最终脚本最好包含验证逻辑，例如检查 selector 是否唯一、文本是否非空。

## 浏览器生命周期与页面管理

browser 和 context 的生命周期应该与 agent 生命周期绑定。agent 在一次任务中进行页面探索和脚本验证时，都使用同一个 browser 和同一个 browser context。

这样可以保留同一 agent 会话内的 cookie、localStorage、地区选择、弹窗关闭状态和登录态，也避免每次探索都重新启动浏览器。

推荐模型：

```text
AgentRuntime
  |
  +-- BrowserSession
        |
        +-- Browser        agent 生命周期
        +-- Context        agent 生命周期
        +-- PageGroups     阶段/用途生命周期
```

browser/context 不应该做成全局单例。不同 agent 会话之间应使用不同的 BrowserSession，避免页面状态、cookie 和任务上下文互相污染。

### Page 不绑定单一实例

page 的情况比 browser/context 更复杂，不应该把 agent 的所有操作固定在同一个 page 上。

原因包括：

- 点击链接可能打开新 tab 或 popup。
- 登录、OAuth、下载页、详情页可能天然产生新 page。
- 从列表页进入详情页时，agent 可能需要保留列表页状态。
- 脚本验证不应该污染探索中的页面。
- 同一个 context 下新建 page 可以保留 cookie/localStorage，同时隔离 DOM 状态。

因此 page 应由 agent 按任务决定使用哪个页面运行脚本，而不是让系统隐式假设“当前浏览器 tab”就是正确页面。

### Page 分组

page 可以按阶段分组管理。第一版只需要两个固定组：

```text
exploration
validation
```

`exploration` 用于第一阶段的需求澄清和页面探索。探索过程中打开的新 page 默认加入 exploration 组，并可以由 agent 继续选择使用、切换或关闭。

`validation` 用于第二阶段运行自动化抓取脚本和检查结果。每次脚本验证可以先清理 validation 组，再创建新的验证 page。验证失败后可以保留 validation 组中的 page，供 agent 继续查看 DOM、截图或错误状态；下一次验证前再清理旧的 validation page。

推荐默认行为：

```text
页面探索：使用 exploration 组
脚本验证：使用 validation 组
新 page：加入当前正在执行操作的 group
agent 结束：关闭所有 page、context、browser
```

### Page 选择与切换

agent 应显式决定在哪个 page 上运行探索脚本或验证脚本。底层执行能力可以支持少量 page 选择模式：

```text
current   在指定 group 的当前 page 上运行
fresh     在指定 group 中新建 page，可选打开 URL，然后运行
page_id   在指定 page_id 对应的 page 上运行
```

每次执行后，底层能力应返回当前 group 的 page 列表，让 agent 知道现在有哪些 page 可以继续操作。返回内容可以包括：

```text
page_id
group
label
url
title
opener_page_id
是否为当前 page
```

`page_id` 是系统生成的稳定句柄，用来精确操作 page。`label` 是 agent 设置的任务语义别名，用来帮助 agent 理解这个 page 是什么，例如 `news_list`、`article_1`、`product_detail`、`validation_page`。

`label` 不能替代 `page_id`。原因是 label 可能没有设置、可能被 agent 改名、也可能出现重复；而 `page_id` 必须稳定唯一。底层 page 操作应优先使用 `page_id`，agent 规划和总结时可以使用 `label` 理解页面身份。

`opener_page_id` 用来记录页面来源关系，表示该 page 是从哪个 page 打开的。例如新闻详情页的 `opener_page_id` 指向新闻列表页。它可以帮助 agent 判断处理完详情页后应该回到哪个页面，也能在多个列表页或多个详情页并存时减少混淆。

第一版先不增加 `notes`。页面状态说明可以由 agent 保存在阶段总结或定位结论里，不放入 PageManager，避免过早增加机制。

关闭 page 也应由 agent 决定。第一版可以提供一个很小的 close page 能力，或作为同一个浏览器执行能力中的 action。关闭详情页后，如果该 page 是当前 page，系统可以把同组中最近使用的 page 设为 current。

### 新闻列表示例

例如用户要求探索新闻列表中今天发布的新闻及正文内容。

推荐流程：

```text
1. 在 exploration/fresh 中打开新闻列表页，记录为 list_page。
2. 在 list_page 上提取今天新闻的标题、发布时间和 href。
3. 对每条今天的新闻，优先用 exploration/fresh 新建 page 打开 href。
4. 在新详情 page 上提取正文、作者、发布时间等信息。
5. 提取完成后关闭详情 page，或保留给 agent 继续检查。
6. 如果需要继续滚动或重新读取列表，在 list_page 上继续运行脚本。
```

这种方式不需要频繁“返回”列表页，因为列表页一直保留在 exploration 组里。agent 只需要选择 `list_page` 继续操作。

如果详情页必须通过点击触发，点击可能有两种结果：

- 打开新 page：新 page 自动加入 exploration 组，agent 下一步选择这个 page 读取详情。
- 当前 page 同页跳转：原列表 page 的 URL 变成详情页。agent 如果仍需列表状态，可以执行 `page.go_back()`，或者重新打开列表页。更稳妥的策略是尽量先提取 href，再用新 page 打开详情。

关键原则是：page 的选择、切换、关闭由 agent 根据任务判断；底层只负责记录 page、归组 page，并让 agent 能够显式指定运行目标。

## 底层执行能力约束

为了支持该 agent 功能，底层可以提供一个受控的 Playwright 执行能力，用来运行 agent 生成的 probe 或验证脚本。

这个执行能力不是功能本身，只是 agent 探索页面和验证脚本的手段。

第一版至少应具备这些约束：

- 设置执行超时。
- 限制返回 payload 大小。
- 限制截图和 HTML 快照数量。
- 禁止下载。
- browser/context 生命周期绑定 agent，不在每次执行时重建。
- 默认只允许访问初始 URL 同域页面。
- 如果执行 agent 生成的 Python probe，默认禁止任意 `import`。
- 禁止 `open`、`exec`、`eval`、`compile`、`__import__`。
- 禁止访问 `os`、`sys`、`subprocess`、`socket`、`pathlib` 等能力。
- 禁止文件读写。

这些约束不是为了构建复杂沙箱，而是为了避免底层执行能力变成任意代码执行入口。

如果后续发现 Python 侧需要更强的文本处理能力，可以开放很小的 import 白名单，例如：

```python
ALLOWED_IMPORTS = {
    "re",
    "json",
    "math",
    "statistics",
    "html",
    "urllib.parse",
}
```

仍然不允许任意 import。涉及本地文件、系统进程、网络访问和环境信息的模块应继续禁止。

## MVP 范围

第一版只做必要能力：

1. agent 能和用户澄清要抓取的信息字段。
2. agent 能通过 Playwright 探索页面。
3. agent 能保存字段定位结论，包括字段定义、selector、验证结果和前置操作。
4. agent 能根据定位结论生成 Playwright 抓取脚本。
5. agent 能运行脚本，并基于脚本返回内容进行语义验证。
6. agent 能在返回不正确时迭代探索或脚本。
7. agent 能在验证通过后保存最终脚本。

暂不做：

- 独立 DSL
- helper API
- 长期浏览器会话
- 登录态管理
- 自动字段识别规则库
- 大规模 crawl 调度
- trace viewer 集成

这些能力可以等 MVP 证明有效后再加。

## 后续扩展

如果 MVP 使用效果稳定，再考虑：

- 保存 extraction plan 并支持复用。
- 支持登录态 profile。
- 支持 iframe 和 shadow DOM 探索。
- 支持滚动加载页面。
- 支持 selector 回归测试。
- 支持 Playwright trace 调试。
- 支持同一页面模板下多 URL 批量验证。

每个扩展都应基于明确需求增加，不提前引入。

## 边界

这个功能不是通用爬虫框架，也不是预置规则的信息抽取器。

它的边界是：agent 围绕用户的具体信息需求，控制浏览器探索页面，确认信息位置，生成并验证自动化 Playwright 抓取脚本。
