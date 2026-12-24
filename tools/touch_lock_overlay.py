"""Texture-free touch-lock status at the native end-render boundary.

No VRAM tiles, palettes, scene pointers or native text objects are borrowed.
Admission guards avoid forced blank, powered-off engines and exhausted geometry.
No 2D window state is borrowed: window coordinates are write-only on hardware.
"""
from __future__ import annotations

import struct

from touch_lock_geometry import display_list, rectangles


def assemble_overlay(address, assemble):
    locked, unlocked = (display_list(text) for text in ('Screen locked', 'Screen unlocked'))
    polygons = 1 + max(len(rectangles(text)) for text in ('Screen locked', 'Screen unlocked'))
    code = assemble(address, f'''
        push {{r4, lr}}
        bl 0x0200a760
        push {{r0-r3, r5-r12}}
        mrs r4, cpsr
        push {{r4, r5}}
        ldr r4, status_state
        ldr r5, action_mask
        ldr r5, [r5]
        and r5, r5, #0x8000
        ldr r6, [r4]
        cmp r5, r6
        strne r5, [r4]
        movne r6, #120
        strne r6, [r4, #4]
        ldr r6, [r4, #4]
        cmp r6, #0
        beq done
        sub r6, r6, #1
        str r6, [r4, #4]
        ldr r7, main_dispcnt
        ldr r7, [r7]
        tst r7, #0x80
        bne done
        tst r7, #8
        beq done
        tst r7, #0x100
        beq done
        ldr r7, power_control
        ldrh r7, [r7]
        and r7, r7, #0xc
        cmp r7, #0xc
        bne done
        ldr r7, gxstat
        mov r11, #0x10000
    wait_geometry:
        ldr r6, [r7]
        tst r6, #0x08000000
        beq geometry_ready
        subs r11, r11, #1
        bne wait_geometry
        b done
    geometry_ready:
        ldr r6, counts
        ldr r6, [r6]
        mov r8, r6, lsr #16
        ldr r9, maximum_vertices
        cmp r8, r9
        bhi done
        mov r6, r6, lsl #16
        mov r6, r6, lsr #16
        ldr r9, maximum_polygons
        cmp r6, r9
        bhi done
        cmp r5, #0
        ldreq r8, unlocked_list
        ldreq r9, unlocked_words
        ldrne r8, locked_list
        ldrne r9, locked_words
        ldr r10, fifo
    send_word:
        ldr r6, [r7]
        tst r6, #0x01000000
        bne send_word
        ldr r6, [r8], #4
        str r6, [r10]
        subs r9, r9, #1
        bne send_word
        bl 0x020186a0
    done:
        pop {{r4, r5}}
        msr cpsr_f, r4
        pop {{r0-r3, r5-r12}}
        pop {{r4, pc}}
    status_state: .word 0x023fff10
    action_mask: .word 0x0203812c
    main_dispcnt: .word 0x04000000
    power_control: .word 0x04000304
    gxstat: .word 0x04000600
    counts: .word 0x04000604
    fifo: .word 0x04000400
    maximum_vertices: .word {6144 - 4 * polygons}
    maximum_polygons: .word {2048 - polygons}
    locked_list: .word 0x023fff14
    locked_words: .word {len(locked)}
    unlocked_list: .word 0x023fff18
    unlocked_words: .word {len(unlocked)}
    ''')
    state = address + len(code)
    locked_address = state + 8
    unlocked_address = locked_address + len(locked) * 4
    for old, new in ((0x023FFF10, state), (0x023FFF14, locked_address),
                     (0x023FFF18, unlocked_address)):
        assert code.count(struct.pack('<I', old)) == 1
        code = code.replace(struct.pack('<I', old), struct.pack('<I', new))
    return code + bytes(8) + struct.pack(f'<{len(locked) + len(unlocked)}I', *locked, *unlocked), {
        'entry': address, 'state': state, 'locked': locked_address,
        'unlocked': unlocked_address, 'polygon_budget': polygons,
    }


def overlay_info(rom):
    """Recognize the exact emitted helper from the native render-call target."""
    from build_touchless_buttons import assemble
    from disasm_nds import added_arm9_autoload
    offset, _, base, _ = struct.unpack_from('<IIII', rom, 0x20)
    site = 0x02000F2C
    instruction = struct.unpack_from('<I', rom, offset + site - base)[0]
    if instruction >> 24 != 0xEB:
        raise ValueError('Unsupported end-render instruction')
    displacement = instruction & 0xFFFFFF
    if displacement & 0x800000:
        displacement -= 0x1000000
    target = site + 8 + displacement * 4
    if target == 0x0200A760:
        return None
    extension_base, extension = added_arm9_autoload(rom)
    code, metadata = assemble_overlay(target, assemble)
    start = target - extension_base
    if start < 0 or extension[start:start + len(code)] != code:
        raise ValueError('End-render call does not target the current status helper')
    return metadata
