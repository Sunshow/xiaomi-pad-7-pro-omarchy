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
    ("RAM  /  40","状态 驱动 依赖 存储 时钟 投票 互连 日志 UFS 样本 序号 错误"),
    ("系统分区","表页 映射 段数 边界 跨段 只读 挂载 目录 卸载 回收 清理 复核"))):
    text(p,308,104+k*193,title,53,"#99cdff")
    for i,word in enumerate(columns.split()):
        text(p,603+208*i,62+193*k,word,43,"#b7c7dd" if not k else "#86e5d1")
text(p,1600,450,"请拍下两行数字    ·    只读检查完成后保留 45 秒，再自动重启",41,"#a8bedb")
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
row(example,0,[0,48,255,255,127,63,511,122,1,30,8,0])
row(example,1,[98,8,15,30,7,8,8,103,8,8,0,1])
example.resize((1500,240),Image.Resampling.LANCZOS).save("example.png")
row(p,0,[410,46,0,0,0,0,0,0,0,0,0,0])
row(p,1,[0]*12)
save("missing",p)
