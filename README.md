# 机构业务动态 · 陕西

[打开网站](https://refrain97.github.io/shaanxi-institutions/)　[按月回看](https://refrain97.github.io/shaanxi-institutions/#history?level=year)　[公告日程](https://refrain97.github.io/shaanxi-institutions/#tracks?scope=calendar)　[数据来源与读取状态](https://refrain97.github.io/shaanxi-institutions/#sources)

汇集与陕西有关的上市公司、私募、国企、IPO、并购和金融招采公开信息。首页显示最近一次发布日及之前六个自然日。历史自 2026 年 1 月 1 日起按月保存，以北京时间归档。

## 怎样查一件事

| 想查什么 | 从哪里看 |
| --- | --- |
| 证券私募和股权创投有哪些新产品 | 在[月度统计](https://refrain97.github.io/shaanxi-institutions/#history?level=year)点当月备案数量。可按托管人筛选，再按基金编号打开公示。 |
| 哪些基金参与了一笔融资 | [基金与项目](https://refrain97.github.io/shaanxi-institutions/#tracks?scope=projects)列出已核对的关系。例如[武汉奕材增资](https://refrain97.github.io/shaanxi-institutions/#tracks?item=c1225719981)可以回到方案、股东会、签约及交割公告。 |
| 哪些产品进入股东表或获配定增 | [持股与获配](https://refrain97.github.io/shaanxi-institutions/#tracks?scope=portfolio)按产品和证券代码查公开样本。点日期切换披露时点。 |
| 并购进展到哪一步 | [涉及股份支付的交易](https://refrain97.github.io/shaanxi-institutions/#tracks?scope=shares)可按交易标的查询。时间线保留变更、终止和交割记录。 |
| 司法拍卖、诉讼或重整到了哪一步 | 在[司法与重整](https://refrain97.github.io/shaanxi-institutions/#tracks?scope=legal)查公司或标的。曲江文旅的[上海浦东 800 万股](https://refrain97.github.io/shaanxi-institutions/#tracks?scope=legal&item=scb38bdf5d85e6b73)及[西安雁塔 800 万股](https://refrain97.github.io/shaanxi-institutions/#tracks?scope=legal&item=s26975469e75e19b0)按法院和股份批次分开。多案汇总另见[诉讼仲裁公告](https://refrain97.github.io/shaanxi-institutions/#feed?ch=listed&range=all&kind=诉讼仲裁)。 |
| 某份文件没有进入动态 | 用[公告原文](https://refrain97.github.io/shaanxi-institutions/#docs?range=all)搜索公司、证券代码、标题或公告编号。该目录保留已收录公司的未筛选标题和原文链接。 |
| 找回此前公开的日报 | [V1 日报原件和旧版入口](https://refrain97.github.io/shaanxi-institutions/#history?level=v1)与[陕西资本观察](https://refrain97.github.io/shaanxi-capital-market-daily/observer/)保留历史时点。 |

可用搜索框或 `⌘ K` 定位。星标仅保存在当前浏览器。筛选后可下载 CSV，复制详情链接可直接定位某一条记录。

## 如何理解数字

- [中基协管理人公示](https://gs.amac.org.cn/amac-infodisc/res/pof/manager/index.html)分别查注册地和办公地，用登记编号去重。另保留独立核实的陕西关联和历史记录。券商私募子公司按[独立名录](https://gs.amac.org.cn/amac-infodisc/res/pof/member/index.html)查询，另行核验其在陕主体。
- [普通产品](https://gs.amac.org.cn/amac-infodisc/res/pof/fund/index.html)和[券商私募产品](https://gs.amac.org.cn/amac-infodisc/res/pof/subfund/index.html)按备案日和产品编号归档。名称中含陕西地名的其他股权创投合伙企业列在“陕西关联备案”，与本地管理人产品分开。登记、备案、申请提交、状态观察各用各自的日期。
- 基金下投按明确披露的投资或交割记录统计。同一公告的同一轮融资即使出现多只基金也只计一条。整轮融资额不分摊给单家机构。未披露产品全称时保留机构或品牌。增资前股东、被投企业再融资和投后走访单列。2026 年以前的基金公示只作为关系证据。
- [巨潮资讯](https://www.cninfo.com.cn/)及[披露易](https://www1.hkexnews.hk/search/titlesearch.xhtml?lang=zh)按披露日归档。定期报告和分红按证券代码、报告期、业务类型归并。股东表只反映所列时点，获配以发行结果为准。司法和质押公告可能涉及子公司或股东，也包括解除、撤回等阶段。
- 同一交易的同日配套文件经核读后附在主记录下。公告同时涉及多笔交易或案件时，可以在详情里切换查看。诉请金额、裁判金额、实际执行或回款各有不同含义。日程沿用原公告的日期，后续变动需要结合最新披露核对。
- 公开资料无法覆盖全部非公开投资和持仓。“公告标题”仅按标题筛选，“正文摘录”附原文页码。原文核读、往期核读、机构目录、公示字段各自标识。一个事件可以进入多个栏目，总览只计一次。资料以原始文件为准，仅供查阅。

## 云端更新

1. 使用有仓库写入权限的账号进入 [更新机构业务动态](https://github.com/refrain97/shaanxi-institutions/actions/workflows/publish.yml)，在 `main` 分支点 **Run workflow**。
2. 保留“从公开来源补查更新”勾选，再点 **Run workflow**。仅更新版式或更换封面时可取消勾选，沿用已发布的数据和采集时间。
3. 等待准备、发布两项通过，再看[采集状态](https://refrain97.github.io/shaanxi-institutions/#sources)。部分来源未返回时沿用上次资料并标记待补查。上市公告和私募两个核心来源同时失效，或数据校验失败时，停止本次更新。

更新由维护者按需发起，未设置定时任务。读取公开来源、提取、校验及发布均可在 GitHub 上完成，电脑无需常开。核读项目、股东表和部分历史披露需另行核对原件后补充。列表更新成功只表示该次查询通过了完整性检查。

## 维护

`main` 放静态页面、采集程序、测试和可追溯的核读记录。`gh-pages` 放网站和按月拆分的公开 JSON。Pages 从校验通过的站点文件发布。浏览器先读索引、机构和近七日动态，查历史时按需读月份。采集会回看上次成功读取前的一段日期，较晚补发的文件仍需定期抽核。站点不存公告 PDF、整页截图或本地底稿。

### 本地复核已发布快照

仅开发时需要 Python 3.12 环境。在项目根目录运行以下命令。含有未发布修改时，请先另存再从公开分支载入数据。

```sh
python3 -m pip install -r requirements.txt
git fetch --no-tags origin gh-pages
git archive FETCH_HEAD data | tar -x -C site
python3 -m unittest discover -s tests
python3 -m collector.verify
python3 -m http.server 8743 --bind 127.0.0.1 --directory site
```

从浏览器打开 `http://127.0.0.1:8743/`，按 `Ctrl+C` 停止预览。`python3 -m collector.refresh` 可在已载入快照后手动试跑一次采集。`.work/` 与 `site/data/` 均不纳入主分支。

### 替换封面

当前采用 [XingYu Xian 的西安钟楼实拍](https://unsplash.com/photos/a-city-with-a-large-building-and-a-fountain-in-the-middle-Ccb8Ons7yGw)。替换 `site/cover.webp` 后同步更新 `site/index.html` 中的摄影署名。建议横幅主体位于中间偏右、左侧留出标题空间。网页验证要求文件小于 600,000 字节并去除 EXIF。封面与业务数据独立。
