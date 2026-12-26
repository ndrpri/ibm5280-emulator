.name SHOW
.data 0x380
.text row0 "    --------- IBM 5280 ---------    "
.br BR96 0x0203
.br BR97 row0
.br BR98 35
.text row1 "    55555   22222    888    888     "
.br BR99 0x0303
.br BR100 row1
.br BR101 35
.text row2 "    5           2   8   8  8   8    "
.br BR102 0x0403
.br BR103 row2
.br BR104 35
.text row3 "    55555   22222    888    888     "
.br BR105 0x0503
.br BR106 row3
.br BR107 35
.text row4 "        5   2       8   8  8   8    "
.br BR108 0x0603
.br BR109 row4
.br BR110 35
.text row5 "    55555   22222    888    888     "
.br BR111 0x0703
.br BR112 row5
.br BR113 35
.text row6 "  5288  +  DEMO   /   17 DIC 2026   "
.br BR114 0x0803
.br BR115 row6
.br BR116 35
.br BR117 65535

CRTMM BR98 BR97 BR96
CRTMM BR101 BR100 BR99
CRTMM BR104 BR103 BR102
CRTMM BR107 BR106 BR105
CRTMM BR110 BR109 BR108
CRTMM BR113 BR112 BR111
CRTMM BR116 BR115 BR114
wait: DECR BR117 GOTO wait
prompt: LOAD
GOTO prompt
GOTO prompt
