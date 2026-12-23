"""Presentation-only chronological grid hooks; progression coordinates stay native."""
from __future__ import annotations


def column_coordinates(address: int, assemble) -> bytes:
    # r1/r2 are the original column/row, not presentation coordinates.
    return assemble(address, '''
        push {r1, r2, r3}
        mrs r3, cpsr
        cmp r2, #6
        addge r1, r1, #5
        cmp r1, #10
        bhs native_column
        adr r2, columns
        ldrb r1, [r2, r1]
    native_column:
        mov r0, r1, lsl #6
        sub r0, r0, #32
        msr cpsr_f, r3
        pop {r1, r2, r3}
        bx lr
    columns:
        .byte 6, 1, 0, 2, 7, 8, 4, 3, 5, 9, 0, 0
    ''')


def apply_layout_hooks(rom: bytearray, address: int, assemble, write_overlay,
                       row_address: int) -> bytes:
    """Append resident helpers and patch only verified native overlay instructions."""
    code = bytearray(column_coordinates(address, assemble))
    column_address = address

    def append(source: str) -> int:
        location = address + len(code)
        code.extend(assemble(location, source))
        return location

    def patch(location: int, source: str) -> None:
        write_overlay(rom, 18, location, assemble(location, source))

    # Each native X caller already has the row available; preserve its ABI.
    for call, row in (
        (0x022876D0, 'mov r2, r4'),
        (0x02289080, 'mov r2, r4'),
        (0x02289F74, 'mov r2, r5'),
        (0x0228A858, 'ldr r2, [sp, #0x30]'),
        (0x0228AADC, 'ldr r2, [sp, #8]'),
        (0x0228AC54, 'mov r2, r6'),
    ):
        wrapper = append(f'''
            push {{r2, lr}}
            {row}
            bl 0x{column_address:08x}
            pop {{r2, pc}}
        ''')
        patch(call, f'bl 0x{wrapper:08x}')

    pair = append(f'''
        push {{r1, r2, r3, r4, r5, lr}}
        mrs r5, cpsr
        mov r4, r0
        cmp r2, #5
        beq special_pair
        bl 0x{column_address:08x}
        mov r3, r0
        mov r1, r2
        bl 0x{row_address:08x}
        mov r12, r0
        mov r0, r3
        msr cpsr_f, r5
        pop {{r1, r2, r3, r4, r5, pc}}
    special_pair:
        cmp r1, #0
        moveq r3, #16
        cmp r1, #1
        moveq r3, #12
        cmp r1, #2
        moveq r3, #4
        cmp r1, #3
        moveq r3, #8
        cmp r1, #4
        moveq r3, #20
        add r0, r4, #0xf00
        ldr r0, [r0, r3]
        ldr r12, [r0, #0x54]
        ldr r0, [r0, #0x50]
        msr cpsr_f, r5
        pop {{r1, r2, r3, r4, r5, pc}}
    ''')
    patch(0x0228B0FC, f'bl 0x{pair:08x}')
    patch(0x0228B10C, 'mov r0, r12')

    notice_frame = append(f'''
        push {{r0, r1, r2, r3, r4, lr}}
        mrs r4, cpsr
        bl 0x{pair:08x}
        sub r0, r0, #96
        cmp r2, #5
        beq notice_special
        cmn r0, #64
        mvnlt r0, #63
        b notice_store
    notice_special:
        cmp r1, #2
        mvnne r0, #127
    notice_store:
        mov r0, r0, lsl #12
        ldr r12, [sp, #28]
        str r0, [r12]
        ldr r12, [sp, #32]
        mov r0, #0
        str r0, [r12]
        msr cpsr_f, r4
        pop {{r0, r1, r2, r3, r4, pc}}
    ''')
    for call in (0x02287A04, 0x02287B08):
        patch(call, f'bl 0x{notice_frame:08x}')

    # This runs before grid construction, so resolve identity arithmetically.
    relative = append(f'''
        push {{r1, r2, r3, r4, r5, lr}}
        mrs r5, cpsr
        mov r4, r3
        cmp r2, #5
        beq relative_special
        bl 0x{column_address:08x}
        add r0, r0, #32
        mov r0, r0, asr #6
        cmp r2, #6
        rsbge r2, r2, #10
        b relative_store
    relative_special:
        cmp r1, #2
        beq relative_slider
        mvn r0, #0
        cmp r1, #3
        moveq r2, #0
        cmp r1, #1
        moveq r2, #1
        cmp r1, #0
        moveq r2, #2
        cmp r1, #4
        moveq r2, #3
    relative_store:
        add r0, r0, r4
        sub r0, r0, #2
        ldr r12, [sp, #28]
        str r0, [r12]
        ldr r0, [sp, #24]
        add r0, r0, r2
        sub r0, r0, #5
        ldr r12, [sp, #32]
        str r0, [r12]
        msr cpsr_f, r5
        pop {{r1, r2, r3, r4, r5, pc}}
    relative_slider:
        mov r0, #1
        ldr r12, [sp, #28]
        str r0, [r12]
        mov r0, #5
        ldr r12, [sp, #32]
        str r0, [r12]
        msr cpsr_f, r5
        pop {{r1, r2, r3, r4, r5, pc}}
    ''')
    patch(0x0228A97C, f'b 0x{relative:08x}')

    # Move the native side widgets and their existing art as one unit.
    initialize = append('''
        push {r4, r5, r6, lr}
        mov r4, r0
        bl 0x02289f28
        mov r5, #0
    next_side:
        add r0, r4, #0xf00
        add r1, r5, #2
        ldr r6, [r0, r1, lsl #2]
        cmp r6, #0
        beq side_done
        mov r0, r6
        mvn r1, #95
        mov r2, #43
        mul r2, r5, r2
        add r2, r2, #20
        bl 0x0200dc1c
        ldr r0, [r6, #0x70]
        ldr r1, [r6, #0x50]
        ldr r2, [r6, #0x54]
        mov r1, r1, lsl #12
        mov r2, r2, lsl #12
        bl 0x0200adb4
    side_done:
        add r5, r5, #1
        cmp r5, #4
        blt next_side
        pop {r4, r5, r6, pc}
    ''')
    patch(0x02289BB8, f'bl 0x{initialize:08x}')

    # The thumb is a native world widget. Anchor it to the current viewport,
    # after camera easing and before the next frame's hitbox processing.
    slider_frame = append('''
        push {r4, r5, lr}
        mov r4, r0
        bl 0x0228af08
        ldr r5, [r4, #0xf04]
        cmp r5, #0
        beq slider_done
        add r0, r4, #0x1000
        ldr r1, [r0, #0xb4]
        mov r1, r1, asr #12
        add r1, r1, #96
        mov r0, r5
        mov r2, #235
        bl 0x0200dc1c
        ldr r0, [r5, #0x70]
        ldr r1, [r5, #0x50]
        mov r1, r1, lsl #12
        mov r2, #0xeb000
        bl 0x0200adb4
    slider_done:
        pop {r4, r5, pc}
    ''')
    patch(0x0228AD48, f'bl 0x{slider_frame:08x}')

    # Limit physical scrolling to visible campaign columns, including locked
    # tiles that the native UI deliberately shows. Hidden columns stay hidden.
    clamp = append('''
        push {r0, r3, r4, r5, r7, lr}
        mvn r4, #63
        ldr r3, [r6, #0x6c]
        add r3, r3, #0xb00
        add r3, r3, #0xe8
        mov r5, #0
    scan_tiles:
        ldr r7, [r3, r5, lsl #2]
        cmp r7, #0
        beq scan_next
        ldr r0, [r7]
        ldr r12, tile_vtable
        cmp r0, r12
        bne scan_next
        ldr r0, [r7, #8]
        ldr r12, [r7, #0x90]
        orrs r0, r0, r12
        beq scan_next
        ldr r0, [r7, #0x50]
        sub r0, r0, #96
        cmp r0, r4
        movgt r4, r0
    scan_next:
        add r5, r5, #1
        cmp r5, #55
        blt scan_tiles
        cmp r1, r4
        movgt r1, r4
        cmn r1, #128
        mvnlt r1, #127
        pop {r0, r3, r4, r5, r7, lr}
        mov r2, #0
        str r2, [sp, #4]
        b 0x0228835c
    tile_vtable:
        .word 0x0228d3e0
    ''')
    patch(0x0228833C, f'b 0x{clamp:08x}')

    # All rows fit at camera Y=0; releasing the slider snaps only horizontally.
    patch(0x02288478, 'mov r12, #10')
    # Intermediate saves formerly scrolled along Y only. They now use the
    # same horizontal campaign axis as the complete-save slider.
    patch(0x02288544, 'mov r0, #0')
    # Native saved view uses signed halfwords: A6=1-cameraX/64, A8=5.
    patch(0x02289CBC, 'cmn r4, #6')
    patch(0x02289CC0, 'mvnlt r4, #5')
    patch(0x02289CC8, 'cmp r4, #3')
    patch(0x02289CD0, 'movgt r4, #3')
    patch(0x02289CD4, 'cmp r5, #5')
    patch(0x02289CD8, 'movne r5, #5')
    patch(0x02289CDC, 'movne r1, #1')
    return bytes(code)
