import random
from playwright.sync_api import sync_playwright
import re
import datetime
import qrcode
from PIL import Image
from hashlib import md5

# 把id加密成id_code,即MD5,由于这个粗糙的加密所以才有机会逃课（
def encode_id(id):
    obj = md5()
    obj.update(id.encode("utf-8"))
    bs = obj.hexdigest()
    return bs

# 生成四个签到码
def gen_signin_qrcodes(urls):
    qr_images = [qrcode.make(url) for url in urls]
    qr_images_rgb = [img.convert('RGB') for img in qr_images]
    width, height = qr_images_rgb[0].size

    combined_img = Image.new('RGB', (width * 2, height * 2), 'white')

    boxes = [
        (0, 0),  # 左上
        (width, 0),  # 右上
        (0, height),  # 左下
        (width, height)  # 右下
    ]

    for img, box in zip(qr_images_rgb, boxes):
        combined_img.paste(img, box)

    combined_img.show()
    return combined_img

# 当前学期大致范围
def current_semester():
    current_semester_start, current_semester_end = '',''
    date = str(datetime.date.today())
    year, month, day = date.split('-')
    month = int(month)
    if 3 <= month <= 8:
        current_semester_start = year+'-03-01'
        current_semester_end = year+'-07-31'
    elif 9 <= month <= 12 or month == 1:
        current_semester_start = year+'-09-01'
        current_semester_end = str(int(year)+1)+'-01-31'
    return current_semester_start, current_semester_end

# 判断活动是否是该学期
def is_in_current_semester_custom(time):
    date = re.search(r'(\d{4}-\d{2}-\d{2})', time).group(1)
    current_semester_start, current_semester_end = current_semester()
    if current_semester_start <= date <= current_semester_end:
        return 1
    else:
        return 0

# 抓取单页
def scrape_single_page(data, url):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(url, wait_until='domcontentloaded', timeout=60_000)

        page.wait_for_selector('ul.infoList.teachinList')

        uls = page.locator('ul.infoList.teachinList')
        for i in range(uls.count()):
            li = uls.nth(i)
            form = li.locator('span').inner_text()
            company = li.locator('a').inner_text()
            href = li.locator('a').get_attribute('href')
            full_url = 'https://job.hdu.edu.cn' + href if href.startswith('/') else href
            id = full_url.split('=')[-1]
            place = li.locator('li').nth(1).inner_text()
            time = li.locator('li').nth(2).inner_text()
            data.append({'company': company, 'url': full_url, 'id':id, 'time': time, 'form': form, 'place': place})
        browser.close()

# 抓取所有当前学期活动
def scrape_multi_pages(data, url):
    page = 1
    # 识别到不是该学期的活动就停止
    while time_validity_judge(data):
        current_url = f'{url}&page={page}'
        scrape_single_page(data, current_url)
        page += 1
        #print(page)

# 判断是否是当前学期,删去非当前学期元素
def time_validity_judge(data):
    if data == []:
        return 1
    flag = 1
    for i in range(-10,0):
        if not is_in_current_semester_custom(data[i]['time']):
            flag = 0
            del data[i:]
            break
    return flag

# 剔除非线下宣讲会及未开始宣讲会
def filter(data):
    today = str(datetime.date.today())
    data = [ _ for _ in data if not(_['form'] == '空中' or _['place'] == '线上宣讲' or re.search(r'(\d{4}-\d{2}-\d{2})', _['time']).group(1) > today)]
    return data

# 随机选取四个
def get_random_4_events(data):
    random.shuffle(data)
    chosen4 = data[:4]
    return chosen4

# 生成签到网址
def gen_signin_address(chosen4):
    urls = []
    for ch in chosen4:
        id = ch['id']
        url = f"http://job.hdu.edu.cn/teachin/qrcode?id={id}&id_code={encode_id(id)}&signin=1"
        urls.append(url)
    return urls

# 列举出所有可用会次
def list(data):
    print("    company","time")
    num = 0
    for _ in data:
        print(num, _['company'], _['time'])
        num += 1
# 自选四个
def choose(data):
    chosen = map(int,input("请输入要选择的场次号").split())
    chosen4 = [data[i] for i in chosen]
    return chosen4

if __name__ == '__main__':
    url = 'https://job.hdu.edu.cn/teachin/index?do1=job.hdu.edu.cn&domain=hdu'
    current_semester()
    data = []
    scrape_multi_pages(data, url)
    data = filter(data)
    list(data)
    ifrandom = int(input("自选场次（0） 或者 随机选择（1）:"))
    if ifrandom == 0:
        chosen4 = choose(data)
    elif ifrandom == 1:
        chosen4 = get_random_4_events(data)
    list(chosen4)
    urls = gen_signin_address(chosen4)
    #print(urls)
    gen_signin_qrcodes(urls)
