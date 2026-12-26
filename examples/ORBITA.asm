.name ORBITA
# One 36-column formation, five phases, four passes.
.br BR96 35
.br BR97 0x0203
.br BR98 0x0403
.br BR99 0x0703
.br BR100 title
.br BR101 base
.br BR102 a
.br BR103 b
.br BR104 c
.br BR105 d
.br BR106 e
.br BR107 65535
.br BR108 65535
.br BR109 65535
.br BR110 65535
.br BR111 65535
.br BR112 4
.text title "------- ORBITA 88   /   DEMO -------"
.text base  "_______________ (A) ________________"
.text a     " (0)  (0)  (0)  (0)  (0)            "
.text b     "   <O>  <O>  <O>  <O>  <O>          "
.text c     "     (0)  (0)  (0)  (0)  (0)        "
.text d     "       <O>  <O>  <O>  <O>  <O>      "
.text e     "         (0)  (0)  (0)  (0)  (0)    "

CRTMM BR96 BR100 BR97
CRTMM BR96 BR101 BR99
again: CRTMM BR96 BR102 BR98
a1: DECR BR107 GOTO a1
CRTMM BR96 BR103 BR98
a2: DECR BR108 GOTO a2
CRTMM BR96 BR104 BR98
a3: DECR BR109 GOTO a3
CRTMM BR96 BR105 BR98
a4: DECR BR110 GOTO a4
CRTMM BR96 BR106 BR98
a5: DECR BR111 GOTO a5
DECR BR112 GOTO again
prompt: LOAD
GOTO prompt
GOTO prompt
