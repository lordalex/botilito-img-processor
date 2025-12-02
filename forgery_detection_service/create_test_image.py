from PIL import Image, ImageDraw

def create_test_image(path="test_image.jpg"):
    """Creates a simple test image with a diagonal line."""
    img = Image.new('RGB', (100, 100), color = 'white')
    draw = ImageDraw.Draw(img)
    draw.line((0, 0, 100, 100), fill='black', width=5)
    draw.line((0, 100, 100, 0), fill='red', width=5)
    img.save(path, 'jpeg')

if __name__ == "__main__":
    create_test_image()
