"""Deliberately opened controls, confined to Extras menus and native pause.

Compact rectangle plans use no textures, native text objects or VRAM. Closed
help never filters game input. Menu publication is tied to real helper calls;
old overlay bytes alone cannot advertise or open the guide.
"""
from __future__ import annotations

import struct


FONT = dict(zip(
    'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789:+/-<>. ',
    (
        '01110/10001/10001/11111/10001/10001/10001',
        '11110/10001/10001/11110/10001/10001/11110',
        '01111/10000/10000/10000/10000/10000/01111',
        '11110/10001/10001/10001/10001/10001/11110',
        '11111/10000/10000/11110/10000/10000/11111',
        '11111/10000/10000/11110/10000/10000/10000',
        '01111/10000/10000/10111/10001/10001/01111',
        '10001/10001/10001/11111/10001/10001/10001',
        '11111/00100/00100/00100/00100/00100/11111',
        '00111/00010/00010/00010/10010/10010/01100',
        '10001/10010/10100/11000/10100/10010/10001',
        '10000/10000/10000/10000/10000/10000/11111',
        '10001/11011/10101/10101/10001/10001/10001',
        '10001/11001/10101/10011/10001/10001/10001',
        '01110/10001/10001/10001/10001/10001/01110',
        '11110/10001/10001/11110/10000/10000/10000',
        '01110/10001/10001/10001/10101/10010/01101',
        '11110/10001/10001/11110/10100/10010/10001',
        '01111/10000/10000/01110/00001/00001/11110',
        '11111/00100/00100/00100/00100/00100/00100',
        '10001/10001/10001/10001/10001/10001/01110',
        '10001/10001/10001/10001/10001/01010/00100',
        '10001/10001/10001/10101/10101/11011/10001',
        '10001/10001/01010/00100/01010/10001/10001',
        '10001/10001/01010/00100/00100/00100/00100',
        '11111/00001/00010/00100/01000/10000/11111',
        '01110/10001/10011/10101/11001/10001/01110',
        '00100/01100/00100/00100/00100/00100/01110',
        '01110/10001/00001/00010/00100/01000/11111',
        '11110/00001/00001/01110/00001/00001/11110',
        '00010/00110/01010/10010/11111/00010/00010',
        '11111/10000/10000/11110/00001/00001/11110',
        '01110/10000/10000/11110/10001/10001/01110',
        '11111/00001/00010/00100/01000/01000/01000',
        '01110/10001/10001/01110/10001/10001/01110',
        '01110/10001/10001/01111/00001/00001/01110',
        '00000/00100/00100/00000/00100/00100/00000',
        '00000/00100/00100/11111/00100/00100/00000',
        '00001/00010/00010/00100/01000/01000/10000',
        '00000/00000/00000/11111/00000/00000/00000',
        '00010/00100/01000/10000/01000/00100/00010',
        '01000/00100/00010/00001/00010/00100/01000',
        '00000/00000/00000/00000/00000/00100/00100',
        '00000/00000/00000/00000/00000/00000/00000',
    ), strict=True,
))

# Each guide is deliberately opened, rather than an unsolicited timed hint.
# Pages retain touch alternatives. The native game itself still owns all gates.
GUIDES = (
    (('EXTRAS MENUS', 'D-PAD: MOVE', 'A: CONFIRM', 'B: BACK', 'TOUCH ALSO OK'),),
    (('TOUCHLESS', 'TAP/HOLD: A/Y', 'OR UP/DOWN', 'FLICK: B/LEFT', 'TOUCH ALSO OK'),
     ('SLIDE OR SHAKE', 'HOLD A/Y OR', 'UP/DOWN. REPEAT', 'X TO MOVE.', 'OR SLIDE TOUCH.'),
     ('OTHER CONTROLS', 'START: PAUSE', 'SELECT: SKIP', 'WHEN SHOWN', 'L+R: LOCK TOUCH', 'REPEAT: UNLOCK')),
    (('BUSINESS CARD', 'HOLD A + D-PAD', 'MOVE IN CIRCLES', 'RELEASE A: LIFT', 'OR DRAG CARD', 'START: PAUSE'),),
    (('PHONE', 'D-PAD: SELECT', 'HOLD A: PRESS', 'LET GO: RELEASE', 'OR USE TOUCH', 'START: PAUSE'),),
    (('SLOT MONSTER', 'A: PULL LEVER', 'LEFT: REELS', 'UP/DOWN: REEL', 'A: STOP REEL', 'RIGHT: LEVER'),
     ('SLOT MONSTER', 'HOLDING A DOES', 'NOT PULL AGAIN.', 'OR USE TOUCH', 'START: PAUSE')),
    (('GUITAR', 'TAP/A: MUTE', 'FLICK/B: STRUM', 'TOUCH ALSO OK', 'START: PAUSE'),
     ('GUITAR BEND', 'WHEN ENABLED:', 'NATIVE L OR R', 'RELEASE: NORMAL', 'L+R TOGETHER:', 'TOUCH LOCK')),
    (('COIN TOSS', 'FLICK/B: TOSS', 'TAP/A: CATCH', 'OR USE TOUCH', 'START: PAUSE'),),
    (('BEAT MACHINE', 'BRIEF TAP/A', 'HOLD A: HOLD', 'FLICK/B', 'OR USE TOUCH', 'START: PAUSE'),),
    (('CHOPSTICK MATCH', 'TAP/A', 'RELEASE A: LIFT', 'FLICK/B', 'COPY THE OTHERS', 'OR USE TOUCH'),),
    (('BEAT BAG', 'TAP/A OR B: HIT', 'X: DEMO/PLAY', 'DEMO PLAYS AUTO', 'TOUCH ALSO OK', 'START: PAUSE'),),
    (('KAPPA DJ', 'D-PAD: SELECT', 'A: HOLD/RELEASE', 'PAD OR RECORD', 'TOUCH ALSO OK', 'START: PAUSE'),
     ('KAPPA RECORD', 'SELECT RECORD.', 'HOLD A: CONTACT', 'REPEAT X: SCRUB', 'B: FLICK RECORD', 'L+R: LOCK TOUCH')),
    (('ENDLESS GAMES', 'TAP: A/Y OR', 'UP/DOWN', 'FLICK: B/LEFT', 'TOUCH ALSO OK', 'START: PAUSE'),),
    (('AIRBOARDER', 'TAP/A: CROUCH', 'FLICK/B: JUMP', 'OR USE TOUCH', 'START: PAUSE'),),
    (('GLASS TAPPERS', 'BRIEF TAP/A', 'FLICK: B/LEFT', 'OR USE TOUCH', 'START: PAUSE'),),
    (('TUNNEL', 'TAP/A IN TIME', 'OR USE TOUCH', 'START: PAUSE'),),
    (('SAMURAI SLICE', 'FLICK/B: CUT', 'OR USE TOUCH', 'START: PAUSE'),),
    (('RHYTHMOVE', 'TAP/A ON BEAT', 'OR USE TOUCH', 'START: PAUSE'),),
)
ITEM_GUIDES = {9: 6, 5: 11, 7: 14, 8: 15, 6: 13, 11: 16,
               12: 2, 13: 3, 17: 4, 15: 8, 14: 7, 18: 9, 16: 10,
               **dict.fromkeys(range(19, 27), 5)}
ENGINE_GUIDES = {9: 2, 30: 3, 52: 4, 33: 5, 10: 6, 7: 7,
                 56: 9, 53: 10, 23: 11, 60: 12, 19: 13, 37: 14,
                 34: 15, 55: 16, 129: 8}
STATE_SIZE = 36  # last seen, frame, context guide, active, closing, page, guide, held, drawn
SIGNATURE_SIZE = 48


def glyph_rectangles(character):
    result = []
    previous = {}
    for y, row in enumerate(FONT[character].split('/')):
        current = {}
        x = 0
        while x < 5:
            if row[x] == '0':
                x += 1
                continue
            end = x + 1
            while end < 5 and row[end] == '1':
                end += 1
            if (x, end) in previous:
                rect = previous[x, end]
                rect[3] = y + 1
            else:
                rect = [x, y, end, y + 1]
                result.append(rect)
            current[x, end] = rect
            x = end
        previous = current
    return result


def page_rectangles(lines, footer=False, index=0, total=1):
    result = [(3, 232, 189, 252)] if footer else [(14, 24, 189, 252)]
    text = [(234, 'X: CONTROLS')] if footer else [
        (28 + row * 20, line) for row, line in enumerate((lines[0], '', *lines[1:]))
    ] + [(208, f'{index+1}/{total} LEFT/RIGHT'), (230, 'A/B/TAP: CLOSE')]
    for y, line in text:
        if len(line) > 15 or y + 14 > 252:
            raise ValueError(f'Controls page does not fit: {line!r}')
        for column, char in enumerate(line):
            left, advance = (6, 12) if footer else (18, 11)
            result.extend((left + column * advance + x1 * 2, y + y1 * 2,
                           left + column * advance + x2 * 2, y + y2 * 2)
                          for x1, y1, x2, y2 in glyph_rectangles(char))
    if len(result) * 4 > 6144 or len(result) > 2048:
        raise ValueError('Controls page exceeds hardware geometry capacity')
    return result


def _packed(commands):
    words = []
    for offset in range(0, len(commands), 4):
        group = commands[offset:offset + 4]
        words.append(sum(op << (8 * index) for index, (op, _) in enumerate(group)))
        words.extend(value for _, args in group for value in args)
    return struct.pack(f'<{len(words)}I', *words)


PREFIX = _packed([(0x10, (0,)), (0x15, ()), (0x10, (2,)), (0x15, ()),
                  (0x60, (0xBFFF0000,)), (0x2A, (0,)), (0x10, (0,)),
                  (0x16, (8192, 0, 0, 0, 0, 8192, 0, 0,
                          0, 0, 8192, 0, 0, 0, 128, 8192)),
                  (0x29, (0x3F1F00C0,)), (0x20, (0,)), (0x40, (1,))])


def assemble_help(address, assemble, repeat, sound, contexts, signatures):
    """Emit independent input/publication/render hooks and compact page plans.

    contexts: (menu-repeat caller return address, kind), kind1 menu,2 Medal list,
    3 native pause. signatures: (RAM base, first48 bytes, guide) for paused scenes.
    """
    code = assemble(address, f'''
        b input
        b publish
        b render
        b display
    input:
        push {{r4, lr}}
        bl 0x02015ee8
        pop {{r4, lr}}
        push {{r0-r12, lr}}
        mrs r12, cpsr
        push {{r11, r12}}
        ldr r4, state_address
        ldr r0, [r4, #4]
        ldr r1, [r4]
        cmp r0, r1
        movne r1, #0
        moveq r1, r0
        add r0, r0, #1
        str r0, [r4, #4]
        ldr r7, keys_address
        ldrh r5, [r7]
        ldr r6, [r4, #28]
        bic r6, r5, r6
        str r5, [r4, #28]
        ldr r8, touch_address
        ldr r0, [r4, #12]
        cmp r1, #0
        bne context_ready
        cmp r0, #0
        movne r0, #0
        strne r0, [r4, #12]
        movne r0, #1
        strne r0, [r4, #16]
        b check_closing
    context_ready:
        cmp r0, #0
        bne active
        ldr r0, [r4, #16]
        cmp r0, #0
        bne check_closing
        cmp r5, #0x400
        bne input_done
        tst r6, #0x400
        beq input_done
        ldr r0, [r4, #8]
        str r0, [r4, #24]
        mov r0, #1
        str r0, [r4, #12]
        mov r0, #0
        str r0, [r4, #20]
        mov r1, #0x29
        bl cue
        b suppress
    active:
        and r0, r6, #3
        cmp r0, #3
        beq suppress
        cmp r0, #0
        bne close
        tst r6, #0x400
        bne close
        ldr r0, mode_address
        ldr r0, [r0]
        tst r0, #0x8000
        movne r0, #0
        ldrheq r0, [r8, #4]
        cmp r0, #0
        bne close
        ldr r0, [r4, #24]
        ldr r1, guides_address
        add r1, r1, r0, lsl #3
        ldr r1, [r1, #4]
        ldr r2, [r4, #20]
        and r0, r6, #0x30
        cmp r0, #0x20
        bne next_page
        cmp r2, #0
        beq suppress
        sub r2, r2, #1
        b change_page
    next_page:
        cmp r0, #0x10
        bne suppress
        add r2, r2, #1
        cmp r2, r1
        bhs suppress
    change_page:
        str r2, [r4, #20]
        mov r1, #0x29
        bl cue
        b suppress
    close:
        mov r0, #0
        str r0, [r4, #12]
        mov r0, #1
        str r0, [r4, #16]
        mov r1, #0x23
        bl cue
        b suppress
    check_closing:
        ldr r0, [r4, #16]
        cmp r0, #0
        beq input_done
        ldr r0, mode_address
        ldr r0, [r0]
        tst r0, #0x8000
        movne r0, #0
        ldrheq r0, [r8, #4]
        orrs r0, r0, r5
        moveq r0, #0
        streq r0, [r4, #16]
    suppress:
        @ Keep the global lock chord available while capturing modal commands.
        and r0, r5, #0x300
        cmp r0, #0x300
        movne r0, #0
        orr r0, r0, r0, lsl #16
        str r0, [r7]
        mov r0, #0
        str r0, [r7, #4]
        str r0, [r8, #4]
        ldr r1, touch_history
        str r0, [r1, #0x10]
        str r0, [r1, #0x18]
        str r0, [r1, #0x20]
        ldr r1, mode_address
        ldr r0, [r1]
        orr r0, r0, #0x6000
        str r0, [r1]
    input_done:
        pop {{r11, r12}}
        msr cpsr_f, r12
        pop {{r0-r12, pc}}
    cue:
        mov r0, #0
        b 0x{sound:08x}

    publish:
        push {{r0-r12, lr}}
        mrs r12, cpsr
        push {{r11, r12}}
        mov r7, r0
        ldr r4, state_address
        ldr r5, contexts_address
    find_context:
        ldmia r5!, {{r0, r1}}
        cmp r0, #0
        beq publish_done
        cmp r0, lr
        bne find_context
        cmp r1, #3
        beq pause_context
        mov r6, #0
        cmp r1, #2
        bne publish_ready
        ldr r0, [r7, #0xbe0]
        cmp r0, #0
        bne publish_done
        ldr r0, [r7, #0xbdc]
        cmp r0, #0
        beq publish_done
        ldr r0, [r7, #0xbb4]
        cmp r0, #0
        beq publish_done
        ldr r1, [r7, #0xd2c]
        ldr r2, [r0]
        cmp r1, r2
        bhs publish_ready
        ldr r0, [r0, #4]
        add r1, r1, r1, lsl #1
        add r0, r0, r1, lsl #3
        ldr r0, [r0, #12]
        cmp r0, #26
        bhi publish_ready
        ldr r1, items_address
        ldr r6, [r1, r0, lsl #2]
        b publish_ready
    pause_context:
        mov r6, #1
        ldr r5, signatures_address
    find_engine:
        ldr r0, [r5]
        cmp r0, #0
        beq publish_ready
        add r1, r5, #4
        mov r2, #{SIGNATURE_SIZE//4}
    compare_signature:
        ldr r3, [r0], #4
        ldr r8, [r1], #4
        cmp r3, r8
        bne next_engine
        subs r2, r2, #1
        bne compare_signature
        ldr r6, [r5, #{SIGNATURE_SIZE+4}]
        b publish_ready
    next_engine:
        add r5, r5, #{SIGNATURE_SIZE+8}
        b find_engine
    publish_ready:
        ldr r0, [r4, #4]
        str r0, [r4]
        str r6, [r4, #8]
    publish_done:
        pop {{r11, r12}}
        msr cpsr_f, r12
        pop {{r0-r12, lr}}
        b 0x{repeat:08x}

    render:
        push {{r0-r12, lr}}
        mrs r12, cpsr
        push {{r11, r12}}
        ldr r4, state_address
        mov r0, #0
        str r0, [r4, #32]
        ldr r0, [r4, #12]
        cmp r0, #0
        beq footer
        ldr r0, [r4, #24]
        ldr r1, guides_address
        ldr r0, [r1, r0, lsl #3]
        ldr r1, [r4, #20]
        add r0, r0, r1
        b select_page
    footer:
        ldr r0, [r4]
        ldr r1, [r4, #4]
        cmp r0, #0
        beq render_done
        cmp r0, r1
        bne render_done
        ldr r0, footer_index
    select_page:
        ldr r1, pages_address
        ldr r4, [r1, r0, lsl #2]
        ldr r7, [r4], #4
        ldr r0, dispcnt
        ldr r0, [r0]
        tst r0, #0x80
        bne render_done
        tst r0, #8
        beq render_done
        tst r0, #0x100
        beq render_done
        ldr r0, power
        ldrh r0, [r0]
        and r0, r0, #0xc
        cmp r0, #0xc
        bne render_done
        ldr r8, gxstat
        mov r1, #0x10000
    wait_geometry:
        ldr r0, [r8]
        tst r0, #0x08000000
        beq geometry_ready
        subs r1, r1, #1
        bne wait_geometry
        b render_done
    geometry_ready:
        ldr r0, counts
        ldr r0, [r0]
        mov r1, r0, lsr #16
        add r1, r1, r7, lsl #2
        cmp r1, #6144
        bhi render_done
        mov r0, r0, lsl #16
        mov r0, r0, lsr #16
        add r0, r0, r7
        cmp r0, #2048
        bhi render_done
        ldr r9, fifo
        ldr r5, prefix_address
        mov r6, #{len(PREFIX)//4}
    prefix_loop:
        ldr r0, [r5], #4
        bl send
        subs r6, r6, #1
        bne prefix_loop
        ldr r10, y_coordinates
        mov r11, #0
    rectangle_loop:
        ldrb r0, [r4], #1
        ldrb r1, [r4], #1
        ldrb r2, [r4], #1
        ldrb r3, [r4], #1
        add r12, r10, r0, lsl #1
        ldrh r0, [r12]
        add r12, r10, r2, lsl #1
        ldrh r2, [r12]
        rsb r1, r1, #127
        mov r1, r1, lsl #5
        mov r1, r1, lsl #16
        mov r1, r1, lsr #16
        rsb r3, r3, #127
        mov r3, r3, lsl #5
        mov r3, r3, lsl #16
        mov r3, r3, lsr #16
        orr r5, r3, r2, lsl #16
        orr r6, r3, r0, lsl #16
        orr r3, r1, r2, lsl #16
        orr r2, r1, r0, lsl #16
        ldr r0, vertex_command
        bl send
        mov r0, r2
        bl send
        ldr r0, depth
        bl send
        mov r0, r3
        bl send
        mov r0, r5
        bl send
        mov r0, r6
        bl send
        cmp r11, #0
        bne white_ready
        mov r0, #0x15
        bl send
        mov r0, #0x20
        bl send
        ldr r0, white
        bl send
        mov r11, #1
    white_ready:
        subs r7, r7, #1
        bne rectangle_loop
        bl 0x020186a0
        ldr r0, state_address
        ldr r1, [r0, #12]
        cmp r1, #0
        movne r1, #1
        strne r1, [r0, #32]
    render_done:
        pop {{r11, r12}}
        msr cpsr_f, r12
        pop {{r0-r12, lr}}
        ldr r0, [r8]
        bx lr
    display:
        @ The native VBlank plane commit is before scanout. A mid-frame write
        @ leaves earlier sprite scanlines over the guide in slower game scenes.
        push {{r0, r1, r12, lr}}
        mrs r0, cpsr
        ldr r1, state_address
        ldr r12, [r1, #12]
        cmp r12, #0
        ldrne r12, [r1, #32]
        cmpne r12, #0
        ldr r12, [sp, #8]
        bicne r12, r12, #0x1000
        msr cpsr_f, r0
        str r12, [r3]
        pop {{r0, r1, r12, pc}}
    send:
        ldr r12, [r8]
        tst r12, #0x01000000
        bne send
        str r0, [r9]
        bx lr
    state_address: .word 0x03fac001
    contexts_address: .word 0x03fac002
    signatures_address: .word 0x03fac003
    guides_address: .word 0x03fac004
    pages_address: .word 0x03fac005
    items_address: .word 0x03fac006
    prefix_address: .word 0x03fac007
    y_coordinates: .word 0x03fac008
    footer_index: .word {sum(map(len, GUIDES))}
    keys_address: .word 0x02053610
    touch_address: .word 0x0205358c
    touch_history: .word 0x022703a4
    mode_address: .word 0x0203812c
    dispcnt: .word 0x04000000
    power: .word 0x04000304
    gxstat: .word 0x04000600
    counts: .word 0x04000604
    fifo: .word 0x04000400
    vertex_command: .word 0x25252523
    depth: .word 0x0000f001
    white: .word 0x00007fff
    ''')
    data = bytearray()
    locations = {}

    def append(name, value):
        locations[name] = address + len(code) + len(data)
        data.extend(value)
        data.extend(bytes(-len(data) % 4))

    append('state', bytes(STATE_SIZE))
    append('contexts', b''.join(struct.pack('<II', *row) for row in contexts) + bytes(8))
    if any(len(signature) != SIGNATURE_SIZE for _, signature, _ in signatures):
        raise ValueError('Controls engine signature has the wrong length')
    if len({(base, signature) for base, signature, _ in signatures}) != len(signatures):
        raise ValueError('Controls engine signatures collide')
    append('signatures', b''.join(struct.pack('<I', base) + signature + struct.pack('<I', guide)
                                 for base, signature, guide in signatures) + bytes(SIGNATURE_SIZE+8))
    guides, pages = [], []
    for group in GUIDES:
        guides.append((len(pages), len(group)))
        pages.extend(page_rectangles(page, index=i, total=len(group)) for i, page in enumerate(group))
    pages.append(page_rectangles((), footer=True))
    append('guides', b''.join(struct.pack('<II', *row) for row in guides))
    append('items', struct.pack('<27I', *(ITEM_GUIDES.get(i, 1) for i in range(27))))
    append('prefix', PREFIX)
    append('y', struct.pack('<193H', *(round(4096 - value*128/3) & 0xFFFF for value in range(193))))
    page_data_start = address + len(code) + len(data) + len(pages)*4
    page_offsets, plans = [], bytearray()
    for rectangles in pages:
        page_offsets.append(page_data_start + len(plans))
        plans.extend(struct.pack('<I', len(rectangles)))
        plans.extend(bytes(coordinate for rectangle in rectangles for coordinate in rectangle))
    append('pages', struct.pack(f'<{len(pages)}I', *page_offsets) + plans)
    for index, name in enumerate(('state', 'contexts', 'signatures', 'guides', 'pages', 'items', 'prefix', 'y'), 1):
        old = struct.pack('<I', 0x03FAC000 + index)
        if code.count(old) != 1:
            raise ValueError(f'Controls helper pointer is not unique: {name}')
        code = code.replace(old, struct.pack('<I', locations[name]))
    return code + data, {'input': address, 'publish': address + 4, 'render': address + 8, 'display': address + 12,
                         **locations, 'size': len(code) + len(data),
                         'page_polygons': [len(page) for page in pages]}


def apply_help(rom, address, assemble, repeat, sound, callers):
    from build_touchless_buttons import arm9_offset, overlay_info, write_arm9
    contexts = []
    for call, kind in callers:
        # Callers live in the not-yet-installed shared extension, patched by main.
        contexts.append((call + 4, kind))
    signatures = []
    for number, guide in ENGINE_GUIDES.items():
        _, base, _, _, start, _ = overlay_info(rom, number)
        signatures.append((base, bytes(rom[start:start+SIGNATURE_SIZE]), guide))
    code, metadata = assemble_help(address, assemble, repeat, sound, contexts, signatures)
    for site, old, target in ((0x02000F18, 'bl 0x02015ee8', metadata['input']),
                              (0x02000F30, 'ldr r0, [r8]', metadata['render']),
                              (0x020060B8, 'str r12, [r3]', metadata['display'])):
        offset = arm9_offset(site)
        if bytes(rom[offset:offset+4]) != assemble(site, old):
            raise ValueError('Unexpected native controls-guide hook')
        write_arm9(rom, site, assemble(site, f'bl 0x{target:08x}'))
    return code, metadata


def branch_target(site, instruction):
    if instruction >> 24 not in (0xEA, 0xEB):
        raise ValueError('Expected an unconditional ARM branch')
    displacement = instruction & 0xFFFFFF
    if displacement & 0x800000:
        displacement -= 0x1000000
    return site + 8 + displacement*4


def help_info(rom):
    """Read and exactly reassemble the owned helper, not a loose marker match."""
    from build_touchless_buttons import arm9_offset, assemble, overlay_info
    from disasm_nds import added_arm9_autoload
    entry = branch_target(0x02000F18, struct.unpack_from('<I', rom, arm9_offset(0x02000F18))[0])
    if entry == 0x02015EE8:
        return None
    base, extension = added_arm9_autoload(rom)
    start = entry-base
    if not 0 <= start < len(extension)-64:
        raise ValueError('Controls helper outside its autoload')
    instruction = struct.unpack_from('<I', extension, start+40)[0]
    if instruction & 0xFFFFF000 != 0xE59F4000:
        raise ValueError('Unexpected controls state load')
    literal = entry+40+8+(instruction & 0xFFF)
    state = struct.unpack_from('<I', extension, literal-base)[0]
    if not entry+64 <= state <= entry+4096:
        raise ValueError('Unexpected controls state address')
    external = []
    for offset in range(start, state-base, 4):
        value = struct.unpack_from('<I', extension, offset)[0]
        if value >> 24 == 0xEA:
            target = branch_target(base+offset, value)
            if base <= target < entry:
                external.append(target)
    if len(external) != 2:
        raise ValueError('Unexpected controls tail-call set')
    sound, repeat = external
    cursor = state-base+STATE_SIZE
    contexts = []
    for _ in range(16):
        row = struct.unpack_from('<II', extension, cursor)
        cursor += 8
        if row == (0, 0):
            break
        contexts.append(row)
    else:
        raise ValueError('Unterminated controls context table')
    signatures = []
    for number, guide in ENGINE_GUIDES.items():
        _, ram, _, _, file, _ = overlay_info(rom, number)
        signatures.append((ram, bytes(rom[file:file+SIGNATURE_SIZE]), guide))
    expected, metadata = assemble_help(entry, assemble, repeat, sound, contexts, signatures)
    tail = extension[start:]
    if metadata['state'] != state or tail != expected:
        raise ValueError('Controls helper differs from exact source emission')
    if struct.unpack_from('<I', rom, arm9_offset(0x02000F30))[0] != assemble_word(
            assemble, 0x02000F30, f'bl 0x{entry+8:08x}'):
        raise ValueError('Unexpected controls render hook')
    if struct.unpack_from('<I', rom, arm9_offset(0x020060B8))[0] != assemble_word(
            assemble, 0x020060B8, f'bl 0x{entry+12:08x}'):
        raise ValueError('Unexpected controls native display commit hook')
    return {**metadata, 'contexts_table': contexts, 'repeat': repeat, 'sound': sound}


def assemble_word(assemble, address, source):
    return struct.unpack('<I', assemble(address, source))[0]


def qualify_help_prefix(rom, base, prefix, assemble):
    """Bind new calls to the seven real native menu owners in a frozen prefix."""
    from build_touchless_buttons import arm9_offset
    from disasm_nds import overlay_data
    from build_touchless_buttons import overlay_info
    if bytes(rom[arm9_offset(0x02000F18):arm9_offset(0x02000F18)+4]) == assemble(
            0x02000F18, 'bl 0x02015ee8'):
        return bytes(prefix), {}

    def unique_address(source):
        needle = assemble(0, source)
        offsets = [offset for offset in range(0, len(prefix)-len(needle)+1, 4)
                   if prefix[offset:offset+len(needle)] == needle]
        if len(offsets) != 1:
            raise ValueError('Controls native dependency is not unique')
        return base+offsets[0]

    repeat = unique_address('push {r0, r1, r2, r3, r4, r5, r6, r12, lr}; mrs r12, cpsr; push {r12}')
    sound = unique_address('push {r3, r4, r5, lr}; mov r5, r1')
    contexts = []
    for overlay, site, kind in ((51, 0x02287A64, 1), (47, 0x02287F58, 1),
                                (57, 0x02287DD4, 1), (50, 0x022887F0, 2),
                                (48, 0x022884B0, 1), (49, 0x02287BA8, 1),
                                (None, 0x02038150, 3)):
        if overlay is None:
            word = struct.unpack_from('<I', rom, arm9_offset(site))[0]
        else:
            ram, code = overlay_data(rom, overlay)
            word = struct.unpack_from('<I', code, site-ram)[0]
        helper = branch_target(site, word)
        if not base <= helper < base+len(prefix)-4:
            raise ValueError('Controls publication owner outside frozen prefix')
        call = next((position for position in range(helper, min(helper+256, base+len(prefix)), 4)
                     if prefix[position-base:position-base+4] == assemble(position, f'bl 0x{repeat:08x}')), None)
        if call is None:
            raise ValueError('Controls native owner has no original repeat call')
        contexts.append((call+4, kind))
    signatures = []
    for number, guide in ENGINE_GUIDES.items():
        _, ram, _, _, file, _ = overlay_info(rom, number)
        signatures.append((ram, bytes(rom[file:file+SIGNATURE_SIZE]), guide))
    tail, metadata = assemble_help(base+len(prefix), assemble, repeat, sound, contexts, signatures)
    expected = bytearray(prefix)
    for returned, _ in contexts:
        call = returned-4
        expected[call-base:call-base+4] = assemble(call, f'bl 0x{metadata["publish"]:08x}')
    expected.extend(tail)
    return bytes(expected), {0x02000F18: assemble(0x02000F18, f'bl 0x{metadata["input"]:08x}'),
                             0x02000F30: assemble(0x02000F30, f'bl 0x{metadata["render"]:08x}'),
                             0x020060B8: assemble(0x020060B8, f'bl 0x{metadata["display"]:08x}')}
