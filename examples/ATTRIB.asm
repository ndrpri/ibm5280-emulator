.name ATTRIB
.stack 0x3a0
# EBCDIC translated. Each cell has hex label, attribute, Ab1, reset 20, space.
# 20 ... 23
.hex test0 "f2 f0 20 c1 82 f1 20 40 f2 f1 21 c1 82 f1 20 40 f2 f2 22 c1 82 f1 20 40 f2 f3 23 c1 82 f1 20 40"
.br BR48 31
.br BR49 test0
.br BR50 0x0505
# 24 ... 27
.hex test1 "f2 f4 24 c1 82 f1 20 40 f2 f5 25 c1 82 f1 20 40 f2 f6 26 c1 82 f1 20 40 f2 f7 27 c1 82 f1 20 40"
.br BR51 test1
.br BR52 0x0605
# 28 ... 2B
.hex test2 "f2 f8 28 c1 82 f1 20 40 f2 f9 29 c1 82 f1 20 40 f2 c1 2a c1 82 f1 20 40 f2 c2 2b c1 82 f1 20 40"
.br BR53 test2
.br BR54 0x0705
# 2C ... 2F
.hex test3 "f2 c3 2c c1 82 f1 20 40 f2 c4 2d c1 82 f1 20 40 f2 c5 2e c1 82 f1 20 40 f2 c6 2f c1 82 f1 20 40"
.br BR55 test3
.br BR56 0x0805
# 30 ... 33
.hex test4 "f3 f0 30 c1 82 f1 20 40 f3 f1 31 c1 82 f1 20 40 f3 f2 32 c1 82 f1 20 40 f3 f3 33 c1 82 f1 20 40"
.br BR57 test4
.br BR58 0x0905
# 34 ... 37
.hex test5 "f3 f4 34 c1 82 f1 20 40 f3 f5 35 c1 82 f1 20 40 f3 f6 36 c1 82 f1 20 40 f3 f7 37 c1 82 f1 20 40"
.br BR59 test5
.br BR60 0x0a05
# 38 ... 3B
.hex test6 "f3 f8 38 c1 82 f1 20 40 f3 f9 39 c1 82 f1 20 40 f3 c1 3a c1 82 f1 20 40 f3 c2 3b c1 82 f1 20 40"
.br BR61 test6
.br BR62 0x0b05
# 3C ... 3F
.hex test7 "f3 c3 3c c1 82 f1 20 40 f3 c4 3d c1 82 f1 20 40 f3 c5 3e c1 82 f1 20 40 f3 c6 3f c1 82 f1 20 40"
.br BR63 test7
.br BR64 0x0c05
.data 0x400
.text title "IBM 5288  /  ATTRIB  /  EBCDIC"
.br BR65 29
.br BR66 title
.br BR67 0x0205
.text key "HEX + Ab1     20 = RESET"
.br BR68 23
.br BR69 key
.br BR70 0x0305
.hex blocks "c2 d3 d6 c3 d2 40 f1 c6 40 40 1f 1f 1f 1f 1f 1f 1f 1f 1f 1f"
.br BR71 19
.br BR72 blocks
.br BR73 0x0e05
.hex sample "d5 d6 d9 d4 c1 d3 40 40 40 40 21 40 40 40 40 40 40 40 40 40 40 20"
.br BR74 21
.br BR75 sample
.br BR76 0x1005
.br BR77 65535

CRTMM BR48 BR49 BR50
CRTMM BR48 BR51 BR52
CRTMM BR48 BR53 BR54
CRTMM BR48 BR55 BR56
CRTMM BR48 BR57 BR58
CRTMM BR48 BR59 BR60
CRTMM BR48 BR61 BR62
CRTMM BR48 BR63 BR64
CRTMM BR65 BR66 BR67
CRTMM BR68 BR69 BR70
CRTMM BR71 BR72 BR73
CRTMM BR74 BR75 BR76
wait: DECR BR77 GOTO wait
prompt: LOAD
GOTO prompt
GOTO prompt
