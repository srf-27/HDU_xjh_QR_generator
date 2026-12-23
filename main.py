import base64
import datetime
import math
import os
import random
import re
import shutil
import sys
import unicodedata
import zlib
from hashlib import md5
from urllib.parse import urljoin

import qrcode
import requests
from bs4 import BeautifulSoup
from PIL import Image, ImageDraw, ImageFont

BASE_URL = "https://job.hdu.edu.cn"
LIST_URL = f"{BASE_URL}/teachin/index?do1=job.hdu.edu.cn&domain=hdu"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
PAYLOAD_RE = re.compile(
    r'Base64\.decode\(\s*unzip\(\s*"([^"]+)"\s*\)\.substr\((\d+)\)\s*\)\.substr\((\d+)\)'
)
DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")
ID_RE = re.compile(r"(?:/id/|[?&]id=)(\d+)")


def build_signin_url(event_id: str) -> str:
    code = md5(event_id.encode("utf-8")).hexdigest()
    return f"http://job.hdu.edu.cn/teachin/qrcode?id={event_id}&id_code={code}&signin=1"


def get_current_semester(today: datetime.date | None = None) -> tuple[str, str]:
    d = today or datetime.date.today()
    if 3 <= d.month <= 8:
        return f"{d.year}-03-01", f"{d.year}-08-31"
    if d.month >= 9:
        return f"{d.year}-09-01", f"{d.year + 1}-01-31"
    return f"{d.year - 1}-09-01", f"{d.year}-02-29"


def parse_page(page_html: str) -> tuple[list[dict], str | None]:
    # 页面列表通常内嵌在 zlib+Base64 脚本负载中
    if m := PAYLOAD_RE.search(page_html):
        unzipped = zlib.decompress(base64.b64decode(m[1])).decode("utf-8")
        page_html = base64.b64decode(unzipped[int(m[2]):]).decode("utf-8")[int(m[3]):]

    soup = BeautifulSoup(page_html, "html.parser")
    events = []
    for ul in soup.select("ul.infoList.teachinList"):
        lis = ul.find_all("li", recursive=False)
        link = lis[0].find("a", href=True) if len(lis) >= 3 else None
        if not link or not (id_m := ID_RE.search(urljoin(BASE_URL, link["href"]))):
            continue
        time_text = lis[2].get_text(strip=True)
        date_m = DATE_RE.search(time_text)
        events.append({
            "id": id_m[1],
            "company": link.get("title") or link.get_text(strip=True),
            "time": time_text,
            "date": date_m[1] if date_m else "",
            "form": (s := lis[0].find("span")) and s.get_text(strip=True) or "",
            "place": lis[1].get_text(strip=True),
        })

    nxt = soup.select_one("div.pages li.next a[href]")
    href = nxt["href"].strip() if nxt else ""
    next_url = urljoin(BASE_URL, href) if href and not href.startswith("javascript") else None
    return events, next_url


def fetch_available_events(max_pages: int = 30) -> list[dict]:
    sem_start, sem_end = get_current_semester()
    today = datetime.date.today().isoformat()
    session = requests.Session()
    session.headers.update(HEADERS)

    events, seen_ids, visited = [], set(), set()
    url: str | None = LIST_URL

    for _ in range(max_pages):
        if not url or url in visited:
            break
        visited.add(url)
        resp = session.get(url, timeout=15)
        resp.raise_for_status()
        page_events, url = parse_page(resp.text)
        if not page_events:
            break

        older = False
        for ev in page_events:
            if ev["date"] and ev["date"] < sem_start:
                older = True
                continue
            if (
                ev["id"] in seen_ids
                or (ev["date"] and not (sem_start <= ev["date"] <= min(sem_end, today)))
                or any(k in ev["form"] for k in ("线上", "空中"))
                or "线上" in ev["place"]
            ):
                continue
            seen_ids.add(ev["id"])
            events.append(ev)
        if older:
            break
    return events


def fit_cell(text: str, width: int) -> str:
    out, cur = [], 0
    for ch in text:
        w = 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
        if cur + w > width:
            while out and cur + 1 > width:
                cur -= 2 if unicodedata.east_asian_width(out.pop()) in ("W", "F") else 1
            out.append("…")
            cur += 1
            break
        out.append(ch)
        cur += w
    return "".join(out) + " " * max(0, width - cur)


def parse_indices(raw: str, limit: int) -> list[int] | None:
    tokens = [t for t in re.split(r"[\s,，]+", raw.strip()) if t]
    if not tokens:
        return []
    try:
        nums = [int(t) for t in tokens]
    except ValueError:
        return None
    return list(dict.fromkeys(nums)) if all(0 <= i < limit for i in nums) else None


def render_page(events: list[dict], page: int, page_size: int) -> tuple[int, int]:
    total_pages = max(1, math.ceil(len(events) / page_size))
    page = max(0, min(page, total_pages - 1))
    cols = shutil.get_terminal_size((100, 30)).columns
    w_idx, w_time, w_place = 4, 27, 18
    w_comp = max(16, cols - w_idx - w_time - w_place - 6)

    os.system("cls" if os.name == "nt" else "clear")
    print(f"可用线下宣讲会（第 {page + 1}/{total_pages} 页，共 {len(events)} 场）")
    print(f"{fit_cell('编号', w_idx)}  {fit_cell('时间', w_time)}  {fit_cell('地点', w_place)}  {fit_cell('单位', w_comp)}")
    print("-" * min(cols - 1, w_idx + w_time + w_place + w_comp + 6))

    chunk = events[page * page_size : (page + 1) * page_size]
    for offset, ev in enumerate(chunk, start=page * page_size):
        print(f"{fit_cell(str(offset), w_idx)}  {fit_cell(ev['time'], w_time)}  {fit_cell(ev['place'], w_place)}  {fit_cell(ev['company'], w_comp)}")
    print("\n" * (page_size - len(chunk)), end="")
    return page, total_pages


def browse_and_choose(events: list[dict]) -> list[dict]:
    page_size = max(5, min(20, shutil.get_terminal_size((100, 30)).lines - 7))
    page = 0

    if os.name == "nt" and sys.stdin.isatty():
        import msvcrt

        while True:
            page, total_pages = render_page(events, page, page_size)
            print("[←/→ 或 A/D] 翻页  [Enter] 输入编号选择  [Q] 退出")
            ch = msvcrt.getwch()
            if ch in ("\x00", "\xe0"):
                ext = msvcrt.getwch()
                page += -1 if ext in ("K", "I") else (1 if ext in ("M", "Q") else 0)
            elif ch.lower() in ("a", "p"):
                page -= 1
            elif ch.lower() in ("d", "n"):
                page += 1
            elif ch.lower() in ("q", "\x1b", "\x03"):
                return []
            elif ch in ("\r", "\n", "s", "S"):
                indices = parse_indices(input("请输入编号（空格/逗号分隔，直接回车继续翻页）："), len(events))
                if indices is None:
                    input(f"无效输入，范围 0 ~ {len(events) - 1}（回车继续）...")
                elif indices:
                    return [events[i] for i in indices]
    else:
        while True:
            page, _ = render_page(events, page, page_size)
            cmd = input("[n] 下一页  [p] 上一页  [q] 退出，或直接输入编号：").strip()
            if cmd.lower() in ("n", "d"):
                page += 1
            elif cmd.lower() in ("p", "a"):
                page -= 1
            elif cmd.lower() == "q":
                return []
            elif indices := parse_indices(cmd, len(events)):
                return [events[i] for i in indices]
            else:
                input(f"无效输入，范围 0 ~ {len(events) - 1}（回车继续）...")


def gen_signin_qrcodes(items: list[tuple[str, str]], output_path: str = "signin_qrcodes.png") -> None:
    qr_size, label_h = 330, 36
    cols = 1 if len(items) == 1 else 2
    rows = math.ceil(len(items) / cols)
    canvas = Image.new("RGB", (qr_size * cols, (qr_size + label_h) * rows), "white")
    draw = ImageDraw.Draw(canvas)

    font = ImageFont.load_default()
    for path in ("C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf"):
        if os.path.exists(path):
            font = ImageFont.truetype(path, 15)
            break

    for idx, (label, url) in enumerate(items):
        qr = qrcode.QRCode(border=2, box_size=8)
        qr.add_data(url)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
        img = img.resize((qr_size, qr_size), Image.Resampling.NEAREST)
        x, y = (idx % cols) * qr_size, (idx // cols) * (qr_size + label_h)
        canvas.paste(img, (x, y))
        draw.text((x + 12, y + qr_size + 6), label[:19] + "…" if len(label) > 20 else label, fill="black", font=font)

    canvas.save(output_path)
    canvas.show()


def main() -> None:
    mode = input("模式：自选场次(0) / 随机4场(1) / 手动输入ID(2) [默认1]: ").strip() or "1"
    if mode == "2":
        ids = list(dict.fromkeys(t for t in re.split(r"[\s,，]+", input("请输入活动 ID（空格/逗号分隔）：")) if t.isdigit()))
        if not ids:
            print("未输入有效数字 ID。")
            return
        selected = [(f"场次 {i + 1}", build_signin_url(eid)) for i, eid in enumerate(ids)]
    else:
        print("正在获取本学期宣讲会列表...")
        events = fetch_available_events()
        if not events:
            print("未找到本学期已开始的线下宣讲会。")
            return
        chosen = browse_and_choose(events) if mode == "0" else random.sample(events, k=min(4, len(events)))
        if not chosen:
            print("已取消选择。")
            return
        print("\n已选场次：")
        for ev in chosen:
            print(f"- {ev['company']} ({ev['time']})")
        selected = [(ev["company"], build_signin_url(ev["id"])) for ev in chosen]

    gen_signin_qrcodes(selected)
    print("\n签到二维码已保存至 signin_qrcodes.png")


if __name__ == "__main__":
    main()
