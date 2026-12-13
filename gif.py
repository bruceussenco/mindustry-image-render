import sys
from PIL import Image, ImageSequence

if len(sys.argv) != 3:
    print("usage ./gif.py <gif-path> <output-file-name>")
    sys.exit()

gif_path = sys.argv[1]
code_file_name = sys.argv[2]

code_line_limit   = 1000
draw_buffer_limit = 256

instructions_per_sec = 480

def image_to_indices(img, color_pallet, backgrond_color):
    w, h = img.size
    indices = [0] * (w*h)
    pixels = img.load()

    for j in range(h):
        for i in range(w):
            cur_color = pixels[i, j]
            if cur_color[3] == 0: cur_color = background_color
            if not cur_color in color_pallet:
                color_pallet.append(cur_color)
            indices[i + (h-j-1)*w] = color_pallet.index(cur_color)

    return indices

# optimize the grid of color indices grouping colors in rectangles
def optimize_grid(grid, grid_w, grid_h):
    rects = {}

    for j in range(grid_h):
        for i in range(grid_w):
            index = i + j * grid_w
            value = grid[index]
            if value < 0: continue
            rect_w = 1
            rect_h = 1
            
            while True:
                if i + rect_w == grid_w: break
                if grid[index + rect_w] != value: break
                rect_w += 1

            while True:
                if j + rect_h == grid_h: break
                can_expand = True
                for ei in range(i, i+rect_w):
                    if grid[ei + (j+rect_h)*grid_w] != value:
                        can_expand = False
                        break
                if can_expand:
                    rect_h += 1
                else:
                    break

            # mark pixels as already taken by a rect
            for dj in range(j, j+rect_h):
                for di in range(i, i+rect_w):
                    grid[di + dj*grid_w] = -1

            cur_rect = (i, j, rect_w, rect_h)
            if value in rects:
                rects[value].append(cur_rect)
            else:
                rects[value] = [cur_rect]

    return rects

pixel_size = 5
def draw_rect(x, y, w, h): return f"draw rect {x*pixel_size} {y*pixel_size} {w*pixel_size} {h*pixel_size}"
def color(r, g, b):        return f"draw color {r} {g} {b} 255"
def drawflush():           return f"drawflush display1"

def drawing_code(rects, color_pallet):
    code = []

    for color_index in rects:
        r, g, b, a = color_pallet[color_index]
        code.append(color(r, g, b))
        for rect in rects[color_index]:
            x, y, w, h = rect
            code.append(draw_rect(x, y, w, h))

    if len(code) > draw_buffer_limit:
        print(f"[ERROR] a single frame has {len(code)} intructions, limit is", draw_buffer_limit)

    return code

def measure_line_count(rect_img):
    count = 0
    for col_i in rect_img:
        count += len(rect_img[col_i]) + 1
    return count

def animation_code(rect_imgs, color_pallet, frame_duration):
    frame_count = len(rect_imgs)
    animation_duration = frame_duration*frame_count
    max_lines_per_frame = int(instructions_per_sec * frame_duration / 1000) - 2

    # measure the instructions count of the animation
    measured = 0
    for i in range(frame_count):
        measured += measure_line_count(rect_imgs[i]) + 3
    print("measured anim line count:", measured)

    if measured > code_line_limit:
        print("[ERROR] code line limit:", code_line_limit)
        print("TODO fix")#TODO
        sys.exit()

    drawing_codes = []

    for rect_img in rect_imgs:
        drawing_codes.append(drawing_code(rect_img, color_pallet))

    print("frame count:", frame_count)
    print("animation duration (ms):", animation_duration)
    print("frame duration (ms):", frame_duration)
    print("fps:", 1000/frame_duration)
    print("frame duration (instructions):", frame_duration * 480 / 1000)
    print("max instructions per frame:", max_lines_per_frame)

    max_line_count = 0
    line_count_per_frame = []
    for i in range(frame_count):
        cur_line_count = len(drawing_codes[i])
        line_count_per_frame.append(cur_line_count)
        max_line_count = max(cur_line_count, max_line_count)
        if cur_line_count > max_lines_per_frame:
            print("[ERROR] frame with", cur_line_count, "instructions, max:", max_lines_per_frame)
            sys.exit()
    print("instructions count for each frame:", line_count_per_frame)
    print("longest frame:", max_line_count, "instructions")

    code = []
    for i in range(frame_count-1):
        code += drawing_codes[i]

        last_line = len(code)

        code.append(f"op mod cicle @time {animation_duration}")
        code.append(f"jump {last_line} lessThan cicle {(i+1)*frame_duration}")
        code.append(drawflush())

    code += drawing_codes[-1]
    last_line = len(code)
    code.append(f"op mod cicle @time {animation_duration}")
    code.append(f"jump {last_line} greaterThanEq cicle {(frame_count-1)*frame_duration}")
    code.append(drawflush())

    return code

def gif_pixel_count(idx_imgs):
    pixel_count = 0
    for idx_img in idx_imgs:
        pixel_count += width*height - idx_img.count(-1)
    return pixel_count

def merge_gif_frames(idx_imgs, width, height):
    merge = idx_imgs[0].copy()

    for img_i in range(1, len(idx_imgs)):
        for j in range(height):
            for i in range(width):
                px_i = i + j * width
                pixel = idx_imgs[img_i][px_i]
                if pixel != -1:
                    merge[px_i] = pixel

    return merge

def remove_repeated_pixels(idx_imgs, width, height):
    print("--- removing repeated pixels ---")
    print("before:", gif_pixel_count(idx_imgs))
    frame_count = len(idx_imgs)

    for img_i in range(frame_count-2, -1, -1):
        for j in range(height):
            for i in range(width):
                px_i = i + j * width
                if idx_imgs[img_i][px_i] == idx_imgs[img_i+1][px_i]:
                    idx_imgs[img_i+1][px_i] = -1

    print("after:", gif_pixel_count(idx_imgs))

    merge = merge_gif_frames(idx_imgs[1:], width, height)
    for j in range(height):
        for i in range(width):
            px_i = i + j * width
            if idx_imgs[0][px_i] == merge[px_i]:
                idx_imgs[0][px_i] = -1

    print("after:", gif_pixel_count(idx_imgs))
    print("--------------------------------")

gif = Image.open(gif_path)
width, height = gif.size

background_color = (255, 255, 255, 255)

color_pallet = []
idx_imgs = []
for gif_frame in ImageSequence.Iterator(gif):
    frame   = gif_frame.convert("RGBA")
    idx_img = image_to_indices(frame, color_pallet, background_color)
    idx_imgs.append(idx_img)

remove_repeated_pixels(idx_imgs, width, height)

rect_imgs = []
for idx_img in idx_imgs:
    rect_img = optimize_grid(idx_img, width, height)
    rect_imgs.append(rect_img)

anim_code = animation_code(rect_imgs, color_pallet, 175)
final_code = "\n".join(anim_code)

code_file_path = code_file_name + ".mlog"
try:
    with open(code_file_path, "w") as f:
        f.write(final_code)
        print("\ncode saved as:", code_file_path)
except IOError as e:
    print(f"Couldn't write to file ({e})")

