.name ZERO
.keybuf
.stack 0x3a0
.br BR96 15
.br BR97 0x0203
.br BR98 line0
.text line0 "1  BR107 = 1    "
.br BR99 0x0303
.br BR100 line1
.text line1 "2  RIUSO A ZERO "
.br BR101 0x0403
.br BR102 line2
.text line2 "3  USCITO       "
.br BR103 0x0503
.br BR104 line3
.text line3 "4  FINE         "
.br BR107 1
.br BR108 4096

CRTMM BR96 BR98 BR97
loop0: DECR BR107 GOTO loop0
CRTMM BR96 BR100 BR99
loop1: DECR BR107 GOTO loop1
CRTMM BR96 BR102 BR101
loop2: DECR BR108 GOTO loop2
CRTMM BR96 BR104 BR103
prompt: LOAD
GOTO prompt
GOTO prompt
