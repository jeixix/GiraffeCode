from PIL import Image

def remove_background(img_path, out_path, tolerance=50):
    img = Image.open(img_path).convert("RGBA")
    data = img.getdata()

    new_data = []
    # AI generated images have a white-ish background. 
    # White is (255, 255, 255).
    # We will just do a simple threshold: if r,g,b are all > 255 - tolerance, make it transparent.
    for item in data:
        if item[0] > 255 - tolerance and item[1] > 255 - tolerance and item[2] > 255 - tolerance:
            new_data.append((255, 255, 255, 0)) # transparent
        else:
            new_data.append(item)

    img.putdata(new_data)
    img.save(out_path, "PNG")

remove_background("assets/giraffe.jpg", "assets/giraffe.png", 60)
remove_background("assets/rock.jpg", "assets/rock.png", 30)
remove_background("assets/tree.jpg", "assets/tree.png", 20)
print("Done!")
