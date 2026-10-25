import os
from PIL import Image, ImageDraw, ImageFilter

def create_app_icon():
    canvas_size = 1024
    img = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))

    # 1. Premium Dark Squircle Base (#0f172a / #1e293b dark slate)
    pad = 56
    w = canvas_size - 2 * pad
    radius = 210

    base = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    bdraw = ImageDraw.Draw(base)
    # Deep obsidian background
    bdraw.rounded_rectangle(
        [pad, pad, pad + w, pad + w],
        radius=radius,
        fill=(15, 23, 42, 255),
        outline=(51, 65, 85, 220),
        width=10
    )

    # Subtle top highlight inside squircle
    highlight = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    hdraw = ImageDraw.Draw(highlight)
    hdraw.rounded_rectangle(
        [pad + 8, pad + 8, pad + w - 8, pad + w - 8],
        radius=radius - 6,
        outline=(255, 255, 255, 25),
        width=4
    )
    base.alpha_composite(highlight)
    img.alpha_composite(base)

    # 2. Sleek Wide Display (Monitor)
    mon_l = 180
    mon_t = 390
    mon_r = canvas_size - 180
    mon_b = 790

    # Monitor Stand / Base
    draw = ImageDraw.Draw(img)
    # Stand base
    draw.rounded_rectangle([392, 805, 632, 835], radius=12, fill=(51, 65, 85, 255), outline=(71, 85, 105, 200), width=6)
    # Stand neck
    draw.rounded_rectangle([488, 770, 536, 815], radius=8, fill=(71, 85, 105, 255))

    # Monitor Bezel
    draw.rounded_rectangle(
        [mon_l, mon_t, mon_r, mon_b],
        radius=36,
        fill=(24, 32, 47, 255),
        outline=(71, 85, 105, 255),
        width=10
    )

    # Screen Display (Deep OLED navy with elegant wallpaper gradient)
    screen_layer = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(screen_layer)
    sdraw.rounded_rectangle(
        [mon_l + 12, mon_t + 12, mon_r - 12, mon_b - 12],
        radius=26,
        fill=(10, 15, 26, 255)
    )
    # Ambient wallpaper gradient
    sdraw.ellipse([mon_l - 60, mon_t + 80, mon_r + 60, mon_b + 120], fill=(29, 78, 216, 90))
    sdraw.ellipse([340, mon_t + 140, 684, mon_t + 360], fill=(59, 130, 246, 75))
    sdraw.ellipse([420, mon_t + 200, 604, mon_t + 320], fill=(147, 197, 253, 90))

    # Clean UI widgets on screen
    sdraw.rounded_rectangle([mon_l + 45, mon_t + 45, mon_l + 255, mon_t + 105], radius=14, fill=(30, 41, 59, 190), outline=(51, 65, 85, 180), width=3)
    sdraw.rounded_rectangle([mon_l + 65, mon_t + 65, mon_l + 155, mon_t + 85], radius=6, fill=(56, 189, 248, 180))

    sdraw.rounded_rectangle([mon_r - 255, mon_t + 45, mon_r - 45, mon_t + 105], radius=14, fill=(30, 41, 59, 190), outline=(51, 65, 85, 180), width=3)
    sdraw.rounded_rectangle([mon_r - 175, mon_t + 65, mon_r - 65, mon_t + 85], radius=6, fill=(16, 185, 129, 180))

    img.alpha_composite(screen_layer)

    # 3. Luminous Warm Light Projection Cone (From Lightbar downward)
    cone_layer = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    cdraw = ImageDraw.Draw(cone_layer)
    cdraw.polygon(
        [(290, 310), (734, 310), (830, 720), (194, 720)],
        fill=(245, 158, 11, 45)
    )
    cdraw.polygon(
        [(350, 310), (674, 310), (730, 580), (294, 580)],
        fill=(251, 191, 36, 55)
    )
    cone_layer = cone_layer.filter(ImageFilter.GaussianBlur(28))
    img.alpha_composite(cone_layer)

    # 4. Realistic Monitor Light Bar Clip / Pivot Mount
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([476, 315, 548, 410], radius=14, fill=(45, 55, 72, 255), outline=(100, 116, 139, 220), width=6)
    draw.ellipse([494, 345, 530, 381], fill=(30, 41, 59, 255), outline=(148, 163, 184, 220), width=5)

    # 5. Screen Light Bar (Mounted securely directly atop screen bezel)
    bar_y = 270
    bar_h = 60
    bar_l = 180
    bar_r = canvas_size - 180

    # Bar aluminum chassis
    draw.rounded_rectangle(
        [bar_l, bar_y, bar_r, bar_y + bar_h],
        radius=30,
        fill=(30, 41, 59, 255),
        outline=(100, 116, 139, 255),
        width=8
    )

    # LED Strip Glow Layer (Warm Gold + Daylight White)
    glow_strip = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    gsdraw = ImageDraw.Draw(glow_strip)
    gsdraw.rounded_rectangle([bar_l + 16, bar_y + 10, bar_r - 16, bar_y + bar_h - 10], radius=20, fill=(245, 158, 11, 230))
    glow_strip = glow_strip.filter(ImageFilter.GaussianBlur(10))
    img.alpha_composite(glow_strip)

    # Luminous Core LED
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        [bar_l + 20, bar_y + 12, bar_r - 20, bar_y + bar_h - 12],
        radius=16,
        fill=(254, 243, 199, 255)
    )
    draw.rounded_rectangle(
        [bar_l + 60, bar_y + 20, bar_r - 60, bar_y + bar_h - 20],
        radius=8,
        fill=(255, 255, 255, 255)
    )

    # 6. Presence Emerald Badge (Bottom-Right Floating Island)
    dot_cx = canvas_size - 170
    dot_cy = canvas_size - 170
    r = 65

    # Glowing aura
    aura = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    adraw = ImageDraw.Draw(aura)
    adraw.ellipse([dot_cx - r - 22, dot_cy - r - 22, dot_cx + r + 22, dot_cy + r + 22], fill=(16, 185, 129, 90))
    aura = aura.filter(ImageFilter.GaussianBlur(18))
    img.alpha_composite(aura)

    # Dark background ring & emerald core
    draw = ImageDraw.Draw(img)
    draw.ellipse(
        [dot_cx - r, dot_cy - r, dot_cx + r, dot_cy + r],
        fill=(15, 23, 42, 255),
        outline=(16, 185, 129, 255),
        width=12
    )
    draw.ellipse(
        [dot_cx - r + 18, dot_cy - r + 18, dot_cx + r - 18, dot_cy + r - 18],
        fill=(16, 185, 129, 255)
    )
    draw.ellipse(
        [dot_cx - 16, dot_cy - 28, dot_cx + 8, dot_cy - 8],
        fill=(255, 255, 255, 220)
    )

    # 7. Super-sampled Resize & Save
    out_dir = r"E:\Users\Documents\Projects\lab_desk_console"
    png_path = os.path.join(out_dir, "app_icon.png")
    ico_path = os.path.join(out_dir, "app_icon.ico")

    # High-resolution PNG (256x256)
    icon_256 = img.resize((256, 256), Image.Resampling.LANCZOS)
    icon_256.save(png_path, format="PNG")

    # Multi-resolution ICO for Windows
    sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)]
    icon_images = [img.resize(s, Image.Resampling.LANCZOS) for s in sizes]
    icon_images[0].save(
        ico_path,
        format="ICO",
        sizes=sizes,
        append_images=icon_images[1:]
    )
    print(f"Icons generated:\n  {png_path}\n  {ico_path}")

if __name__ == "__main__":
    create_app_icon()
