# -*- coding: utf-8 -*-
"""
存储定时简报（原 A 方案：定时汇总，不去重，每次都发）
- 北京时间 08:25 / 11:35 / 15:40 各跑一次
- 从 5 个数据源抓 180~220 条新闻 → 两级关键词过滤 → 汇总推送 PushPlus

依赖：纯标准库，不需要 pip install
密钥：环境变量 BRIEF_PUSHPLUS_TOKEN
测试：python3 storage_daily_brief.py --dry-run
"""
import os
import sys
import json
import urllib.request
from datetime import datetime, timedelta, timezone

from news_sources import fetch_all, match

PUSHPLUS_TOKEN = os.getenv("BRIEF_PUSHPLUS_TOKEN", "").strip()

# ---- 第一级：核心词，必须命中其中一个才算相关（防误推）----
CORE_KEYWORDS = [
    "HBM", "高带宽内存", "存储芯片", "存储器", "存储周期", "存储涨价", "存储价格",
    "DRAM", "NAND", "闪存", "内存颗粒", "内存芯片", "接口芯片",
    "DDR4", "DDR5", "LPDDR", "eMMC", "UFS", "企业级SSD", "固态硬盘",
    "澜起", "澜起科技", "兆易创新", "北京君正", "普冉股份", "长鑫存储",
    "三星电子", "三星", "SK海力士", "海力士", "美光", "Micron", "铠侠",
    "AI存储", "AI内存", "端侧存储", "CXL",
]

# ---- 第二级：辅助词，只用来打标签/排序，不单独触发推送 ----
EXTRA_KEYWORDS = [
    "存储", "内存", "涨价", "降价", "合约价", "现货价", "报价", "出货量",
    "产能", "资本开支", "减产", "扩产", "库存", "去库存", "缺货", "供应紧张",
    "晶圆", "封测", "模组", "颗粒", "制程", "堆叠", "层数", "HBM3", "HBM4",
    "服务器", "算力", "数据中心",
]

MAX_ITEMS = 12


def push_plus(title, content):
    if not PUSHPLUS_TOKEN:
        print("⚠️ 未配置 BRIEF_PUSHPLUS_TOKEN，跳过推送")
        return False
    body = json.dumps({
        "token": PUSHPLUS_TOKEN,
        "title": title,
        "content": content,
        "template": "markdown",
    }, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        "http://www.pushplus.plus/send",
        data=body,
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    try:
        resp = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")
        print("PushPlus 返回:", resp[:300])
        return "200" in resp
    except Exception as e:
        print("推送异常:", e)
        return False


def build_markdown(hits, now):
    md = f"## 📑 存储定时简报 · {now.strftime('%m-%d %H:%M')}\n\n"
    if not hits:
        md += "> 数据源正常，本次未命中相关新闻\n\n---\n⚠️ 资讯仅供汇总参考，不构成任何投资建议"
        return md
    md += f"> 本次命中 **{len(hits)}** 条，列出前 {min(len(hits), MAX_ITEMS)} 条\n\n"
    for i, it in enumerate(hits[:MAX_ITEMS], 1):
        md += f"**{i}. {it['title']}**\n"
        md += f"- 来源：{it['source']}｜命中：{'/'.join(it.get('hit', [])[:4])}\n"
        if it["summary"]:
            md += f"- 摘要：{it['summary'][:110]}\n"
        if it["link"]:
            md += f"- [查看原文]({it['link']})\n"
        md += "\n"
    md += "---\n⚠️ 资讯仅供汇总参考，不构成任何投资建议"
    return md


def main():
    dry = "--dry-run" in sys.argv
    now = datetime.now(timezone(timedelta(hours=8)))
    print(f"=== 存储定时简报 {now:%Y-%m-%d %H:%M:%S} (UTC+8) ===")

    items = fetch_all()
    hits = match(items, CORE_KEYWORDS, EXTRA_KEYWORDS)
    print(f"[命中] {len(hits)} 条")

    md = build_markdown(hits, now)
    if dry:
        print("\n----- 简报预览 -----\n" + md)
        return
    push_plus("存储定时简报", md)


if __name__ == "__main__":
    main()
