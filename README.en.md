# IBM 5280 Emulator · 0.23

[Italiano](README.md) · **English**

This project emulates selected features of the IBM 5280 Distributed Data
System in a web browser, with a focus on the IBM 5288 Programmable Control
Unit. You can run assembly language examples, step through instructions,
mount local hard disk and floppy images, and preview printouts.

The emulator runs in JavaScript. Python assembles the examples and builds
a single HTML file that works offline.

## Quick start

Download the 0.23 HTML file and open it in a desktop browser. It works
offline and comes with eight synthetic examples.
[Download the HTML emulator](https://github.com/ndrpri/ibm5280-emulator/releases/download/v0.23/IBM-5280-Emulator-0.23.html).

To build the HTML from source, run this command from the project directory
with Python 3.10 or later. Choose a new output filename if the file already
exists.

```sh
python3 build5288.py ../Emulatore_5288.html
```

Open the generated file in a desktop browser. Type `CIAO` in the
`Program name` field and press Enter. Press Esc to return to the catalog,
then try `SHOW`.

The HTML file includes only the project’s own examples. To run historical
business software, you’ll need compatible local copies of the system
software, application programs, and data files. These are kept separate
from the source code. The tests use synthetic data.

To run the CPU and terminal tests as well, install Node.js and run
`python3 -m unittest discover -s tests -v`. The test suite skips the
JavaScript tests when Node.js is unavailable.

## Software on the original system

We identified three components with distinct roles in the system we studied.

| Component | Identification | Role |
| --- | --- | --- |
| Operating system | **IBM 5280 System Control Programming (SCP)** · `5708-SC1` | Provides basic system functions, including startup and system services. |
| Procedure control | **IBM 5280 Procedure Control Language (PCL)** · `5708-CL1` | An optional product that sequences jobs, starts programs, and automates responses to prompts. |
| Insurance application | **IBM 5280 COBOL · Release 5 Level 0** | Several application modules carry the signature of the IBM COBOL tools used to build them. |

### How we identified the components

We decoded the files as EBCDIC (CP037). All offsets below are hexadecimal,
measured from the start of each file, with the first byte at offset zero.

- In `SYSIPL07`, the product code `5708-SC1` starts at `0x11180` and
  `5708-CL1` at `0x526D`. The latter also appears in `SYSCTLR` at `0x0260`.
- Twelve application segment files contain `RELEASE 5 LEVEL 0` followed
  by `IBM 5280 COBOL`. Seven are on the hard disk and five are spread
  across the service and recovery floppies. One example is `INQPORO`,
  the policy inquiry segment file, where the signature starts at `0x0050`.

The release number identifies the COBOL tools used for those segments.
The signature alone cannot establish the application’s version, its
author, or the language used for each utility. Likewise, finding PCL on
the disk does not tell us which menu options used it.

### Emulation limits

The loader models a foreground partition and uses portions of the system
software stored on disk. We have yet to verify the complete hardware
startup sequence and the full range of SCP and PCL functions. The browser
provides demonstrations of some operations, marked as reconstructions in
the interface. The reports and calculations are intended for studying
historical software. The test images are for emulator use only.

### IBM references

- [IBM, Product Summary — Software, entry 5708-SC1, p. 17](https://www.bitsavers.org/pdf/ibm/serviceForConsultants/Service_For_Consultants_198312_Complete/03_Product_Summary_Software.pdf#page=17).
- [IBM, 5280 Procedure Control Language, entry 5708-CL1, March 1983](https://bitsavers.trailing-edge.com/pdf/ibm/serviceForConsultants/Service_For_Consultants_198303.pdf#page=68).
- [IBM 5280 Master Index, GA21-9356-2, preface](https://www.bitsavers.org/pdf/ibm/5280/GA21-9356-2_5280_Master_Index_Jun81.pdf#page=4). Lists the SCP manual `GC21-7824`, COBOL Language Reference `GL23-0031`, and COBOL Programmer’s Guide `SL23-0032`.

## Source guide

| Path | Contents |
| --- | --- |
| [emulator/cpu.js](emulator/cpu.js) | Instruction interpreter, disk image access, and print queue. |
| [emulator/panel.html](emulator/panel.html) | Terminal, keyboard, debugger, and print preview. |
| [build5288.py](build5288.py) | Offline HTML builder. |
| [asm5280.py](asm5280.py) and [examples](examples) | Experimental assembler and sample programs. |
| [storage.py](storage.py) and [disk5288.py](disk5288.py) | Readers for IMD floppy images and flat hard disk images. |
| [tests](tests) | Tests using locally generated data. |

### Assemble an example

```sh
python3 asm5280.py examples/SHOW.asm --obj ../SHOW.BIN
```

Use a working directory outside the repository and new output filenames.
Keep disk images, firmware, exports, documents, printouts, and copies
of the terminal with embedded disks out of version control.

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

## License

The [MIT License](LICENSE) covers the project’s original code and
documentation. This repository does not distribute firmware, IBM
programs, manuals, historical disk images, or insurance records.
Third-party materials referenced here remain subject to their own licenses.
