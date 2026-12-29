# SPDX-License-Identifier: MIT
from hashlib import sha256
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
font=Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc")
if sha256(font.read_bytes()).hexdigest()!="faa5f3656a78b2e2d450d27fe8382c778bc2b6bb5ea29c986664a6a435056ceb":
    raise ValueError("font")
bg="#152133"
def text(im,x,y,word,size,color):
    ImageDraw.Draw(im).text((x,y),word,fill=color,anchor="mm",font=ImageFont.truetype(str(font),size,index=2))
p=Image.new("RGB",(3200,512),"#10141d")
d=ImageDraw.Draw(p)
d.rounded_rectangle((95,8,3105,503),36,bg,outline="#42536a",width=3)
d.line((137,211,3063,211),fill="#3b526f",width=2)
for k,(title,columns) in enumerate((
    ("RAM  /  43","状态 回程 本次 下次 路径 设备 参数 长度 算法 摘要 模式 冲突"),
    ("内核校验","校验 读数 验表 回收 文件 固件 清理 复核 UFS 类型 阶段 错误"))):
    text(p,308,104+k*193,title,53,"#99cdff")
    for i,word in enumerate(columns.split()):
        text(p,603+208*i,62+193*k,word,43,"#b7c7dd" if not k else "#86e5d1")
text(p,1600,450,"请拍下两行数字　·　45 秒后自动重启，返回 Omarchy",41,"#a8bedb")
a=Image.new("RGB",(560,92),bg)
for d in range(10):text(a,28+56*d,45,str(d),72,"#eef6ff")
def save(name,im):
    buf=im.tobytes("raw","BGRX")
    Path(name+".bin").write_bytes(buf)
    print(name,sha256(buf).hexdigest())
def row(im,i,nums):
    for j,num in enumerate(nums):
        for k,v in enumerate(f"{num:03}"):
            x=56*int(v)
            im.paste(a.crop((x,0,x+56,92)),(519+208*j+56*k,99+193*i))
save("strip",p)
save("atlas",a)
example=p.copy()
row(example,0,[733,7,1,2,23,9,24,0,0,0,0,0])
row(example,1,[8,26,8,8,12,3,0,1,1,2,4,0])
example.resize((1500,240),Image.Resampling.LANCZOS).save("example.png")
row(p,0,[410,0,0,0,0,0,0,0,0,0,0,0])
row(p,1,[0]*12)
save("missing",p)
