# HDU-xjh_QR_generator
杭电大职宣讲会签到码生成器  

依赖安装  
```cmd
pip install -r requirements.txt
```

基于签到二维码网址生成过于简单而制作  
规则如下  
```python
url = f"http://job.hdu.edu.cn/teachin/qrcode?id={id}&id_code={MD5(id)}&signin=1"
```
~~所以其实这个脚本也是个鸡肋~~  
**只要到相应活动页面得到id就可以制作二维码了**  
~~此脚本本质废品~~