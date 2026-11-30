"""Send a 128x64 1-bit frame to the STM32 USB LCD. Requires pyserial and Pillow."""
import argparse, struct, zlib
from PIL import Image, ImageDraw, ImageFont, ImageOps
import serial

def frame_bytes(image):
    image = ImageOps.fit(image.convert('L'), (128, 64), method=Image.Resampling.LANCZOS)
    pixels = image.load()
    out = bytearray(1024)
    for y in range(64):
        for x in range(128):
            if pixels[x, y] < 128:
                out[y * 16 + x // 8] |= 0x80 >> (x % 8)
    return out

def demo():
    im = Image.new('L', (128, 64), 255)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 127, 63), outline=0)
    d.line((0, 0, 127, 63), fill=0)
    d.line((0, 63, 127, 0), fill=0)
    d.rectangle((13, 23, 115, 41), fill=255, outline=0)
    d.text((23, 27), 'FRAME 128x64', fill=0)
    d.rectangle((3, 3, 12, 12), fill=0)
    d.ellipse((115, 51, 124, 60), fill=0)
    return im

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--port', default='COM9')
    p.add_argument('--brightness', type=int, choices=range(101), default=50)
    p.add_argument('image', nargs='?', help='image file; omit for test pattern')
    args=p.parse_args()
    image=Image.open(args.image) if args.image else demo()
    frame=frame_bytes(image)
    with serial.Serial(args.port, 921600, timeout=60, write_timeout=5) as port:
        port.reset_input_buffer()
        payload=bytes([args.brightness])+frame
        port.write(b'FRAME\n'+payload+struct.pack('<I',zlib.crc32(payload)))
        reply=port.readline().strip()
        if reply != b'OK FRAME': raise RuntimeError(f'Frame failed: {reply!r}')
        print('OK FRAME')
if __name__ == '__main__': main()
