from flask import Flask, render_template, request, jsonify, send_file, url_for
import os, uuid, base64
from PIL import Image, ImageFilter, ImageEnhance, ImageDraw, ImageFont
import numpy as np
import io

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max
UPLOAD_FOLDER = 'static/uploads'
OUTPUT_FOLDER = 'static/output'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(OUTPUT_FOLDER, exist_ok=True)

ISRAEL_BLUE = (0, 56, 184)      # flag blue
ISRAEL_LIGHT_BLUE = (70, 130, 200)
ISRAEL_WHITE = (255, 255, 255)
ISRAEL_GOLD = (255, 215, 0)

def draw_star_of_david(draw, cx, cy, size, color, alpha=180):
    """Draw Star of David at position"""
    import math
    points1 = []
    points2 = []
    for i in range(3):
        angle = math.radians(i * 120 - 90)
        points1.append((cx + size * math.cos(angle), cy + size * math.sin(angle)))
    for i in range(3):
        angle = math.radians(i * 120 + 90)
        points2.append((cx + size * math.cos(angle), cy + size * math.sin(angle)))
    draw.polygon(points1, fill=color + (alpha,), outline=color + (255,))
    draw.polygon(points2, fill=color + (alpha,), outline=color + (255,))

def israelify_image(img):
    """Apply Israelification effect to image"""
    img = img.convert('RGBA')
    w, h = img.size
    
    # Create overlay layers
    overlay = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # ── 1. Horizontal blue stripes (top & bottom, like Israel flag) ──
    stripe_h = max(int(h * 0.12), 20)
    # Top stripe
    stripe_top = Image.new('RGBA', (w, stripe_h), ISRAEL_BLUE + (180,))
    overlay.paste(stripe_top, (0, 0), stripe_top)
    # Bottom stripe
    stripe_bot = Image.new('RGBA', (w, stripe_h), ISRAEL_BLUE + (180,))
    overlay.paste(stripe_bot, (0, h - stripe_h), stripe_bot)

    # ── 2. Star of David in center ──
    star_layer = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    star_draw = ImageDraw.Draw(star_layer)
    
    cx, cy = w // 2, h // 2
    star_size = min(w, h) // 5
    
    import math
    # Triangle 1 (pointing up)
    pts1 = []
    for i in range(3):
        angle = math.radians(i * 120 - 90)
        pts1.append((cx + star_size * math.cos(angle), cy + star_size * math.sin(angle)))
    # Triangle 2 (pointing down)
    pts2 = []
    for i in range(3):
        angle = math.radians(i * 120 + 90)
        pts2.append((cx + star_size * math.cos(angle), cy + star_size * math.sin(angle)))
    
    star_draw.polygon(pts1, fill=ISRAEL_BLUE + (120,), outline=ISRAEL_BLUE + (220,))
    star_draw.polygon(pts2, fill=ISRAEL_BLUE + (120,), outline=ISRAEL_BLUE + (220,))

    # ── 3. Blue vignette edges ──
    vignette = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    vdraw = ImageDraw.Draw(vignette)
    steps = 30
    for i in range(steps):
        alpha = int((steps - i) / steps * 100)
        margin = i * 3
        vdraw.rectangle([margin, margin, w - margin, h - margin],
                        outline=ISRAEL_BLUE + (alpha,), width=3)

    # ── 4. White shimmer overlay (slight brightness boost) ──
    enhancer = ImageEnhance.Brightness(img)
    img = enhancer.enhance(1.05)
    
    # Subtle blue tint on the image
    tint = Image.new('RGBA', (w, h), (0, 56, 184, 30))
    img = Image.alpha_composite(img, tint)
    
    # Apply star and vignette
    img = Image.alpha_composite(img, star_layer)
    img = Image.alpha_composite(img, vignette)
    img = Image.alpha_composite(img, overlay)

    # ── 5. "ISRAELIFIED" watermark text ──
    txt_layer = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    tdraw = ImageDraw.Draw(txt_layer)
    
    font_size = max(int(w * 0.06), 18)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", font_size)
        small_font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", max(font_size // 2, 12))
    except:
        font = ImageFont.load_default()
        small_font = font

    text = "✡ ISRAELIFIED ✡"
    bbox = tdraw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    tx = (w - tw) // 2
    ty = h - stripe_h - font_size - 10

    # Shadow
    tdraw.text((tx + 2, ty + 2), text, font=font, fill=(0, 0, 0, 150))
    # White text
    tdraw.text((tx, ty), text, font=font, fill=(255, 255, 255, 240))

    # Small watermark bottom right
    wm = "israelify.fun"
    wm_bbox = tdraw.textbbox((0, 0), wm, font=small_font)
    tdraw.text((w - (wm_bbox[2]-wm_bbox[0]) - 8, h - (wm_bbox[3]-wm_bbox[1]) - 4),
               wm, font=small_font, fill=(255, 255, 255, 160))

    img = Image.alpha_composite(img, txt_layer)
    
    return img.convert('RGB')


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/transform', methods=['POST'])
def transform():
    if 'image' not in request.files:
        return jsonify({'error': 'No image uploaded'}), 400
    
    file = request.files['image']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    
    try:
        img = Image.open(file.stream)
        
        # Resize if too large
        max_dim = 1200
        if max(img.size) > max_dim:
            img.thumbnail((max_dim, max_dim), Image.LANCZOS)
        
        result = israelify_image(img)
        
        # Save output
        filename = f"israelified_{uuid.uuid4().hex[:8]}.png"
        out_path = os.path.join(OUTPUT_FOLDER, filename)
        result.save(out_path, 'PNG', quality=95)
        
        # Return base64 for preview
        buf = io.BytesIO()
        result.save(buf, format='PNG')
        buf.seek(0)
        b64 = base64.b64encode(buf.read()).decode()
        
        return jsonify({
            'success': True,
            'preview': f'data:image/png;base64,{b64}',
            'download_url': f'/download/{filename}'
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/download/<filename>')
def download(filename):
    path = os.path.join(OUTPUT_FOLDER, filename)
    return send_file(path, as_attachment=True, download_name=filename)


if __name__ == '__main__':
    app.run(debug=True, port=5000)
