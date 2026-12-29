# SPDX-License-Identifier: MIT
from pathlib import Path
from hashlib import sha256
from PIL import Image,ImageDraw,ImageFont
font=Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc")
if sha256(font.read_bytes()).hexdigest()!="faa5f3656a78b2e2d450d27fe8382c778bc2b6bb5ea29c986664a6a435056ceb":
    raise ValueError("font")
bg="#152133"
def text(im,x,y,word,size,color):
    ImageDraw.Draw(im).text((x,y),word,fill=color,anchor="mm",font=ImageFont.truetype(str(font),size,index=2))
p=Image.new("RGB",(3200,512),"#10141d")
ImageDraw.Draw(p).rounded_rectangle((95,8,3105,503),36,bg,outline="#42536a",width=3)
text(p,308,78,"RAM  /  39",53,"#99cdff")
for i,label in enumerate(("状态","驱动","依赖","存储","时钟","投票","互连","子设备","等待","日志","页数","错误")):
    text(p,603+208*i,77,label,44,"#b7c7dd")
for i,word in enumerate(("初始","相机时钟","显示时钟")):
    text(p,308,164+i*94,word,49,"#99cdff")
text(p,1600,449,"请拍下整个面板   ·   只在需要时加载时钟   ·   结果保留 45 秒后重启",39,"#a8bedb")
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
            im.paste(a.crop((x,0,x+56,92)),(519+208*j+56*k,118+94*i))
save("strip",p)
save("atlas",a)
example=p.copy()
row(example,0,[411,46,111,1,1,33,77,0,11,128,0,0])
row(example,1,[411,47,111,1,11,61,85,0,3,128,0,0])
row(example,2,[0,48,255,255,31,63,255,255,0,0,30,0])
example.resize((1500,240),Image.Resampling.LANCZOS).save("example.png")
