.name VIAIBM
.keybuf
.br BR96 0x0303
.br BR97 message
.br BR98 21
.br BR99 65535
.text message "VIA IBM - CARICARE UNO"

CRTMM BR98 BR97 BR96
wait: DECR BR99 GOTO wait
prompt: CALL CFLOAD01
GOTO prompt
