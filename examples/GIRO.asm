.name GIRO
.keybuf
.stack 0x3a0
.br BR96 15
.br BR97 0x0403
.br BR98 line0
.text line0 "A (0)           "
.br BR99 0x0403
.br BR100 line1
.text line1 "B   <O>         "
.br BR101 0x0403
.br BR102 line2
.text line2 "C     (0)       "
.br BR103 0x0403
.br BR104 line3
.text line3 "D       <O>     "
.br BR105 0x0403
.br BR106 line4
.text line4 "E         (0)   "
.br BR112 0x0703
.br BR113 line5
.text line5 "FINE GIRO       "
.br BR107 4096
.br BR108 4096
.br BR109 4096
.br BR110 4096
.br BR111 4096

CRTMM BR96 BR98 BR97
loop0: DECR BR107 GOTO loop0
CRTMM BR96 BR100 BR99
loop1: DECR BR108 GOTO loop1
CRTMM BR96 BR102 BR101
loop2: DECR BR109 GOTO loop2
CRTMM BR96 BR104 BR103
loop3: DECR BR110 GOTO loop3
CRTMM BR96 BR106 BR105
loop4: DECR BR111 GOTO loop4
CRTMM BR96 BR113 BR112
prompt: LOAD
GOTO prompt
GOTO prompt
