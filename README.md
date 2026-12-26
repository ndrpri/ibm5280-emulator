# IBM 5280 Emulator · 0.23

**Italiano** · [English](README.en.md)

Il progetto riproduce in un browser alcune funzioni del sistema distribuito
IBM 5280, con particolare attenzione all’unità di controllo programmabile
5288. Permette di eseguire esempi in assembler, esaminare le istruzioni,
collegare immagini locali di disco e floppy e raccogliere le stampe.
L’emulatore usa JavaScript. Python assembla gli esempi e genera un unico
file HTML che funziona anche senza connessione.

## Prova rapida

Scarica l’HTML della 0.23 e aprilo in un browser desktop. Funziona offline
e include otto esempi sintetici. [Scarica l’emulatore HTML](https://github.com/ndrpri/ibm5280-emulator/releases/download/v0.23/IBM-5280-Emulator-0.23.html).

Per generare l’HTML dai sorgenti, esegui il comando dalla radice del
progetto con Python 3.10 o successivo e un nome di uscita nuovo.

```sh
python3 build5288.py ../Emulatore_5288.html
```

Apri il file generato in un browser desktop. Nel campo `Program name` digita
`CIAO` e premi Invio. Premi Esc per tornare al catalogo e prova `SHOW`. Il file generato contiene soltanto esempi del progetto.
Per eseguire un gestionale storico servono copie locali compatibili del
sistema, dei programmi e degli archivi. Questi materiali restano separati
dai sorgenti. Il laboratorio usa solo esempi sintetici per i test.

Per eseguire anche le prove della CPU e del terminale installa Node.js,
poi avvia `python3 -m unittest discover -s tests -v`. Senza Node.js
le prove JavaScript vengono saltate.

## Il software del sistema studiato

L’immagine esaminata contiene tre componenti con ruoli diversi.

| Componente | Identificazione | Funzione |
| --- | --- | --- |
| Sistema operativo di base | **IBM 5280 System Control Programming (SCP)** · `5708-SC1` | Fornisce le funzioni di base per far funzionare il sistema, inclusi avvio e servizi di sistema. |
| Controllo delle procedure | **IBM 5280 Procedure Control Language (PCL)** · `5708-CL1` | Permette di definire sequenze di lavori, avviare programmi e automatizzare le risposte previste dalle procedure. È un prodotto opzionale. |
| Gestionale assicurativo | **IBM 5280 COBOL · Release 5 Level 0** | Diversi moduli applicativi contengono la firma degli strumenti COBOL IBM con cui sono stati prodotti. |

### Come abbiamo identificato i componenti

La verifica è stata eseguita leggendo i byte dei file in EBCDIC (CP037).
Gli indirizzi seguenti sono esadecimali e partono da zero, rispetto
all’inizio del singolo file.

- In `SYSIPL07`, il codice `5708-SC1` inizia a `0x11180` e il codice
  `5708-CL1` a `0x526D`. Quest’ultimo ricompare in `SYSCTLR` a `0x0260`.
- La firma `RELEASE 5 LEVEL 0` seguita da `IBM 5280 COBOL` è presente
  in dodici file di segmenti applicativi. Sette si trovano sul disco
  fisso e cinque sui due floppy di servizio e di recupero. Un esempio
  è il file dei segmenti dell’interrogazione del portafoglio,
  `INQPORO`, a partire da `0x0050`.

La release identifica la firma COBOL nei segmenti esaminati. La versione
del gestionale, il suo autore e il linguaggio delle singole utility non
si possono dedurre da quella firma. Analogamente, la presenza del PCL
sul disco non dimostra che ogni voce di menu lo utilizzi.

### Limiti dell’emulazione

Il caricatore riproduce il profilo di una partizione in primo piano e
usa porzioni del sistema salvato sul disco. L’avvio completo della
macchina fisica e tutte le funzioni di SCP e PCL restano da verificare.
Alcune operazioni passano da strumenti dimostrativi del browser, descritti
come ricostruzioni nell’interfaccia. Le stampe e i calcoli servono allo
studio del software storico. Le immagini di prova sono destinate
all’emulatore.

### Fonti IBM

- [IBM, Product Summary — Software, voce 5708-SC1, p. 17](https://www.bitsavers.org/pdf/ibm/serviceForConsultants/Service_For_Consultants_198312_Complete/03_Product_Summary_Software.pdf#page=17).
- [IBM, 5280 Procedure Control Language, voce 5708-CL1, marzo 1983](https://bitsavers.trailing-edge.com/pdf/ibm/serviceForConsultants/Service_For_Consultants_198303.pdf#page=68).
- [IBM 5280 Master Index, GA21-9356-2, prefazione](https://www.bitsavers.org/pdf/ibm/5280/GA21-9356-2_5280_Master_Index_Jun81.pdf#page=4). Identifica i manuali SCP `GC21-7824`, COBOL Language Reference `GL23-0031` e COBOL Programmer’s Guide `SL23-0032`.

## Guida ai sorgenti

| Percorso | Contenuto |
| --- | --- |
| [emulator/cpu.js](emulator/cpu.js) | Interprete delle istruzioni, accesso alle immagini e coda di stampa. |
| [emulator/panel.html](emulator/panel.html) | Terminale, tastiera, debugger e anteprima di stampa. |
| [build5288.py](build5288.py) | Generatore dell’HTML offline. |
| [asm5280.py](asm5280.py) e [examples](examples) | Assembler sperimentale ed esempi. |
| [storage.py](storage.py) e [disk5288.py](disk5288.py) | Lettura delle immagini IMD e del disco fisso in formato lineare. |
| [tests](tests) | Prove con dati generati localmente. |

### Assemblare un esempio

```sh
python3 asm5280.py examples/SHOW.asm --obj ../SHOW.BIN
```

Per le prove usa una cartella di lavoro esterna al repository e nomi
di uscita nuovi. Tieni fuori dal controllo di versione immagini, firmware,
esportazioni, documenti, stampe e copie del terminale con dischi incorporati.

## Ringraziamenti

Un grazie speciale a **David Gesswein**, autore del progetto
[MFM Hard Disk Reader/Emulator](https://www.pdp8online.com/mfm/).
Con il suo lettore ho creato un’immagine del disco fisso originale del mio
IBM 5288. È da quella copia che ho potuto studiare gli archivi e vedere
il gestionale tornare in funzione nel browser.

Con lo stesso lettore ho salvato le immagini di molti altri dischi,
anche di macchine rare come il **DMD1000** e il **SAGA FOX**.
Ho recuperato anche le immagini dei dischi da 8″ dei **General Processor
Modello T**, prodotti nei primi anni Ottanta dal mio amico **Gianni Becattini**.

Grazie, David, per aver reso possibili tutti questi recuperi!

## Acknowledgments

Special thanks to **David Gesswein**, creator of the
[MFM Hard Disk Reader/Emulator](https://www.pdp8online.com/mfm/).
I used his reader to image the original hard drive in my IBM 5288.
That disk image let me explore the data files and see the insurance
application running again, this time in a web browser.

I’ve used the same reader to preserve many other drives, including those
from rare machines such as the **DMD1000** and the **SAGA FOX**.
I also recovered images of the 8-inch disks from **General Processor Modello T**
computers built in the early 1980s by my friend **Gianni Becattini**.

Thank you, David, for making all these recoveries possible!

## Licenza

La [licenza MIT](LICENSE) si applica al codice originale e alla
documentazione del progetto. Il repository non distribuisce firmware,
programmi IBM, manuali, immagini di dischi storici o archivi del gestionale.
I materiali di terzi citati nel testo restano soggetti alle rispettive licenze.
