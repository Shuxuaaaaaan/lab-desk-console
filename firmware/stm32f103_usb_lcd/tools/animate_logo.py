"""Animate the OpenAI Blossom on the USB LCD; press Ctrl+C to stop."""
import argparse, math, struct, time, zlib
from pathlib import Path
from PIL import Image, ImageDraw, ImageChops
import serial
from send_frame import frame_bytes

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--port',default='COM9')
p.add_argument('--brightness',type=int,choices=range(101),default=50)
p.add_argument('--cycles', type=int,default=0,help='0 loops indefinitely')
a=p.parse_args()
logo=Image.open(Path(__file__).parent/'assets/OpenAI-black-monoblossom.png').convert('RGBA')
logo=logo.crop(logo.getbbox())
mark=logo.resize((58,58),Image.Resampling.LANCZOS)
mark_layer=Image.new('RGBA',(128,64),(0,0,0,0))
mark_layer.alpha_composite(mark,(35,3))
mark_alpha=mark_layer.getchannel('A')
def image_for_radius(radius, angle):
    im=Image.new('RGBA',(128,64),'white')
    if radius < 1:
        im.putpixel((64,32),(0,0,0,255))
    else:
        reveal=Image.new('L',(128,64),0)
        ImageDraw.Draw(reveal).ellipse((64-radius,32-radius,64+radius,32+radius),fill=255)
        visible=mark_layer.rotate(angle,resample=Image.Resampling.BICUBIC,center=(64,32))
        visible.putalpha(ImageChops.multiply(visible.getchannel('A'),reveal))
        im.alpha_composite(visible)
    return im
radii=list(range(0,43))+[43]*8+list(range(42,-1,-1))+[0]*4
frames=[frame_bytes(image_for_radius(r,i*2)) for i,r in enumerate(radii)]
with serial.Serial(a.port,921600,timeout=60,write_timeout=5) as port:
    port.reset_input_buffer()
    cycle=0
    while not a.cycles or cycle<a.cycles:
        for frame in frames:
            t=time.perf_counter()
            payload=bytes([a.brightness])+frame
            port.write(b'FRAME\n'+payload+struct.pack('<I',zlib.crc32(payload)))
            reply=port.readline().strip()
            if reply!=b'OK FRAME': raise RuntimeError(f'Frame error: {reply!r}')
            elapsed=time.perf_counter()-t
            if elapsed < 1/15: time.sleep(1/15-elapsed)
            print(f'frame {elapsed:.3f}s',flush=True)
        cycle+=1
