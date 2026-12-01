# -*- coding: utf-8 -*-
"""
存储异动提醒 + 企业微信收盘简报（原 B + C 方案：增量去重，有新消息才推）
- 工作日每 10 分钟跑一次（GitHub Actions 调度）
- 用 record.txt 记录已推送新闻 id，只推新出现的命中新闻 → PushPlus
- 北京时间 15:35~16:30 这个窗口跑的时候，额外给企业微信群机器人发一份收盘汇总简报

依赖：纯标准库
密钥：PUSHPLUS_TOKEN、WECOM_WEBHOOK
测试：python3 storage_news_bot.py --dry-run   不推送，只打印
"""
import os
import sys
import json
import urllib.request
from datetime import datetime, timedelta, timezone

from news_sources import fetch_all, match

PUSHPLUS_TOKEN = os.getenv("PUSHPLUS_TOKEN", "").strip()
WECOM_WEBHOOK = os.getenv("WECOM_WEBHOOK", "").strip()
RECORD_FILE = "record.txt"

CORE_KEYWORDS = [
    "HBM", "高带宽内存", "存储芯片", "存储器", "存储周期", "存储涨价", "存储价格",
    "DRAM", "NAND", "闪存", "内存颗粒", "内存芯片", "接口芯片",
    "DDR4", "DDR5", "LPDDR", "eMMC", "UFS", "企业级SSD", "固态硬盘",
    "澜起", "澜起科技", "兆易创新", "北京君正", "普冉股份", "长鑫存储",
    "三星电子", "三星", "SK海力士", "海力士", "美光", "Micron", "铠侠",
    "AI存储", "AI内存", "端侧存储", "CXL",
]

EXTRA_KEYWORDS = [
    "存储", "内存", "涨价", "降价", "合约价", "现货价", "报价", "出货量",
    "产能", "资本开支", "减产", "扩产", "库存", "去库存", "缺货", "供应紧张",
    "晶圆", "封测", "模组", "颗粒", "制程", "堆叠", "层数", "HBM3", "HBM4",
]

MAX_RECORD = 1500  # record.txt 最多保留多少条 id，防止无限膨胀


def load_history():
    if not os.path.exists(RECORD_FILE):
        return []
    with open(RECORD_FILE, "r", encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip()]


def save_history(ids):
    ids = ids[-MAX_RECORD:]
    with open(RECORD_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(ids) + "\n")


def post_json(url, payload):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/json; charset=utf-8"})
    return urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")


def push_plus(title, content):
    if not PUSHPLUS_TOKEN:
        print("⚠️ 未配置 PUSHPLUS_TOKEN，跳过 PushPlus")
        return
    try:
        print("PushPlus 返回:", post_json("http://www.pushplus.plus/send", {
            "token": PUSHPLUS_TOKEN, "title": title,
            "content": content, "template": "markdown"})[:200])
    except Exception as e:
        print("PushPlus 异常:", e)


def push_wecom(content):
    if not WECOM_WEBHOOK:
        print("⚠️ 未配置 WECOM_WEBHOOK，跳过企业微信")
        return
    try:
        print("企业微信返回:", post_json(WECOM_WEBHOOK, {
            "msgtype": "markdown", "markdown": {"content": content}})[:200])
    except Exception as e:
        print("企业微信异常:", e)


def is_close_window(now):
    """收盘窗口：工作日 15:35 - 16:30（北京时间）"""
    if now.weekday() >= 5:
        return False
    return (now.hour == 15 and now.minute >= 35) or (now.hour == 16 and now.minute <= 30)


def build_alert(news):
    md = f"## 🚨 存储异动提醒 · {len(news)} 条新消息\n\n"
    for i, it in enumerate(news[:10], 1):
        md += f"**{i}. {it['title']}**\n- 来源：{it['source']}｜命中：{'/'.join(it.get('hit', [])[:4])}\n"
        if it["summary"]:
            md += f"- 摘要：{it['summary'][:100]}\n"
        if it["link"]:
            md += f"- [原文]({it['link']})\n"
        md += "\n"
    md += "---\n⚠️ 资讯仅供汇总参考，不构成任何投资建议"
    return md


def build_close_report(hits, now):
    md = f"## 📊 存储板块收盘简报 · {now:%Y-%m-%d}\n\n"
    md += "**关注标的**（需自行核对收盘价，此处仅列新闻）\n\n"
    md += "> 澜起科技 / 兆易创新 / 北京君正 / 普冉股份 / 长鑫存储(未上市)\n\n"
    if hits:
        md += f"**今日相关资讯 {len(hits)} 条**\n\n"
        for i, it in enumerate(hits[:8], 1):
            md += f"{i}. [{it['title']}]({it['link']})\n"
            md += f"   > {it['source']}｜{'/'.join(it.get('hit', [])[:3])}\n"
    else:
        md += "**今日无新增相关资讯**\n"
    md += "\n---\n⚠️ 资讯仅供汇总参考，不构成任何投资建议"
    return md


def main():
    dry = "--dry-run" in sys.argv
    now = datetime.now(timezone(timedelta(hours=8)))
    print(f"=== 异动监控 {now:%Y-%m-%d %H:%M:%S} (UTC+8) ===")

    items = fetch_all()
    hits = match(items, CORE_KEYWORDS, EXTRA_KEYWORDS)
    history = load_history()
    known = set(history)
    new_items = [it for it in hits if it["id"] not in known]
    print(f"[命中] {len(hits)} 条，其中新增 {len(new_items)} 条")

    if new_items:
        md = build_alert(new_items)
        if dry:
            print("\n----- 异动内容预览 -----\n" + md)
        else:
            push_plus(f"存储异动 {len(new_items)} 条新消息", md)
            save_history(history + [it["id"] for it in new_items])
    else:
        print("无新增命中新闻，静默不发（记录文件未变化）")

    if is_close_window(now):
        print("→ 进入收盘窗口，追加企业微信收盘简报")
        md = build_close_report(hits, now)
        if dry:
            print("\n----- 收盘简报预览 -----\n" + md)
        else:
            push_wecom(md)


if __name__ == "__main__":
    main()
