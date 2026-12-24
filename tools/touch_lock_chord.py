"""Reserve held L+R for touch locking, not a native Touchless rhythm action."""


def assemble_chord_filter(address, continuation, assemble):
    return assemble(address, f'''
        push {{r1, r2}}
        mrs r2, cpsr
        and r1, r3, #0x300
        cmp r1, #0x300
        biceq r4, r3, #0x300
        movne r4, r3
        msr cpsr_f, r2
        pop {{r1, r2}}
        ands r4, r4, #0x1700
        b 0x{continuation:08x}
    ''')
