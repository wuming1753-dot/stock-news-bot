import feedparser
import requests
import os

# ========= 配置项 =========
PUSHPLUS_TOKEN = os.getenv("BRIEF_PUSHPLUS_TOKEN", "")
KEYWORDS = [
    "澜起科技","兆易创新","北京君正","普冉股份","长鑫存储",
    "HBM","高带宽内存","DRAM","NAND","NOR Flash","存储涨价",
    "三星","SK海力士","美光","内存接口芯片","存储周期"
]
RSS_URLS = [
    "https://www.cls.cn/rss",
    "https://www.kingkelab.com/rss"
]
# ==========================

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
    print("推送结果：", resp.text)

def main():
    news_list = []
    for url in RSS_URLS:
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries:
                full_text = entry.get("title", "") + entry.get("summary", "")
                if match_news(full_text):
                    news_list.append({
                        "title": entry.get("title", ""),
                        "summary": entry.get("summary", ""),
                        "link": entry.get("link", "")
                    })
        except Exception as e:
            print(f"RSS读取失败 {url}: {e}")
    
    if not news_list:
        md_text = "# 📑存储定时简报\n> 当前暂无匹配新闻\n\n⚠️资讯仅供汇总，不构成投资建议"
    else:
        md_text = "# 📑存储定时简报\n\n"
        for item in news_list:
            md_text += f"### {item['title']}\n> 摘要：{item['summary']}\n🔗 {item['link']}\n\n"
        md_text += "\n⚠️资讯仅供汇总，不构成投资建议"
    send_pushplus("存储定时简报", md_text)
    print(f"本次简报共匹配 {len(news_list)} 条资讯")

if __name__ == "__main__":
    main()
