# SPDX-License-Identifier: MIT
"""Render a single RAM viewport. The panel library is also used by the VM oracle."""
from hashlib import sha256
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont

BG,FG,BLUE,GREEN,ORANGE,GRAY="#172333","#f1f6fc","#99cdff","#86edd2","#ffbc7b","#b7c7dd"
FONT=Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc")
if sha256(FONT.read_bytes()).hexdigest()!="faa5f3656a78b2e2d450d27fe8382c778bc2b6bb5ea29c986664a6a435056ceb":
    raise ValueError("font")
def text(im,pt,word,size,fill):
    f=ImageFont.truetype(str(FONT),size,index=2)
    ImageDraw.Draw(im).text(pt,word,fill=fill,font=f,anchor="mm")

def panel():
    im=Image.new("RGB",(3200,512),"#10141d")
    pen=ImageDraw.Draw(im)
    pen.rounded_rectangle((160,25,3040,486),40,fill=BG,outline="#354862",width=3)
    text(im,(560,102),"RAM   /   38",69,BLUE)
    text(im,(560,405),"原厂内核存储检查",48,GRAY)
    pen.line((959,89,959,423),fill="#3a495e",width=3)
    for i,name in enumerate(("状态码","驱动","依赖","存储","样本页","错误号")):
        text(im,(1170+i*332,120),name,49,GRAY)
    text(im,(1996,401),"未启动 HyperOS     ·     结束后自动重启     ·     请记录这六组数字",45,GRAY)
    return im

def atlas():
    im=Image.new("RGB",(2640,160),BG)
    for i,label in enumerate(["检查中","通过","未完成"]):
        text(im,(1040+i*640,80),label,110,[BLUE,GREEN,ORANGE][i])
    for i in range(10):
        text(im,(72*i+36,80),str(i),106,FG)
    return im

def draw(mode,nums):
    im=panel()
    a=atlas()
    im.paste(a.crop((720+mode*640,0,720+(mode+1)*640,160)),(240,176))
    for i,n in enumerate(nums):
        for j,d in enumerate(f"{n:03}"):
            x=int(d)*72
            im.paste(a.crop((x,0,x+72,160)),(1062+i*332+j*72,176))
    return im
def raw(im):
    return im.tobytes("raw","BGRX")
def generate():
    for name,im in [("strip",panel()),("atlas",atlas()),("missing",draw(2,[410,46,0,0,0,0])),
                    ("example",draw(1,[0,46,255,255,30,0]))]:
        Path(name+".bin").write_bytes(raw(im))
        im.resize((1400,224),Image.Resampling.LANCZOS).save(name+".png")
