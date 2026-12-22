# SPDX-License-Identifier: Apache-2.0
"""Rig dos apps que usam sensores: o código real do firmware no emulador do fit3-toolkit (LVGL, listen / unlisten / despacho dos registros) e um hub de sensores simulado
que conta usuários como o real. Cada mensagem de ligar (0) ou desligar (1) vai para `msgs`; qualquer outra (taxa, modo) ou um desligamento que tire um usuário do
próprio relógio derruba o teste na hora. Tirado de test_explorador.py, que é a referência."""
import os, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")); import toolkit as T
T.use("src", "emu")
from rig import Rig as _R, A                                                    # do toolkit
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2

SET_POS = 0x277a24                                                              # lv_obj_set_pos, sem a base
SET_BG = 0x27d53c                                                               # set_bg_color (ui.h), sem a base


class SensorRig(_R):
    def __init__(self, f3x, mask=0x80005fcb, files=None):
        super().__init__(T.image("main-hubtest.bin")); e = self.e; e.max_insns = 400_000_000; self.msgs = []; self.awake = 0
        self.users = {i: (1 if i in (0, 6, 10) else 0) for i in range(15)}; self.stock = dict(self.users)    # o relógio já usa 0, 6 e 10
        e.w32(0x20109f08, mask)
        for i in range(15):
            a = 0x205f0000 + 16 * i; e.w32(a, 0); e.w32(a + 4, 0); e.w32(0x20109ec8 + 4 * i, a if mask >> i & 1 else 0)
        self.nn = 0x205f1000
        def mal(em): self.nn += 16; return self.nn - 16
        e.hook(0x2c2be5c8, mal); e.hook(0x2c2be428, lambda em: 0); e.hook(0x2c2974f8, lambda em: 0); e.hook(0x2c0f1568, self._send)
        e.hook(0x2c224f2c, lambda em: self._aw())
        self.files.update(files or {}); self.files["/user/hub/a00.f3x"] = open(f3x, "rb").read()
        self.where = {}; self.colors = {}; self.watch = set()
    def _aw(self): self.awake += 1; return 0
    def _send(self, em):
        t, i = self.e.read(em.arg(0), 2); self.msgs.append((t, i)); self.users[i] += 1 if t == 0 else -1 if t == 1 else 0
        assert t in (0, 1), "o app mandou mensagem de taxa ou modo"; assert self.users[i] >= self.stock[i], "o app tirou um usuário do sensor %d" % i; return 0
    def open(self):
        """abre o app instalado no hub; devolve o container do app"""
        scr = super().create(); rows = self.children(self.children(scr)[1]); self.click(rows[1]); self.root = self.children(scr)[2]; return self.root
    def feed(self, i, data):
        a = 0x205e0000; self.e.write(a, bytes([i]) + bytes(7) + data.ljust(48, b"\xee")); self.e.call(0x2c0f0474, a)
    def run(self, ms, step=50):
        for _ in range(ms // step): self.tick += step; self.timer_cb()
    def track(self, *objs):
        """passa a registrar, para esses objetos, a posição pedida ao lv_obj_set_pos real e a cor pedida ao set_bg_color (a tela do rig não faz layout)"""
        if not self.watch:
            s32 = lambda v: v - (1 << 32) if v >> 31 else v
            def see_pos(uc, a, n, _):
                o = uc.reg_read(UC_ARM_REG_R0)
                if o in self.watch: self.where[o] = (s32(uc.reg_read(UC_ARM_REG_R1)), s32(uc.reg_read(UC_ARM_REG_R2)))
            def see_bg(uc, a, n, _):
                o = uc.reg_read(UC_ARM_REG_R0)
                if o in self.watch: self.colors[o] = uc.reg_read(UC_ARM_REG_R1) & 0xffff
            for b in (0x2c000000, 0x0c000000):
                self.e.uc.hook_add(UC_HOOK_CODE, see_pos, begin=b + SET_POS, end=b + SET_POS); self.e.uc.hook_add(UC_HOOK_CODE, see_bg, begin=b + SET_BG, end=b + SET_BG)
        self.watch.update(objs)

fl = lambda *v: struct.pack("<%df" % len(v), *v)
