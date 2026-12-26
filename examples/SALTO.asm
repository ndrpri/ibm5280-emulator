.name SALTO
.keybuf
.stack 0x3a0
# Each line precedes the indicated delay. No counter is reused.
.br BR96 19
.br BR97 0x0203
.br BR98 line0
.text line0 "1  DECR     1       "
.br BR99 0x0303
.br BR100 line1
.text line1 "2  DECR   256       "
.br BR101 0x0403
.br BR102 line2
.text line2 "3  DECR  4096       "
.br BR103 0x0503
.br BR104 line3
.text line3 "4  DECR 65535       "
.br BR105 0x0603
.br BR106 line4
.text line4 "5  FINE  -  LOAD    "
.br BR107 1
.br BR108 256
.br BR109 4096
.br BR110 65535

CRTMM BR96 BR98 BR97
loop0: GOTO dec0
dec0: DECR BR107 GOTO loop0
CRTMM BR96 BR100 BR99
loop1: GOTO dec1
dec1: DECR BR108 GOTO loop1
CRTMM BR96 BR102 BR101
loop2: GOTO dec2
dec2: DECR BR109 GOTO loop2
CRTMM BR96 BR104 BR103
loop3: GOTO dec3
dec3: DECR BR110 GOTO loop3
CRTMM BR96 BR106 BR105
prompt: LOAD
GOTO prompt
GOTO prompt
