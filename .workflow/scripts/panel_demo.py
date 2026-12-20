"""Reproducible fictional examples with local artwork and short original tones."""
import base64
import io
import math
import struct
import wave


def audio(notes):
    buffer=io.BytesIO()
    rate=12000
    with wave.open(buffer,'wb') as out:
        out.setparams((1,2,rate,0,'NONE',''))
        for note in notes:
            w=2*math.pi*440*2**((note-69)/12)
            samples=[]
            for i in range(rate//2):
                t=i/rate
                envelope=min(1,t*100,(0.5-t)*50)*math.exp(-4*t)
                signal=math.sin(w*t)+0.3*math.sin(w*2*t)+0.34*math.sin(w*t/2)
                samples.append(int(10500*signal*envelope))
            out.writeframes(struct.pack('<%dh'%len(samples),*samples))
    return 'data:audio/wav;base64,'+base64.b64encode(buffer.getvalue()).decode()


def picture(i,j):
    bg=['#ead4ae','#ffce7c'][i]
    ink=['#6b3925','#1b5a45'][i]
    title=[['Coffee','Slow pour','First sip'],['Citrus','Juice','Sunshine']][i][j]
    icon=('<path d="M100 175 h200 q0 150 -100 150 t-100 -150" fill="#fff5de"/><ellipse cx="200" cy="175" rx="100" ry="32" fill="#814832" stroke="#fff5de" stroke-width="10"/>' if not i else
          '<circle cx="200" cy="230" r="115" fill="#ff852c" stroke="#fff4cf" stroke-width="12"/>'+''.join(f'<path stroke="#fff4cf" stroke-width="7" d="M200 230V115" transform="rotate({n*45} 200 230)"/>' for n in range(8)))
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 460"><rect width="400" height="460" fill="{bg}"/><circle fill="{ink}" cx="{100+j*100}" cy="335" r="190"/>{icon}<text x="200" y="90" fill="{ink}" text-anchor="middle" font-family="Georgia" font-style="italic" font-size="68">{title}</text><text x="200" y="407" fill="white" text-anchor="middle" font-size="19">0{j+1} / 03</text></svg>'
    return 'data:image/svg+xml;base64,'+base64.b64encode(svg.encode()).decode()


def demo():
    from panels import card,document,panel,rows
    groups=['demo.coffee','demo.citrus']
    media=[card(name,'图文','3 张 · 演示插画','可翻页',images=[picture(i,j) for j in range(3)]) for i,name in enumerate(['晨间咖啡','橙味午后'])]
    accounts=[card('@'+g,'US','带货 · 图文可用','演示账号') for g in groups]
    products=[card(name,groups[i],'模拟商品 · '+str(i+1),'示例',images=[picture(i,1)]) for i,name in enumerate(['陶瓷咖啡杯','鲜橙礼盒'])]
    sounds=[audio(seq) for seq in [[60,64,67,71,72,71,67,64],[62,69,73,74,71,69,66,62]]]
    music=[card(title,g,'4 秒 · 本地原创试听','演示',audio=sounds[j]) for g in groups for j,title in enumerate(['午后慢拍','清晨节奏'])]
    plan=dict(accounts={g:dict(numbers=[i+1],times=[f'2030-01-0{i+2}T11:00:00-05:00'],remaining=[]) for i,g in enumerate(groups)})
    datasets=dict(media=media,accounts=accounts,products=products,music=music,schedule=rows('schedule',plan))
    return document([(k,panel(k,v)[0]) for k,v in datasets.items()],True)
