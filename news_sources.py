# -*- coding: utf-8 -*-
"""
新闻数据源采集模块（2026-12 实测可用，纯标准库，不需要 pip 安装任何依赖）

可用的 5 个源：
  1. 东方财富 7x24 快讯     JSON  约 50 条
  2. 东方财富 全市场直播    JSON  约 50 条
  3. IT之家                  RSS   约 60 条（半导体/存储/硬件新闻最密集）
  4. 中新网 财经频道         RSS   约 30 条
  5. 中新网 滚动新闻         RSS   约 30 条

⚠️ 已废弃、不要再填回来（全部 404，之前的“暂无匹配新闻”就是它们造成的）：
   https://www.cls.cn/rss
   https://www.kingkelab.com/rss
   https://www.stcn.com/rss/feed
   https://www.cnstock.com/rss/feed
   https://finance.eastmoney.com/a/rss.xml
   https://www.nbd.com.cn/rss
   https://www.jiemian.com/rss
   新浪财经滚动接口虽然能通，但按 IP 限流，反复请求必 403，不适合定时任务
"""
import json
import re
import time
import urllib.request
import xml.etree.ElementTree as ET

UA = "Mozilla/5.0"
TIMEOUT = 25


def strip_html(text):
    """去掉 RSS 里的 <p>/<strong> 等标签和多余空白"""
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("&nbsp;", " ").replace("&amp;", "&").replace("&quot;", '"')
    return re.sub(r"\s+", " ", text).strip()


def _get(url, retry=2, wait=3):
    """带重试的抓取，只带 User-Agent（加 Referer 反而会被部分源拦）"""
    last_err = None
    for i in range(retry):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            return urllib.request.urlopen(req, timeout=TIMEOUT).read().decode("utf-8", "ignore")
        except Exception as e:
            last_err = e
            if i < retry - 1:
                time.sleep(wait)
    raise last_err


def _parse_eastmoney(url, tag):
    text = _get(url)
    text = text[text.find("{"): text.rfind("}") + 1]
    data = json.loads(text)
    out = []
    for x in data.get("LivesList", []):
        title = (x.get("title") or "").strip()
        if not title:
            continue
        out.append({
            "id": f"{tag}_{x.get('newsid') or x.get('id') or title[:40]}",
            "source": "东财快讯",
            "title": title,
            "summary": (x.get("digest") or "").strip(),
            "link": x.get("url_w") or x.get("url_m") or "",
        })
    return out


def fetch_eastmoney_102():
    return _parse_eastmoney(
        "https://newsapi.eastmoney.com/kuaixun/v1/getlist_102_ajaxResult_50_1_.html", "em102")


def fetch_eastmoney_103():
    return _parse_eastmoney(
        "https://newsapi.eastmoney.com/kuaixun/v1/getlist_103_ajaxResult_50_1_.html", "em103")


def _parse_rss(url, name, tag):
    text = _get(url)
    root = ET.fromstring(text)
    channel = root.find("channel")
    if channel is None:
        return []
    out = []
    for item in channel.findall("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        if not title:
            continue
        desc = strip_html(item.findtext("description") or "")
        out.append({
            "id": f"{tag}_{(link or title)[:80]}",
            "source": name,
            "title": title,
            "summary": desc[:300],
            "link": link,
        })
    return out


def fetch_ithome():
    return _parse_rss("https://www.ithome.com/rss/", "IT之家", "ithome")


def fetch_chinanews_finance():
    return _parse_rss("https://www.chinanews.com.cn/rss/finance.xml", "中新网财经", "cnfin")


def fetch_chinanews_roll():
    return _parse_rss("https://www.chinanews.com.cn/rss/scroll-news.xml", "中新网滚动", "cnroll")


SOURCES = [
    ("东财快讯", fetch_eastmoney_102),
    ("东财全市场", fetch_eastmoney_103),
    ("IT之家", fetch_ithome),
    ("中新网财经", fetch_chinanews_finance),
    ("中新网滚动", fetch_chinanews_roll),
]


def fetch_all(verbose=True):
    """聚合所有源；单源失败不影响其他源，并打印每个源的条数，方便以后排查"""
    all_items = []
    for name, fn in SOURCES:
        try:
            items = fn()
            all_items.extend(items)
            if verbose:
                print(f"[源] {name}: {len(items)} 条")
        except Exception as e:
            if verbose:
                print(f"[源] {name}: 失败 -> {e}")
    seen, seen_title, uniq = set(), set(), []
    for it in all_items:
        tkey = it["title"].replace(" ", "")[:40]
        if it["id"] in seen or tkey in seen_title:
            continue
        seen.add(it["id"])
        seen_title.add(tkey)
        uniq.append(it)
    if verbose:
        print(f"[合计] 去重后 {len(uniq)} 条")
    return uniq


def match(items, core_keywords, extra_keywords=None):
    """两级关键词过滤：
    必须命中 core_keywords 里的至少一个才算相关（防“模组/产能”这类泛词误命中）；
    命中 extra_keywords 只用于给新闻打标签，不单独触发。
    返回按命中数量降序排列的列表。
    """
    extra_keywords = extra_keywords or []
    core = [(k, k.lower()) for k in core_keywords]
    extra = [(k, k.lower()) for k in extra_keywords]
    hit = []
    for it in items:
        raw = it["title"] + " " + it["summary"]
        text = raw.lower()
        core_got = [k for k, kl in core if kl in text]
        if not core_got:
            continue
        extra_got = [k for k, kl in extra if kl in text]
        it["hit"] = core_got + extra_got
        # 标题命中权重更高，优先展示
        it["score"] = len(core_got) * 2 + len(extra_got) + (3 if any(k.lower() in it["title"].lower() for k, _ in core) else 0)
        hit.append(it)
    hit.sort(key=lambda x: x["score"], reverse=True)
    return hit


if __name__ == "__main__":
    CORE = ["HBM", "DRAM", "NAND", "闪存", "存储芯片", "存储器", "内存", "澜起", "兆易创新",
            "三星", "海力士", "美光", "长鑫", "存储周期", "存储涨价", "DDR5", "企业级SSD"]
    data = fetch_all()
    hits = match(data, CORE)
    print(f"\n命中 {len(hits)} 条：")
    for h in hits[:15]:
        print(" -", h["source"], "|", h["title"][:55], "|", ",".join(h["hit"][:3]))
