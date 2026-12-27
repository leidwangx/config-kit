#!/usr/bin/env python3
"""Build the patched Shadowrocket rule set from the upstream daily build.

Upstream: Johnshall/Shadowrocket-ADBlock-Rules-Forever (sr_top500_banlist_ad.conf)
This script only uses the Python standard library, so it also runs inside
GitHub Actions without any dependency install step.

Usage:
    python3 apply_patch.py                      # download upstream, write patched conf
    python3 apply_patch.py --input upstream.conf
    python3 apply_patch.py --check               # exit 1 if the local conf is stale
"""

from __future__ import annotations

import argparse
import sys
import time
import urllib.request
from collections import Counter
from pathlib import Path

UPSTREAM_URL = (
    "https://raw.githubusercontent.com/Johnshall/"
    "Shadowrocket-ADBlock-Rules-Forever/master/sr_top500_banlist_ad.conf"
)
HERE = Path(__file__).resolve().parent
DEFAULT_OUTPUT = HERE / "sr_top500_banlist_ad.conf"

# Ad / tracker domains that upstream puts in the manual Proxy block (or that get
# swallowed by the broad "amazon" / "goog" keywords) before their Reject rule can
# match.  They are re-inserted as the very first rules so Reject always wins.
PRIORITY_REJECT = [
    "amazon-adsystem.com",
    "awstrack.me",
    "pagead.l.google.com",
    "partnerad.l.google.com",
    "www-google-analytics.l.google.com",
]

# Broad Proxy rules that shadowed 1,000+ ad-block rules further down the file.
# cloudfront.net is not blocked in mainland China, so dropping it is safe.
REMOVE_PROXY_SUFFIX = {"cloudfront.net"} | set(PRIORITY_REJECT)

# Keyword rules that match unrelated domains (gle -> eagle.com / single.com,
# aws -> jaws.com) or are redundant with "google"/"goog".  "aws" is replaced by
# an explicit suffix list below so the 46 ad rules it used to shadow come back.
REMOVE_KEYWORDS = {"gle", "aws"}

# Explicit replacements for the removed "aws" keyword plus a few well-known
# overseas sites that upstream does not list at all.
ADD_PROXY_SUFFIX = [
    "aws.com",
    "awsstatic.com",
    "awswaf.com",
    "awsapps.com",
    "aws.dev",
    "cnn.com",
    "apnews.com",
    "npr.org",
    "telegram-cdn.org",
]

# Manual Reject entries that look like false positives (a university, a bar
# association, a bank log host, a payment host, iQiyi passport/policy hosts...).
# They are commented out instead of deleted so they can be restored easily.
DISABLE_REJECT = {
    "azabu-u.ac.jp",
    "couchcoaster.jp",
    "delivery.dmkt-sp.jp",
    "m-78.jp",
    "nichibenren.or.jp",
    "nicorette.co.kr",
    "static.tieba.baidu.com",
    "log.cmbchina.com",
    "pay.mobile.sina.cn",
    "ota.pay.mobile.sina.cn",
    "cm.passport.iqiyi.com",
    "policy.video.iqiyi.com",
}

URL_REWRITE_RULE = r"^https?://(www\.)?(g|google)\.cn https://www.google.com 302"
MITM_HOSTNAME = "hostname = *.google.cn"

PATCH_HEADER = """\
# ---------------------------------------------------------------------------
# 本地修补版规则（由 shadowrocket/apply_patch.py 自动生成，请勿手动修改）
#   1. www. 前缀的代理规则改为裸域后缀，补全 4000+ 个站点的裸域/移动端覆盖
#   2. 移除过宽关键词 gle / aws（aws 改为显式后缀），恢复被 cloudfront.net
#      与关键词遮蔽的 1000+ 条广告拦截规则
#   3. 被遮蔽的 Reject 规则（含 5 个被放行的广告追踪域名）全部提升到最优先拦截
#   4. 12 个疑似误杀的 Reject 域名已注释停用（保留原行，可恢复）
#   5. IPv6 段改用 IP-CIDR6，修正 URL Rewrite 正则与 MITM 主机名
# ---------------------------------------------------------------------------"""

# 上游文件里的作者/来源署名注释，生成时统一去掉。
ATTRIBUTION_PREFIXES = (
    "# Best Shadowrocket Rules",
    "# by Moshel",
    "# build time:",
    "# Made with Love",
)


def fetch(url: str, attempts: int = 4) -> str:
    last_err: Exception | None = None
    for i in range(attempts):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "config-kit/1.0"})
            with urllib.request.urlopen(req, timeout=90) as resp:
                expected = resp.headers.get("Content-Length")
                chunks = []
                total = 0
                while True:
                    chunk = resp.read(1 << 16)
                    if not chunk:
                        break
                    chunks.append(chunk)
                    total += len(chunk)
            data = b"".join(chunks)
            # 连接中途断开时 urllib 可能不抛异常，只返回半截内容，这里主动校验
            if expected and expected.isdigit() and int(expected) != total:
                raise IOError(f"short read: got {total} of {expected} bytes")
            text = data.decode("utf-8")
            for section in ("[Rule]", "[URL Rewrite]", "[MITM]"):
                if section not in text:
                    raise IOError(f"downloaded file is missing section {section}")
            return text
        except Exception as err:  # noqa: BLE001 - retry on any network error
            last_err = err
            print(f"fetch attempt {i + 1}/{attempts} failed: {err}", file=sys.stderr)
            time.sleep(2 * (i + 1))
    raise SystemExit(f"failed to download upstream: {last_err}")


def find_shadowed_rejects(out: list[str]) -> list[str]:
    """Return Reject suffix rules that an earlier Proxy rule would swallow."""
    suffix_first: dict[str, tuple[int, str]] = {}
    keywords: list[tuple[int, str, str]] = []
    for i, line in enumerate(out):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        p = [x.strip() for x in s.split(",")]
        if len(p) != 3:
            continue
        if p[0] == "DOMAIN-SUFFIX":
            suffix_first.setdefault(p[1], (i, p[-1].lower()))
        elif p[0] == "DOMAIN-KEYWORD":
            keywords.append((i, p[1], p[-1].lower()))
    promoted = []
    for i, line in enumerate(out):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        p = [x.strip() for x in s.split(",")]
        if len(p) != 3 or p[0] != "DOMAIN-SUFFIX" or p[-1].lower() != "reject":
            continue
        d = p[1]
        cands = []
        parts = d.split(".")
        for k in range(len(parts)):
            suffix = ".".join(parts[k:])
            if suffix in suffix_first:
                cands.append(suffix_first[suffix])
        cands.extend((idx, pol) for idx, kw, pol in keywords if kw in d)
        if cands:
            first_idx, first_pol = min(cands)
            if first_idx < i and first_pol == "proxy":
                promoted.append(f"DOMAIN-SUFFIX,{d},Reject")
    return promoted


def split_sections(lines: list[str]) -> tuple[dict[str, int], list[str]]:
    headers = ("[General]", "[Rule]", "[URL Rewrite]", "[MITM]")
    idx = {}
    for i, line in enumerate(lines):
        s = line.strip()
        if s in headers and s not in idx:
            idx[s] = i
    missing = [h for h in headers if h not in idx]
    if missing:
        raise SystemExit(f"upstream file is missing sections: {missing}")
    return idx, headers


def patch(text: str) -> tuple[str, Counter]:
    lines = text.splitlines()
    idx, _ = split_sections(lines)
    rule_start, rule_end = idx["[Rule]"], idx["[URL Rewrite]"]

    head = lines[: rule_start + 1]
    body = lines[rule_start + 1 : rule_end]
    tail = lines[rule_end:]
    head = [l for l in head if not l.strip().startswith(ATTRIBUTION_PREFIXES)]
    tail = [l for l in tail if not l.strip().startswith(ATTRIBUTION_PREFIXES)]

    # Pre-scan: which suffix values exist as Proxy / Reject anywhere in the file.
    proxy_suffix, reject_suffix = set(), set()
    for line in body:
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        p = [x.strip() for x in s.split(",")]
        if len(p) != 3 or p[0] != "DOMAIN-SUFFIX":
            continue
        if p[2].lower() == "proxy":
            proxy_suffix.add(p[1])
        elif p[2].lower() == "reject":
            reject_suffix.add(p[1])

    stats: Counter = Counter()
    out: list[str] = []
    seen: set[tuple[str, str, str]] = set()
    first_policy: dict[tuple[str, str], str] = {}
    for d in PRIORITY_REJECT:  # seeded so the later duplicates are dropped
        seen.add(("DOMAIN-SUFFIX", d, "reject"))
        first_policy[("DOMAIN-SUFFIX", d)] = "reject"

    for line in body:
        s = line.strip()
        if not s or s.startswith("#"):
            out.append(line)
            continue
        p = [x.strip() for x in s.split(",")]
        if len(p) != 3:
            out.append(line)
            continue
        rtype, value, policy = p
        pol = policy.lower()

        if rtype == "IP-CIDR" and ":" in value:
            rtype = "IP-CIDR6"
            s = f"IP-CIDR6,{value},{policy}"
            stats["ipv6_to_ipcidr6"] += 1

        if rtype == "DOMAIN-KEYWORD" and value in REMOVE_KEYWORDS and pol == "proxy":
            stats[f"keyword_removed_{value}"] += 1
            continue

        if rtype == "DOMAIN-SUFFIX" and value in REMOVE_PROXY_SUFFIX and pol == "proxy":
            stats["proxy_rule_removed"] += 1
            continue

        if rtype == "DOMAIN-SUFFIX" and value in DISABLE_REJECT and pol == "reject":
            out.append(f"# [config-kit 停用·疑似误杀] {s}")
            stats["reject_disabled"] += 1
            continue

        # DOMAIN-SUFFIX,www.example.com only matches www.example.com and
        # *.www.example.com, never the bare domain.  Rewrite to the bare domain
        # (the suffix rule still covers the www host) unless that would clash.
        if rtype == "DOMAIN-SUFFIX" and value.startswith("www.") and pol == "proxy":
            bare = value[4:]
            if "." in bare:
                if bare in proxy_suffix:
                    stats["www_rule_merged"] += 1
                    continue
                if bare not in reject_suffix:
                    value = bare
                    s = f"DOMAIN-SUFFIX,{bare},{policy}"
                    stats["www_rule_rewritten"] += 1

        key = (rtype, value, pol)
        if key in seen:
            stats["duplicate_removed"] += 1
            continue
        # A Proxy rule for a domain that an earlier Reject rule already blocks is
        # dead weight (the ad domains upstream still lists in its GFWList part).
        if pol == "proxy" and first_policy.get((rtype, value)) == "reject":
            stats["dead_proxy_removed"] += 1
            continue
        seen.add(key)
        first_policy.setdefault((rtype, value), pol)
        out.append(s)

    # Priority Reject block at the very top of [Rule] (after leading comments).
    # Besides the explicit list above, every remaining Reject rule that is
    # shadowed by an earlier Proxy rule (ads.bing.com, analytics.yahoo.com,
    # advertising.amazon.de, ...) is promoted here so it actually takes effect.
    promoted = find_shadowed_rejects(out)
    insert_at = 0
    while insert_at < len(out) and (not out[insert_at].strip() or out[insert_at].lstrip().startswith("#")):
        insert_at += 1
    priority_block = [
        "# [config-kit] 优先拦截：上游被 Proxy 规则/宽泛关键词遮蔽、实际不生效的 Reject 规则",
        *[f"DOMAIN-SUFFIX,{d},Reject" for d in PRIORITY_REJECT],
        *promoted,
        "",
    ]
    out[insert_at:insert_at] = priority_block
    stats["reject_promoted"] = len(promoted)

    # Extra Proxy rules just before RULE-SET / FINAL so earlier Rejects still win.
    extra = [f"DOMAIN-SUFFIX,{d},Proxy" for d in ADD_PROXY_SUFFIX if d not in proxy_suffix]
    if extra:
        pos = None
        for i, line in enumerate(out):
            s = line.strip()
            if s.startswith("RULE-SET,") or s.startswith("FINAL,"):
                pos = i
                break
        if pos is None:
            pos = len(out)
        block = ["", "# [config-kit] 补充：aws 显式后缀 + 上游遗漏的常见境外站点", *extra, ""]
        out[pos:pos] = block
        stats["extra_proxy_added"] = len(extra)

    # Tail: URL Rewrite + MITM.
    new_tail = []
    for line in tail:
        s = line.strip()
        if s.startswith("^https?://"):
            new_tail.append(URL_REWRITE_RULE)
            stats["url_rewrite_fixed"] += 1
        elif s.lower().startswith("hostname"):
            new_tail.append(MITM_HOSTNAME)
            stats["mitm_hostname_fixed"] += 1
        else:
            new_tail.append(line)

    patched_head = PATCH_HEADER.splitlines() + [""] + list(head)
    result = "\n".join(patched_head + out + new_tail).rstrip("\n") + "\n"
    return result, stats


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", help="local upstream conf (default: download latest)")
    ap.add_argument("--output", default=str(DEFAULT_OUTPUT))
    ap.add_argument("--check", action="store_true", help="only compare with local output")
    args = ap.parse_args()

    upstream = Path(args.input).read_text(encoding="utf-8") if args.input else fetch(UPSTREAM_URL)
    patched, stats = patch(upstream)
    out_path = Path(args.output)

    if args.check:
        if not out_path.exists():
            print("output file missing:", out_path)
            return 1
        same = out_path.read_text(encoding="utf-8") == patched
        print("up to date" if same else "stale: run apply_patch.py to refresh")
        return 0 if same else 1

    out_path.write_text(patched, encoding="utf-8")
    print(f"wrote {out_path} ({out_path.stat().st_size / 1024 / 1024:.2f} MiB, {patched.count(chr(10))} lines)")
    for k in sorted(stats):
        print(f"  {k}: {stats[k]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
