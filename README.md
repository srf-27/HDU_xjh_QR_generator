# HDU-xjh_QR_generator
杭电大职宣讲会签到码生成器  
基于签到二维码网址生成过于简单而制作  
规则如下  
```python
url = f"http://job.hdu.edu.cn/teachin/qrcode?id={id}&id_code={MD5(id)}&signin=1"
```
依赖安装  
```cmd
pip install -r requirments.txt
```