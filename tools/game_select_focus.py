"""Make button focus visible using the tile's existing native sprite scale.

The original selector switches between static and animated sprites; that switch
alone need not change any pixels. Enlarge only the focused static sprite. Native
pressed/description animations, texture resources and touch hitboxes stay owned
by the game.
"""
from __future__ import annotations

import struct


HOOK = 0x02288E7C
CURSOR_POINTER = 0x0228F208
NORMAL_SCALE = 0x1000
FOCUSED_SCALE = 0x1400


def assemble_focus(address, assemble):
    return assemble(address, f'''
        push {{r0, r1, r4, lr}}
        bl original
        push {{r0-r3, r5, r12}}
        mrs r5, cpsr
        push {{r4, r5}}
        ldr r4, [sp, #32]
        ldr r0, [r4, #0x74]
        ldr r1, [sp, #36]
        cmp r1, #0
        beq normal
        ldr r1, cursor
        ldr r1, [r1]
        cmp r1, r4
        bne normal
        mov r1, #{FOCUSED_SCALE}
        b apply
    normal:
        mov r1, #{NORMAL_SCALE}
    apply:
        str r1, [r0, #0x220]
        str r1, [r0, #0x224]
        pop {{r4, r5}}
        msr cpsr_f, r5
        pop {{r0-r3, r5, r12}}
        add sp, sp, #8
        pop {{r4, pc}}
    original:
        push {{r3, r4, r5, lr}}
        b 0x{HOOK+4:08x}
    cursor:
        .word 0x{CURSOR_POINTER:08x}
    ''')


def apply_focus_hook(rom, address, assemble, write_overlay):
    from disasm_nds import overlay_data
    base, code = overlay_data(rom, 18)
    if code[HOOK-base:HOOK-base+4] != assemble(HOOK, 'push {r3, r4, r5, lr}'):
        raise ValueError('Unexpected Game Select native sprite selector')
    result = assemble_focus(address, assemble)
    write_overlay(rom, 18, HOOK, assemble(HOOK, f'b 0x{address:08x}'))
    return result


def focus_info(rom):
    """Require the native hook and exact source-emitted extension tail."""
    from build_touchless_buttons import assemble
    from disasm_nds import added_arm9_autoload, overlay_data
    base, code = overlay_data(rom, 18)
    instruction = struct.unpack_from('<I', code, HOOK-base)[0]
    if instruction == 0xE92D4038:
        return None
    if instruction >> 24 != 0xEA:
        raise ValueError('Unexpected native Game Select focus hook')
    displacement = instruction & 0xFFFFFF
    if displacement & 0x800000:
        displacement -= 0x1000000
    target = HOOK + 8 + displacement*4
    extension_base, extension = added_arm9_autoload(rom)
    offset = target-extension_base
    expected = assemble_focus(target, assemble)
    if offset < 0 or extension[offset:offset+len(expected)] != expected:
        raise ValueError('Game Select focus hook lacks its exact source-emitted tail')
    if extension[offset+len(expected):]:
        from extra_controls_help import help_info
        metadata = help_info(rom)
        if metadata is None or metadata['input'] != target+len(expected):
            raise ValueError('Unowned tail after the Game Select focus helper')
    return {'entry': target, 'size': len(expected)}
