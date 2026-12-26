.name DUE
.keybuf
.br BR96 0x0303
.br BR97 message
.br BR98 31
.br BR99 65535
.text message "DUE - SECONDO PROGRAMMA CARICATO"

CRTMM BR98 BR97 BR96
wait: DECR BR99 GOTO wait
prompt: LOAD
GOTO prompt
GOTO prompt
