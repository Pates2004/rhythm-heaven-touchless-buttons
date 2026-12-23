"""Overlay-local Slot Monster controls; the caller owns ROM publication."""
from __future__ import annotations

OVERLAY = 52
HOOK = 0x02287F64
MANAGER_UPDATE = 0x0200DD84
POINTS = ((208, 160), (52, 40), (52, 96), (52, 152))
# Right, left, up, down in raw touch-screen space.
NEIGHBORS = ((0, 3, 0, 0), (0, 1, 1, 2), (0, 2, 1, 3), (0, 3, 2, 3))
STATE_SIZE = 36
SAMPLE_OFFSET = 16


def apply_slot_monster_controls(rom: bytearray, repeat_address: int, keys_address: int) -> None:
    """Append the adapter before shared ARM9 installation.

    The final 36 bytes contain focus, pull phase, previous A, physical source,
    four sample halfwords, marked sprite, original marker value, owning world.
    """
    from build_touchless_buttons import (
        assemble, overlay_info, relocate_overlay_with_code, write_overlay,
    )

    for value in (repeat_address, keys_address):
        if not isinstance(value, int) or value & 3 or not 0x02000000 <= value < 0x02400000:
            raise ValueError('Slot Monster requires aligned ARM9 repeat/key addresses')
    _, base, size, bss, start, _ = overlay_info(rom, OVERLAY)
    for site, instruction in ((0x02287F58, 'mov r6, r0'),
                              (0x02287F5C, 'add r0, r6, #0x3d8'),
                              (0x02287F60, 'add r0, r0, #0x800'),
                              (HOOK, 'bl 0x0200dd84')):
        offset = start + site - base
        if bytes(rom[offset:offset + 4]) != assemble(site, instruction):
            raise ValueError('Unexpected Slot Monster manager update instruction')
    address = base + size + bss
    helper = assemble(address, f'''
        push {{r0, r1, r2, r3, r4, r5, r6, r7, r8, r9, r10, r11, r12, lr}}
        mov r4, r0
        ldr r5, state_address
        ldr r7, [r4]
        ldr r0, [r5, #32]
        cmp r0, r6
        beq owner_ready
        mov r0, #0
        str r0, [r5]
        str r0, [r5, #4]
        str r0, [r5, #8]
        str r0, [r5, #12]
        str r0, [r5, #24]
        str r0, [r5, #28]
        str r6, [r5, #32]
    owner_ready:
        bl 0x{repeat_address:08x}
        ldr r0, keys_address
        ldr r8, [r0]
        add r10, r5, #16
        mov r11, r10
        mov r0, #0
        str r0, [r10, #4]
        ldr r0, mode_address
        ldr r0, [r0]
        tst r0, #0x8000
        bne button_input
        ldrh r0, [r7, #4]
        cmp r0, #0
        bne physical_input
        ldr r0, [r5, #12]
        cmp r0, #0
        beq button_input
        @ Preserve the physical release before synthetic contact.
        mov r0, #0
        str r0, [r5, #12]
        mov r11, r7
        b finish_input
    physical_input:
        mov r0, #0
        str r0, [r5, #4]
        mov r0, #1
        str r0, [r5, #12]
        mov r11, r7
        ldrh r0, [r7, #6]
        tst r0, #3
        bne finish_input
        ldrh r0, [r7]
        ldrh r1, [r7, #2]
        adr r2, points
        mov r3, #0
        mov r9, #0x10000
    nearest:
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
        strlt r3, [r5]
        add r3, r3, #1
        cmp r3, #4
        blt nearest
        b finish_input
    button_input:
        ldr r0, [r5, #12]
        mov r1, #0
        str r1, [r5, #12]
        cmp r0, #0
        @ Locking during physical capture first releases that capture.
        strne r1, [r5, #4]
        bne sample_position
        ldr r0, [r5, #4]
        cmp r0, #0
        bne pull_sample
        ldrh r0, [r4, #8]
        cmp r0, #0
        bne contact
        mov r0, r8, lsl #16
        mov r0, r0, lsr #16
        bic r1, r0, #0xf0
        cmp r1, #0
        bne contact
        and r0, r0, #0xf0
        cmp r0, #0
        beq contact
        sub r1, r0, #1
        tst r0, r1
        bne contact
        mov r1, r8, lsr #16
        and r1, r1, #0xf0
        cmp r1, r0
        bne contact
        cmp r0, #0x10
        moveq r1, #0
        cmp r0, #0x20
        moveq r1, #1
        cmp r0, #0x40
        moveq r1, #2
        cmp r0, #0x80
        moveq r1, #3
        ldr r0, [r5]
        adr r2, neighbors
        add r2, r2, r0, lsl #2
        ldrb r1, [r2, r1]
        cmp r1, r0
        beq contact
        str r1, [r5]
        mov r0, #0
        mov r1, #0x29
        bl 0x0200c320
    contact:
        mov r0, r8, lsl #16
        mov r0, r0, lsr #16
        bic r0, r0, #0xf0
        cmp r0, #1
        bne sample_position
        ldr r0, [r5]
        cmp r0, #0
        movne r0, #1
        strhne r0, [r10, #4]
        bne sample_position
        ldr r0, [r5, #8]
        cmp r0, #0
        bne sample_position
        mov r0, #1
        str r0, [r5, #4]
    pull_sample:
        @ Two grab updates, two drag updates, then an unconditional release.
        ldr r0, [r5, #4]
        cmp r0, #3
        movlt r1, #208
        movge r1, #152
        strh r1, [r10]
        mov r1, #160
        strh r1, [r10, #2]
        cmp r0, #5
        movlt r1, #1
        movge r1, #0
        strh r1, [r10, #4]
        addlt r0, r0, #1
        movge r0, #0
        str r0, [r5, #4]
        b finish_input
    sample_position:
        ldr r0, [r5]
        adr r1, points
        ldr r0, [r1, r0, lsl #2]
        str r0, [r10]
    finish_input:
        and r0, r8, #1
        str r0, [r5, #8]
        @ Never use native widget press/latch fields for focus decoration.
        mov r0, #0
        cmp r11, r7
        beq update_marker
        ldrh r1, [r10, #4]
        cmp r1, #0
        bne update_marker
        ldr r1, [r5]
        add r1, r6, r1, lsl #2
        ldr r1, [r1, #0xc0c]
        mov r2, r1, lsr #20
        cmp r2, #0x20
        blo update_marker
        cmp r2, #0x23
        bhi update_marker
        ldr r0, [r1, #0x70]
        mov r2, r0, lsr #20
        cmp r2, #0x20
        movlo r0, #0
        cmp r2, #0x23
        movhi r0, #0
    update_marker:
        ldr r1, [r5, #24]
        cmp r1, r0
        beq native_update
        cmp r1, #0
        beq install_marker
        ldr r2, [r5, #28]
        add r3, r2, #8
        ldr r12, [r1, #0x48]
        cmp r12, r3
        streq r2, [r1, #0x48]
    install_marker:
        str r0, [r5, #24]
        cmp r0, #0
        beq native_update
        ldr r1, [r0, #0x48]
        str r1, [r5, #28]
        add r1, r1, #8
        str r1, [r0, #0x48]
    native_update:
        str r11, [r4]
        mov r0, r4
        bl 0x{MANAGER_UPDATE:08x}
        str r7, [r4]
        pop {{r0, r1, r2, r3, r4, r5, r6, r7, r8, r9, r10, r11, r12, pc}}
    state_address:
        .word state
    keys_address:
        .word 0x{keys_address:08x}
    mode_address:
        .word 0x0203812c
    points:
        .hword {', '.join(str(value) for point in POINTS for value in point)}
    neighbors:
        .byte {', '.join(str(value) for row in NEIGHBORS for value in row)}
    state:
        .word 0, 0, 0, 0
        .hword 208, 160, 0, 0
        .word 0, 0, 0
    ''')
    if relocate_overlay_with_code(rom, OVERLAY, helper) != address:
        raise ValueError('Unexpected Slot Monster helper address')
    write_overlay(rom, OVERLAY, HOOK, assemble(HOOK, f'bl 0x{address:08x}'))
