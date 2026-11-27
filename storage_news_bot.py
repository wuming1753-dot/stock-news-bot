import feedparser
import requests
import os
from datetime import datetime

# ========= 配置 =========
PUSHPLUS_TOKEN = os.getenv("PUSHPLUS_TOKEN", "")
WECOM_WEBHOOK = os.getenv("WECOM_WEBHOOK", "")
KEYWORDS = [
    "澜起科技","兆易创新","北京君正","普冉股份","长鑫存储",
    "HBM","高带宽内存","DRAM","NAND","NOR Flash","存储涨价",
    "三星","SK海力士","美光","内存接口芯片","存储周期"
     "HBM", "高带宽存储器",
    "三星", "Samsung",
    "澜起", "澜起科技",
    "存储周期", "存储复苏", "存储涨价", "存储下行",
    "DRAM", "内存芯片",
    "NAND", "闪存", "NAND Flash",
    "兆易创新", "北京君正",
    "存储芯片", "存储器",
    "DDR", "DDR5",
    "AI存储", "AI内存",
    "SK海力士", "美光", "Micron", "Hynix",
    "晶圆代工", "2nm",
    "算力芯片", "AI芯片",
    "库存", "去库存", "涨价", "报价"
]
RSS_URLS = [
    "https://www.cls.cn/rss",
    "https://www.kingkelab.com/rss"
    "https://www.stcn.com/rss/feed",
    "https://www.cnstock.com/rss/feed",
    "https://finance.eastmoney.com/a/rss.xml",
    # 下面海外源，先注释掉，测试稳定后再打开
    # "https://www.trendforce.com/rss/rss.xml",
    # "https://www.digitimes.com/news/rss.xml"
]
RECORD_FILE = "record.txt"
# ==========================

def load_history():
    if not os.path.exists(RECORD_FILE):
        return set()
    with open(RECORD_FILE, "r", encoding="utf-8") as f:
        return set(line.strip() for line in f.readlines())

def save_history(news_id_set):
    with open(RECORD_FILE, "w", encoding="utf-8") as f:
        for nid in news_id_set:
            f.write(nid + "\n")

def match_news(text: str) -> bool:
    return any(k in text for k in KEYWORDS)

def send_pushplus(title: str, content: str):
    if not PUSHPLUS_TOKEN:
        print("缺少PushPlus Token")
        return
    resp = requests.post("http://www.pushplus.plus/send", json={
        "token": PUSHPLUS_TOKEN,
        "title": title,
        "content": content,
        "template": "markdown"
    }, timeout=10)
    print("PushPlus返回：", resp.text)

def send_wecom(content: str):
    if not WECOM_WEBHOOK:
        return
    requests.post(WECOM_WEBHOOK, json={"msgtype": "markdown", "markdown": {"content": content}})

def main():
    history = load_history()
    new_news = []
    for url in RSS_URLS:
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries:
                nid = entry.get("id", entry.get("link"))
                full_text = entry.get("title", "") + entry.get("summary", "")
                if nid not in history and match_news(full_text):
                    new_news.append({
                        "id": nid,
                        "title": entry.get("title"),
                        "summary": entry.get("summary"),
                        "link": entry.get("link")
                    })
        except Exception as e:
            print(f"RSS读取失败 {url}: {e}")
    if new_news:
        md = "# 🚨存储板块异动新闻\n\n"
        for item in new_news:
            md += f"### {item['title']}\n> {item['summary']}\n🔗 {item['link']}\n\n"
        md += "⚠️资讯仅供汇总，不构成投资建议"
        send_pushplus("存储异动提醒", md)
        # 更新历史记录
        for item in new_news:
            history.add(item["id"])
        save_history(history)
    else:
        print("无新增匹配新闻")
    # 15点触发收盘简报（简易版本，后续你可以再加股价）
    now = datetime.now()
    if now.hour == 15 and now.minute >= 30:
        close_md = "# 📊存储板块收盘简报\n> 今日行情复盘\n⚠️资讯仅供汇总，不构成投资建议"
        send_wecom(close_md)

if __name__ == "__main__":
    main()
