.name UNO
.keybuf
.br BR96 0x0303
.br BR97 message
.br BR98 30
.br BR99 65535
.text message "UNO - DOPO RIPRISTINO PROVA DUE"

CRTMM BR98 BR97 BR96
wait: DECR BR99 GOTO wait
prompt: LOAD
GOTO prompt
GOTO prompt
