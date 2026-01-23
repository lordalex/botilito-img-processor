from PIL import Image, ImageDraw, ImageFont
import random

def create_test_image(path="test_image.jpg", size=(800, 600)):
    """Creates a realistic test image with shapes, colors, and text."""
    img = Image.new('RGB', size, color='skyblue')
    draw = ImageDraw.Draw(img)

    # Draw background gradient effect
    for y in range(size[1]):
        color_val = int(135 + (y / size[1]) * 120)
        draw.line([(0, y), (size[0], y)], fill=(135, color_val, 235))

    # Draw a "ground"
    draw.rectangle([(0, size[1]//2), size], fill='lightgreen')

    # Draw some geometric shapes
    draw.ellipse([(50, 50), (200, 200)], fill='yellow', outline='orange', width=5)
    draw.rectangle([(250, 100), (450, 300)], fill='red', outline='darkred', width=5)
    draw.polygon([(550, 250), (650, 100), (750, 250)], fill='blue', outline='darkblue', width=5)

    # Add some random shapes for complexity
    for _ in range(10):
        x1, y1 = random.randint(0, size[0]-50), random.randint(0, size[1]-50)
        x2, y2 = x1 + random.randint(30, 80), y1 + random.randint(30, 80)
        color = (random.randint(100, 255), random.randint(100, 255), random.randint(100, 255))
        draw.ellipse([(x1, y1), (x2, y2)], fill=color, outline='black', width=2)

    # Add text
    try:
        draw.text((size[0]//2 - 100, size[1] - 100), "Test Image", fill='black')
    except:
        pass  # Font might not be available

    # Save with JPEG compression (realistic scenario)
    img.save(path, 'JPEG', quality=90)
    print(f"Created test image: {path} ({size[0]}x{size[1]})")

if __name__ == "__main__":
    create_test_image()
    create_test_image("test_image_small.jpg", (400, 300))
    create_test_image("test_image_large.jpg", (1920, 1080))
