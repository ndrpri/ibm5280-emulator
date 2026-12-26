.name CIAO
.stack 0x320
.br BR96 0x0202
.br BR97 message
.br BR98 20
.br BR99 65535
.text message "CIAO MONDO - IBM 5288"

CRTMM BR98 BR97 BR96
wait: DECR BR99 GOTO wait
prompt: LOAD
GOTO prompt
GOTO prompt
