"""Source-bound Beat Bag and Kappa DJ contacts; caller owns integration.

Only standalone X toggles DEMO/PLAY through the original widget manager.
Kappa uses nine spatial targets and a private raw sample for native scratching.
"""
from __future__ import annotations

OVERLAY = 56
HOOK = 0x0228804C
MANAGER = 0x0200DD84
STATE_SIZE = 20
SAMPLE_OFFSET = 12

KAPPA_OVERLAY = 53
KAPPA_UPDATE = 0x02287EC8
KAPPA_EVENT = 0x02288278
KAPPA_RAW_LITERAL = 0x02288270
KAPPA_STATE_SIZE = 88
KAPPA_SAMPLE_OFFSET = 32
KAPPA_SOURCE_SHA256 = '82c878b7907ec120f6b5d8d68152fc0f80e2c32b4fe2abe2b7905df06d2d6849'
KAPPA_POINTS = ((128, 96), (224, 24), (224, 72), (224, 120), (224, 168),
                (184, 24), (184, 72), (184, 120), (184, 168))
# Raw screen-space right, left, up, down. The disc has no vertical neighbor.
KAPPA_NEIGHBORS = ((6, 0, 0, 0), (1, 5, 1, 2), (2, 6, 1, 3),
                   (3, 7, 2, 4), (4, 8, 3, 4), (1, 0, 5, 6),
                   (2, 0, 5, 7), (3, 0, 6, 8), (4, 0, 7, 8))
KAPPA_CIRCLE = ((128, 96), (114, 130), (80, 144), (46, 130),
                (32, 96), (46, 62), (80, 48), (114, 62))


def apply_beat_bag_controls(rom: bytearray, keys_address: int = 0x02053610) -> None:
    """Append an overlay-local contact adapter before ARM9 installation.

    keys_address defaults to the native held/pressed halfword pair. No repeat,
    shared input, gate or audio hook is needed.
    """
    from build_touchless_buttons import (
        assemble, overlay_info, relocate_overlay_with_code, write_overlay,
    )

    if not isinstance(keys_address, int) or keys_address & 3 or not 0x02000000 <= keys_address < 0x02400000:
        raise ValueError('Beat Bag requires an aligned ARM9 key-sample address')
    _, base, size, bss, start, _ = overlay_info(rom, OVERLAY)
    signatures = (
        (HOOK, 'ldr r12, [pc, #8]; add r0, r0, #0x3b4; add r0, r0, #0x800; bx r12'),
        (0x02288130, 'push {r4, lr}; mov r4, r0; ldr r0, [r4, #0xbe8]; cmp r1, r0'),
        (0x02288180, 'ldr r0, [r4, #0xbec]; cmp r1, r0; popne {r4, pc}'),
    )
    for address, source in signatures:
        expected = assemble(address, source)
        offset = start + address-base
        if bytes(rom[offset:offset+len(expected)]) != expected:
            raise ValueError(f'Unexpected Beat Bag source signature at 0x{address:08x}')
    address = base+size+bss
    helper = assemble(address, f'''
        push {{r0, r1, r2, r3, r4, r5, r6, r7, r8, r9, r10, r11, r12, lr}}
        mov r6, r0
        add r4, r6, #0x3b4
        add r4, r4, #0x800
        ldr r7, [r4]
        ldr r5, state_address
        ldr r0, [r5]
        cmp r0, r6
        beq owner_ready
        str r6, [r5]
        mov r0, #0
        str r0, [r5, #4]
        str r0, [r5, #8]
    owner_ready:
        add r8, r5, #12
        mov r0, #0
        str r0, [r8, #4]
        ldr r0, keys_address
        ldrh r9, [r0]
        ldrh r10, [r0, #2]
        ldr r0, mode_address
        ldr r0, [r0]
        tst r0, #0x8000
        bne button_input
        ldrh r0, [r7, #4]
        cmp r0, #0
        beq button_input
        mov r0, #0
        str r0, [r5, #4]
        mov r0, #1
        str r0, [r5, #8]
        mov r8, r7
        b native_update
    button_input:
        ldr r0, [r5, #8]
        mov r1, #0
        str r1, [r5, #8]
        cmp r0, #0
        bne native_update
        ldr r0, [r5, #4]
        cmp r0, #0
        bne active_contact
        cmp r9, #0x400
        bne native_update
        tst r10, #0x400
        beq native_update
        ldr r0, [r6, #0xbf0]
        cmp r0, #0
        moveq r1, #20
        movne r1, #60
        mov r0, #244
        strh r0, [r8]
        strh r1, [r8, #2]
        mov r0, #2
    active_contact:
        sub r0, r0, #1
        str r0, [r5, #4]
        mov r0, #1
        strh r0, [r8, #4]
    native_update:
        str r8, [r4]
        mov r0, r4
        bl 0x{MANAGER:08x}
        str r7, [r4]
        pop {{r0, r1, r2, r3, r4, r5, r6, r7, r8, r9, r10, r11, r12, pc}}
    state_address:
        .word state
    keys_address:
        .word 0x{keys_address:08x}
    mode_address:
        .word 0x0203812c
    state:
        .word 0, 0, 0
        .hword 244, 20, 0, 0
    ''')
    if relocate_overlay_with_code(rom, OVERLAY, helper) != address:
        raise ValueError('Unexpected Beat Bag helper placement')
    write_overlay(rom, OVERLAY, HOOK, assemble(HOOK, f'b 0x{address:08x}'))


def apply_kappa_controls(rom: bytearray, repeat_address: int, keys_address: int) -> dict:
    """Route buttons through native widgets and native turntable state/actions.

    Pass the existing UI repeat function and its held/pressed halfword pair.
    The disabled native record arrows and tempo slider are not made selectable.
    Physical touch keeps the original manager and engine-event path.
    """
    import hashlib
    import struct
    from build_touchless_buttons import (
        assemble, arm9_offset, overlay_info, relocate_overlay_with_code, write_overlay,
    )

    for value in (repeat_address, keys_address):
        if not isinstance(value, int) or value & 3 or not 0x02000000 <= value < 0x02400000:
            raise ValueError('Kappa requires aligned ARM9 repeat/key addresses')
    _, base, size, bss, start, end = overlay_info(rom, KAPPA_OVERLAY)
    if ((base, size, bss, end-start) != (0x02287660, 6976, 0, 6976) or
            hashlib.sha256(rom[start:end]).hexdigest() != KAPPA_SOURCE_SHA256):
        raise ValueError('Unexpected Kappa complete source signature/layout')
    signatures = (
        (0x02287EB8, 'push {r3, r4, r5, lr}; mov r5, r0; add r0, r5, #0x3bc; add r0, r0, #0x800; bl 0x0200dd84'),
        (KAPPA_EVENT, 'push {r3, r4, r5, r6, lr}; sub sp, sp, #4; mov r4, r1; ldr r1, [r4]'),
        (0x02287F18, 'ldr r0, [pc, #0x350]; ldrh r0, [r0, #4]; cmp r0, #0'),
    )
    for site, source in signatures:
        expected = assemble(site, source)
        if bytes(rom[start+site-base:start+site-base+len(expected)]) != expected:
            raise ValueError(f'Unexpected Kappa source signature at 0x{site:08x}')
    if bytes(rom[start+KAPPA_RAW_LITERAL-base:start+KAPPA_RAW_LITERAL-base+4]) != struct.pack('<I', 0x0205358C):
        raise ValueError('Unexpected Kappa raw-motion source')
    for site, expected in (
        (0x02005EF8, assemble(0x02005EF8, 'ldrh r1, [r0, #0xa]; strh r1, [r0, #4]')),
        (0x02005F60, struct.pack('<III', 0x02263EC8, 0x02263F3C, 0x02263EFC)),
    ):
        offset = arm9_offset(site)
        if bytes(rom[offset:offset+len(expected)]) != expected:
            raise ValueError('Unexpected native physical-touch ring source signature')
    address = base+size
    helper = assemble(address, f'''
        b update
        b event_gate
        b native_event
    update:
        push {{r0-r12, lr}}
        mov r6, r5
        mov r4, r0
        ldr r7, [r4]
        ldr r5, state_address
        bl 0x{repeat_address:08x}
        ldr r0, keys_address
        ldr r8, [r0]
        ldr r0, [r5]
        cmp r0, r6
        beq owner_ready
        str r6, [r5]
        mov r0, #0
        str r0, [r5, #4]
        str r0, [r5, #8]
        str r0, [r5, #12]
        str r0, [r5, #16]
        str r0, [r5, #20]
        str r0, [r5, #24]
        str r0, [r5, #28]
        str r0, [r5, #84]
    owner_ready:
        @ Restore only native scale words still owned by this marker.
        ldr r0, [r5, #24]
        cmp r0, #0
        beq marker_removed
        ldr r1, [r5, #28]
        ldr r2, [r0, #0x220]
        add r3, r1, r1, asr #3
        cmp r2, r3
        streq r1, [r0, #0x220]
        ldr r1, [r5, #72]
        ldr r2, [r0, #0x224]
        add r3, r1, r1, asr #3
        cmp r2, r3
        streq r1, [r0, #0x224]
        mov r0, #0
        str r0, [r5, #24]
    marker_removed:
        add r10, r5, #32
        mov r11, #0
        str r11, [r10, #4]
        bl read_physical
        str r0, [r5, #76]
        str r1, [r5, #80]
        ldr r0, mode_address
        ldr r0, [r0]
        tst r0, #0x8000
        bne physical_release
        ldrh r0, [r5, #80]
        cmp r0, #0
        beq physical_release
        @ Release a virtual widget before handing its capture to real touch.
        ldr r0, [r5, #12]
        cmp r0, #0
        beq copy_physical
        ldr r0, [r5, #4]
        cmp r0, #0
        beq copy_physical
        str r10, [r4]
        mov r0, r4
        bl 0x0200dd84
        str r7, [r4]
    copy_physical:
        ldr r0, [r5, #76]
        ldr r1, [r5, #80]
        str r0, [r10]
        str r1, [r10, #4]
        ldr r0, [r5, #12]
        cmp r0, #0
        beq physical_contact
        ldr r0, [r5, #4]
        cmp r0, #0
        bne physical_contact
        mov r11, #0x104
        bl dispatch_event
        mov r0, #0
        str r0, [r5, #84]
    physical_contact:
        ldr r0, [r5, #8]
        cmp r0, #0
        bne physical_adopt
        ldr r0, [r5, #84]
        cmp r0, #0x100
        beq physical_adopt
        mov r11, #0x100
        bl dispatch_event
    physical_adopt:
        mov r0, #1
        str r0, [r5, #8]
        mov r0, #0
        str r0, [r5, #12]
        str r0, [r5, #20]
        @ Adopt touched pads without adding a native press or an extra sound.
        ldrh r0, [r5, #76]
        cmp r0, #164
        movlo r0, #0
        strlo r0, [r5, #4]
        blo manager_update
        ldrh r1, [r5, #78]
        adr r2, points
        add r2, r2, #4
        mov r3, #1
        mov r9, #0x10000
    nearest_pad:
        ldrh r12, [r2], #2
        sub r12, r12, r0
        cmp r12, #0
        rsblt r12, r12, #0
        ldrh lr, [r2], #2
        sub lr, lr, r1
        cmp lr, #0
        rsblt lr, lr, #0
        add r12, r12, lr
        cmp r12, r9
        movlt r9, r12
        strlt r3, [r5, #4]
        add r3, r3, #1
        cmp r3, #9
        blt nearest_pad
        b manager_update
    physical_release:
        ldr r0, [r5, #8]
        cmp r0, #0
        beq virtual_input
        mov r0, #0
        str r0, [r5, #8]
        str r0, [r5, #12]
        str r0, [r5, #20]
        ldr r0, [r6, #0xbb4]
        cmp r0, #1
        moveq r11, #0x104
        beq emit_event
        b manager_update
    virtual_input:
        ldr r9, [r5, #4]
        ldr r0, [r5, #12]
        cmp r0, #0
        bne prepare_contact
        ldr r0, [r5, #20]
        cmp r0, #0
        bne prepare_contact
        mov r0, r8, lsl #16
        mov r0, r0, lsr #16
        and r1, r0, #0xf0
        cmp r0, r1
        bne prepare_contact
        cmp r1, #0
        beq prepare_contact
        sub r2, r1, #1
        tst r1, r2
        bne prepare_contact
        mov r2, r8, lsr #16
        and r2, r2, #0xf0
        cmp r2, r1
        bne prepare_contact
        cmp r1, #0x10
        moveq r2, #0
        cmp r1, #0x20
        moveq r2, #1
        cmp r1, #0x40
        moveq r2, #2
        cmp r1, #0x80
        moveq r2, #3
        adr r0, neighbors
        add r0, r0, r9, lsl #2
        ldrb r0, [r0, r2]
        cmp r0, r9
        beq prepare_contact
        mov r9, r0
        str r9, [r5, #4]
        mov r0, #0
        mov r1, #0x29
        bl 0x0200c320
    prepare_contact:
        mov r0, r8, lsl #16
        mov r0, r0, lsr #16
        bic r0, r0, #0x300
        cmp r9, #0
        bne pad_contact
        ldr r1, [r5, #20]
        cmp r1, #0
        bne flick_contact
        cmp r0, #2
        bne disc_contact
        tst r8, #0x20000
        beq disc_contact
        mov r1, #2
    flick_contact:
        cmp r1, #2
        moveq r2, #0
        movne r2, #1
        cmp r1, #2
        moveq r3, #1
        movne r3, #0
        strh r3, [r10, #4]
        movne r11, #0x100
        orrne r11, r11, #1
        sub r1, r1, #1
        str r1, [r5, #20]
        b disc_position
    disc_contact:
        bic r0, r0, #0x400
        cmp r0, #1
        bne contact_ready
        mov r0, #1
        strh r0, [r10, #4]
        ldr r0, [r5, #12]
        cmp r0, #0
        moveq r2, #0
        beq save_angle
        ldr r2, [r5, #16]
        tst r8, #0x4000000
        addne r2, r2, #1
        and r2, r2, #7
    save_angle:
        str r2, [r5, #16]
    disc_position:
        adr r0, circle
        ldr r0, [r0, r2, lsl #2]
        str r0, [r10]
        b contact_ready
    pad_contact:
        bic r0, r0, #0x400
        adr r1, points
        ldr r1, [r1, r9, lsl #2]
        str r1, [r10]
        cmp r0, #1
        moveq r0, #1
        movne r0, #0
        strh r0, [r10, #4]
    contact_ready:
        ldr r1, [r5, #12]
        ldrh r0, [r10, #4]
        str r0, [r5, #12]
        cmp r9, #0
        bne manager_update
        cmp r1, #0
        cmpeq r0, #1
        moveq r11, #0x100
        beq emit_event
        cmp r1, #1
        cmpeq r0, #0
        bne manager_update
        cmp r11, #0
        moveq r11, #0x104
    emit_event:
        bl dispatch_event
        b manager_update
    dispatch_event:
        push {{r4, lr}}
        add r9, r5, #40
        str r11, [r9]
        ldr r0, [r5, #64]
        ldr r1, [r5, #68]
        str r0, [r9, #12]
        str r1, [r9, #16]
        ldr r0, [r6, #8]
        mov r1, r10
        add r2, r9, #4
        add r3, r9, #8
        bl 0x0228068c
        mov r0, r6
        mov r1, r9
        bl native_event
        pop {{r4, pc}}
    manager_update:
        @ Keep native motion and manager reads on one private raw sample.
        str r10, [r4]
        mov r0, r4
        bl 0x0200dd84
        str r7, [r4]
        ldr r0, [r6, #8]
        mov r1, r10
        add r2, r5, #64
        add r3, r5, #68
        bl 0x0228068c
        ldr r0, [r5, #8]
        cmp r0, #0
        bne finish
        ldrh r0, [r10, #4]
        cmp r0, #0
        bne finish
        ldr r0, [r5, #4]
        cmp r0, #0
        ldreq r0, [r6, #0xc20]
        beq mark_sprite
        sub r0, r0, #1
        add r0, r6, r0, lsl #2
        ldr r0, [r0, #0xbf0]
        ldr r0, [r0, #0x70]
    mark_sprite:
        cmp r0, #0
        beq finish
        ldr r1, [r0, #0x220]
        ldr r2, [r0, #0x224]
        str r0, [r5, #24]
        str r1, [r5, #28]
        str r2, [r5, #72]
        add r1, r1, r1, asr #3
        add r2, r2, r2, asr #3
        str r1, [r0, #0x220]
        str r2, [r0, #0x224]
    finish:
        mov r0, #0
        str r0, [r5, #84]
        pop {{r0-r12, pc}}
    event_gate:
        push {{r0-r3, r12, lr}}
        ldr r2, state_address
        ldr r3, [r2]
        cmp r3, r0
        bne block_native
        @ Processed Touchless samples can be synthetic even with pen down.
        ldr r2, raw_address
        ldrh r2, [r2, #6]
        tst r2, #3
        bne block_native
        ldr r2, mode_address
        ldr r2, [r2]
        tst r2, #0x8000
        bne gate_previous
        bl read_physical
        mov r1, r1, lsl #16
        cmp r1, #0
        bne allow_native
    gate_previous:
        ldr r0, [sp]
        ldr r2, state_address
        ldr r3, [r2]
        cmp r3, r0
        bne block_native
        ldr r2, [r2, #8]
        cmp r2, #0
        bne allow_native
    block_native:
        pop {{r0-r3, r12, pc}}
    allow_native:
        ldr r0, [sp, #4]
        ldr r0, [r0]
        cmp r0, #0x100
        beq remember_native
        cmp r0, #0x104
        beq remember_native
        sub r1, r0, #0x100
        cmp r1, #1
        bne native_allowed
    remember_native:
        ldr r2, state_address
        str r0, [r2, #84]
    native_allowed:
        pop {{r0-r3, r12, lr}}
    native_event:
        push {{r3, r4, r5, r6, lr}}
        b 0x{KAPPA_EVENT+4:08x}
    read_physical:
        @ Producer publishes the next slot after completing its eight-byte packet.
        ldr r2, physical_head
        ldrh r3, [r2, #10]
        sub r0, r3, #1
        and r0, r0, #7
        ldr r12, physical_ring
        add r12, r12, r0, lsl #3
        ldm r12, {{r0, r1}}
        ldrh r12, [r2, #10]
        cmp r12, r3
        bxeq lr
        @ One bounded retry if a producer interrupt advanced the head.
        mov r3, r12
        sub r0, r3, #1
        and r0, r0, #7
        ldr r12, physical_ring
        add r12, r12, r0, lsl #3
        ldm r12, {{r0, r1}}
        bx lr
    state_address: .word state
    keys_address: .word 0x{keys_address:08x}
    raw_address: .word 0x0205358c
    mode_address: .word 0x0203812c
    physical_head: .word 0x02263ec8
    physical_ring: .word 0x02263f3c
    points:
        .hword {', '.join(str(v) for p in KAPPA_POINTS for v in p)}
    neighbors:
        .byte {', '.join(str(v) for p in KAPPA_NEIGHBORS for v in p)}
        .balign 4
    circle:
        .hword {', '.join(str(v) for p in KAPPA_CIRCLE for v in p)}
    state:
        .word 0, 0, 0, 0, 0, 0, 0, 0
        .hword 128, 96, 0, 0
        .word 0, 0, 0, 0, 0, 0, 0, 0
        .word 0
        .word 0, 0, 0
    ''')
    state = address+len(helper)-KAPPA_STATE_SIZE
    if relocate_overlay_with_code(rom, KAPPA_OVERLAY, helper) != address:
        raise ValueError('Unexpected Kappa helper placement')
    write_overlay(rom, KAPPA_OVERLAY, KAPPA_UPDATE, assemble(KAPPA_UPDATE, f'bl 0x{address:08x}'))
    write_overlay(rom, KAPPA_OVERLAY, KAPPA_EVENT, assemble(KAPPA_EVENT, f'b 0x{address+4:08x}'))
    write_overlay(rom, KAPPA_OVERLAY, KAPPA_RAW_LITERAL, struct.pack('<I', state+KAPPA_SAMPLE_OFFSET))
    return {'update': address, 'gate': address+4, 'native_event': address+8,
            'state': state, 'state_size': KAPPA_STATE_SIZE, 'sample': state+KAPPA_SAMPLE_OFFSET}
