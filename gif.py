#!/bin/python3
import sys
from PIL import Image, ImageSequence, ImageOps

if len(sys.argv) != 3:
    print("usage ./gif.py <gif-path> <output-file-name>")
    sys.exit()

gif_path = sys.argv[1]
code_file_name = sys.argv[2]

code_line_limit   = 1000
draw_buffer_limit = 256

instructions_per_sec = 480

pixel_size = 2
width  = 40
height = 40

def image_to_indices(img, color_palette):
    w, h = img.size
    indices = [0] * (w*h)
    pixels = img.load()

    for j in range(h):
        for i in range(w):
            cur_color = pixels[i, j]
            if not cur_color in color_palette:
                color_palette.append(cur_color)
            indices[i + (h-j-1)*w] = color_palette.index(cur_color)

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

def draw_rect(x, y, w, h): return f"draw rect {x*pixel_size} {y*pixel_size} {w*pixel_size} {h*pixel_size}"
def color(r, g, b):        return f"draw color {r} {g} {b} 255"
def drawflush():           return f"drawflush display1"

def drawing_code(rect_img, color_palette):
    code = []

    for color_index in rect_img:
        r, g, b = color_palette[color_index]
        code.append(color(r, g, b))
        for rect in rect_img[color_index]:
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

def frame_codes(rect_img, color_palette, instruction_limit):
    if not rect_img: return []
    div_rect_img = [{}]
    cur_div = 0

    rect_img_c = rect_img.copy()
    while True:
        biggest_color = 0
        instruction_count = 0
        for color_index in rect_img_c:
            cur_ins_count = len(rect_img_c[color_index])+1
            if cur_ins_count > instruction_count:
                biggest_color = color_index
                instruction_count = cur_ins_count

        if instruction_count <= instruction_limit:
            fit = False
            for cur_div in div_rect_img:
                if instruction_count + measure_line_count(cur_div) <= instruction_limit:
                    cur_div.update({biggest_color: rect_img_c[biggest_color][:instruction_count-1]})
                    fit = True
                    break

            if not fit:
                div_rect_img.append({})
                div_rect_img[-1].update({biggest_color: rect_img_c[biggest_color][:instruction_count-1]})

            rect_img_c.pop(biggest_color, None)
        else:
            print("[TODO] FIX THAT")
            sys.exit()
            pass # TODO
        
        if len(rect_img_c) == 0:
            break
    
    return div_rect_img



def animation_code(rect_imgs, color_palette, frame_duration):
    frame_count = len(rect_imgs)
    animation_duration = frame_duration*frame_count
    max_lines_per_frame = int(instructions_per_sec * frame_duration / 1000) - 2

    # measure the instructions count of the animation
    measured = 0
    for i in range(frame_count):
        measured += measure_line_count(rect_imgs[i]) + 3
    print("measured anim line count:", measured)

    min_processor_count = 1

    if measured > code_line_limit:
        div = 2
        while True:
            if measured/div < code_line_limit:
                min_processor_count = div
                break
            div += 1

    print("min processors needed:", min_processor_count)
    print("frame count:", frame_count)
    print("animation duration (ms):", animation_duration)
    print("frame duration (ms):", frame_duration)
    print("fps:", 1000/frame_duration)
    print("frame duration (instructions):", frame_duration * 480 / 1000)
    print("max instructions per frame:", max_lines_per_frame)

    final_frames = []

    for rect_img in rect_imgs:
        final_frames.append(frame_codes(rect_img, color_palette, max_lines_per_frame))

    processor_count = 1
    for frame in final_frames:
        count = len(frame)
        if count > processor_count:
            processor_count = count

    print("processors needed:", processor_count)

    codes = []
    for i in range(processor_count): codes.append([])
    for cur_frame in range(frame_count):
        for cur_processor in range(processor_count):
            if len(final_frames[cur_frame]) >= cur_processor+1:
                codes[cur_processor] += drawing_code(final_frames[cur_frame][cur_processor], color_palette)
            
            if cur_frame == frame_count-1:
                last_line = len(codes[cur_processor])
                codes[cur_processor].append(f"op mod cicle @time {animation_duration}")
                codes[cur_processor].append(f"jump {last_line} greaterThanEq cicle {(frame_count-1)*frame_duration}")
                codes[cur_processor].append(drawflush())
            else:
                last_line = len(codes[cur_processor])

                codes[cur_processor].append(f"op mod cicle @time {animation_duration}")
                codes[cur_processor].append(f"jump {last_line} lessThan cicle {(cur_frame+1)*frame_duration}")
                codes[cur_processor].append(drawflush())

    return codes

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

color_palette = []
idx_imgs = []
for gif_frame in ImageSequence.Iterator(gif):
    frame   = gif_frame.convert("RGB").resize((width, height))
    frame   = ImageOps.posterize(frame, 4)
    idx_img = image_to_indices(frame, color_palette)
    idx_imgs.append(idx_img)

remove_repeated_pixels(idx_imgs, width, height)

rect_imgs = []
for idx_img in idx_imgs:
    rect_img = optimize_grid(idx_img, width, height)
    rect_imgs.append(rect_img)

mlog_codes = animation_code(rect_imgs, color_palette, 175)
processor_count = len(mlog_codes)

for mlog_code in mlog_codes:
    print(len(mlog_code))


def spiral_around_rect(w: int, h: int, n: int, s: int) -> list[tuple[int, int]]:
    if n <= 0: return []

    # rectangle limits
    top = h
    bottom = -s
    right = w
    left = -s

    spiral = []

    while len(spiral) < n:
        # top (left -> right)
        for x in range(left+s, right+1, s):
            spiral.append((x, top))
            if len(spiral) == n: return spiral

        # right (top -> bottom)
        for y in range(top-s, bottom-1, -s):
            spiral.append((right, y))
            if len(spiral) == n: return spiral

        # bottom (right -> left)
        for x in range(right-s, left-1, -s):
            spiral.append((x, bottom))
            if len(spiral) == n: return spiral

        # left (bottom -> top)
        for y in range(bottom+s, top+1, s):
            spiral.append((left, y))
            if len(spiral) == n: return spiral

        # expand the limits, so the processors don't go on top of another
        top += s
        bottom -= s
        right += s
        left -= s

    return spiral

#TODO
display_cols = 3
display_rows = 3
schematic_name = code_file_name


processor_type = "micro"
processor_size = 2
if processor_size == 2: processor_type = "logic"
processors = []
processor_poss = spiral_around_rect(display_cols, display_rows, processor_count, processor_size)

for i in range(processor_count):
    x, y = processor_poss[i]
    #dx = min(max(x, 0), display_cols-1)
    #dy = min(max(y, 0), display_rows-1)

    processor = f"@{processor_type}-processor at ({x} , {y}) processor\n" + \
    f"links display1 as display1 end\n" + \
    f"mlog = \"\"\"\n{"\n".join(mlog_codes[i])}\n\"\"\"\nend\n"

    processors.append(processor)

tag = f"display1"
display_schemacode = f"{tag}: @logic-display at (0, 0)\n"

schemacode = f'schematic \nname = "{schematic_name}"\n'
for processor in processors:
    schemacode += processor
schemacode += display_schemacode
schemacode += "end\n"

print()


schematic_path = schematic_name + ".mnd"
try:
    with open(schematic_path, "w") as f:
        f.write(schemacode)
        from subprocess import run
        run(["java", "-jar", "mindcode.jar", "cs", schematic_path, "-c"], check=True)

        run(["rm", schematic_path])
        run(["rm", schematic_name+".log"])
except IOError as e:
    print(f"Couldn't write to file ({e})")

