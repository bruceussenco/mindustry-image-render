#!/bin/python3

import sys
from PIL import Image, ImageOps

def usage():
    print("usage: ./compile.sh <image_path> <display_cols> <display_rows> <scrematic_name> <processor_size=2>")

argc = len(sys.argv)

processor_size = 2
if argc == 6:
    processor_size = int(sys.argv[5])
    if processor_size != 1 and processor_size != 2:
        print("[ERROR] processor size can only be 1 or 2")
        sys.exit(1)
elif argc != 5:
    print("[ERROR] you need to provide 4 or 5 args")
    usage()
    sys.exit(1)

image_path = sys.argv[1]
schematic_name = sys.argv[4]

display_cols = int(sys.argv[2])
display_rows = int(sys.argv[3])

    
display_size = 32
display_border = 6

pixel_size = 1
width  = display_cols*display_size - display_border*2
height = display_rows*display_size - display_border*2

width  = width //pixel_size
height = height//pixel_size

code_line_limit = 999
draw_buffer_limit = 256

# ========== mlog functions ========== #
def draw_rect(x, y, w, h):
    return f"draw rect {x*pixel_size} {y*pixel_size} {w*pixel_size} {h*pixel_size}\n"
def color(r, g, b):   return f"draw color {r} {g} {b} 255\n"
def clear(r, g, b):   return f"draw clear {r} {g} {b} 255\n"
def drawflush(d):     return f"drawflush display{d}\n"

# ========== render image ========== #
# load image, resize and posterize
img = Image.open(image_path)
img2 = img.resize((width, height))
img3 = ImageOps.posterize(img2, 4)
pixels = img3.load()

all_colors = []
for j in range(height):
    for i in range(width):
        cur_color = pixels[i, j]
        if not cur_color in all_colors: all_colors.append(cur_color)

color_indices = [0] * (width * height)
for j in range(height):
    for i in range(width):
        index = i + j * width
        cur_color = pixels[i, j]
        color_indices[index] = all_colors.index(cur_color)

# optimize the grid of color indices, grouping colors in rectangles, to draw all at once
def optimize_grid(grid, grid_w, grid_h):
    #grid = grid0.copy()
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

rects = optimize_grid(color_indices, width, height)

codes = [""]
cur_code = 0
code_line_count = 2


for cur_color_index, cur_rects in rects.items():
    draw_buffer_count = 0
    if code_line_count + 1 >= code_line_limit:
        codes.append("")
        cur_code += 1
        code_line_count = 2

    cur_color = all_colors[cur_color_index]
    r, g, b = cur_color
    codes[cur_code] += color(r, g, b)
    draw_buffer_count += 1
    code_line_count += 1

    for rect in cur_rects:
        if draw_buffer_count >= draw_buffer_limit:
            code_line_count += 3
        else:
            code_line_count += 1

        if code_line_count + 2 >= code_line_limit:
            codes[cur_code] += drawflush(1)
            codes.append("")
            cur_code += 1
            code_line_count = 3
            codes[cur_code] += color(r, g, b)
            draw_buffer_count = 1

        if draw_buffer_count >= draw_buffer_limit:
            codes[cur_code] += drawflush(1)
            codes[cur_code] += color(r, g, b)
            draw_buffer_count += 1

        codes[cur_code] += draw_rect(rect[0], height-rect[1]-rect[3], rect[2], rect[3])
        draw_buffer_count += 1

    codes[cur_code] += drawflush(1)
    code_line_count += 1

# ==================== #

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

# ==================== #

processor_type = "micro"
if processor_size == 2: processor_type = "logic"
processors = []
processor_poss = spiral_around_rect(display_cols, display_rows, len(codes), processor_size)

for i in range(len(codes)):
    x, y = processor_poss[i]

    dx = min(max(x, 0), display_cols-1)
    dy = min(max(y, 0), display_rows-1)

    processor = f"@{processor_type}-processor at ({x} , {y}) processor\n" + \
    f"links display{dx}_{dy} as display1 end\n" + \
    f"mlog = \"\"\"\n{codes[i]}\n\"\"\"\nend\n"

    processors.append(processor)

display_schemacode = ""
for j in range(display_rows):
    for i in range(display_cols):
        tag = f"display{i}_{j}: "
        display_schemacode += f"{tag}@tile-logic-display at ({i}, {j})\n"

schemacode = f'schematic \nname = "{schematic_name}"\n'
for processor in processors:
    schemacode += processor
schemacode += display_schemacode
schemacode += "end\n"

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

