# Shadowrocket 规则（修补版）

成品文件：`sr_top500_banlist_ad.conf`
上游：<https://github.com/Johnshall/Shadowrocket-ADBlock-Rules-Forever> 的 `sr_top500_banlist_ad.conf`（每日 08:00 北京时间构建）
生成方式：`python3 apply_patch.py`，只依赖 Python 标准库，可反复执行

## 为什么需要修补

对上游 2026-12-15 版本做过一次逐条审计（语法、重复、冲突、规则遮蔽、主流域名模拟匹配），发现语法完全合法，但有几类实质问题：

| 问题 | 上游现状 | 本仓库的处理 |
|---|---|---|
| `www.` 前缀代理规则不覆盖裸域 | 4,459 条 `DOMAIN-SUFFIX,www.x.com,Proxy` 中 4,127 条没有裸域规则，`mtime.com`、`m.mtime.com` 全部直连 | 改写为裸域后缀 `DOMAIN-SUFFIX,x.com,Proxy`（4,125 条改写 + 332 条与已有裸域规则合并），后缀匹配天然覆盖 `www` |
| 大量 Reject 被前序 Proxy 遮蔽 | `cloudfront.net` 一条吃掉 1,100+ 条广告拦截；`aws`/`amazon` 关键词吃掉 70 条；`ads.bing.com`、`analytics.yahoo.com` 等 43 条被平台级 Proxy 吞掉 | 删除 `cloudfront.net` 代理（CloudFront 在国内可直连）；删 `aws` 关键词改为显式后缀；剩余被遮蔽的 43 条 Reject 统一提升到 `[Rule]` 最前面 |
| 广告追踪域名被显式放行 | `amazon-adsystem.com`、`awstrack.me`、`pagead.l.google.com`、`partnerad.l.google.com`、`www-google-analytics.l.google.com` 写在手工 Proxy 区，后面的 Reject 永远到不了 | 提升为最优先 Reject |
| 关键词过宽 | `DOMAIN-KEYWORD,gle` 会把 `eagle.com`、`single.com`、`angle.com` 等正常域名送去代理；`aws` 命中 `jaws.com` | 删除 `gle`；`aws` 改为 `aws.com / awsstatic.com / awswaf.com / awsapps.com / aws.dev` 显式后缀 |
| 疑似误杀 | 手工 Reject 区里 `azabu-u.ac.jp`（麻布大学）、`nichibenren.or.jp`（日本律师联合会）、`m-78.jp`、`couchcoaster.jp`、`nicorette.co.kr`、`delivery.dmkt-sp.jp`、`static.tieba.baidu.com`、`log.cmbchina.com`、`pay.mobile.sina.cn`、`ota.pay.mobile.sina.cn`、`cm.passport.iqiyi.com`、`policy.video.iqiyi.com` | 注释停用（保留原行，搜索 `config-kit 停用` 即可恢复） |
| 语法小瑕疵 | 5 条 IPv6 段写成 `IP-CIDR`；URL Rewrite 的 `(www.)?` 未转义；MITM 含没有对应规则的 `*.googlevideo.com` | 改为 `IP-CIDR6`；正则改为 `(www\.)?`；MITM 只保留 `*.google.cn` |
| 遗漏的常见站点 | `cnn.com`、`apnews.com`、`npr.org`、`telegram-cdn.org` 在规则里没有任何条目 | 在 `RULE-SET` 之前追加 Proxy 规则（上游若已收录会自动跳过） |
| 冗余 | 73 条完全重复的规则；31 条 Proxy 规则与前面同域名的 Reject 冲突且永不生效 | 去重 / 删除 |

## 修补前后对比（以上游 2026-12-26 构建为基准）

| 指标 | 上游 | 本仓库 |
|---|---|---|
| 规则总数 | 91,160 | 90,760 |
| Reject | 60,868 | 60,870 |
| Proxy | 30,290 | 29,888 |
| `DOMAIN-KEYWORD` | 8 | 5（`amazon` `goog` `google` `blogspot` `phobos`） |
| 格式错误 | 0 | 0 |
| 被前序 Proxy 遮蔽的 Reject | 1,245 | **0** |
| 同值异策冲突 | 37 | **0** |
| `www.` 代理规则缺裸域 | 4,127 | 2（`www.liverail.com`、`www.impressionmonster.com`，其裸域本身是 Reject，故意保留） |

抽样验证（修补后）：

```
eagle.com / jaws.com            -> DIRECT（不再被 gle / aws 误送代理）
amazon-adsystem.com             -> Reject
pagead.l.google.com             -> Reject
ads.bing.com / analytics.yahoo.com -> Reject
mtime.com / www.mtime.com / m.mtime.com -> Proxy
azabu-u.ac.jp / static.tieba.baidu.com -> DIRECT（停用误杀）
cnn.com / apnews.com / npr.org / telegram-cdn.org -> Proxy
google.com / youtube.com / x.com / openai.com / github.com -> Proxy
bilibili.com / 12306.cn         -> DIRECT
```

## 残余局限（有意保留）

1. **黑名单模式的天生短板**：未收录的新域名默认直连。追求"不漏"可改用同上游的 `sr_top500_whitelist_ad.conf`（白名单模式）或 `sr_cnip_ad.conf`（按国内外 IP 划分）。
2. `DOMAIN-KEYWORD,amazon` 仍会遮蔽 23 条亚马逊站内广告域（如 `advertising.amazon.de`），为了保住 `amazon.co.jp`、`amazon.de` 等全站覆盖，保留该关键词；如需要可把它拆成 `amazon.com / .co.jp / .de / ...` 的显式后缀列表。
3. GFWList 本身含少量误报（如 `mtime.com` 被归入代理），属于上游数据问题，未逐条剔除。
4. 远程 `RULE-SET`（AppleNews）只有 2 条规则且上游清单自 2026-01 起未更新，保留是为了与上游保持一致；拉取失败只会影响 2 个 Apple News 域名。
5. 广告过滤是域名级拦截，视频 App 内广告、YouTube 贴片广告无法保证全部拦掉。

## 重新生成

```bash
python3 apply_patch.py                # 下载上游最新构建并生成 sr_top500_banlist_ad.conf
python3 apply_patch.py --input x.conf # 用本地文件作为上游
python3 apply_patch.py --check        # 检查本地成品是否落后于上游（落后返回 1）
```

需要改规则时，改 `apply_patch.py` 顶部的常量（`PRIORITY_REJECT`、`ADD_PROXY_SUFFIX`、`DISABLE_REJECT` 等）再重新生成，不要直接手改 3 MB 的成品文件。
